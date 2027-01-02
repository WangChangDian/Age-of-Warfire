from __future__ import annotations

import copy
import fcntl
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from contextlib import ExitStack, contextmanager
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from . import asset_governance, batch, db, rig_calibration, skeleton_retarget
from .config import Settings
from .environment import effective_tool_path, require_godot_runtime, require_verified_blender_runtime
from .glb_inspect import (
    attach_rest_record_to_glb,
    infer_rest_record_from_glb,
    inspect_glb,
    recover_rest_record_from_bind_report,
    sha256_file,
    validate_rest_record_against_glb,
)
from .godot_verify import (
    EQUIPMENT_GRIP_DRIFT_LIMIT_M,
    EQUIPMENT_SWITCH_HAND_RELEASE_MIN_M,
    GODOT_ANIMATION_VERIFY_RULE_VERSION,
    verify_glb,
)
from .godot_sprite_verify import GODOT_SPRITE_VERIFY_RULE_VERSION, verify_sprite_atlas
from .rest_contract import REST_RULE_VERSION, REST_SCHEMA_VERSION, record_sha256, validate_rest_record
from .subprocess_env import blender_script_command, clean_subprocess_env
from .templates import load_templates, template_by_id

TOOLCHAIN_SIGNATURE = "was-p2-blender53-godot48-r8"
RETARGET_PREVIEW_OPERATION = skeleton_retarget.RETARGET_PREVIEW_OPERATION
RETARGET_ALGORITHM = "skeleton-retarget-preview-v1"
GODOT_DURATION_TOLERANCE_SECONDS = 0.01
EQUIPMENT_ALGORITHM = "apply-equipment-v3-preserve"
ACTION_ALGORITHM = "apply-actions-v3"
RENDER_ALGORITHM = "render-sprites-dual-v1"
MESH_REPAIR_ALGORITHM = "mesh-repair-v1"
WEIGHT_EDIT_ALGORITHM = "weight-edit-v1"
BONE_EDIT_ALGORITHM = "bone-edit-rest-v2"
REST_CONTRACT_VERSION = REST_RULE_VERSION
DERIVED_REST_OPERATIONS = {"equip", "actions", "action", "weight_edit", "mesh_repair", "bone_edit"}
REST_RECORD_OPERATIONS = DERIVED_REST_OPERATIONS | {"rig"}
RIG_PAYLOAD_OPERATIONS = {"rig", "equip", "actions", "action", "weight_edit", "bone_edit"}
RIG_ANATOMICAL_FIT_RULE_VERSION = "rig-anatomical-fit-v1"
WAIT_SECONDS = 0.15


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    tmp = Path(temp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
        dir_fd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)


_ASSET_LOCK_STATE = threading.local()
_ASSET_THREAD_LOCKS: dict[str, threading.RLock] = {}
_ASSET_THREAD_LOCKS_GUARD = threading.Lock()


def _asset_thread_lock(key: str) -> threading.RLock:
    with _ASSET_THREAD_LOCKS_GUARD:
        lock = _ASSET_THREAD_LOCKS.get(key)
        if lock is None:
            lock = threading.RLock()
            _ASSET_THREAD_LOCKS[key] = lock
        return lock


@contextmanager
def _asset_publish_lock(settings: Settings, asset_id: str):
    """Serialize pointer/outbox/DB activation for one asset across threads/processes."""
    lock_dir = settings.workspace_root / "locks"
    lock_dir.mkdir(parents=True, exist_ok=True)
    safe_id = re.sub(r"[^A-Za-z0-9_.-]", "_", str(asset_id)) or "asset"
    lock_path = lock_dir / f"publish-{safe_id}.lock"
    key = str(lock_path.resolve())
    with _asset_thread_lock(key):
        active = getattr(_ASSET_LOCK_STATE, "active", None)
        if active is None:
            active = {}
            _ASSET_LOCK_STATE.active = active
        if key in active:
            active[key] = int(active[key]) + 1
            try:
                yield
            finally:
                active[key] = int(active[key]) - 1
            return
        with lock_path.open("a+b") as handle:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            active[key] = 1
            try:
                yield
            finally:
                active.pop(key, None)
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _safe_file(path: str | Path) -> Path:
    candidate = Path(path).resolve()
    if not candidate.exists():
        raise FileNotFoundError(f"任务输出不存在: {candidate}")
    return candidate


def _fingerprint(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def normalize_params(params: dict[str, Any]) -> dict[str, Any]:
    result = dict(params or {})
    result.setdefault("template_id", "standard_humanoid_18")
    result.setdefault("auto_ground", True)
    result.setdefault("target_height", None)
    result.setdefault("actions", ["elbow_test"])
    result.pop("source_version", None)
    result.pop("preview", None)
    return result


def _normalize_bone_edit_params(params: dict[str, Any]) -> dict[str, Any]:
    """Compatibility wrapper around the shared batch preflight validator."""
    return batch.normalize_bone_edit_params(params)


def resolve_render_action_profile(
    settings: Settings,
    action: str,
    *,
    static: bool,
    requested_loop: bool | None,
) -> dict[str, Any]:
    """Resolve one effective loop policy for API, renderer, cache and playback."""
    if static:
        return {"loop": False, "loop_source": "static", "fps": 1, "duration_seconds": 1.0}
    definition = next(
        (item for item in load_templates(settings.templates_path).get("actions", []) if str(item.get("id")) == action),
        None,
    )
    template_loop = definition.get("loop") if isinstance(definition, dict) and isinstance(definition.get("loop"), bool) else None
    if template_loop is None:
        if requested_loop is None:
            raise ValueError(f"未知外部 GLB 动作 {action!r} 缺少循环语义，必须显式选择 loop=true/false")
        loop = bool(requested_loop)
        source = "explicit"
    else:
        loop = bool(template_loop)
        source = "template"
        if requested_loop is not None and bool(requested_loop) != loop:
            raise ValueError(f"动作 {action!r} 的循环语义由动作模板定义为 loop={str(loop).lower()}，拒绝覆盖为 {str(bool(requested_loop)).lower()}")
    fps = int((definition or {}).get("fps") or 12) if isinstance(definition, dict) else 12
    duration = float((definition or {}).get("duration_seconds") or 0.0) if isinstance(definition, dict) else 0.0
    return {"loop": loop, "loop_source": source, "fps": max(1, fps), "duration_seconds": max(0.0, duration)}


def make_cache_key(
    operation: str,
    source_sha256: str,
    params: dict[str, Any],
    *,
    parent_version: str | None = None,
) -> str:
    raw = dict(params or {})
    raw.pop("source_version", None)
    raw.pop("preview", None)
    if operation == "rig":
        normalized = normalize_params(raw)
    elif operation == "equip":
        normalized = {
            "items": raw.get("items") or raw.get("equipment") or {},
            "allow_empty": bool(raw.get("allow_empty", raw.get("clear_existing", False))),
            # Handwritten timeline events of the preserved source clips are
            # copied onto the derived version; they are part of the cached
            # outcome, so any add/edit/delete must invalidate the cache key.
            "timeline_events": raw.get("timeline_events") or [],
            "algorithm": EQUIPMENT_ALGORITHM,
        }
    elif operation in {"action", "actions"}:
        normalized = {
            "actions": list(raw.get("actions") or []),
            "action_policy": raw.get("action_policy") or raw.get("policy") or "only_missing",
            "allow_replace_manual": bool(raw.get("allow_replace_manual", False)),
            "template_id": raw.get("template_id") or "standard_humanoid_18",
            "definitions": raw.get("definitions") or [],
            # Socket local transforms/bones are an execution dependency: the
            # action baker follows and switches equipment using them.
            "sockets": raw.get("sockets") or [],
            # Manual protection metadata and source action metadata determine
            # should_keep/final action provenance; they must be in the key.
            "manual_ids": sorted(str(x) for x in (raw.get("manual_ids") or [])),
            "source_actions": list(raw.get("source_actions") or []),
            "source_action_metadata": raw.get("source_action_metadata") or [],
            # Only the timeline events of the clips that survive as preserved
            # (not newly generated or replaced) participate in the cache key.
            "timeline_events": raw.get("timeline_events") or [],
            "algorithm": ACTION_ALGORITHM,
        }
    elif operation == "retarget_preview":
        normalized = {
            "actions": sorted(str(item) for item in (raw.get("actions") or [])),
            "mapping_sha256": str(raw.get("mapping_sha256") or ""),
            "rule_version": str(raw.get("rule_version") or skeleton_retarget.RETARGET_RULE_VERSION),
            "correction_version": str(raw.get("correction_version") or skeleton_retarget.RETARGET_CORRECTION_VERSION),
            "algorithm": RETARGET_ALGORITHM,
        }
    elif operation == "render":
        normalized = {**raw, "algorithm": RENDER_ALGORITHM}
    elif operation == "mesh_repair":
        normalized = {
            "fill_holes": bool(raw.get("fill_holes", True)),
            "recalc_normals": bool(raw.get("recalc_normals", False)),
            "decimate": bool(raw.get("decimate", False)),
            "decimate_ratio": float(raw.get("decimate_ratio", 0.5)),
            "max_hole_edges": int(raw.get("max_hole_edges", 64)),
            "algorithm": MESH_REPAIR_ALGORITHM,
        }
    elif operation == "weight_edit":
        normalized = {
            "strokes": [
                {
                    "bone": str(stroke.get("bone") or ""),
                    "center": [float(v) for v in (stroke.get("center") or [])],
                    "radius": float(stroke.get("radius") or 0.0),
                    "strength": float(stroke.get("strength") or 0.0),
                    "mode": str(stroke.get("mode") or "add"),
                    "mesh": str(stroke.get("mesh") or ""),
                }
                for stroke in (raw.get("strokes") or [])
                if isinstance(stroke, dict)
            ],
            "max_influences": 4,
            "algorithm": WEIGHT_EDIT_ALGORITHM,
        }
    elif operation == "bone_edit":
        normalized = {
            **_normalize_bone_edit_params(raw),
            "template_id": str(raw.get("template_id") or ""),
            "template_fingerprint": str(raw.get("template_fingerprint") or ""),
            "algorithm": BONE_EDIT_ALGORITHM,
        }
    else:
        normalized = raw
    payload = {
        "operation": operation,
        "input_artifact_sha256": source_sha256,
        "parent_version": parent_version,
        "params": normalized,
        "toolchain": TOOLCHAIN_SIGNATURE,
        "rest_contract_version": REST_CONTRACT_VERSION,
    }
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def compact_inspection(report: dict[str, Any]) -> dict[str, Any]:
    return {
        "ok": bool(report.get("ok")),
        "sha256": report.get("sha256"),
        "bytes": report.get("bytes"),
        "summary": report.get("summary", {}),
        "bounds": report.get("bounds", {}),
        "topology": report.get("topology", {}),
        "normals": report.get("normals", {}),
        "materials": report.get("materials", {}),
        "uv": report.get("uv", {}),
        "rig": report.get("rig", {}),
        "animations": report.get("animations", {}),
        "checks": report.get("checks", []),
        "warnings": report.get("warnings", []),
        "errors": report.get("errors", []),
    }


def _rest_contract_fields(
    inspection: dict[str, Any],
    *,
    source_manifest: dict[str, Any] | None = None,
    required: bool = False,
    allow_record_change: bool = False,
) -> dict[str, Any]:
    """Extract and cross-check the versioned rest record from an inspection."""
    metadata = (inspection.get("rig") or {}).get("rest_metadata")
    metadata = metadata if isinstance(metadata, dict) else {}
    status = str(metadata.get("status") or "")
    record = metadata.get("record") if isinstance(metadata.get("record"), dict) else None
    if status != "valid_v2" or not isinstance(record, dict):
        if required:
            detail = "; ".join(str(item) for item in (metadata.get("errors") or []))[:600]
            raise RuntimeError(f"was_bone_rest v2 缺失或无效，拒绝发布{': ' + detail if detail else ''}")
        if isinstance(source_manifest, dict) and isinstance(source_manifest.get("rest_record"), dict):
            raise RuntimeError("派生版本丢失 was_bone_rest v2 元数据")
        return {}
    errors = validate_rest_record(record)
    if errors:
        raise RuntimeError("was_bone_rest v2 校验失败: " + "; ".join(errors[:10]))
    digest = record_sha256(record)
    if (
        not allow_record_change
        and isinstance(source_manifest, dict)
        and isinstance(source_manifest.get("rest_record"), dict)
    ):
        source_record = source_manifest["rest_record"]
        source_hash = str(source_manifest.get("rest_record_sha256") or record_sha256(source_record))
        if record_sha256(source_record) != source_hash or source_hash != digest:
            raise RuntimeError("派生版本改变了 was_bone_rest 内容或签名")
    estimated = bool(record.get("estimated"))
    status_value = "not_required"
    if estimated:
        source_status = (source_manifest or {}).get("rest_confirmation_status")
        status_value = "confirmed" if source_status == "confirmed" else "pending"
    return {
        "rest_record": record,
        "rest_record_sha256": digest,
        "rest_schema_version": REST_SCHEMA_VERSION,
        "rest_contract_version": REST_CONTRACT_VERSION,
        "rest_estimated": estimated,
        "rest_confirmation_required": estimated,
        "rest_confirmation_status": status_value,
        "rest_provenance": record.get("provenance"),
    }

def _recover_rest_record_from_version_artifacts(
    settings: Settings,
    *,
    source_version: dict[str, Any],
    source_manifest: dict[str, Any],
    source_glb: Path,
    template: dict[str, Any],
    job_dir: Path,
) -> tuple[dict[str, Any], str] | None:
    """Recover a rest record only from version-bound immutable artifacts.

    The manifest record is accepted only if its signature and complete GLB
    node/IBM/skin validation pass.  Report and editable.blend fallbacks must be
    listed in the version manifest with a matching file SHA-256; reports must
    also bind their output_glb_sha256 to this exact GLB.  Estimated fields are
    never washed to false.
    """
    manifest_record = source_manifest.get("rest_record")
    if isinstance(manifest_record, dict):
        manifest_hash = str(source_manifest.get("rest_record_sha256") or "")
        if manifest_hash and manifest_hash != record_sha256(manifest_record):
            manifest_record = None
        elif not validate_rest_record_against_glb(source_glb, manifest_record, template=template):
            return manifest_record, "manifest_rest_record_recovered"

    version_dir = Path(str(source_version.get("glb_path") or source_glb)).resolve().parent
    candidate_reports: list[Path] = []
    candidate_blends: list[Path] = []
    files = source_manifest.get("files") if isinstance(source_manifest.get("files"), list) else []
    for entry in files:
        if not isinstance(entry, dict):
            continue
        role = str(entry.get("role") or "")
        raw_path = str(entry.get("path") or "")
        expected_sha = str(entry.get("sha256") or "").strip().lower()
        if not raw_path or not expected_sha:
            continue
        rel = Path(raw_path)
        if rel.is_absolute() or ".." in rel.parts:
            continue
        artifact = (version_dir / rel).resolve()
        if version_dir not in artifact.parents or not artifact.is_file():
            continue
        try:
            if sha256_file(artifact) != expected_sha:
                continue
        except OSError:
            continue
        if artifact.suffix.lower() == ".json" and role in {"bind_report", "bone_edit_report", "report"}:
            candidate_reports.append(artifact)
        elif artifact.suffix.lower() == ".blend" and role == "editable_blend":
            candidate_blends.append(artifact)
    for report_path in candidate_reports:
        try:
            report = _read_json(report_path)
        except Exception:  # noqa: BLE001
            continue
        recovered = recover_rest_record_from_bind_report(source_glb, report, template=template)
        if recovered is not None and not validate_rest_record_against_glb(source_glb, recovered, template=template):
            return recovered, f"{report_path.name}_recovered"

    if candidate_blends:
        blender_path = effective_tool_path(settings, "blender_path")
        if blender_path and Path(blender_path).is_file():
            helper = Path(__file__).resolve().parent / "blender_scripts" / "extract_rest_record.py"
            helper_out = job_dir / "recovery"
            helper_out.mkdir(parents=True, exist_ok=True)
            config_path = helper_out / "extract_rest_config.json"
            report_path = helper_out / "extract_rest_report.json"
            _write_json(config_path, {
                "blend": str(candidate_blends[0]),
                "report_json": str(report_path),
                "template": template,
                "template_id": template.get("id"),
                "template_version": template.get("version"),
                "source_sha256": sha256_file(source_glb),
            })
            cmd = blender_script_command(
                blender_path,
                helper,
                "--",
                "--config",
                str(config_path),
            )
            proc = subprocess.run(
                cmd,
                cwd=str(helper_out),
                text=True,
                capture_output=True,
                timeout=180,
                env=clean_subprocess_env(temp_dir=helper_out / "tmp"),
            )
            if proc.returncode == 0 and report_path.is_file():
                try:
                    report = _read_json(report_path)
                except Exception:  # noqa: BLE001
                    report = {}
                recovered = report.get("rest_record") if isinstance(report, dict) else None
                if isinstance(recovered, dict) and not validate_rest_record_against_glb(source_glb, recovered, template=template):
                    return recovered, "editable_blend_recovered"
    return None

def _inspection_animation_names(inspection: dict[str, Any]) -> list[str]:
    animations = inspection.get("animations") if isinstance(inspection.get("animations"), dict) else {}
    return [str(name) for name in (animations.get("names") or [])]


def _inspection_animation_durations(inspection: dict[str, Any]) -> dict[str, float]:
    animations = inspection.get("animations") if isinstance(inspection.get("animations"), dict) else {}
    durations: dict[str, float] = {}
    for item in animations.get("items") or []:
        if not isinstance(item, dict) or not item.get("name"):
            continue
        value = item.get("duration_seconds")
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            continue
        duration = float(value)
        if math.isfinite(duration) and duration >= 0.0:
            durations[str(item["name"])] = duration
    return durations


class CancelledJob(Exception):
    pass


class StepRunner:
    def __init__(self, settings: Settings, job: dict[str, Any], emit: Callable[..., None], namespace: str = ""):
        self.settings = settings
        self.job = job
        self.job_id = job["id"]
        self.emit = emit
        self.namespace = namespace
        checkpoint = job.get("checkpoint") or {}
        self.completed: dict[str, Any] = dict(checkpoint.get("completed") or {})
        self.data: dict[str, Any] = dict(checkpoint.get("data") or {})

    def _key(self, name: str) -> str:
        return f"{self.namespace}:{name}" if self.namespace else name

    def _persist(self) -> None:
        db.update_job(
            self.settings,
            self.job_id,
            checkpoint_json=json.dumps({"completed": self.completed, "data": self.data}, ensure_ascii=False, separators=(",", ":")),
        )

    def _refresh_cancel(self) -> bool:
        current = db.get_job(self.settings, self.job_id)
        return bool(current and current.get("cancel_requested"))

    def run(
        self,
        name: str,
        *,
        progress: float,
        step: str,
        fn: Callable[[], dict[str, Any]],
        outputs: Callable[[dict[str, Any]], list[str]] | None = None,
    ) -> dict[str, Any]:
        if self._refresh_cancel():
            raise CancelledJob("用户取消任务")
        key = self._key(name)
        previous = self.completed.get(key)
        if isinstance(previous, dict):
            previous_outputs = [str(p) for p in previous.get("outputs", [])]
            if outputs is None and previous_outputs and all(Path(p).is_file() for p in previous_outputs):
                self.emit(
                    self.job_id,
                    event_type="cache_hit_step",
                    message=f"复用已完成步骤：{step}",
                    data={"step": step, "outputs": previous_outputs},
                    progress=progress,
                    step=step,
                )
                return previous
            if outputs is not None and previous_outputs and all(Path(p).is_file() for p in previous_outputs):
                self.emit(
                    self.job_id,
                    event_type="cache_hit_step",
                    message=f"复用已完成步骤：{step}",
                    data={"step": step, "outputs": previous_outputs},
                    progress=progress,
                    step=step,
                )
                return previous
        self.emit(self.job_id, event_type="step_started", message=f"开始：{step}", progress=progress, step=step)
        result = fn()
        result_outputs = [str(p) for p in (outputs(result) if outputs else result.get("outputs", []))]
        record = dict(result)
        record["outputs"] = result_outputs
        self.completed[key] = record
        self._persist()
        self.emit(
            self.job_id,
            event_type="step_completed",
            message=f"完成：{step}",
            data={"step": step, "outputs": result_outputs, **{k: v for k, v in result.items() if k in ("version", "cache_hit", "reused_existing_rig", "godot_ok", "checks_passed")}},
            progress=progress,
            step=step,
        )
        return record


def _inspection_step(settings: Settings, step: StepRunner, source_glb: Path, job_dir: Path, name: str, progress: float) -> dict[str, Any]:
    out = job_dir / f"{name}.json"

    def action() -> dict[str, Any]:
        report = inspect_glb(source_glb)
        _write_json(out, report)
        if not report.get("ok"):
            raise RuntimeError("模型检查未通过: " + "；".join(report.get("errors") or [r.get("detail", "") for r in report.get("checks", []) if r.get("status") == "fail"]))
        return {"report_path": str(out), "inspection": compact_inspection(report)}

    return step.run(name, progress=progress, step="模型检查", fn=action, outputs=lambda r: [r["report_path"]])


def _godot_step(
    settings: Settings,
    step: StepRunner,
    *,
    glb: Path,
    job_dir: Path,
    mode: str,
    progress: float,
    expected_bones: int,
    expected_action: str,
    require_bend: bool,
    expected_actions: list[str] | None = None,
    expected_durations: dict[str, float] | None = None,
    expected_action_meta: dict[str, Any] | None = None,
    expected_equipment: list[dict[str, Any]] | None = None,
    import_fps: int | None = None,
) -> dict[str, Any]:
    report_path = job_dir / "godot_verify.json"

    def action() -> dict[str, Any]:
        report = verify_glb(
            godot_path=effective_tool_path(settings, "godot_path"),
            glb_path=glb,
            out_dir=job_dir / "godot",
            mode=mode,
            expected_bones=expected_bones,
            expected_action=expected_action,
            require_bend=require_bend,
            expected_actions=expected_actions,
            expected_action_meta=expected_action_meta,
            expected_equipment=expected_equipment,
            import_fps=import_fps,
        )
        _write_json(report_path, report)
        if not report.get("ok"):
            raise RuntimeError("Godot 校验失败: " + "；".join(report.get("errors") or ["未知错误"]))
        if mode == "rig":
            godot_result = report.get("godot_result") or {}
            if godot_result.get("rule_version") != GODOT_ANIMATION_VERIFY_RULE_VERSION:
                raise RuntimeError(
                    f"Godot 动画验证规则版本不匹配: {godot_result.get('rule_version')!r}"
                )
            if godot_result.get("coverage_complete") is not True:
                raise RuntimeError("Godot 动画片段覆盖未完成，拒绝发布")
            checks = godot_result.get("deformation_checks")
            if not isinstance(checks, dict):
                raise RuntimeError("Godot 检查结果缺少 deformation_checks")
            loaded_clips = [str(name) for name in (godot_result.get("loaded_clips") or godot_result.get("clips") or [])]
            declared = [str(name) for name in expected_actions] if expected_actions is not None else loaded_clips
            if set(checks) != set(declared):
                raise RuntimeError(
                    "Godot 动画片段证据不完整: declared=" + repr(declared) + " checked=" + repr(sorted(checks))
                )
            failed = [name for name in declared if not bool((checks.get(name) or {}).get("passed"))]
            if failed:
                raise RuntimeError("Godot 动画片段未通过: " + ", ".join(failed))
            if expected_durations is not None:
                for name in declared:
                    if name not in expected_durations:
                        raise RuntimeError(f"缺少动作时长基线: {name}")
                    actual_raw = (checks.get(name) or {}).get("duration_seconds")
                    if isinstance(actual_raw, bool) or not isinstance(actual_raw, (int, float)):
                        raise RuntimeError(f"动作时长证据非法: {name} duration_seconds={actual_raw!r}")
                    actual = float(actual_raw)
                    expected_duration = float(expected_durations[name])
                    if not math.isfinite(actual) or abs(actual - expected_duration) > GODOT_DURATION_TOLERANCE_SECONDS:
                        raise RuntimeError(
                            f"动作时长与声明不一致: action={name} expected={expected_duration:.6f}s "
                            f"actual={actual:.6f}s tolerance={GODOT_DURATION_TOLERANCE_SECONDS:.3f}s"
                        )
            expected_meta = expected_action_meta if isinstance(expected_action_meta, dict) else {}
            if expected_meta or expected_equipment:
                if import_fps is not None and int(godot_result.get("import_fps") or 0) != int(import_fps):
                    raise RuntimeError(
                        f"Godot 实际导入帧率与声明不一致: expected={int(import_fps)} actual={godot_result.get('import_fps')!r}"
                    )
                clip_metadata = godot_result.get("clip_metadata")
                if not isinstance(clip_metadata, dict):
                    raise RuntimeError("Godot 结果缺少动作元数据 clip_metadata")
                for name in declared:
                    info = clip_metadata.get(name)
                    if not isinstance(info, dict):
                        raise RuntimeError(f"Godot 结果缺少动作元数据: action={name}")
                    meta = expected_meta.get(name) if isinstance(expected_meta.get(name), dict) else {}
                    actual_tracks = [str(item) for item in (info.get("track_bones") or [])]
                    missing_tracks = [str(bone) for bone in (meta.get("track_bones") or []) if str(bone) not in actual_tracks]
                    if missing_tracks:
                        raise RuntimeError(f"Godot 轨道骨名缺少声明: action={name} missing={missing_tracks}")
                    if meta.get("events") and not bool(info.get("events_within_duration")):
                        raise RuntimeError(f"Godot 动作事件时间超出片段时长: action={name}")
                    if "loop" in meta:
                        if bool(info.get("declared_loop")) != bool(meta["loop"]):
                            raise RuntimeError(f"Godot 循环语义声明不一致: action={name}")
                        expected_loop_mode = 1 if bool(meta["loop"]) else 0
                        if int(info.get("applied_loop_mode", -1)) != expected_loop_mode:
                            raise RuntimeError(
                                f"Godot 循环语义应用不一致: action={name} expected_mode={expected_loop_mode} actual={info.get('applied_loop_mode')!r}"
                            )
                if expected_equipment:
                    grip_checks = godot_result.get("equipment_grip_checks")
                    if not isinstance(grip_checks, dict):
                        raise RuntimeError("Godot 结果缺少装备握持证据 equipment_grip_checks")
                    for name in declared:
                        entries = grip_checks.get(name)
                        if not isinstance(entries, list) or len(entries) != len(expected_equipment):
                            raise RuntimeError(f"Godot 装备握持证据不完整: action={name}")
                        for entry in entries:
                            if not isinstance(entry, dict) or not entry.get("mesh_found"):
                                raise RuntimeError(f"Godot 未找到声明装备网格: action={name} entry={entry}")
                            mesh_node = str(entry.get("mesh_node") or "")
                            if str(entry.get("switch_action") or "") == name:
                                pre_drift = float(entry.get("pre_switch_grip_drift_m") or 0.0)
                                if pre_drift > EQUIPMENT_GRIP_DRIFT_LIMIT_M:
                                    raise RuntimeError(
                                        f"Godot 收剑前握点漂移超限: action={name} mesh={mesh_node} "
                                        f"drift={pre_drift:.6f}m limit={EQUIPMENT_GRIP_DRIFT_LIMIT_M:.6f}m"
                                    )
                                hand_release = float(entry.get("hand_release_m") or 0.0)
                                if hand_release < EQUIPMENT_SWITCH_HAND_RELEASE_MIN_M:
                                    raise RuntimeError(
                                        f"Godot 收剑切换后未离开 hand.R: action={name} mesh={mesh_node} "
                                        f"release={hand_release:.6f}m min={EQUIPMENT_SWITCH_HAND_RELEASE_MIN_M:.3f}m"
                                    )
                                if not bool(entry.get("switch_continuity_ok")):
                                    raise RuntimeError(
                                        f"Godot 收剑切换存在跳变: action={name} mesh={mesh_node} "
                                        f"step_at_switch={entry.get('step_at_switch_m')} max_before={entry.get('max_step_before_switch_m')}"
                                    )
                            else:
                                drift = float(entry.get("grip_drift_m") or 0.0)
                                if drift > EQUIPMENT_GRIP_DRIFT_LIMIT_M:
                                    raise RuntimeError(
                                        f"Godot 握点漂移超限: action={name} mesh={mesh_node} "
                                        f"drift={drift:.6f}m limit={EQUIPMENT_GRIP_DRIFT_LIMIT_M:.6f}m"
                                    )
        return {"report_path": str(report_path), "godot_ok": True, "godot_result": report.get("godot_result", {})}

    return step.run("godot_verify", progress=progress, step="Godot 导入验证", fn=action, outputs=lambda r: [r["report_path"]])


def _copy_staged(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def _version_artifact_sha256(version: dict[str, Any], glb_path: Path) -> str:
    if not glb_path.is_file():
        raise RuntimeError(f"版本 GLB 不存在: {glb_path}")
    actual = sha256_file(glb_path)
    recorded = version.get("artifact_sha256")
    if recorded and str(recorded) != actual:
        raise RuntimeError(f"版本 {version.get('version')} 的 GLB 哈希与登记值不一致")
    return actual


def _published_pointer_path(settings: Settings, asset_id: str, filename: str) -> Path:
    return settings.workspace_root / "published" / asset_id / filename


_UNSET = object()


def _write_published_pointer(
    settings: Settings,
    *,
    asset_id: str,
    version: str,
    glb_path: str | None,
    manifest_path: str | None,
    glb_sha256: str | None = None,
    published_at: str | None = None,
    expected_previous: Any = _UNSET,
) -> None:
    if not glb_path:
        raise RuntimeError("发布指针缺少 GLB 路径")
    glb_file = Path(glb_path)
    if not glb_file.is_file():
        raise RuntimeError(f"发布指针目标 GLB 不存在: {glb_path}")
    payload = _published_pointer_payload(
        asset_id=asset_id,
        version=version,
        glb_path=glb_path,
        manifest_path=manifest_path,
        glb_sha256=glb_sha256,
        published_at=published_at,
    )
    if expected_previous is not _UNSET:
        current = _read_current_pointer(settings, asset_id)
        if expected_previous is None:
            if current is not None:
                raise RuntimeError("发布指针 CAS 冲突：预期 current.json 不存在")
        elif not _pointer_matches(current, expected_previous):
            raise RuntimeError("发布指针 CAS 冲突：current.json 已被其它激活修改")
    version_pointer = _published_pointer_path(settings, asset_id, f"{version}.json")
    _write_json(version_pointer, payload)
    _write_json(_published_pointer_path(settings, asset_id, "current.json"), payload)


def _published_pointer_payload(
    *,
    asset_id: str,
    version: str,
    glb_path: str | None,
    manifest_path: str | None,
    glb_sha256: str | None = None,
    published_at: str | None = None,
) -> dict[str, Any]:
    if not glb_path:
        raise RuntimeError("发布指针缺少 GLB 路径")
    glb_file = Path(glb_path)
    if not glb_file.is_file():
        raise RuntimeError(f"发布指针目标 GLB 不存在: {glb_path}")
    return {
        "asset_id": asset_id,
        "version": version,
        "path": str(glb_file.parent),
        "manifest": str(manifest_path) if manifest_path else None,
        "glb": str(glb_file),
        "glb_sha256": glb_sha256 or sha256_file(glb_file),
        "published_at": published_at or _now(),
    }


def _read_current_pointer(settings: Settings, asset_id: str) -> dict[str, Any] | None:
    path = _published_pointer_path(settings, asset_id, "current.json")
    if not path.is_file():
        return None
    try:
        raw = _read_json(path)
        return raw if isinstance(raw, dict) else None
    except Exception:  # noqa: BLE001
        return None


def _restore_current_pointer(settings: Settings, asset_id: str, previous: dict[str, Any] | None) -> None:
    path = _published_pointer_path(settings, asset_id, "current.json")
    if previous is None:
        try:
            path.unlink()
        except FileNotFoundError:
            pass
        return
    _write_json(path, previous)


def _pointer_matches(actual: dict[str, Any] | None, expected: dict[str, Any]) -> bool:
    if not isinstance(actual, dict):
        return False
    return (
        actual.get("version") == expected.get("version")
        and actual.get("glb") == expected.get("glb")
        and actual.get("glb_sha256") == expected.get("glb_sha256")
        and actual.get("asset_id") == expected.get("asset_id")
    )


def _mark_manifest_publication_state(manifest_path: str | Path | None, state: str) -> None:
    if not manifest_path:
        return
    path = Path(str(manifest_path))
    if not path.is_file():
        return
    try:
        manifest = _read_json(path)
    except Exception:  # noqa: BLE001
        return
    if not isinstance(manifest, dict) or manifest.get("publication_state") == state:
        return
    manifest["publication_state"] = state
    if state == "published":
        manifest["published_at"] = manifest.get("published_at") or _now()
    _write_json(path, manifest)


def _activate_version_consistent(
    settings: Settings,
    *,
    asset_id: str,
    version: str,
    glb_path: str | None,
    manifest_path: str | None,
    glb_sha256: str | None,
    action: str,
    actor: str,
    reason: str | None,
) -> dict[str, Any]:
    with _asset_publish_lock(settings, asset_id):
        return _activate_version_consistent_locked(
            settings, asset_id=asset_id, version=version, glb_path=glb_path,
            manifest_path=manifest_path, glb_sha256=glb_sha256,
            action=action, actor=actor, reason=reason,
        )


def _activate_version_consistent_locked(
    settings: Settings,
    *,
    asset_id: str,
    version: str,
    glb_path: str | None,
    manifest_path: str | None,
    glb_sha256: str | None,
    action: str,
    actor: str,
    reason: str | None,
) -> dict[str, Any]:
    """Write the pointer first, then commit activation via an idempotent outbox.

    If the pointer write fails, the database stays unchanged. If the DB
    activation fails after a successful pointer write, the previous pointer is
    restored and the outbox records the abort; a process crash between the two
    steps is reconciled on startup.
    """
    pointer = _published_pointer_payload(
        asset_id=asset_id,
        version=version,
        glb_path=glb_path,
        manifest_path=manifest_path,
        glb_sha256=glb_sha256,
    )
    previous_pointer = _read_current_pointer(settings, asset_id)
    asset_snapshot = db.get_asset(settings, asset_id)
    if not asset_snapshot:
        raise KeyError(f"资产不存在: {asset_id}")
    previous_latest_version = asset_snapshot.get("latest_version")
    outbox = db.create_activation_outbox(
        settings,
        asset_id=asset_id,
        version=version,
        pointer=pointer,
        previous_pointer=previous_pointer,
        action=action,
        actor=actor,
        reason=reason,
        # Empty string is an explicit CAS snapshot for a brand-new asset;
        # NULL remains reserved for legacy/direct outboxes without a snapshot.
        previous_latest_version=previous_latest_version if previous_latest_version is not None else "",
    )
    outbox_id = int(outbox["id"])
    try:
        _write_published_pointer(
            settings,
            asset_id=asset_id,
            version=version,
            glb_path=glb_path,
            manifest_path=manifest_path,
            glb_sha256=pointer["glb_sha256"],
            published_at=str(pointer["published_at"]),
            expected_previous=previous_pointer,
        )
    except Exception as exc:  # noqa: BLE001
        db.update_activation_outbox(
            settings,
            outbox_id,
            status="aborted",
            error_message=f"pointer_write_failed: {exc}"[:1000],
        )
        raise
    db.update_activation_outbox(settings, outbox_id, status="pointer_written")
    try:
        activation = db.activate_version(
            settings,
            asset_id,
            version,
            action=action,
            actor=actor,
            reason=reason,
            outbox_id=outbox_id,
        )
    except Exception as exc:  # noqa: BLE001
        try:
            _restore_current_pointer(settings, asset_id, previous_pointer)
        except Exception as restore_exc:  # noqa: BLE001
            # Keep the outbox recoverable: startup reconciliation will complete
            # the activation instead of trying to forget the written pointer.
            db.update_activation_outbox(
                settings,
                outbox_id,
                status="pointer_written",
                error_message=f"activation_failed={exc}; restore_failed={restore_exc}"[:1000],
            )
            raise
        db.update_activation_outbox(
            settings,
            outbox_id,
            status="aborted",
            error_message=f"activation_failed: {exc}"[:1000],
        )
        raise
    _mark_manifest_publication_state(manifest_path, "published")
    return activation


def _latest_activation_outbox(settings: Settings, asset_id: str, version: str) -> dict[str, Any] | None:
    rows = [
        row for row in db.list_activation_outbox(settings, asset_id=asset_id)
        if str(row.get("version") or "") == str(version)
    ]
    if not rows:
        return None
    return max(rows, key=lambda row: int(row.get("id") or 0))


def _latest_activation_outbox_status(settings: Settings, asset_id: str, version: str) -> str | None:
    row = _latest_activation_outbox(settings, asset_id, version)
    return str(row.get("status") or "") if row else None


def _reconcile_activation_outbox(settings: Settings, asset_id: str | None = None) -> None:
    asset_ids = [asset_id] if asset_id else sorted({
        str(row.get("asset_id") or "")
        for row in db.list_activation_outbox(settings)
        if row.get("asset_id")
    })
    for current_asset_id in asset_ids:
        with _asset_publish_lock(settings, current_asset_id):
            _reconcile_activation_outbox_locked(settings, current_asset_id)


def _reconcile_activation_outbox_locked(settings: Settings, asset_id: str) -> None:
    for row in db.list_activation_outbox(settings, asset_id=asset_id):
        status = str(row.get("status") or "")
        pointer = row.get("pointer") if isinstance(row.get("pointer"), dict) else {}
        manifest_path = pointer.get("manifest")
        if status == "completed":
            _mark_manifest_publication_state(manifest_path, "published")
            continue
        if status not in {"pending", "pointer_written"}:
            continue
        current = _read_current_pointer(settings, asset_id)
        if not _pointer_matches(current, pointer):
            db.update_activation_outbox(
                settings,
                int(row["id"]),
                status="aborted",
                error_message="reconcile: current pointer no longer matches outbox; database remains unchanged",
            )
            continue
        if status == "pending":
            db.update_activation_outbox(settings, int(row["id"]), status="pointer_written")
        try:
            db.activate_version(
                settings,
                asset_id,
                str(row["version"]),
                action=str(row.get("action") or "reconcile"),
                actor=str(row.get("actor") or "system"),
                reason=row.get("reason"),
                outbox_id=int(row["id"]),
            )
        except Exception as exc:  # noqa: BLE001
            db.update_activation_outbox(
                settings,
                int(row["id"]),
                status="pointer_written",
                error_message=f"reconcile_activation_failed: {exc}"[:1000],
            )
            continue
        _mark_manifest_publication_state(manifest_path, "published")


def reconcile_workspace_state(settings: Settings, asset_id: str | None = None) -> None:
    """Reconcile activation outbox and interrupted publishing rows safely."""
    _reconcile_activation_outbox(settings, asset_id=asset_id)
    if asset_id:
        _recover_publishing_versions(settings, asset_id)
        return
    for asset in db.list_assets(settings):
        _recover_publishing_versions(settings, str(asset["id"]))


def _read_version_manifest(version: dict[str, Any]) -> dict[str, Any]:
    manifest_path = version.get("manifest_path")
    if not manifest_path or not Path(manifest_path).is_file():
        raise RuntimeError("版本 manifest 缺失")
    raw = _read_json(Path(manifest_path))
    if not isinstance(raw, dict):
        raise RuntimeError("版本 manifest 不是对象")
    return raw


def _manifest_matches_version(
    version: dict[str, Any],
    manifest: dict[str, Any],
    *,
    expected_cache_key: str | None = None,
    expected_parent_version: str | None = None,
    expected_input_sha256: str | None = None,
) -> bool:
    glb_path = Path(str(version.get("glb_path") or ""))
    if not glb_path.is_file():
        return False
    try:
        actual_sha = sha256_file(glb_path)
        manifest_glb = manifest.get("glb") if isinstance(manifest.get("glb"), dict) else {}
        declared_sha = str(manifest_glb.get("sha256") or "")
        recorded_sha = str(version.get("artifact_sha256") or "")
        if not declared_sha or declared_sha != actual_sha:
            return False
        if recorded_sha and recorded_sha != actual_sha:
            return False
        if manifest.get("schema_version") != 1:
            return False
        operation = version.get("operation")
        if operation != "import":
            if manifest.get("version") != version.get("version"):
                return False
            if manifest.get("asset_id") != version.get("asset_id"):
                return False
            if manifest.get("operation") != operation:
                return False
            inspection = manifest.get("inspection")
            if not isinstance(inspection, dict) or inspection.get("ok") is not True:
                return False
            if not isinstance(inspection.get("checks"), list) or not isinstance(inspection.get("summary"), dict) or not isinstance(inspection.get("rig"), dict):
                return False
            if operation in RIG_PAYLOAD_OPERATIONS:
                rig_payload = manifest.get("rig")
                if not isinstance(rig_payload, dict):
                    return False
                rig_bones = rig_payload.get("bones")
                if not isinstance(rig_bones, int) or isinstance(rig_bones, bool) or rig_bones <= 0:
                    return False
            if operation == "static_export" and manifest.get("rig_skipped") is not True and not isinstance(manifest.get("rig"), dict):
                return False
            # Reuse and promotion share the same artifact rules as fresh
            # inspection.  A self-consistent manifest and matching GLB hash
            # cannot make invalid skinning, UVs or topology reusable.
            artifact_report = inspect_glb(glb_path)
            if not artifact_report.get("ok"):
                return False
            artifact_has_skin = bool((artifact_report.get("rig") or {}).get("has_skin"))
            requires_skinned_rest = operation in {"rig", "equip", "actions", "action", "weight_edit", "bone_edit"} or (operation == "mesh_repair" and artifact_has_skin)
            artifact_rest_meta = (artifact_report.get("rig") or {}).get("rest_metadata") or {}
            manifest_rest_record = manifest.get("rest_record")
            producer = manifest.get("producer") if isinstance(manifest.get("producer"), dict) else {}
            current_toolchain_manifest = producer.get("toolchain") == TOOLCHAIN_SIGNATURE
            if not requires_skinned_rest:
                pass
            elif manifest_rest_record is not None:
                if not isinstance(manifest_rest_record, dict) or validate_rest_record(manifest_rest_record):
                    return False
                rest_hash = record_sha256(manifest_rest_record)
                if manifest.get("rest_record_sha256") != rest_hash:
                    return False
                if artifact_rest_meta.get("status") != "valid_v2":
                    return False
                if artifact_rest_meta.get("record") != manifest_rest_record:
                    return False
                record_estimated = manifest_rest_record.get("estimated")
                if not isinstance(manifest.get("rest_estimated"), bool) or manifest.get("rest_estimated") != record_estimated:
                    return False
                confirmation_status = manifest.get("rest_confirmation_status")
                if record_estimated:
                    if confirmation_status not in {"pending", "confirmed"} or manifest.get("rest_confirmation_required") is not True:
                        return False
                    if version.get("state") == "published" and confirmation_status != "confirmed":
                        return False
                else:
                    if confirmation_status != "not_required" or manifest.get("rest_confirmation_required") is not False:
                        return False
            elif current_toolchain_manifest:
                return False
            if requires_skinned_rest:
                artifact_rig = artifact_report.get("rig") or {}
                if not artifact_rig.get("has_skin") or artifact_rig.get("unweighted_vertices") != 0:
                    return False
                if artifact_rig.get("invalid_weight_components", 0) != 0 or artifact_rig.get("invalid_joint_references", 0) != 0:
                    return False
            if operation == "static_export" and (artifact_report.get("rig") or {}).get("has_skin"):
                return False
            artifact_actions = [
                str(name) for name in ((artifact_report.get("animations") or {}).get("names") or [])
            ]
            if artifact_actions and operation in REST_RECORD_OPERATIONS:
                if len(set(artifact_actions)) != len(artifact_actions):
                    return False
                declared_actions = manifest.get("actions")
                if not isinstance(declared_actions, list) or any(not isinstance(name, str) or not name for name in declared_actions):
                    return False
                if sorted(declared_actions) != sorted(artifact_actions):
                    return False
                godot_payload = manifest.get("godot")
                if not isinstance(godot_payload, dict) or godot_payload.get("ok") is not True:
                    return False
                if godot_payload.get("rule_version") != GODOT_ANIMATION_VERIFY_RULE_VERSION:
                    return False
                godot_result = godot_payload.get("result")
                if not isinstance(godot_result, dict):
                    return False
                if godot_result.get("rule_version") != GODOT_ANIMATION_VERIFY_RULE_VERSION:
                    return False
                if godot_result.get("coverage_complete") is not True:
                    return False
                checks = godot_result.get("deformation_checks")
                if not isinstance(checks, dict) or set(str(name) for name in checks) != set(artifact_actions):
                    return False
                artifact_durations = _inspection_animation_durations(artifact_report)
                for action_name in artifact_actions:
                    evidence = checks.get(action_name)
                    if not isinstance(evidence, dict) or evidence.get("passed") is not True:
                        return False
                    duration = evidence.get("duration_seconds")
                    if isinstance(duration, bool) or not isinstance(duration, (int, float)):
                        return False
                    expected_duration = artifact_durations.get(action_name)
                    if expected_duration is None or abs(float(duration) - expected_duration) > GODOT_DURATION_TOLERANCE_SECONDS:
                        return False
            if operation == RETARGET_PREVIEW_OPERATION:
                godot_payload = manifest.get("godot")
                if not isinstance(godot_payload, dict) or godot_payload.get("ok") is not True:
                    return False
                if godot_payload.get("rule_version") != GODOT_ANIMATION_VERIFY_RULE_VERSION:
                    return False
                godot_result = godot_payload.get("result")
                if not isinstance(godot_result, dict):
                    return False
                if godot_result.get("rule_version") != GODOT_ANIMATION_VERIFY_RULE_VERSION:
                    return False
                if godot_result.get("coverage_complete") is not True:
                    return False
                checks = godot_result.get("deformation_checks")
                if not isinstance(checks, dict) or set(str(name) for name in checks) != set(artifact_actions):
                    return False
                artifact_durations = _inspection_animation_durations(artifact_report)
                for action_name in artifact_actions:
                    evidence = checks.get(action_name)
                    if not isinstance(evidence, dict) or evidence.get("passed") is not True:
                        return False
                    duration = evidence.get("duration_seconds")
                    if isinstance(duration, bool) or not isinstance(duration, (int, float)):
                        return False
                    expected_duration = artifact_durations.get(action_name)
                    if expected_duration is None or abs(float(duration) - expected_duration) > GODOT_DURATION_TOLERANCE_SECONDS:
                        return False
                retarget_payload = manifest.get("retarget")
                if not isinstance(retarget_payload, dict):
                    return False
                if retarget_payload.get("rule_version") != skeleton_retarget.RETARGET_RULE_VERSION:
                    return False
                preservation = retarget_payload.get("preservation")
                if not isinstance(preservation, dict) or preservation.get("ok") is not True:
                    return False
                correction_applied = retarget_payload.get("correction_applied")
                if not isinstance(correction_applied, dict) or correction_applied.get("applied") is not True:
                    return False
                godot_geometry = retarget_payload.get("godot_geometry")
                if not isinstance(godot_geometry, dict) or godot_geometry.get("skeleton_global_scale") is None:
                    return False
                if set(retarget_payload.get("preview_actions") or []) != set(artifact_actions) - set(
                    str(name) for name in (retarget_payload.get("original_actions") or [])
                ):
                    return False
            if operation == "bone_edit":
                bone_edit = manifest.get("bone_edit")
                if not isinstance(bone_edit, dict):
                    return False
                if bone_edit.get("status") not in {"pending_manual_confirmation", "confirmed"}:
                    return False
                if bone_edit.get("coordinate_space") != "gltf_yup_world":
                    return False
                rest_pose = bone_edit.get("rest_pose")
                if not isinstance(rest_pose, dict) or not rest_pose:
                    return False
                migration = bone_edit.get("weight_migration")
                if not isinstance(migration, dict):
                    return False
                policy = bone_edit.get("weight_policy")
                if policy is None and current_toolchain_manifest:
                    return False
                if policy is not None and policy not in {"preserve", "local", "full"}:
                    return False
                if policy == "preserve":
                    if migration.get("recalculated") is not False or migration.get("preserved") is not True:
                        return False
                    if migration.get("changed_vertices") != 0 or migration.get("before_digest") != migration.get("after_digest"):
                        return False
                else:
                    if migration.get("recalculated") is not True:
                        return False
                    if migration.get("policy") != policy:
                        return False
                    if migration.get("locked_vertices_changed") != 0:
                        return False
                validation = migration.get("weight_validation")
                if not isinstance(validation, dict):
                    return False
                if validation.get("unweighted_vertices") != 0:
                    return False
                max_influences = validation.get("max_influences")
                if isinstance(max_influences, bool) or not isinstance(max_influences, int) or max_influences > 4:
                    return False
                max_error = validation.get("max_weight_error")
                if isinstance(max_error, bool) or not isinstance(max_error, (int, float)) or float(max_error) > 1e-5:
                    return False
                if not bone_edit.get("input_sha256_after"):
                    return False
                if current_toolchain_manifest:
                    rest_record = manifest.get("rest_record")
                    if not isinstance(rest_record, dict) or validate_rest_record(rest_record):
                        return False
                    if bone_edit.get("rest_record_sha256") != record_sha256(rest_record):
                        return False
        else:
            if manifest.get("version") not in {None, version.get("version")}:
                return False
            if manifest.get("asset_id") not in {None, version.get("asset_id")}:
                return False
            if manifest.get("operation") not in {None, version.get("operation")}:
                return False
        if expected_cache_key and manifest.get("cache_key") != expected_cache_key:
            return False
        if expected_parent_version and manifest.get("parent_version") != expected_parent_version:
            return False
        if expected_input_sha256:
            declared_input = manifest.get("input_artifact_sha256") or manifest.get("parent_artifact_sha256")
            if declared_input and declared_input != expected_input_sha256:
                return False
        version_dir = glb_path.resolve().parent
        declared_glb_path = manifest_glb.get("path")
        if declared_glb_path:
            declared_glb = (version_dir / str(declared_glb_path)).resolve()
            if version_dir != declared_glb.parent or not declared_glb.is_file():
                return False
            if declared_glb != glb_path.resolve():
                return False
        files = manifest.get("files")
        if not isinstance(files, list):
            return False
        files_by_path: dict[str, dict[str, Any]] = {}
        for item in files:
            if not isinstance(item, dict):
                return False
            rel_path = str(item.get("path") or "")
            rel = Path(rel_path)
            if not rel_path or rel.is_absolute() or ".." in rel.parts:
                return False
            if rel_path in files_by_path:
                return False
            target = (version_dir / rel).resolve()
            if version_dir not in target.parents or not target.is_file():
                return False
            expected_file_sha = str(item.get("sha256") or "")
            if len(expected_file_sha) != 64 or sha256_file(target) != expected_file_sha:
                return False
            declared_bytes = item.get("bytes")
            if not isinstance(declared_bytes, int) or isinstance(declared_bytes, bool) or declared_bytes < 0:
                return False
            if declared_bytes != target.stat().st_size:
                return False
            files_by_path[rel_path] = item
        assembly = manifest.get("assembly")
        if isinstance(assembly, dict):
            assembly_items = assembly.get("items")
            if assembly_items is not None and not isinstance(assembly_items, list):
                return False
            for assembly_item in assembly_items or []:
                if not isinstance(assembly_item, dict):
                    return False
                dep_rel = str(assembly_item.get("source_glb_relpath") or "")
                dep_sha = str(assembly_item.get("source_glb_sha256") or "")
                if dep_sha and not dep_rel:
                    return False
                if dep_rel:
                    dep_path = Path(dep_rel)
                    if dep_path.is_absolute() or ".." in dep_path.parts or dep_rel not in files_by_path:
                        return False
                    if dep_sha and str(files_by_path[dep_rel].get("sha256") or "") != dep_sha:
                        return False
    except (OSError, TypeError, ValueError, json.JSONDecodeError):
        return False
    return True


def _publishing_row_recoverable(version: dict[str, Any]) -> bool:
    if version.get("operation") == "import":
        return bool(version.get("glb_path") and Path(str(version["glb_path"])).is_file())
    try:
        manifest = _read_version_manifest(version)
    except Exception:  # noqa: BLE001
        return False
    return _manifest_matches_version(
        version,
        manifest,
        expected_cache_key=version.get("cache_key"),
        expected_parent_version=version.get("parent_version"),
    )


def _quarantine_orphan_version_dirs(settings: Settings, asset_id: str) -> None:
    versions_root = settings.workspace_root / "versions" / asset_id
    if not versions_root.is_dir():
        return
    known = {str(v.get("version")) for v in db.list_versions_by_state(settings, asset_id=asset_id)}
    quarantine_root = settings.workspace_root / "quarantine" / "versions" / asset_id
    for child in versions_root.iterdir():
        if not child.is_dir() or child.name.startswith(".") or not child.name.startswith("v"):
            continue
        if child.name in known:
            continue
        quarantine_root.mkdir(parents=True, exist_ok=True)
        target = quarantine_root / f"{child.name}-{time.time_ns()}"
        shutil.move(str(child), str(target))


def _recover_publishing_versions(settings: Settings, asset_id: str) -> None:
    """Resolve rows reserved before a crash and quarantine old orphan dirs."""
    with _asset_publish_lock(settings, asset_id):
        _reconcile_activation_outbox(settings, asset_id=asset_id)
        for row in db.list_versions_by_state(settings, asset_id=asset_id, state="publishing"):
            version = str(row["version"])
            outbox = _latest_activation_outbox(settings, asset_id, version)
            outbox_status = str(outbox.get("status") or "") if outbox else ""
            # Only an outbox that already reached pointer_written proves this
            # process got past the irreversible publish step. Files renamed
            # before outbox creation (or with an aborted/completed stale row)
            # must never be auto-published by a later restart.
            if outbox_status == "pointer_written" and _publishing_row_recoverable(row):
                try:
                    db.activate_version(
                        settings,
                        asset_id,
                        version,
                        action=str(outbox.get("action") or "publish_recovery"),
                        actor=str(outbox.get("actor") or "system"),
                        reason=outbox.get("reason") or "恢复上次已写入文件但未完成状态更新的发布",
                        outbox_id=int(outbox["id"]),
                    )
                    _mark_manifest_publication_state(row.get("manifest_path"), "published")
                    continue
                except Exception as exc:  # noqa: BLE001
                    db.update_activation_outbox(
                        settings, int(outbox["id"]), status="pointer_written",
                        error_message=f"publish_recovery_failed: {exc}"[:1000],
                    )
                    continue
            if outbox and outbox_status not in {"aborted", "completed"}:
                try:
                    db.update_activation_outbox(
                        settings, int(outbox["id"]), status="aborted",
                        error_message="recovery: 未完成 pointer_written 的发布不自动激活",
                    )
                except Exception:  # noqa: BLE001
                    pass
            db.delete_version_if_state(settings, asset_id, version, ("publishing",))
            version_dir = Path(str(row.get("glb_path") or "")).parent
            if str(version_dir).startswith(str(settings.workspace_root / "versions" / asset_id)) and version_dir.is_dir():
                shutil.rmtree(version_dir, ignore_errors=True)
        _quarantine_orphan_version_dirs(settings, asset_id)


def _publication_result(version_row: dict[str, Any]) -> dict[str, Any]:
    manifest_path = version_row.get("manifest_path")
    manifest: dict[str, Any] = {}
    if manifest_path and Path(manifest_path).is_file():
        try:
            raw = _read_json(Path(manifest_path))
            if isinstance(raw, dict):
                manifest = raw
        except Exception:  # noqa: BLE001
            manifest = {}
    glb_path = version_row.get("glb_path")
    return {
        "version": version_row.get("version"),
        "glb_path": glb_path,
        "manifest_path": manifest_path,
        "version_dir": str(Path(str(glb_path)).parent) if glb_path else None,
        "manifest": manifest,
    }


def _find_reusable_version(
    settings: Settings,
    *,
    asset_id: str,
    cache_key: str,
    parent_version: str,
    parent_artifact_sha256: str,
    preview: bool,
) -> dict[str, Any] | None:
    # Preview must never mutate current/published state, even if a previous
    # formal publish was interrupted. Formal jobs reconcile first.
    if not preview:
        _recover_publishing_versions(settings, asset_id)
    for candidate in db.find_cache_candidates(settings, asset_id, cache_key, states=("published", "candidate")):
        if candidate.get("operation") == "import":
            continue
        try:
            manifest = _read_version_manifest(candidate)
        except Exception:  # noqa: BLE001
            continue
        if not _manifest_matches_version(
            candidate,
            manifest,
            expected_cache_key=cache_key,
            expected_parent_version=parent_version,
            expected_input_sha256=parent_artifact_sha256,
        ):
            continue
        if candidate.get("state") == "published" or preview:
            return candidate
        if manifest.get("rest_estimated") and manifest.get("rest_confirmation_status") != "confirmed":
            # An estimated rest record is an explicit review candidate; a
            # repeated formal request must not silently promote it to latest.
            return candidate
        # A formal execution promotes a previously generated immutable
        # candidate instead of rerunning Blender or creating a duplicate.
        manifest_glb = manifest.get("glb") if isinstance(manifest.get("glb"), dict) else {}
        _activate_version_consistent(
            settings,
            asset_id=asset_id,
            version=str(candidate["version"]),
            glb_path=candidate.get("glb_path"),
            manifest_path=candidate.get("manifest_path"),
            glb_sha256=str(manifest_glb.get("sha256") or sha256_file(Path(str(candidate.get("glb_path"))))),
            action="publish_candidate",
            actor="system",
            reason=f"正式执行复用候选版本（cache_key={cache_key}）",
        )
        return db.get_version(settings, asset_id, str(candidate["version"])) or candidate
    return None


def _publish_version(
    settings: Settings,
    *,
    asset: dict[str, Any],
    source_version: dict[str, Any],
    operation: str,
    cache_key: str,
    job_id: str,
    staged_glb: Path,
    manifest_payload: dict[str, Any],
    artifacts: dict[str, Path],
    preview: bool = False,
    parent_artifact_sha256: str | None = None,
) -> dict[str, Any]:
    asset_id = asset["id"]
    parent_version = str(source_version.get("version") or "")
    if not parent_version:
        raise RuntimeError("发布缺少父版本号")
    parent_artifact = str(
        parent_artifact_sha256
        or source_version.get("artifact_sha256")
        or source_version.get("resolved_artifact_sha256")
        or source_version.get("source_sha256")
        or ""
    )
    if not parent_artifact:
        raise RuntimeError("发布缺少父产物内容哈希")
    # Reconcile interrupted reservations and return an existing candidate or
    # published artifact before doing any filesystem mutation.
    existing = _find_reusable_version(
        settings,
        asset_id=asset_id,
        cache_key=cache_key,
        parent_version=parent_version,
        parent_artifact_sha256=parent_artifact,
        preview=preview,
    )
    if existing:
        return _publication_result(existing)

    versions_root = settings.workspace_root / "versions" / asset_id
    versions_root.mkdir(parents=True, exist_ok=True)
    temp_dir = versions_root / f".publish-{job_id}-{time.time_ns()}"
    temp_dir.mkdir(parents=True)
    glb_name = "model.glb" if operation in {"rig", "equip", "action", "actions", "weight_edit", "bone_edit", "mesh_repair", RETARGET_PREVIEW_OPERATION} else "export.glb"
    glb_target = temp_dir / glb_name
    shutil.copy2(staged_glb, glb_target)
    files: list[dict[str, Any]] = []
    for label, src in artifacts.items():
        src_path = Path(src)
        if not src_path.is_file():
            continue
        rel = f"reports/{src_path.name}" if label not in {"editable_blend"} else src_path.name
        dst = temp_dir / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_path, dst)
        files.append({"role": label, "path": rel, "sha256": sha256_file(dst), "bytes": dst.stat().st_size})
    glb_sha = sha256_file(glb_target)
    reserved: dict[str, Any] | None = None
    moved = False
    version_dir: Path | None = None
    try:
        reservation_state = "candidate" if preview else "publishing"
        allocated_version = db.allocate_version(settings, asset_id)
        reserved = db.add_version(
            settings,
            asset_id=asset_id,
            version=allocated_version,
            operation=operation,
            parent_version=parent_version,
            state=reservation_state,
            source_sha256=str(source_version.get("source_sha256") or ""),
            artifact_sha256=glb_sha,
            cache_key=cache_key,
            glb_path=None,
            manifest_path=None,
            report_path=None,
        )
        version = str(reserved["version"])
        version_dir = versions_root / version
        manifest = {
            "schema_version": 1,
            "asset_id": asset_id,
            "asset_name": asset.get("name"),
            "kind": asset.get("kind"),
            "version": version,
            "operation": operation,
            "parent_version": parent_version,
            "source_sha256": source_version.get("source_sha256"),
            "parent_artifact_sha256": parent_artifact,
            "input_artifact_sha256": parent_artifact,
            "cache_key": cache_key,
            "created_at": _now(),
            "glb": {"path": glb_name, "sha256": glb_sha, "bytes": glb_target.stat().st_size},
            "files": files,
            "producer": {"toolchain": TOOLCHAIN_SIGNATURE, "job_id": job_id},
            "quality": {"technical_passed": True, "manual_art_review_required": True},
            "formal_gameplay_asset": False,
            "manual_art_review_required": True,
            "manual_art_review_status": "pending",
            "publication_state": reservation_state,
            **manifest_payload,
        }
        _write_json(temp_dir / "manifest.json", manifest)
        if version_dir.exists():
            _quarantine_orphan_version_dirs(settings, asset_id)
        if version_dir.exists():
            raise RuntimeError(f"版本目录已存在且拒绝覆盖: {version_dir}")
        db.update_version(
            settings,
            asset_id,
            version,
            glb_path=str(version_dir / glb_name),
            manifest_path=str(version_dir / "manifest.json"),
            report_path=str(version_dir / "manifest.json"),
        )
        temp_dir.rename(version_dir)
        moved = True
        if preview:
            # Candidate remains non-current: latest/published are untouched.
            return {
                "version": version,
                "glb_path": str(version_dir / glb_name),
                "manifest_path": str(version_dir / "manifest.json"),
                "version_dir": str(version_dir),
                "manifest": manifest,
                "candidate": True,
            }
        _activate_version_consistent(
            settings,
            asset_id=asset_id,
            version=version,
            glb_path=str(version_dir / glb_name),
            manifest_path=str(version_dir / "manifest.json"),
            glb_sha256=glb_sha,
            action="publish",
            actor="system",
            reason=f"{operation} 任务完成并发布",
        )
        manifest["publication_state"] = "published"
        manifest["published_at"] = manifest.get("published_at") or _now()
        return {
            "version": version,
            "glb_path": str(version_dir / glb_name),
            "manifest_path": str(version_dir / "manifest.json"),
            "version_dir": str(version_dir),
            "manifest": manifest,
        }
    except Exception:
        shutil.rmtree(temp_dir, ignore_errors=True)
        if reserved:
            version = str(reserved["version"])
            if not moved:
                db.delete_version_if_state(settings, asset_id, version, ("publishing", "candidate"))
                if version_dir and version_dir.is_dir():
                    shutil.rmtree(version_dir, ignore_errors=True)
            else:
                aborted = _latest_activation_outbox_status(settings, asset_id, version) == "aborted"
                if not aborted:
                    try:
                        recoverable = _publishing_row_recoverable(
                            db.get_version(settings, asset_id, version) or reserved
                        )
                    except Exception:  # noqa: BLE001
                        recoverable = False
                else:
                    recoverable = False
                if not recoverable:
                    db.delete_version_if_state(settings, asset_id, version, ("publishing", "candidate"))
                    if version_dir and version_dir.is_dir():
                        shutil.rmtree(version_dir, ignore_errors=True)
        raise


def _assert_action_helper_rest_delta(
    source_record: dict[str, Any] | None,
    output_record: dict[str, Any] | None,
    helper_names: list[Any],
) -> None:
    """Allow actions to append only explicit WAS_Bake_* root helper bones."""
    expected_helpers = sorted({str(name) for name in helper_names if str(name)})
    if not expected_helpers:
        if source_record is not None and output_record != source_record:
            raise RuntimeError("动作派生改变了 was_bone_rest，但未声明任何辅助骨")
        return
    if not isinstance(source_record, dict) or not isinstance(output_record, dict):
        raise RuntimeError("动作辅助骨缺少可核对的源/产物 was_bone_rest v2 记录")
    errors = validate_rest_record(output_record)
    if errors:
        raise RuntimeError("动作辅助骨产物 rest record 无效: " + "; ".join(errors[:10]))
    if not all(name.startswith("WAS_Bake_") for name in expected_helpers):
        raise RuntimeError("动作只允许追加 WAS_Bake_* 内部辅助骨")
    for field in (
        "schema_version", "rule_version", "coordinate_space", "units", "armature_name",
        "template_id", "template_version", "provenance", "estimated", "source_artifact_sha256",
    ):
        if source_record.get(field) != output_record.get(field):
            raise RuntimeError(f"动作辅助骨追加不得改变 rest record 字段 {field}")
    source_joints = source_record.get("joints") if isinstance(source_record.get("joints"), dict) else {}
    output_joints = output_record.get("joints") if isinstance(output_record.get("joints"), dict) else {}
    for joint_id, coordinate in source_joints.items():
        if output_joints.get(joint_id) != coordinate:
            raise RuntimeError(f"动作辅助骨追加改动了既有 joint: {joint_id}")
    source_bones = source_record.get("bones") if isinstance(source_record.get("bones"), dict) else {}
    output_bones = output_record.get("bones") if isinstance(output_record.get("bones"), dict) else {}
    if not set(source_bones).issubset(set(output_bones)):
        raise RuntimeError("动作辅助骨追加丢失了既有骨骼")
    for bone_name, source_bone in source_bones.items():
        if output_bones.get(bone_name) != source_bone:
            raise RuntimeError(f"动作辅助骨追加改动了既有骨骼: {bone_name}")
    added_bones = sorted(set(output_bones) - set(source_bones))
    if added_bones != expected_helpers:
        raise RuntimeError(
            f"动作辅助骨清单与 rest record 新增骨骼不一致: expected={expected_helpers} actual={added_bones}"
        )
    expected_extra_joints: set[str] = set()
    for name in added_bones:
        bone = output_bones.get(name) if isinstance(output_bones.get(name), dict) else {}
        if bone.get("parent") is not None:
            raise RuntimeError(f"动作辅助骨必须是无父节点的根骨: {name}")
        connection = bone.get("parent_connection") if isinstance(bone.get("parent_connection"), dict) else {}
        if connection.get("type") != "root" or bone.get("tail_source") != "authored":
            raise RuntimeError(f"动作辅助骨连接或来源语义非法: {name}")
        expected_extra_joints.update({str(bone.get("head_joint") or ""), str(bone.get("tail_joint") or "")})
    if set(output_joints) - set(source_joints) != expected_extra_joints:
        raise RuntimeError("动作辅助骨附加 joint 集合与新增骨骼不一致")


def _source_manifest_for_version(source_version: dict[str, Any]) -> dict[str, Any]:
    manifest_path = source_version.get("manifest_path")
    if not manifest_path or not Path(manifest_path).is_file():
        return {}
    try:
        manifest = _read_json(Path(manifest_path))
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"源版本 manifest 无法读取: {exc}") from exc
    if not isinstance(manifest, dict):
        raise RuntimeError("源版本 manifest 不是对象")
    return manifest


def _assert_derived_source_rest_ready(
    operation: str,
    source_version: dict[str, Any],
    *,
    allow_missing_import: bool = False,
    allow_preview_candidate: bool = False,
) -> dict[str, Any]:
    """Execution-time defense using the shared batch binding predicate."""
    if operation not in DERIVED_REST_OPERATIONS:
        return _source_manifest_for_version(source_version)
    manifest = _source_manifest_for_version(source_version)
    source_glb = Path(str(source_version.get("glb_path") or ""))
    if not source_glb.is_file():
        raise RuntimeError(f"{operation} 源版本 GLB 文件缺失，拒绝派生")
    try:
        report = inspect_glb(source_glb)
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"{operation} 源版本无法检查，拒绝派生: {exc}") from exc
    if not report.get("ok"):
        detail = "；".join(str(item) for item in (report.get("errors") or [])[:6])
        raise RuntimeError(f"{operation} 源版本检查未通过，拒绝派生" + (f": {detail}" if detail else ""))
    rig = report.get("rig") if isinstance(report.get("rig"), dict) else {}
    result = batch._binding_precondition(
        source_version,
        rig,
        manifest,
        operation=operation,
        allow_preview_candidate=allow_preview_candidate,
    )
    if not result.get("ok"):
        raise RuntimeError(str(result.get("message") or f"{operation} 源版本骨架不可用，拒绝派生"))
    return manifest


def _source_asset(settings: Settings, job: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any], Path]:
    asset_id = job.get("asset_id")
    if not asset_id:
        raise RuntimeError("任务缺少 asset_id")
    asset = db.get_asset(settings, asset_id)
    if not asset:
        raise RuntimeError(f"资产不存在: {asset_id}")
    params = job.get("params") or {}
    has_requested = "source_version" in params and params.get("source_version") not in (None, "")
    if has_requested:
        requested = str(params.get("source_version")).strip()
        if not requested:
            raise RuntimeError("指定源版本为空")
        source_version = db.get_version(settings, asset_id, requested)
        if not source_version:
            raise RuntimeError(f"指定源版本不存在或不属于该资产: {requested}")
    else:
        source_version = db.source_version(settings, asset_id)
    if not source_version or not source_version.get("glb_path"):
        raise RuntimeError("资产没有可用源文件")
    source_glb = Path(source_version["glb_path"])
    if not source_glb.is_file():
        raise RuntimeError(f"源 GLB 不存在: {source_glb}")
    source_version = dict(source_version)
    source_version["resolved_artifact_sha256"] = _version_artifact_sha256(source_version, source_glb)
    return asset, source_version, source_glb


def promote_version(
    settings: Settings,
    asset_id: str,
    version: str,
    *,
    action: str = "promote",
    actor: str | None = None,
    reason: str | None = None,
) -> dict[str, Any]:
    """Promote/rollback to an existing immutable published version."""
    asset = db.get_asset(settings, asset_id)
    if not asset:
        raise KeyError("资产不存在")
    row = db.get_version(settings, asset_id, version)
    if not row:
        raise KeyError("版本不存在")
    if row.get("state") not in {"published", "imported"}:
        raise RuntimeError("只能提升或回滚到已完成发布的不可变版本")
    glb_path = Path(str(row.get("glb_path") or ""))
    if not glb_path.is_file():
        raise RuntimeError("目标版本 GLB 文件缺失")
    actual_sha = sha256_file(glb_path)
    if row.get("artifact_sha256") and str(row["artifact_sha256"]) != actual_sha:
        raise RuntimeError("目标版本 GLB 哈希与登记值不一致")
    if row.get("operation") == "import" and row.get("source_sha256") and str(row["source_sha256"]) != actual_sha:
        raise RuntimeError("目标版本源哈希与 GLB 不一致")
    if row.get("manifest_path"):
        manifest = _read_version_manifest(row)
        if not _manifest_matches_version(
            row,
            manifest,
            expected_cache_key=row.get("cache_key"),
            expected_parent_version=row.get("parent_version"),
        ):
            raise RuntimeError("目标版本 manifest 校验失败")
    activation = _activate_version_consistent(
        settings,
        asset_id=asset_id,
        version=version,
        glb_path=str(glb_path),
        manifest_path=row.get("manifest_path"),
        glb_sha256=actual_sha,
        action=action,
        actor=actor or "local-user",
        reason=reason,
    )
    return {"activation": activation, "version": db.get_version(settings, asset_id, version)}


def _run_blender_adapter(
    settings: Settings,
    *,
    script_name: str,
    config_path: Path,
    report_path: Path,
    job_dir: Path,
    log_prefix: str,
    timeout: int = 240,
) -> dict[str, Any]:
    blender_path = effective_tool_path(settings, "blender_path")
    if not blender_path or not Path(blender_path).is_file():
        raise RuntimeError(f"Blender 不可用: {blender_path}")
    script_path = Path(__file__).resolve().parent / "blender_scripts" / script_name
    if not script_path.is_file():
        raise RuntimeError(f"缺少 Blender 适配脚本: {script_path}")
    cmd = blender_script_command(
        blender_path,
        script_path,
        "--",
        "--config",
        str(config_path),
    )
    proc = subprocess.run(
        cmd,
        cwd=str(job_dir),
        text=True,
        capture_output=True,
        timeout=timeout,
        env=clean_subprocess_env(temp_dir=job_dir / "tmp"),
    )
    (job_dir / f"{log_prefix}_stdout.log").write_text(proc.stdout or "", encoding="utf-8")
    (job_dir / f"{log_prefix}_stderr.log").write_text(proc.stderr or "", encoding="utf-8")
    report = _read_json(report_path) if report_path.is_file() else {"ok": False, "error": "Blender 未生成报告"}
    if proc.returncode != 0 or not report.get("ok"):
        detail = report.get("error") or (proc.stderr or proc.stdout or "Blender 适配失败")
        raise RuntimeError(str(detail)[-1000:])
    return report


def _resolve_equipment_items(
    settings: Settings,
    params: dict[str, Any],
    *,
    allow_empty: bool = False,
    source_version: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Compatibility wrapper around the shared batch equipment validator."""
    return batch.resolve_equipment_items(
        settings,
        params,
        allow_empty=allow_empty,
        source_version=source_version,
    )


def _equipment_dependency_filename(slot: str, digest: str) -> str:
    safe_slot = re.sub(r"[^A-Za-z0-9_.-]+", "_", slot).strip("_") or "slot"
    return f"equipment_{safe_slot}_{digest[:16]}.glb"


def _assembly_manifest_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for item in items:
        entry: dict[str, Any] = {
            "slot": item["slot"],
            "equipment_id": item["equipment_id"],
            "equipment_type": item["definition"].get("equipment_type"),
            "name": item["definition"].get("name"),
            "bone": item["socket"].get("bone"),
            "socket_id": item["socket"].get("id"),
            "correction": item.get("correction") or {},
        }
        if item.get("source_glb_sha256"):
            entry["source_glb"] = item.get("source_glb")
            entry["source_glb_sha256"] = item.get("source_glb_sha256")
            entry["source_glb_relpath"] = item.get("published_relpath") or item.get("source_glb_relpath")
        result.append(entry)
    return result


def _assembly_draft_items(assembly_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for item in assembly_items:
        entry: dict[str, Any] = {
            "slot": item["slot"],
            "equipment_id": item["equipment_id"],
            "correction": item.get("correction") or {},
            "locked": True,
        }
        for key in ("source_glb_relpath", "source_glb_sha256"):
            if item.get(key):
                entry[key] = item[key]
        result.append(entry)
    return result


def _execute_equipment_pipeline(
    settings: Settings,
    asset: dict[str, Any],
    source_version: dict[str, Any],
    source_glb: Path,
    params: dict[str, Any],
    job_id: str,
    job_dir: Path,
    steps: StepRunner,
    emit: Callable[..., None],
) -> dict[str, Any]:
    preview = bool(params.get("preview"))
    _assert_derived_source_rest_ready("equip", source_version, allow_preview_candidate=preview)
    allow_empty = bool(params.get("allow_empty") or params.get("clear_existing"))
    items = _resolve_equipment_items(
        settings,
        params,
        allow_empty=allow_empty,
        source_version=source_version,
    )
    parent_artifact_sha256 = str(
        source_version.get("resolved_artifact_sha256")
        or _version_artifact_sha256(source_version, source_glb)
    )
    source_manifest_for_cache: dict[str, Any] = {}
    if source_version.get("manifest_path") and Path(source_version["manifest_path"]).is_file():
        raw_source_manifest = _read_json(Path(source_version["manifest_path"]))
        if isinstance(raw_source_manifest, dict):
            source_manifest_for_cache = raw_source_manifest
    equip_source_actions = _source_action_names(settings, source_version, source_glb, source_manifest_for_cache)
    # Equip preserves every source clip, so every source timeline event is in
    # scope for the cache identity; add/edit/delete must miss the old version.
    equip_timeline_snapshot = _timeline_event_snapshot(
        settings,
        asset_id=asset["id"],
        source_version=str(source_version.get("version") or ""),
        actions=None,
    )
    normalized_for_cache = {
        "allow_empty": allow_empty,
        "items": [
            {
                "slot": item["slot"],
                "equipment_id": item["equipment_id"],
                "equipment_version": item["definition"].get("version"),
                "socket_version": item["socket"].get("version"),
                "correction": item.get("correction") or {},
                "source_glb_sha256": item.get("source_glb_sha256"),
                "dependency_fingerprint": item.get("dependency_fingerprint"),
            }
            for item in items
        ],
        "timeline_events": equip_timeline_snapshot,
    }
    cache_key = make_cache_key(
        "equip",
        parent_artifact_sha256,
        normalized_for_cache,
        parent_version=str(source_version.get("version") or ""),
    )
    cached = _find_reusable_version(
        settings,
        asset_id=asset["id"],
        cache_key=cache_key,
        parent_version=str(source_version.get("version") or ""),
        parent_artifact_sha256=parent_artifact_sha256,
        preview=preview,
    )
    if cached:
        emit(job_id, event_type="cache_hit", message=f"命中装配缓存版本 {cached['version']}", data={"version": cached["version"], "cache_key": cache_key}, progress=98, step="缓存命中")
        cached_manifest = _read_version_manifest(cached)
        cached_assembly = (cached_manifest.get("assembly") or {}).get("items") if isinstance(cached_manifest.get("assembly"), dict) else None
        assembly_items = cached_assembly if isinstance(cached_assembly, list) and cached_assembly else _assembly_manifest_items(items)
        if not preview:
            db.record_assembly(settings, asset_id=asset["id"], source_version=source_version.get("version"), version=cached["version"], state="published", items=assembly_items, report_path=None, glb_path=cached.get("glb_path"), cache_key=cache_key)
            db.set_assembly_draft(settings, asset["id"], _assembly_draft_items(assembly_items))
            # Cache hits must be equivalent to a fresh publish, including the
            # preserved handwritten timeline events.  A publish interrupted
            # before the copy is repaired here; existing target state is kept.
            _preserve_timeline_events(
                settings,
                asset_id=asset["id"],
                source_version=str(source_version.get("version") or ""),
                target_version=str(cached["version"]),
                actions=equip_source_actions,
            )
        return {"asset_id": asset["id"], "version": cached["version"], "cache_hit": True, "glb_path": cached.get("glb_path"), "manifest_path": cached.get("manifest_path"), "equipment_items": [x["equipment_id"] for x in items], "candidate": cached.get("state") == "candidate"}
    source_inspect = _inspection_step(settings, steps, source_glb, job_dir, "source_inspect", 12)
    source_report = _read_json(Path(source_inspect["report_path"]))
    rig_info = source_report.get("rig") or {}
    if not rig_info.get("has_skin"):
        raise RuntimeError("装配需要带骨架和蒙皮的输入版本；请先完成骨骼绑定")
    if int(rig_info.get("unweighted_vertices") or 0) != 0:
        raise RuntimeError("输入版本存在未绑定顶点，不能装配")
    expected_bones = int(rig_info.get("joint_count") or 0)
    staged = job_dir / "staging" / "equipped.glb"
    staged.parent.mkdir(parents=True, exist_ok=True)
    report_path = job_dir / "equip_report.json"
    editable_blend = job_dir / "editable.blend"
    config_path = job_dir / "equip_config.json"
    _write_json(config_path, {
        "input_glb": str(source_glb),
        "output_glb": str(staged),
        "source_blend": str(editable_blend),
        "report_json": str(report_path),
        "items": items,
        "allow_empty": allow_empty,
    })
    def run_equip() -> dict[str, Any]:
        report = _run_blender_adapter(
            settings, script_name="apply_equipment.py", config_path=config_path,
            report_path=report_path, job_dir=job_dir, log_prefix="blender_equip",
        )
        return {"glb_path": str(staged), "report_path": str(report_path), "editable_blend": str(editable_blend) if editable_blend.is_file() else None, "items": report.get("items", []), "follow_checks_passed": bool(report.get("follow_checks_passed"))}
    equip_res = steps.run("blender_equip", progress=38, step="Blender 挂点装配", fn=run_equip, outputs=lambda r: [r["glb_path"], r["report_path"]] + ([r["editable_blend"]] if r.get("editable_blend") else []))
    result_inspect_path = job_dir / "result_inspect.json"
    def inspect_result() -> dict[str, Any]:
        report = inspect_glb(staged)
        _write_json(result_inspect_path, report)
        if not report.get("ok"):
            raise RuntimeError("装配产物检查未通过: " + "；".join(report.get("errors") or []))
        rig = report.get("rig") or {}
        if not rig.get("has_skin") or int(rig.get("unweighted_vertices") or 0) != 0:
            raise RuntimeError("装配产物存在骨架/未绑定顶点问题")
        return {"report_path": str(result_inspect_path), "inspection": compact_inspection(report)}
    inspect_res = steps.run("inspect_result", progress=58, step="检查装配产物", fn=inspect_result, outputs=lambda r: [r["report_path"]])
    declared_actions = _inspection_animation_names(inspect_res["inspection"])
    expected_durations = _inspection_animation_durations(source_report)
    godot_res = _godot_step(
        settings, steps, glb=staged, job_dir=job_dir,
        mode="rig" if declared_actions else "skin", progress=78,
        expected_bones=expected_bones, expected_action=declared_actions[0] if declared_actions else "",
        require_bend=False,
        expected_actions=declared_actions if declared_actions else None,
        expected_durations=expected_durations if declared_actions else None,
    )
    external_artifacts: dict[str, Path] = {}
    for item in items:
        source_dependency = item.get("source_glb")
        digest = str(item.get("source_glb_sha256") or "")
        if source_dependency and digest:
            filename = _equipment_dependency_filename(str(item["slot"]), digest)
            dependency_path = job_dir / "dependencies" / filename
            dependency_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(Path(str(source_dependency)), dependency_path)
            if sha256_file(dependency_path) != digest:
                raise RuntimeError(f"外部装备 {item['equipment_id']} 暂存后哈希不一致")
            item["published_relpath"] = f"reports/{filename}"
            external_artifacts[f"equipment_dependency_{item['slot']}"] = dependency_path
    assembly_items = _assembly_manifest_items(items)
    source_manifest = _read_json(Path(source_version["manifest_path"])) if source_version.get("manifest_path") and Path(source_version["manifest_path"]).is_file() else {}
    rest_fields = _rest_contract_fields(inspect_res["inspection"], source_manifest=source_manifest)
    source_actions = (inspect_res["inspection"].get("animations") or {}).get("names") or []
    manifest_payload = {
        "inspection": inspect_res["inspection"],
        "rig": source_manifest.get("rig") or {"bones": expected_bones, "template_id": params.get("template_id")},
        "actions": source_actions,
        "action_details": source_manifest.get("action_details") or [],
        "action_events": source_manifest.get("action_events") or [],
        "assembly": {"items": assembly_items, "follow_checks_passed": bool(equip_res.get("follow_checks_passed"))},
        "equipment_items": [x["equipment_id"] for x in items],
        "equipment_data_grade": (
            "none" if not items else
            "development_fixture" if (all((x["definition"].get("fixture") is True or x["definition"].get("data_grade") == "development_fixture") for x in items) and not any(x.get("source_glb") for x in items)) else "mixed_or_external"
        ),
        "godot": {"ok": True, "rule_version": GODOT_ANIMATION_VERIFY_RULE_VERSION, "result": godot_res.get("godot_result", {})},
        **rest_fields,
    }
    artifacts: dict[str, Path] = {
        "inspect_report": result_inspect_path,
        "equip_report": report_path,
        "godot_report": Path(godot_res["report_path"]),
        **external_artifacts,
    }
    if editable_blend.is_file():
        artifacts["editable_blend"] = editable_blend
    def publish() -> dict[str, Any]:
        return _publish_version(settings, asset=asset, source_version=source_version, operation="equip", cache_key=cache_key, job_id=job_id, staged_glb=staged, manifest_payload=manifest_payload, artifacts=artifacts, preview=preview, parent_artifact_sha256=parent_artifact_sha256)
    pub = steps.run("publish", progress=94, step="发布装配版本", fn=publish, outputs=lambda r: [r["manifest_path"], r["glb_path"]])
    if not preview:
        db.record_assembly(settings, asset_id=asset["id"], source_version=source_version.get("version"), version=pub["version"], state="published", items=assembly_items, report_path=str(report_path), glb_path=pub["glb_path"], cache_key=cache_key)
        db.set_assembly_draft(settings, asset["id"], _assembly_draft_items(assembly_items))
        _preserve_timeline_events(
            settings,
            asset_id=asset["id"],
            source_version=str(source_version.get("version") or ""),
            target_version=str(pub["version"]),
            actions=[str(name) for name in source_actions if str(name)],
        )
    return {"asset_id": asset["id"], "version": pub["version"], "cache_hit": False, "glb_path": pub["glb_path"], "manifest_path": pub["manifest_path"], "equipment_items": [x["equipment_id"] for x in items], "godot_ok": True, "candidate": preview}



def _action_cache_manifest_matches(
    manifest: dict[str, Any],
    *,
    action_ids: list[str],
    manual_ids: set[str],
    source_action_metadata: list[dict[str, Any]],
    policy: str,
    allow_manual: bool,
) -> bool:
    if not isinstance(manifest, dict):
        return False
    if manifest.get("action_policy") != policy:
        return False
    if "allow_replace_manual" not in manifest or bool(manifest.get("allow_replace_manual")) != bool(allow_manual):
        return False
    if sorted(str(x) for x in (manifest.get("manual_action_ids") or [])) != sorted(manual_ids):
        return False
    final_actions = {str(x) for x in (manifest.get("actions") or [])}
    if not set(action_ids).issubset(final_actions):
        return False
    details: dict[str, dict[str, Any]] = {}
    for item in manifest.get("action_details") or []:
        if not isinstance(item, dict):
            return False
        detail_id = str(item.get("id") or item.get("name") or "")
        if detail_id:
            details[detail_id] = item
    source_ids = {
        str(item.get("id") or item.get("name"))
        for item in source_action_metadata
        if isinstance(item, dict) and (item.get("id") or item.get("name"))
    }
    expected_manual = {mid for mid in manual_ids if mid in action_ids or mid in source_ids}
    if not allow_manual:
        for action_id in expected_manual:
            if action_id not in final_actions:
                return False
            detail = details.get(action_id)
            if not isinstance(detail, dict) or str(detail.get("source") or "") != "manual":
                return False
    return True


def _action_definition_metadata(definition: dict[str, Any] | None) -> dict[str, Any]:
    """Machine-readable action metadata shared by manifest, Godot checks and QA."""
    if not isinstance(definition, dict):
        return {}
    tracks = definition.get("tracks") if isinstance(definition.get("tracks"), list) else []
    track_bones: list[str] = []
    for track in tracks:
        if not isinstance(track, dict):
            continue
        bone = str(track.get("bone") or "")
        if bone and bone not in track_bones:
            track_bones.append(bone)
    events = [
        {**ev} for ev in (definition.get("events") or [])
        if isinstance(ev, dict)
    ]
    quality = definition.get("quality") if isinstance(definition.get("quality"), dict) else {}
    return {
        "name": str(definition.get("name") or definition.get("id") or ""),
        "description": str(definition.get("description") or ""),
        "data_grade": str(definition.get("data_grade") or "basic_placeholder"),
        "fps": int(definition.get("fps") or 12),
        "frame_end": int(definition.get("frame_end") or 0),
        "duration_seconds": float(definition.get("duration_seconds") or 0.0),
        "loop": bool(definition.get("loop", False)),
        "requires_equipment_slots": [str(item) for item in (definition.get("requires_equipment_slots") or [])],
        "track_bones": track_bones,
        "tracks": copy.deepcopy(tracks),
        "events": copy.deepcopy(events),
        "quality": copy.deepcopy(quality),
    }


def _action_event_key(action: str, event: dict[str, Any]) -> tuple[str, str, float, str, str]:
    try:
        event_time = float(event.get("time_seconds", event.get("time", 0.0)) or 0.0)
    except (TypeError, ValueError):
        event_time = -1.0
    return (
        str(action),
        str(event.get("type") or event.get("event_type") or "event"),
        round(event_time, 6),
        str(event.get("from") or ""),
        str(event.get("to") or ""),
    )


def _validate_action_events(
    event_list: list[dict[str, Any]],
    *,
    action_durations: dict[str, float],
    export_fps: int,
    socket_bakes: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    validation: list[dict[str, Any]] = []
    for raw in event_list:
        action = str(raw.get("action") or "")
        event_type = str(raw.get("type") or raw.get("event_type") or "event")
        raw_time = raw.get("time_seconds", raw.get("time", 0.0))
        try:
            event_time = float(raw_time)
        except (TypeError, ValueError):
            event_time = float("nan")
        duration = float(action_durations.get(action, 0.0))
        within = math.isfinite(event_time) and -1e-6 <= event_time <= duration + 1e-6
        entry: dict[str, Any] = {
            "action": action,
            "type": event_type,
            "time_seconds": round(event_time, 6) if math.isfinite(event_time) else None,
            "duration_seconds": round(duration, 6),
            "within_duration": bool(within),
            "ok": bool(within),
        }
        if event_type == "socket_switch":
            from_slot = str(raw.get("from") or "")
            to_slot = str(raw.get("to") or "")
            expected_frame = int(round(event_time * float(export_fps))) if math.isfinite(event_time) else -1
            bake = next((
                item for item in socket_bakes
                if isinstance(item, dict)
                and str(item.get("action") or "") == action
                and str(item.get("from_slot") or "") == from_slot
                and str(item.get("to_slot") or "") == to_slot
            ), None)
            entry.update({
                "from": from_slot,
                "to": to_slot,
                "expected_switch_frame": expected_frame,
                "bake_switch_frame": bake.get("switch_frame") if isinstance(bake, dict) else None,
                "socket_bake_present": bool(bake),
                "ok": bool(
                    within
                    and isinstance(bake, dict)
                    and int(bake.get("switch_frame", -1)) == expected_frame
                ),
            })
        validation.append(entry)
        if not entry["ok"]:
            raise RuntimeError("动作事件标记校验失败: " + json.dumps(entry, ensure_ascii=False))
    return validation


def _expected_action_equipment(
    source_manifest: dict[str, Any],
    *,
    sockets: list[dict[str, Any]],
    socket_bakes: list[dict[str, Any]],
    event_list: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Map persisted assembly equipment to final GLB mesh nodes and expected bones."""
    assembly = source_manifest.get("assembly") if isinstance(source_manifest.get("assembly"), dict) else {}
    raw_items = assembly.get("items") if isinstance(assembly.get("items"), list) else []
    socket_by_slot = {
        str(socket.get("slot") or ""): socket
        for socket in sockets if isinstance(socket, dict) and socket.get("slot")
    }
    bakes_by_mesh: dict[str, list[dict[str, Any]]] = {}
    for bake in socket_bakes:
        if isinstance(bake, dict) and bake.get("mesh_object"):
            bakes_by_mesh.setdefault(str(bake["mesh_object"]), []).append(bake)
    expected: list[dict[str, Any]] = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        slot = str(item.get("slot") or "")
        equipment_id = str(item.get("equipment_id") or "")
        if not slot or not equipment_id:
            continue
        mesh_node = f"WAS_Equip_{slot.replace('.', '_')}_{equipment_id.split('.')[-1]}"
        entry: dict[str, Any] = {
            "mesh_node": mesh_node,
            "slot": slot,
            "equipment_id": equipment_id,
            "bone": str(item.get("bone") or ""),
            "equipment_type": str(item.get("equipment_type") or ""),
        }
        for bake in bakes_by_mesh.get(mesh_node, []):
            action_name = str(bake.get("action") or "")
            from_slot = str(bake.get("from_slot") or "")
            to_slot = str(bake.get("to_slot") or "")
            matching_event = next((
                ev for ev in event_list
                if isinstance(ev, dict)
                and str(ev.get("action") or "") == action_name
                and str(ev.get("type") or ev.get("event_type") or "") == "socket_switch"
                and str(ev.get("from") or "") == from_slot
                and str(ev.get("to") or "") == to_slot
            ), None)
            if matching_event is None:
                continue
            try:
                switch_time = float(matching_event.get("time_seconds", matching_event.get("time", 0.0)) or 0.0)
            except (TypeError, ValueError):
                continue
            target_socket = socket_by_slot.get(to_slot) or {}
            entry.update({
                "switch_action": action_name,
                "switch_time": switch_time,
                "switch_from_bone": str(item.get("bone") or ""),
                "switch_to_slot": to_slot,
                "switch_to_bone": str(target_socket.get("bone") or ""),
            })
            break
        expected.append(entry)
    return expected


def _canonical_timeline_event(event: dict[str, Any]) -> dict[str, Any]:
    """Normalize one stored timeline row into a stable, comparable snapshot entry."""
    metadata = event.get("metadata") if isinstance(event.get("metadata"), dict) else {}
    target = event.get("target") if isinstance(event.get("target"), dict) else {}
    return {
        "time_seconds": round(float(event.get("time_seconds") or 0.0), 6),
        "event_type": str(event.get("event_type") or event.get("type") or "event"),
        "label": event.get("label"),
        "sound_id": event.get("sound_id"),
        "target": target,
        "metadata": metadata,
    }


def _timeline_event_snapshot(
    settings: Settings,
    *,
    asset_id: str,
    source_version: str,
    actions: list[str] | None,
) -> list[dict[str, Any]]:
    """Canonical snapshot of stored handwriting timeline state used as cache identity.

    ``actions=None`` puts every stored event of the source version in scope
    (equip preserves every source clip).  Otherwise only the listed preserved
    actions participate, so a generated or replaced clip never reuses stale
    source events.  Each in-scope action carries its stored timeline revision
    plus its content-ordered events, covering add, edit and delete.
    """
    if not source_version:
        return []
    wanted = None if actions is None else {str(item) for item in actions if str(item)}
    revisions = db.list_timeline_revisions(settings, asset_id, source_version)
    grouped: dict[str, list[dict[str, Any]]] = {}
    for event in db.list_timeline_events(settings, asset_id, source_version):
        action_name = str(event.get("action") or "")
        if not action_name or (wanted is not None and action_name not in wanted):
            continue
        grouped.setdefault(action_name, []).append(_canonical_timeline_event(event))
    scope = set(grouped)
    scope.update(
        name for name, revision in revisions.items()
        if int(revision) > 0 and (wanted is None or name in wanted)
    )
    snapshot: list[dict[str, Any]] = []
    for action_name in sorted(scope):
        events = sorted(
            grouped.get(action_name, []),
            key=lambda item: json.dumps(item, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
        )
        snapshot.append({
            "action": action_name,
            "revision": int(revisions.get(action_name, 0)),
            "events": events,
        })
    return snapshot


def _source_action_names(
    settings: Settings,
    source_version: dict[str, Any],
    source_glb: Path,
    source_manifest: dict[str, Any] | None = None,
) -> list[str]:
    """Action names that exist in the source version, for preserved-event scoping."""
    manifest = source_manifest if isinstance(source_manifest, dict) else {}
    declared = manifest.get("actions")
    if isinstance(declared, list) and declared:
        return [str(name) for name in declared if str(name)]
    inspection = manifest.get("inspection") if isinstance(manifest.get("inspection"), dict) else {}
    animations = inspection.get("animations") if isinstance(inspection.get("animations"), dict) else {}
    names = animations.get("names")
    if isinstance(names, list):
        return [str(name) for name in names if str(name)]
    try:
        report = inspect_glb(source_glb)
    except Exception:  # noqa: BLE001
        return []
    return [str(name) for name in ((report.get("animations") or {}).get("names") or []) if str(name)]


def _predicted_preserved_action_ids(
    source_actions: list[str],
    action_ids: list[str],
    *,
    policy: str,
    manual_ids: set[str],
    allow_replace_manual: bool,
) -> list[str]:
    """Mirror apply_actions.py ``should_keep`` to scope preserved timeline events."""
    existing = {str(name) for name in source_actions if str(name)}
    created: set[str] = set()
    for action_id in action_ids:
        action_id = str(action_id)
        exists = action_id in existing
        manual = action_id in manual_ids
        should_keep = exists and (
            policy in {"only_missing", "keep"} or (manual and not allow_replace_manual)
        )
        if not should_keep:
            created.add(action_id)
    return sorted(name for name in existing if name not in created)


def _preserve_timeline_events(
    settings: Settings,
    *,
    asset_id: str,
    source_version: str,
    target_version: str,
    actions: list[str],
) -> dict[str, int]:
    """Copy hand-edited timeline events for preserved actions to a derived version.

    Idempotent and safe on cache-hit retries: an action is copied only when the
    target version has never owned timeline state (revision 0 and no stored
    rows).  A target that already carries a previous copy or an independent
    user edit is never overwritten, duplicated or allowed to raise a revision
    conflict.  A crash between publish and this copy is repaired by the next
    cache-hit retry.
    """
    wanted = {str(item) for item in actions if str(item)}
    if not wanted or not source_version or not target_version or source_version == target_version:
        return {}
    grouped: dict[str, list[dict[str, Any]]] = {}
    for event in db.list_timeline_events(settings, asset_id, source_version):
        action_name = str(event.get("action") or "")
        if action_name in wanted:
            grouped.setdefault(action_name, []).append(event)
    copied: dict[str, int] = {}
    for action_name in sorted(grouped):
        if db.get_timeline_revision(settings, asset_id, target_version, action_name) != 0:
            continue
        if db.list_timeline_events(settings, asset_id, target_version, action_name):
            continue
        payload: list[dict[str, Any]] = []
        for event in grouped[action_name]:
            metadata = event.get("metadata") if isinstance(event.get("metadata"), dict) else {}
            payload.append({
                "time_seconds": float(event.get("time_seconds") or 0.0),
                "event_type": str(event.get("event_type") or event.get("type") or "event"),
                "label": event.get("label"),
                "sound_id": event.get("sound_id"),
                "target": event.get("target") or {},
                "metadata": {
                    **metadata,
                    "preserved_from_version": source_version,
                    "preserved_from_event_id": event.get("id"),
                },
            })
        try:
            db.replace_timeline_events(
                settings,
                asset_id=asset_id,
                version=target_version,
                action=action_name,
                events=payload,
                expected_revision=0,
            )
        except db.TimelineRevisionConflict:
            # A concurrent writer owns the target timeline now: keep their state.
            continue
        copied[action_name] = len(payload)
    return copied


def _execute_action_pipeline(
    settings: Settings,
    asset: dict[str, Any],
    source_version: dict[str, Any],
    source_glb: Path,
    params: dict[str, Any],
    job_id: str,
    job_dir: Path,
    steps: StepRunner,
    emit: Callable[..., None],
) -> dict[str, Any]:
    action_ids = [str(x) for x in (params.get("actions") or [])]
    if batch.two_handed_constraint_requested(params):
        raise RuntimeError("two_handed_constraint_unsupported: " + batch.TWO_HANDED_CONSTRAINT_MESSAGE)
    if not action_ids:
        raise RuntimeError("动作任务未选择任何动作")
    templates = load_templates(settings.templates_path)
    sockets = templates.get("sockets") or []
    action_map = {str(x.get("id")): x for x in templates.get("actions", [])}
    definitions = []
    for action_id in action_ids:
        definition = action_map.get(action_id)
        if not definition:
            raise RuntimeError(f"未知动作资源: {action_id}")
        template_id = str(params.get("template_id") or "standard_humanoid_18")
        compatible = definition.get("rig_templates") or []
        if compatible and template_id not in compatible:
            raise RuntimeError(f"动作 {action_id} 与骨架模板 {template_id} 不兼容")
        definitions.append(definition)
    policy = str(params.get("action_policy") or params.get("policy") or "only_missing")
    allow_manual = bool(params.get("allow_replace_manual", False))
    preview = bool(params.get("preview"))
    _assert_derived_source_rest_ready("actions", source_version, allow_preview_candidate=preview)
    template_id = str(params.get("template_id") or "standard_humanoid_18")
    source_manifest: dict[str, Any] = {}
    if source_version.get("manifest_path") and Path(source_version["manifest_path"]).is_file():
        raw_manifest = _read_json(Path(source_version["manifest_path"]))
        if isinstance(raw_manifest, dict):
            source_manifest = raw_manifest
    for definition in definitions:
        _, blocker = batch.action_blocker(
            definition, (source_manifest.get("inspection") or {}).get("rig") or {},
            batch._existing_equipment(source_manifest),
        )
        if blocker:
            raise RuntimeError(blocker)
    manual_ids: set[str] = set()
    for rec in db.list_asset_actions(settings, asset["id"], source_version.get("version")):
        if isinstance(rec.get("metadata"), dict) and rec["metadata"].get("source") == "manual":
            manual_ids.add(str(rec.get("action_id")))
    for detail in source_manifest.get("action_details") or []:
        if isinstance(detail, dict) and detail.get("source") == "manual":
            manual_ids.add(str(detail.get("id") or detail.get("name") or ""))
    manual_ids.discard("")
    source_action_metadata = [
        dict(detail) for detail in (source_manifest.get("action_details") or [])
        if isinstance(detail, dict)
    ]
    source_actions = [str(item) for item in (source_manifest.get("actions") or [])]
    parent_artifact_sha256 = str(
        source_version.get("resolved_artifact_sha256")
        or _version_artifact_sha256(source_version, source_glb)
    )
    existing_source_actions = _source_action_names(settings, source_version, source_glb, source_manifest)
    predicted_preserved_ids = _predicted_preserved_action_ids(
        existing_source_actions,
        action_ids,
        policy=policy,
        manual_ids=manual_ids,
        allow_replace_manual=allow_manual,
    )
    # Only clips that survive as preserved contribute handwritten timeline
    # state to the cached outcome; generated/replaced clips must not reuse it.
    action_timeline_snapshot = _timeline_event_snapshot(
        settings,
        asset_id=asset["id"],
        source_version=str(source_version.get("version") or ""),
        actions=predicted_preserved_ids,
    )
    cache_key = make_cache_key(
        "actions",
        parent_artifact_sha256,
        {
            "actions": action_ids,
            "action_policy": policy,
            "allow_replace_manual": allow_manual,
            "template_id": template_id,
            "definitions": definitions,
            "sockets": sockets,
            "manual_ids": sorted(manual_ids),
            "source_actions": source_actions,
            "source_action_metadata": source_action_metadata,
            "timeline_events": action_timeline_snapshot,
        },
        parent_version=str(source_version.get("version") or ""),
    )
    cached = _find_reusable_version(
        settings,
        asset_id=asset["id"],
        cache_key=cache_key,
        parent_version=str(source_version.get("version") or ""),
        parent_artifact_sha256=parent_artifact_sha256,
        preview=preview,
    )
    if cached:
        try:
            cached_manifest = _read_version_manifest(cached)
        except Exception:  # noqa: BLE001
            cached_manifest = {}
        if not _action_cache_manifest_matches(
            cached_manifest,
            action_ids=action_ids,
            manual_ids=manual_ids,
            source_action_metadata=source_action_metadata,
            policy=policy,
            allow_manual=allow_manual,
        ):
            # Disable this cache key on the offending immutable version, then
            # rebuild instead of reporting a false cache hit.
            db.update_version(settings, asset["id"], str(cached["version"]), cache_key=None)
            emit(
                job_id, event_type="cache_rejected",
                message=f"动作缓存 manifest 保护语义不一致，已淘汰并重建: {cached['version']}",
                level="warning",
                data={"version": cached["version"], "cache_key": cache_key},
                progress=8, step="动作缓存校验失败",
            )
            cached = None
    if cached:
        emit(job_id, event_type="cache_hit", message=f"命中动作缓存版本 {cached['version']}", data={"version": cached["version"], "cache_key": cache_key}, progress=98, step="缓存命中")
        if not preview:
            # A cache hit must be equivalent to a fresh publish, including the
            # preserved handwritten timeline events and action records.  A
            # publish interrupted before the copy is repaired here; existing
            # target timeline state is never overwritten.
            _preserve_timeline_events(
                settings,
                asset_id=asset["id"],
                source_version=str(source_version.get("version") or ""),
                target_version=str(cached["version"]),
                actions=predicted_preserved_ids,
            )
            observed_details = cached_manifest.get("action_details") if isinstance(cached_manifest, dict) else None
            if isinstance(observed_details, list) and observed_details:
                db.record_asset_actions(
                    settings,
                    asset["id"],
                    str(cached["version"]),
                    [item for item in observed_details if isinstance(item, dict)],
                )
        return {"asset_id": asset["id"], "version": cached["version"], "cache_hit": True, "glb_path": cached.get("glb_path"), "manifest_path": cached.get("manifest_path"), "actions": action_ids, "candidate": cached.get("state") == "candidate"}
    source_inspect = _inspection_step(settings, steps, source_glb, job_dir, "source_inspect", 12)
    source_report = _read_json(Path(source_inspect["report_path"]))
    rig_info = source_report.get("rig") or {}
    if not rig_info.get("has_skin"):
        raise RuntimeError("动作适配需要带骨架的输入版本；不会在动作步骤偷偷执行绑骨")
    if int(rig_info.get("unweighted_vertices") or 0) != 0:
        raise RuntimeError("输入版本存在未绑定顶点，不能应用动作")
    expected_bones = int(rig_info.get("joint_count") or 0)
    staged = job_dir / "staging" / "actions.glb"
    staged.parent.mkdir(parents=True, exist_ok=True)
    report_path = job_dir / "actions_report.json"
    editable_blend = job_dir / "editable.blend"
    config_path = job_dir / "actions_config.json"
    _write_json(config_path, {
        "input_glb": str(source_glb),
        "output_glb": str(staged),
        "source_blend": str(editable_blend),
        "report_json": str(report_path),
        "policy": policy,
        "allow_replace_manual": allow_manual,
        "manual_action_ids": sorted(manual_ids),
        "actions": definitions,
        "sockets": sockets,
        "active_action": action_ids[0],
    })
    def run_actions() -> dict[str, Any]:
        report = _run_blender_adapter(settings, script_name="apply_actions.py", config_path=config_path, report_path=report_path, job_dir=job_dir, log_prefix="blender_actions")
        return {
            "glb_path": str(staged),
            "report_path": str(report_path),
            "editable_blend": str(editable_blend) if editable_blend.is_file() else None,
            "created": report.get("created", []),
            "preserved": report.get("preserved", []),
            "final_actions": report.get("final_actions", []),
            "socket_bakes": report.get("socket_bakes", []),
            "switch_helper_bones": report.get("switch_helper_bones", []),
            "rest_record": report.get("rest_record"),
            "rest_record_sha256": report.get("rest_record_sha256"),
            "original_fps": report.get("original_fps"),
            "export_fps": report.get("export_fps"),
            "timebase_rescale": report.get("timebase_rescale") or [],
            "action_validation": report.get("action_validation") or [],
        }
    action_res = steps.run("blender_actions", progress=38, step="Blender 动作适配", fn=run_actions, outputs=lambda r: [r["glb_path"], r["report_path"]] + ([r["editable_blend"]] if r.get("editable_blend") else []))
    result_inspect_path = job_dir / "result_inspect.json"
    def inspect_result() -> dict[str, Any]:
        report = inspect_glb(staged)
        _write_json(result_inspect_path, report)
        if not report.get("ok"):
            raise RuntimeError("动作产物检查未通过: " + "；".join(report.get("errors") or []))
        rig = report.get("rig") or {}
        if not rig.get("has_skin") or int(rig.get("unweighted_vertices") or 0) != 0:
            raise RuntimeError("动作产物存在骨架/未绑定顶点问题")
        names = set((report.get("animations") or {}).get("names") or [])
        missing = [a for a in action_ids if a not in names]
        if missing:
            raise RuntimeError("动作产物缺少片段: " + ", ".join(missing))
        result_joints = set((rig.get("joint_names") or []))
        missing_helpers = [name for name in (action_res.get("switch_helper_bones") or []) if name not in result_joints]
        if missing_helpers:
            raise RuntimeError("动作产物缺少挂点烘焙辅助骨: " + ", ".join(missing_helpers))
        return {"report_path": str(result_inspect_path), "inspection": compact_inspection(report)}
    inspect_res = steps.run("inspect_result", progress=58, step="检查动作产物", fn=inspect_result, outputs=lambda r: [r["report_path"]])
    helper_names = [str(name) for name in (action_res.get("switch_helper_bones") or []) if str(name)]
    source_rest_record = source_manifest.get("rest_record") if isinstance(source_manifest.get("rest_record"), dict) else None
    output_rest_meta = ((inspect_res["inspection"].get("rig") or {}).get("rest_metadata") or {})
    output_rest_record = output_rest_meta.get("record") if isinstance(output_rest_meta.get("record"), dict) else None
    _assert_action_helper_rest_delta(source_rest_record, output_rest_record, helper_names)
    if helper_names and action_res.get("rest_record") != output_rest_record:
        def first_diff(left: Any, right: Any, path: str = "$") -> str:
            if type(left) is not type(right):
                return f"{path}: type {type(left).__name__}!={type(right).__name__}"
            if isinstance(left, dict):
                for key in sorted(set(left) | set(right)):
                    if key not in left or key not in right:
                        return f"{path}.{key}: missing side"
                    diff = first_diff(left[key], right[key], f"{path}.{key}")
                    if diff:
                        return diff
                return ""
            if isinstance(left, list):
                if len(left) != len(right):
                    return f"{path}: len {len(left)}!={len(right)}"
                for index, (a_item, b_item) in enumerate(zip(left, right)):
                    diff = first_diff(a_item, b_item, f"{path}[{index}]")
                    if diff:
                        return diff
                return ""
            return "" if left == right else f"{path}: {left!r}!={right!r}"
        detail = first_diff(action_res.get("rest_record"), output_rest_record)
        raise RuntimeError(f"动作脚本报告的 rest_record 与最终 GLB 元数据不一致: {detail}")
    rest_fields = _rest_contract_fields(
        inspect_res["inspection"],
        source_manifest=source_manifest,
        allow_record_change=bool(helper_names),
    )
    result_bones = int((inspect_res["inspection"].get("rig") or {}).get("joint_count") or expected_bones)
    final_actions = sorted(_inspection_animation_names(inspect_res["inspection"]))
    expected_durations = _inspection_animation_durations(source_report)
    for item in action_res.get("created", []):
        if not isinstance(item, dict) or not item.get("id"):
            continue
        duration = item.get("duration_seconds")
        if isinstance(duration, bool) or not isinstance(duration, (int, float)):
            continue
        if math.isfinite(float(duration)) and float(duration) >= 0.0:
            expected_durations[str(item["id"])] = float(duration)
    export_fps = 12
    raw_export_fps = action_res.get("export_fps")
    if isinstance(raw_export_fps, (int, float)) and not isinstance(raw_export_fps, bool):
        candidate_fps = int(raw_export_fps)
        if 0 < candidate_fps <= 120:
            export_fps = candidate_fps
    created_by_id: dict[str, dict[str, Any]] = {
        str(item["id"]): dict(item)
        for item in action_res.get("created", [])
        if isinstance(item, dict) and item.get("id")
    }
    preserved_by_id: dict[str, dict[str, Any]] = {
        str(item["id"]): dict(item)
        for item in action_res.get("preserved", [])
        if isinstance(item, dict) and item.get("id")
    }
    created_ids = set(created_by_id)
    preserved_ids = [name for name in final_actions if name not in created_ids]
    details_by_id: dict[str, dict[str, Any]] = {}
    for detail in source_manifest.get("action_details") or []:
        if isinstance(detail, dict) and (detail.get("id") or detail.get("name")):
            details_by_id[str(detail.get("id") or detail.get("name"))] = dict(detail)
    for name in final_actions:
        definition = action_map.get(name)
        template_meta = _action_definition_metadata(definition)
        existing = dict(details_by_id.get(name, {}))
        if name in created_by_id:
            item = created_by_id[name]
            merged: dict[str, Any] = {**existing, **template_meta, **item}
            merged["id"] = name
            merged["source"] = "generated"
            merged["name"] = str(item.get("name") or template_meta.get("name") or existing.get("name") or name)
            merged["fps"] = int(item.get("fps") or template_meta.get("fps") or export_fps)
            merged["export_fps"] = int(item.get("export_fps") or export_fps)
            merged["data_grade"] = str(template_meta.get("data_grade") or existing.get("data_grade") or "basic_placeholder")
            merged["quality"] = copy.deepcopy(template_meta.get("quality") or existing.get("quality") or {})
            merged["track_bones"] = list(template_meta.get("track_bones") or existing.get("track_bones") or [])
            merged["events"] = copy.deepcopy(template_meta.get("events") or existing.get("events") or [])
            merged["requires_equipment_slots"] = list(
                template_meta.get("requires_equipment_slots") or existing.get("requires_equipment_slots") or []
            )
            merged["loop"] = bool(template_meta.get("loop", item.get("loop", existing.get("loop", False))))
            merged["duration_seconds"] = float(
                item.get("duration_seconds") or template_meta.get("duration_seconds") or existing.get("duration_seconds") or 0.0
            )
            details_by_id[name] = merged
            continue
        item = preserved_by_id.get(name, {})
        merged = {**template_meta, **existing}
        merged["id"] = name
        if str(item.get("reason") or "") == "manual_protected" or name in manual_ids:
            merged["source"] = "manual"
        elif existing.get("source"):
            merged["source"] = str(existing.get("source"))
        else:
            merged["source"] = "preserved"
        merged["name"] = str(item.get("name") or existing.get("name") or template_meta.get("name") or name)
        merged["export_fps"] = export_fps
        if template_meta:
            merged["data_grade"] = str(existing.get("data_grade") or template_meta.get("data_grade") or "basic_placeholder")
            merged["quality"] = copy.deepcopy(existing.get("quality") or template_meta.get("quality") or {})
            merged["track_bones"] = list(template_meta.get("track_bones") or existing.get("track_bones") or [])
            merged["events"] = copy.deepcopy(template_meta.get("events") or existing.get("events") or [])
            merged["requires_equipment_slots"] = list(
                template_meta.get("requires_equipment_slots") or existing.get("requires_equipment_slots") or []
            )
            if not isinstance(merged.get("loop"), bool):
                merged["loop"] = bool(template_meta.get("loop", False))
        else:
            merged.setdefault("data_grade", "preserved_unclassified")
            merged.setdefault("quality", {
                "grip": "既有/手工片段，未重新评估握持",
                "foot_slide": "既有/手工片段，未重新测量脚滑",
                "loop": "既有/手工片段，未重新评估循环语义",
                "events": "以既有手写时间轴事件为准",
                "requires_equipment": [],
                "limitations": ["既有/手工片段不在内置 12 动作质量表内，质量等级未重新评估"],
            })
            merged.setdefault("track_bones", [])
            merged.setdefault("events", [])
            merged.setdefault("requires_equipment_slots", [])
        details_by_id[name] = merged
    action_details = [details_by_id[name] for name in final_actions if name in details_by_id]

    event_by_key: dict[tuple[str, str, float, str, str], dict[str, Any]] = {}

    def add_event(raw_event: dict[str, Any], action_name: str | None = None) -> None:
        event = dict(raw_event)
        resolved_action = str(action_name or event.get("action") or "")
        if not resolved_action:
            return
        event["action"] = resolved_action
        key = _action_event_key(resolved_action, event)
        if key not in event_by_key:
            event_by_key[key] = event

    for raw_event in source_manifest.get("action_events") or []:
        if not isinstance(raw_event, dict):
            continue
        raw_action = str(raw_event.get("action") or "")
        if raw_action in preserved_ids:
            add_event({**{k: v for k, v in raw_event.items() if k != "action"}}, raw_action)
    for name in final_actions:
        definition = action_map.get(name)
        if not isinstance(definition, dict):
            continue
        for ev in definition.get("events") or []:
            if isinstance(ev, dict):
                add_event(ev, name)
    event_list = list(event_by_key.values())
    action_event_validation = _validate_action_events(
        event_list,
        action_durations=expected_durations,
        export_fps=export_fps,
        socket_bakes=action_res.get("socket_bakes") or [],
    )
    expected_action_meta: dict[str, dict[str, Any]] = {}
    for name in final_actions:
        detail = details_by_id.get(name, {})
        meta: dict[str, Any] = {
            "duration_seconds": float(expected_durations.get(name) or detail.get("duration_seconds") or 0.0),
            "fps": export_fps,
            "track_bones": [str(item) for item in (detail.get("track_bones") or [])],
            "events": [dict(ev) for ev in event_list if str(ev.get("action") or "") == name],
        }
        if isinstance(detail.get("loop"), bool):
            meta["loop"] = bool(detail["loop"])
        if detail.get("data_grade"):
            meta["data_grade"] = str(detail["data_grade"])
        expected_action_meta[name] = meta
    expected_equipment = _expected_action_equipment(
        source_manifest,
        sockets=sockets,
        socket_bakes=action_res.get("socket_bakes") or [],
        event_list=event_list,
    )
    godot_res = _godot_step(
        settings, steps, glb=staged, job_dir=job_dir, mode="rig", progress=78,
        expected_bones=result_bones, expected_action=action_ids[0], require_bend=False,
        expected_actions=final_actions, expected_durations=expected_durations,
        expected_action_meta=expected_action_meta,
        expected_equipment=expected_equipment,
        import_fps=export_fps,
    )
    manifest_payload = {
        "inspection": inspect_res["inspection"],
        "rig": {
            **(source_manifest.get("rig") or {"template_id": params.get("template_id")}),
            "bones": result_bones,
            "base_bones": expected_bones,
            "switch_helper_bones": action_res.get("switch_helper_bones") or [],
        },
        "assembly": source_manifest.get("assembly") or {},
        "equipment_items": source_manifest.get("equipment_items") or [],
        "actions": final_actions,
        "action_details": action_details,
        "action_policy": policy,
        "allow_replace_manual": allow_manual,
        "manual_action_ids": sorted(manual_ids),
        "source_actions": source_actions,
        "source_action_metadata": source_action_metadata,
        "action_events": event_list,
        "action_event_validation": action_event_validation,
        "action_validation": action_res.get("action_validation") or [],
        "action_library_capabilities": templates.get("action_capabilities") or {},
        "action_quality_policy": templates.get("action_quality_policy") or {},
        "export_fps": export_fps,
        "original_fps": action_res.get("original_fps"),
        "timebase_rescale": action_res.get("timebase_rescale") or [],
        "preserved_action_ids": preserved_ids,
        "socket_bake": action_res.get("socket_bakes") or [],
        "godot": {"ok": True, "rule_version": GODOT_ANIMATION_VERIFY_RULE_VERSION, "result": godot_res.get("godot_result", {})},
        **rest_fields,
    }
    artifacts = {"inspect_report": result_inspect_path, "actions_report": report_path, "godot_report": Path(godot_res["report_path"])}
    if editable_blend.is_file():
        artifacts["editable_blend"] = editable_blend
    def publish() -> dict[str, Any]:
        return _publish_version(settings, asset=asset, source_version=source_version, operation="actions", cache_key=cache_key, job_id=job_id, staged_glb=staged, manifest_payload=manifest_payload, artifacts=artifacts, preview=preview, parent_artifact_sha256=parent_artifact_sha256)
    pub = steps.run("publish", progress=94, step="发布动作版本", fn=publish, outputs=lambda r: [r["manifest_path"], r["glb_path"]])
    if not preview:
        db.record_asset_actions(settings, asset["id"], pub["version"], action_details)
        _preserve_timeline_events(
            settings,
            asset_id=asset["id"],
            source_version=str(source_version.get("version") or ""),
            target_version=str(pub["version"]),
            actions=preserved_ids,
        )
    return {"asset_id": asset["id"], "version": pub["version"], "cache_hit": False, "glb_path": pub["glb_path"], "manifest_path": pub["manifest_path"], "actions": final_actions, "godot_ok": True, "candidate": preview}


def retarget_source_context(
    settings: Settings,
    asset: dict[str, Any],
    source_version: dict[str, Any],
    source_glb: Path,
) -> dict[str, Any]:
    """Analyze the current source GLB and compare it with the stored mapping."""
    templates = load_templates(settings.templates_path)
    template_id = skeleton_retarget.TARGET_HUMANOID_TEMPLATE
    try:
        report = skeleton_retarget.analyze_skeleton_mapping(source_glb, templates, template_id=template_id)
    except ValueError as exc:
        return {
            "report": None,
            "record": db.get_retarget_mapping(settings, asset["id"]),
            "gate": {"ok": False, "state": "blocked", "code": "retarget_source_not_skinned", "message": str(exc)},
            "templates": templates,
            "template_id": template_id,
        }
    record = db.get_retarget_mapping(settings, asset["id"])
    gate = skeleton_retarget.mapping_record_state(
        record,
        asset_version=str(source_version.get("version") or ""),
        actual_sha256=str((report.get("source") or {}).get("glb_sha256") or ""),
        actual_bytes=int((report.get("source") or {}).get("bytes") or 0),
        joint_names=list((report.get("source") or {}).get("joint_names") or []),
        template_id=template_id,
    )
    return {"report": report, "record": record, "gate": gate, "templates": templates, "template_id": template_id}


def _execute_retarget_preview_pipeline(
    settings: Settings,
    asset: dict[str, Any],
    source_version: dict[str, Any],
    source_glb: Path,
    params: dict[str, Any],
    job_id: str,
    job_dir: Path,
    steps: StepRunner,
    emit: Callable[..., None],
) -> dict[str, Any]:
    """Bake standard action clips onto a heterogenous skeleton as a preview candidate.

    Always publishes a candidate (never latest / published pointer) and always
    verifies the result with real Godot import + per-clip deformation checks.
    """
    raw_actions = params.get("actions")
    action_ids = [str(item) for item in raw_actions] if isinstance(raw_actions, list) else list(skeleton_retarget.RETARGET_PREVIEW_ACTIONS)
    template_id = skeleton_retarget.TARGET_HUMANOID_TEMPLATE
    gate_info = retarget_source_context(settings, asset, source_version, source_glb)
    report = gate_info.get("report")
    record = gate_info.get("record")
    gate = gate_info.get("gate") or {}
    templates = gate_info["templates"]
    if not isinstance(report, dict):
        raise RuntimeError(f"{gate.get('code') or 'retarget_source_not_skinned'}: {gate.get('message') or '源 GLB 无有效骨架'}")
    if report.get("status") != "mapped":
        first = (report.get("blockers") or [{}])[0]
        raise RuntimeError(
            f"retarget_mapping_blocked: 核心角色 {report.get('mapped_count')}/{report.get('total_roles')} 可映射；"
            f"{first.get('role', '')}: {first.get('message', '')}"
        )
    if not gate.get("ok"):
        raise RuntimeError(f"{gate.get('code') or 'retarget_mapping_missing'}: {gate.get('message') or '骨架映射记录不可用'}")
    if str((record or {}).get("report_sha256") or "") != str(report.get("mapping_sha256") or ""):
        raise RuntimeError("retarget_mapping_stale: 浏览器端保存的映射与当前服务端重新分析结果不一致，请重新分析并保存映射")
    try:
        definitions = skeleton_retarget.resolve_preview_actions(templates, action_ids, template_id)
    except ValueError as exc:
        raise RuntimeError(f"retarget_action_unsupported: {exc}") from exc
    action_ids = [str(item["id"]) for item in definitions]
    parent_artifact_sha256 = str(
        source_version.get("resolved_artifact_sha256")
        or _version_artifact_sha256(source_version, source_glb)
    )
    cache_key = make_cache_key(
        RETARGET_PREVIEW_OPERATION,
        parent_artifact_sha256,
        {
            "actions": action_ids,
            "mapping_sha256": report.get("mapping_sha256"),
            "rule_version": skeleton_retarget.RETARGET_RULE_VERSION,
            "correction_version": skeleton_retarget.RETARGET_CORRECTION_VERSION,
        },
        parent_version=str(source_version.get("version") or ""),
    )
    cached = _find_reusable_version(
        settings,
        asset_id=asset["id"],
        cache_key=cache_key,
        parent_version=str(source_version.get("version") or ""),
        parent_artifact_sha256=parent_artifact_sha256,
        preview=True,
    )
    if cached:
        emit(job_id, event_type="cache_hit", message=f"命中重定向预览缓存候选 {cached['version']}", data={"version": cached["version"], "cache_key": cache_key}, progress=98, step="缓存命中")
        cached_manifest = _read_version_manifest(cached)
        return {
            "asset_id": asset["id"], "version": cached["version"], "cache_hit": True,
            "candidate": cached.get("state") == "candidate", "preview": True,
            "glb_path": cached.get("glb_path"), "manifest_path": cached.get("manifest_path"),
            "preview_actions": [f"was_retarget_{item}" for item in action_ids],
            "retarget": cached_manifest.get("retarget") or {},
        }
    staged = job_dir / "staging" / "retarget_preview.glb"
    staged.parent.mkdir(parents=True, exist_ok=True)
    bake_report_path = job_dir / "retarget_bake_report.json"
    def bake() -> dict[str, Any]:
        result = skeleton_retarget.bake_retarget_preview(source_glb, report, action_ids, templates, staged)
        _write_json(bake_report_path, result)
        return {"glb_path": str(staged), "report_path": str(bake_report_path), "bake": result}
    bake_res = steps.run(
        "bake_retarget", progress=35, step="烘焙重定向预览片段", fn=bake,
        outputs=lambda r: [r["glb_path"], r["report_path"]],
    )
    result_inspect_path = job_dir / "result_inspect.json"
    def inspect_result() -> dict[str, Any]:
        inspection = inspect_glb(staged)
        _write_json(result_inspect_path, inspection)
        if not inspection.get("ok"):
            raise RuntimeError("重定向预览产物检查未通过: " + "；".join(inspection.get("errors") or []))
        generated_names = list(bake_res["bake"].get("generated_action_names") or [])
        preservation = skeleton_retarget.verify_original_preserved(source_glb, staged, generated_names)
        if not preservation.get("ok"):
            raise RuntimeError("重定向预览未保留原始片段/贴图/网格或访问器: " + json.dumps(preservation, ensure_ascii=False))
        names = list((inspection.get("animations") or {}).get("names") or [])
        missing = [name for name in generated_names if name not in names]
        if missing:
            raise RuntimeError("重定向预览缺少生成的片段: " + ", ".join(missing))
        validation = skeleton_retarget.validate_preview_metrics(bake_res["bake"], report)
        if not validation.get("ok"):
            raise RuntimeError("重定向预览几何/接地/形变门禁失败: " + "；".join(validation.get("failures") or []))
        return {
            "report_path": str(result_inspect_path),
            "inspection": compact_inspection(inspection),
            "preservation": preservation,
            "validation": validation,
        }
    inspect_res = steps.run("inspect_retarget_preview", progress=55, step="检查重定向预览产物", fn=inspect_result, outputs=lambda r: [r["report_path"]])
    inspection = inspect_res["inspection"]
    declared_actions = [str(name) for name in ((inspection.get("animations") or {}).get("names") or [])]
    expected_durations = _inspection_animation_durations(inspection)
    if set(expected_durations) != set(declared_actions):
        raise RuntimeError("重定向预览产物缺少动作时长证据: " + ", ".join(sorted(set(declared_actions) - set(expected_durations))))
    generated_names = list(bake_res["bake"].get("generated_action_names") or [])
    joint_count = int((inspection.get("rig") or {}).get("joint_count") or report["source"]["joint_count"])
    godot_res = _godot_step(
        settings, steps, glb=staged, job_dir=job_dir, mode="rig", progress=78,
        expected_bones=joint_count, expected_action=generated_names[0], require_bend=False,
        expected_actions=declared_actions, expected_durations=expected_durations,
        import_fps=12,
    )
    godot_result = godot_res.get("godot_result", {})
    deformation = (godot_result.get("deformation_checks") or {}) if isinstance(godot_result, dict) else {}
    deformation_summary = {
        str(name): {
            "passed": bool((evidence or {}).get("passed")),
            "duration_seconds": (evidence or {}).get("duration_seconds"),
            "max_deformation_m": (evidence or {}).get("max_deformation_m"),
            "moved_vertices": (evidence or {}).get("moved_vertices"),
        }
        for name, evidence in deformation.items()
    }
    generated_set = set(generated_names)
    for name in generated_names:
        evidence = deformation_summary.get(name) or {}
        if not evidence.get("passed") or float(evidence.get("max_deformation_m") or 0.0) < 0.001:
            raise RuntimeError(f"重定向预览片段在 Godot 中未产生有效蒙皮形变: {name} {evidence}")
    # Real Godot world-space geometry evidence: the correction wrapper must be visible in
    # the imported scene (skeleton world scale / hips rest Y / skinned mesh world height).
    def _number_or_none(value: Any) -> float | None:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        number = float(value)
        return number if math.isfinite(number) else None

    declared_correction = report.get("correction") or {}
    godot_geometry = {
        "skeleton_global_scale": _number_or_none(godot_result.get("skeleton_global_scale")),
        "hips_global_rest_y_m": _number_or_none(godot_result.get("hips_global_rest_y_m")),
        "skinned_mesh_world_height_m": _number_or_none(godot_result.get("skinned_mesh_world_height_m")),
        "hips_bone_name": godot_result.get("hips_bone_name"),
    }
    geometry_failures: list[str] = []
    expected_scale = _number_or_none(declared_correction.get("height_scale"))
    expected_height = _number_or_none(declared_correction.get("scaled_height_m"))
    expected_hip = _number_or_none(declared_correction.get("scaled_hip_height_m"))
    if expected_scale is None or godot_geometry["skeleton_global_scale"] is None or abs(godot_geometry["skeleton_global_scale"] - expected_scale) > 0.005:
        geometry_failures.append(f"skeleton_global_scale:{godot_geometry['skeleton_global_scale']}!={expected_scale}")
    if expected_height is None or godot_geometry["skinned_mesh_world_height_m"] is None or abs(godot_geometry["skinned_mesh_world_height_m"] - expected_height) > 0.01:
        geometry_failures.append(f"skinned_mesh_world_height_m:{godot_geometry['skinned_mesh_world_height_m']}!={expected_height}")
    if expected_hip is None or godot_geometry["hips_global_rest_y_m"] is None or abs(godot_geometry["hips_global_rest_y_m"] - expected_hip) > 0.005:
        geometry_failures.append(f"hips_global_rest_y_m:{godot_geometry['hips_global_rest_y_m']}!={expected_hip}")
    if geometry_failures:
        raise RuntimeError("重定向预览 Godot 实际几何与声明校正不一致: " + "；".join(geometry_failures))
    applied_correction = bake_res["bake"].get("applied_correction") or {}
    if not applied_correction.get("applied"):
        raise RuntimeError("重定向预览未应用声明的身高/接地校正（applied_correction.applied != true）")
    original_names = [str(name) for name in (bake_res["bake"].get("source_original_actions") or [])]
    manifest_payload = {
        "inspection": inspection,
        "rig": {"bones": joint_count, "template_id": template_id, "source_rig": "heterogeneous_native"},
        "actions": declared_actions,
        "retarget": {
            "rule_version": skeleton_retarget.RETARGET_RULE_VERSION,
            "correction_version": skeleton_retarget.RETARGET_CORRECTION_VERSION,
            "template_id": template_id,
            "state": "preview_candidate_not_published",
            "mapping_record_id": (record or {}).get("asset_id"),
            "mapping_revision": (record or {}).get("revision"),
            "mapping_sha256": report.get("mapping_sha256"),
            "mapping_report_sha256": (record or {}).get("report_sha256"),
            "mapped_count": report.get("mapped_count"),
            "total_roles": report.get("total_roles"),
            "source_glb_sha256": report["source"]["glb_sha256"],
            "source_joint_count": report["source"]["joint_count"],
            "source_original_actions": original_names,
            "original_actions": original_names,
            "preview_actions": generated_names,
            "generated_from_actions": {f"was_retarget_{item['id']}": item["id"] for item in definitions},
            "correction": report.get("correction"),
            "proportions": report.get("proportions"),
            "unmapped_bones": report.get("unmapped_bones"),
            "axis_corrections": {
                role: {
                    "source_bone": entry.get("source_bone"),
                    "axis_correction_matrix": entry.get("axis_correction_matrix"),
                    "rest_world_position": entry.get("rest_world_position"),
                    "rest_world_basis": entry.get("rest_world_basis"),
                    "bone_length_m": entry.get("bone_length_m"),
                }
                for role, entry in (report.get("roles") or {}).items()
            },
            "correction_applied": applied_correction,
            "godot_geometry": godot_geometry,
            "metrics": bake_res["bake"].get("metrics"),
            "validation": inspect_res.get("validation"),
            "preservation": inspect_res.get("preservation"),
            "godot_deformation": deformation_summary,
            "candidate_published": False,
        },
        "godot": {"ok": True, "rule_version": GODOT_ANIMATION_VERIFY_RULE_VERSION, "result": godot_res.get("godot_result", {})},
    }
    artifacts: dict[str, Path] = {
        "inspect_report": result_inspect_path,
        "godot_report": Path(godot_res["report_path"]),
        "retarget_bake_report": bake_report_path,
    }
    def publish() -> dict[str, Any]:
        return _publish_version(
            settings, asset=asset, source_version=source_version, operation=RETARGET_PREVIEW_OPERATION,
            cache_key=cache_key, job_id=job_id, staged_glb=staged, manifest_payload=manifest_payload,
            artifacts=artifacts, preview=True, parent_artifact_sha256=parent_artifact_sha256,
        )
    pub = steps.run("publish", progress=94, step="发布重定向预览候选", fn=publish, outputs=lambda r: [r["manifest_path"], r["glb_path"]])
    return {
        "asset_id": asset["id"], "version": pub["version"], "cache_hit": False,
        "candidate": True, "preview": True, "glb_path": pub["glb_path"], "manifest_path": pub["manifest_path"],
        "preview_actions": generated_names,
        "retarget": manifest_payload["retarget"],
    }


def _execute_mesh_repair_pipeline(
    settings: Settings,
    asset: dict[str, Any],
    source_version: dict[str, Any],
    source_glb: Path,
    params: dict[str, Any],
    job_id: str,
    job_dir: Path,
    steps: StepRunner,
    emit: Callable[..., None],
) -> dict[str, Any]:
    fill_holes = bool(params.get("fill_holes", True))
    recalc_normals = bool(params.get("recalc_normals", False))
    decimate = bool(params.get("decimate", False))
    if not (fill_holes or recalc_normals or decimate):
        raise RuntimeError("至少选择一种网格修复或安全减面操作")
    try:
        decimate_ratio = float(params.get("decimate_ratio", 0.5))
    except (TypeError, ValueError) as exc:
        raise RuntimeError("减面比例必须为数字") from exc
    if decimate_ratio < 0.05 or decimate_ratio > 0.95:
        raise RuntimeError("减面比例必须在 0.05–0.95 之间")
    max_hole_edges = int(params.get("max_hole_edges") or 64)
    if max_hole_edges < 3 or max_hole_edges > 512:
        raise RuntimeError("小孔洞边界边上限必须在 3–512 之间")
    preview = bool(params.get("preview"))
    # Mesh repair must work before binding for unskinned humanoid/equipment/mount
    # assets.  Gate on the actual GLB skin presence, never on the asset kind
    # label: skinned sources still require a confirmed authoritative rest record.
    source_probe = inspect_glb(source_glb)
    source_has_skin = bool((source_probe.get("rig") or {}).get("has_skin"))
    if source_has_skin:
        _assert_derived_source_rest_ready("mesh_repair", source_version, allow_preview_candidate=preview)
    normalized = {
        "fill_holes": fill_holes,
        "recalc_normals": recalc_normals,
        "decimate": decimate,
        "decimate_ratio": decimate_ratio,
        "max_hole_edges": max_hole_edges,
    }
    parent_artifact_sha256 = str(
        source_version.get("resolved_artifact_sha256")
        or _version_artifact_sha256(source_version, source_glb)
    )
    parent_version = str(source_version.get("version") or "")
    cache_key = make_cache_key(
        "mesh_repair",
        parent_artifact_sha256,
        normalized,
        parent_version=parent_version,
    )
    cached = _find_reusable_version(
        settings,
        asset_id=asset["id"],
        cache_key=cache_key,
        parent_version=parent_version,
        parent_artifact_sha256=parent_artifact_sha256,
        preview=preview,
    )
    if cached:
        emit(
            job_id,
            event_type="cache_hit",
            message=f"命中网格修复缓存版本 {cached['version']}",
            data={"version": cached["version"], "cache_key": cache_key},
            progress=98,
            step="缓存命中",
        )
        manifest = _read_json(Path(str(cached.get("manifest_path")))) if cached.get("manifest_path") and Path(str(cached.get("manifest_path"))).is_file() else {}
        return {
            "asset_id": asset["id"],
            "version": cached["version"],
            "cache_hit": True,
            "glb_path": cached.get("glb_path"),
            "manifest_path": cached.get("manifest_path"),
            "repair": manifest.get("repair", {}),
            "candidate": cached.get("state") == "candidate",
        }
    source_inspect = _inspection_step(settings, steps, source_glb, job_dir, "source_inspect", 12)
    source_inspection = source_inspect["inspection"]
    if not source_inspection.get("ok"):
        raise RuntimeError("源版本未通过 GLB 完整性检查，不能自动修复")
    source_summary = source_inspection.get("summary") or {}
    source_topology = source_inspection.get("topology") or {}
    if int(source_summary.get("mesh_count") or 0) <= 0:
        raise RuntimeError("源版本不含可修复的网格对象")
    staged = job_dir / "staging" / "repaired.glb"
    editable_blend = job_dir / "editable" / "mesh_repair.blend"
    report_path = job_dir / "mesh_repair_report.json"
    config_path = job_dir / "mesh_repair_config.json"
    staged.parent.mkdir(parents=True, exist_ok=True)
    editable_blend.parent.mkdir(parents=True, exist_ok=True)
    _write_json(config_path, {
        "input_glb": str(source_glb),
        "output_glb": str(staged),
        "source_blend": str(editable_blend),
        "report_json": str(report_path),
        **normalized,
    })

    def run_repair() -> dict[str, Any]:
        report = _run_blender_adapter(
            settings,
            script_name="mesh_repair.py",
            config_path=config_path,
            report_path=report_path,
            job_dir=job_dir,
            log_prefix="blender_mesh_repair",
            timeout=240,
        )
        return {
            "glb_path": str(staged),
            "report_path": str(report_path),
            "editable_blend": str(editable_blend) if editable_blend.is_file() else None,
            "changes": report.get("changes") or {},
            "operations": report.get("operations") or [],
            "warnings": report.get("warnings") or [],
        }

    repair_res = steps.run(
        "blender_mesh_repair",
        progress=34,
        step="Blender 网格修复与减面",
        fn=run_repair,
        outputs=lambda r: [r["glb_path"], r["report_path"]] + ([r["editable_blend"]] if r.get("editable_blend") else []),
    )
    result_inspect_path = job_dir / "result_inspect.json"

    def inspect_result() -> dict[str, Any]:
        report = inspect_glb(staged)
        _write_json(result_inspect_path, report)
        if not report.get("ok"):
            raise RuntimeError("修复产物检查未通过: " + "；".join(report.get("errors") or []))
        after_topology = report.get("topology") or {}
        after_summary = report.get("summary") or {}
        if int(after_summary.get("mesh_count") or 0) != int(source_summary.get("mesh_count") or 0):
            raise RuntimeError("修复改变了网格对象数量")
        for key in ("material_count", "texture_count", "image_count"):
            if int(after_summary.get(key) or 0) < int(source_summary.get(key) or 0):
                raise RuntimeError(f"修复后 {key} 减少，拒绝发布")
        if int(after_topology.get("non_manifold_edges") or 0) > int(source_topology.get("non_manifold_edges") or 0):
            raise RuntimeError("修复后非流形边增加，拒绝发布")
        if fill_holes and int(source_topology.get("boundary_edges") or 0) > 0:
            if int(after_topology.get("boundary_edges") or 0) >= int(source_topology.get("boundary_edges") or 0):
                raise RuntimeError("孔洞修复未降低边界边数量")
        changes = repair_res.get("changes") or {}
        if not any(int(changes.get(key) or 0) > 0 for key in ("added_faces", "normals_changed", "reduced_triangles")):
            raise RuntimeError("修复报告没有可验证的几何变化")
        if decimate and int(changes.get("reduced_triangles") or 0) <= 0:
            raise RuntimeError("安全减面没有减少三角面")
        return {"report_path": str(result_inspect_path), "inspection": compact_inspection(report), "raw": report}

    inspect_res = steps.run(
        "inspect_result",
        progress=58,
        step="复检修复产物",
        fn=inspect_result,
        outputs=lambda r: [r["report_path"]],
    )
    raw_result = inspect_res.get("raw") or {}
    result_rig = raw_result.get("rig") or {}
    result_clips = (raw_result.get("animations") or {}).get("names") or []
    declared_actions = [str(name) for name in result_clips]
    expected_durations = _inspection_animation_durations(source_inspection)
    if result_rig.get("has_skin"):
        mode = "rig" if result_clips else "skin"
        expected_bones = int(result_rig.get("joint_count") or 0)
        expected_action = str(result_clips[0]) if result_clips else ""
    else:
        mode = "static"
        expected_bones = 0
        expected_action = ""
    godot_res = _godot_step(
        settings,
        steps,
        glb=staged,
        job_dir=job_dir,
        mode=mode,
        progress=78,
        expected_bones=expected_bones,
        expected_action=expected_action,
        require_bend=False,
        expected_actions=declared_actions if mode == "rig" else None,
        expected_durations=expected_durations if mode == "rig" else None,
    )
    repair_report = _read_json(report_path) if report_path.is_file() else {}
    source_manifest = _read_version_manifest(source_version) if source_version.get("manifest_path") else {}
    rest_fields = _rest_contract_fields(inspect_res["inspection"], source_manifest=source_manifest)
    manifest_repair = {
        "parameters": normalized,
        "operations": repair_report.get("operations") or [],
        "warnings": repair_report.get("warnings") or [],
        "changes": repair_report.get("changes") or {},
        "before_topology": source_topology,
        "after_topology": raw_result.get("topology") or {},
        "texture_recheck_required": bool(
            any(
                bool((mesh.get("fill") or {}).get("texture_recheck_required"))
                for mesh in (repair_report.get("per_mesh") or [])
                if isinstance(mesh, dict)
            )
        ),
        "skin_validation": repair_report.get("skin_validation") or {},
    }
    manifest_payload = {
        "inspection": inspect_res["inspection"],
        "repair": manifest_repair,
        "actions": declared_actions,
        "godot": {"ok": True, "rule_version": GODOT_ANIMATION_VERIFY_RULE_VERSION, "result": godot_res.get("godot_result", {})},
        **rest_fields,
    }
    artifacts = {
        "inspect_report": Path(result_inspect_path),
        "repair_report": report_path,
        "godot_report": Path(godot_res["report_path"]),
    }
    if editable_blend.is_file():
        artifacts["editable_blend"] = editable_blend

    def publish() -> dict[str, Any]:
        return _publish_version(
            settings,
            asset=asset,
            source_version=source_version,
            operation="mesh_repair",
            cache_key=cache_key,
            job_id=job_id,
            staged_glb=staged,
            manifest_payload=manifest_payload,
            artifacts=artifacts,
            preview=preview,
            parent_artifact_sha256=parent_artifact_sha256,
        )

    pub = steps.run(
        "publish",
        progress=94,
        step="发布网格修复版本",
        fn=publish,
        outputs=lambda r: [r["manifest_path"], r["glb_path"]],
    )
    return {
        "asset_id": asset["id"],
        "version": pub["version"],
        "cache_hit": False,
        "glb_path": pub["glb_path"],
        "manifest_path": pub["manifest_path"],
        "repair": manifest_repair,
        "godot_ok": True,
        "candidate": preview,
    }


def _normalize_weight_strokes(raw_strokes: Any) -> list[dict[str, Any]]:
    """Compatibility wrapper around the shared batch preflight validator."""
    return batch.normalize_weight_strokes(raw_strokes)


def _execute_weight_edit_pipeline(
    settings: Settings,
    asset: dict[str, Any],
    source_version: dict[str, Any],
    source_glb: Path,
    params: dict[str, Any],
    job_id: str,
    job_dir: Path,
    steps: StepRunner,
    emit: Callable[..., None],
) -> dict[str, Any]:
    strokes = _normalize_weight_strokes(params.get("strokes"))
    preview = bool(params.get("preview"))
    _assert_derived_source_rest_ready("weight_edit", source_version, allow_preview_candidate=preview)
    parent_artifact_sha256 = str(
        source_version.get("resolved_artifact_sha256")
        or _version_artifact_sha256(source_version, source_glb)
    )
    parent_version = str(source_version.get("version") or "")
    cache_key = make_cache_key(
        "weight_edit",
        parent_artifact_sha256,
        {"strokes": strokes},
        parent_version=parent_version,
    )
    cached = _find_reusable_version(
        settings,
        asset_id=asset["id"],
        cache_key=cache_key,
        parent_version=parent_version,
        parent_artifact_sha256=parent_artifact_sha256,
        preview=preview,
    )
    if cached:
        emit(
            job_id,
            event_type="cache_hit",
            message=f"命中权重修正缓存版本 {cached['version']}",
            data={"version": cached["version"], "cache_key": cache_key},
            progress=98,
            step="缓存命中",
        )
        manifest = _read_json(Path(str(cached.get("manifest_path")))) if cached.get("manifest_path") and Path(str(cached.get("manifest_path"))).is_file() else {}
        return {
            "asset_id": asset["id"],
            "version": cached["version"],
            "cache_hit": True,
            "glb_path": cached.get("glb_path"),
            "manifest_path": cached.get("manifest_path"),
            "weight_edit": manifest.get("weight_edit", {}),
            "candidate": cached.get("state") == "candidate",
        }
    source_inspect = _inspection_step(settings, steps, source_glb, job_dir, "source_inspect", 12)
    source_report = _read_json(Path(source_inspect["report_path"]))
    source_rig = source_report.get("rig") or {}
    if not source_rig.get("has_skin"):
        raise RuntimeError("权重笔刷需要带骨架和蒙皮的输入版本")
    if int(source_rig.get("unweighted_vertices") or 0) != 0:
        raise RuntimeError("源版本存在未绑定顶点，请先修复蒙皮再手工编辑")
    source_joint_names = sorted(str(name) for name in (source_rig.get("joint_names") or []))
    source_summary = source_report.get("summary") or {}
    source_topology = source_report.get("topology") or {}
    source_animations = (source_report.get("animations") or {}).get("names") or []
    source_manifest = _read_version_manifest(source_version) if source_version.get("manifest_path") else {}
    source_artifact_sha = sha256_file(source_glb)
    staged = job_dir / "staging" / "weights.glb"
    editable_blend = job_dir / "editable" / "weight_edit.blend"
    report_path = job_dir / "weight_edit_report.json"
    config_path = job_dir / "weight_edit_config.json"
    staged.parent.mkdir(parents=True, exist_ok=True)
    editable_blend.parent.mkdir(parents=True, exist_ok=True)
    _write_json(config_path, {
        "input_glb": str(source_glb),
        "output_glb": str(staged),
        "source_blend": str(editable_blend),
        "report_json": str(report_path),
        "strokes": strokes,
    })

    def run_weight_edit() -> dict[str, Any]:
        report = _run_blender_adapter(
            settings,
            script_name="edit_weights.py",
            config_path=config_path,
            report_path=report_path,
            job_dir=job_dir,
            log_prefix="blender_weight_edit",
            timeout=240,
        )
        return {
            "glb_path": str(staged),
            "report_path": str(report_path),
            "editable_blend": str(editable_blend) if editable_blend.is_file() else None,
            "changed_vertices": int(report.get("changed_vertices") or 0),
            "strokes": report.get("strokes") or [],
            "weight_validation": report.get("weight_validation") or {},
            "deformation_check": report.get("deformation_check") or {},
        }

    weight_res = steps.run(
        "blender_weight_edit",
        progress=38,
        step="Blender 权重笔刷与归一化",
        fn=run_weight_edit,
        outputs=lambda r: [r["glb_path"], r["report_path"]] + ([r["editable_blend"]] if r.get("editable_blend") else []),
    )
    result_inspect_path = job_dir / "result_inspect.json"

    def inspect_result() -> dict[str, Any]:
        report = inspect_glb(staged)
        _write_json(result_inspect_path, report)
        if not report.get("ok"):
            raise RuntimeError("权重修正产物检查未通过: " + "；".join(report.get("errors") or []))
        if sha256_file(staged) == source_artifact_sha:
            raise RuntimeError("权重修正未改变输出 GLB 内容")
        rig = report.get("rig") or {}
        if not rig.get("has_skin"):
            raise RuntimeError("权重修正产物丢失骨架/蒙皮")
        if int(rig.get("unweighted_vertices") or 0) != 0:
            raise RuntimeError("权重修正产物存在未绑定顶点")
        if int(rig.get("invalid_joint_references") or 0) != 0:
            raise RuntimeError("权重修正产物存在非法骨骼引用")
        if int(rig.get("max_influences") or 0) > 4:
            raise RuntimeError("权重修正产物最大权重影响数超过 4")
        if float(rig.get("max_weight_error") or 0.0) > 1e-5:
            raise RuntimeError("权重修正产物归一化误差超限")
        if sorted(str(name) for name in (rig.get("joint_names") or [])) != source_joint_names:
            raise RuntimeError("权重修正改变了骨骼列表")
        result_topology = report.get("topology") or {}
        if int(result_topology.get("triangles") or 0) != int(source_topology.get("triangles") or 0):
            raise RuntimeError("权重修正改变了网格拓扑/三角面数量")
        result_summary = report.get("summary") or {}
        for key in ("material_count", "texture_count", "image_count"):
            if int(result_summary.get(key) or 0) < int(source_summary.get(key) or 0):
                raise RuntimeError(f"权重修正后 {key} 减少")
        result_animations = (report.get("animations") or {}).get("names") or []
        missing_animations = [name for name in source_animations if name not in result_animations]
        if missing_animations:
            raise RuntimeError("权重修正丢失动作: " + ", ".join(missing_animations))
        if int(weight_res.get("changed_vertices") or 0) <= 0:
            raise RuntimeError("权重修正未改变任何顶点")
        deformation = weight_res.get("deformation_check") or {}
        if not deformation.get("passed"):
            raise RuntimeError("权重修正后测试骨骼变形复检未通过")
        return {"report_path": str(result_inspect_path), "inspection": compact_inspection(report), "raw": report}

    inspect_res = steps.run(
        "inspect_result",
        progress=62,
        step="复检蒙皮权重",
        fn=inspect_result,
        outputs=lambda r: [r["report_path"]],
    )
    raw_result = inspect_res.get("raw") or {}
    expected_bones = int((raw_result.get("rig") or {}).get("joint_count") or 0)
    result_clips = (raw_result.get("animations") or {}).get("names") or []
    declared_actions = [str(name) for name in result_clips]
    expected_durations = _inspection_animation_durations(source_report)
    godot_res = _godot_step(
        settings,
        steps,
        glb=staged,
        job_dir=job_dir,
        mode="rig" if result_clips else "skin",
        progress=80,
        expected_bones=expected_bones,
        expected_action=str(result_clips[0]) if result_clips else "",
        require_bend=False,
        expected_actions=declared_actions if declared_actions else None,
        expected_durations=expected_durations if declared_actions else None,
    )
    weight_report = _read_json(report_path) if report_path.is_file() else {}
    rest_fields = _rest_contract_fields(inspect_res["inspection"], source_manifest=source_manifest)
    manifest_weight = {
        "parameters": {
            "stroke_count": len(strokes),
            "target_bones": sorted({stroke["bone"] for stroke in strokes}),
            "modes": sorted({stroke["mode"] for stroke in strokes}),
        },
        "changed_vertices": int(weight_report.get("changed_vertices") or 0),
        "stroke_results": weight_report.get("strokes") or [],
        "weight_validation": weight_report.get("weight_validation") or {},
        "deformation_check": weight_report.get("deformation_check") or {},
        "coordinate_system": weight_report.get("coordinate_system") or "gltf_yup_to_blender_zup",
    }
    manifest_payload = {
        "inspection": inspect_res["inspection"],
        "rig": {"bones": expected_bones, "template_id": params.get("template_id") or "standard_humanoid_18"},
        "actions": result_clips,
        "weight_edit": manifest_weight,
        "godot": {"ok": True, "rule_version": GODOT_ANIMATION_VERIFY_RULE_VERSION, "result": godot_res.get("godot_result", {})},
        **rest_fields,
    }
    artifacts = {
        "inspect_report": Path(result_inspect_path),
        "weight_edit_report": report_path,
        "godot_report": Path(godot_res["report_path"]),
    }
    if editable_blend.is_file():
        artifacts["editable_blend"] = editable_blend

    def publish() -> dict[str, Any]:
        return _publish_version(
            settings,
            asset=asset,
            source_version=source_version,
            operation="weight_edit",
            cache_key=cache_key,
            job_id=job_id,
            staged_glb=staged,
            manifest_payload=manifest_payload,
            artifacts=artifacts,
            preview=preview,
            parent_artifact_sha256=parent_artifact_sha256,
        )

    pub = steps.run(
        "publish",
        progress=94,
        step="发布权重修正版本",
        fn=publish,
        outputs=lambda r: [r["manifest_path"], r["glb_path"]],
    )
    return {
        "asset_id": asset["id"],
        "version": pub["version"],
        "cache_hit": False,
        "glb_path": pub["glb_path"],
        "manifest_path": pub["manifest_path"],
        "weight_edit": manifest_weight,
        "godot_ok": True,
        "candidate": preview,
    }


def _execute_bone_edit_pipeline(
    settings: Settings,
    asset: dict[str, Any],
    source_version: dict[str, Any],
    source_glb: Path,
    params: dict[str, Any],
    job_id: str,
    job_dir: Path,
    steps: StepRunner,
    emit: Callable[..., None],
) -> dict[str, Any]:
    normalized_params = _normalize_bone_edit_params(params)
    edits = normalized_params["edits"]
    source_manifest = _assert_derived_source_rest_ready(
        "bone_edit", source_version, allow_preview_candidate=bool(params.get("preview"))
    )
    parent_artifact_sha256 = str(
        source_version.get("resolved_artifact_sha256")
        or _version_artifact_sha256(source_version, source_glb)
    )
    parent_version = str(source_version.get("version") or "")
    template_id = str(params.get("template_id") or (source_manifest.get("rig") or {}).get("template_id") or "standard_humanoid_18")
    try:
        template = template_by_id(template_id, settings.templates_path)
    except KeyError as exc:
        raise RuntimeError(f"未知 rig 模板: {template_id}") from exc
    cache_params = {
        **normalized_params,
        "template_id": template_id,
        "template_fingerprint": _fingerprint(template),
    }
    cache_key = make_cache_key(
        "bone_edit",
        parent_artifact_sha256,
        cache_params,
        parent_version=parent_version,
    )
    # Bone edits are a human-review workflow.  Every new execution is written
    # as an immutable candidate; publication always requires an explicit
    # confirmation call, even if the caller passes preview=false.
    cached = _find_reusable_version(
        settings,
        asset_id=asset["id"],
        cache_key=cache_key,
        parent_version=parent_version,
        parent_artifact_sha256=parent_artifact_sha256,
        preview=True,
    )
    if cached:
        emit(
            job_id,
            event_type="cache_hit",
            message=f"命中骨骼编辑缓存版本 {cached['version']}",
            data={"version": cached["version"], "cache_key": cache_key},
            progress=98,
            step="缓存命中",
        )
        manifest = _read_json(Path(str(cached.get("manifest_path")))) if cached.get("manifest_path") and Path(str(cached.get("manifest_path"))).is_file() else {}
        return {
            "asset_id": asset["id"],
            "version": cached["version"],
            "cache_hit": True,
            "glb_path": cached.get("glb_path"),
            "manifest_path": cached.get("manifest_path"),
            "bone_edit": manifest.get("bone_edit", {}),
            "godot_ok": True,
            "candidate": cached.get("state") == "candidate",
            "publication_state": cached.get("state"),
        }

    source_inspect = _inspection_step(settings, steps, source_glb, job_dir, "source_inspect", 12)
    source_report = _read_json(Path(source_inspect["report_path"]))
    source_rig = source_report.get("rig") or {}
    if not source_rig.get("has_skin"):
        raise RuntimeError("骨骼编辑需要带骨架和蒙皮的输入版本")
    if int(source_rig.get("unweighted_vertices") or 0) != 0:
        raise RuntimeError("源版本存在未绑定顶点，请先修复蒙皮再手工编辑骨骼")
    if int(source_rig.get("invalid_weight_components") or 0) != 0 or int(source_rig.get("invalid_joint_references") or 0) != 0:
        raise RuntimeError("源版本蒙皮权重非法，不能开始骨骼编辑")
    source_joint_names = sorted(str(name) for name in (source_rig.get("joint_names") or []))
    unknown_bones = [item["bone"] for item in edits if item["bone"] not in set(source_joint_names)]
    if unknown_bones:
        raise RuntimeError("编辑目标骨骼不存在: " + ", ".join(unknown_bones))
    source_summary = source_report.get("summary") or {}
    source_topology = source_report.get("topology") or {}
    source_animations = (source_report.get("animations") or {}).get("names") or []
    source_rest_fields = _rest_contract_fields(source_report)
    manifest_rest_record = source_manifest.get("rest_record") if isinstance(source_manifest.get("rest_record"), dict) else None
    if source_rest_fields and manifest_rest_record is not None:
        manifest_rest_sha = str(source_manifest.get("rest_record_sha256") or record_sha256(manifest_rest_record))
        if manifest_rest_sha != source_rest_fields["rest_record_sha256"]:
            raise RuntimeError("源 GLB 与 manifest 的 was_bone_rest 不一致")
    rest_record_for_config = source_rest_fields.get("rest_record") or manifest_rest_record
    if rest_record_for_config is None:
        rest_record_for_config, _armature_name = infer_rest_record_from_glb(source_glb, template=template)
    weight_policy = str(normalized_params.get("weight_policy") or "preserve")
    locked_regions = list(normalized_params.get("locked_regions") or [])
    source_artifact_sha = sha256_file(source_glb)
    staged = job_dir / "staging" / "bones.glb"
    editable_blend = job_dir / "editable" / "bone_edit.blend"
    report_path = job_dir / "bone_edit_report.json"
    config_path = job_dir / "bone_edit_config.json"
    staged.parent.mkdir(parents=True, exist_ok=True)
    editable_blend.parent.mkdir(parents=True, exist_ok=True)
    _write_json(config_path, {
        "input_glb": str(source_glb),
        "output_glb": str(staged),
        "source_blend": str(editable_blend),
        "report_json": str(report_path),
        "source_sha256": source_artifact_sha,
        "edits": edits,
        "weight_policy": weight_policy,
        "locked_regions": locked_regions,
        "template_id": template_id,
        "template_version": template.get("version"),
        "template": template,
        "rest_record": rest_record_for_config,
    })

    def run_bone_edit() -> dict[str, Any]:
        report = _run_blender_adapter(
            settings,
            script_name="bone_edit.py",
            config_path=config_path,
            report_path=report_path,
            job_dir=job_dir,
            log_prefix="blender_bone_edit",
            timeout=300,
        )
        migration = report.get("weight_migration") or {}
        validation = migration.get("weight_validation") or {}
        actual_policy = migration.get("policy")
        if actual_policy != weight_policy:
            raise RuntimeError(f"骨骼编辑权重策略不一致: {actual_policy!r} != {weight_policy!r}")
        if weight_policy == "preserve":
            if migration.get("recalculated") is not False or migration.get("preserved") is not True:
                raise RuntimeError("preserve 权重策略必须保持原权重且不得重算")
            if migration.get("changed_vertices") != 0 or migration.get("before_digest") != migration.get("after_digest"):
                raise RuntimeError("preserve 权重策略下权重摘要发生变化")
        else:
            if migration.get("recalculated") is not True:
                raise RuntimeError(f"权重策略 {weight_policy} 未执行重算")
            if migration.get("locked_vertices_changed") != 0:
                raise RuntimeError(f"权重策略 {weight_policy} 修改了锁定区域")
        if int(validation.get("unweighted_vertices") or 0) != 0:
            raise RuntimeError("骨骼编辑后存在未绑定顶点")
        if int(validation.get("max_influences") or 0) > 4:
            raise RuntimeError("骨骼编辑后最大影响数超过 4")
        if float(validation.get("max_weight_error") or 0.0) > 1e-5:
            raise RuntimeError("骨骼编辑后归一化误差超限")
        if not (report.get("changed_bones") or []):
            raise RuntimeError("骨骼编辑没有改变任何 rest 位置或长度")
        rest_record = report.get("rest_record")
        if not isinstance(rest_record, dict):
            raise RuntimeError("骨骼编辑产物缺少 was_bone_rest v2 记录")
        rest_errors = validate_rest_record(rest_record)
        if rest_errors:
            raise RuntimeError("骨骼编辑产物 was_bone_rest 非法: " + "; ".join(rest_errors[:10]))
        if report.get("rest_record_sha256") != record_sha256(rest_record):
            raise RuntimeError("骨骼编辑产物 was_bone_rest 哈希不一致")
        return {
            "glb_path": str(staged),
            "report_path": str(report_path),
            "editable_blend": str(editable_blend) if editable_blend.is_file() else None,
            "changed_bones": report.get("changed_bones") or [],
            "weight_migration": migration,
            "deformation_check": report.get("deformation_check") or {},
            "rest_record": rest_record,
            "rest_record_sha256": report.get("rest_record_sha256"),
            "rest_source": report.get("rest_source") or {},
            "weight_policy": weight_policy,
            "locked_regions": locked_regions,
        }

    bone_res = steps.run(
        "blender_bone_edit",
        progress=38,
        step="Blender 手动骨骼编辑与权重重算",
        fn=run_bone_edit,
        outputs=lambda r: [r["glb_path"], r["report_path"]] + ([r["editable_blend"]] if r.get("editable_blend") else []),
    )
    result_inspect_path = job_dir / "result_inspect.json"

    def inspect_result() -> dict[str, Any]:
        report = inspect_glb(staged)
        _write_json(result_inspect_path, report)
        if not report.get("ok"):
            raise RuntimeError("骨骼编辑产物检查未通过: " + "；".join(report.get("errors") or []))
        if sha256_file(staged) == source_artifact_sha:
            raise RuntimeError("骨骼编辑未改变输出 GLB 内容")
        rig = report.get("rig") or {}
        if not rig.get("has_skin"):
            raise RuntimeError("骨骼编辑产物丢失骨架/蒙皮")
        if int(rig.get("unweighted_vertices") or 0) != 0:
            raise RuntimeError("骨骼编辑产物存在未绑定顶点")
        if int(rig.get("invalid_joint_references") or 0) != 0 or int(rig.get("invalid_weight_components") or 0) != 0:
            raise RuntimeError("骨骼编辑产物存在非法骨骼引用或权重分量")
        if int(rig.get("max_influences") or 0) > 4:
            raise RuntimeError("骨骼编辑产物最大权重影响数超过 4")
        if float(rig.get("max_weight_error") or 0.0) > 1e-5:
            raise RuntimeError("骨骼编辑产物归一化误差超限")
        if sorted(str(name) for name in (rig.get("joint_names") or [])) != source_joint_names:
            raise RuntimeError("骨骼编辑改变了骨骼列表")
        result_topology = report.get("topology") or {}
        if int(result_topology.get("triangles") or 0) != int(source_topology.get("triangles") or 0):
            raise RuntimeError("骨骼编辑改变了网格拓扑/三角面数量")
        result_summary = report.get("summary") or {}
        for key in ("material_count", "texture_count", "image_count"):
            if int(result_summary.get(key) or 0) < int(source_summary.get(key) or 0):
                raise RuntimeError(f"骨骼编辑后 {key} 减少")
        result_animations = (report.get("animations") or {}).get("names") or []
        if [str(name) for name in result_animations] != [str(name) for name in source_animations]:
            raise RuntimeError("骨骼编辑改变了动作片段列表")
        rest_fields_check = _rest_contract_fields(report, required=True)
        if rest_fields_check["rest_record_sha256"] != bone_res["rest_record_sha256"]:
            raise RuntimeError("骨骼编辑 GLB extras 与 Blender 报告中的 was_bone_rest 不一致")
        return {"report_path": str(result_inspect_path), "inspection": compact_inspection(report), "raw": report}

    inspect_res = steps.run(
        "inspect_result",
        progress=62,
        step="复检骨骼、蒙皮与动作清单",
        fn=inspect_result,
        outputs=lambda r: [r["report_path"]],
    )
    raw_result = inspect_res.get("raw") or {}
    rest_fields = _rest_contract_fields(
        inspect_res["inspection"],
        source_manifest=source_manifest,
        required=True,
        allow_record_change=True,
    )
    if rest_fields["rest_record_sha256"] != bone_res["rest_record_sha256"]:
        raise RuntimeError("骨骼编辑产物 rest record 哈希不一致")
    expected_bones = int((raw_result.get("rig") or {}).get("joint_count") or 0)
    result_clips = (raw_result.get("animations") or {}).get("names") or []
    declared_actions = [str(name) for name in result_clips]
    expected_durations = _inspection_animation_durations(source_report)
    godot_res = _godot_step(
        settings,
        steps,
        glb=staged,
        job_dir=job_dir,
        mode="rig" if result_clips else "skin",
        progress=80,
        expected_bones=expected_bones,
        expected_action=str(result_clips[0]) if result_clips else "",
        require_bend=False,
        expected_actions=declared_actions if declared_actions else None,
        expected_durations=expected_durations if declared_actions else None,
    )
    bone_report = _read_json(report_path) if report_path.is_file() else {}
    manifest_bone = {
        "status": "pending_manual_confirmation",
        "coordinate_space": "gltf_yup_world",
        "source_glb_sha256": bone_report.get("source_glb_sha256"),
        "input_sha256_before": bone_report.get("input_sha256_before"),
        "input_sha256_after": bone_report.get("input_sha256_after"),
        "source_rest_pose": bone_report.get("source_rest_pose") or {},
        "source_rest_record_sha256": bone_report.get("source_rest_record_sha256"),
        "rest_pose": bone_report.get("rest_pose") or {},
        "rest_record_sha256": rest_fields["rest_record_sha256"],
        "changed_bones": bone_report.get("changed_bones") or [],
        "requested_edits": edits,
        "weight_policy": weight_policy,
        "locked_regions": locked_regions,
        "rest_source": bone_report.get("rest_source") or {},
        "weight_migration": bone_res.get("weight_migration") or {},
        "deformation_check": bone_res.get("deformation_check") or {},
        "action_clips": bone_report.get("action_clips") or [],
        "audit": {
            "job_id": job_id,
            "source_version": parent_version,
            "source_artifact_sha256": parent_artifact_sha256,
            "candidate_only": True,
            "manual_confirmation_required": True,
        },
    }
    manifest_payload = {
        "inspection": inspect_res["inspection"],
        "rig": {
            "bones": expected_bones,
            "template_id": template_id,
            "rest_record_version": REST_CONTRACT_VERSION,
            "rest_record_sha256": rest_fields["rest_record_sha256"],
            "rest_provenance": rest_fields.get("rest_provenance"),
            "rest_estimated": rest_fields.get("rest_estimated"),
        },
        "actions": declared_actions,
        "bone_edit": manifest_bone,
        "godot": {"ok": True, "rule_version": GODOT_ANIMATION_VERIFY_RULE_VERSION, "result": godot_res.get("godot_result", {})},
        **rest_fields,
    }
    artifacts = {
        "inspect_report": Path(result_inspect_path),
        "bone_edit_report": report_path,
        "godot_report": Path(godot_res["report_path"]),
    }
    if editable_blend.is_file():
        artifacts["editable_blend"] = editable_blend

    def publish() -> dict[str, Any]:
        return _publish_version(
            settings,
            asset=asset,
            source_version=source_version,
            operation="bone_edit",
            cache_key=cache_key,
            job_id=job_id,
            staged_glb=staged,
            manifest_payload=manifest_payload,
            artifacts=artifacts,
            preview=True,
            parent_artifact_sha256=parent_artifact_sha256,
        )

    pub = steps.run(
        "publish_candidate",
        progress=94,
        step="保存骨骼编辑候选版本",
        fn=publish,
        outputs=lambda r: [r["manifest_path"], r["glb_path"]],
    )
    return {
        "asset_id": asset["id"],
        "version": pub["version"],
        "cache_hit": False,
        "glb_path": pub["glb_path"],
        "manifest_path": pub["manifest_path"],
        "bone_edit": manifest_bone,
        "godot_ok": True,
        "candidate": True,
        "publication_state": "candidate",
    }


def confirm_bone_edit_candidate(
    settings: Settings,
    asset_id: str,
    version: str,
    *,
    actor: str | None = None,
    reason: str | None = None,
) -> dict[str, Any]:
    asset = db.get_asset(settings, asset_id)
    if not asset:
        raise KeyError("资产不存在")
    row = db.get_version(settings, asset_id, version)
    if not row:
        raise KeyError("版本不存在")
    if row.get("state") == "published":
        return {"activation": None, "version": row}
    if row.get("state") != "candidate":
        raise RuntimeError("版本不是待人工确认候选，不能确认发布")
    if row.get("operation") not in {"bone_edit", "rig"}:
        raise RuntimeError("只有骨骼编辑或估算 rest 绑定候选可走人工确认发布")
    glb_path = Path(str(row.get("glb_path") or ""))
    if not glb_path.is_file():
        raise RuntimeError("候选版本 GLB 文件缺失")
    actual_sha = sha256_file(glb_path)
    if row.get("artifact_sha256") and str(row["artifact_sha256"]) != actual_sha:
        raise RuntimeError("候选版本 GLB 哈希与登记值不一致")
    manifest_path = row.get("manifest_path")
    manifest = _read_version_manifest(row) if manifest_path else {}
    if not manifest or not _manifest_matches_version(
        row,
        manifest,
        expected_cache_key=row.get("cache_key"),
        expected_parent_version=row.get("parent_version"),
    ):
        raise RuntimeError("候选版本 manifest 或质量门禁校验失败")
    operation = str(row.get("operation") or "")
    if operation == "bone_edit":
        bone_edit = manifest.get("bone_edit") or {}
        if bone_edit.get("status") != "pending_manual_confirmation":
            raise RuntimeError("骨骼编辑候选不是待人工确认状态")
        action_name = "confirm_bone_edit"
        default_reason = "人工确认骨骼编辑候选版本"
    else:
        if manifest.get("rest_estimated") is not True or manifest.get("rest_confirmation_status") != "pending":
            raise RuntimeError("绑定候选不处于待确认的估算 rest 状态")
        action_name = "confirm_estimated_rest"
        default_reason = "人工确认估算 rest 记录并设为当前版本"
    activation = _activate_version_consistent(
        settings,
        asset_id=asset_id,
        version=version,
        glb_path=str(glb_path),
        manifest_path=manifest_path,
        glb_sha256=actual_sha,
        action=action_name,
        actor=actor or "local-user",
        reason=reason or default_reason,
    )
    if manifest_path:
        confirmed = _read_json(Path(str(manifest_path)))
        if operation == "bone_edit":
            confirmed_bone = confirmed.get("bone_edit") if isinstance(confirmed.get("bone_edit"), dict) else {}
            confirmed_bone["status"] = "confirmed"
            confirmed_bone["confirmed_at"] = _now()
            confirmed_bone["confirmed_by"] = actor or "local-user"
            confirmed["bone_edit"] = confirmed_bone
            if confirmed.get("rest_estimated") is True:
                confirmed["rest_confirmation_status"] = "confirmed"
                confirmed["rest_confirmation"] = {
                    "actor": actor or "local-user",
                    "reason": reason or default_reason,
                    "at": confirmed_bone["confirmed_at"],
                    "version": version,
                }
        else:
            confirmed["rest_confirmation_status"] = "confirmed"
            confirmed["rest_confirmation"] = {
                "actor": actor or "local-user",
                "reason": reason or default_reason,
                "at": _now(),
                "version": version,
            }
            rig = confirmed.get("rig") if isinstance(confirmed.get("rig"), dict) else {}
            rig["rest_confirmation_status"] = "confirmed"
            confirmed["rig"] = rig
        _write_json(Path(str(manifest_path)), confirmed)
    return {"activation": activation, "version": db.get_version(settings, asset_id, version)}


def _execute_batch_item(
    settings: Settings,
    job: dict[str, Any],
    emit: Callable[..., None],
) -> dict[str, Any]:
    job_id = job["id"]
    asset_id = job.get("asset_id")
    params = dict(job.get("params") or {})
    snapshot_id = str(params.get("snapshot_id") or "")
    if not asset_id or not snapshot_id:
        raise RuntimeError("批量子任务缺少 asset_id 或 snapshot_id")
    precheck = batch.assert_batch_item_precondition(settings, job)
    effective = dict(precheck.get("effective") or {})
    preview = bool(params.get("preview"))
    operations = precheck.get("operations") or []
    def needs_stage(step: str) -> bool:
        return any(op.get("step") == step and op.get("action") in {"create", "replace", "remove"} for op in operations)
    current_version = str(params.get("asset_version") or "")
    if not current_version:
        source = db.source_version(settings, str(asset_id))
        current_version = str(source.get("version")) if source else ""
    if not current_version:
        raise RuntimeError("批次行没有冻结资产版本")
    def nested(stage: str, job_type: str, nested_params: dict[str, Any]) -> dict[str, Any]:
        fresh = db.get_job(settings, job_id) or dict(job)
        fresh = dict(fresh)
        fresh["asset_id"] = asset_id
        fresh["type"] = job_type
        fresh["params"] = {**nested_params, "source_version": current_version, "preview": preview}
        return execute_job(settings, fresh, emit, stage_namespace=stage)
    stages: dict[str, Any] = {}
    changed = False
    current_glb = None
    current_manifest = None
    need_rig = needs_stage("rig")
    need_equip = needs_stage("equip")
    need_action = needs_stage("action")
    if need_rig:
        if not bool(precheck.get("has_rig")):
            # Defense in depth: assert_batch_item_precondition() already blocks
            # unskinned batch rows. Never invoke a nested rig adapter without
            # an existing skinned reuse/rebind source.
            raise RuntimeError(
                "prebind_calibration_draft_required: 无骨架模型不能由批量任务直接自动绑定；"
                "请先在骨骼蒙皮页完成绑前校准并由用户显式确认"
            )
        rig_result = nested("rig", "rig", {
            "template_id": effective.get("rig_template_id") or "standard_humanoid_18",
            "keep_valid_rigs": bool(effective.get("keep_valid_rigs", True)),
            "force_rebind": not bool(effective.get("keep_valid_rigs", True)),
            "auto_ground": True,
        })
        stages["rig"] = rig_result
        current_version = str(rig_result.get("version") or current_version)
        changed = changed or not bool(rig_result.get("cache_hit"))
        current_glb = rig_result.get("glb_path")
        current_manifest = rig_result.get("manifest_path")
        if (need_equip or need_action) and not preview and (
            rig_result.get("candidate") or rig_result.get("publication_state") == "candidate"
        ):
            raise RuntimeError("骨架版本待人工确认，不能在同一次批量任务中继续装配或动作；请先确认此版本后重试")
    else:
        stages["rig"] = {"skipped": True, "reason": "reuse_or_disabled"}
    if need_equip:
        merged_equipment = precheck.get("merged_equipment")
        if not isinstance(merged_equipment, dict):
            merged_equipment = effective.get("equipment") or {}
        equip_result = nested("equip", "equip", {
            "equipment": merged_equipment,
            "allow_empty": True,
            "template_id": effective.get("rig_template_id") or "standard_humanoid_18",
        })
        stages["equip"] = equip_result
        current_version = str(equip_result.get("version") or current_version)
        changed = changed or not bool(equip_result.get("cache_hit"))
        current_glb = equip_result.get("glb_path")
        current_manifest = equip_result.get("manifest_path")
        if need_action and not preview and (
            equip_result.get("candidate") or equip_result.get("publication_state") == "candidate"
        ):
            raise RuntimeError("装备版本待人工确认，不能在同一次批量任务中继续动作；请先确认此版本后重试")
    else:
        stages["equip"] = {"skipped": True, "reason": "reuse_or_disabled"}
    if need_action:
        action_result = nested("actions", "actions", {
            "actions": effective.get("actions") or [],
            "action_policy": effective.get("action_policy") or "only_missing",
            "allow_replace_manual": bool(effective.get("allow_replace_manual", False)),
            "template_id": effective.get("rig_template_id") or "standard_humanoid_18",
        })
        stages["action"] = action_result
        current_version = str(action_result.get("version") or current_version)
        changed = changed or not bool(action_result.get("cache_hit"))
        current_glb = action_result.get("glb_path")
        current_manifest = action_result.get("manifest_path")
    else:
        stages["action"] = {"skipped": True, "reason": "reuse_or_disabled"}
    initial_version = db.get_version(settings, str(asset_id), str(params.get("asset_version")))
    if not changed and not current_glb and initial_version:
        current_glb = initial_version.get("glb_path")
        current_manifest = initial_version.get("manifest_path")
    return {
        "asset_id": asset_id,
        "version": current_version,
        "changed": changed,
        "cache_hit": not changed,
        "glb_path": current_glb,
        "manifest_path": current_manifest,
        "stages": stages,
        "preview": preview,
    }


def _timeline_events_for_render(settings: Settings, asset_id: str, version: str, action: str, source_version: dict[str, Any]) -> list[dict[str, Any]]:
    stored = db.list_timeline_events(settings, asset_id, version, action)
    if stored:
        return [
            {
                "id": e.get("id"), "action": action,
                "time_seconds": float(e.get("time_seconds") or 0.0),
                "event_type": e.get("event_type") or e.get("type") or "event",
                "label": e.get("label"), "sound_id": e.get("sound_id"),
                "target": e.get("target") or {},
            }
            for e in stored
        ]
    manifest: dict[str, Any] = {}
    if source_version.get("manifest_path") and Path(source_version["manifest_path"]).is_file():
        try:
            raw = _read_json(Path(source_version["manifest_path"]))
            if isinstance(raw, dict):
                manifest = raw
        except Exception:  # noqa: BLE001
            manifest = {}
    events = []
    for raw_event in manifest.get("action_events") or []:
        if not isinstance(raw_event, dict):
            continue
        event_action = raw_event.get("action")
        if event_action and event_action != action:
            continue
        events.append({
            "action": action,
            "time_seconds": float(raw_event.get("time_seconds", raw_event.get("time", 0.0)) or 0.0),
            "event_type": raw_event.get("type") or raw_event.get("event_type") or "event",
            "label": raw_event.get("label"),
            "sound_id": raw_event.get("sound_id"),
            "target": {k: raw_event[k] for k in ("from", "to", "slot") if k in raw_event},
        })
    if not events:
        templates = load_templates(settings.templates_path)
        for definition in templates.get("actions", []):
            if definition.get("id") != action:
                continue
            for ev in definition.get("events") or []:
                events.append({
                    "action": action,
                    "time_seconds": float(ev.get("time", ev.get("time_seconds", 0.0)) or 0.0),
                    "event_type": ev.get("type") or "event",
                    "label": ev.get("label"), "sound_id": ev.get("sound_id"),
                    "target": {k: ev[k] for k in ("from", "to", "slot") if k in ev},
                })
    return events



def _render_cache_dependencies(
    settings: Settings,
    events: list[dict[str, Any]],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Hash every non-asset dependency that changes rendered event/sound outputs."""
    from .render_events import RenderTimelineError, _build_sound_entries

    try:
        packaged_sounds, _sound_files = _build_sound_entries(settings, events)
    except RenderTimelineError as exc:
        raise RuntimeError(f"渲染音效打包失败[{exc.code}]: {exc}") from exc
    templates = load_templates(settings.templates_path)
    dependency_payload = {
        "events": events,
        "sounds": packaged_sounds,
        "templates_sha256": _fingerprint(templates),
    }
    return {
        "sha256": _fingerprint(dependency_payload),
        "templates_sha256": dependency_payload["templates_sha256"],
        "events_sha256": _fingerprint(events),
        "sounds": packaged_sounds,
    }, packaged_sounds


def _render_cache_artifact_ok(out_dir: Path, entry: Any) -> tuple[bool, str]:
    if not isinstance(entry, dict):
        return False, "artifact_entry_not_object"
    rel = entry.get("path")
    digest = entry.get("sha256")
    size = entry.get("bytes")
    if not isinstance(rel, str) or not rel.strip() or Path(rel).is_absolute():
        return False, f"artifact_path_invalid:{rel!r}"
    if not isinstance(digest, str) or len(digest) != 64:
        return False, f"artifact_sha256_invalid:{rel}"
    if not isinstance(size, int) or isinstance(size, bool) or size < 0:
        return False, f"artifact_bytes_invalid:{rel}"
    try:
        root = out_dir.resolve()
        target = (root / rel).resolve()
        target.relative_to(root)
    except (OSError, ValueError):
        return False, f"artifact_outside_output_dir:{rel}"
    try:
        if not target.is_file():
            return False, f"artifact_missing:{rel}"
        if target.stat().st_size != size:
            return False, f"artifact_bytes_mismatch:{rel}"
        if sha256_file(target).lower() != digest.lower():
            return False, f"artifact_sha256_mismatch:{rel}"
    except OSError as exc:
        return False, f"artifact_unreadable:{rel}:{type(exc).__name__}"
    return True, ""


def _validate_render_cache_candidate(
    settings: Settings,
    *,
    cached: dict[str, Any],
    asset_id: str,
    source_version: dict[str, Any],
    action: str,
    static: bool,
    fps: int,
    frame_size: int,
    loop: bool,
    directions: list[str],
    supersample: int,
    dependency_sha256: str,
    expected_glb_sha256: str | None = None,
    expected_glb_bytes: int | None = None,
) -> tuple[bool, dict[str, Any] | None, str]:
    """Validate a render cache hit end-to-end before trusting it.

    A render cache is only reusable when the DB record, manifest, quality and
    Godot gate states, atlas/mask outputs, every frame PNG and packaged
    event/sound files still match the expected request and SHA-256 metadata.
    Any mismatch invalidates the candidate so the worker re-renders instead of
    reporting a false cache success.
    """
    from . import rendering

    if not isinstance(cached, dict) or cached.get("state") != "passed":
        return False, None, "record_not_passed"
    if str(cached.get("source_version") or "") != str(source_version.get("version") or ""):
        return False, None, "record_source_version_mismatch"
    if str(cached.get("action") or "") != action:
        return False, None, "record_action_mismatch"
    for key, expected in (
        ("fps", int(fps)), ("frame_size", int(frame_size)),
        ("direction_count", len(directions)),
    ):
        value = cached.get(key)
        if not isinstance(value, int) or isinstance(value, bool) or value != expected:
            return False, None, f"record_{key}_mismatch"
    cached_frames = cached.get("frame_count")
    if not isinstance(cached_frames, int) or isinstance(cached_frames, bool) or cached_frames <= 0:
        return False, None, "record_frame_count_invalid"
    if bool(cached.get("loop")) != bool(loop):
        return False, None, "record_loop_mismatch"

    manifest_raw = str(cached.get("manifest_path") or "")
    if not manifest_raw:
        return False, None, "manifest_path_missing"
    manifest_path = Path(manifest_raw).resolve()
    if not manifest_path.is_file():
        return False, None, "manifest_missing"
    out_dir = manifest_path.parent
    try:
        manifest = _read_json(manifest_path)
    except Exception as exc:  # noqa: BLE001
        return False, None, f"manifest_unreadable:{type(exc).__name__}"
    if not isinstance(manifest, dict):
        return False, None, "manifest_not_object"
    checks = [
        ("schema_version", manifest.get("schema_version") == 1, "manifest_schema_version"),
        ("render_id", str(manifest.get("render_id") or "") == str(cached.get("id") or ""), "manifest_render_id_mismatch"),
        ("operation", manifest.get("operation") == "sprite_render", "manifest_operation"),
        ("asset_id", str(manifest.get("asset_id") or "") == str(asset_id), "manifest_asset_id_mismatch"),
        ("source_version", str(manifest.get("source_version") or "") == str(source_version.get("version") or ""), "manifest_source_version_mismatch"),
        ("action", str(manifest.get("action") or "") == action, "manifest_action_mismatch"),
        ("static", manifest.get("static") is bool(static), "manifest_static_mismatch"),
    ]
    for _key, ok, reason in checks:
        if not ok:
            return False, None, reason
    if str(manifest.get("artifact_contract_version") or "") == rendering.DUAL_EXPORT_CONTRACT_VERSION:
        cached_result = cached.get("result") if isinstance(cached.get("result"), dict) else {}
        anchored_manifest_sha = str(cached_result.get("manifest_sha256") or "").strip().lower()
        actual_manifest_sha = sha256_file(manifest_path).lower()
        if len(anchored_manifest_sha) != 64 or anchored_manifest_sha != actual_manifest_sha:
            return False, None, "manifest_anchor_mismatch"
    if str(manifest.get("render_dependencies_sha256") or "").lower() != str(dependency_sha256).lower():
        return False, None, "render_dependencies_mismatch"

    profile = manifest.get("profile")
    if not isinstance(profile, dict):
        return False, None, "manifest_profile_missing"
    for key, expected in (
        ("fps", int(fps)), ("frame_size", int(frame_size)),
        ("frame_count", int(cached_frames)), ("direction_count", len(directions)),
    ):
        value = profile.get(key)
        if not isinstance(value, int) or isinstance(value, bool) or value != expected:
            return False, None, f"profile_{key}_mismatch"
    if bool(profile.get("loop")) != bool(loop):
        return False, None, "profile_loop_mismatch"
    manifest_directions = profile.get("directions")
    if not isinstance(manifest_directions, list):
        return False, None, "profile_directions_missing"
    if [str(value).upper() for value in manifest_directions] != [str(value).upper() for value in directions]:
        return False, None, "profile_directions_mismatch"
    try:
        manifest_supersample = float(profile.get("supersample"))
    except (TypeError, ValueError):
        return False, None, "profile_supersample_invalid"
    if abs(manifest_supersample - float(supersample)) > 1e-9:
        return False, None, "profile_supersample_mismatch"

    quality = manifest.get("quality")
    if not isinstance(quality, dict) or quality.get("ok") is not True:
        return False, None, "quality_not_passed"
    quality_checks = quality.get("checks")
    if not isinstance(quality_checks, list) or not quality_checks:
        return False, None, "quality_checks_missing"
    if any(not isinstance(item, dict) or item.get("status") != "pass" for item in quality_checks):
        return False, None, "quality_checks_not_all_pass"
    if str(manifest.get("artifact_contract_version") or "") == rendering.DUAL_EXPORT_CONTRACT_VERSION:
        dual_validation = rendering.validate_dual_export_bundle(
            out_dir,
            manifest,
            expected_asset_id=asset_id,
            expected_source_version=str(source_version.get("version") or ""),
            expected_action=action,
            expected_glb_sha256=expected_glb_sha256,
            expected_glb_bytes=expected_glb_bytes,
            manifest_path=manifest_path,
        )
        if not dual_validation.get("ok"):
            reason = (dual_validation.get("errors") or ["invalid"])[0]
            return False, None, f"dual_export:{reason}"
    godot = manifest.get("godot")
    if not isinstance(godot, dict) or godot.get("ok") is not True:
        return False, None, "godot_not_passed"
    godot_report_name = str(godot.get("report") or "")
    godot_report_sha256 = str(godot.get("report_sha256") or "").lower()
    if not godot_report_name or len(godot_report_sha256) != 64:
        return False, None, "godot_report_integrity_missing"
    report_path_raw = str(cached.get("report_path") or "")
    if not report_path_raw:
        return False, None, "godot_report_path_missing"
    report_path = Path(report_path_raw).resolve()
    try:
        report_path.relative_to(settings.workspace_root.resolve())
    except ValueError:
        return False, None, "godot_report_outside_workspace"
    if not report_path.is_file() or report_path.name != godot_report_name:
        return False, None, "godot_report_mismatch"
    if sha256_file(report_path).lower() != godot_report_sha256:
        return False, None, "godot_report_sha256_mismatch"
    try:
        godot_report = _read_json(report_path)
    except Exception as exc:  # noqa: BLE001
        return False, None, f"godot_report_unreadable:{type(exc).__name__}"
    if not isinstance(godot_report, dict) or godot_report.get("ok") is not True:
        return False, None, "godot_report_not_ok"
    if str(godot_report.get("render_id") or "") != str(cached.get("id") or ""):
        return False, None, "godot_report_render_id_mismatch"
    if godot_report.get("errors"):
        return False, None, "godot_report_has_errors"
    try:
        reported_source = Path(str(godot_report.get("source_manifest") or "")).resolve()
    except OSError:
        reported_source = Path("")
    if reported_source != manifest_path.resolve():
        return False, None, "godot_report_manifest_mismatch"
    godot_result = godot_report.get("godot_result")
    if not isinstance(godot_result, dict) or godot_result.get("ok") is not True:
        return False, None, "godot_report_result_not_ok"
    if godot.get("result") != godot_result:
        return False, None, "godot_report_result_mismatch"

    for db_key, manifest_key in (("atlas_path", "atlas"), ("mask_atlas_path", "mask_atlas")):
        entry = manifest.get(manifest_key)
        ok, reason = _render_cache_artifact_ok(out_dir, entry)
        if not ok:
            return False, None, f"{manifest_key}_{reason}"
        db_raw = str(cached.get(db_key) or "")
        if not db_raw:
            return False, None, f"{db_key}_missing"
        if Path(db_raw).resolve() != (out_dir / str(entry["path"])).resolve():
            return False, None, f"{db_key}_mismatch"
        for field, expected in (
            ("columns", int(cached_frames)),
            ("rows", len(directions)),
            ("cell", int(frame_size)),
            ("width", int(cached_frames) * int(frame_size)),
            ("height", len(directions) * int(frame_size)),
        ):
            value = entry.get(field)
            if not isinstance(value, int) or isinstance(value, bool) or value != expected:
                return False, None, f"{manifest_key}_{field}_mismatch"

    frames = manifest.get("frames")
    if not isinstance(frames, dict) or set(frames.keys()) != set(directions):
        return False, None, "frames_directions_mismatch"
    for direction in directions:
        items = frames.get(direction)
        if not isinstance(items, list) or len(items) != int(cached_frames):
            return False, None, f"frames_count_mismatch:{direction}"
        seen_frames: list[int] = []
        for item in items:
            if not isinstance(item, dict):
                return False, None, f"frame_entry_invalid:{direction}"
            frame_index = item.get("frame")
            if not isinstance(frame_index, int) or isinstance(frame_index, bool) or not (0 <= frame_index < int(cached_frames)):
                return False, None, f"frame_index_invalid:{direction}"
            seen_frames.append(frame_index)
            for pixel_kind in ("beauty", "mask"):
                ok, reason = _render_cache_artifact_ok(out_dir, item.get(pixel_kind))
                if not ok:
                    return False, None, f"frame_{pixel_kind}_{reason}:{direction}:{frame_index}"
        if sorted(seen_frames) != list(range(int(cached_frames))):
            return False, None, f"frame_indices_incomplete:{direction}"

    if manifest.get("events_manifest") != "events.json":
        return False, None, "events_manifest_name_invalid"
    events_path = out_dir / "events.json"
    if not events_path.is_file():
        return False, None, "events_manifest_missing"
    declared_events_sha = str(manifest.get("events_manifest_sha256") or "").lower()
    if len(declared_events_sha) != 64:
        return False, None, "events_manifest_sha256_missing"
    if sha256_file(events_path).lower() != declared_events_sha:
        return False, None, "events_manifest_sha256_mismatch"
    try:
        events_payload = _read_json(events_path)
    except Exception as exc:  # noqa: BLE001
        return False, None, f"events_manifest_unreadable:{type(exc).__name__}"
    if (
        not isinstance(events_payload, dict)
        or events_payload.get("schema_version") != 1
        or str(events_payload.get("action") or "") != action
        or events_payload.get("events") != manifest.get("events")
    ):
        return False, None, "events_manifest_payload_mismatch"

    sounds = manifest.get("sounds")
    if sounds is not None:
        if not isinstance(sounds, list):
            return False, None, "manifest_sounds_invalid"
        for entry in sounds:
            if not isinstance(entry, dict) or not str(entry.get("id") or ""):
                return False, None, "manifest_sound_entry_invalid"
            ok, reason = _render_cache_artifact_ok(out_dir, entry)
            if not ok:
                return False, None, f"sound_{reason}:{entry.get('id')}"
    declared_files = manifest.get("files")
    if declared_files is not None:
        if not isinstance(declared_files, list):
            return False, None, "manifest_files_invalid"
        for entry in declared_files:
            ok, reason = _render_cache_artifact_ok(out_dir, entry)
            if not ok:
                return False, None, f"declared_file_{reason}"
    return True, manifest, ""


def _materialize_render_cache_hit(
    settings: Settings,
    *,
    cached: dict[str, Any],
    cached_manifest: dict[str, Any],
    asset_id: str,
    render_id: str,
) -> dict[str, Path]:
    """Copy a validated cache hit into its own immutable render directory.

    Cache hits are read-only aliases during validation but become independent
    render records before they are exposed to API clients.  Editing one render
    can therefore never rewrite another render's manifest, atlas or report.
    """
    from .render_events import render_edit_lock

    source_manifest_path = Path(str(cached["manifest_path"])).resolve()
    source_dir = source_manifest_path.parent
    target_dir = settings.workspace_root / "renders" / asset_id / render_id
    target_dir.parent.mkdir(parents=True, exist_ok=True)
    if target_dir.exists():
        raise RuntimeError(f"缓存命中的独立渲染目录已存在: {target_dir}")
    staging: Path | None = None
    with ExitStack() as stack:
        for lock_dir in sorted({source_dir, target_dir}, key=str):
            stack.enter_context(render_edit_lock(lock_dir))
        try:
            staging = Path(tempfile.mkdtemp(prefix=f".{render_id}.cache-", dir=str(target_dir.parent)))
            shutil.copytree(
                source_dir, staging, dirs_exist_ok=True,
                ignore=shutil.ignore_patterns("edit_audit.jsonl"),
            )
            staged_manifest = staging / source_manifest_path.name
            manifest = _read_json(staged_manifest)
            if not isinstance(manifest, dict) or str(manifest.get("render_id") or "") != str(cached.get("id") or ""):
                raise RuntimeError("缓存源 manifest 归属与缓存记录不一致")
            manifest["render_id"] = render_id
            manifest["cache_source_render_id"] = str(cached["id"])
            godot = manifest.get("godot")
            if not isinstance(godot, dict):
                raise RuntimeError("缓存命中 manifest 缺少 Godot 报告信息")
            report_name = str(godot.get("report") or "")
            staged_report = staging / report_name
            source_report = Path(str(cached.get("report_path") or "")).resolve()
            if not report_name or not source_report.is_file():
                raise RuntimeError("缓存命中缺少 Godot 报告文件")
            # Production renders keep the Godot report in jobs/<id>; the
            # materialized copy owns a report beside its manifest instead.
            shutil.copy2(source_report, staged_report)
            report = _read_json(staged_report)
            if not isinstance(report, dict) or report.get("ok") is not True:
                raise RuntimeError("缓存命中 Godot 报告未通过")
            report["render_id"] = render_id
            report["source_manifest"] = str(target_dir / source_manifest_path.name)
            _write_json(staged_report, report)
            godot["report_sha256"] = sha256_file(staged_report)
            godot["rule_version"] = report.get("rule_version") or godot.get("rule_version")
            godot["godot_version"] = report.get("godot_version") or godot.get("godot_version")
            manifest["godot"] = godot
            glb_godot = manifest.get("glb_godot")
            if isinstance(glb_godot, dict):
                glb_report_name = str(glb_godot.get("report") or "godot_glb_report.json")
                staged_glb_report = staging / glb_report_name
                if not glb_report_name or not staged_glb_report.is_file():
                    raise RuntimeError("缓存命中缺少 GLB Godot 报告文件")
                glb_report = _read_json(staged_glb_report)
                if not isinstance(glb_report, dict) or glb_report.get("ok") is not True:
                    raise RuntimeError("缓存命中 GLB Godot 报告未通过")
                glb_report["render_id"] = render_id
                _write_json(staged_glb_report, glb_report)
                glb_godot["report_sha256"] = sha256_file(staged_glb_report)
                manifest["glb_godot"] = glb_godot
            dual = manifest.get("dual_export")
            if isinstance(dual, dict):
                dual["render_id"] = render_id
                manifest["dual_export"] = dual
            _write_json(staged_manifest, manifest)
            os.replace(staging, target_dir)
            staging = None
            dir_fd = os.open(target_dir.parent, os.O_RDONLY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        finally:
            if staging is not None and staging.exists():
                shutil.rmtree(staging, ignore_errors=True)
    manifest_path = target_dir / source_manifest_path.name
    final_manifest = _read_json(manifest_path)
    return {
        "manifest_path": manifest_path,
        "manifest": final_manifest,
        "manifest_sha256": sha256_file(manifest_path),
        "manifest_bytes": manifest_path.stat().st_size,
        "atlas_path": target_dir / str(final_manifest["atlas"]["path"]),
        "mask_atlas_path": target_dir / str(final_manifest["mask_atlas"]["path"]),
        "report_path": target_dir / str(final_manifest["godot"]["report"]),
        "model_glb_path": target_dir / str((final_manifest.get("source_glb") or {}).get("path") or "model.glb"),
        "glb_report_path": target_dir / str((final_manifest.get("glb_godot") or {}).get("report") or "godot_glb_report.json"),
    }


def _execute_render_pipeline(
    settings: Settings,
    asset: dict[str, Any],
    source_version: dict[str, Any],
    source_glb: Path,
    params: dict[str, Any],
    job_id: str,
    job_dir: Path,
    steps: StepRunner,
    emit: Callable[..., None],
) -> dict[str, Any]:
    from . import rendering  # local import keeps P1/P2 startup independent of Pillow
    record = db.get_render_by_job(settings, job_id)
    if not record:
        raise RuntimeError("渲染任务缺少对应的 render_exports 记录")
    render_id = record["id"]
    action = str(params.get("action") or record.get("action") or "")
    static = bool(params.get("static"))
    if static:
        action = "static"
    requested_loop = bool(params["loop"]) if "loop" in params and params.get("loop") is not None else None
    effective_profile = resolve_render_action_profile(
        settings, action, static=static, requested_loop=requested_loop,
    )
    loop = bool(effective_profile["loop"]) if not static else False
    fps = int(params.get("fps") or effective_profile.get("fps") or record.get("fps") or 12)
    frame_size = int(params.get("frame_size") or record.get("frame_size") or 128)
    supersample = int(params.get("supersample") or 1)
    if supersample not in {1, 2, 3}:
        raise RuntimeError("supersample 仅支持 1..3")
    render_size = frame_size * supersample
    directions = (params.get("directions") if isinstance(params.get("directions"), list) and params.get("directions") else None)
    if static:
        directions = [str(params.get("static_direction") or "S").upper()]
    elif not directions:
        directions = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
    directions = [str(d).upper() for d in directions]
    normalize = {
        "action": action, "static": static, "fps": fps, "loop": loop, "frame_size": frame_size,
        "supersample": supersample, "directions": directions,
        "mask_mode": str(params.get("mask_mode") or "combined"),
        "mask_material_indices": [int(x) for x in (params.get("mask_material_indices") or [])],
        "mask_material_names": [str(x) for x in (params.get("mask_material_names") or [])],
        "mask_z_min_frac": float(params.get("mask_z_min_frac", 0.34)),
        "mask_z_max_frac": float(params.get("mask_z_max_frac", 0.68)),
        "include_equipment_in_mask": bool(params.get("include_equipment_in_mask", False)),
        "samples": int(params.get("samples") or 8),
        "frame_count": int(params["frame_count"]) if params.get("frame_count") is not None else None,
        "artifact_contract_version": rendering.DUAL_EXPORT_CONTRACT_VERSION,
        "sprite_verify_rule_version": GODOT_SPRITE_VERIFY_RULE_VERSION,
        "glb_verify_rule_version": GODOT_ANIMATION_VERIFY_RULE_VERSION,
    }
    observed_source_sha = _version_artifact_sha256(source_version, source_glb)
    parent_artifact_sha256 = str(
        source_version.get("resolved_artifact_sha256") or observed_source_sha
    )
    if parent_artifact_sha256.lower() != observed_source_sha.lower():
        raise RuntimeError("渲染源 GLB 实际 SHA-256 与版本登记值不一致")
    source_glb_bytes = source_glb.stat().st_size
    from .render_events import RenderTimelineError, sync_render_timeline, timeline_edit_lock
    from .godot_sprite_verify import reverify_render_after_edit

    timeline_action = action if not static else "static"

    def build_dependency_key(events_input: list[dict[str, Any]]) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any], str]:
        dependencies, sounds = _render_cache_dependencies(settings, events_input)
        dependency_sha = str(dependencies["sha256"])
        normalized = dict(normalize)
        normalized["events_sha256"] = dependencies["events_sha256"]
        normalized["sounds_sha256"] = _fingerprint(sounds)
        normalized["templates_sha256"] = dependencies["templates_sha256"]
        normalized["render_dependencies_sha256"] = dependency_sha
        key = make_cache_key(
            "render",
            parent_artifact_sha256,
            normalized,
            parent_version=str(source_version.get("version") or ""),
        )
        return dependencies, sounds, normalized, key

    cached_manifest: dict[str, Any] | None = None
    with timeline_edit_lock(settings, asset["id"], source_version["version"], timeline_action):
        timeline_revision = db.get_timeline_revision(settings, asset["id"], source_version["version"], timeline_action)
        events = _timeline_events_for_render(
            settings, asset["id"], source_version["version"], timeline_action, source_version
        )
        render_dependencies, packaged_sounds, normalize, cache_key = build_dependency_key(events)
        render_dependencies_sha256 = str(render_dependencies["sha256"])
        db.update_render_export(settings, render_id, cache_key=cache_key)
        cached = db.find_cached_render(settings, asset["id"], cache_key)
        if cached:
            cache_ok, cached_manifest, cache_reason = _validate_render_cache_candidate(
                settings,
                cached=cached,
                asset_id=asset["id"],
                source_version=source_version,
                action=action,
                static=static,
                fps=fps,
                frame_size=frame_size,
                loop=loop,
                directions=directions,
                supersample=supersample,
                dependency_sha256=render_dependencies_sha256,
                expected_glb_sha256=observed_source_sha,
                expected_glb_bytes=source_glb_bytes,
            )
            if not cache_ok:
                db.update_render_export(
                    settings, cached["id"], state="failed", cache_key=None,
                    error_message=f"render_cache_rejected: {cache_reason}"[:2000],
                )
                emit(
                    job_id, event_type="cache_rejected",
                    message=f"渲染缓存校验失败，已淘汰并重新渲染: {cache_reason}",
                    level="warning",
                    data={"render_id": cached["id"], "reason": cache_reason},
                    progress=8, step="渲染缓存校验失败",
                )
                cached = None
                cached_manifest = None
        if cached and cached_manifest is not None:
            emit(job_id, event_type="cache_hit", message=f"命中渲染缓存 {cached['id']}，写时复制独立产物", data={"render_id": cached["id"], "cache_key": cache_key}, progress=96, step="缓存命中")
            materialized = _materialize_render_cache_hit(
                settings,
                cached=cached,
                cached_manifest=cached_manifest,
                asset_id=asset["id"],
                render_id=render_id,
            )
            owned_manifest = materialized["manifest"]
            profile = owned_manifest["profile"]
            db.update_render_export(
                settings, render_id, state="passed", cache_key=cache_key,
                atlas_path=str(materialized["atlas_path"]), mask_atlas_path=str(materialized["mask_atlas_path"]),
                manifest_path=str(materialized["manifest_path"]), report_path=str(materialized["report_path"]),
                error_message=None,
            )
            return {
                "render_id": render_id, "cached_from": cached["id"], "cache_hit": True,
                "atlas_path": str(materialized["atlas_path"]), "mask_atlas_path": str(materialized["mask_atlas_path"]),
                "manifest_path": str(materialized["manifest_path"]),
                "model_glb_path": str(materialized.get("model_glb_path")),
                "godot_glb_report_path": str(materialized.get("glb_report_path")),
                "dual_export_ok": bool((owned_manifest.get("dual_export") or {}).get("complete")),
                "source_glb_sha256": observed_source_sha,
                "manifest_sha256": str(materialized["manifest_sha256"]),
                "manifest_bytes": int(materialized["manifest_bytes"]),
                "godot_ok": bool(owned_manifest["godot"]["ok"]),
                "quality_ok": bool(owned_manifest["quality"]["ok"]),
                "frame_count": profile["frame_count"], "direction_count": profile["direction_count"],
                "frame_size": profile["frame_size"], "fps": profile["fps"],
                "action": owned_manifest["action"], "godot_report_path": str(materialized["report_path"]),
            }
    source_inspect = _inspection_step(settings, steps, source_glb, job_dir, "source_inspect", 4)
    inspection = source_inspect["inspection"]
    rig_info = inspection.get("rig") or {}
    if not static:
        if not rig_info.get("has_skin"):
            raise RuntimeError("动态精灵渲染需要带骨架版本，且不会偷偷绑骨")
        clips = (inspection.get("animations") or {}).get("names") or []
        if not action or action not in clips:
            raise RuntimeError(f"版本缺少动作片段: {action or '未指定'}")
    if static:
        frame_count = 1
        fps = 1
        loop = False
    else:
        duration_seconds = 0.0
        for item in (inspection.get("animations") or {}).get("items") or []:
            if item.get("name") == action:
                duration_seconds = float(item.get("duration_seconds") or 0.0)
                break
        if duration_seconds <= 0:
            duration_seconds = float(effective_profile.get("duration_seconds") or 1.0) or 1.0
        if params.get("frame_count"):
            frame_count = max(2, int(params["frame_count"]))
        else:
            frame_count = max(2, int(round(duration_seconds * fps))) if loop else max(2, int(round(duration_seconds * fps)) + 1)
    raw_dir = job_dir / "raw"
    render_report_path = job_dir / "render_report.json"
    config_path = job_dir / "render_config.json"
    _write_json(config_path, {
        "repo_root": str(settings.repo_root), "input_glb": str(source_glb), "output_dir": str(raw_dir),
        "report_json": str(render_report_path), "action": "" if static else action, "static": static,
        "fps": fps, "frame_count": frame_count, "frame_size": frame_size, "render_size": render_size,
        "supersample": supersample, "directions": directions, "loop": loop,
        "mask_mode": normalize["mask_mode"], "mask_material_indices": normalize["mask_material_indices"],
        "mask_material_names": normalize["mask_material_names"], "mask_z_min_frac": normalize["mask_z_min_frac"],
        "mask_z_max_frac": normalize["mask_z_max_frac"], "include_equipment_in_mask": normalize["include_equipment_in_mask"],
        "samples": normalize["samples"], "camera_yaw_deg": 45.0, "camera_elevation_deg": 30.0,
    })
    marker_path = job_dir / "raw_render.complete"
    def render_raw() -> dict[str, Any]:
        _run_blender_adapter(
            settings, script_name="render_sprites.py", config_path=config_path,
            report_path=render_report_path, job_dir=job_dir, log_prefix="blender_render", timeout=600,
        )
        marker_path.write_text(json.dumps({"render_report": str(render_report_path), "frame_count": frame_count, "directions": directions}), encoding="utf-8")
        return {"render_report_path": str(render_report_path), "marker": str(marker_path), "frame_count": frame_count, "directions": directions}
    raw_step = steps.run("blender_render", progress=18, step="Blender 八方向双通道渲染", fn=render_raw, outputs=lambda r: [r["render_report_path"], r["marker"]])
    out_dir = settings.workspace_root / "renders" / asset["id"] / render_id
    def pack() -> dict[str, Any]:
        raw_report = _read_json(Path(raw_step["render_report_path"]))
        manifest = rendering.pack_sprites(
            settings, render_id=render_id, asset_id=asset["id"], source_version=source_version["version"],
            raw_dir=raw_dir, raw_report=raw_report, out_dir=out_dir, frame_size=frame_size, events=events,
            artifact_contract_version=rendering.DUAL_EXPORT_CONTRACT_VERSION,
        )
        # Package referenced local sound files and a standalone event index
        # without touching beauty/mask pixel outputs. Missing/unknown sound
        # resources are a hard render failure, never silently skipped.
        from .render_events import _build_sound_entries

        current_sounds, sound_files = _build_sound_entries(settings, events)
        if current_sounds != packaged_sounds:
            raise RuntimeError("渲染依赖在任务运行期间发生变化，请重新提交渲染")
        for rel_path, payload in sound_files.items():
            dest = out_dir / rel_path
            dest.parent.mkdir(parents=True, exist_ok=True)
            temp_sound = dest.with_name(f".{dest.name}.{time.time_ns()}.tmp")
            temp_sound.write_bytes(payload)
            temp_sound.replace(dest)
        events_path = out_dir / "events.json"
        _write_json(events_path, {"schema_version": 1, "action": manifest["action"], "events": events})
        manifest["sounds"] = packaged_sounds
        manifest["events_manifest"] = "events.json"
        manifest["events_manifest_sha256"] = sha256_file(events_path)
        manifest["events_manifest_bytes"] = events_path.stat().st_size
        manifest["render_dependencies_sha256"] = render_dependencies_sha256
        manifest["render_rule_version"] = RENDER_ALGORITHM
        manifest["render_parameters"] = normalize
        manifest["exported_at"] = manifest.get("created_at") or _now()
        manifest["source_glb"] = {
            "path": "model.glb",
            "asset_id": asset["id"],
            "version": source_version["version"],
            "sha256": observed_source_sha,
            "bytes": source_glb_bytes,
            "source_sha256": source_version.get("source_sha256"),
            "artifact_sha256": source_version.get("artifact_sha256") or observed_source_sha,
            "registered_artifact_sha256": source_version.get("artifact_sha256"),
        }
        profile = manifest.get("profile") or {}
        manifest["dual_export"] = {
            "contract": rendering.DUAL_EXPORT_CONTRACT_VERSION,
            "complete": False,
            "render_id": render_id,
            "source_version": source_version["version"],
            "source_glb_sha256": observed_source_sha,
            "source_glb_bytes": source_glb_bytes,
            "action": manifest["action"],
            "static": bool(manifest["static"]),
            "fps": int(profile.get("fps") or fps),
            "duration_seconds": float(profile.get("duration_seconds") or 0.0),
            "frame_count": int(profile.get("frame_count") or frame_count),
            "direction_count": int(profile.get("direction_count") or len(directions)),
            "render_rule_version": RENDER_ALGORITHM,
        }
        manifest_path = out_dir / "manifest.json"
        _write_json(manifest_path, manifest)
        return {
            "manifest_path": str(manifest_path), "atlas_path": str(out_dir / manifest["atlas"]["path"]),
            "mask_atlas_path": str(out_dir / manifest["mask_atlas"]["path"]),
            "frame_count": manifest["profile"]["frame_count"], "direction_count": manifest["profile"]["direction_count"],
            "atlas_width": manifest["atlas"]["width"], "atlas_height": manifest["atlas"]["height"],
            "quality_ok": bool(manifest["quality"]["ok"]),
        }
    packed = steps.run("pack_atlas", progress=55, step="自动裁切/锚点对齐/图集与遮罩打包", fn=pack, outputs=lambda r: [r["manifest_path"], r["atlas_path"], r["mask_atlas_path"]])
    godot_report_path = job_dir / "godot_sprite_report.json"
    def godot_check() -> dict[str, Any]:
        report = verify_sprite_atlas(
            settings, atlas_path=Path(packed["atlas_path"]), mask_atlas_path=Path(packed["mask_atlas_path"]),
            manifest_path=Path(packed["manifest_path"]), out_dir=job_dir / "godot_sprite",
        )
        _write_json(godot_report_path, report)
        if not report.get("ok"):
            raise RuntimeError("Godot 图集验收失败: " + "；".join(report.get("errors") or ["未知错误"]))
        if report.get("rule_version") != GODOT_SPRITE_VERIFY_RULE_VERSION or (report.get("godot_result") or {}).get("rule_version") != GODOT_SPRITE_VERIFY_RULE_VERSION:
            raise RuntimeError("Godot 图集验收规则版本不匹配，不能发布双产物")
        manifest_path = Path(packed["manifest_path"])
        manifest = _read_json(manifest_path)
        manifest["godot"] = {
            "ok": True,
            "rule_version": report.get("rule_version"),
            "godot_version": report.get("godot_version"),
            "result": report.get("godot_result", {}),
            "report": godot_report_path.name,
            "report_sha256": sha256_file(godot_report_path),
        }
        _write_json(manifest_path, manifest)
        return {"godot_report_path": str(godot_report_path), "godot_ok": True}
    godot = steps.run("godot_sprite_verify", progress=84, step="Godot 图集导入/循环/阵营色验收", fn=godot_check, outputs=lambda r: [r["godot_report_path"]])
    godot_glb_report_path = job_dir / "godot_glb_report.json"

    def godot_glb_check() -> dict[str, Any]:
        clips = [str(name) for name in ((inspection.get("animations") or {}).get("names") or [])]
        rig_info = inspection.get("rig") or {}
        godot_bin = str(effective_tool_path(settings, "godot_path"))
        if static:
            report = verify_glb(
                godot_path=godot_bin, glb_path=source_glb, out_dir=job_dir / "godot_glb",
                mode="static", expected_bones=0, expected_action="", require_bend=False,
            )
        else:
            expected_bones = int(rig_info.get("joint_count") or 0)
            if expected_bones <= 0 or not clips:
                raise RuntimeError("动态 GLB 双产物缺少骨架/动作声明，无法执行 Godot 导入验证")
            report = verify_glb(
                godot_path=godot_bin, glb_path=source_glb, out_dir=job_dir / "godot_glb",
                mode="rig", expected_bones=expected_bones,
                expected_action=action if action in clips else clips[0],
                require_bend=False, expected_actions=clips,
            )
        godot_result = report.get("godot_result") if isinstance(report.get("godot_result"), dict) else {}
        if not report.get("ok") or godot_result.get("ok") is not True:
            raise RuntimeError("Godot GLB 导入/动作验收失败: " + "；".join(report.get("errors") or ["未知错误"]))
        if str(godot_result.get("rule_version") or "") != GODOT_ANIMATION_VERIFY_RULE_VERSION:
            raise RuntimeError("Godot GLB 验证规则版本不匹配")
        if not static and godot_result.get("coverage_complete") is not True:
            raise RuntimeError("Godot GLB 动作覆盖未完成")
        wrapper = {
            "ok": True,
            "render_id": render_id,
            "asset_id": asset["id"],
            "source_version": source_version["version"],
            "source_glb_sha256": observed_source_sha,
            "source_glb_bytes": source_glb_bytes,
            "mode": "static" if static else "rig",
            "rule_version": GODOT_ANIMATION_VERIFY_RULE_VERSION,
            "godot_version": str(report.get("godot_version") or godot_result.get("godot_version") or ""),
            "godot_result": godot_result,
            "errors": [],
            "steps": report.get("steps") or [],
            "verified_at": _now(),
        }
        _write_json(godot_glb_report_path, wrapper)
        return {
            "godot_report_path": str(godot_glb_report_path),
            "godot_ok": True,
            "rule_version": GODOT_ANIMATION_VERIFY_RULE_VERSION,
            "godot_result": godot_result,
        }

    godot_glb = steps.run("godot_glb_verify", progress=88, step="Godot 独立导入副本 GLB（骨架/动作/静态）", fn=godot_glb_check, outputs=lambda r: [r["godot_report_path"]])
    final_manifest_path = Path(packed["manifest_path"])
    final_report_path = Path(godot["godot_report_path"])
    final_cache_key = cache_key
    final_quality_ok = bool(packed["quality_ok"])

    def finalize_dual_export() -> dict[str, Any]:
        original_manifest_bytes = final_manifest_path.read_bytes()
        model_path = out_dir / "model.glb"
        godot_report_out = out_dir / "godot_sprite_report.json"
        glb_report_out = out_dir / "godot_glb_report.json"
        created: list[Path] = []

        def atomic_copy(source: Path, target: Path) -> None:
            if source.resolve() == target.resolve():
                return
            target.parent.mkdir(parents=True, exist_ok=True)
            temp = target.with_name(f".{target.name}.{time.time_ns()}.tmp")
            try:
                shutil.copy2(source, temp)
                os.replace(temp, target)
            finally:
                if temp.exists():
                    temp.unlink(missing_ok=True)

        try:
            manifest = _read_json(final_manifest_path)
            if not isinstance(manifest, dict):
                raise RuntimeError("双产物 manifest 非法")
            if str(manifest.get("artifact_contract_version") or "") != rendering.DUAL_EXPORT_CONTRACT_VERSION:
                raise RuntimeError("双产物 manifest 缺少有效 contract 版本")
            if str(manifest.get("asset_id") or "") != str(asset["id"]) or str(manifest.get("source_version") or "") != str(source_version["version"]):
                raise RuntimeError("双产物 manifest 资产/版本绑定不一致")
            if str(manifest.get("action") or "") != str(action) or bool(manifest.get("static")) != bool(static):
                raise RuntimeError("双产物 manifest 动作/静态分流不一致")
            if not model_path.exists():
                created.append(model_path)
            atomic_copy(source_glb, model_path)
            if not model_path.is_file() or sha256_file(model_path) != observed_source_sha or model_path.stat().st_size != source_glb_bytes:
                raise RuntimeError("双产物 model.glb 与源版本 GLB SHA-256/字节不一致")
            if not godot_report_out.exists():
                created.append(godot_report_out)
            atomic_copy(final_report_path, godot_report_out)
            if not godot_report_out.is_file():
                raise RuntimeError("双产物缺少精灵 Godot 报告")
            if not glb_report_out.exists():
                created.append(glb_report_out)
            atomic_copy(Path(godot_glb["godot_report_path"]), glb_report_out)
            if not glb_report_out.is_file():
                raise RuntimeError("双产物缺少 GLB Godot 报告")

            godot_report_payload = _read_json(godot_report_out)
            glb_report_payload = _read_json(glb_report_out)
            manifest["exported_at"] = _now()
            manifest["render_rule_version"] = RENDER_ALGORITHM
            manifest["render_parameters"] = normalize
            manifest["godot"] = {
                "ok": True,
                "rule_version": GODOT_SPRITE_VERIFY_RULE_VERSION,
                "godot_version": str(godot_report_payload.get("godot_version") or manifest.get("godot", {}).get("godot_version") or ""),
                "result": godot_report_payload.get("godot_result", {}),
                "report": godot_report_out.name,
                "report_sha256": sha256_file(godot_report_out),
            }
            manifest["glb_godot"] = {
                "ok": True,
                "rule_version": GODOT_ANIMATION_VERIFY_RULE_VERSION,
                "godot_version": str(glb_report_payload.get("godot_version") or ""),
                "source_glb_sha256": observed_source_sha,
                "result": glb_report_payload.get("godot_result", {}),
                "report": glb_report_out.name,
                "report_sha256": sha256_file(glb_report_out),
            }
            profile = manifest.get("profile") or {}
            manifest["source_glb"].update({
                "path": "model.glb", "sha256": observed_source_sha, "bytes": source_glb_bytes,
                "version": source_version["version"], "asset_id": asset["id"],
            })
            manifest["dual_export"].update({
                "contract": rendering.DUAL_EXPORT_CONTRACT_VERSION,
                "complete": True,
                "render_id": render_id,
                "exported_at": manifest["exported_at"],
                "source_version": source_version["version"],
                "source_glb_sha256": observed_source_sha,
                "source_glb_bytes": source_glb_bytes,
                "action": manifest["action"], "static": bool(manifest["static"]),
                "fps": int(profile.get("fps") or fps),
                "duration_seconds": float(profile.get("duration_seconds") or 0.0),
                "frame_count": int(profile.get("frame_count") or frame_count),
                "direction_count": int(profile.get("direction_count") or len(directions)),
                "render_rule_version": RENDER_ALGORITHM,
            })
            validation = rendering.validate_dual_export_bundle(
                out_dir, manifest, expected_asset_id=asset["id"], expected_source_version=source_version["version"],
                expected_action=action, expected_glb_sha256=observed_source_sha, expected_glb_bytes=source_glb_bytes,
            )
            if not validation.get("ok"):
                raise RuntimeError("双产物完整性门禁未通过: " + "；".join(validation.get("errors") or ["未知错误"])[:1200])
            _write_json(final_manifest_path, manifest)
            return {
                "manifest_path": str(final_manifest_path), "model_glb_path": str(model_path),
                "godot_report_path": str(godot_report_out), "godot_glb_report_path": str(glb_report_out),
                "atlas_path": str(out_dir / manifest["atlas"]["path"]),
                "mask_atlas_path": str(out_dir / manifest["mask_atlas"]["path"]),
                "manifest_sha256": sha256_file(final_manifest_path),
                "manifest_bytes": final_manifest_path.stat().st_size,
                "dual_export_ok": True,
            }
        except Exception:
            final_manifest_path.write_bytes(original_manifest_bytes)
            for path in created:
                if path.is_file():
                    path.unlink(missing_ok=True)
            raise

    with timeline_edit_lock(settings, asset["id"], source_version["version"], timeline_action):
        current_revision = db.get_timeline_revision(settings, asset["id"], source_version["version"], timeline_action)
        if current_revision != timeline_revision:
            latest_events = _timeline_events_for_render(
                settings, asset["id"], source_version["version"], timeline_action, source_version
            )
            try:
                sync_render_timeline(
                    settings, manifest_path=final_manifest_path, events=latest_events, action=timeline_action,
                )
            except RenderTimelineError as exc:
                raise RuntimeError(f"渲染期间时间轴发生变化且同步失败[{exc.code}]: {exc}") from exc
            reverify = reverify_render_after_edit(
                settings, manifest_path=final_manifest_path, out_dir=out_dir,
                update_manifest=True, operation="timeline_update",
            )
            if not reverify.get("ok"):
                errors = reverify.get("errors") or ["Godot 重验失败"]
                raise RuntimeError("渲染期间时间轴发生变化且重验失败: " + "；".join(str(x) for x in errors[:4]))
            latest_dependencies, latest_sounds, latest_normalize, final_cache_key = build_dependency_key(latest_events)
            final_report_path = out_dir / "godot_sprite_report.json"
            final_quality_ok = bool(reverify.get("quality", {}).get("ok"))
            _ = latest_dependencies, latest_sounds, latest_normalize
        dual_final = steps.run(
            "finalize_dual_export", progress=92, step="同版本双产物原子绑定与清单",
            fn=finalize_dual_export,
            outputs=lambda r: [r["manifest_path"], r["model_glb_path"], r["godot_report_path"], r["godot_glb_report_path"]],
        )
        final_report_path = Path(dual_final["godot_report_path"])
        final_manifest = _read_json(final_manifest_path)
        db.update_render_export(
            settings, render_id, state="passed", cache_key=final_cache_key,
            atlas_path=str(out_dir / final_manifest["atlas"]["path"]),
            mask_atlas_path=str(out_dir / final_manifest["mask_atlas"]["path"]),
            manifest_path=str(final_manifest_path), report_path=str(final_report_path),
            error_message=None,
        )
    return {
        "render_id": render_id, "cache_hit": False,
        "atlas_path": packed["atlas_path"], "mask_atlas_path": packed["mask_atlas_path"],
        "manifest_path": packed["manifest_path"], "godot_report_path": str(final_report_path),
        "model_glb_path": dual_final["model_glb_path"],
        "godot_glb_report_path": dual_final["godot_glb_report_path"],
        "dual_export_ok": True,
        "source_glb_sha256": observed_source_sha,
        "manifest_sha256": str(dual_final["manifest_sha256"]),
        "manifest_bytes": int(dual_final["manifest_bytes"]),
        "atlas_width": packed["atlas_width"], "atlas_height": packed["atlas_height"],
        "frame_count": packed["frame_count"], "direction_count": packed["direction_count"],
        "frame_size": frame_size, "fps": fps, "action": action, "godot_ok": True,
        "quality_ok": final_quality_ok,
    }


def _execute_binding_diagnosis(
    settings: Settings,
    asset: dict[str, Any],
    source_version: dict[str, Any],
    source_glb: Path,
    params: dict[str, Any],
    job_id: str,
    job_dir: Path,
    steps: StepRunner,
    emit: Callable[..., None],
) -> dict[str, Any]:
    """Run a real Blender 5.3.1 binding diagnosis without publishing versions."""
    version_name = str(source_version.get("version") or "")
    expected_sha = str(params.get("expected_sha256") or "").strip().lower()
    expected_bytes_raw = params.get("expected_bytes")
    if not version_name:
        raise RuntimeError("绑定诊断任务缺少源版本")
    if not expected_sha:
        raise RuntimeError("绑定诊断任务缺少 expected_sha256")
    try:
        expected_bytes = int(expected_bytes_raw)
    except (TypeError, ValueError) as exc:
        raise RuntimeError("绑定诊断任务缺少有效 expected_bytes") from exc
    actual_sha_before = sha256_file(source_glb)
    actual_bytes = int(source_glb.stat().st_size)
    if actual_sha_before != expected_sha:
        raise RuntimeError("绑定诊断源 GLB SHA-256 与任务冻结记录不一致")
    if actual_bytes != expected_bytes:
        raise RuntimeError("绑定诊断源 GLB 字节数与任务冻结记录不一致")
    job_version = str(params.get("asset_version") or params.get("source_version") or "")
    if job_version != version_name:
        raise RuntimeError("绑定诊断任务 asset_version 与源版本不一致")

    def prepare_source() -> dict[str, Any]:
        copy_path = job_dir / "source_copy.glb"
        shutil.copy2(source_glb, copy_path)
        if sha256_file(copy_path) != actual_sha_before:
            raise RuntimeError("临时源副本 SHA-256 与源 GLB 不一致")
        source_report = inspect_glb(copy_path)
        report_path = job_dir / "source_inspect.json"
        _write_json(report_path, source_report)
        if not source_report.get("ok"):
            raise RuntimeError("绑定诊断源模型检查未通过")
        return {
            "copy_path": str(copy_path),
            "inspect_path": str(report_path),
            "has_skin": bool((source_report.get("rig") or {}).get("has_skin")),
            "source_sha256": actual_sha_before,
        }

    prepared = steps.run(
        "prepare_source", progress=12, step="复制并检查源 GLB（只读原文件）",
        fn=prepare_source, outputs=lambda r: [r["copy_path"], r["inspect_path"]],
    )
    source_copy = Path(str(prepared["copy_path"]))
    has_skin = bool(prepared.get("has_skin"))
    target_glb = source_copy
    binding_mode = "verify_existing_skin"
    bind_report_path: Path | None = None
    bind_report_sha: str | None = None
    if not has_skin:
        kind = str(asset.get("kind") or "").lower()
        if kind not in {"humanoid", "unit", "character"}:
            raise RuntimeError("源 GLB 未蒙皮且资产类型不支持临时标准人形绑定诊断；请先完成真实绑定版本")
        template_id = str(params.get("template_id") or "standard_humanoid_18")
        try:
            template = template_by_id(template_id, settings.templates_path)
        except KeyError as exc:
            raise RuntimeError(f"绑定诊断模板不可用: {template_id}") from exc
        binding_mode = "fresh_bind"

        def fresh_bind() -> dict[str, Any]:
            bound_glb = job_dir / "staging" / "diagnostic_bound.glb"
            bound_glb.parent.mkdir(parents=True, exist_ok=True)
            report_path = job_dir / "bind_template_report.json"
            config_path = job_dir / "bind_template_config.json"
            _write_json(config_path, {
                "input_glb": str(source_copy),
                "output_glb": str(bound_glb),
                "report_json": str(report_path),
                "template": template,
                "auto_ground": True,
                "target_height": None,
                "source_sha256": actual_sha_before,
                # Internal no-publish diagnosis only; bind_template keeps
                # user_confirmed=false and auto_accepted=false in its report.
                "diagnostic_mode": True,
            })
            _run_blender_adapter(
                settings,
                script_name="bind_template.py",
                config_path=config_path,
                report_path=report_path,
                job_dir=job_dir,
                log_prefix="blender_bind_diagnosis",
                timeout=240,
            )
            if sha256_file(source_copy) != actual_sha_before:
                raise RuntimeError("临时绑定过程改写了源 GLB 副本")
            if not bound_glb.is_file():
                raise RuntimeError("临时绑定未生成输出 GLB")
            bound_report = inspect_glb(bound_glb)
            _write_json(job_dir / "bound_inspect.json", bound_report)
            rig = bound_report.get("rig") if isinstance(bound_report.get("rig"), dict) else {}
            if not bound_report.get("ok") or not rig.get("has_skin") or int(rig.get("unweighted_vertices") or 0) != 0:
                raise RuntimeError("临时绑定产物未通过骨架/权重检查")
            return {
                "bound_glb": str(bound_glb),
                "bind_report_path": str(report_path),
                "bind_report_sha256": sha256_file(report_path),
                "bound_glb_sha256": sha256_file(bound_glb),
            }

        bound = steps.run(
            "fresh_bind", progress=34, step="在临时副本上执行真实 Blender 绑定",
            fn=fresh_bind, outputs=lambda r: [r["bound_glb"], r["bind_report_path"], str(job_dir / "bound_inspect.json")],
        )
        target_glb = Path(str(bound["bound_glb"]))
        bind_report_path = Path(str(bound["bind_report_path"]))
        bind_report_sha = str(bound["bind_report_sha256"])

    def verify_binding() -> dict[str, Any]:
        report_path = job_dir / "binding_diagnosis_report.json"
        config_path = job_dir / "binding_diagnosis_config.json"
        config: dict[str, Any] = {
            "input_glb": str(target_glb),
            "report_json": str(report_path),
            "source_content_sha256": actual_sha_before,
            "source_bytes": actual_bytes,
            "asset_id": str(asset.get("id") or ""),
            "asset_version": version_name,
            "job_id": job_id,
            "rule_version": asset_governance.BINDING_DIAGNOSIS_RULE_VERSION,
            "binding_mode": binding_mode,
            "workspace_root": str(settings.workspace_root.resolve()),
        }
        if binding_mode == "fresh_bind" and bind_report_path is not None:
            config["bind_template_report"] = {
                "path": bind_report_path.resolve().relative_to(settings.workspace_root.resolve()).as_posix(),
                "sha256": bind_report_sha,
            }
        _write_json(config_path, config)
        report = _run_blender_adapter(
            settings,
            script_name="binding_diagnose.py",
            config_path=config_path,
            report_path=report_path,
            job_dir=job_dir,
            log_prefix="blender_binding_diagnosis",
            timeout=180,
        )
        if sha256_file(source_glb) != actual_sha_before:
            raise RuntimeError("绑定诊断期间源 GLB 被修改")
        report_sha = sha256_file(report_path)
        if str(report.get("tool") or "") != asset_governance.BINDING_DIAGNOSIS_REPORT_TOOL:
            raise RuntimeError("绑定诊断报告工具标识不符")
        if str(report.get("rule_version") or "") != asset_governance.BINDING_DIAGNOSIS_RULE_VERSION:
            raise RuntimeError("绑定诊断报告规则版本不符")
        if str(report.get("blender_version") or "") != "5.3.1":
            raise RuntimeError(f"绑定诊断 Blender 版本不在正式基线: {report.get('blender_version')}")
        if str(report.get("asset_id") or "") != str(asset.get("id") or ""):
            raise RuntimeError("绑定诊断报告 asset_id 不符")
        if str(report.get("asset_version") or "") != version_name:
            raise RuntimeError("绑定诊断报告 asset_version 不符")
        if str(report.get("job_id") or "") != job_id:
            raise RuntimeError("绑定诊断报告 job_id 不符")
        if str(report.get("content_sha256") or "") != actual_sha_before:
            raise RuntimeError("绑定诊断报告源内容 SHA-256 不符")
        if int(report.get("bytes") or -1) != actual_bytes:
            raise RuntimeError("绑定诊断报告源字节数不符")
        if not report.get("ok") or not isinstance(report.get("binding"), dict) or report["binding"].get("status") != "passed":
            raise RuntimeError("绑定诊断报告未通过")
        if int(report.get("unweighted_vertices") or 0) != 0:
            raise RuntimeError("绑定诊断报告存在未绑定顶点")
        deformation = report.get("deformation_check") if isinstance(report.get("deformation_check"), dict) else {}
        if float(deformation.get("max_displacement") or 0.0) <= 0.001 or int(deformation.get("moved_vertices") or 0) < 1:
            raise RuntimeError("绑定诊断报告未证明真实网格形变")
        relative_report = report_path.resolve().relative_to(settings.workspace_root.resolve()).as_posix()
        record = db.issue_binding_diagnosis(
            settings,
            asset_id=str(asset.get("id") or ""),
            asset_version=version_name,
            content_sha256=actual_sha_before,
            bytes_=actual_bytes,
            job_id=job_id,
            report_path=relative_report,
            report_sha256=report_sha,
            rule_version=asset_governance.BINDING_DIAGNOSIS_RULE_VERSION,
            blender_version=str(report.get("blender_version") or ""),
            status="passed",
            evidence={
                "binding_mode": binding_mode,
                "joint_count": report.get("joint_count"),
                "armature_name": report.get("armature_name"),
                "skinned_mesh_count": report.get("skinned_mesh_count"),
                "unweighted_vertices": report.get("unweighted_vertices"),
                "max_influences": report.get("max_influences"),
                "deformation_check": deformation,
                "verified_glb_sha256": report.get("verified_glb_sha256"),
                "bound_output_sha256": report.get("bound_output_sha256"),
                "bind_template_report": report.get("bind_template_report"),
            },
        )
        return {
            "diagnosis_id": record["id"],
            "report_path": relative_report,
            "report_sha256": report_sha,
            "content_sha256": actual_sha_before,
            "bytes": actual_bytes,
            "rule_version": asset_governance.BINDING_DIAGNOSIS_RULE_VERSION,
            "blender_version": str(report.get("blender_version") or ""),
            "binding_mode": binding_mode,
            "binding": report.get("binding"),
            "deformation_check": deformation,
            "joint_count": report.get("joint_count"),
            "armature_name": report.get("armature_name"),
            "verified_glb_sha256": report.get("verified_glb_sha256"),
            "bound_output_sha256": report.get("bound_output_sha256"),
            "record": record,
        }

    verified = steps.run(
        "verify_binding", progress=66,
        step="真实 Blender 权重与骨骼形变验证" if has_skin else "真实 Blender 临时绑定产物验证",
        fn=verify_binding, outputs=lambda r: [str(job_dir / "binding_diagnosis_report.json")],
    )
    emit(
        job_id, event_type="binding_diagnosis_issued",
        message=f"已签发服务端绑定诊断 {verified['diagnosis_id']}",
        data={
            "diagnosis_id": verified["diagnosis_id"],
            "report_path": verified["report_path"],
            "report_sha256": verified["report_sha256"],
            "content_sha256": verified["content_sha256"],
            "bytes": verified["bytes"],
            "rule_version": verified["rule_version"],
            "blender_version": verified["blender_version"],
            "binding_mode": verified["binding_mode"],
        },
        progress=94, step="签发服务端绑定诊断",
    )
    return {
        "asset_id": str(asset.get("id") or ""),
        "asset_version": version_name,
        "version": version_name,
        "cache_hit": False,
        "diagnosis_id": verified["diagnosis_id"],
        "report_path": verified["report_path"],
        "report_sha256": verified["report_sha256"],
        "content_sha256": verified["content_sha256"],
        "bytes": verified["bytes"],
        "rule_version": verified["rule_version"],
        "blender_version": verified["blender_version"],
        "binding_mode": verified["binding_mode"],
        "binding": verified["binding"],
        "deformation_check": verified["deformation_check"],
        "joint_count": verified["joint_count"],
        "armature_name": verified["armature_name"],
        "verified_glb_sha256": verified["verified_glb_sha256"],
        "bound_output_sha256": verified["bound_output_sha256"],
    }


def execute_job(settings: Settings, job: dict[str, Any], emit: Callable[..., None], *, stage_namespace: str = "") -> dict[str, Any]:
    job_id = job["id"]
    params = dict(job.get("params") or {})
    job_type = job.get("type")
    if job_type == "batch_item":
        # The row precheck is evaluated before any stage/tool work and again
        # immediately before execution so stale snapshots fail closed.
        return _execute_batch_item(settings, job, emit)
    if job_type in batch.PRECONDITION_JOB_OPERATIONS and job.get("asset_id"):
        asset = db.get_asset(settings, str(job["asset_id"]))
        if not asset:
            raise RuntimeError("资产不存在")
        version_name = str(
            params.get("source_version")
            or batch.resolve_source_version_name(settings, asset, str(job_type), params)
        )
        gate = batch.operation_precondition(
            settings,
            str(job["asset_id"]),
            str(job_type),
            params,
            version_name=version_name,
            check_tools=False,
            allow_preview_candidate=bool(stage_namespace and params.get("preview")),
        )
        if not gate.get("ok"):
            raise RuntimeError(str(gate.get("message") or gate.get("code") or "前置条件未满足"))
        params.setdefault("source_version", version_name)
        job = {**job, "params": params}
    needs_blender = job_type in {"rig", "equip", "actions", "action", "weight_edit", "bone_edit", "mesh_repair", "render", "mount_compose", "binding_diagnosis"}
    needs_godot = job_type in {"rig", "equip", "actions", "action", "weight_edit", "bone_edit", "mesh_repair", "render", "mount_compose", "static_export", "retarget_preview"}
    if job_type == "retarget_preview" and job.get("asset_id"):
        gate = batch.retarget_preview_precondition(settings, str(job["asset_id"]), params, version_name=str(params.get("source_version") or ""))
        if not gate.get("ok"):
            raise RuntimeError(f"{gate.get('code') or 'retarget_blocked'}: {gate.get('message') or '重定向预览前置条件未满足'}")
    if needs_blender:
        # Fail before creating steps, launching Blender, or reusing caches when
        # the configured Blender is outside the explicitly verified matrix.
        require_verified_blender_runtime(settings)
    if needs_godot:
        require_godot_runtime(settings)
    job_dir = settings.workspace_root / "jobs" / job_id
    if stage_namespace:
        job_dir = job_dir / stage_namespace
    job_dir.mkdir(parents=True, exist_ok=True)
    steps = StepRunner(settings, job, emit, namespace=stage_namespace)
    if job_type == "mount_compose":
        from . import mounts
        return mounts.execute_compose_job(settings, job, job_dir, steps, emit)
    asset, source_version, source_glb = _source_asset(settings, job)
    kind = str(asset.get("kind", "")).lower()

    if job_type == "retarget_preview":
        return _execute_retarget_preview_pipeline(
            settings, asset, source_version, source_glb, params, job_id, job_dir, steps, emit,
        )
    if job_type == "binding_diagnosis":
        return _execute_binding_diagnosis(
            settings, asset, source_version, source_glb, params, job_id, job_dir, steps, emit,
        )
    if job_type == "render":
        return _execute_render_pipeline(settings, asset, source_version, source_glb, params, job_id, job_dir, steps, emit)
    if job_type == "mesh_repair":
        return _execute_mesh_repair_pipeline(settings, asset, source_version, source_glb, params, job_id, job_dir, steps, emit)
    if job_type == "weight_edit":
        return _execute_weight_edit_pipeline(settings, asset, source_version, source_glb, params, job_id, job_dir, steps, emit)
    if job_type == "bone_edit":
        return _execute_bone_edit_pipeline(settings, asset, source_version, source_glb, params, job_id, job_dir, steps, emit)
    if job_type == "equip":
        return _execute_equipment_pipeline(settings, asset, source_version, source_glb, params, job_id, job_dir, steps, emit)
    if job_type in {"action", "actions"}:
        return _execute_action_pipeline(settings, asset, source_version, source_glb, params, job_id, job_dir, steps, emit)

    if job_type == "inspect":
        inspect_res = _inspection_step(settings, steps, source_glb, job_dir, "source_inspect", 30)
        db.update_version(settings, asset["id"], source_version["version"], report_path=inspect_res["report_path"])
        db.update_asset(settings, asset["id"], status="inspected" if inspect_res["inspection"]["ok"] else "inspection_failed")
        return {"asset_id": asset["id"], "version": source_version["version"], "report_path": inspect_res["report_path"], "inspection": inspect_res["inspection"]}

    if job_type == "static_export":
        if kind in {"humanoid", "unit", "character"}:
            raise RuntimeError("人形资产需要绑定，不使用静态导出")
        preview = bool(params.get("preview"))
        parent_artifact_sha256 = str(
            source_version.get("resolved_artifact_sha256")
            or _version_artifact_sha256(source_version, source_glb)
        )
        cache_key = make_cache_key(
            "static_export",
            parent_artifact_sha256,
            params,
            parent_version=str(source_version.get("version") or ""),
        )
        cached = _find_reusable_version(
            settings,
            asset_id=asset["id"],
            cache_key=cache_key,
            parent_version=str(source_version.get("version") or ""),
            parent_artifact_sha256=parent_artifact_sha256,
            preview=preview,
        )
        if cached:
            emit(job_id, event_type="cache_hit", message=f"命中缓存版本 {cached['version']}", data={"version": cached["version"], "cache_key": cache_key}, progress=98, step="缓存命中")
            return {"asset_id": asset["id"], "version": cached["version"], "cache_hit": True, "glb_path": cached.get("glb_path"), "manifest_path": cached.get("manifest_path"), "candidate": cached.get("state") == "candidate"}
        inspect_res = _inspection_step(settings, steps, source_glb, job_dir, "source_inspect", 15)
        inspection = inspect_res["inspection"]
        if inspection.get("rig", {}).get("has_skin"):
            raise RuntimeError("静态导出仅支持无蒙皮资产")
        staged = job_dir / "staging" / "export.glb"

        def stage_export() -> dict[str, Any]:
            _copy_staged(source_glb, staged)
            if sha256_file(staged) != sha256_file(source_glb):
                raise RuntimeError("静态复制后哈希不一致")
            return {"glb_path": str(staged), "sha256": sha256_file(staged), "rig_skipped": True, "actions_skipped": True}

        export_res = steps.run("stage_export", progress=35, step="静态导出（跳过绑骨与动作）", fn=stage_export, outputs=lambda r: [r["glb_path"]])
        inspect_out = job_dir / "result_inspect.json"
        inspect_res2 = steps.run(
            "inspect_result",
            progress=55,
            step="导出文件检查",
            fn=lambda: (lambda r: (_write_json(inspect_out, r), {"report_path": str(inspect_out), "inspection": compact_inspection(r)})[1])(inspect_glb(staged)),
            outputs=lambda r: [r["report_path"]],
        )
        if not inspect_res2["inspection"].get("ok"):
            raise RuntimeError("静态导出文件检查未通过")
        godot_res = _godot_step(
            settings, steps, glb=staged, job_dir=job_dir, mode="static", progress=78,
            expected_bones=0, expected_action="", require_bend=False,
        )
        publish_manifest = {"inspection": inspect_res2["inspection"], "actions": [], "godot": {"ok": True, "rule_version": GODOT_ANIMATION_VERIFY_RULE_VERSION, "result": godot_res.get("godot_result", {})}, "rig_skipped": True, "actions_skipped": True}

        def publish() -> dict[str, Any]:
            return _publish_version(
                settings, asset=asset, source_version=source_version, operation="static_export", cache_key=cache_key,
                job_id=job_id, staged_glb=staged, manifest_payload=publish_manifest,
                artifacts={"inspect_report": Path(inspect_out), "godot_report": Path(godot_res["report_path"])},
                preview=preview, parent_artifact_sha256=parent_artifact_sha256,
            )

        pub = steps.run("publish", progress=94, step="发布静态版本", fn=publish, outputs=lambda r: [r["manifest_path"], r["glb_path"]])
        return {"asset_id": asset["id"], "version": pub["version"], "cache_hit": False, "glb_path": pub["glb_path"], "manifest_path": pub["manifest_path"], "rig_skipped": True, "godot_ok": True, "candidate": preview}

    if job_type != "rig":
        raise RuntimeError(f"不支持的任务类型: {job_type}")

    if kind in {"building", "static", "environment"}:
        raise RuntimeError("静态资产跳过骨骼绑定，请使用静态导出任务")
    templates = load_templates(settings.templates_path)
    template_id = str(params.get("template_id") or "standard_humanoid_18")
    try:
        template = template_by_id(template_id, settings.templates_path)
    except KeyError as exc:
        raise RuntimeError(str(exc)) from exc
    normalized = normalize_params(params)
    preview = bool(params.get("preview"))
    parent_artifact_sha256 = str(
        source_version.get("resolved_artifact_sha256")
        or _version_artifact_sha256(source_version, source_glb)
    )
    calibration_draft_id = str(params.get("calibration_draft_id") or "").strip()
    # Pre-bind markers/confirmation are server-draft fields. Never honour raw
    # caller-supplied copies without the version/SHA/revision validation below.
    for key in ("calibration_markers", "pre_bind_confirmed", "views_reviewed", "calibration_revision"):
        normalized.pop(key, None)
    calibration_draft: dict[str, Any] | None = None
    calibration_assessment: dict[str, Any] | None = None
    source_probe = inspect_glb(source_glb) if source_glb.is_file() else {}
    source_has_skin = bool((source_probe.get("rig") or {}).get("has_skin"))
    if source_has_skin:
        # Existing skinned models keep the legacy reuse/rebind path. A
        # pre-bind draft is meaningless there and is not allowed to leak into
        # the cache key or replace markers for an already-skinned asset.
        calibration_draft_id = ""
        normalized.pop("calibration_draft_id", None)
    else:
        gate = rig_calibration.binding_draft_gate(
            settings,
            source_has_skin=False,
            asset_id=str(asset.get("id") or ""),
            asset_version=str(source_version.get("version") or ""),
            source_glb=source_glb,
            template_id=str(template.get("id") or template_id),
            draft_id=calibration_draft_id or None,
        )
        if not gate.get("ok"):
            raise RuntimeError(f"{gate.get('code') or 'prebind_calibration_draft_required'}: {gate.get('message') or '需要已确认的服务端绑前校准草稿'}")
    if calibration_draft_id:
        source_sha = sha256_file(source_glb)
        source_bytes = int(source_glb.stat().st_size)
        resolved_draft = rig_calibration.resolve_draft_for_pipeline(
            settings,
            draft_id=calibration_draft_id,
            asset_id=str(asset.get("id") or ""),
            asset_version=str(source_version.get("version") or ""),
            source_sha256=source_sha,
            source_bytes=source_bytes,
            template_id=str(template.get("id") or template_id),
        )
        calibration_draft = resolved_draft["draft"]
        calibration_assessment = resolved_draft["assessment"]
        normalized["calibration_draft_id"] = calibration_draft_id
        normalized["calibration_revision"] = int(calibration_draft.get("revision") or 0)
        normalized["calibration_markers"] = resolved_draft["markers"]
        normalized["pre_bind_confirmed"] = bool(resolved_draft["user_confirmed"])
        normalized["pre_bind_auto_accepted"] = bool(resolved_draft.get("auto_accepted", False))
        normalized["views_reviewed"] = list(resolved_draft.get("views_reviewed") or [])
        draft_options = resolved_draft.get("options") or {}
        if "auto_ground" in draft_options:
            normalized["auto_ground"] = bool(draft_options.get("auto_ground"))
        if "target_height" in draft_options:
            normalized["target_height"] = draft_options.get("target_height")
    cache_key = make_cache_key(
        "rig",
        parent_artifact_sha256,
        {
            **normalized,
            "template_fingerprint": _fingerprint(template),
            "rig_anatomical_fit_rule_version": RIG_ANATOMICAL_FIT_RULE_VERSION,
            "rig_prebind_rule_version": rig_calibration.PREBIND_RULE_VERSION,
        },
        parent_version=str(source_version.get("version") or ""),
    )
    cached = _find_reusable_version(
        settings,
        asset_id=asset["id"],
        cache_key=cache_key,
        parent_version=str(source_version.get("version") or ""),
        parent_artifact_sha256=parent_artifact_sha256,
        preview=preview,
    )
    if cached:
        emit(job_id, event_type="cache_hit", message=f"命中缓存版本 {cached['version']}", data={"version": cached["version"], "cache_key": cache_key}, progress=98, step="缓存命中")
        cached_manifest = _read_version_manifest(cached) if cached.get("manifest_path") else {}
        return {
            "asset_id": asset["id"],
            "version": cached["version"],
            "cache_hit": True,
            "glb_path": cached.get("glb_path"),
            "manifest_path": cached.get("manifest_path"),
            "candidate": cached.get("state") == "candidate",
            "publication_state": cached.get("state"),
            "rest_estimated": bool(cached_manifest.get("rest_estimated")),
            "rest_confirmation_required": bool(cached_manifest.get("rest_confirmation_required")),
            "rest_confirmation_status": cached_manifest.get("rest_confirmation_status"),
        }

    inspect_res = _inspection_step(settings, steps, source_glb, job_dir, "source_inspect", 12)
    source_report = _read_json(Path(inspect_res["report_path"]))
    if not source_report.get("ok"):
        raise RuntimeError("源模型检查未通过，不能进入绑定")
    if bool((source_report.get("rig") or {}).get("terminal_multi_skin_assembly")):
        raise RuntimeError(
            "源 GLB 是终态多骨架/多 skin 组合产物（rest_metadata=missing，单 record v2 schema 不支持），"
            "禁止重新绑定或派生；请回到组成前的单骨架资产分别处理"
        )
    has_skin = bool(source_report.get("rig", {}).get("has_skin"))
    reuse = has_skin and not bool(params.get("force_rebind", False))
    staged_glb = job_dir / "staging" / "rigged.glb"
    staged_glb.parent.mkdir(parents=True, exist_ok=True)
    bind_report_path = job_dir / "bind_report.json"
    editable_blend = job_dir / "editable.blend"

    if reuse:
        def reuse_existing() -> dict[str, Any]:
            source_rest_fields = _rest_contract_fields(source_report)
            if source_rest_fields:
                _copy_staged(source_glb, staged_glb)
                return {
                    "reused_existing_rig": True,
                    "glb_path": str(staged_glb),
                    "source_bones": source_report["rig"].get("joint_count", 0),
                    "source_actions": source_report.get("animations", {}).get("names", []),
                    "rest_record": source_rest_fields["rest_record"],
                    "rest_record_sha256": source_rest_fields["rest_record_sha256"],
                    "rest_source": "source_was_bone_rest_v2",
                    "rest_estimated": source_rest_fields["rest_estimated"],
                }
            source_manifest = _read_version_manifest(source_version) if source_version.get("manifest_path") else {}
            recovered = _recover_rest_record_from_version_artifacts(
                settings,
                source_version=source_version,
                source_manifest=source_manifest,
                source_glb=source_glb,
                template=template,
                job_dir=job_dir,
            )
            if recovered is not None:
                recovered_record, recovered_source = recovered
                armature_name = str(recovered_record.get("armature_name") or "Armature")
                attach_rest_record_to_glb(source_glb, staged_glb, recovered_record, armature_name)
                return {
                    "reused_existing_rig": True,
                    "glb_path": str(staged_glb),
                    "source_bones": source_report["rig"].get("joint_count", 0),
                    "source_actions": source_report.get("animations", {}).get("names", []),
                    "rest_record": recovered_record,
                    "rest_record_sha256": record_sha256(recovered_record),
                    "rest_source": recovered_source,
                    "rest_estimated": bool(recovered_record.get("estimated")),
                }
            inferred_record, armature_name = infer_rest_record_from_glb(source_glb, template=template)
            attach_rest_record_to_glb(source_glb, staged_glb, inferred_record, armature_name)
            return {
                "reused_existing_rig": True,
                "glb_path": str(staged_glb),
                "source_bones": source_report["rig"].get("joint_count", 0),
                "source_actions": source_report.get("animations", {}).get("names", []),
                "rest_record": inferred_record,
                "rest_record_sha256": record_sha256(inferred_record),
                "rest_source": "legacy_glb_inferred",
                "rest_estimated": bool(inferred_record.get("estimated")),
            }

        bind_res = steps.run("reuse_existing_rig", progress=38, step="复用已有骨架与蒙皮", fn=reuse_existing, outputs=lambda r: [r["glb_path"]])
        expected_bones = int(source_report["rig"].get("joint_count") or 18)
        available_actions = source_report.get("animations", {}).get("names") or []
        expected_action = str(params.get("expected_action") or (available_actions[0] if available_actions else ""))
        require_bend = expected_action == "elbow_test"
        rig_details = {
            "reused_existing_rig": True,
            "bones": expected_bones,
            "template_id": template.get("id"),
            "template_version": template.get("version"),
            "rest_record_version": REST_CONTRACT_VERSION,
            "rest_record_sha256": bind_res.get("rest_record_sha256"),
            "rest_provenance": (bind_res.get("rest_record") or {}).get("provenance") if isinstance(bind_res.get("rest_record"), dict) else None,
            "rest_estimated": bool((bind_res.get("rest_record") or {}).get("estimated")) if isinstance(bind_res.get("rest_record"), dict) else True,
            "rest_source": bind_res.get("rest_source"),
            "auto_accepted": False,
            "user_confirmed": False,
        }
    else:
        script_path = Path(__file__).resolve().parent / "blender_scripts" / "bind_template.py"
        config_path = job_dir / "bind_config.json"
        config = {
            "input_glb": str(source_glb),
            "output_glb": str(staged_glb),
            "source_blend": str(editable_blend),
            "report_json": str(bind_report_path),
            "template": template,
            "auto_ground": bool(normalized.get("auto_ground", True)),
            "target_height": normalized.get("target_height"),
            "source_sha256": source_version.get("source_sha256"),
            "views_reviewed": (
                normalized["views_reviewed"]
                if "views_reviewed" in normalized
                else ["front", "side"]
            ),
            "pre_bind_confirmed": bool(normalized.get("pre_bind_confirmed", False)),
        }
        if isinstance(normalized.get("calibration_markers"), dict):
            config["calibration_markers"] = normalized["calibration_markers"]
        _write_json(config_path, config)

        def blender_bind() -> dict[str, Any]:
            blender_path = effective_tool_path(settings, "blender_path")
            if not blender_path or not Path(blender_path).is_file():
                raise RuntimeError(f"Blender 不可用: {blender_path}")
            cmd = blender_script_command(
                blender_path,
                script_path,
                "--",
                "--config",
                str(config_path),
            )
            proc = subprocess.run(
                cmd,
                cwd=str(job_dir),
                text=True,
                capture_output=True,
                timeout=240,
                env=clean_subprocess_env(temp_dir=job_dir / "tmp"),
            )
            (job_dir / "blender_stdout.log").write_text(proc.stdout or "", encoding="utf-8")
            (job_dir / "blender_stderr.log").write_text(proc.stderr or "", encoding="utf-8")
            report = _read_json(bind_report_path) if bind_report_path.is_file() else {"ok": False, "error": "Blender 未生成 bind_report.json"}
            if proc.returncode != 0 or not report.get("ok"):
                raise RuntimeError(report.get("error") or (proc.stderr or proc.stdout or "Blender 绑定失败")[-800:])
            return {
                "glb_path": str(staged_glb),
                "bind_report_path": str(bind_report_path),
                "editable_blend": str(editable_blend) if editable_blend.is_file() else None,
                "bones": report.get("armature", {}).get("bones", 0),
                "weights": report.get("weights", []),
                "deformation": report.get("deformation_check", {}),
                "anatomical_fit": report.get("anatomical_fit") or {},
                "rest_record": report.get("rest_record"),
                "rest_record_sha256": report.get("rest_record_sha256"),
                "rest_source": "bind_template_authored",
                "reused_existing_rig": False,
                "pre_bind_calibration": report.get("pre_bind_calibration") or {},
                "calibration_markers_applied": bool(report.get("calibration_markers_applied")),
            }

        bind_res = steps.run("blender_bind", progress=38, step="模板绑定与自动权重", fn=blender_bind, outputs=lambda r: [r["glb_path"], r["bind_report_path"]] + ([r["editable_blend"]] if r.get("editable_blend") else []))
        expected_bones = int(bind_res.get("bones") or len(template.get("bones", [])))
        expected_action = str(params.get("expected_action") or "elbow_test")
        require_bend = True
        anatomical_fit = bind_res.get("anatomical_fit") or {}
        if anatomical_fit.get("rule_version") != RIG_ANATOMICAL_FIT_RULE_VERSION or anatomical_fit.get("status") != "passed":
            reason = ", ".join(str(item) for item in (anatomical_fit.get("errors") or ["missing anatomical fit report"]))
            raise RuntimeError(f"needs_manual_rig_review: 自动绑定未通过解剖贴合度门禁 ({reason})")
        anatomical_summary = {
            key: anatomical_fit.get(key)
            for key in (
                "rule_version", "status", "confidence", "thresholds",
                "max_terminal_outside_m", "terminal_outside_m",
                "min_segment_inside_ratio", "segment_inside_ratio",
                "max_joint_centerline_deviation_m", "joint_centerline_deviation_m",
                "max_symmetry_length_error", "symmetry_length_error",
                "max_mirror_position_error_m", "mirror_position_error_m",
                "bone_lengths_m", "errors", "manual_confirmation_override", "override_errors",
            )
            if key in anatomical_fit
        }
        pre_bind_summary = rig_calibration.compact_bind_report(bind_res.get("pre_bind_calibration"))
        rig_details = {
            "reused_existing_rig": False,
            "bones": expected_bones,
            "template_id": template.get("id"),
            "template_version": template.get("version"),
            "anatomical_fit": anatomical_summary,
            "pre_bind_calibration": pre_bind_summary,
            "calibration_draft_id": calibration_draft_id,
            "calibration_revision": int((calibration_draft or {}).get("revision") or 0),
            "calibration_markers_applied": bool(bind_res.get("calibration_markers_applied")),
            "auto_accepted": bool((calibration_draft or {}).get("auto_accepted", False)),
            "user_confirmed": bool(pre_bind_summary.get("user_confirmed")),
            "rest_record_version": REST_CONTRACT_VERSION,
            "rest_record_sha256": bind_res.get("rest_record_sha256"),
            "rest_provenance": (bind_res.get("rest_record") or {}).get("provenance") if isinstance(bind_res.get("rest_record"), dict) else None,
            "rest_estimated": bool((bind_res.get("rest_record") or {}).get("estimated")) if isinstance(bind_res.get("rest_record"), dict) else True,
            "rest_source": bind_res.get("rest_source"),
        }

    result_inspect_path = job_dir / "result_inspect.json"

    def inspect_result_action() -> dict[str, Any]:
        r = inspect_glb(staged_glb)
        _write_json(result_inspect_path, r)
        if not r.get("ok"):
            raise RuntimeError("绑定产物检查未通过")
        if not r.get("rig", {}).get("has_skin"):
            raise RuntimeError("绑定产物缺少骨架/蒙皮")
        if r.get("rig", {}).get("unweighted_vertices", 0) != 0:
            raise RuntimeError("绑定产物存在未绑定顶点")
        _rest_contract_fields(r, required=True)
        return {"report_path": str(result_inspect_path), "inspection": compact_inspection(r)}

    result_inspect = steps.run("inspect_result", progress=56, step="检查绑定产物", fn=inspect_result_action, outputs=lambda r: [r["report_path"]])
    rest_fields = _rest_contract_fields(result_inspect["inspection"], required=True)
    if rig_details.get("rest_record_sha256") and rig_details["rest_record_sha256"] != rest_fields["rest_record_sha256"]:
        raise RuntimeError("绑定产物 GLB extras 与初绑/注入的 rest record 不一致")
    rig_details["rest_record_sha256"] = rest_fields["rest_record_sha256"]
    rig_details["rest_record_version"] = REST_CONTRACT_VERSION
    rig_details["rest_provenance"] = rest_fields.get("rest_provenance")
    rig_details["rest_estimated"] = rest_fields.get("rest_estimated")
    actions = [str(name) for name in (result_inspect["inspection"].get("animations", {}).get("names") or [])]
    expected_durations = _inspection_animation_durations(source_report if reuse else result_inspect["inspection"])
    godot_res = _godot_step(
        settings, steps, glb=staged_glb, job_dir=job_dir, mode="rig", progress=78,
        expected_bones=expected_bones, expected_action=expected_action, require_bend=require_bend,
        expected_actions=actions, expected_durations=expected_durations,
    )
    rest_estimated = bool(rest_fields.get("rest_estimated"))
    if rest_estimated:
        rig_details["rest_confirmation_required"] = True
        rig_details["rest_confirmation_status"] = "pending"
    else:
        rig_details["rest_confirmation_required"] = False
        rig_details["rest_confirmation_status"] = "not_required"
    manifest_payload = {
        "inspection": result_inspect["inspection"],
        "rig": rig_details,
        "actions": actions,
        "godot": {"ok": True, "rule_version": GODOT_ANIMATION_VERIFY_RULE_VERSION, "result": godot_res.get("godot_result", {})},
        "rest_confirmation_required": rest_estimated,
        "rest_confirmation_status": "pending" if rest_estimated else "not_required",
        **rest_fields,
    }
    artifacts = {
        "inspect_report": result_inspect_path,
        "godot_report": Path(godot_res["report_path"]),
    }
    if bind_report_path.is_file():
        artifacts["bind_report"] = bind_report_path
    if editable_blend.is_file():
        artifacts["editable_blend"] = editable_blend

    def publish() -> dict[str, Any]:
        return _publish_version(
            settings, asset=asset, source_version=source_version, operation="rig", cache_key=cache_key,
            job_id=job_id, staged_glb=staged_glb, manifest_payload=manifest_payload, artifacts=artifacts,
            preview=preview or bool(manifest_payload.get("rest_confirmation_required")),
            parent_artifact_sha256=parent_artifact_sha256,
        )

    pub = steps.run("publish", progress=94, step="发布绑定版本", fn=publish, outputs=lambda r: [r["manifest_path"], r["glb_path"]])
    return {
        "asset_id": asset["id"],
        "version": pub["version"],
        "cache_hit": False,
        "glb_path": pub["glb_path"],
        "manifest_path": pub["manifest_path"],
        "reused_existing_rig": reuse,
        "godot_ok": True,
        "actions": actions,
        "anatomical_fit": rig_details.get("anatomical_fit", {}),
        "rest_record_sha256": rest_fields["rest_record_sha256"],
        "rest_estimated": rest_estimated,
        "rest_confirmation_required": rest_estimated,
        "candidate": preview or rest_estimated,
        "publication_state": "candidate" if preview or rest_estimated else "published",
        "pre_bind_calibration": rig_details.get("pre_bind_calibration") or {},
        "calibration_draft_id": calibration_draft_id,
        "calibration_revision": int((calibration_draft or {}).get("revision") or 0),
        "calibration_markers_applied": bool(rig_details.get("calibration_markers_applied")),
        "auto_accepted": bool(rig_details.get("auto_accepted", False)),
        "user_confirmed": bool(rig_details.get("user_confirmed", False)),
    }


class JobRunner:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="was-job-runner", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=5.0)
        self._thread = None

    def _claim_next(self) -> dict[str, Any] | None:
        with db.get_conn(self.settings) as conn:
            row = conn.execute(
                "SELECT id FROM jobs WHERE state='queued' ORDER BY created_at ASC, id ASC LIMIT 1"
            ).fetchone()
            if not row:
                return None
            job_id = row["id"]
            cur = conn.execute(
                "UPDATE jobs SET state='running', started_at=?, step='启动任务', progress=1, error_code=NULL, error_message=NULL "
                "WHERE id=? AND state='queued'",
                (_now(), job_id),
            )
            conn.commit()
            if cur.rowcount != 1:
                return None
        return db.get_job(self.settings, job_id)

    def _loop(self) -> None:
        while not self._stop.is_set():
            if db.get_setting(self.settings, "queue_paused", False):
                time.sleep(WAIT_SECONDS)
                continue
            job = self._claim_next()
            if job is None:
                time.sleep(WAIT_SECONDS)
                continue
            self._run(job)

    def _run(self, job: dict[str, Any]) -> None:
        job_id = job["id"]
        db.append_event(self.settings, job_id, event_type="started", message="任务开始执行", step="启动任务", progress=2)
        try:
            # Snapshot the configured tool binaries at task start so saving a
            # new path only affects tasks that start afterwards.
            job_settings = replace(
                self.settings,
                blender_path=effective_tool_path(self.settings, "blender_path"),
                godot_path=effective_tool_path(self.settings, "godot_path"),
            )
            result = execute_job(job_settings, job, self.emit)
            # mount_compose commits its job row and combination pointer in the
            # same SQLite transaction inside execute_compose_job.
            if job.get("type") != "mount_compose":
                db.update_job(
                    self.settings,
                    job_id,
                    state="passed",
                    progress=100.0,
                    step="已完成",
                    result_json=json.dumps(result, ensure_ascii=False, separators=(",", ":")),
                    finished_at=_now(),
                )
            if job.get("type") == "batch_item":
                db.finish_batch_row(self.settings, job_id=job_id, state="passed", result=result)
            if job.get("type") == "render":
                db.finish_render_job(self.settings, job_id=job_id, state="passed", result=result)
            self.emit(job_id, event_type="completed", message="任务已完成", data={"result": result}, progress=100.0, step="已完成")
        except CancelledJob as exc:
            db.finalize_cancelled_job(self.settings, job_id=job_id, error=str(exc))
            if job.get("type") == "mount_compose":
                from . import mounts
                mounts.fail_compose_job_atomic(
                    self.settings, job_id=job_id, error=str(exc), state="cancelled", error_code="cancelled",
                )
            self.emit(job_id, event_type="cancelled", message="任务已取消", level="warning", data={"error": str(exc)}, progress=0.0, step="已取消")
        except Exception as exc:  # noqa: BLE001
            message = str(exc) or type(exc).__name__
            if job.get("type") == "mount_compose":
                from . import mounts
                mounts.fail_compose_job_atomic(
                    self.settings, job_id=job_id, error=message,
                    error_code=type(exc).__name__,
                )
            else:
                db.update_job(
                    self.settings, job_id, state="failed", error_code=type(exc).__name__,
                    error_message=message[:2000], finished_at=_now(), step="失败",
                )
            if job.get("type") == "batch_item":
                db.finish_batch_row(self.settings, job_id=job_id, state="failed", error=message)
            if job.get("type") == "render":
                db.finish_render_job(self.settings, job_id=job_id, state="failed", error=message)
            self.emit(job_id, event_type="failed", message=f"任务失败：{message[:800]}", level="error", data={"error": message[:2000]}, step="失败")

    def emit(
        self,
        job_id: str,
        *,
        event_type: str,
        message: str,
        level: str = "info",
        data: dict[str, Any] | None = None,
        progress: float | None = None,
        step: str | None = None,
    ) -> None:
        db.append_event(self.settings, job_id, event_type=event_type, message=message, level=level, data=data, progress=progress, step=step)
