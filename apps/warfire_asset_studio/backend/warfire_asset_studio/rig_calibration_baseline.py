"""Reproducible R11-B4-01 front/side joint annotation and calibration baseline.

Run with the repository Python environment (Blender 5.3.1 is invoked as a
subprocess; no source fixture is modified):

    python -m warfire_asset_studio.rig_calibration_baseline \
        --repo-root . --output-dir docs/warfire_asset_studio/evidence/round11_batch4

The GPT audit trial reference lines (median <= 1% height, P95 <= 2% height)
are emitted only as ``provisional_reference``; ``hard_gate_applied`` is always
false until the owner/supervisor explicitly approves them.
"""
from __future__ import annotations

import argparse
import copy
import csv
import json
import math
import os
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Iterable

from .config import Settings
from .glb_inspect import sha256_file
from .rig_calibration import (
    CALIBRATION_RULE_VERSION,
    CALIBRATION_VIEW_CANVAS,
    CALIBRATION_VIEW_MARGIN,
    CORE_JOINTS,
    PROVISIONAL_MEDIAN_HEIGHT_RATIO,
    PROVISIONAL_P95_HEIGHT_RATIO,
    PROVISIONAL_REFERENCE,
    SIDES,
    _distance,
    _is_finite_vec3,
    _quantile,
    _round,
    annotate_markers,
    calibration_annotations_path,
    normalize_markers,
)
from .subprocess_env import blender_script_command, clean_subprocess_env
from .templates import template_by_id

BASELINE_RULE_VERSION = "rig-calibration-baseline-v1"

_PARAMETRIC_VARIANTS: dict[str, dict[str, Any]] = {
    "tall_slim_tpose": {
        "height": 2.10,
        "shoulder": (0.125, 0.78),
        "upper_len": 0.165, "upper_deg": 0.0,
        "fore_len": 0.140, "fore_deg": 0.0,
        "hand_len": 0.060, "hand_deg": 0.0,
        "hip": (0.075, 0.478), "knee": (0.085, 0.278), "ankle": (0.100, 0.078),
        "toe_y": -0.105,
    },
    "short_broad_apose": {
        "height": 1.55,
        "shoulder": (0.150, 0.76),
        "upper_len": 0.180, "upper_deg": 45.0,
        "fore_len": 0.160, "fore_deg": 56.0,
        "hand_len": 0.095, "hand_deg": 65.0,
        "hip": (0.118, 0.478), "knee": (0.130, 0.270), "ankle": (0.140, 0.080),
        "toe_y": -0.110,
    },
}


def _now() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _scale_glb_root_nodes(source: Path, dest: Path, scale: float) -> None:
    raw = source.read_bytes()
    magic, version, total = struct.unpack_from("<4sII", raw, 0)
    if magic != b"glTF" or version != 2 or total != len(raw):
        raise ValueError("invalid GLB for root scaling")
    json_len, json_type = struct.unpack_from("<I4s", raw, 12)
    if json_type != b"JSON":
        raise ValueError("missing GLB JSON chunk")
    doc = json.loads(raw[20:20 + json_len].decode("utf-8"))
    scene_index = doc.get("scene", 0)
    for node_index in doc.get("scenes", [{}])[scene_index].get("nodes", []):
        node = doc["nodes"][node_index]
        current = node.get("scale", [1.0, 1.0, 1.0])
        node["scale"] = [float(current[i]) * float(scale) for i in range(3)]
    json_bytes = json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    json_bytes += b" " * ((4 - len(json_bytes) % 4) % 4)
    bin_chunk = raw[20 + json_len:]
    out = struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(json_bytes) + len(bin_chunk))
    out += struct.pack("<I4s", len(json_bytes), b"JSON") + json_bytes + bin_chunk
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(out)


def _generate_r9_variant(blender_path: str, repo_root: Path, variant: str, dest: Path, work_dir: Path) -> Path:
    generator = repo_root / "apps" / "warfire_asset_studio" / "backend" / "tests" / "r9_humanoid_fixture.py"
    if not generator.is_file():
        raise FileNotFoundError(f"缺少参数化人形生成器: {generator}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    env = clean_subprocess_env(temp_dir=work_dir / "tmp")
    env["WAS_R9_VARIANT"] = variant
    env["WAS_R9_OUTPUT"] = str(dest)
    proc = subprocess.run(
        [str(blender_path), "--background", "--factory-startup", "--python", str(generator)],
        cwd=str(work_dir), text=True, capture_output=True, timeout=180, env=env,
    )
    if proc.returncode != 0 or not dest.is_file():
        raise RuntimeError(f"无法生成 {variant} 基线夹具: {(proc.stderr or proc.stdout)[-1200:]}")
    return dest


def _parametric_reference_markers(variant: str, ground_shift_z: float) -> dict[str, dict[str, list[float]]]:
    spec = _PARAMETRIC_VARIANTS.get(variant)
    if not spec:
        raise KeyError(f"缺少参数化真值定义: {variant}")
    h = float(spec["height"])
    markers: dict[str, dict[str, list[float]]] = {"L": {}, "R": {}}
    for sign, side in ((1.0, "L"), (-1.0, "R")):
        sx, sz = spec["shoulder"]
        shoulder = [sign * float(sx) * h, 0.0, float(sz) * h]
        elbow = [
            shoulder[0] + sign * math.cos(math.radians(float(spec["upper_deg"]))) * float(spec["upper_len"]) * h,
            0.0,
            shoulder[2] - math.sin(math.radians(float(spec["upper_deg"]))) * float(spec["upper_len"]) * h,
        ]
        wrist = [
            elbow[0] + sign * math.cos(math.radians(float(spec["fore_deg"]))) * float(spec["fore_len"]) * h,
            0.0,
            elbow[2] - math.sin(math.radians(float(spec["fore_deg"]))) * float(spec["fore_len"]) * h,
        ]
        tip = [
            wrist[0] + sign * math.cos(math.radians(float(spec["hand_deg"]))) * float(spec["hand_len"]) * h,
            0.0,
            wrist[2] - math.sin(math.radians(float(spec["hand_deg"]))) * float(spec["hand_len"]) * h,
        ]
        hip = [sign * float(spec["hip"][0]) * h, 0.0, float(spec["hip"][1]) * h]
        knee = [sign * float(spec["knee"][0]) * h, 0.0, float(spec["knee"][1]) * h]
        ankle = [sign * float(spec["ankle"][0]) * h, 0.0, float(spec["ankle"][1]) * h]
        toe = [sign * float(spec["ankle"][0]) * h, float(spec["toe_y"]) * h, 0.018 * h]
        for name, value in (
            ("shoulder", shoulder), ("elbow", elbow), ("wrist", wrist), ("finger_tip", tip),
            ("hip", hip), ("knee", knee), ("ankle", ankle), ("toe", toe),
        ):
            markers[side][name] = [round(float(value[0]), 6), round(float(value[1]), 6), round(float(value[2]) + ground_shift_z, 6)]
    return markers


def _run_baseline_preview(
    *,
    blender_path: str,
    repo_root: Path,
    template: dict[str, Any],
    target_glb: Path,
    work_dir: Path,
    reference_glb: Path | None = None,
    reference_joint_map: dict[str, Any] | None = None,
) -> dict[str, Any]:
    work_dir.mkdir(parents=True, exist_ok=True)
    report_path = work_dir / "preview.json"
    copy_path = work_dir / "target_copy.glb"
    shutil.copy2(target_glb, copy_path)
    source_sha = sha256_file(target_glb)
    if sha256_file(copy_path) != source_sha:
        raise RuntimeError("基线目标副本 SHA-256 不一致")
    config = {
        "input_glb": str(copy_path),
        "report_json": str(report_path),
        "template": template,
        "auto_ground": True,
        "target_height": None,
        "source_sha256": source_sha,
        "asset_id": f"calibration:{target_glb.name}",
        "asset_version": "calibration",
        "template_id": template.get("id"),
        "rule_version": CALIBRATION_RULE_VERSION,
    }
    if reference_glb is not None:
        config["reference_glb"] = str(reference_glb)
        config["reference_joint_map"] = reference_joint_map or {}
    config_path = work_dir / "preview_config.json"
    config_path.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    script = Path(__file__).resolve().parent / "blender_scripts" / "rig_calibration_preview.py"
    proc = subprocess.run(
        blender_script_command(str(blender_path), str(script), "--", "--config", str(config_path)),
        cwd=str(work_dir), text=True, capture_output=True, timeout=180,
        env=clean_subprocess_env(temp_dir=work_dir / "tmp"),
    )
    if not report_path.is_file():
        raise RuntimeError("校准基线 Blender 未生成报告: " + ((proc.stderr or proc.stdout or "").strip()[-1000:]))
    report = json.loads(report_path.read_text(encoding="utf-8"))
    if proc.returncode != 0 or not report.get("ok"):
        raise RuntimeError(str(report.get("error") or proc.stderr or proc.stdout or "校准基线失败")[-1200:])
    if sha256_file(target_glb) != source_sha or sha256_file(copy_path) != source_sha:
        raise RuntimeError("校准基线过程改写了源 GLB 或副本")
    return report


def _quantile_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    ratios = [float(item["error_height_ratio"]) for item in rows if item.get("error_height_ratio") is not None]
    meters = [float(item["error_m"]) for item in rows if item.get("error_m") is not None]
    if not rows:
        return {"count": 0, "median_height_ratio": None, "p95_height_ratio": None, "worst_height_ratio": None}
    worst = max(rows, key=lambda item: float(item.get("error_height_ratio") or 0.0))
    return {
        "count": len(rows),
        "median_height_ratio": _round(_quantile(ratios, 0.5), 8),
        "p95_height_ratio": _round(_quantile(ratios, 0.95), 8),
        "worst_height_ratio": _round(max(ratios), 8),
        "median_error_m": _round(_quantile(meters, 0.5), 6),
        "p95_error_m": _round(_quantile(meters, 0.95), 6),
        "worst_error_m": _round(max(meters), 6),
        "worst_sample_id": str(worst.get("sample_id") or ""),
        "worst_joint": str(worst.get("joint_key") or ""),
        "provisional_reference_max_median": PROVISIONAL_MEDIAN_HEIGHT_RATIO,
        "provisional_reference_max_p95": PROVISIONAL_P95_HEIGHT_RATIO,
        "provisional_reference_approved": False,
    }


def _write_marker_svg(
    path: Path,
    *,
    title: str,
    view: str,
    height: float,
    bounds: dict[str, Any],
    predicted: dict[str, dict[str, list[float]]],
    reference: dict[str, dict[str, list[float]]],
    silhouette: dict[str, Any] | None = None,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    size = CALIBRATION_VIEW_CANVAS
    margin = CALIBRATION_VIEW_MARGIN
    min_v = (bounds or {}).get("min") or [0.0, 0.0, 0.0]
    max_v = (bounds or {}).get("max") or [0.0, 0.0, float(height)]
    cx = (float(min_v[0]) + float(max_v[0])) * 0.5
    cy = (float(min_v[1]) + float(max_v[1])) * 0.5
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 {size} {size}">',
        '<rect width="100%" height="100%" fill="#0f172a"/>',
        f'<text x="12" y="22" fill="#e2e8f0" font-family="monospace" font-size="13">{title} [{view}]</text>',
    ]
    view_silhouette = (silhouette or {}).get(view) or {}
    silhouette_cols = int(view_silhouette.get("cols") or 0)
    silhouette_rows = int(view_silhouette.get("rows") or 0)
    if silhouette_cols > 0 and silhouette_rows > 0:
        for run in view_silhouette.get("runs") or []:
            if not isinstance(run, list) or len(run) != 3:
                continue
            row, start, end = int(run[0]), int(run[1]), int(run[2])
            rx = margin + (start / silhouette_cols) * (size - 2 * margin)
            ry = size - margin - ((row + 1) / silhouette_rows) * (size - 2 * margin)
            rw = ((end - start + 1) / silhouette_cols) * (size - 2 * margin)
            rh = (1.0 / silhouette_rows) * (size - 2 * margin)
            parts.append(
                f'<rect class="calibration-silhouette-run" x="{rx:.2f}" y="{ry:.2f}" width="{rw:.2f}" height="{rh:.2f}" '
                'fill="#64748b" opacity="0.28"/>'
            )
    for index in range(0, 21):
        ratio = index / 20.0
        z = ratio * float(height)
        y = size - margin - ratio * (size - 2 * margin)
        parts.append(f'<line x1="{margin}" y1="{y:.2f}" x2="{size-margin}" y2="{y:.2f}" stroke="#1e293b" stroke-width="1"/>')
        parts.append(f'<text x="4" y="{y+4:.2f}" fill="#64748b" font-family="monospace" font-size="9">{z:.2f}</text>')
    for side in SIDES:
        for joint in CORE_JOINTS:
            p_pred = ((predicted or {}).get(side) or {}).get(joint)
            p_ref = ((reference or {}).get(side) or {}).get(joint)
            if not _is_finite_vec3(p_pred):
                continue
            if view == "front":
                px = size * 0.5 + (float(p_pred[0]) - cx) / max(height, 1e-6) * (size - 2 * margin)
            else:
                px = size * 0.5 + (float(p_pred[1]) - cy) / max(height, 1e-6) * (size - 2 * margin)
            py = size - margin - float(p_pred[2]) / max(height, 1e-6) * (size - 2 * margin)
            parts.append(f'<circle cx="{px:.2f}" cy="{py:.2f}" r="4" fill="#fb7185"/>')
            if _is_finite_vec3(p_ref):
                if view == "front":
                    rx = size * 0.5 + (float(p_ref[0]) - cx) / max(height, 1e-6) * (size - 2 * margin)
                else:
                    rx = size * 0.5 + (float(p_ref[1]) - cy) / max(height, 1e-6) * (size - 2 * margin)
                ry = size - margin - float(p_ref[2]) / max(height, 1e-6) * (size - 2 * margin)
                parts.append(f'<path d="M{rx-4:.2f},{ry-4:.2f} L{rx+4:.2f},{ry+4:.2f} M{rx+4:.2f},{ry-4:.2f} L{rx-4:.2f},{ry+4:.2f}" stroke="#38bdf8" stroke-width="1.5"/>')
                parts.append(f'<line x1="{px:.2f}" y1="{py:.2f}" x2="{rx:.2f}" y2="{ry:.2f}" stroke="#94a3b8" stroke-width="0.8"/>')
            parts.append(f'<text x="{px+5:.2f}" y="{py-3:.2f}" fill="#f8fafc" font-family="monospace" font-size="8">{joint}.{side}</text>')
    parts.append('</svg>')
    path.write_text("\n".join(parts) + "\n", encoding="utf-8")


def run_calibration_baseline(
    repo_root: Path | str | None = None,
    output_dir: Path | str | None = None,
    *,
    blender_path: str | None = None,
    template_id: str = "standard_humanoid_18",
    sample_ids: Iterable[str] | None = None,
) -> dict[str, Any]:
    """Run the front/side annotation baseline and write JSON/CSV/SVG evidence."""
    repo = Path(repo_root or Path(__file__).resolve().parents[4]).resolve()
    out = Path(output_dir or (repo / "build" / "rig_calibration_baseline")).resolve()
    out.mkdir(parents=True, exist_ok=True)
    annotations_path = calibration_annotations_path(repo)
    annotations = json.loads(annotations_path.read_text(encoding="utf-8"))
    blender = blender_path or os.environ.get("WAS_BLENDER_PATH") or "/Applications/Blender.app/Contents/MacOS/Blender"
    if not Path(blender).is_file():
        raise RuntimeError(f"Blender 不可用: {blender}")
    template_path = repo / "apps" / "warfire_asset_studio" / "resources" / "templates.json"
    template = template_by_id(template_id, template_path)
    wanted = {str(item) for item in sample_ids} if sample_ids is not None else None
    samples_cfg = [item for item in annotations.get("samples", []) if wanted is None or str(item.get("id")) in wanted]
    marker_maps = annotations.get("armature_joint_maps") or {}
    manual_sets = annotations.get("manual_annotations") or {}
    views_dir = out / "front_side_views"
    views_dir.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="was_rig_calibration_baseline_") as temp:
        temp_root = Path(temp)
        # Generated fixtures are transient test inputs, never repository evidence.
        generated_root = temp_root / "generated_fixtures"
        for index, cfg_sample in enumerate(samples_cfg):
            sample_id = str(cfg_sample.get("id") or f"sample_{index}")
            sample_dir = temp_root / sample_id
            sample_dir.mkdir(parents=True, exist_ok=True)
            generator = str(cfg_sample.get("generator") or "")
            if generator == "uniform_root_scale":
                source = repo / str(cfg_sample.get("generated_from") or cfg_sample.get("path") or "")
                target = generated_root / f"{sample_id}.glb"
                _scale_glb_root_nodes(source, target, float((cfg_sample.get("generator_args") or {}).get("scale", 1.0)))
            elif generator == "r9_humanoid_fixture":
                variant = str((cfg_sample.get("generator_args") or {}).get("variant") or "")
                target = generated_root / f"{sample_id}.glb"
                _generate_r9_variant(str(blender), repo, variant, target, sample_dir)
            else:
                target = repo / str(cfg_sample.get("path") or "")
            if not target.is_file():
                raise FileNotFoundError(f"校准样本不存在: {target}")
            reference_cfg = cfg_sample.get("reference") or {}
            reference_type = str(reference_cfg.get("type") or "")
            reference_path: Path | None = None
            reference_map: dict[str, Any] | None = None
            reference_source = str(reference_cfg.get("source") or "")
            reference_method = str(reference_cfg.get("measurement_method") or "")
            if reference_type == "armature":
                reference_path = repo / str(reference_cfg.get("path") or "")
                reference_map = marker_maps.get(str(reference_cfg.get("joint_map") or "")) or {}
            report = _run_baseline_preview(
                blender_path=str(blender), repo_root=repo, template=template,
                target_glb=target, work_dir=sample_dir,
                reference_glb=reference_path, reference_joint_map=reference_map,
            )
            auto_markers, _ = normalize_markers(report.get("auto_markers") or {})
            if reference_type == "manual":
                manual = manual_sets.get(str(reference_cfg.get("annotation_set") or "")) or {}
                reference_markers = {
                    side: {
                        joint: [float(v) for v in (manual.get(side) or {}).get(joint, [])]
                        for joint in CORE_JOINTS if (manual.get(side) or {}).get(joint)
                    }
                    for side in SIDES
                }
                reference_source = str(manual.get("source") or reference_source)
                reference_method = str(manual.get("method") or reference_method)
            elif reference_type == "parametric_variant":
                ground_shift = float((report.get("normalization") or {}).get("ground_shift_z") or 0.0)
                reference_markers = _parametric_reference_markers(
                    str(reference_cfg.get("variant") or (cfg_sample.get("generator_args") or {}).get("variant") or ""),
                    ground_shift,
                )
            else:
                reference_markers, _ = normalize_markers(report.get("reference_markers") or {})
            height = float(report.get("height") or 0.0)
            bounds = report.get("bounds") if isinstance(report.get("bounds"), dict) else {}
            errors: dict[str, Any] = {}
            missing: list[str] = []
            for side in SIDES:
                for joint in CORE_JOINTS:
                    pred = (auto_markers.get(side) or {}).get(joint)
                    ref = (reference_markers.get(side) or {}).get(joint)
                    key = f"{joint}.{side}"
                    if not _is_finite_vec3(pred) or not _is_finite_vec3(ref):
                        missing.append(key)
                        continue
                    err_m = _distance(pred, ref)
                    errors[key] = {
                        "joint_key": key,
                        "joint": joint,
                        "side": side,
                        "predicted": [round(float(v), 6) for v in pred],
                        "reference": [round(float(v), 6) for v in ref],
                        "error_m": round(err_m, 6),
                        "error_height_ratio": round(err_m / max(height, 1e-6), 8),
                    }
            if not errors:
                raise RuntimeError(f"校准样本 {sample_id} 没有可用预测/参考关节")
            reference_sources = {
                side: {joint: {"source": reference_source, "measurement_method": reference_method} for joint in CORE_JOINTS}
                for side in SIDES
            }
            ref_annotations = annotate_markers(reference_markers, height=height, bounds=bounds, sources=reference_sources) if height > 0 else {}
            pred_annotations = annotate_markers(auto_markers, height=height, bounds=bounds) if height > 0 else {}
            for key, item in errors.items():
                item["predicted_view"] = pred_annotations.get(key)
                item["reference_view"] = ref_annotations.get(key)
            front_svg = views_dir / f"{sample_id}_front.svg"
            side_svg = views_dir / f"{sample_id}_side.svg"
            _write_marker_svg(
                front_svg, title=f"{sample_id} front/side joint annotation", view="front",
                height=height, bounds=bounds, predicted=auto_markers, reference=reference_markers,
                silhouette=report.get("mesh_silhouette") or {},
            )
            _write_marker_svg(
                side_svg, title=f"{sample_id} front/side joint annotation", view="side",
                height=height, bounds=bounds, predicted=auto_markers, reference=reference_markers,
                silhouette=report.get("mesh_silhouette") or {},
            )
            try:
                fixture_display = target.resolve().relative_to(repo).as_posix()
            except ValueError:
                fixture_display = str(target)
            records.append({
                "sample_id": sample_id,
                "fixture": fixture_display,
                "source_type": cfg_sample.get("source_type"),
                "body_type": cfg_sample.get("body_type"),
                "independent_body_type": bool(cfg_sample.get("independent_body_type", True)),
                "geometry_scale_only": bool(cfg_sample.get("geometry_scale_only", False)),
                "count_in_quantiles": bool(cfg_sample.get("count_in_quantiles", True)),
                "same_source_group": cfg_sample.get("same_source_group"),
                "height_m": round(height, 6),
                "source_sha256": report.get("source_sha256"),
                "reference_source": reference_source,
                "reference_measurement_method": reference_method,
                "reference_views": list(reference_cfg.get("views") or ["front", "side"]),
                "fit_status": report.get("fit_status"),
                "fit_errors": report.get("fit_errors") or [],
                "confidence": report.get("confidence"),
                "anatomical_errors": report.get("anatomical_errors") or [],
                "fit_evidence": report.get("fit_evidence") or {},
                "mesh_stats": report.get("mesh_stats") or {},
                "mesh_silhouette": report.get("mesh_silhouette") or {},
                "normalization": report.get("normalization") or {},
                "predicted_markers": auto_markers,
                "reference_markers": reference_markers,
                "predicted_annotations": pred_annotations,
                "reference_annotations": ref_annotations,
                "errors": errors,
                "missing_joint_keys": missing,
                "front_side_view_files": {
                    "front": front_svg.relative_to(out).as_posix(),
                    "side": side_svg.relative_to(out).as_posix(),
                },
                "provisional_reference": copy.deepcopy(PROVISIONAL_REFERENCE),
                "note": cfg_sample.get("note") or "",
            })

    by_id = {str(item["sample_id"]): item for item in records}
    pair_specs = (
        ("mannequin_same_source", "mannequin_static", "mannequin_rig"),
        ("soldier_texture_vs_white", "soldier_textured", "soldier_white"),
        ("sword_shield_texture_vs_white", "sword_shield_textured", "sword_shield_white"),
    )
    same_source_differences: list[dict[str, Any]] = []
    for label, left_id, right_id in pair_specs:
        left, right = by_id.get(left_id), by_id.get(right_id)
        if not left or not right:
            continue
        joint_deltas: dict[str, Any] = {}
        for side in SIDES:
            for joint in CORE_JOINTS:
                a = (left.get("predicted_markers", {}).get(side) or {}).get(joint)
                b = (right.get("predicted_markers", {}).get(side) or {}).get(joint)
                if _is_finite_vec3(a) and _is_finite_vec3(b):
                    delta = _distance(a, b)
                    joint_deltas[f"{joint}.{side}"] = {
                        "delta_m": round(delta, 6),
                        "delta_height_ratio": round(delta / max(float(left.get("height_m") or 1.0), 1e-6), 8),
                    }
        max_key = max(joint_deltas, key=lambda k: joint_deltas[k]["delta_height_ratio"]) if joint_deltas else ""
        mesh_a = left.get("mesh_stats") or {}
        mesh_b = right.get("mesh_stats") or {}
        confidence_a = left.get("confidence")
        confidence_b = right.get("confidence")
        modes = {
            side: {
                "left_arm_elbow": ((left.get("fit_evidence") or {}).get(side) or {}).get("arm", {}).get("elbow"),
                "right_arm_elbow": ((right.get("fit_evidence") or {}).get(side) or {}).get("arm", {}).get("elbow"),
            }
            for side in SIDES
        }
        max_delta_m = float((joint_deltas.get(max_key) or {}).get("delta_m") or 0.0) if max_key else 0.0
        if max_delta_m <= 1e-6:
            explanation = (
                f"{left_id} vs {right_id}: 顶点数 {mesh_a.get('vertex_count')} vs {mesh_b.get('vertex_count')}，"
                "几何/拓扑与身高一致；所有核心关节预测标记最大差异为 0 m。该对照说明同一网格在静态与带骨架输入下"
                "保持相同自动标记，差异为 0 属于预期一致，而不是被修正或隐藏。"
            )
        else:
            explanation = (
                f"{left_id} vs {right_id}: 顶点数 {mesh_a.get('vertex_count')} vs {mesh_b.get('vertex_count')}；"
                f"最大预测标记差异 {max_key or '—'} = {(joint_deltas.get(max_key) or {}).get('delta_m', '—')} m"
                f"（{(joint_deltas.get(max_key) or {}).get('delta_height_ratio', '—')}×身高）；"
                "观察到的差异与表面密度/细分、衣物外轮廓（衣摆/肩甲/袖口等）改变截面中心线与腕部半径谷值一致；"
                "衣摆/肩甲/袖口是待逐视图复核的候选来源，本统计不把差异单独归因到某一个部件。"
                "两侧算法模式与置信度已一并记录，便于解释中心线弯折与先验回退的切换。"
            )
        same_source_differences.append({
            "pair": label,
            "left": left_id,
            "right": right_id,
            "height_left_m": left.get("height_m"),
            "height_right_m": right.get("height_m"),
            "vertex_count_left": mesh_a.get("vertex_count"),
            "vertex_count_right": mesh_b.get("vertex_count"),
            "bounds_height_delta_m": round(abs(float(left.get("height_m") or 0) - float(right.get("height_m") or 0)), 6),
            "confidence_left": confidence_a,
            "confidence_right": confidence_b,
            "confidence_delta": (round(float(confidence_a) - float(confidence_b), 6) if confidence_a is not None and confidence_b is not None else None),
            "algorithm_modes": modes,
            "joint_deltas": joint_deltas,
            "max_delta_joint": max_key,
            "max_delta_height_ratio": (joint_deltas.get(max_key) or {}).get("delta_height_ratio") if max_key else None,
            "explanation": explanation,
        })

    rows: list[dict[str, Any]] = []
    for record in records:
        for key, item in (record.get("errors") or {}).items():
            rows.append({
                "sample_id": record.get("sample_id"),
                "fixture": record.get("fixture"),
                "source_type": record.get("source_type"),
                "body_type": record.get("body_type"),
                "independent_body_type": record.get("independent_body_type"),
                "geometry_scale_only": record.get("geometry_scale_only"),
                "count_in_quantiles": record.get("count_in_quantiles"),
                "same_source_group": record.get("same_source_group"),
                "height_m": record.get("height_m"),
                "joint": item.get("joint"),
                "side": item.get("side"),
                "joint_key": key,
                "error_m": item.get("error_m"),
                "error_height_ratio": item.get("error_height_ratio"),
                "pred_x": item["predicted"][0], "pred_y": item["predicted"][1], "pred_z": item["predicted"][2],
                "ref_x": item["reference"][0], "ref_y": item["reference"][1], "ref_z": item["reference"][2],
                "reference_source": record.get("reference_source"),
                "measurement_method": record.get("reference_measurement_method"),
                "views": "front|side",
                "pred_front_px": (item.get("predicted_view") or {}).get("front_px", [None, None])[0],
                "pred_front_py": (item.get("predicted_view") or {}).get("front_px", [None, None])[1],
                "pred_side_px": (item.get("predicted_view") or {}).get("side_px", [None, None])[0],
                "pred_side_py": (item.get("predicted_view") or {}).get("side_px", [None, None])[1],
                "ref_front_px": (item.get("reference_view") or {}).get("front_px", [None, None])[0],
                "ref_front_py": (item.get("reference_view") or {}).get("front_px", [None, None])[1],
                "ref_side_px": (item.get("reference_view") or {}).get("side_px", [None, None])[0],
                "ref_side_py": (item.get("reference_view") or {}).get("side_px", [None, None])[1],
                "fit_status": record.get("fit_status"),
                "confidence": record.get("confidence"),
            })
    quantile_rows = [
        row for row in rows
        if row.get("count_in_quantiles") and row.get("independent_body_type") and row.get("error_height_ratio") is not None
    ]
    by_joint = {
        joint: _quantile_summary([row for row in quantile_rows if row.get("joint") == joint])
        for joint in CORE_JOINTS
    }
    by_joint_side = {}
    for joint in CORE_JOINTS:
        for side in SIDES:
            by_joint_side[f"{joint}.{side}"] = _quantile_summary([
                row for row in quantile_rows if row.get("joint") == joint and row.get("side") == side
            ])
    overall = _quantile_summary(quantile_rows)
    provisional_result = {
        "median_height_ratio": overall.get("median_height_ratio"),
        "p95_height_ratio": overall.get("p95_height_ratio"),
        "median_within_provisional_reference": bool(
            overall.get("median_height_ratio") is not None
            and float(overall["median_height_ratio"]) <= PROVISIONAL_MEDIAN_HEIGHT_RATIO
        ),
        "p95_within_provisional_reference": bool(
            overall.get("p95_height_ratio") is not None
            and float(overall["p95_height_ratio"]) <= PROVISIONAL_P95_HEIGHT_RATIO
        ),
        "approved": False,
        "is_gate": False,
        "status": "provisional_reference_not_a_gate",
        "note": PROVISIONAL_REFERENCE["note"],
    }
    quantile_records = [item for item in records if item.get("independent_body_type") and item.get("count_in_quantiles")]
    real_types = sorted({
        str(item.get("body_type")) for item in quantile_records
        if str(item.get("source_type") or "").startswith("real_")
    })
    parametric_types = sorted({
        str(item.get("body_type")) for item in quantile_records
        if str(item.get("source_type") or "").startswith("generated_parametric")
    })
    unique_types = sorted({str(item.get("body_type")) for item in quantile_records})
    scale_only = [item["sample_id"] for item in records if item.get("geometry_scale_only")]
    report = {
        "rule_version": BASELINE_RULE_VERSION,
        "generated_at": _now(),
        "status": "measured",
        "hard_gate_applied": False,
        "annotation_config": str(annotations_path.relative_to(repo)),
        "measurement_protocol": {
            "coordinate_space": annotations.get("coordinate_space"),
            "error_definition": annotations.get("error_definition"),
            "front_side_views": annotations.get("front_side_views"),
            "quantile_method": "linear interpolation between order statistics (numpy default)",
            "silhouette_method": "triangle_raster_projection_v1 (64x64 front x/z and side y/z occupancy guide; geometric projection, not a beauty render)",
            "joints": list(CORE_JOINTS),
        },
        "provisional_reference": copy.deepcopy(PROVISIONAL_REFERENCE),
        "provisional_reference_result": provisional_result,
        "body_diversity": {
            "real_independent_body_types": real_types,
            "real_unique_body_type_count": len(real_types),
            "parametric_fixture_body_types": parametric_types,
            "unique_quantile_body_type_count": len(unique_types),
            "unique_quantile_body_types": unique_types,
            "quantile_sample_ids": [item["sample_id"] for item in quantile_records],
            "geometry_scale_only_excluded_from_diversity": scale_only,
            "note": "真实夹具包含 standard mannequin、古埃及士兵与剑盾兵三套独立几何/服装（static/rig 与 texture/white 为各自同源对照，按 body_type 去重计数）；R9 tall_slim_tpose、short_broad_apose 为参数化测试夹具（非正式美术）；mannequin_scale_0.82 仅几何缩放，排除于体型多样性统计。",
        },
        "samples": records,
        "same_source_differences": same_source_differences,
        "summary": {
            "sample_count": len(records),
            "quantile_sample_count": len({row["sample_id"] for row in quantile_rows}),
            "quantile_joint_count": len(quantile_rows),
            "by_joint": by_joint,
            "by_joint_side": by_joint_side,
            "overall": overall,
        },
    }
    report_path = out / "rig_calibration_baseline.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    csv_path = out / "rig_calibration_joint_errors.csv"
    fieldnames = [
        "sample_id", "fixture", "source_type", "body_type", "independent_body_type", "geometry_scale_only",
        "count_in_quantiles", "same_source_group", "height_m", "joint", "side", "joint_key",
        "error_m", "error_height_ratio", "pred_x", "pred_y", "pred_z", "ref_x", "ref_y", "ref_z",
        "reference_source", "measurement_method", "views",
        "pred_front_px", "pred_front_py", "pred_side_px", "pred_side_py",
        "ref_front_px", "ref_front_py", "ref_side_px", "ref_side_py", "fit_status", "confidence",
    ]
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key) for key in fieldnames})
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=None)
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument("--blender-path", default=None)
    parser.add_argument("--template-id", default="standard_humanoid_18")
    parser.add_argument("--samples", default="", help="comma separated sample ids")
    args = parser.parse_args(argv)
    selected = [item.strip() for item in str(args.samples).split(",") if item.strip()] or None
    report = run_calibration_baseline(
        args.repo_root, args.output_dir, blender_path=args.blender_path,
        template_id=args.template_id, sample_ids=selected,
    )
    print("RIG_CALIBRATION_BASELINE_OK " + json.dumps({
        "samples": report["summary"]["sample_count"],
        "quantile_joint_count": report["summary"]["quantile_joint_count"],
        "overall": report["summary"]["overall"],
        "provisional_status": report["provisional_reference_result"]["status"],
        "hard_gate_applied": report["hard_gate_applied"],
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
