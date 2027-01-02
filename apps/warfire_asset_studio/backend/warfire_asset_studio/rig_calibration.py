"""Reproducible pre-bind rig calibration, annotation baseline and gating.

This module is deliberately pure Python (no Blender dependency at import time)
so it can be used by the local API, by unit tests, and inside Blender adapters.
It owns three related pieces:

* a reproducible front/side joint-annotation baseline with per-joint error
  quantiles and *unapproved provisional* reference lines;
* validation/assessment of user-editable pre-bind joint markers; and
* server-side helpers for calibration drafts and the rig precondition gate.

The GPT audit trial references (median <= 1% height and P95 <= 2% height) are
reported as ``provisional_reference`` only and are never product gates.
"""
from __future__ import annotations

import argparse
import copy
import csv
import hashlib
import json
import math
import os
import shutil
import statistics
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Sequence

from . import db
from .config import Settings
from .environment import effective_tool_path, require_verified_blender_runtime
from .glb_inspect import sha256_file
from .subprocess_env import blender_script_command, clean_subprocess_env
from .templates import load_templates, template_by_id

CALIBRATION_RULE_VERSION = "rig-calibration-v1"
CALIBRATION_BASELINE_RULE_VERSION = "rig-calibration-baseline-v1"
PREBIND_RULE_VERSION = "rig-prebind-gate-v2"
PREBIND_LEGACY_RULE_VERSIONS = frozenset({"rig-prebind-gate-v1"})
CALIBRATION_PREVIEW_TOOL = "was_rig_calibration_preview"
CALIBRATION_VIEW_CANVAS = 512
CALIBRATION_VIEW_MARGIN = 32

SIDES = ("L", "R")
CORE_JOINTS = ("shoulder", "elbow", "wrist", "hip", "knee", "ankle")
ALL_JOINTS = ("shoulder", "elbow", "wrist", "finger_tip", "hip", "knee", "ankle", "toe")

# Trial reference lines from the GPT audit.  These are intentionally unapproved:
# no code path may turn them into a product gate before owner/supervisor signoff.
PROVISIONAL_MEDIAN_HEIGHT_RATIO = 0.01
PROVISIONAL_P95_HEIGHT_RATIO = 0.02
PROVISIONAL_REFERENCE: dict[str, Any] = {
    "median_height_ratio_max": PROVISIONAL_MEDIAN_HEIGHT_RATIO,
    "p95_height_ratio_max": PROVISIONAL_P95_HEIGHT_RATIO,
    "approved": False,
    "is_gate": False,
    "status": "provisional_reference_not_a_gate",
    "note": (
        "GPT 审计试行参考线（中位数≤1%身高、P95≤2%身高）仅用于对照；"
        "负责人/监督明确批准前不得作为产品门禁、失败条件或自动阻断阈值。"
    ),
}

# Existing approved R9 anatomical-fit thresholds remain untouched.  The
# pre-bind review threshold below only decides whether a human confirmation is
# requested; it is not a replacement for the R9 publish gate.
LOW_CONFIDENCE_REVIEW_THRESHOLD = 0.75


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _round(value: Any, digits: int = 6) -> float:
    return round(float(value), digits)


def _distance(a: Sequence[float], b: Sequence[float]) -> float:
    return math.sqrt(sum((float(x) - float(y)) ** 2 for x, y in zip(a, b)))


def _quantile(values: Sequence[float], q: float) -> float:
    """Linear-interpolated quantile (numpy default) for a sorted sample."""
    if not values:
        return 0.0
    ordered = sorted(float(v) for v in values)
    if len(ordered) == 1:
        return ordered[0]
    pos = max(0.0, min(1.0, float(q))) * (len(ordered) - 1)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return ordered[lo]
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (pos - lo)


def _is_finite_vec3(value: Any) -> bool:
    return (
        isinstance(value, (list, tuple))
        and len(value) == 3
        and all(
            isinstance(item, (int, float))
            and not isinstance(item, bool)
            and math.isfinite(float(item))
            for item in value
        )
    )


def normalize_markers(raw: Any) -> tuple[dict[str, dict[str, list[float]]], list[str]]:
    """Normalize a marker map and return ``(clean, errors)``.

    Markers are keyed by side (``L``/``R``) and joint name, with world-space
    ``[x, y, z]`` coordinates in the same grounded frame used by the binding
    preview.
    """
    clean: dict[str, dict[str, list[float]]] = {side: {} for side in SIDES}
    errors: list[str] = []
    if not isinstance(raw, dict):
        return clean, ["markers_json_not_object"]
    for side in raw:
        if side not in SIDES:
            errors.append(f"unknown_side:{side}")
    for side in SIDES:
        side_raw = raw.get(side)
        if not isinstance(side_raw, dict):
            continue
        for joint, value in side_raw.items():
            if joint not in ALL_JOINTS:
                errors.append(f"unknown_joint:{side}.{joint}")
                continue
            if not _is_finite_vec3(value):
                errors.append(f"invalid_coordinate:{side}.{joint}")
                continue
            clean[side][joint] = [round(float(item), 6) for item in value]
    return clean, errors


def marker_missing_joints(markers: dict[str, Any]) -> list[str]:
    missing: list[str] = []
    for side in SIDES:
        side_markers = markers.get(side) if isinstance(markers, dict) else {}
        if not isinstance(side_markers, dict):
            side_markers = {}
        for joint in ALL_JOINTS:
            if not _is_finite_vec3(side_markers.get(joint)):
                missing.append(f"{joint}.{side}")
    return missing


def markers_from_fit(fit: dict[str, Any] | None) -> dict[str, dict[str, list[float]]]:
    """Extract editable joint markers from a measured ``rig_fit`` result."""
    result: dict[str, dict[str, list[float]]] = {"L": {}, "R": {}}
    if not isinstance(fit, dict) or str(fit.get("status") or "") not in {"measured", "passed"}:
        return result
    for side in SIDES:
        arms = ((fit.get("arms") or {}).get(side) or {}).get("world") or {}
        legs = ((fit.get("legs") or {}).get(side) or {}).get("world") or {}
        for joint, source in (
            ("shoulder", arms.get("shoulder")), ("elbow", arms.get("elbow")),
            ("wrist", arms.get("wrist")), ("finger_tip", arms.get("tip")),
            ("hip", legs.get("hip")), ("knee", legs.get("knee")),
            ("ankle", legs.get("ankle")), ("toe", legs.get("toe")),
        ):
            if _is_finite_vec3(source):
                result[side][joint] = [round(float(item), 6) for item in source]
    return result


def markers_equal(a: dict[str, Any] | None, b: dict[str, Any] | None, tolerance: float = 1e-4) -> bool:
    for side in SIDES:
        for joint in ALL_JOINTS:
            pa = ((a or {}).get(side) or {}).get(joint)
            pb = ((b or {}).get(side) or {}).get(joint)
            if not _is_finite_vec3(pa) or not _is_finite_vec3(pb):
                return False
            if max(abs(float(pa[i]) - float(pb[i])) for i in range(3)) > tolerance:
                return False
    return True


def world_bones_from_markers(markers: dict[str, Any]) -> dict[str, dict[str, list[float]]]:
    bones: dict[str, dict[str, list[float]]] = {}
    for side in SIDES:
        m = markers.get(side) if isinstance(markers.get(side), dict) else {}
        def p(name: str) -> list[float]:
            value = m.get(name)
            if not _is_finite_vec3(value):
                raise ValueError(f"缺少关节标记 {name}.{side}")
            return [float(value[0]), float(value[1]), float(value[2])]
        shoulder, elbow, wrist, tip = p("shoulder"), p("elbow"), p("wrist"), p("finger_tip")
        hip, knee, ankle, toe = p("hip"), p("knee"), p("ankle"), p("toe")
        bones[f"clavicle.{side}"] = {"tail": shoulder}
        bones[f"upper_arm.{side}"] = {"head": shoulder, "tail": elbow}
        bones[f"forearm.{side}"] = {"head": elbow, "tail": wrist}
        bones[f"hand.{side}"] = {"head": wrist, "tail": tip}
        bones[f"thigh.{side}"] = {"head": hip, "tail": knee}
        bones[f"shin.{side}"] = {"head": knee, "tail": ankle}
        bones[f"foot.{side}"] = {"head": ankle, "tail": toe}
    return bones


def fit_with_markers(
    auto_fit: dict[str, Any] | None,
    markers: dict[str, Any],
    height: float,
) -> dict[str, Any]:
    """Return an anatomical-fit shaped dict using user markers for limb joints."""
    fit = copy.deepcopy(auto_fit) if isinstance(auto_fit, dict) else {
        "rule_version": "rig-anatomical-fit-manual-override",
        "status": "measured",
        "height": _round(height),
        "arms": {},
        "legs": {},
        "world_bones": {},
        "errors": [],
    }
    for side in SIDES:
        m = markers.get(side) if isinstance(markers.get(side), dict) else {}
        arms = fit.setdefault("arms", {}).setdefault(side, {})
        legs = fit.setdefault("legs", {}).setdefault(side, {})
        arms["world"] = {
            "shoulder": m.get("shoulder"), "elbow": m.get("elbow"),
            "wrist": m.get("wrist"), "tip": m.get("finger_tip"),
        }
        legs["world"] = {
            "hip": m.get("hip"), "knee": m.get("knee"),
            "ankle": m.get("ankle"), "toe": m.get("toe"),
        }
        arms.setdefault("confidence", 0.65)
        legs.setdefault("confidence", 0.65)
        arms.setdefault("joint_centerline_deviation_m", {"shoulder": 0.0, "elbow": 0.0, "wrist": 0.0, "tip": 0.0})
        legs.setdefault("joint_centerline_deviation_m", {"hip": 0.0, "knee": 0.0, "ankle": 0.0})
    fit["world_bones"] = world_bones_from_markers(markers)
    fit["status"] = "measured"
    fit["height"] = _round(height)
    fit["manual_markers_applied"] = True
    return fit


def project_point(
    point: Sequence[float],
    *,
    height: float,
    center_x: float,
    center_y: float,
    canvas: int = CALIBRATION_VIEW_CANVAS,
    margin: int = CALIBRATION_VIEW_MARGIN,
) -> dict[str, list[float]]:
    """Project a world point into reproducible front/side pixel coordinates."""
    h = max(float(height), 1e-6)
    scale = (canvas - 2 * margin) / h
    x, y, z = float(point[0]), float(point[1]), float(point[2])
    front = [round(canvas * 0.5 + (x - center_x) * scale, 2), round(canvas - margin - z * scale, 2)]
    side = [round(canvas * 0.5 + (y - center_y) * scale, 2), round(canvas - margin - z * scale, 2)]
    return {"front": front, "side": side}


def annotate_markers(
    markers: dict[str, Any],
    *,
    height: float,
    bounds: dict[str, Any] | None,
    sources: dict[str, Any] | None = None,
) -> dict[str, Any]:
    min_v = (bounds or {}).get("min") or [0.0, 0.0, 0.0]
    max_v = (bounds or {}).get("max") or [0.0, 0.0, float(height)]
    cx = (float(min_v[0]) + float(max_v[0])) * 0.5
    cy = (float(min_v[1]) + float(max_v[1])) * 0.5
    result: dict[str, Any] = {}
    for side in SIDES:
        for joint in ALL_JOINTS:
            point = ((markers or {}).get(side) or {}).get(joint)
            if not _is_finite_vec3(point):
                continue
            meta = ((sources or {}).get(side) or {}).get(joint) or {}
            views = project_point(point, height=height, center_x=cx, center_y=cy)
            result[f"{joint}.{side}"] = {
                "world": [round(float(v), 6) for v in point],
                "front_px": views["front"],
                "side_px": views["side"],
                "views": ["front", "side"],
                "source": str(meta.get("source") or "auto_fit_prediction"),
                "measurement_method": str(meta.get("measurement_method") or "mesh_driven_rig_fit"),
            }
    return result


def _check(code: str, severity: str, message: str, *, joint: str | None = None, recovery: str | None = None) -> dict[str, Any]:
    result: dict[str, Any] = {"code": code, "severity": severity, "message": message}
    if joint:
        result["joint"] = joint
    if recovery:
        result["recovery"] = recovery
    return result


def assess_prebind_calibration(
    auto_markers: dict[str, Any] | None,
    markers: dict[str, Any] | None,
    probe: dict[str, Any] | None,
    *,
    options: dict[str, Any] | None = None,
    views_reviewed: list[str] | None = None,
    user_confirmed: bool = False,
) -> dict[str, Any]:
    """Compute explicit blocker/review reasons for a pre-bind marker draft.

    ``blockers`` require marker/configuration correction before binding.
    ``reviews`` require an explicit human confirmation (or corrections).
    The provisional audit reference lines never participate in either list.
    """
    options = options if isinstance(options, dict) else {}
    probe = probe if isinstance(probe, dict) else {}
    clean, marker_errors = normalize_markers(markers or {})
    auto_clean, _auto_errors = normalize_markers(auto_markers or {})
    blockers: list[dict[str, Any]] = []
    reviews: list[dict[str, Any]] = []
    infos: list[dict[str, Any]] = []
    if marker_errors:
        blockers.append(_check(
            "invalid_markers", "block",
            "关节标记格式无效：" + "、".join(marker_errors[:6]),
            recovery="请重新填写有效的 X/Y/Z 数值标记",
        ))
    missing = marker_missing_joints(clean)
    if missing:
        blockers.append(_check(
            "missing_markers", "block",
            "缺少绑前关节标记：" + "、".join(missing[:8]) + ("…" if len(missing) > 8 else ""),
            recovery="请先在绑前校准中补齐标记或重新运行自动预览",
        ))
    height = float(probe.get("height") or 0.0)
    bounds = probe.get("bounds") if isinstance(probe.get("bounds"), dict) else {}
    min_v = bounds.get("min") if isinstance(bounds.get("min"), list) else None
    max_v = bounds.get("max") if isinstance(bounds.get("max"), list) else None
    if not missing and height > 1e-6:
        # Marker geometry checks (independent of the provisional audit lines).
        for side in SIDES:
            chain = [
                ("shoulder", "elbow"), ("elbow", "wrist"), ("wrist", "finger_tip"),
                ("hip", "knee"), ("knee", "ankle"), ("ankle", "toe"),
            ]
            for a, b in chain:
                pa, pb = clean[side].get(a), clean[side].get(b)
                if _is_finite_vec3(pa) and _is_finite_vec3(pb):
                    length = _distance(pa, pb)
                    if length < 0.012 * height:
                        blockers.append(_check(
                            "overlapping_joints", "block",
                            f"关节标记重叠或距离过近：{a}.{side} ↔ {b}.{side} 仅 {length:.4f} m",
                            joint=f"{a}.{side}", recovery="请把两个关节标记拖开或输入正确坐标",
                        ))
                    elif length > 0.65 * height:
                        reviews.append(_check(
                            "unusual_segment_length", "review",
                            f"骨段标记长度异常：{a}.{side} ↔ {b}.{side} 为 {length:.3f} m",
                            joint=f"{a}.{side}", recovery="请核对正面/侧面关节位置",
                        ))
        for joint in ALL_JOINTS:
            l = clean["L"].get(joint)
            r = clean["R"].get(joint)
            if _is_finite_vec3(l) and _is_finite_vec3(r):
                if float(l[0]) <= float(r[0]):
                    blockers.append(_check(
                        "left_right_conflict", "block",
                        f"左右侧标记疑似颠倒：{joint}.L 的 X 应大于 {joint}.R",
                        joint=f"{joint}.L", recovery="请交换左右标记或重新标注左右侧",
                    ))
                if _distance(l, r) < 0.015 * height:
                    blockers.append(_check(
                        "left_right_overlap", "block",
                        f"左右侧关节重合：{joint}.L 与 {joint}.R 距离 {_distance(l, r):.4f} m",
                        joint=f"{joint}.L", recovery="请核对左右标记",
                    ))
        if min_v and max_v and len(min_v) == 3 and len(max_v) == 3:
            margin = 0.25 * height
            for side in SIDES:
                for joint in ALL_JOINTS:
                    point = clean[side].get(joint)
                    if not _is_finite_vec3(point):
                        continue
                    if (
                        float(point[0]) < float(min_v[0]) - margin or float(point[0]) > float(max_v[0]) + margin
                        or float(point[1]) < float(min_v[1]) - margin or float(point[1]) > float(max_v[1]) + margin
                        or float(point[2]) < -margin or float(point[2]) > float(max_v[2]) + margin
                    ):
                        blockers.append(_check(
                            "marker_out_of_bounds", "block",
                            f"关节标记超出模型包围盒安全范围：{joint}.{side}",
                            joint=f"{joint}.{side}", recovery="请把标记移回模型范围内",
                        ))
        # Proportion review checks based on the actual marker coordinates.
        def chain_len(side: str, names: Sequence[str]) -> float:
            return sum(_distance(clean[side].get(names[i], [0, 0, 0]), clean[side].get(names[i + 1], [0, 0, 0])) for i in range(len(names) - 1))
        arm_l = chain_len("L", ("shoulder", "elbow", "wrist", "finger_tip")) / height
        arm_r = chain_len("R", ("shoulder", "elbow", "wrist", "finger_tip")) / height
        leg_l = chain_len("L", ("hip", "knee", "ankle", "toe")) / height
        leg_r = chain_len("R", ("hip", "knee", "ankle", "toe")) / height
        for label, value in (("L", arm_l), ("R", arm_r)):
            if value < 0.15 or value > 0.60:
                reviews.append(_check(
                    "unusual_arm_proportion", "review",
                    f"手臂标记比例异常：{label} 侧肩→指尖链长/身高 = {value:.3f}",
                    joint=f"shoulder.{label}", recovery="请核对肩、肘、腕、手尖标记",
                ))
        for label, value in (("L", leg_l), ("R", leg_r)):
            if value < 0.30 or value > 0.65:
                reviews.append(_check(
                    "unusual_leg_proportion", "review",
                    f"腿部标记比例异常：{label} 侧髋→脚尖链长/身高 = {value:.3f}",
                    joint=f"hip.{label}", recovery="请核对髋、膝、踝、脚尖标记",
                ))
        shoulder_width = abs(float(clean["L"]["shoulder"][0]) - float(clean["R"]["shoulder"][0])) / height
        hip_width = abs(float(clean["L"]["hip"][0]) - float(clean["R"]["hip"][0])) / height
        if shoulder_width < 0.06 or shoulder_width > 0.45:
            reviews.append(_check(
                "unusual_shoulder_width", "review",
                f"肩宽标记比例异常：{shoulder_width:.3f}×身高",
                joint="shoulder.L", recovery="请核对左右肩标记",
            ))
        if hip_width < 0.03 or hip_width > 0.35:
            reviews.append(_check(
                "unusual_hip_width", "review",
                f"髋宽标记比例异常：{hip_width:.3f}×身高",
                joint="hip.L", recovery="请核对左右髋标记",
            ))
        symmetry_arm = abs(arm_l - arm_r) / max(arm_l, arm_r, 1e-6)
        symmetry_leg = abs(leg_l - leg_r) / max(leg_l, leg_r, 1e-6)
        if max(symmetry_arm, symmetry_leg) > 0.20:
            reviews.append(_check(
                "asymmetric_marker_lengths", "review",
                f"左右肢体标记长度差异较大：臂 {symmetry_arm:.3f} / 腿 {symmetry_leg:.3f}",
                recovery="请交换左右或重新核对双侧关节",
            ))
        mirror_max = 0.0
        for joint in CORE_JOINTS:
            l = clean["L"].get(joint)
            r = clean["R"].get(joint)
            if _is_finite_vec3(l) and _is_finite_vec3(r):
                mirror_max = max(mirror_max, _distance([-float(l[0]), float(l[1]), float(l[2])], r) / height)
        if mirror_max > 0.08:
            reviews.append(_check(
                "asymmetric_mirror_markers", "review",
                f"左右镜像位置偏差较大：{mirror_max:.3f}×身高",
                recovery="请核对左右标记是否镜像对应",
            ))

    fit_status = str(probe.get("fit_status") or "")
    if fit_status and fit_status not in {"measured", "passed"}:
        reviews.append(_check(
            "ambiguous_geometry", "review",
            "源网格肢体轮廓存在歧义或自动拟合未完成："
            + "、".join(str(x) for x in (probe.get("fit_errors") or [])[:3] or ["landmark_profile_unavailable"]),
            recovery="请手工补齐关节标记并确认，或重新检查模型",
        ))
    confidence = probe.get("confidence")
    if confidence is not None:
        try:
            conf_val = float(confidence)
        except (TypeError, ValueError):
            conf_val = 0.0
        if conf_val < LOW_CONFIDENCE_REVIEW_THRESHOLD:
            reviews.append(_check(
                "low_fit_confidence", "review",
                f"自动拟合置信度偏低：{conf_val:.3f} < {LOW_CONFIDENCE_REVIEW_THRESHOLD:.2f}，需要人工核对标记",
                recovery="请核对关节标记并显式确认后继续",
            ))
    try:
        sym_error = float(probe.get("max_symmetry_length_error") or 0.0)
        if sym_error > 0.20:
            reviews.append(_check(
                "asymmetric_auto_fit", "review",
                f"自动拟合左右长度差异较大：{sym_error:.3f}",
                recovery="请核对左右标记与衣摆/肩甲遮挡",
            ))
        mirror_error = float(probe.get("max_mirror_position_error_m") or 0.0) / max(height, 1e-6)
        if mirror_error > 0.03:
            reviews.append(_check(
                "mirror_error_auto_fit", "review",
                f"自动拟合左右镜像偏差较大：{mirror_error:.3f}×身高",
                recovery="请核对左右关节标记",
            ))
        center_dev = float(probe.get("max_joint_centerline_deviation_m") or 0.0) / max(height, 1e-6)
        if center_dev > 0.05:
            reviews.append(_check(
                "centerline_deviation_auto_fit", "review",
                f"关节中心线偏差较大：{center_dev:.3f}×身高",
                recovery="请核对标记并确认",
            ))
        inside_min = float(probe.get("min_segment_inside_ratio") or 1.0)
        if inside_min < 0.85:
            reviews.append(_check(
                "segment_outside_mesh", "review",
                f"部分骨段落在网格外：最小内部比例 {inside_min:.3f}",
                recovery="请把骨段标记移回肢体内部并确认",
            ))
        terminal_ratio = float(probe.get("max_terminal_outside_m") or 0.0) / max(height, 1e-6)
        if terminal_ratio > 0.01:
            reviews.append(_check(
                "terminal_outside_mesh", "review",
                f"手脚末端标记超出网格：{terminal_ratio:.3f}×身高",
                recovery="请把末端标记移回网格边缘",
            ))
    except (TypeError, ValueError):
        pass
    anatomical_errors = [str(item) for item in (probe.get("anatomical_errors") or []) if str(item)]
    if anatomical_errors:
        reviews.append(_check(
            "auto_anatomical_warning", "review",
            "解剖贴合度自动检查有提示：" + "；".join(anatomical_errors[:3]),
            recovery="请核对关节标记并显式确认",
        ))
    manual_changed = bool(auto_clean and clean and not markers_equal(auto_clean, clean))
    if manual_changed:
        infos.append(_check(
            "manual_markers_changed", "info",
            "已应用人工修改的关节标记；自动拟合结果仅作为对照",
        ))
    evidence = options.get("views_reviewed")
    reviewed = views_reviewed if views_reviewed is not None else evidence
    if not isinstance(reviewed, list):
        reviewed = []
    reviewed_set = {str(item).lower() for item in reviewed}
    if manual_changed and not {"front", "side"}.issubset(reviewed_set):
        reviews.append(_check(
            "missing_required_views", "review",
            "人工修改了关节标记，但尚未核对正面与侧面视图",
            recovery="请切换正面/侧面视图核对标记，或显式确认后继续",
        ))
    mesh_stats = probe.get("mesh_stats") if isinstance(probe.get("mesh_stats"), dict) else {}
    if int(mesh_stats.get("vertex_count") or 0) > 200000 or int(mesh_stats.get("mesh_count") or 1) > 4:
        reviews.append(_check(
            "complex_mesh_source", "review",
            f"源网格较复杂/多壳体（{mesh_stats.get('vertex_count')} 顶点 / {mesh_stats.get('mesh_count')} 网格），"
            "衣摆、肩甲、袖口可能影响自动标记",
            recovery="请核对正侧视图标记并确认",
        ))
    blockers_unique: list[dict[str, Any]] = []
    seen: set[tuple[str, str | None]] = set()
    for item in blockers:
        key = (str(item.get("code")), item.get("joint"))
        if key in seen:
            continue
        seen.add(key)
        blockers_unique.append(item)
    reviews_unique: list[dict[str, Any]] = []
    seen = set()
    for item in reviews:
        key = (str(item.get("code")), item.get("joint"))
        if key in seen:
            continue
        seen.add(key)
        reviews_unique.append(item)
    blocked = bool(blockers_unique)
    requires_confirmation = bool(reviews_unique)
    confirmed = bool(user_confirmed)
    # Until the owner explicitly approves a high-confidence auto-accept path,
    # every non-blocked draft requires a real human confirmation.  A clean
    # automatic fit is only "ready to review"; it is never implicitly
    # confirmed and resolve_draft_for_pipeline() must preserve user_confirmed.
    can_bind = (not blocked) and confirmed
    if blocked:
        status = "blocked"
    elif confirmed:
        status = "confirmed"
    elif requires_confirmation:
        status = "needs_confirmation"
    else:
        status = "ready"
    recovery = None
    if blockers_unique:
        first = blockers_unique[0]
        recovery = {"code": first["code"], "label": str(first.get("recovery") or "修正关节标记"), "route": "/model/rigging", "action": "edit_prebind_calibration"}
    elif not confirmed:
        first = reviews_unique[0] if reviews_unique else {}
        recovery = {
            "code": str(first.get("code") or "manual_confirmation_required"),
            "label": str(first.get("recovery") or "请核对正侧视图、左右侧与关节标记，勾选人工确认后继续绑定"),
            "route": "/model/rigging",
            "action": "confirm_prebind_calibration",
        }
    return {
        "rule_version": PREBIND_RULE_VERSION,
        "status": status,
        "blocked": blocked,
        "requires_confirmation": requires_confirmation,
        "manual_confirmation_required": (not blocked) and (not confirmed),
        "user_confirmed": confirmed,
        "auto_accepted": False,
        "can_bind": can_bind,
        "markers_complete": not missing and not marker_errors,
        "manual_markers_changed": manual_changed,
        "views_reviewed": sorted(reviewed_set & {"front", "side"}),
        "blockers": blockers_unique,
        "reviews": reviews_unique,
        "checks": blockers_unique + reviews_unique + infos,
        "recovery": recovery,
        "confidence": probe.get("confidence"),
        "provisional_reference": copy.deepcopy(PROVISIONAL_REFERENCE),
    }


def _apply_preview_options_stale(
    assessment: dict[str, Any],
    probe: dict[str, Any],
    options: dict[str, Any],
) -> dict[str, Any]:
    """Apply the current geometry-option freshness gate to an assessment."""
    preview_options = probe.get("options") if isinstance(probe.get("options"), dict) else None
    if preview_options is None:
        return assessment
    changed_preview_keys = [
        key for key in ("auto_ground", "target_height", "template_id")
        if key in preview_options and preview_options.get(key) != options.get(key)
    ]
    if not changed_preview_keys:
        return assessment
    if any(str(item.get("code")) == "preview_options_stale" for item in (assessment.get("blockers") or [])):
        return assessment
    check = _check(
        "preview_options_stale", "block",
        "接地、目标身高或模板已修改，必须重新生成绑前预览后才能绑定",
        recovery="请点击“重新预览标记”以当前选项重新计算关节标记",
    )
    assessment["blockers"] = [check, *list(assessment.get("blockers") or [])]
    assessment["blocked"] = True
    assessment["can_bind"] = False
    assessment["status"] = "blocked"
    assessment["manual_confirmation_required"] = False
    assessment["recovery"] = {
        "code": check["code"], "label": check["recovery"],
        "route": "/model/rigging", "action": "repreview_prebind_calibration",
    }
    return assessment


def _recompute_draft_assessment(draft: dict[str, Any]) -> dict[str, Any]:
    """Re-evaluate a persisted draft with the current pre-bind rule semantics.

    Persisted assessment JSON is evidence, never authority: drafts written by
    older releases may carry the legacy high-confidence ``can_bind=true``
    while the human confirmation fields are still false.  Recompute from the
    raw server-stored markers, probe, geometry options and reviewed views.
    """
    markers = draft.get("markers") if isinstance(draft.get("markers"), dict) else {}
    auto_markers = draft.get("auto_markers") if isinstance(draft.get("auto_markers"), dict) else {}
    probe = draft.get("probe") if isinstance(draft.get("probe"), dict) else {}
    options = draft.get("options") if isinstance(draft.get("options"), dict) else {}
    views = draft.get("views_reviewed") if isinstance(draft.get("views_reviewed"), list) else []
    assessment = assess_prebind_calibration(
        auto_markers,
        markers,
        probe,
        options=options,
        views_reviewed=[str(item) for item in views],
        user_confirmed=bool(draft.get("user_confirmed")),
    )
    return _apply_preview_options_stale(assessment, probe, options)


def _draft_provenance_issues(draft: dict[str, Any], recomputed: dict[str, Any]) -> list[str]:
    """Return stable fail-closed provenance defects for a persisted draft."""
    issues: list[str] = []
    stored = draft.get("assessment") if isinstance(draft.get("assessment"), dict) else {}
    stored_rule = str(stored.get("rule_version") or "")
    if stored_rule != PREBIND_RULE_VERSION and stored_rule not in PREBIND_LEGACY_RULE_VERSIONS:
        issues.append(f"rule_version_unknown:{stored_rule or 'missing'}")
    raw_top = draft.get("user_confirmed")
    if isinstance(raw_top, bool):
        top_confirmed = raw_top
        top_valid = True
    elif isinstance(raw_top, int) and raw_top in (0, 1):
        top_confirmed = bool(raw_top)
        top_valid = True
    else:
        top_confirmed = bool(raw_top)
        top_valid = False
    if not top_valid:
        issues.append("draft_user_confirmed_invalid")
    stored_user_raw = stored.get("user_confirmed")
    if not isinstance(stored_user_raw, bool):
        issues.append("assessment_user_confirmed_missing")
        stored_user = False
    else:
        stored_user = stored_user_raw
        if top_confirmed != stored_user:
            issues.append("user_confirmed_mismatch")
    stored_status = str(stored.get("status") or "")
    recomputed_status = str(recomputed.get("status") or "")
    if stored_status != recomputed_status:
        issues.append(f"status_mismatch:{stored_status or 'missing'}!={recomputed_status or 'missing'}")
    if top_confirmed:
        if stored_status != "confirmed":
            issues.append("confirmed_status_mismatch")
        if stored.get("blocked") is not False:
            issues.append("confirmed_blocked_flag_mismatch")
        if stored.get("can_bind") is not True:
            issues.append("confirmed_can_bind_flag_mismatch")
    else:
        if stored_status == "confirmed":
            issues.append("unconfirmed_status_confirmed")
        # 4.0 wrote can_bind=true for unconfirmed high-confidence drafts. That
        # stale flag is intentionally ignored; the current recomputation above
        # yields can_bind=false and validate_draft_for_binding returns
        # prebind_confirmation_required (not a provenance error).
    return issues


def _authoritative_draft_assessment(draft: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Return the current assessment plus any persisted provenance conflicts."""
    persisted_status = str(draft.get("status") or "")
    stored = draft.get("assessment") if isinstance(draft.get("assessment"), dict) else {}
    if persisted_status in {"cancelled", "superseded"}:
        # Terminal drafts are never bindable and validation rejects them before
        # reaching this helper.  Cancelling clears user_confirmed, so comparing
        # it with the last persisted assessment would fabricate a provenance
        # conflict; keep the pre-4.2 public payload instead.
        return copy.deepcopy(stored), []
    recomputed = _recompute_draft_assessment(draft)
    issues = _draft_provenance_issues(draft, recomputed)
    if issues:
        assessment = copy.deepcopy(recomputed)
        detail = "、".join(dict.fromkeys(issues))
        conflict = _check(
            "prebind_provenance_conflict", "block",
            "绑前校准草稿的旧版确认记录与当前规则不一致（" + detail + "），必须重新打开校准并由用户再次显式确认",
            recovery="请重新打开绑前校准，核对正侧视图与关节标记后显式确认；禁止沿用相互矛盾或旧语义的确认记录",
        )
        assessment["blockers"] = [conflict, *list(assessment.get("blockers") or [])]
        assessment["blocked"] = True
        assessment["can_bind"] = False
        assessment["status"] = "blocked"
        assessment["manual_confirmation_required"] = False
        assessment["recovery"] = {
            "code": "prebind_provenance_conflict",
            "label": conflict["recovery"],
            "route": "/model/rigging",
            "action": "confirm_prebind_calibration",
        }
        return assessment, issues
    if stored.get("rule_version") and stored.get("rule_version") != PREBIND_RULE_VERSION:
        assessment = copy.deepcopy(recomputed)
        assessment["checks"] = [
            _check(
                "legacy_assessment_recomputed", "info",
                f"旧版 {stored.get('rule_version')} 评估已按当前 {PREBIND_RULE_VERSION} 规则重新核验；原始确认记录未被改写",
            ),
            *list(assessment.get("checks") or []),
        ]
        return assessment, []
    return recomputed, []


def _compact_assessment(assessment: dict[str, Any]) -> dict[str, Any]:
    return {
        "rule_version": assessment.get("rule_version"),
        "status": assessment.get("status"),
        "blocked": bool(assessment.get("blocked")),
        "requires_confirmation": bool(assessment.get("requires_confirmation")),
        "manual_confirmation_required": bool(assessment.get("manual_confirmation_required")),
        "user_confirmed": bool(assessment.get("user_confirmed")),
        "auto_accepted": bool(assessment.get("auto_accepted", False)),
        "can_bind": bool(assessment.get("can_bind")),
        "markers_complete": bool(assessment.get("markers_complete")),
        "manual_markers_changed": bool(assessment.get("manual_markers_changed")),
        "views_reviewed": list(assessment.get("views_reviewed") or []),
        "blockers": list(assessment.get("blockers") or []),
        "reviews": list(assessment.get("reviews") or []),
        "recovery": assessment.get("recovery"),
        "confidence": assessment.get("confidence"),
        "provisional_reference": copy.deepcopy(PROVISIONAL_REFERENCE),
    }


def _provisional_comparison(median_ratio: float, p95_ratio: float) -> dict[str, Any]:
    return {
        "median_height_ratio": _round(median_ratio, 8),
        "p95_height_ratio": _round(p95_ratio, 8),
        "median_reference_max": PROVISIONAL_MEDIAN_HEIGHT_RATIO,
        "p95_reference_max": PROVISIONAL_P95_HEIGHT_RATIO,
        "median_within_provisional_reference": bool(median_ratio <= PROVISIONAL_MEDIAN_HEIGHT_RATIO),
        "p95_within_provisional_reference": bool(p95_ratio <= PROVISIONAL_P95_HEIGHT_RATIO),
        "approved": False,
        "is_gate": False,
        "status": "provisional_reference_not_a_gate",
    }


def _pixel_to_world_placeholder() -> None:
    return None


def calibration_annotations_path(repo_root: Path | None = None) -> Path:
    root = (repo_root or Path(__file__).resolve().parents[4]).resolve()
    return root / "apps" / "warfire_asset_studio" / "resources" / "rig_calibration_annotations.json"


def _status_payload(*, success: bool, code: str = "", message: str = "", **extra: Any) -> dict[str, Any]:
    return {"ok": success, "code": code, "message": message, **extra}


def run_calibration_preview(
    settings: Settings,
    *,
    asset_id: str,
    asset_version: str,
    source_glb: Path,
    template_id: str,
    auto_ground: bool = True,
    target_height: float | None = None,
    facing: str = "front",
    draft_id: str = "",
) -> dict[str, Any]:
    """Run the real Blender preview fit on a workspace copy (no publishing)."""
    if str(facing or "front").lower() not in {"front", "back"}:
        raise ValueError("facing 必须是 front 或 back")
    require_verified_blender_runtime(settings)
    blender_path = effective_tool_path(settings, "blender_path")
    workspace = settings.workspace_root.resolve()
    draft_dir = workspace / "rig_calibration" / (draft_id or db.new_id("cal"))
    draft_dir.mkdir(parents=True, exist_ok=True)
    copy_path = draft_dir / "source_copy.glb"
    shutil.copy2(source_glb, copy_path)
    source_sha = sha256_file(source_glb)
    if sha256_file(copy_path) != source_sha:
        raise RuntimeError("校准源副本 SHA-256 与源 GLB 不一致")
    report_path = draft_dir / "calibration_preview.json"
    config_path = draft_dir / "calibration_preview_config.json"
    template = template_by_id(template_id, settings.templates_path)
    config = {
        "input_glb": str(copy_path),
        "report_json": str(report_path),
        "template": template,
        "auto_ground": bool(auto_ground),
        "target_height": target_height,
        "facing": str(facing or "front"),
        "source_sha256": source_sha,
        "asset_id": asset_id,
        "asset_version": asset_version,
        "template_id": template_id,
        "rule_version": CALIBRATION_RULE_VERSION,
    }
    config_path.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    script = Path(__file__).resolve().parent / "blender_scripts" / "rig_calibration_preview.py"
    proc = subprocess.run(
        blender_script_command(str(blender_path), str(script), "--", "--config", str(config_path)),
        cwd=str(draft_dir), text=True, capture_output=True, timeout=180,
        env=clean_subprocess_env(temp_dir=draft_dir / "tmp"),
    )
    (draft_dir / "blender_calibration_stdout.log").write_text(proc.stdout or "", encoding="utf-8")
    (draft_dir / "blender_calibration_stderr.log").write_text(proc.stderr or "", encoding="utf-8")
    if not report_path.is_file():
        raise RuntimeError("Blender 校准预览未生成报告: " + ((proc.stderr or proc.stdout or "").strip()[-800:]))
    report = json.loads(report_path.read_text(encoding="utf-8"))
    if proc.returncode != 0 or not report.get("ok"):
        raise RuntimeError(str(report.get("error") or proc.stderr or proc.stdout or "Blender 校准预览失败")[-1200:])
    if sha256_file(source_glb) != source_sha or sha256_file(copy_path) != source_sha:
        raise RuntimeError("校准预览期间源 GLB 或临时副本发生变化")
    report["report_path"] = report_path
    report["copy_path"] = copy_path
    report["draft_dir"] = draft_dir
    report["source_sha256"] = source_sha
    return report


def _draft_dir(settings: Settings, draft_id: str) -> Path:
    return settings.workspace_root.resolve() / "rig_calibration" / draft_id


def prepare_draft(
    settings: Settings,
    *,
    asset: dict[str, Any],
    version: dict[str, Any],
    version_name: str,
    template_id: str,
    auto_ground: bool = True,
    target_height: float | None = None,
    facing: str = "front",
) -> dict[str, Any]:
    source_glb = Path(str(version.get("glb_path") or ""))
    if not source_glb.is_file():
        raise ValueError("资产源版本没有可用 GLB")
    if str(asset.get("kind") or "").lower() in {"building", "static", "environment"}:
        raise ValueError("静态建筑/环境资产无需绑骨校准")
    draft_id = db.new_id("cal")
    report = run_calibration_preview(
        settings, asset_id=str(asset["id"]), asset_version=version_name,
        source_glb=source_glb, template_id=template_id, auto_ground=auto_ground,
        target_height=target_height, facing=facing, draft_id=draft_id,
    )
    auto_markers, _ = normalize_markers(report.get("auto_markers") or {})
    options = {
        "auto_ground": bool(auto_ground),
        "target_height": target_height,
        "facing": str(facing or "front"),
        "template_id": template_id,
    }
    probe = {
        "fit_status": report.get("fit_status"),
        "fit_errors": report.get("fit_errors") or [],
        "confidence": report.get("confidence"),
        "anatomical_errors": report.get("anatomical_errors") or [],
        "max_terminal_outside_m": report.get("max_terminal_outside_m"),
        "min_segment_inside_ratio": report.get("min_segment_inside_ratio"),
        "max_joint_centerline_deviation_m": report.get("max_joint_centerline_deviation_m"),
        "max_symmetry_length_error": report.get("max_symmetry_length_error"),
        "max_mirror_position_error_m": report.get("max_mirror_position_error_m"),
        "height": report.get("height"),
        "bounds": report.get("bounds"),
        "mesh_stats": report.get("mesh_stats") or {},
        "mesh_silhouette": report.get("mesh_silhouette") or {},
        # Used to reject a draft whose editable geometry options changed
        # without a fresh Blender preview.
        "options": copy.deepcopy(options),
    }
    assessment = assess_prebind_calibration(
        auto_markers, auto_markers, probe, options=options, views_reviewed=[],
        user_confirmed=False,
    )
    report_rel = report["report_path"].resolve().relative_to(settings.workspace_root.resolve()).as_posix()
    report_sha = sha256_file(Path(report["report_path"]))
    draft = db.create_rig_calibration_draft(
        settings,
        draft_id=draft_id,
        asset_id=str(asset["id"]),
        asset_version=version_name,
        source_sha256=str(report["source_sha256"]),
        source_bytes=source_glb.stat().st_size,
        template_id=template_id,
        options=options,
        auto_markers=auto_markers,
        markers=auto_markers,
        probe=probe,
        assessment=assessment,
        report_path=report_rel,
        report_sha256=report_sha,
    )
    return draft_public(draft)


def draft_public(draft: dict[str, Any]) -> dict[str, Any]:
    markers = draft.get("markers") if isinstance(draft.get("markers"), dict) else {}
    auto_markers = draft.get("auto_markers") if isinstance(draft.get("auto_markers"), dict) else {}
    probe = draft.get("probe") if isinstance(draft.get("probe"), dict) else {}
    assessment, provenance_issues = _authoritative_draft_assessment(draft)
    bounds = probe.get("bounds") if isinstance(probe.get("bounds"), dict) else {}
    height = float(probe.get("height") or 0.0)
    return {
        **draft,
        "views": {
            "canvas": CALIBRATION_VIEW_CANVAS,
            "margin": CALIBRATION_VIEW_MARGIN,
            "front_basis": "x,z",
            "side_basis": "y,z",
            "auto": annotate_markers(auto_markers, height=height, bounds=bounds) if height > 0 else {},
            "current": annotate_markers(markers, height=height, bounds=bounds) if height > 0 else {},
        },
        "assessment": _compact_assessment(assessment) if assessment else assessment,
        "provenance_conflict": list(provenance_issues),
        "stored_assessment_rule_version": str((draft.get("assessment") or {}).get("rule_version") or "") if isinstance(draft.get("assessment"), dict) else "",
        "provisional_reference": copy.deepcopy(PROVISIONAL_REFERENCE),
    }


def update_draft(
    settings: Settings,
    *,
    draft: dict[str, Any],
    markers: Any = None,
    options: dict[str, Any] | None = None,
    views_reviewed: list[str] | None = None,
    user_confirmed: bool | None = None,
    revision: int | None = None,
) -> dict[str, Any]:
    if revision is None:
        raise ValueError("绑前校准草稿更新必须提供 revision，以防止陈旧页面覆盖新标记")
    try:
        expected_revision = int(revision)
    except (TypeError, ValueError) as exc:
        raise ValueError("绑前校准草稿 revision 必须是整数") from exc
    if expected_revision != int(draft.get("revision") or 0):
        raise ValueError("绑前校准草稿已被更新，请刷新后再保存")
    if str(draft.get("status") or "") in {"cancelled", "superseded"}:
        raise ValueError("绑前校准草稿已取消或失效")
    merged_options = dict(draft.get("options") or {})
    if options is not None:
        if not isinstance(options, dict):
            raise ValueError("校准选项必须是对象")
        for key in options:
            if key not in {"auto_ground", "target_height", "template_id", "note", "facing"}:
                raise ValueError(f"未知绑前校准选项: {key}")
        if "auto_ground" in options:
            if not isinstance(options["auto_ground"], bool):
                raise ValueError("auto_ground 必须是布尔值")
            merged_options["auto_ground"] = options["auto_ground"]
        if "facing" in options:
            facing = str(options["facing"] or "").lower()
            if facing not in {"front", "back"}:
                raise ValueError("facing 必须是 front 或 back")
            merged_options["facing"] = facing
        if "target_height" in options:
            raw_height = options["target_height"]
            if raw_height is None:
                merged_options["target_height"] = None
            else:
                try:
                    numeric_height = float(raw_height)
                except (TypeError, ValueError) as exc:
                    raise ValueError("target_height 必须是数字或 null") from exc
                if not math.isfinite(numeric_height) or numeric_height <= 0.05 or numeric_height > 10.0:
                    raise ValueError("target_height 必须在 0.05–10.0 m 之间")
                merged_options["target_height"] = numeric_height
        if "template_id" in options:
            template_id = str(options["template_id"] or "").strip()
            if not template_id:
                raise ValueError("template_id 不能为空")
            merged_options["template_id"] = template_id
        if "note" in options:
            if not isinstance(options["note"], str) or len(options["note"]) > 500:
                raise ValueError("note 必须是不超过 500 字的字符串")
            merged_options["note"] = options["note"]
    merged_views = list(draft.get("views_reviewed") or [])
    if views_reviewed is not None:
        if not isinstance(views_reviewed, list):
            raise ValueError("views_reviewed 必须是数组")
        merged_views = sorted({str(item).lower() for item in views_reviewed if str(item).lower() in {"front", "side"}})
    raw_markers = draft.get("markers") if markers is None else markers
    clean_markers, marker_errors = normalize_markers(raw_markers or {})
    if marker_errors:
        raise ValueError("关节标记格式无效：" + "、".join(marker_errors[:6]))
    auto_markers = draft.get("auto_markers") if isinstance(draft.get("auto_markers"), dict) else {}
    probe = draft.get("probe") if isinstance(draft.get("probe"), dict) else {}
    # Any geometry/annotation mutation invalidates a prior confirmation unless
    # the caller explicitly confirms the new state in this request.
    geometry_changed = (
        markers is not None
        or (options is not None and any(key in options for key in ("facing", "auto_ground", "target_height", "template_id")))
        or views_reviewed is not None and sorted(merged_views) != sorted(draft.get("views_reviewed") or [])
    )
    if user_confirmed is None:
        confirmed = bool(draft.get("user_confirmed")) and not geometry_changed
    else:
        confirmed = bool(user_confirmed)
    assessment = assess_prebind_calibration(
        auto_markers, clean_markers, probe, options=merged_options,
        views_reviewed=merged_views, user_confirmed=confirmed,
    )
    assessment = _apply_preview_options_stale(assessment, probe, merged_options)
    if assessment.get("blocked") and confirmed:
        # A blocked draft cannot carry an effective human confirmation.
        # Persisting user_confirmed=true together with a blocked assessment
        # would itself be a contradictory record, so record the attempt as
        # unconfirmed and let the current rules surface the real blocker.
        confirmed = False
        assessment = assess_prebind_calibration(
            auto_markers, clean_markers, probe, options=merged_options,
            views_reviewed=merged_views, user_confirmed=False,
        )
        assessment = _apply_preview_options_stale(assessment, probe, merged_options)
    try:
        updated = db.update_rig_calibration_draft(
            settings,
            str(draft["id"]),
            expected_revision=expected_revision,
            markers=clean_markers,
            options=merged_options,
            views_reviewed=merged_views,
            user_confirmed=confirmed,
            assessment=assessment,
            revision=expected_revision + 1,
            confirmed_at=_now() if confirmed and not assessment.get("blocked") else None,
        )
    except db.StaleRevisionError as exc:
        raise ValueError("绑前校准草稿已被更新，请刷新后再保存") from exc
    return draft_public(updated)


def cancel_draft(settings: Settings, draft: dict[str, Any]) -> dict[str, Any]:
    updated = db.update_rig_calibration_draft(
        settings, str(draft["id"]), status="cancelled", user_confirmed=False,
        revision=int(draft.get("revision") or 0) + 1,
    )
    return draft_public(updated)


def binding_draft_gate(
    settings: Settings,
    *,
    source_has_skin: bool,
    asset_id: str,
    asset_version: str,
    source_glb: Path,
    template_id: str | None,
    draft_id: str | None,
) -> dict[str, Any]:
    """Single authority for pre-bind draft requirements on public rig paths.

    Existing skinned assets keep the legacy reuse/rebind path and do not need
    a pre-bind draft.  Every unskinned create path must carry a server draft
    that matches the actual source content, template, assessment and explicit
    user confirmation.
    """
    if source_has_skin:
        return _status_payload(success=True, code="existing_skin_reuse", message="")
    draft = str(draft_id or "").strip()
    if not draft:
        return _status_payload(
            success=False,
            code="prebind_calibration_draft_required",
            message="无骨架模型必须先经过服务端绑前校准并由用户显式确认；请回到骨骼蒙皮页生成、核对并确认关节标记后再绑定",
            recovery={
                "label": "回到绑前校准生成、核对并确认关节标记",
                "route": "/model/rigging",
                "action": "open_prebind_calibration",
            },
        )
    try:
        source_sha256 = sha256_file(source_glb)
        source_bytes = int(source_glb.stat().st_size)
    except OSError:
        return _status_payload(
            success=False,
            code="prebind_calibration_source_missing",
            message="当前源版本没有可读取的 GLB，无法校验绑前校准草稿",
            recovery={
                "label": "返回资产库重新选择有效的源版本",
                "route": "/library",
                "action": "select_asset",
            },
        )
    return validate_draft_for_binding(
        settings,
        draft_id=draft,
        asset_id=asset_id,
        asset_version=asset_version,
        source_sha256=source_sha256,
        source_bytes=source_bytes,
        template_id=template_id,
    )


def validate_draft_for_binding(
    settings: Settings,
    *,
    draft_id: str,
    asset_id: str,
    asset_version: str,
    source_sha256: str,
    source_bytes: int,
    template_id: str | None = None,
) -> dict[str, Any]:
    draft = db.get_rig_calibration_draft(settings, str(draft_id or ""))
    if not draft:
        return _status_payload(success=False, code="prebind_calibration_missing", message="绑前校准草稿不存在，请重新打开绑前校准")
    if str(draft.get("asset_id") or "") != str(asset_id) or str(draft.get("asset_version") or "") != str(asset_version):
        return _status_payload(success=False, code="prebind_calibration_version_mismatch", message="绑前校准草稿不属于当前资产版本")
    if str(draft.get("source_sha256") or "") != str(source_sha256) or int(draft.get("source_bytes") or -1) != int(source_bytes):
        return _status_payload(success=False, code="prebind_calibration_sha_mismatch", message="当前版本 GLB 内容已变化，绑前校准草稿失效")
    if str(draft.get("status") or "") in {"cancelled", "superseded"}:
        return _status_payload(success=False, code="prebind_calibration_cancelled", message="绑前校准已取消，请重新预览标记")
    if template_id and str(draft.get("template_id") or "") != str(template_id):
        return _status_payload(success=False, code="prebind_calibration_template_mismatch", message="绑前校准模板与当前绑定模板不一致")
    assessment, provenance_issues = _authoritative_draft_assessment(draft)
    current_draft = {**draft, "assessment": assessment}
    if provenance_issues:
        return _status_payload(
            success=False,
            code="prebind_provenance_conflict",
            message="绑前校准草稿的旧版确认记录与当前规则不一致，必须重新打开校准并显式确认",
            assessment=_compact_assessment(assessment),
            draft=current_draft,
            provenance_conflict=list(provenance_issues),
            recovery={
                "code": "prebind_provenance_conflict",
                "label": "回到绑前校准重新核对并显式确认标记",
                "route": "/model/rigging",
                "action": "confirm_prebind_calibration",
            },
        )
    if assessment.get("blocked"):
        first = (assessment.get("blockers") or [{}])[0]
        return _status_payload(
            success=False, code=str(first.get("code") or "prebind_markers_blocked"),
            message=str(first.get("message") or "绑前关节标记需要修正"),
            assessment=_compact_assessment(assessment),
            draft=current_draft,
            recovery={"label": str(first.get("recovery") or "修正关节标记"), "route": "/model/rigging", "action": "edit_prebind_calibration"},
        )
    if (
        not assessment.get("can_bind")
        or not bool(draft.get("user_confirmed"))
        or not bool(assessment.get("user_confirmed"))
    ):
        first = (assessment.get("reviews") or [{}])[0]
        return _status_payload(
            success=False, code="prebind_confirmation_required",
            message=str(first.get("message") or "绑前校准草稿尚未完成人工确认；请核对正侧视图与关节标记并勾选人工确认"),
            assessment=_compact_assessment(assessment),
            draft=current_draft,
            recovery={
                "code": "manual_confirmation_required",
                "label": "回到绑前校准核对并勾选人工确认",
                "route": "/model/rigging",
                "action": "confirm_prebind_calibration",
            },
        )
    return _status_payload(success=True, code="prebind_ready", message="", draft=current_draft, assessment=assessment)


def resolve_draft_for_pipeline(
    settings: Settings,
    *,
    draft_id: str,
    asset_id: str,
    asset_version: str,
    source_sha256: str,
    source_bytes: int,
    template_id: str | None = None,
) -> dict[str, Any]:
    result = validate_draft_for_binding(
        settings, draft_id=draft_id, asset_id=asset_id, asset_version=asset_version,
        source_sha256=source_sha256, source_bytes=source_bytes, template_id=template_id,
    )
    if not result.get("ok"):
        raise RuntimeError(f"{result.get('code')}: {result.get('message')}")
    draft = result["draft"]
    markers, errors = normalize_markers(draft.get("markers") or {})
    if errors:
        raise RuntimeError("prebind_markers_invalid: " + "、".join(errors[:4]))
    assessment = result.get("assessment") or {}
    user_confirmed = bool(draft.get("user_confirmed"))
    if not user_confirmed or not bool(assessment.get("user_confirmed")):
        raise RuntimeError("prebind_confirmation_required: 绑前校准草稿尚未由用户显式确认")
    return {
        "draft": draft,
        "markers": markers,
        "options": draft.get("options") or {},
        "assessment": assessment,
        "user_confirmed": user_confirmed,
        "auto_accepted": False,
        "views_reviewed": list(draft.get("views_reviewed") or []),
    }


def compact_bind_report(prebind: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(prebind, dict):
        return {}
    return {
        "rule_version": prebind.get("rule_version"),
        "status": prebind.get("status"),
        "blocked": bool(prebind.get("blocked")),
        "requires_confirmation": bool(prebind.get("requires_confirmation")),
        "manual_confirmation_required": bool(prebind.get("manual_confirmation_required")),
        "user_confirmed": bool(prebind.get("user_confirmed")),
        "auto_accepted": bool(prebind.get("auto_accepted", False)),
        "can_bind": bool(prebind.get("can_bind")),
        "markers_complete": bool(prebind.get("markers_complete")),
        "manual_markers_changed": bool(prebind.get("manual_markers_changed")),
        "views_reviewed": list(prebind.get("views_reviewed") or []),
        "blockers": list(prebind.get("blockers") or []),
        "reviews": list(prebind.get("reviews") or []),
        "recovery": prebind.get("recovery"),
        "confidence": prebind.get("confidence"),
        "provisional_reference": copy.deepcopy(PROVISIONAL_REFERENCE),
    }
