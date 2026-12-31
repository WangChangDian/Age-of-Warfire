"""P2 batch snapshot, independent-step precheck and configuration resolution.

The precheck is computed only from frozen source versions, library metadata and
the requested independent steps. Fixture ``expected`` fields are never read.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any

from . import db
from .config import Settings
from .glb_inspect import inspect_glb, sha256_file
from .templates import load_templates
from .rest_contract import record_sha256, validate_rest_record

STEP_KEYS = ("rig", "equip", "action")
STATIC_KINDS = {"building", "static", "environment"}
HUMANOID_KINDS = {"humanoid", "unit", "character"}
BUILTIN_SLOTS = ("hand.R", "hand.L")
DERIVED_REST_OPERATIONS = {"equip", "actions", "action", "weight_edit", "mesh_repair", "bone_edit"}
PRECONDITION_JOB_OPERATIONS = {"rig", "mesh_repair", "bone_edit", "equip", "actions", "action", "weight_edit", "static_export"}

_RECOVERY_TARGETS = {
    "library": {"label": "返回资产库重新选择", "route": "/library", "action": "select_asset"},
    "rigging": {"label": "去骨骼蒙皮页处理", "route": "/model/rigging", "action": "open_rigging"},
    "equipment": {"label": "去装备挂点补充", "route": "/model/equipment", "action": "open_equipment"},
    "animation": {"label": "去动作制作调整", "route": "/animation", "action": "open_animation"},
    "inspect": {"label": "去模型检测处理", "route": "/model/inspect", "action": "open_inspect"},
    "settings": {"label": "去系统设置检查工具", "route": "/settings", "action": "open_settings"},
    "batch_retry": {"label": "重新预检并重试该行", "route": "/batch", "action": "retry_row"},
    "version_refresh": {"label": "刷新预检并使用最新源版本", "route": "/batch", "action": "refresh_precheck"},
}

_RECOVERY_GROUPS = {
    "library": {
        "asset_not_found", "missing_source", "missing_source_version", "version_unavailable",
        "manifest_corrupt", "invalid_source", "source_unreadable",
    },
    "rigging": {
        "terminal_multi_armature", "missing_skeleton", "missing_rig", "unweighted_vertices",
        "invalid_skin", "candidate_pending", "estimated_unconfirmed", "missing_rest_record",
        "invalid_rest_record", "rest_record_mismatch", "template_unavailable", "template_incompatible",
        "rig_template_unmatched", "rig_template_ambiguous", "bone_not_found", "invalid_bone_edit",
        "invalid_weight_edit", "humanoid_requires_rig", "static_asset_requires_static_export",
    },
    "equipment": {
        "missing_equipment", "unknown_equipment", "slot_incompatible", "unknown_socket",
        "grip_uncalibrated", "action_equipment_missing", "no_equipment_selected", "invalid_equipment",
    },
    "animation": {
        "no_actions_selected", "unknown_action", "action_template_mismatch", "missing_tracks",
        "invalid_action_tracks", "action_track_mismatch", "missing_joint", "invalid_action_policy",
        "invalid_action_selection",
    },
    "inspect": {"invalid_mesh_repair", "asset_kind_incompatible"},
    "settings": {"tool_unavailable"},
    "batch_retry": {"interrupted", "execution_failed", "cancelled"},
    "version_refresh": {"source_version_superseded"},
}


def _default_recovery(code: str) -> dict[str, str] | None:
    for group, codes in _RECOVERY_GROUPS.items():
        if code in codes:
            return dict(_RECOVERY_TARGETS[group])
    return None


def precondition_result(
    *,
    ok: bool = True,
    code: str = "ready",
    message: str = "",
    recovery: dict[str, Any] | None = None,
    details: Any = None,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "ok": bool(ok),
        "code": str(code),
        "message": str(message),
        "recovery": dict(recovery) if isinstance(recovery, dict) else (_default_recovery(str(code)) if not ok else None),
    }
    if details is not None:
        result["details"] = details
    return result


def _precondition_blocked(
    code: str,
    message: str,
    *,
    recovery: dict[str, Any] | None = None,
    details: Any = None,
) -> dict[str, Any]:
    return precondition_result(ok=False, code=code, message=message, recovery=recovery, details=details)


def _precondition_ok(details: Any = None) -> dict[str, Any]:
    return precondition_result(ok=True, code="ready", details=details)


class BatchError(Exception):
    def __init__(self, message: str, *, code: str = "batch_error", status: int = 409, details: Any = None):
        super().__init__(message)
        self.code = code
        self.status = status
        self.details = details


def _canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def normalize_options(raw: dict[str, Any] | None) -> dict[str, Any]:
    raw = dict(raw or {})
    raw_steps = raw.get("steps") if isinstance(raw.get("steps"), dict) else {}
    # Steps are independent opt-ins: a missing flag means disabled, never a
    # silent default that could rig or rewrite an asset unexpectedly.
    steps = {key: bool(raw_steps.get(key, False)) for key in STEP_KEYS}
    required = raw.get("required_equipment_slots")
    if required is None:
        required = list(BUILTIN_SLOTS)
    if not isinstance(required, list) or not all(isinstance(s, str) for s in required):
        raise BatchError("required_equipment_slots 必须是挂点列表", code="invalid_options", status=400)
    equipment_defaults = raw.get("equipment_defaults")
    if equipment_defaults is None:
        equipment_defaults = {}
    if not isinstance(equipment_defaults, dict):
        raise BatchError("equipment_defaults 必须是对象", code="invalid_options", status=400)
    actions = raw.get("actions")
    if actions is None:
        actions = []
    if not isinstance(actions, list) or not all(isinstance(a, str) for a in actions):
        raise BatchError("actions 必须是动作 ID 列表", code="invalid_options", status=400)
    policy = str(raw.get("action_policy") or "only_missing")
    if policy not in {"only_missing", "keep", "replace"}:
        raise BatchError("action_policy 仅支持 only_missing、keep、replace", code="invalid_options", status=400)
    template_id = str(raw.get("rig_template_id") or "standard_humanoid_18")
    unit_templates_raw = raw.get("unit_templates") or []
    if not isinstance(unit_templates_raw, list):
        raise BatchError("unit_templates 必须是列表", code="invalid_options", status=400)
    unit_templates: list[dict[str, Any]] = []
    for entry in unit_templates_raw:
        if not isinstance(entry, dict) or not entry.get("rig_template_id"):
            raise BatchError("unit_templates 每项需要 rig_template_id", code="invalid_options", status=400)
        unit_templates.append({
            "civilization": str(entry.get("civilization") or ""),
            "unit_type": str(entry.get("unit_type") or "*"),
            "rig_template_id": str(entry["rig_template_id"]),
            "confirmed": bool(entry.get("confirmed", True)),
            "equipment_defaults": dict(entry.get("equipment_defaults") or {}),
            "actions": list(entry.get("actions") or []) if entry.get("actions") is not None else None,
        })
    return {
        "steps": steps,
        "rig_template_id": template_id,
        "common_template_confirmed": bool(raw.get("common_template_confirmed", True)),
        "unit_templates": unit_templates,
        "keep_valid_rigs": bool(raw.get("keep_valid_rigs", True)),
        "actions": list(dict.fromkeys(actions)),
        "action_policy": policy,
        "allow_replace_manual": bool(raw.get("allow_replace_manual", False)),
        "required_equipment_slots": list(dict.fromkeys(required)),
        "equipment_defaults": equipment_defaults,
        "skip_blocked": bool(raw.get("skip_blocked", True)),
    }


def _resources(settings: Settings) -> dict[str, dict[str, Any]]:
    data = load_templates(settings.templates_path)
    return {
        "data": data,
        "rigs": {str(x.get("id")): x for x in data.get("rig_templates", [])},
        "actions": {str(x.get("id")): x for x in data.get("actions", [])},
        "equipment": {str(x.get("id")): x for x in data.get("equipment", [])},
        "sockets": {str(x.get("slot")): x for x in data.get("sockets", [])},
    }


def default_rig_template_id(resources: dict[str, dict[str, Any]], kind: str) -> str:
    """Choose a compatible declared rig template for an asset category."""
    normalized = str(kind or "").lower()
    preferred = {
        "humanoid": "standard_humanoid_18",
        "unit": "standard_humanoid_18",
        "character": "standard_humanoid_18",
        "mount": "standard_quadruped_14",
        "vehicle": "vehicle_chassis_4",
        "chariot": "vehicle_chassis_4",
    }
    candidate = preferred.get(normalized)
    if candidate and candidate in resources["rigs"]:
        return candidate
    compatible = resources["data"].get("compatible_kinds") or {}
    for template_id, kinds in compatible.items():
        if template_id in resources["rigs"] and normalized in (kinds or []):
            return str(template_id)
    return "standard_humanoid_18"


def _read_manifest(settings: Settings, asset_id: str, version_name: str | None) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Read and verify a frozen version manifest/report.

    Corruption or hash mismatch is returned as an explicit error instead of
    being downgraded to an empty manifest that could accidentally schedule an
    auto-bind over a damaged version.
    """
    if not version_name:
        return None, None
    version = db.get_version(settings, asset_id, version_name)
    if not version:
        return None, None
    payload: dict[str, Any] = {
        "manifest": {},
        "inspection": {},
        "error_code": None,
        "error_message": None,
        "manifest_path": version.get("manifest_path"),
    }
    glb_path_raw = version.get("glb_path")
    glb_path = Path(str(glb_path_raw)) if glb_path_raw else None
    if not glb_path or not glb_path.is_file():
        payload["error_code"] = "manifest_corrupt"
        payload["error_message"] = "版本 GLB 文件缺失，无法验证清单哈希"
        return version, payload
    actual_glb_sha = hashlib.sha256(glb_path.read_bytes()).hexdigest()
    recorded_artifact = version.get("artifact_sha256")
    if recorded_artifact and str(recorded_artifact) != actual_glb_sha:
        payload["error_code"] = "manifest_corrupt"
        payload["error_message"] = "版本 GLB 内容哈希与登记值不一致"
        return version, payload
    if version.get("operation") == "import" and version.get("source_sha256"):
        if str(version.get("source_sha256")) != actual_glb_sha:
            payload["error_code"] = "manifest_corrupt"
            payload["error_message"] = "导入源版本哈希与 GLB 内容不一致"
            return version, payload

    manifest_path_raw = version.get("manifest_path")
    manifest: dict[str, Any] | None = None
    if manifest_path_raw:
        manifest_path = Path(str(manifest_path_raw))
        if not manifest_path.is_file():
            payload["error_code"] = "manifest_corrupt"
            payload["error_message"] = "版本 manifest 文件缺失"
            return version, payload
        try:
            raw = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            payload["error_code"] = "manifest_corrupt"
            payload["error_message"] = f"版本 manifest 解析失败: {exc}"
            return version, payload
        if not isinstance(raw, dict):
            payload["error_code"] = "manifest_corrupt"
            payload["error_message"] = "版本 manifest 不是 JSON 对象"
            return version, payload
        manifest_glb = raw.get("glb") if isinstance(raw.get("glb"), dict) else {}
        declared_sha = str(manifest_glb.get("sha256") or "")
        if not declared_sha or declared_sha != actual_glb_sha:
            payload["error_code"] = "manifest_corrupt"
            payload["error_message"] = "manifest 声明的 GLB 哈希与文件不一致"
            return version, payload
        if raw.get("schema_version") != 1:
            payload["error_code"] = "manifest_corrupt"
            payload["error_message"] = "manifest schema_version 缺失或不受支持"
            return version, payload
        derived = version.get("operation") != "import"
        if derived:
            if raw.get("version") != version.get("version"):
                payload["error_code"] = "manifest_corrupt"
                payload["error_message"] = "manifest 缺少或不匹配 version 字段"
                return version, payload
            if raw.get("asset_id") != asset_id:
                payload["error_code"] = "manifest_corrupt"
                payload["error_message"] = "manifest 缺少或不匹配 asset_id 字段"
                return version, payload
            if raw.get("operation") != version.get("operation"):
                payload["error_code"] = "manifest_corrupt"
                payload["error_message"] = "manifest 缺少或不匹配 operation 字段"
                return version, payload
        else:
            if raw.get("version") not in {None, version.get("version")}:
                payload["error_code"] = "manifest_corrupt"
                payload["error_message"] = "manifest 版本号与数据库版本不一致"
                return version, payload
            if raw.get("asset_id") not in {None, asset_id}:
                payload["error_code"] = "manifest_corrupt"
                payload["error_message"] = "manifest asset_id 与目标资产不一致"
                return version, payload
            if raw.get("operation") not in {None, version.get("operation")}:
                payload["error_code"] = "manifest_corrupt"
                payload["error_message"] = "manifest operation 与数据库版本不一致"
                return version, payload
        manifest_glb_path = str(manifest_glb.get("path") or "")
        if manifest_glb_path:
            expected_glb = (glb_path.parent / manifest_glb_path).resolve()
            if expected_glb != glb_path.resolve():
                payload["error_code"] = "manifest_corrupt"
                payload["error_message"] = "manifest 声明的 GLB 路径与版本登记不一致"
                return version, payload
        manifest_files = raw.get("files")
        if not isinstance(manifest_files, list):
            payload["error_code"] = "manifest_corrupt"
            payload["error_message"] = "manifest files 清单缺失"
            return version, payload
        declared_by_path: dict[str, dict[str, Any]] = {}
        for entry in manifest_files:
            if not isinstance(entry, dict):
                payload["error_code"] = "manifest_corrupt"
                payload["error_message"] = "manifest files 清单包含非法项"
                return version, payload
            rel_path = str(entry.get("path") or "")
            rel = Path(rel_path)
            if not rel_path or rel.is_absolute() or ".." in rel.parts:
                payload["error_code"] = "manifest_corrupt"
                payload["error_message"] = "manifest 文件引用路径非法"
                return version, payload
            declared_bytes = entry.get("bytes")
            if not isinstance(declared_bytes, int) or isinstance(declared_bytes, bool) or declared_bytes < 0:
                payload["error_code"] = "manifest_corrupt"
                payload["error_message"] = f"manifest 文件 bytes 类型非法: {rel_path}"
                return version, payload
            target = (glb_path.parent / rel).resolve()
            if glb_path.parent not in target.parents or not target.is_file():
                payload["error_code"] = "manifest_corrupt"
                payload["error_message"] = f"manifest 引用的文件缺失: {rel_path}"
                return version, payload
            declared_file_sha = str(entry.get("sha256") or "")
            actual_file_sha = hashlib.sha256(target.read_bytes()).hexdigest()
            if not declared_file_sha or declared_file_sha != actual_file_sha:
                payload["error_code"] = "manifest_corrupt"
                payload["error_message"] = f"manifest 引用文件哈希不一致: {rel_path}"
                return version, payload
            if declared_bytes != target.stat().st_size:
                payload["error_code"] = "manifest_corrupt"
                payload["error_message"] = f"manifest 引用文件大小不一致: {rel_path}"
                return version, payload
            if rel_path in declared_by_path:
                payload["error_code"] = "manifest_corrupt"
                payload["error_message"] = f"manifest 文件引用重复: {rel_path}"
                return version, payload
            declared_by_path[rel_path] = entry
        assembly_raw = raw.get("assembly")
        if isinstance(assembly_raw, dict):
            assembly_items = assembly_raw.get("items")
            if assembly_items is not None and not isinstance(assembly_items, list):
                payload["error_code"] = "manifest_corrupt"
                payload["error_message"] = "manifest assembly.items 必须是数组"
                return version, payload
            for item_index, item in enumerate(assembly_items or []):
                if not isinstance(item, dict):
                    payload["error_code"] = "manifest_corrupt"
                    payload["error_message"] = f"manifest assembly.items[{item_index}] 必须是对象"
                    return version, payload
                dep_rel = str(item.get("source_glb_relpath") or "")
                dep_sha = str(item.get("source_glb_sha256") or "")
                if dep_sha and not dep_rel:
                    payload["error_code"] = "manifest_corrupt"
                    payload["error_message"] = f"manifest assembly.items[{item_index}] 外置依赖缺少可重定位路径"
                    return version, payload
                if dep_rel:
                    dep_path = Path(dep_rel)
                    if dep_path.is_absolute() or ".." in dep_path.parts or dep_rel not in declared_by_path:
                        payload["error_code"] = "manifest_corrupt"
                        payload["error_message"] = f"manifest assembly.items[{item_index}] 依赖未登记在 files: {dep_rel}"
                        return version, payload
                    if dep_sha and str(declared_by_path[dep_rel].get("sha256") or "") != dep_sha:
                        payload["error_code"] = "manifest_corrupt"
                        payload["error_message"] = f"manifest assembly.items[{item_index}] 依赖哈希与 files 不一致: {dep_rel}"
                        return version, payload
        manifest = raw

    inspection = manifest.get("inspection") if isinstance(manifest, dict) else None
    if manifest is not None and version.get("operation") != "import":
        if not isinstance(inspection, dict):
            payload["error_code"] = "manifest_corrupt"
            payload["error_message"] = "派生版本 manifest 缺少 inspection 语义字段"
            return version, payload
        if not isinstance(inspection.get("checks"), list) or not isinstance(inspection.get("summary"), dict):
            payload["error_code"] = "manifest_corrupt"
            payload["error_message"] = "派生版本 manifest 的 inspection 缺少 checks/summary"
            return version, payload
        if not isinstance(inspection.get("rig"), dict):
            payload["error_code"] = "manifest_corrupt"
            payload["error_message"] = "派生版本 manifest 的 inspection 缺少 rig 字段"
            return version, payload
        if inspection.get("ok") is not True:
            payload["error_code"] = "manifest_corrupt"
            payload["error_message"] = "派生版本 manifest 的 inspection.ok 不是通过状态"
            return version, payload
        operation = str(version.get("operation") or "")
        if operation in {"rig", "equip", "actions", "action", "weight_edit"}:
            rig_payload = manifest.get("rig")
            if not isinstance(rig_payload, dict):
                payload["error_code"] = "manifest_corrupt"
                payload["error_message"] = f"派生版本 manifest 缺少 rig 语义字段: {operation}"
                return version, payload
            rig_bones = rig_payload.get("bones")
            if not isinstance(rig_bones, int) or isinstance(rig_bones, bool) or rig_bones <= 0:
                payload["error_code"] = "manifest_corrupt"
                payload["error_message"] = f"派生版本 manifest 的 rig.bones 语义非法: {operation}"
                return version, payload
        if operation == "static_export" and manifest.get("rig_skipped") is not True and not isinstance(manifest.get("rig"), dict):
            payload["error_code"] = "manifest_corrupt"
            payload["error_message"] = "静态导出 manifest 缺少 rig_skipped/rig 语义字段"
            return version, payload
        payload["manifest"] = manifest
        payload["inspection"] = inspection
        return version, payload
    if not isinstance(inspection, dict):
        report_path_raw = version.get("report_path")
        report_path = Path(str(report_path_raw)) if report_path_raw else None
        if not report_path or not report_path.is_file():
            payload["error_code"] = "manifest_corrupt"
            payload["error_message"] = "版本检查报告缺失"
            return version, payload
        try:
            report_raw = json.loads(report_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            payload["error_code"] = "manifest_corrupt"
            payload["error_message"] = f"版本检查报告解析失败: {exc}"
            return version, payload
        if not isinstance(report_raw, dict):
            payload["error_code"] = "manifest_corrupt"
            payload["error_message"] = "版本检查报告不是 JSON 对象"
            return version, payload
        if version.get("operation") == "import" and report_raw.get("sha256") not in {None, actual_glb_sha}:
            payload["error_code"] = "manifest_corrupt"
            payload["error_message"] = "检查报告的 GLB 哈希与源文件不一致"
            return version, payload
        if manifest is None and "checks" not in report_raw:
            payload["error_code"] = "manifest_corrupt"
            payload["error_message"] = "版本检查报告缺少结构字段"
            return version, payload
        if "checks" not in report_raw or "summary" not in report_raw:
            payload["error_code"] = "manifest_corrupt"
            payload["error_message"] = "版本检查报告缺少 checks/summary"
            return version, payload
        inspection = report_raw
    payload["manifest"] = manifest or {}
    payload["inspection"] = inspection if isinstance(inspection, dict) else {}
    return version, payload


def resolve_source_version_name(
    settings: Settings,
    asset: dict[str, Any],
    operation: str,
    params: dict[str, Any] | None = None,
) -> str:
    """Resolve the same frozen source version the executor would use."""
    raw = dict(params or {})
    explicit = str(raw.get("source_version") or "").strip()
    if explicit:
        return explicit
    latest = str(asset.get("latest_version") or "").strip()
    if operation in {"equip", "action", "actions", "weight_edit", "bone_edit"} and latest:
        return latest
    source = db.source_version(settings, str(asset.get("id") or "")) or {}
    return str(source.get("version") or "")


def _source_version_context(
    settings: Settings,
    asset_id: str,
    version_name: str | None,
) -> dict[str, Any]:
    asset = db.get_asset(settings, asset_id)
    if not asset:
        return {"result": _precondition_blocked("asset_not_found", "资产不存在，请返回资产库重新选择")}
    if not version_name:
        return {"result": _precondition_blocked("missing_source", "资产没有可用源版本，请先在资产库导入模型")}
    version, payload = _read_manifest(settings, asset_id, version_name)
    if not version:
        return {"result": _precondition_blocked("missing_source_version", f"找不到源版本 {version_name}，请重新选择可用版本")}
    if not payload or payload.get("error_code"):
        message = str((payload or {}).get("error_message") or "源版本清单损坏或引用缺失，请返回资产库重新检查")
        return {"result": _precondition_blocked("manifest_corrupt", message)}
    glb_path = Path(str(version.get("glb_path") or ""))
    if not str(version.get("glb_path") or "").strip() or not glb_path.is_file():
        return {"result": _precondition_blocked("manifest_corrupt", "版本 GLB 文件缺失，无法验证源产物")}
    return {
        "asset": asset,
        "version": version,
        "payload": payload,
        "glb_path": glb_path,
    }


def _inspect_actual_glb(glb_path: Path) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    try:
        report = inspect_glb(glb_path)
    except Exception as exc:  # noqa: BLE001
        return None, _precondition_blocked("source_unreadable", f"无法读取源 GLB：{exc}")
    if not isinstance(report, dict) or not report.get("ok"):
        detail = "；".join(str(item) for item in ((report or {}).get("errors") or [])[:6]) if isinstance(report, dict) else ""
        return report if isinstance(report, dict) else None, _precondition_blocked(
            "invalid_source",
            "源模型检查未通过" + (f"：{detail}" if detail else ""),
        )
    return report, None


def _rig_template_id(manifest: dict[str, Any], inspection: dict[str, Any], fallback: str | None = None) -> str:
    rig_payload = manifest.get("rig") if isinstance(manifest.get("rig"), dict) else {}
    value = str(rig_payload.get("template_id") or "").strip()
    if value:
        return value
    rig_info = inspection.get("rig") if isinstance(inspection.get("rig"), dict) else {}
    value = str(rig_info.get("template_id") or "").strip()
    if value:
        return value
    return str(fallback or "standard_humanoid_18")


def _rest_precondition(
    version: dict[str, Any],
    rig: dict[str, Any],
    manifest: dict[str, Any],
    *,
    operation: str,
    allow_preview_candidate: bool = False,
) -> dict[str, Any]:
    """Validate manifest and embedded ``was_bone_rest`` as one contract."""
    metadata = rig.get("rest_metadata") if isinstance(rig.get("rest_metadata"), dict) else None
    actual_status = str(metadata.get("status") or "") if metadata is not None else ""
    actual_record = metadata.get("record") if metadata is not None and isinstance(metadata.get("record"), dict) else None
    state = str(version.get("state") or "")
    if actual_status == "invalid":
        errors = str((metadata or {}).get("errors") or "was_bone_rest 校验失败")[:600]
        return _precondition_blocked("invalid_rest_record", f"源版本 was_bone_rest 无效：{errors}")
    record = manifest.get("rest_record")
    if isinstance(record, dict):
        errors = validate_rest_record(record)
        if errors:
            return _precondition_blocked(
                "invalid_rest_record",
                "was_bone_rest 静止骨架记录无效，请重新检查绑定：" + "；".join(errors[:6]),
            )
        digest = record_sha256(record)
        declared_hash = str(manifest.get("rest_record_sha256") or "")
        if not declared_hash or declared_hash != digest:
            return _precondition_blocked("rest_record_mismatch", "was_bone_rest 哈希与版本清单不符，请重新检查绑定")
        declared_estimated = manifest.get("rest_estimated")
        estimated = bool(record.get("estimated"))
        if declared_estimated is not None and bool(declared_estimated) != estimated:
            return _precondition_blocked("rest_record_mismatch", "rest_estimated 与 was_bone_rest 不一致，请重新检查绑定")
        if actual_status == "missing":
            return _precondition_blocked("missing_rest_record", "源 GLB 缺少 was_bone_rest，请回到骨骼蒙皮页复用并确认骨架")
        if actual_status == "valid_v2":
            if not isinstance(actual_record, dict) or record_sha256(actual_record) != digest:
                return _precondition_blocked("rest_record_mismatch", "GLB 内嵌 was_bone_rest 与版本清单不一致，请重新检查绑定")
        elif actual_status in {"", "not_applicable"}:
            # The manifest and GLB must carry the same versioned record. A
            # manifest-only record is an unverifiable claim and cannot be used
            # to release a derived version.
            return _precondition_blocked("missing_rest_record", "源 GLB 缺少 was_bone_rest 内嵌记录，请回到骨骼蒙皮页重新检查绑定")
        else:
            return _precondition_blocked("invalid_rest_record", "源 GLB 的 was_bone_rest 状态无效，请重新检查绑定")
        if (
            estimated
            and operation != "rig"
            and str(manifest.get("rest_confirmation_status") or "") != "confirmed"
        ):
            return _precondition_blocked("estimated_unconfirmed", "这是自动估算的骨架，请检查并确认后再继续")
        return _precondition_ok()

    # An imported raw GLB is allowed into the two explicit recovery paths that
    # create a candidate rest record (rig reuse/inference and bone_edit). All
    # downstream writers require the manifest and embedded record to agree.
    imported_legacy = str(version.get("operation") or "") == "import" and state == "imported"
    if imported_legacy and operation in {"rig", "bone_edit"}:
        if actual_status == "valid_v2":
            if not isinstance(actual_record, dict):
                return _precondition_blocked("invalid_rest_record", "源 GLB 的 was_bone_rest 记录无法解析，请重新检查绑定")
            errors = validate_rest_record(actual_record)
            if errors:
                return _precondition_blocked(
                    "invalid_rest_record",
                    "源 GLB 的 was_bone_rest 无效：" + "；".join(errors[:6]),
                )
            if bool(actual_record.get("estimated")) and operation != "rig":
                return _precondition_blocked("estimated_unconfirmed", "这是自动估算的骨架，请检查并确认后再继续")
            return _precondition_ok()
        if actual_status in {"", "missing", "not_applicable"}:
            return _precondition_ok()
    if actual_status == "valid_v2":
        return _precondition_blocked("missing_rest_record", "版本清单缺少 was_bone_rest 静止骨架记录，请先在骨骼蒙皮页复用并确认骨架")
    return _precondition_blocked("missing_rest_record", "源版本缺少 was_bone_rest v2 权威记录，请先在骨骼蒙皮页复用并确认骨架")


def _binding_precondition(
    version: dict[str, Any],
    rig: dict[str, Any],
    manifest: dict[str, Any],
    *,
    operation: str,
    allow_legacy_import: bool = False,
    allow_preview_candidate: bool = False,
) -> dict[str, Any]:
    state = str(version.get("state") or "")
    candidate = state == "candidate" or str(manifest.get("publication_state") or "") == "candidate"
    if candidate and not allow_preview_candidate:
        return _precondition_blocked("candidate_pending", "这是待人工确认的候选版本，请先确认后再继续")
    if state and state not in {"published", "imported"} and not (allow_preview_candidate and state == "candidate"):
        return _precondition_blocked("version_unavailable", "源版本尚未发布或正在处理中，请等待完成后再继续")
    if rig.get("terminal_multi_skin_assembly"):
        return _precondition_blocked(
            "terminal_multi_armature",
            "终态多骨架组合只能预览或导出，请先修改单个角色再重新合成",
        )
    if not rig.get("has_skin"):
        if operation == "rig":
            return _precondition_ok()
        return _precondition_blocked("missing_skeleton", "源版本没有骨架和蒙皮，请先在骨骼蒙皮页完成绑定")
    if int(rig.get("unweighted_vertices") or 0) > 0:
        return _precondition_blocked("unweighted_vertices", "模型存在未绑定顶点，请先在骨骼蒙皮页修正权重")
    invalid_weights = sum(
        int(rig.get(key) or 0)
        for key in ("invalid_weight_components", "invalid_weight_rows", "invalid_joint_references", "duplicate_joint_references")
    )
    if invalid_weights > 0:
        return _precondition_blocked("invalid_skin", "模型蒙皮权重非法，请先在骨骼蒙皮页修正权重")
    return _rest_precondition(
        version,
        rig,
        manifest,
        operation=operation,
        allow_preview_candidate=allow_preview_candidate,
    )


def action_precondition(
    definition: dict[str, Any] | None,
    rig: dict[str, Any] | None,
    equipment: dict[str, Any] | None,
    *,
    rig_template_id: str | None = None,
) -> dict[str, Any]:
    """Validate one action definition against the source rig and equipment."""
    if not isinstance(definition, dict):
        return _precondition_blocked("unknown_action", "动作资源不存在，请重新选择动作")
    label = str(definition.get("name") or definition.get("id") or "动作")
    tracks = definition.get("tracks")
    if not isinstance(tracks, list) or not tracks:
        return _precondition_blocked("missing_tracks", f"{label} 没有可写入的动作轨道，请在动作模板中补齐")
    for index, track in enumerate(tracks):
        if not isinstance(track, dict):
            return _precondition_blocked("invalid_action_tracks", f"{label} 第 {index + 1} 条动作轨道格式非法")
        bone = str(track.get("bone") or "").strip()
        frames = track.get("frames")
        rotations = track.get("rotation_euler_deg")
        if not bone:
            return _precondition_blocked("invalid_action_tracks", f"{label} 第 {index + 1} 条轨道缺少骨骼名")
        if not isinstance(frames, list) or not frames or not isinstance(rotations, list) or len(frames) != len(rotations):
            return _precondition_blocked("invalid_action_tracks", f"{label} 的 {bone} 轨道帧与旋转数据不匹配")
        for frame, rotation in zip(frames, rotations):
            if isinstance(frame, bool) or not isinstance(frame, (int, float)) or not math.isfinite(float(frame)):
                return _precondition_blocked("invalid_action_tracks", f"{label} 的 {bone} 轨道帧非法")
            if not isinstance(rotation, (list, tuple)) or len(rotation) != 3:
                return _precondition_blocked("invalid_action_tracks", f"{label} 的 {bone} 轨道角度必须为 3 分量")
            if any(
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(float(value))
                for value in rotation
            ):
                return _precondition_blocked("invalid_action_tracks", f"{label} 的 {bone} 轨道包含非法角度")
    allowed_templates = definition.get("rig_templates") or []
    if rig_template_id and allowed_templates and rig_template_id not in allowed_templates:
        return _precondition_blocked(
            "action_template_mismatch",
            f"{label} 需要动作骨架 {allowed_templates[0]}，当前为 {rig_template_id}",
        )
    rig = rig if isinstance(rig, dict) else {}
    if rig.get("has_skin"):
        names = {str(name) for name in (rig.get("joint_names") or [])}
        missing = [str(track.get("bone")) for track in tracks if str(track.get("bone")) not in names]
        if missing:
            return _precondition_blocked("missing_joint", f"{label} 找不到对应骨骼 {missing[0]}，请先核对骨架映射")
    equipment = equipment if isinstance(equipment, dict) else {}
    for slot in definition.get("requires_equipment_slots") or []:
        item = equipment.get(slot)
        if not isinstance(item, dict):
            side = {"hand.R": "右手", "hand.L": "左手"}.get(slot, slot)
            return _precondition_blocked("action_equipment_missing", f"{label} 需要先在装备挂点中装好{side}装备")
    return _precondition_ok()


def normalize_bone_edit_params(params: dict[str, Any] | None) -> dict[str, Any]:
    raw = dict(params or {})
    for flag in ("display_only", "visual_only", "only_display"):
        if bool(raw.get(flag)):
            raise RuntimeError("仅显示骨骼长度不会写回资产；请进入骨骼编辑并生成候选版本")
    coordinate_space = str(raw.get("coordinate_space") or "gltf_yup_world").strip()
    if coordinate_space != "gltf_yup_world":
        raise RuntimeError("骨骼编辑坐标必须为 gltf_yup_world")
    raw_edits = raw.get("edits")
    if not isinstance(raw_edits, list) or not raw_edits:
        raise RuntimeError("骨骼编辑至少需要一处骨骼坐标修改")
    if len(raw_edits) > 256:
        raise RuntimeError("单次骨骼编辑最多 256 个条目，请拆分批次")
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, item in enumerate(raw_edits):
        if not isinstance(item, dict):
            raise RuntimeError(f"第 {index + 1} 个骨骼编辑条目格式非法")
        bone = str(item.get("bone") or "").strip()
        if not bone or len(bone) > 128:
            raise RuntimeError(f"第 {index + 1} 个编辑目标骨骼非法")
        if bone in seen:
            raise RuntimeError(f"编辑目标骨骼重复: {bone}")
        seen.add(bone)
        entry: dict[str, Any] = {"bone": bone}
        for part in ("head", "tail"):
            value = item.get(part)
            if value is None:
                continue
            if not isinstance(value, (list, tuple)) or len(value) != 3:
                raise RuntimeError(f"{bone}.{part} 坐标必须为 3 分量")
            try:
                coords = [float(component) for component in value]
            except (TypeError, ValueError) as exc:
                raise RuntimeError(f"{bone}.{part} 坐标包含非数字参数") from exc
            if any(isinstance(component, bool) for component in value) or any(not math.isfinite(coord) for coord in coords):
                raise RuntimeError(f"{bone}.{part} 坐标包含非有限数值")
            entry[part] = [round(coord, 6) for coord in coords]
        if "head" not in entry and "tail" not in entry:
            raise RuntimeError(f"{bone} 缺少 head/tail 坐标")
        normalized.append(entry)
    normalized.sort(key=lambda item: item["bone"])
    weight_policy = str(raw.get("weight_policy") or "preserve").strip()
    if weight_policy not in {"preserve", "local", "full"}:
        raise RuntimeError("weight_policy 必须为 preserve / local / full")
    raw_locked = raw.get("locked_regions") or []
    if not isinstance(raw_locked, list) or len(raw_locked) > 64:
        raise RuntimeError("locked_regions 必须是最多 64 项的数组")
    locked_regions: list[dict[str, Any]] = []
    for index, item in enumerate(raw_locked):
        if not isinstance(item, dict):
            raise RuntimeError(f"locked_regions[{index}] 必须为对象")
        value = item.get("center")
        if not isinstance(value, (list, tuple)) or len(value) != 3:
            raise RuntimeError(f"locked_regions[{index}].center 必须为 3 分量坐标")
        try:
            center = [float(component) for component in value]
        except (TypeError, ValueError) as exc:
            raise RuntimeError(f"locked_regions[{index}].center 包含非数字参数") from exc
        if any(isinstance(component, bool) for component in value) or any(not math.isfinite(component) for component in center):
            raise RuntimeError(f"locked_regions[{index}].center 包含非有限数值")
        try:
            radius = float(item.get("radius"))
        except (TypeError, ValueError) as exc:
            raise RuntimeError(f"locked_regions[{index}].radius 必须为数字") from exc
        if not math.isfinite(radius) or radius <= 0.0 or radius > 10.0:
            raise RuntimeError(f"locked_regions[{index}].radius 必须为 0–10 m 的有限正数")
        label = str(item.get("label") or "").strip()
        if len(label) > 120:
            raise RuntimeError(f"locked_regions[{index}].label 过长")
        locked_regions.append({
            "center": [round(component, 6) for component in center],
            "radius": round(radius, 6),
            "label": label,
        })
    locked_regions.sort(key=lambda item: (item["center"], item["radius"], item["label"]))
    return {
        "coordinate_space": coordinate_space,
        "edits": normalized,
        "weight_policy": weight_policy,
        "locked_regions": locked_regions,
        "max_influences": 4,
    }


def normalize_weight_strokes(raw_strokes: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_strokes, list) or not raw_strokes:
        raise RuntimeError("权重修正至少需要一笔笔刷记录")
    if len(raw_strokes) > 500:
        raise RuntimeError("单次权重修正最多 500 笔，请先撤销或拆分批次")
    normalized: list[dict[str, Any]] = []
    for index, raw in enumerate(raw_strokes):
        if not isinstance(raw, dict):
            raise RuntimeError(f"第 {index + 1} 笔格式非法")
        bone = str(raw.get("bone") or "").strip()
        if not bone or len(bone) > 96:
            raise RuntimeError(f"第 {index + 1} 笔目标骨骼非法")
        center_raw = raw.get("center")
        if not isinstance(center_raw, list) or len(center_raw) != 3:
            raise RuntimeError(f"第 {index + 1} 笔中心坐标必须为 3 分量")
        try:
            center = [float(v) for v in center_raw]
            radius = float(raw.get("radius") or 0.0)
            strength = float(raw.get("strength") or 0.0)
        except (TypeError, ValueError) as exc:
            raise RuntimeError(f"第 {index + 1} 笔包含非数字参数") from exc
        if any(not math.isfinite(v) for v in [*center, radius, strength]):
            raise RuntimeError(f"第 {index + 1} 笔包含非有限数值")
        if radius <= 0.005 or radius > 10.0:
            raise RuntimeError(f"第 {index + 1} 笔半径必须在 0.005–10 m 之间")
        if strength < 0.01 or strength > 1.0:
            raise RuntimeError(f"第 {index + 1} 笔强度必须在 0.01–1.0 之间")
        mode = str(raw.get("mode") or "add").lower()
        if mode not in {"add", "subtract", "smooth"}:
            raise RuntimeError(f"第 {index + 1} 笔模式必须为 add/subtract/smooth")
        mesh = str(raw.get("mesh") or "").strip()
        if len(mesh) > 200:
            raise RuntimeError(f"第 {index + 1} 笔网格名称过长")
        normalized.append({
            "bone": bone,
            "center": center,
            "radius": radius,
            "strength": strength,
            "mode": mode,
            "mesh": mesh,
        })
    return normalized


def resolve_equipment_items(
    settings: Settings,
    params: dict[str, Any],
    *,
    allow_empty: bool = False,
    source_version: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Resolve and validate equipment selections for both API preflight and execution."""
    templates = load_templates(settings.templates_path)
    equip_map = {str(x.get("id")): x for x in templates.get("equipment", [])}
    socket_map = {str(x.get("slot")): x for x in templates.get("sockets", [])}
    raw_items = params.get("items")
    if raw_items is None:
        raw_equipment = params.get("equipment") or {}
        raw_items = []
        if isinstance(raw_equipment, dict):
            for slot, ref in raw_equipment.items():
                if ref is None:
                    continue
                if isinstance(ref, str):
                    raw_items.append({"slot": slot, "equipment_id": ref})
                elif isinstance(ref, dict):
                    item = dict(ref)
                    item.setdefault("slot", slot)
                    raw_items.append(item)
    if not isinstance(raw_items, list):
        raise RuntimeError("装备项列表格式非法")
    if not raw_items and not allow_empty:
        raise RuntimeError("装备任务没有任何装配项")
    normalized: list[dict[str, Any]] = []
    seen_slots: set[str] = set()
    source_manifest_dir: Path | None = None
    if source_version and source_version.get("manifest_path"):
        manifest_file = Path(str(source_version["manifest_path"])).resolve()
        if manifest_file.is_file():
            source_manifest_dir = manifest_file.parent
    for raw in raw_items:
        if not isinstance(raw, dict):
            raise RuntimeError("装备项格式非法")
        slot = str(raw.get("slot") or "")
        equip_id = str(raw.get("equipment_id") or raw.get("id") or "")
        if not slot or not equip_id:
            raise RuntimeError("装备项缺少 slot 或 equipment_id")
        if slot in seen_slots:
            raise RuntimeError(f"同一挂点不能重复装配: {slot}")
        seen_slots.add(slot)
        definition = equip_map.get(equip_id)
        socket = socket_map.get(slot)
        if not definition:
            raise RuntimeError(f"未知装备资源: {equip_id}")
        if not socket:
            raise RuntimeError(f"未知挂点: {slot}")
        if slot not in (definition.get("allowed_slots") or []):
            raise RuntimeError(f"{definition.get('name', equip_id)} 不允许装配到 {slot}")
        if definition.get("equipment_type") not in (socket.get("allowed_types") or []):
            raise RuntimeError(f"挂点 {slot} 不接受装备类型 {definition.get('equipment_type')}")
        if not definition.get("grip_calibrated") or not isinstance(definition.get("grip_transform"), dict):
            raise RuntimeError(f"装备 {equip_id} 握持点未校准")
        correction = raw.get("correction") or {}
        if not isinstance(correction, dict):
            raise RuntimeError("correction 必须是对象")
        external_glb = raw.get("glb_path")
        persisted_relpath = str(raw.get("source_glb_relpath") or "").strip()
        legacy_source_glb = raw.get("source_glb") or definition.get("glb_path")
        resolved_glb = None
        source_glb_sha256 = None
        if not external_glb and persisted_relpath:
            if source_manifest_dir is None:
                raise RuntimeError(f"装备 {equip_id} 使用持久化外部依赖，但当前父版本没有可校验的 manifest")
            rel = Path(persisted_relpath)
            if rel.is_absolute() or ".." in rel.parts:
                raise RuntimeError(f"装备 {equip_id} 的外部依赖相对路径非法")
            candidate = (source_manifest_dir / rel).resolve()
            if source_manifest_dir not in candidate.parents and candidate != source_manifest_dir:
                raise RuntimeError(f"装备 {equip_id} 的外部依赖越出父版本目录")
            external_glb = str(candidate)
        elif not external_glb and legacy_source_glb:
            external_glb = legacy_source_glb
        if external_glb:
            candidate = Path(str(external_glb)).expanduser()
            if not candidate.is_absolute():
                candidate = settings.repo_root / candidate
            candidate = candidate.resolve()
            if not candidate.is_file():
                raise RuntimeError(f"装备源 GLB 不存在: {external_glb}")
            resolved_glb = str(candidate)
            source_glb_sha256 = sha256_file(candidate)
            expected_source_sha = str(raw.get("source_glb_sha256") or "")
            if expected_source_sha and expected_source_sha != source_glb_sha256:
                raise RuntimeError(
                    f"装备 {equip_id} 外部依赖哈希不匹配：期望 {expected_source_sha[:12]}，实际 {source_glb_sha256[:12]}"
                )
        dependency_fingerprint = hashlib.sha256(
            json.dumps(
                {"definition": definition, "socket": socket, "source_glb_sha256": source_glb_sha256},
                ensure_ascii=False, sort_keys=True, separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest()
        normalized.append({
            "slot": slot,
            "equipment_id": equip_id,
            "socket": socket,
            "definition": definition,
            "correction": correction,
            "source_glb": resolved_glb,
            "source_glb_sha256": source_glb_sha256,
            "source_glb_relpath": persisted_relpath or None,
            "dependency_fingerprint": dependency_fingerprint,
        })
    return sorted(normalized, key=lambda x: x["slot"])


_TOOL_RUNTIME_CACHE: dict[tuple[Any, ...], str] = {}


def _tool_runtime_error(settings: Settings, tool: str) -> str:
    from . import environment
    from .environment import effective_tool_path, require_godot_runtime, require_verified_blender_runtime

    key_name = "blender_path" if tool == "blender" else "godot_path"
    path = str(effective_tool_path(settings, key_name) or "")
    try:
        stat = Path(path).stat()
        file_fingerprint = (stat.st_mtime_ns, stat.st_size)
    except OSError:
        file_fingerprint = (0, 0)
    cache_key = (
        tool,
        path,
        file_fingerprint,
        id(environment._run_version),
        id(environment.blender_version_supported),
        id(environment._parse_blender_version),
        id(environment._godot_status),
        tuple(environment.BLENDER_VERIFIED_MATRIX),
    )
    if cache_key in _TOOL_RUNTIME_CACHE:
        return _TOOL_RUNTIME_CACHE[cache_key]

    try:
        if tool == "blender":
            require_verified_blender_runtime(settings)
        else:
            require_godot_runtime(settings)
        message = ""
    except RuntimeError as exc:
        message = str(exc)
    if len(_TOOL_RUNTIME_CACHE) > 256:
        _TOOL_RUNTIME_CACHE.clear()
    _TOOL_RUNTIME_CACHE[cache_key] = message
    return message


def _tool_precondition(settings: Settings, operation: str) -> dict[str, Any]:
    if operation not in PRECONDITION_JOB_OPERATIONS:
        return _precondition_ok()
    needs = ("godot",) if operation == "static_export" else ("blender", "godot")
    for tool in needs:
        error = _tool_runtime_error(settings, tool)
        if error:
            return _precondition_blocked("tool_unavailable", error, details={"tool": tool})
    return _precondition_ok()


def _operation_uses_tools(operation: str) -> tuple[bool, bool]:
    if operation == "static_export":
        return False, True
    if operation in PRECONDITION_JOB_OPERATIONS:
        return True, True
    return False, False


def _validate_mesh_repair_params(params: dict[str, Any]) -> str:
    fill_holes = bool(params.get("fill_holes", True))
    recalc_normals = bool(params.get("recalc_normals", False))
    decimate = bool(params.get("decimate", False))
    if not (fill_holes or recalc_normals or decimate):
        return "至少选择一种网格修复或安全减面操作"
    try:
        decimate_ratio = float(params.get("decimate_ratio", 0.5))
    except (TypeError, ValueError):
        return "减面比例必须为数字"
    if not math.isfinite(decimate_ratio) or decimate_ratio < 0.05 or decimate_ratio > 0.95:
        return "减面比例必须在 0.05–0.95 之间"
    max_hole_edges = int(params.get("max_hole_edges") or 64)
    if max_hole_edges < 3 or max_hole_edges > 512:
        return "小孔洞边界边上限必须在 3–512 之间"
    return ""


def _validate_action_params(
    settings: Settings,
    params: dict[str, Any],
    *,
    rig: dict[str, Any],
    manifest: dict[str, Any],
    validate_selection: bool,
) -> tuple[dict[str, Any] | None, list[str], str]:
    raw_actions = params.get("actions")
    if raw_actions is None and isinstance(params.get("action"), str):
        raw_actions = [params.get("action")]
    if validate_selection:
        if not isinstance(raw_actions, list) or not raw_actions or not all(isinstance(item, str) and item.strip() for item in raw_actions):
            return _precondition_blocked("no_actions_selected", "请至少选择一个动作"), [], ""
        policy = str(params.get("action_policy") or params.get("policy") or "only_missing")
        if policy not in {"only_missing", "keep", "replace"}:
            return _precondition_blocked("invalid_action_policy", "动作覆盖策略必须为 only_missing、keep 或 replace"), [], ""
    action_ids = list(dict.fromkeys(str(item) for item in (raw_actions or []))) if isinstance(raw_actions, list) else []
    definitions = _resources(settings)["actions"]
    equipment = _existing_equipment(manifest)
    template_id = _rig_template_id(manifest, rig, params.get("template_id") if isinstance(params.get("template_id"), str) else None)
    explicit_template = str(params.get("template_id") or "").strip()
    if explicit_template and explicit_template != template_id:
        return _precondition_blocked(
            "action_template_mismatch",
            f"动作骨架模板 {explicit_template} 与源骨架模板 {template_id} 不匹配",
        ), action_ids, template_id
    for action_id in action_ids:
        definition = definitions.get(action_id)
        if not definition:
            return _precondition_blocked("unknown_action", f"找不到动作资源：{action_id}"), action_ids, template_id
        result = action_precondition(definition, rig, equipment, rig_template_id=template_id)
        if not result["ok"]:
            return result, action_ids, template_id
    return None, action_ids, template_id


def _operation_precondition_decided(
    settings: Settings,
    asset: dict[str, Any],
    version: dict[str, Any],
    payload: dict[str, Any],
    operation: str,
    raw: dict[str, Any],
    resolved_version: str,
    *,
    check_tools: bool,
    validate_params: bool,
    allow_preview_candidate: bool,
    actual_report: dict[str, Any] | None = None,
    inspect_error: dict[str, Any] | None = None,
    inspect_actual: bool = True,
    precomputed_tool_result: dict[str, Any] | None = None,
) -> dict[str, Any]:
    op = "actions" if operation == "action" else str(operation)
    kind = str(asset.get("kind") or "").lower()
    manifest = payload.get("manifest") if isinstance(payload.get("manifest"), dict) else {}
    state = str(version.get("state") or "")
    glb_path = Path(str(version.get("glb_path") or ""))

    if op == "rig" and kind in STATIC_KINDS:
        result = _precondition_blocked("static_asset_requires_static_export", "静态建筑/环境资产会跳过骨骼绑定，请直接执行静态导出")
        result["version"] = resolved_version
        return result
    if op in {"equip", "actions", "bone_edit", "weight_edit"} and kind in STATIC_KINDS:
        message = (
            "静态建筑/环境资产没有蒙皮骨骼，不能执行骨骼编辑"
            if op == "bone_edit"
            else "静态建筑/环境资产没有骨骼，不能执行装配或动作步骤"
        )
        result = _precondition_blocked("asset_kind_incompatible", message)
        result["version"] = resolved_version
        return result
    if op == "static_export" and kind in HUMANOID_KINDS:
        result = _precondition_blocked("humanoid_requires_rig", "人形资产应先完成模板绑定，再使用动态 GLB 导出")
        result["version"] = resolved_version
        return result
    candidate = state == "candidate" or str(manifest.get("publication_state") or "") == "candidate"
    if candidate and not allow_preview_candidate:
        result = _precondition_blocked("candidate_pending", "这是待人工确认的候选版本，请先确认后再继续")
        result["version"] = resolved_version
        return result
    if state and state not in {"published", "imported"} and not (allow_preview_candidate and state == "candidate"):
        result = _precondition_blocked("version_unavailable", "源版本尚未发布或正在处理中，请等待完成后再继续")
        result["version"] = resolved_version
        return result

    if op in PRECONDITION_JOB_OPERATIONS:
        if inspect_actual:
            actual_report, failure = _inspect_actual_glb(glb_path)
        else:
            failure = inspect_error
        actual_report = actual_report if isinstance(actual_report, dict) else {}
        actual_rig = actual_report.get("rig") if isinstance(actual_report.get("rig"), dict) else {}
        if actual_rig.get("terminal_multi_skin_assembly"):
            result = _precondition_blocked(
                "terminal_multi_armature",
                "终态多骨架组合只能预览或导出，请先修改单个角色再重新合成",
            )
            result["version"] = resolved_version
            return result
        if failure:
            metadata = actual_rig.get("rest_metadata") if isinstance(actual_rig.get("rest_metadata"), dict) else {}
            if str(metadata.get("status") or "") == "invalid":
                errors = str(metadata.get("errors") or "was_bone_rest 校验失败")[:600]
                result = _precondition_blocked("invalid_rest_record", f"源版本 was_bone_rest 无效：{errors}")
            else:
                result = dict(failure)
            result["version"] = resolved_version
            return result
    else:
        actual_report, actual_rig = None, {}

    # Parameter shape validation runs before binding-trust checks so malformed
    # requests get the most direct error without touching Blender.
    normalized_bone_edit: dict[str, Any] | None = None
    normalized_weight_strokes: list[dict[str, Any]] | None = None
    equipment_items: list[dict[str, Any]] | None = None
    action_ids: list[str] = []
    action_template_id = ""
    if validate_params and op == "bone_edit":
        try:
            normalized_bone_edit = normalize_bone_edit_params(raw)
        except RuntimeError as exc:
            result = _precondition_blocked("invalid_bone_edit", str(exc))
            result["version"] = resolved_version
            return result
        if actual_rig.get("has_skin"):
            names = {str(name) for name in (actual_rig.get("joint_names") or [])}
            unknown = [item["bone"] for item in normalized_bone_edit["edits"] if item["bone"] not in names]
            if unknown:
                result = _precondition_blocked("bone_not_found", "编辑目标骨骼不存在: " + ", ".join(unknown))
                result["version"] = resolved_version
                return result
    if validate_params and op == "weight_edit":
        try:
            normalized_weight_strokes = normalize_weight_strokes(raw.get("strokes"))
        except RuntimeError as exc:
            result = _precondition_blocked("invalid_weight_edit", str(exc))
            result["version"] = resolved_version
            return result
        if actual_rig.get("has_skin"):
            names = {str(name) for name in (actual_rig.get("joint_names") or [])}
            unknown = [stroke["bone"] for stroke in normalized_weight_strokes if stroke["bone"] not in names]
            if unknown:
                result = _precondition_blocked("missing_joint", "权重笔刷目标骨骼不存在: " + unknown[0])
                result["version"] = resolved_version
                return result
    if validate_params and op == "mesh_repair":
        message = _validate_mesh_repair_params(raw)
        if message:
            result = _precondition_blocked("invalid_mesh_repair", message)
            result["version"] = resolved_version
            return result
    if validate_params and op == "equip":
        allow_empty = bool(raw.get("allow_empty") or raw.get("clear_existing"))
        try:
            equipment_items = resolve_equipment_items(settings, raw, allow_empty=allow_empty, source_version=version)
        except RuntimeError as exc:
            result = _precondition_blocked("invalid_equipment", str(exc))
            result["version"] = resolved_version
            return result
    if op == "rig" and validate_params:
        resources = _resources(settings)
        template_id = str(raw.get("template_id") or "standard_humanoid_18")
        template = resources["rigs"].get(template_id)
        if not template:
            result = _precondition_blocked("template_unavailable", f"当前未提供骨架模板：{template_id}")
            result["version"] = resolved_version
            return result
        allowed_kinds = (resources["data"].get("compatible_kinds") or {}).get(template_id)
        if allowed_kinds and kind not in allowed_kinds:
            result = _precondition_blocked("template_incompatible", f"资产类型 {kind} 与模板 {template_id} 不兼容")
            result["version"] = resolved_version
            return result
    if op == "actions" and validate_params:
        action_failure, action_ids, action_template_id = _validate_action_params(
            settings, raw, rig=actual_rig, manifest=manifest, validate_selection=True,
        )
        if action_failure:
            result = dict(action_failure)
            result["version"] = resolved_version
            return result

    if op == "static_export":
        if actual_rig.get("has_skin"):
            result = _precondition_blocked("asset_kind_incompatible", "静态导出仅支持无蒙皮资产")
            result["version"] = resolved_version
            return result
        binding = _precondition_ok()
    elif op == "mesh_repair":
        binding = (
            _binding_precondition(
                version,
                actual_rig,
                manifest,
                operation="mesh_repair",
                allow_preview_candidate=allow_preview_candidate,
            )
            if actual_rig.get("has_skin")
            else _precondition_ok()
        )
    elif op == "rig":
        binding = _binding_precondition(
            version,
            actual_rig,
            manifest,
            operation="rig",
            allow_preview_candidate=allow_preview_candidate,
        )
    elif op in {"bone_edit", "weight_edit", "equip", "actions"}:
        binding = _binding_precondition(
            version,
            actual_rig,
            manifest,
            operation=op,
            allow_preview_candidate=allow_preview_candidate,
        )
    else:
        binding = _precondition_ok()
    if not binding["ok"]:
        result = dict(binding)
        result["version"] = resolved_version
        return result

    if op == "actions":
        if not validate_params:
            action_ids = list(dict.fromkeys(str(item) for item in (raw.get("actions") or []) if isinstance(item, str)))
            action_template_id = _rig_template_id(manifest, actual_rig, raw.get("template_id") if isinstance(raw.get("template_id"), str) else None)
        if not action_ids:
            action_failure, _, _ = _validate_action_params(
                settings, raw, rig=actual_rig, manifest=manifest, validate_selection=False,
            )
        else:
            action_failure, _, express_template = _validate_action_params(
                settings, raw, rig=actual_rig, manifest=manifest, validate_selection=False,
            )
            action_template_id = action_template_id or express_template
        if action_failure:
            result = dict(action_failure)
            result["version"] = resolved_version
            return result

    if check_tools:
        tool_result = precomputed_tool_result if precomputed_tool_result is not None else _tool_precondition(settings, op)
        if not tool_result["ok"]:
            result = dict(tool_result)
            result["version"] = resolved_version
            return result
    result = _precondition_ok(details={
        "version": resolved_version,
        "operation": op,
        "asset_kind": kind,
        "action_ids": action_ids,
        "action_template_id": action_template_id,
        "rig_template_id": str(raw.get("template_id") or "") if op == "rig" else "",
    })
    result["version"] = resolved_version
    return result


def operation_precondition(
    settings: Settings,
    asset_id: str,
    operation: str,
    params: dict[str, Any] | None = None,
    *,
    version_name: str | None = None,
    check_tools: bool = True,
    validate_params: bool = True,
    allow_preview_candidate: bool = False,
) -> dict[str, Any]:
    """Single authoritative precondition decision for single jobs, batches and recovery."""
    raw = dict(params or {})
    if operation == "rig" and not str(raw.get("template_id") or "").strip():
        asset = db.get_asset(settings, asset_id)
        if asset:
            raw["template_id"] = default_rig_template_id(_resources(settings), str(asset.get("kind") or ""))
    asset = db.get_asset(settings, asset_id)
    if not asset:
        return _precondition_blocked("asset_not_found", "资产不存在，请返回资产库重新选择")
    resolved_version = version_name or resolve_source_version_name(settings, asset, operation, raw)
    context = _source_version_context(settings, asset_id, resolved_version)
    if "result" in context:
        result = dict(context["result"])
        result["version"] = resolved_version
        return result
    return _operation_precondition_decided(
        settings,
        asset,
        context["version"],
        context["payload"],
        operation,
        raw,
        resolved_version,
        check_tools=check_tools,
        validate_params=validate_params,
        allow_preview_candidate=allow_preview_candidate,
        inspect_actual=True,
    )

def precondition_bundle(
    settings: Settings,
    asset_id: str,
    version_name: str | None = None,
    *,
    check_tools: bool = True,
) -> dict[str, Any]:
    """Return the same authoritative decisions used by single jobs, batches and recovery."""
    asset = db.get_asset(settings, asset_id)
    if not asset:
        blocked = _precondition_blocked("asset_not_found", "资产不存在")
        return {
            "asset_id": asset_id,
            "version": version_name,
            "binding": blocked,
            "operations": {},
            "actions": {},
            "tools": {"blender": "", "godot": ""},
        }
    resolved = version_name or str(asset.get("latest_version") or resolve_source_version_name(settings, asset, "equip"))
    context = _source_version_context(settings, asset_id, resolved)
    if "result" in context:
        blocked = dict(context["result"])
        blocked["version"] = resolved
        operations = {
            op: dict(blocked)
            for op in ("rig", "mesh_repair", "bone_edit", "weight_edit", "equip", "actions", "static_export")
        }
        return {
            "asset_id": asset_id,
            "version": resolved,
            "binding": dict(blocked),
            "operations": operations,
            "actions": {},
            "tools": {"blender": "", "godot": ""},
        }

    version = context["version"]
    payload = context["payload"]
    actual_report, inspect_failure = _inspect_actual_glb(context["glb_path"])
    blender_error = _tool_runtime_error(settings, "blender") if check_tools else ""
    godot_error = _tool_runtime_error(settings, "godot") if check_tools else ""

    def tool_decision(op: str) -> dict[str, Any]:
        if not check_tools:
            return _precondition_ok()
        if op == "static_export":
            return _precondition_blocked("tool_unavailable", godot_error, details={"tool": "godot"}) if godot_error else _precondition_ok()
        if blender_error:
            return _precondition_blocked("tool_unavailable", blender_error, details={"tool": "blender"})
        if godot_error:
            return _precondition_blocked("tool_unavailable", godot_error, details={"tool": "godot"})
        return _precondition_ok()

    operations: dict[str, Any] = {}
    rig_template_id = default_rig_template_id(_resources(settings), str(asset.get("kind") or ""))
    for op, params, validate in (
        ("rig", {"template_id": rig_template_id}, True),
        ("mesh_repair", {"fill_holes": True, "preview": True}, True),
        ("bone_edit", {}, False),
        ("weight_edit", {}, False),
        ("equip", {}, False),
        ("actions", {}, False),
        ("static_export", {}, True),
    ):
        operations[op] = _operation_precondition_decided(
            settings,
            asset,
            version,
            payload,
            op,
            dict(params),
            resolved,
            check_tools=check_tools,
            validate_params=validate,
            allow_preview_candidate=False,
            actual_report=actual_report,
            inspect_error=inspect_failure,
            inspect_actual=False,
            precomputed_tool_result=tool_decision(op),
        )
    binding = operations.get("equip") or _precondition_ok()
    actions: dict[str, Any] = {}
    rig = actual_report.get("rig") if isinstance(actual_report, dict) and isinstance(actual_report.get("rig"), dict) else {}
    manifest = payload.get("manifest") if isinstance(payload.get("manifest"), dict) else {}
    equipment = _existing_equipment(manifest)
    template_id = _rig_template_id(manifest, rig, "standard_humanoid_18")
    actions_binding = operations.get("actions") or _precondition_ok()
    for action_id, definition in _resources(settings)["actions"].items():
        if not actions_binding.get("ok"):
            result = dict(actions_binding)
            result["details"] = {
                "action_id": action_id,
                **(actions_binding.get("details") if isinstance(actions_binding.get("details"), dict) else {}),
            }
            actions[action_id] = result
        else:
            actions[action_id] = action_precondition(definition, rig, equipment, rig_template_id=template_id)
    return {
        "asset_id": asset_id,
        "version": resolved,
        "binding": binding,
        "operations": operations,
        "actions": actions,
        "tools": {"blender": blender_error, "godot": godot_error},
    }


def _normalize_equipment_ref(value: Any) -> dict[str, Any] | None:
    if value is None:
        return None
    if isinstance(value, str):
        return {"equipment_id": value, "locked": False}
    if isinstance(value, dict):
        item = dict(value)
        equip_id = item.get("equipment_id") or item.get("id")
        if not equip_id:
            raise BatchError("装备引用缺少 equipment_id", code="invalid_equipment", status=400)
        item["equipment_id"] = str(equip_id)
        item.setdefault("locked", False)
        return item
    raise BatchError("装备引用必须是装备 ID 或对象", code="invalid_equipment", status=400)


def _existing_equipment(manifest: dict[str, Any]) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    assembly = manifest.get("assembly") if isinstance(manifest.get("assembly"), dict) else {}
    items = assembly.get("items") if isinstance(assembly.get("items"), list) else manifest.get("equipment_items", [])
    for raw in items or []:
        if not isinstance(raw, dict):
            continue
        slot = raw.get("slot")
        equip_id = raw.get("equipment_id") or raw.get("id")
        if slot and equip_id:
            entry = dict(raw)
            entry["equipment_id"] = str(equip_id)
            result[str(slot)] = entry
    return result


def _effective_config(asset: dict[str, Any], options: dict[str, Any], overrides: dict[str, Any]) -> dict[str, Any]:
    if overrides is not None and not isinstance(overrides, dict):
        raise BatchError("行级覆盖必须是对象或 null", code="invalid_overrides", status=400)
    override = dict(overrides or {})
    locked = override.get("locked") if isinstance(override.get("locked"), dict) else {}
    steps = dict(options["steps"])
    civ = str(asset.get("civilization") or "")
    unit_type = str(asset.get("unit_type") or "")
    template_ambiguous = False
    matched_template: dict[str, Any] | None = None
    override_template = override.get("rig_template_id")
    if override_template:
        rig_template_id = str(override_template)
        rig_template_source = "row_override"
    else:
        candidates = [
            entry for entry in options.get("unit_templates", [])
            if entry.get("confirmed", True)
            and str(entry.get("civilization") or "") == civ
            and str(entry.get("unit_type") or "*") in {"*", unit_type}
        ]
        candidate_ids = {str(entry.get("rig_template_id")) for entry in candidates}
        if len(candidate_ids) == 1:
            matched_template = candidates[0]
            rig_template_id = str(matched_template["rig_template_id"])
            rig_template_source = "unit_template"
        elif len(candidate_ids) > 1:
            rig_template_id = ""
            rig_template_source = "ambiguous"
            template_ambiguous = True
        elif options.get("common_template_confirmed", True):
            rig_template_id = str(options["rig_template_id"])
            rig_template_source = "common_template"
        else:
            rig_template_id = ""
            rig_template_source = "unmatched"
    keep_valid_rigs = bool(override.get("keep_valid_rigs", options["keep_valid_rigs"]))
    required_slots = override.get("required_equipment_slots")
    if required_slots is None:
        required_slots = options["required_equipment_slots"]
    if not isinstance(required_slots, list):
        raise BatchError("行级 required_equipment_slots 必须是列表", code="invalid_overrides", status=400)
    actions = override.get("actions")
    if actions is None:
        if matched_template and matched_template.get("actions") is not None:
            actions = matched_template.get("actions")
        else:
            actions = options["actions"]
    if not isinstance(actions, list) or not all(isinstance(a, str) for a in actions):
        raise BatchError("行级 actions 必须是动作 ID 列表", code="invalid_overrides", status=400)
    action_policy = str(override.get("action_policy") or options["action_policy"])
    if action_policy not in {"only_missing", "keep", "replace"}:
        raise BatchError("行级 action_policy 非法", code="invalid_overrides", status=400)
    equipment: dict[str, dict[str, Any] | None] = {}
    defaults: dict[str, Any] = dict(options.get("equipment_defaults") or {})
    if matched_template and matched_template.get("equipment_defaults"):
        defaults.update(matched_template["equipment_defaults"])
    row_equipment_raw = override.get("equipment")
    if row_equipment_raw is None:
        row_equipment: dict[str, Any] = {}
    elif not isinstance(row_equipment_raw, dict):
        raise BatchError("行级 equipment 覆盖必须是对象或 null", code="invalid_overrides", status=400)
    else:
        row_equipment = dict(row_equipment_raw)
    for slot in set(defaults) | set(row_equipment.keys()):
        raw = row_equipment.get(slot, defaults.get(slot))
        if slot in row_equipment and raw is None:
            equipment[str(slot)] = None
        else:
            item = _normalize_equipment_ref(raw)
            if item is not None:
                equipment[str(slot)] = item
    return {
        "asset_id": asset["id"],
        "asset_kind": str(asset.get("kind") or ""),
        "steps": steps,
        "rig_template_id": rig_template_id,
        "rig_template_source": rig_template_source,
        "template_ambiguous": template_ambiguous,
        "keep_valid_rigs": keep_valid_rigs,
        "required_equipment_slots": list(dict.fromkeys(str(s) for s in required_slots)),
        "equipment": equipment,
        "actions": list(dict.fromkeys(str(a) for a in actions)),
        "action_policy": action_policy,
        "allow_replace_manual": bool(override.get("allow_replace_manual", options.get("allow_replace_manual", False))),
        "locked": {str(k): bool(v) for k, v in locked.items()},
    }


def _slot_allowed(resources: dict[str, dict[str, Any]], slot: str, equipment: dict[str, Any]) -> bool:
    socket = resources["sockets"].get(slot)
    if not socket:
        return False
    if equipment.get("equipment_type") not in (socket.get("allowed_types") or []):
        return False
    allowed_slots = equipment.get("allowed_slots") or []
    return slot in allowed_slots


def _resolve_requested_equipment(
    resources: dict[str, dict[str, Any]],
    effective: dict[str, Any],
    existing: dict[str, dict[str, Any]],
) -> tuple[dict[str, dict[str, Any]], list[str], list[dict[str, Any]]]:
    merged: dict[str, dict[str, Any]] = {slot: dict(item) for slot, item in existing.items()}
    explicit_removals: list[tuple[str, dict[str, Any]]] = []
    for slot, ref in (effective.get("equipment") or {}).items():
        if ref is None:
            previous_item = merged.pop(slot, None)
            if previous_item is not None:
                explicit_removals.append((slot, previous_item))
        else:
            item = dict(ref)
            previous_item = merged.get(slot)
            previous_id = str((previous_item or {}).get("equipment_id") or (previous_item or {}).get("id") or "")
            if previous_item and previous_id == str(item.get("equipment_id") or ""):
                # A newly supplied external source (glb_path/source_glb) is an
                # explicit replacement, not an inheritance of the old file's
                # hash/relative path. Only inherit persisted dependency metadata
                # when no new source was supplied.
                if not item.get("glb_path") and not item.get("source_glb"):
                    for key in ("source_glb_relpath", "source_glb_sha256", "source_glb"):
                        if key not in item and previous_item.get(key):
                            item[key] = previous_item[key]
            merged[slot] = item
    blockers: list[str] = []
    operations: list[dict[str, Any]] = []
    for slot in effective.get("required_equipment_slots") or []:
        if slot not in merged:
            blockers.append(f"missing_equipment:{slot}")
            operations.append({"step": "equip", "slot": slot, "action": "blocked", "reason_code": "missing_equipment", "reason": f"缺少挂点装备：{slot}"})
    for slot, item in merged.items():
        equip_id = str(item.get("equipment_id") or "")
        definition = resources["equipment"].get(equip_id)
        if slot not in resources["sockets"]:
            blockers.append(f"unknown_socket:{slot}")
            operations.append({"step": "equip", "slot": slot, "action": "blocked", "reason_code": "unknown_socket", "reason": f"未知挂点：{slot}"})
            continue
        if not definition:
            blockers.append(f"unknown_equipment:{slot}:{equip_id}")
            operations.append({"step": "equip", "slot": slot, "action": "blocked", "reason_code": "unknown_equipment", "reason": f"装备不存在：{equip_id}"})
            continue
        if not _slot_allowed(resources, slot, definition):
            blockers.append(f"slot_incompatible:{slot}:{equip_id}")
            operations.append({"step": "equip", "slot": slot, "action": "blocked", "reason_code": "slot_incompatible", "reason": f"{definition.get('name', equip_id)} 不能装配到 {slot}"})
            continue
        if not definition.get("grip_calibrated") or not isinstance(definition.get("grip_transform"), dict):
            blockers.append(f"grip_uncalibrated:{slot}:{equip_id}")
            operations.append({"step": "equip", "slot": slot, "action": "blocked", "reason_code": "grip_uncalibrated", "reason": f"{definition.get('name', equip_id)} 握持点未校准"})
            continue
        previous = existing.get(slot)
        same = bool(previous and previous.get("equipment_id") == equip_id and previous.get("correction") == item.get("correction"))
        operations.append({
            "step": "equip",
            "slot": slot,
            "action": "reuse" if same else ("replace" if previous else "create"),
            "equipment_id": equip_id,
            "name": definition.get("name"),
            "replaces": previous.get("equipment_id") if previous and not same else None,
            "reason_code": "reuse" if same else ("replace" if previous else "create"),
            "reason": "复用现有装配" if same else ("替换已有装备" if previous else "新增装配"),
        })
    for slot, previous in explicit_removals:
        operations.append({
            "step": "equip",
            "slot": slot,
            "action": "remove",
            "equipment_id": None,
            "replaces": previous.get("equipment_id") or previous.get("id"),
            "name": previous.get("name"),
            "reason_code": "remove_equipment",
            "reason": f"清空挂点装备：{slot}",
        })
    if not blockers and not any(op.get("action") in {"create", "replace", "remove"} for op in operations):
        operations.append({"step": "equip", "slot": "*", "action": "skip", "reason_code": "no_equipment_change", "reason": "没有装备变更"})
    return merged, blockers, operations


def binding_blocker(version: dict[str, Any], rig: dict[str, Any], manifest: dict[str, Any]) -> str:
    result = _binding_precondition(version, rig, manifest, operation="equip")
    return "" if result.get("ok") else str(result.get("message") or result.get("code") or "源版本骨架不可用")


def action_blocker(definition: dict[str, Any], rig: dict[str, Any], equipment: dict[str, Any]) -> tuple[str, str]:
    """Backward-compatible tuple wrapper around the canonical action decision."""
    result = action_precondition(definition, rig, equipment)
    if result.get("ok"):
        return "", ""
    return str(result.get("code") or "invalid_action"), str(result.get("message") or "动作不可用")


def _resolve_actions(
    resources: dict[str, dict[str, Any]],
    effective: dict[str, Any],
    inspection: dict[str, Any],
    manifest: dict[str, Any],
    merged_equipment: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[str], list[dict[str, Any]]]:
    blockers: list[str] = []
    operations: list[dict[str, Any]] = []
    animation_names = set((inspection.get("animations") or {}).get("names") or [])
    existing_details = manifest.get("action_details") if isinstance(manifest.get("action_details"), list) else []
    sources = {str(a.get("id") or a.get("name")): a for a in existing_details if isinstance(a, dict)}
    policy = effective["action_policy"]
    requested = list(effective.get("actions") or [])
    if not requested:
        blockers.append("no_actions_selected")
    for action_id in requested:
        definition = resources["actions"].get(action_id)
        if not definition:
            blockers.append(f"unknown_action:{action_id}")
            operations.append({"step": "action", "action": "blocked", "action_id": action_id, "reason_code": "unknown_action", "reason": f"动作不存在：{action_id}"})
            continue
        existing_rig = inspection.get("rig") or {}
        if effective["steps"]["rig"] and not effective["keep_valid_rigs"]:
            existing_rig = {}
        decision = action_precondition(
            definition,
            existing_rig,
            merged_equipment,
            rig_template_id=str(effective.get("rig_template_id") or ""),
        )
        if not decision.get("ok"):
            code = str(decision.get("code") or "invalid_action")
            message = str(decision.get("message") or "动作不可用")
            blockers.append(f"{code}:{action_id}")
            operations.append({
                "step": "action",
                "action": "blocked",
                "action_id": action_id,
                "reason_code": code,
                "reason": message,
            })
            continue
        existing = action_id in animation_names
        existing_source = str((sources.get(action_id) or {}).get("source") or "generated")
        if existing and policy in {"only_missing", "keep"}:
            operations.append({"step": "action", "action": "reuse", "action_id": action_id, "name": definition.get("name"), "reason_code": "existing_action_reused", "reason": "复用已有动作"})
        elif existing and existing_source == "manual" and not effective["allow_replace_manual"]:
            operations.append({"step": "action", "action": "reuse", "action_id": action_id, "name": definition.get("name"), "reason_code": "manual_protected", "reason": "手工动作默认保护，未覆盖"})
        else:
            operations.append({"step": "action", "action": "replace" if existing else "create", "action_id": action_id, "name": definition.get("name"), "reason_code": "replace" if existing else "create", "reason": "替换动作" if existing else "新增动作"})
    if requested and not blockers and not any(op.get("action") in {"create", "replace"} for op in operations):
        operations.append({"step": "action", "action": "skip", "action_id": "*", "reason_code": "all_actions_reused", "reason": "所选动作均已存在"})
    return requested, blockers, operations


def _checkpoint_versions(job: dict[str, Any] | None) -> set[str]:
    """Return versions produced by a job's durable stage checkpoints."""
    if not isinstance(job, dict):
        return set()
    checkpoint = job.get("checkpoint") if isinstance(job.get("checkpoint"), dict) else {}
    versions: set[str] = set()
    completed = checkpoint.get("completed") if isinstance(checkpoint.get("completed"), dict) else {}
    for value in completed.values():
        if isinstance(value, dict) and isinstance(value.get("version"), str):
            version = value["version"].strip()
            if version:
                versions.add(version)
    return versions


def snapshot_needs_recompute(settings: Settings, snapshot: dict[str, Any]) -> bool:
    """True when a persisted row's frozen version was superseded externally."""
    for row in snapshot.get("rows") or []:
        if str(row.get("state") or "") in {"passed", "queued", "running"}:
            continue
        asset = db.get_asset(settings, str(row.get("asset_id") or ""))
        if not asset:
            return True
        latest = str(asset.get("latest_version") or "")
        frozen = str(row.get("asset_version") or "")
        if latest and frozen and latest != frozen:
            job = db.get_job(settings, str(row.get("job_id") or "")) if row.get("job_id") else None
            if latest not in _checkpoint_versions(job):
                return True
    return False


def precheck_row(
    settings: Settings,
    asset: dict[str, Any],
    version_name: str | None,
    options: dict[str, Any],
    overrides: dict[str, Any] | None = None,
    *,
    selected: bool = True,
    resources: dict[str, dict[str, Any]] | None = None,
    check_latest: bool = True,
    allowed_latest_versions: set[str] | None = None,
) -> dict[str, Any]:
    resources = resources or _resources(settings)
    options = normalize_options(options)
    effective = _effective_config(asset, options, overrides or {})
    selected = bool(selected)
    version, payload = _read_manifest(settings, asset["id"], version_name)
    latest_version = str(asset.get("latest_version") or "")
    superseded = bool(
        selected
        and version_name
        and check_latest
        and latest_version
        and latest_version != str(version_name)
        and latest_version not in (allowed_latest_versions or set())
    )
    manifest = payload["manifest"] if payload else {}
    inspection = payload["inspection"] if payload else {}
    payload_error = str(payload.get("error_code") or "") if payload else ""
    payload_error_message = str(payload.get("error_message") or "") if payload else ""
    kind = str(asset.get("kind") or "").lower()
    blockers: list[str] = []
    reasons: list[str] = []
    operations: list[dict[str, Any]] = []
    recovery: dict[str, Any] | None = None
    merged_equipment = _existing_equipment(manifest)
    has_rig = bool((inspection.get("rig") or {}).get("has_skin")) if isinstance(inspection, dict) else False

    def finish_failure(code: str, message: str, *, op_step: str = "*", extra: dict[str, Any] | None = None) -> dict[str, Any]:
        blockers.append(code)
        reasons.append(message)
        operations.append({
            "step": op_step,
            "action": "blocked",
            "reason_code": code,
            "reason": message,
        })
        result = {
            "state": "blocked",
            "reason_code": code,
            "reason": message,
            "reasons": [message],
            "effective": effective,
            "operations": operations,
            "blocking": blockers,
            "has_rig": has_rig,
            "existing_rig_template": manifest.get("rig", {}).get("template_id") if isinstance(manifest.get("rig"), dict) else None,
            "merged_equipment": merged_equipment,
            "manifest_error": payload_error_message or None,
            "recovery": dict(_default_recovery(code) or {}),
        }
        if extra:
            result.update(extra)
        return result

    if not selected:
        state = "excluded"
        reason_code = "excluded"
        reasons.append("用户已排除，不进入执行范围")
    elif not version_name or not version:
        return finish_failure("missing_source", "资产没有冻结源版本")
    elif superseded:
        return finish_failure(
            "source_version_superseded",
            f"批次冻结源版本 {version_name} 已被新版本 {latest_version} 取代，请刷新预检或创建新一轮",
            op_step="*",
            extra={
                "recovery": dict(_RECOVERY_TARGETS["version_refresh"]),
                "stale_version": version_name,
                "latest_version": latest_version,
            },
        )
    elif payload_error:
        return finish_failure("manifest_corrupt", f"版本清单损坏，禁止自动写入：{payload_error_message or version_name}")
    elif not any((options.get("steps") or {}).values()):
        return finish_failure("no_steps_enabled", "未开启骨骼绑定、装备装配或动作步骤")
    elif kind in (resources["data"].get("static_categories") or list(STATIC_KINDS)):
        return {
            "state": "skipped",
            "reason_code": "static_bypass",
            "reason": "静态建筑/环境自动跳过绑骨、装配与动作",
            "reasons": ["静态建筑/环境自动跳过绑骨、装配与动作"],
            "effective": effective,
            "operations": [
                {"step": step, "action": "skip", "reason_code": "static_bypass", "reason": "静态资产旁路"}
                for step in STEP_KEYS
            ],
            "blocking": [],
            "has_rig": has_rig,
            "existing_rig_template": manifest.get("rig", {}).get("template_id") if isinstance(manifest.get("rig"), dict) else None,
            "merged_equipment": merged_equipment,
            "manifest_error": None,
            "recovery": None,
        }
    else:
        state = "ready"
        reason_code = None
        steps = options["steps"]
        template_id = effective["rig_template_id"]
        template = resources["rigs"].get(template_id) if template_id else None
        allowed_kinds = (resources["data"].get("compatible_kinds") or {}).get(template_id) if template_id else None
        if effective.get("template_ambiguous"):
            blockers.append("rig_template_ambiguous")
            reasons.append("存在多个同文明兵种模板，无法唯一匹配")
            operations.append({"step": "rig", "action": "blocked", "reason_code": "template_ambiguous", "reason": "多个匹配模板不唯一，请指定单行覆盖"})
        elif not template_id:
            blockers.append("rig_template_unmatched")
            reasons.append("没有已确认的通用或文明兵种模板")
            operations.append({"step": "rig", "action": "blocked", "reason_code": "template_unmatched", "reason": "缺少已确认骨架模板"})
        elif not template:
            blockers.append(f"template_unavailable:{template_id}")
            reasons.append(f"当前未提供骨架模板：{template_id}")
            operations.append({"step": "rig", "action": "blocked", "reason_code": "template_unavailable", "reason": f"骨架模板不可用：{template_id}"})
        elif allowed_kinds and kind not in allowed_kinds:
            blockers.append(f"template_incompatible:{template_id}:{kind}")
            reasons.append(f"资产类型 {kind} 与模板 {template_id} 不兼容")
            operations.append({"step": "rig", "action": "blocked", "reason_code": "template_incompatible", "reason": "资产类型与骨架模板不兼容"})

        # Use the actual GLB rather than trusting a stale manifest declaration
        # for skin, rest-record, weight and terminal-armature decisions.
        actual_report: dict[str, Any] | None = None
        actual_failure: dict[str, Any] | None = None
        if version_name and version:
            actual_report, actual_failure = _inspect_actual_glb(Path(str(version.get("glb_path") or "")))
        if isinstance(actual_report, dict):
            actual_rig = actual_report.get("rig") if isinstance(actual_report.get("rig"), dict) else {}
        else:
            actual_rig = {}
        has_rig = bool(actual_rig.get("has_skin"))
        if actual_rig.get("terminal_multi_skin_assembly"):
            return finish_failure(
                "terminal_multi_armature",
                "终态多骨架组合只能预览或导出，请先修改单个角色再重新合成",
            )
        if actual_failure:
            metadata = actual_rig.get("rest_metadata") if isinstance(actual_rig.get("rest_metadata"), dict) else {}
            if str(metadata.get("status") or "") == "invalid":
                return finish_failure(
                    "invalid_rest_record",
                    f"源版本 was_bone_rest 无效：{str(metadata.get('errors') or '校验失败')[:600]}",
                )
            return finish_failure(actual_failure["code"], actual_failure["message"])
        state_value = str(version.get("state") or "") if isinstance(version, dict) else ""
        manifest_publication = str(manifest.get("publication_state") or "")
        if state_value == "candidate" or manifest_publication == "candidate":
            return finish_failure("candidate_pending", "这是待人工确认的候选版本，请先确认后再继续")
        if state_value and state_value not in {"published", "imported"}:
            return finish_failure("version_unavailable", "源版本尚未发布或正在处理中，请等待完成后再继续")

        if steps["rig"]:
            if blockers:
                pass
            elif has_rig and effective["keep_valid_rigs"]:
                operations.append({"step": "rig", "action": "reuse", "template_id": template_id, "reason_code": "existing_rig_reused", "reason": f"保留已有绑定（{int(actual_rig.get('joint_count') or 0)} 骨）"})
            elif has_rig:
                operations.append({"step": "rig", "action": "replace", "template_id": template_id, "reason_code": "force_rebind", "reason": "按请求重绑并检查下游"})
            else:
                operations.append({"step": "rig", "action": "create", "template_id": template_id, "reason_code": "auto_bind", "reason": "将执行自动绑定与蒙皮"})
        else:
            operations.append({"step": "rig", "action": "skip", "reason_code": "step_disabled", "reason": "未启用绑骨"})

        # An existing rig may only feed downstream work after the same
        # authoritative rest/weight check used by single jobs.
        if has_rig and not blockers:
            binding_check = _binding_precondition(version, actual_rig, manifest, operation="equip", allow_legacy_import=False)
            if not binding_check.get("ok"):
                allow_legacy_rig_only = (
                    binding_check.get("code") == "missing_rest_record"
                    and str(version.get("operation") or "") == "import"
                    and str(version.get("state") or "") == "imported"
                    and steps["rig"]
                    and not steps["equip"]
                    and not steps["action"]
                )
                if allow_legacy_rig_only:
                    # A batch rig-only row with an existing legacy rig is a
                    # no-op until the operator explicitly chooses the recovery
                    # path in the rigging view.
                    pass
                else:
                    blockers.append(str(binding_check.get("code") or "binding_not_confirmed"))
                    reasons.append(str(binding_check.get("message") or "源版本骨架不可用"))
                    operations.append({
                        "step": "rig",
                        "action": "blocked",
                        "reason_code": str(binding_check.get("code") or "binding_not_confirmed"),
                        "reason": str(binding_check.get("message") or "源版本骨架不可用"),
                    })
        will_have_rig = has_rig or (
            steps["rig"] and not blockers
            and any(op.get("action") in {"create", "replace"} for op in operations if op.get("step") == "rig")
        )
        if not steps["rig"] and not has_rig and (steps["equip"] or steps["action"]):
            blockers.append("missing_rig_for_downstream")
            reasons.append("未勾选绑骨且模型没有骨架；不会偷偷执行绑骨")
        if not will_have_rig and (steps["equip"] or steps["action"]) and not blockers:
            if "missing_rig_for_downstream" not in blockers:
                blockers.append("missing_rig_for_downstream")
                reasons.append("待执行步骤需要骨架，但当前无法得到有效骨架")
        existing_equipment = _existing_equipment(manifest)
        if steps["equip"]:
            if not blockers:
                try:
                    merged_equipment, equip_blockers, equip_ops = _resolve_requested_equipment(resources, effective, existing_equipment)
                except BatchError as exc:
                    blockers.append(exc.code)
                    reasons.append(str(exc))
                    operations.append({"step": "equip", "action": "blocked", "reason_code": exc.code, "reason": str(exc)})
                else:
                    blockers.extend(equip_blockers)
                    reasons.extend(op.get("reason", "") for op in equip_ops if op.get("action") == "blocked")
                    operations.extend(equip_ops)
                    if not blockers:
                        # Use the same full resolver as single-item API tasks so
                        # correction types, external GLB paths and dependency
                        # hashes are rejected before any job or Blender launch.
                        validation_items = [
                            {**dict(item), "slot": slot}
                            for slot, item in merged_equipment.items()
                            if isinstance(item, dict)
                        ]
                        try:
                            resolve_equipment_items(
                                settings,
                                {"items": validation_items},
                                allow_empty=True,
                                source_version=version,
                            )
                        except RuntimeError as exc:
                            blockers.append("invalid_equipment")
                            reasons.append(str(exc))
                            operations.append({
                                "step": "equip",
                                "action": "blocked",
                                "reason_code": "invalid_equipment",
                                "reason": str(exc),
                            })
            else:
                merged_equipment = existing_equipment
        else:
            merged_equipment = existing_equipment
            operations.append({"step": "equip", "action": "skip", "reason_code": "step_disabled", "reason": "未启用装配"})
        if steps["action"]:
            if not blockers:
                _, action_blockers, action_ops = _resolve_actions(resources, effective, actual_report or inspection, manifest, merged_equipment)
                blockers.extend(action_blockers)
                reasons.extend(op.get("reason", "") for op in action_ops if op.get("action") == "blocked")
                operations.extend(action_ops)
            else:
                operations.append({"step": "action", "action": "blocked", "reason_code": "upstream_blocked", "reason": "上游步骤未就绪，动作待处理"})
        else:
            operations.append({"step": "action", "action": "skip", "reason_code": "step_disabled", "reason": "未启用动作"})

        if blockers:
            state = "blocked"
            reason_code = blockers[0].split(":", 1)[0]
            if not reasons:
                reasons.extend(blockers)
            first_code = str(reason_code or "blocked")
            recovery = _default_recovery(first_code)
        else:
            has_change = any(
                op.get("step") in {k for k, enabled in options["steps"].items() if enabled}
                and op.get("action") in {"create", "replace", "remove"}
                for op in operations
            )
            if has_change:
                tool_check = _tool_precondition(settings, "rig")
                if not tool_check.get("ok"):
                    blockers.append(str(tool_check.get("code") or "tool_unavailable"))
                    reasons.append(str(tool_check.get("message") or "工具环境未就绪"))
                    operations.append({"step": "*", "action": "blocked", "reason_code": "tool_unavailable", "reason": str(tool_check.get("message") or "工具环境未就绪")})
                    state = "blocked"
                    reason_code = "tool_unavailable"
                    recovery = dict(_default_recovery("tool_unavailable") or {})
                else:
                    state = "ready"
                    reason_code = "ready"
                    recovery = None
            else:
                state = "skipped"
                reason_code = "no_changes"
                reasons.append("所有启用步骤均可复用，无需写入")
                recovery = None

    effective["config_hash"] = _config_hash(effective, version_name, resources, merged_equipment)
    return {
        "state": state,
        "reason_code": reason_code,
        "reason": "；".join(dict.fromkeys(r for r in reasons if r)),
        "reasons": list(dict.fromkeys(r for r in reasons if r)),
        "effective": effective,
        "operations": operations,
        "blocking": blockers,
        "has_rig": has_rig,
        "existing_rig_template": manifest.get("rig", {}).get("template_id") if isinstance(manifest.get("rig"), dict) else None,
        "merged_equipment": merged_equipment,
        "manifest_error": payload_error_message if payload_error else None,
        "recovery": recovery,
    }


def _config_hash(
    effective: dict[str, Any],
    version_name: str | None,
    resources: dict[str, dict[str, Any]],
    merged_equipment: dict[str, Any] | None = None,
) -> str:
    dep_versions: dict[str, Any] = {}
    rig = resources["rigs"].get(effective.get("rig_template_id", ""))
    if rig:
        dep_versions["rig_template"] = rig.get("version")
    dep_versions["actions"] = {
        a: (resources["actions"].get(a) or {}).get("version") for a in effective.get("actions", [])
    }
    dep_versions["equipment"] = {
        slot: {
            "id": (item or {}).get("equipment_id"),
            "version": (resources["equipment"].get((item or {}).get("equipment_id", "")) or {}).get("version"),
        }
        for slot, item in (effective.get("equipment") or {}).items()
    }
    payload = {
        "effective": effective,
        "version": version_name,
        "deps": dep_versions,
        "merged_equipment": merged_equipment or {},
    }
    return hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()


def _stage_fingerprints(effective: dict[str, Any], precheck: dict[str, Any]) -> dict[str, str]:
    operations = precheck.get("operations") if isinstance(precheck.get("operations"), list) else []
    rig_ops = [op for op in operations if isinstance(op, dict) and op.get("step") == "rig" and op.get("action") in {"create", "replace", "remove"}]
    equip_ops = [op for op in operations if isinstance(op, dict) and op.get("step") == "equip" and op.get("action") in {"create", "replace", "remove"}]
    action_ops = [op for op in operations if isinstance(op, dict) and op.get("step") == "action" and op.get("action") in {"create", "replace", "remove"}]
    return {
        "rig": hashlib.sha256(_canonical({
            "template_id": effective.get("rig_template_id"),
            "keep_valid_rigs": bool(effective.get("keep_valid_rigs", True)),
            "operations": rig_ops,
        }).encode("utf-8")).hexdigest(),
        "equip": hashlib.sha256(_canonical({
            "template_id": effective.get("rig_template_id"),
            "equipment": effective.get("equipment") or {},
            "merged_equipment": precheck.get("merged_equipment") or {},
            "required_equipment_slots": effective.get("required_equipment_slots") or [],
            "operations": equip_ops,
        }).encode("utf-8")).hexdigest(),
        "action": hashlib.sha256(_canonical({
            "template_id": effective.get("rig_template_id"),
            "actions": effective.get("actions") or [],
            "action_policy": effective.get("action_policy") or "only_missing",
            "allow_replace_manual": bool(effective.get("allow_replace_manual", False)),
            "operations": action_ops,
        }).encode("utf-8")).hexdigest(),
    }


def _batch_job_params(snapshot: dict[str, Any], row: dict[str, Any], precheck: dict[str, Any], *, preview: bool = False) -> dict[str, Any]:
    effective = dict(precheck.get("effective") or {})
    return {
        "snapshot_id": snapshot["id"],
        "asset_id": row["asset_id"],
        "asset_version": row.get("asset_version"),
        "revision": snapshot.get("revision"),
        "effective": effective,
        "precheck": precheck,
        "stage_fingerprints": _stage_fingerprints(effective, precheck),
        "preview": bool(preview),
    }


def _filter_batch_checkpoint(checkpoint: dict[str, Any] | None, stages: list[str]) -> dict[str, Any]:
    source = checkpoint if isinstance(checkpoint, dict) else {}
    completed = dict(source.get("completed") or {})
    data = dict(source.get("data") or {})
    if stages:
        prefixes = tuple(f"{stage}:" for stage in stages)
        for key in list(completed):
            if any(str(key).startswith(prefix) for prefix in prefixes):
                completed.pop(key, None)
        for key in list(data):
            if any(str(key).startswith(prefix) for prefix in prefixes):
                data.pop(key, None)
    return {"completed": completed, "data": data}


def _row_recovery(row: dict[str, Any]) -> dict[str, Any] | None:
    precheck = row.get("precheck") if isinstance(row.get("precheck"), dict) else {}
    if str(row.get("state") or "") == "blocked":
        if isinstance(precheck.get("recovery"), dict):
            return dict(precheck["recovery"])
        return _default_recovery(str(precheck.get("reason_code") or row.get("reason_code") or "blocked"))
    if str(row.get("state") or "") in {"failed", "cancelled", "interrupted"}:
        if str(precheck.get("state") or "") == "blocked" and isinstance(precheck.get("recovery"), dict):
            return dict(precheck["recovery"])
        return dict(_RECOVERY_TARGETS["batch_retry"])
    if str(row.get("state") or "") == "ready" and str(precheck.get("state") or "") == "blocked" and isinstance(precheck.get("recovery"), dict):
        return dict(precheck["recovery"])
    return None


def _counts(rows: list[dict[str, Any]]) -> dict[str, Any]:
    preflight = {
        "total": len(rows),
        "selected": sum(1 for r in rows if r.get("selected")),
        "excluded": sum(1 for r in rows if not r.get("selected")),
        "ready": sum(1 for r in rows if r.get("selected") and r.get("state") == "ready"),
        "pending": sum(1 for r in rows if r.get("selected") and r.get("state") == "blocked"),
        "not_applicable": sum(1 for r in rows if r.get("selected") and r.get("state") == "skipped"),
    }
    execution = {
        "not_dispatched": sum(1 for r in rows if r.get("selected") and r.get("state") in {"ready", "blocked", "skipped"}),
        "queued": sum(1 for r in rows if r.get("state") == "queued"),
        "running": sum(1 for r in rows if r.get("state") == "running"),
        "passed": sum(1 for r in rows if r.get("state") == "passed"),
        "failed": sum(1 for r in rows if r.get("state") == "failed"),
        "cancelled": sum(1 for r in rows if r.get("state") == "cancelled"),
        "interrupted": sum(1 for r in rows if r.get("state") == "interrupted"),
    }
    # Backward-compatible flat fields for existing UI code; new code consumes
    # the two authoritative blocks above.
    return {
        **preflight,
        "blocked": preflight["pending"],
        "bypassed": preflight["not_applicable"],
        "passed": execution["passed"],
        "failed": execution["failed"],
        "running": execution["queued"] + execution["running"],
        "preflight": preflight,
        "execution": execution,
    }


def recompute_snapshot(settings: Settings, snapshot_id: str) -> dict[str, Any]:
    snapshot = db.get_batch_snapshot(settings, snapshot_id)
    if not snapshot:
        raise BatchError("批次不存在", code="not_found", status=404)
    options = normalize_options(snapshot.get("options"))
    resources = _resources(settings)
    rows_out: list[dict[str, Any]] = []
    for row in snapshot.get("rows", []):
        asset = db.get_asset(settings, row["asset_id"])
        if not asset:
            continue
        old_state = row.get("state")
        if old_state in {"passed", "queued", "running"}:
            rows_out.append(row)
            continue
        existing_job = db.get_job(settings, str(row.get("job_id") or "")) if row.get("job_id") else None
        owned_versions = _checkpoint_versions(existing_job)
        precheck = precheck_row(
            settings,
            asset,
            row.get("asset_version"),
            options,
            row.get("overrides") or {},
            selected=bool(row.get("selected")),
            resources=resources,
            check_latest=True,
            allowed_latest_versions=owned_versions,
        )
        # Failed rows stay failed until an explicit row retry; cancelled and
        # interrupted rows may be re-dispatched by an explicit execute/precheck
        # refresh after their durable state is reconciled.
        next_state = old_state if old_state == "failed" else precheck["state"]
        db.update_batch_row(
            settings,
            snapshot_id,
            row["asset_id"],
            state=next_state,
            reason_code=precheck["reason_code"],
            reason=precheck["reason"],
            precheck_json=json.dumps(precheck, ensure_ascii=False, separators=(",", ":")),
        )
        updated = db.get_batch_row(settings, snapshot_id, row["asset_id"]) or row
        rows_out.append(updated)
    counts = _counts(rows_out)
    state = snapshot.get("state") or "draft"
    if state not in {"queued", "running", "passed", "partial", "failed"}:
        if counts["running"]:
            state = "running"
        elif counts["ready"]:
            state = "ready"
        elif counts["pending"]:
            state = "blocked"
        else:
            state = "draft"
    db.update_batch_snapshot(
        settings,
        snapshot_id,
        state=state,
        counts_json=json.dumps(counts, ensure_ascii=False, separators=(",", ":")),
    )
    return get_snapshot(settings, snapshot_id)


def get_snapshot(settings: Settings, snapshot_id: str) -> dict[str, Any]:
    snapshot = db.get_batch_snapshot(settings, snapshot_id)
    if not snapshot:
        raise BatchError("批次不存在", code="not_found", status=404)
    snapshot["options"] = normalize_options(snapshot.get("options"))
    counts = _counts(snapshot.get("rows", []))
    snapshot["counts"] = counts
    snapshot["preflight_counts"] = counts["preflight"]
    snapshot["execution_counts"] = counts["execution"]
    for row in snapshot.get("rows", []):
        asset = db.get_asset(settings, row["asset_id"])
        if asset:
            row["asset"] = {
                "id": asset["id"],
                "name": asset["name"],
                "kind": asset["kind"],
                "civilization": asset.get("civilization"),
                "unit_type": asset.get("unit_type"),
                "latest_version": asset.get("latest_version"),
            }
        row["precheck"] = row.get("precheck") or {}
        row["recovery"] = _row_recovery(row)
    return snapshot


def create_snapshot(
    settings: Settings,
    *,
    name: str,
    asset_ids: list[str],
    selected_asset_ids: list[str] | None = None,
    options: dict[str, Any] | None = None,
    row_overrides: dict[str, dict[str, Any]] | None = None,
    parent_snapshot_id: str | None = None,
) -> dict[str, Any]:
    if not asset_ids:
        raise BatchError("批次至少需要一个资产", code="empty_batch", status=400)
    options_norm = normalize_options(options)
    selected_set = set(selected_asset_ids) if selected_asset_ids is not None else set(asset_ids)
    rows: list[dict[str, Any]] = []
    overrides_map = row_overrides or {}
    for index, asset_id in enumerate(dict.fromkeys(asset_ids)):
        asset = db.get_asset(settings, asset_id)
        if not asset:
            raise BatchError(f"资产不存在: {asset_id}", code="asset_not_found", status=404)
        version_name = asset.get("latest_version")
        if not version_name:
            source = db.source_version(settings, asset_id)
            version_name = source.get("version") if source else None
        rows.append({
            "asset_id": asset_id,
            "asset_version": version_name,
            "position": index,
            "selected": asset_id in selected_set,
            "overrides": overrides_map.get(asset_id) or {},
        })
    snapshot = db.create_batch_snapshot(
        settings, name=name, options=options_norm, rows=rows, parent_snapshot_id=parent_snapshot_id
    )
    return recompute_snapshot(settings, snapshot["id"])


def update_snapshot(
    settings: Settings,
    snapshot_id: str,
    *,
    name: str | None = None,
    options: dict[str, Any] | None = None,
    selected_asset_ids: list[str] | None = None,
    row_overrides: dict[str, dict[str, Any] | None] | None = None,
    expected_revision: int | None = None,
) -> dict[str, Any]:
    snapshot = db.get_batch_snapshot(settings, snapshot_id)
    if not snapshot:
        raise BatchError("批次不存在", code="not_found", status=404)
    if expected_revision is not None and int(expected_revision) != int(snapshot["revision"]):
        raise BatchError("批次已更新，请刷新后再操作", code="revision_conflict", status=409)
    frozen = any(r.get("state") in {"passed", "queued", "running"} for r in snapshot.get("rows", []))
    # Global options/selection are frozen after a row has started, but a
    # failed or blocked row may still receive a row-local override for retry.
    # The atomic SQL update below independently rejects any locked target row.
    if frozen and (options is not None or selected_asset_ids is not None):
        raise BatchError("批次已开始执行并冻结；请对目标行创建新一轮快照", code="snapshot_locked", status=409)

    options_norm = normalize_options(options) if options is not None else normalize_options(snapshot.get("options"))
    selected_updates: dict[str, int] = {}
    if selected_asset_ids is not None:
        selected_set = set(selected_asset_ids)
        for row in snapshot.get("rows", []):
            if row.get("state") in {"passed", "queued", "running"}:
                continue
            selected_updates[row["asset_id"]] = 1 if row["asset_id"] in selected_set else 0

    override_updates: dict[str, str] = {}
    rows_by_id = {str(row["asset_id"]): row for row in snapshot.get("rows", [])}
    for asset_id, patch in (row_overrides or {}).items():
        row = rows_by_id.get(str(asset_id))
        if not row:
            raise BatchError(f"批次行不存在: {asset_id}", code="row_not_found", status=404)
        if row.get("state") in {"passed", "queued", "running"}:
            raise BatchError(f"已执行行 {asset_id} 已锁定，不能修改覆盖项", code="row_locked", status=409)
        if patch is not None and not isinstance(patch, dict):
            raise BatchError("行级覆盖必须是对象或 null", code="invalid_overrides", status=400)
        current = dict(row.get("overrides") or {})
        if patch is None:
            current = {}
        else:
            for key, value in patch.items():
                if value is None and key not in {"equipment", "rig_template_id"}:
                    current.pop(key, None)
                else:
                    current[key] = value
        override_updates[str(asset_id)] = json.dumps(current, ensure_ascii=False, separators=(",", ":"))

    # Validate every affected effective row before opening the write transaction.
    # A validation failure can therefore never leave earlier rows partially written.
    for row in snapshot.get("rows", []):
        asset_id = str(row["asset_id"])
        if asset_id not in override_updates and options is None:
            continue
        asset = db.get_asset(settings, asset_id)
        if not asset:
            raise BatchError(f"资产不存在: {asset_id}", code="asset_not_found", status=404)
        overrides_value = override_updates.get(asset_id)
        overrides_obj = (
            json.loads(overrides_value) if overrides_value is not None else dict(row.get("overrides") or {})
        )
        try:
            _effective_config(asset, options_norm, overrides_obj)
        except BatchError:
            raise

    try:
        db.update_batch_atomic(
            settings,
            snapshot_id,
            expected_revision=int(snapshot["revision"]),
            name=name,
            options_json=(
                json.dumps(options_norm, ensure_ascii=False, separators=(",", ":"))
                if options is not None else None
            ),
            selected_rows=selected_updates,
            row_overrides=override_updates,
        )
    except KeyError as exc:
        raise BatchError(str(exc).strip("'"), code="row_not_found", status=404) from exc
    except ValueError as exc:
        detail = str(exc)
        if detail == "revision_conflict":
            raise BatchError("批次已更新，请刷新后再操作", code="revision_conflict", status=409) from exc
        if detail.startswith("row_locked:"):
            raise BatchError(f"已执行行 {detail.split(':', 1)[1]} 已锁定，不能修改", code="row_locked", status=409) from exc
        raise BatchError(detail, code="invalid_patch", status=409) from exc
    return recompute_snapshot(settings, snapshot_id)


def plan_jobs(
    settings: Settings,
    snapshot_id: str,
    *,
    expected_revision: int | None = None,
    preview_only: bool = False,
    max_rows: int | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    snapshot = get_snapshot(settings, snapshot_id)
    if expected_revision is not None and int(expected_revision) != int(snapshot["revision"]):
        raise BatchError("批次快照已变化，请刷新后再执行", code="revision_conflict", status=409)
    # Re-evaluate every non-executed row against the same authoritative
    # preconditions immediately before dispatch. This is what invalidates a
    # previously-ready row after a version, manifest, tool or config change.
    snapshot = recompute_snapshot(settings, snapshot_id)
    options = snapshot["options"]
    if not any(options["steps"].values()):
        raise BatchError("未选择任何批量步骤", code="no_steps_enabled", status=409)
    if any(r.get("state") in {"queued", "running"} for r in snapshot["rows"]):
        raise BatchError("批次已有任务正在执行", code="batch_running", status=409)
    ready_rows = [
        r for r in snapshot["rows"]
        if r.get("selected") and r.get("state") == "ready"
        and isinstance(r.get("precheck"), dict) and r["precheck"].get("state") == "ready"
    ]
    blocked_rows = [r for r in snapshot["rows"] if r.get("selected") and r.get("state") == "blocked"]
    if not options.get("skip_blocked", True) and blocked_rows:
        raise BatchError(
            "存在待处理项，且未启用跳过异常策略",
            code="blocked_rows",
            status=409,
            details=[{"asset_id": r["asset_id"], "reason": r.get("reason"), "recovery": r.get("recovery")} for r in blocked_rows],
        )
    if not ready_rows:
        raise BatchError("当前没有可执行的就绪项", code="no_ready_rows", status=409)
    if preview_only:
        ready_rows = ready_rows[:1]
    elif max_rows is not None:
        ready_rows = ready_rows[: max(0, int(max_rows))]
    if not preview_only and snapshot.get("preview_fingerprint"):
        preview_row = next((r for r in snapshot["rows"] if r.get("asset_id") == snapshot.get("preview_row_id")), None)
        current_fp = ((preview_row or {}).get("precheck") or {}).get("effective", {}).get("config_hash")
        if preview_row is None or not current_fp or current_fp != snapshot.get("preview_fingerprint"):
            raise BatchError("输入或配置已变化，请重新预览首件", code="preview_stale", status=409)
    # Serialize writes for the same asset version across all queued/running jobs.
    active_jobs = db.list_jobs(settings, state="queued") + db.list_jobs(settings, state="running")
    active_pairs = {
        (j.get("asset_id"), (j.get("params") or {}).get("asset_version") or (j.get("params") or {}).get("source_version"))
        for j in active_jobs
    }
    for row in ready_rows:
        if (row["asset_id"], row.get("asset_version")) in active_pairs:
            raise BatchError(f"资产版本已有写入任务运行中: {row['asset_id']} {row.get('asset_version')}", code="asset_version_busy", status=409)
    jobs: list[dict[str, Any]] = []
    for row in ready_rows:
        precheck = dict(row.get("precheck") or {})
        params = _batch_job_params(snapshot, row, precheck, preview=preview_only)
        job = db.create_job(settings, asset_id=row["asset_id"], type="batch_item", params=params)
        if not preview_only:
            db.update_batch_row(
                settings,
                snapshot_id,
                row["asset_id"],
                state="queued",
                job_id=job["id"],
                reason_code=None,
                reason=None,
                precheck_json=json.dumps(precheck, ensure_ascii=False, separators=(",", ":")),
            )
        jobs.append(job)
    if preview_only:
        first = ready_rows[0]
        fingerprint = (first.get("precheck") or {}).get("effective", {}).get("config_hash")
        db.update_batch_snapshot(
            settings, snapshot_id, state="ready",
            preview_row_id=first["asset_id"],
            preview_job_id=jobs[0]["id"],
            preview_fingerprint=fingerprint,
        )
    else:
        db.update_batch_snapshot(settings, snapshot_id, state="queued", preview_job_id=snapshot.get("preview_job_id"))
    return jobs, get_snapshot(settings, snapshot_id)


def retry_row(settings: Settings, snapshot_id: str, asset_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
    snapshot = get_snapshot(settings, snapshot_id)
    row = db.get_batch_row(settings, snapshot_id, asset_id)
    if not row:
        raise BatchError("批次行不存在", code="row_not_found", status=404)
    if not bool(row.get("selected")):
        raise BatchError("该行已排除，不能重试", code="row_excluded", status=409)
    options = normalize_options(snapshot.get("options"))
    existing_job = db.get_job(settings, str(row.get("job_id") or "")) if row.get("job_id") else None
    owned_versions = _checkpoint_versions(existing_job)
    precheck = precheck_row(
        settings,
        db.get_asset(settings, asset_id) or {},
        row.get("asset_version"),
        options,
        row.get("overrides") or {},
        selected=True,
        resources=_resources(settings),
        check_latest=True,
        allowed_latest_versions=owned_versions,
    )
    if precheck.get("state") != "ready":
        code = str(precheck.get("reason_code") or "row_blocked")
        message = str(precheck.get("reason") or "当前行前置条件未满足，不能重试")
        db.update_batch_row(
            settings,
            snapshot_id,
            asset_id,
            precheck_json=json.dumps(precheck, ensure_ascii=False, separators=(",", ":")),
            reason_code=code,
            reason=message,
        )
        raise BatchError(
            message,
            code=code,
            status=409,
            details={"asset_id": asset_id, "reason": message, "recovery": precheck.get("recovery")},
        )
    params = _batch_job_params(snapshot, row, precheck, preview=False)
    job_id = row.get("job_id")
    job: dict[str, Any] | None = None
    changed_stages: list[str] = []
    if job_id:
        current_job = existing_job
        if not current_job:
            raise BatchError("该行关联任务不存在", code="job_not_found", status=404)
        if current_job.get("state") not in {"failed", "interrupted", "cancelled"}:
            raise BatchError(
                f"当前任务状态不可重试: {current_job.get('state')}",
                code="job_not_retryable",
                status=409,
            )
        old_params = current_job.get("params") if isinstance(current_job.get("params"), dict) else {}
        old_fp = old_params.get("stage_fingerprints") if isinstance(old_params.get("stage_fingerprints"), dict) else {}
        new_fp = params.get("stage_fingerprints") or {}
        changed_stages = [stage for stage in ("rig", "equip", "action") if old_fp.get(stage) != new_fp.get(stage)]
        if not old_fp:
            changed_stages = ["rig", "equip", "action"]
        if "rig" in changed_stages:
            changed_stages = ["rig", "equip", "action"]
        elif "equip" in changed_stages:
            changed_stages = ["equip", "action"]
        checkpoint = _filter_batch_checkpoint(current_job.get("checkpoint"), changed_stages)
        try:
            db.create_retry_job(settings, job_id, params=params, checkpoint=checkpoint)
        except KeyError as exc:
            raise BatchError(str(exc), code="job_not_found", status=404) from exc
        except ValueError as exc:
            raise BatchError(str(exc), code="job_not_retryable", status=409) from exc
        job = db.get_job(settings, job_id)
    else:
        if str(row.get("state") or "") not in {"failed", "blocked", "cancelled", "interrupted"}:
            raise BatchError("该行没有可重试的任务", code="no_job", status=409)
        job = db.create_job(settings, asset_id=asset_id, type="batch_item", params=params)
    if job is None:
        raise BatchError("重试任务未创建", code="job_not_retryable", status=409)
    db.update_batch_row(
        settings,
        snapshot_id,
        asset_id,
        state="queued",
        job_id=job["id"],
        reason_code=None,
        reason=None,
        result_json="{}",
        precheck_json=json.dumps(precheck, ensure_ascii=False, separators=(",", ":")),
    )
    snapshot_after = get_snapshot(settings, snapshot_id)
    db.update_batch_snapshot(
        settings,
        snapshot_id,
        state="queued",
        counts_json=json.dumps(snapshot_after["counts"], ensure_ascii=False, separators=(",", ":")),
    )
    if changed_stages and job_id:
        db.append_event(
            settings,
            job["id"],
            event_type="retry",
            message="重试已重新预检，并失效变更阶段检查点: " + ", ".join(changed_stages),
        )
    return job, get_snapshot(settings, snapshot_id)


def assert_batch_item_precondition(settings: Settings, job: dict[str, Any]) -> dict[str, Any]:
    """Re-evaluate a queued/retried batch item before its first Blender step."""
    params = job.get("params") if isinstance(job.get("params"), dict) else {}
    snapshot_id = str(params.get("snapshot_id") or "")
    asset_id = str(params.get("asset_id") or job.get("asset_id") or "")
    if not snapshot_id or not asset_id:
        raise RuntimeError("批量子任务缺少 snapshot_id 或 asset_id")
    snapshot = db.get_batch_snapshot(settings, snapshot_id)
    if not snapshot:
        raise RuntimeError("批次快照不存在，不能执行批量子任务")
    row = next((item for item in snapshot.get("rows", []) if str(item.get("asset_id")) == asset_id), None)
    if not row:
        raise RuntimeError("批次行不存在，不能执行批量子任务")
    if not bool(row.get("selected")):
        raise RuntimeError("批次行已排除，不能执行")
    asset = db.get_asset(settings, asset_id)
    if not asset:
        raise RuntimeError("批次资产不存在")
    options = normalize_options(snapshot.get("options"))
    version_name = str(row.get("asset_version") or params.get("asset_version") or "")
    if params.get("asset_version") and str(params.get("asset_version")) != version_name:
        raise RuntimeError("批次源版本已变化，请重新预检后再执行")
    precheck = precheck_row(
        settings,
        asset,
        version_name,
        options,
        row.get("overrides") or {},
        selected=True,
        resources=_resources(settings),
        check_latest=True,
        allowed_latest_versions=_checkpoint_versions(job),
    )
    if precheck.get("state") != "ready":
        raise RuntimeError(str(precheck.get("reason") or precheck.get("reason_code") or "批次行前置条件未满足"))
    old_effective = params.get("effective") if isinstance(params.get("effective"), dict) else {}
    new_effective = precheck.get("effective") if isinstance(precheck.get("effective"), dict) else {}
    old_hash = str(old_effective.get("config_hash") or "")
    new_hash = str(new_effective.get("config_hash") or "")
    if old_hash and new_hash and old_hash != new_hash:
        raise RuntimeError("批次配置或输入已变化，请重新预检后再执行")
    return precheck


def retry_precondition(settings: Settings, job: dict[str, Any]) -> dict[str, Any]:
    """Shared retry gate exposed to the task UI and used by retry APIs."""
    state = str(job.get("state") or "")
    if state not in {"failed", "interrupted", "cancelled"}:
        return _precondition_blocked(
            "job_not_retryable",
            f"当前任务状态不可重试: {state or 'unknown'}",
        )
    if job.get("type") == "batch_item":
        params = job.get("params") if isinstance(job.get("params"), dict) else {}
        snapshot_id = str(params.get("snapshot_id") or "")
        asset_id = str(params.get("asset_id") or job.get("asset_id") or "")
        if not snapshot_id or not asset_id:
            return _precondition_blocked("batch_item_incomplete", "批量子任务缺少恢复标识，请刷新批次后重新预检")
        snapshot = db.get_batch_snapshot(settings, snapshot_id)
        if not snapshot:
            return _precondition_blocked("batch_missing", "批次快照不存在，请返回批次页重新创建")
        row = next((item for item in snapshot.get("rows", []) if str(item.get("asset_id")) == asset_id), None)
        if not row:
            return _precondition_blocked("row_missing", "批次行不存在，请返回批次页重新创建")
        if not bool(row.get("selected")):
            return _precondition_blocked("row_excluded", "该行已排除，不能重试")
        if row.get("job_id") and str(row.get("job_id")) != str(job.get("id")):
            return _precondition_blocked("job_superseded", "该批次行已有新的恢复任务，请刷新后重试最新任务")
        asset = db.get_asset(settings, asset_id)
        if not asset:
            return _precondition_blocked("asset_not_found", "批次资产不存在，请返回资产库重新选择")
        precheck = precheck_row(
            settings,
            asset,
            row.get("asset_version"),
            normalize_options(snapshot.get("options")),
            row.get("overrides") or {},
            selected=True,
            resources=_resources(settings),
            check_latest=True,
            allowed_latest_versions=_checkpoint_versions(job),
        )
        if precheck.get("state") != "ready":
            code = str(precheck.get("reason_code") or "row_blocked")
            message = str(precheck.get("reason") or "当前行前置条件未满足，不能重试")
            return _precondition_blocked(
                code,
                message,
                recovery=precheck.get("recovery") if isinstance(precheck.get("recovery"), dict) else None,
            )
        return _precondition_ok(details={"asset_id": asset_id, "row_state": row.get("state")})
    if str(job.get("type") or "") not in PRECONDITION_JOB_OPERATIONS or not job.get("asset_id"):
        return _precondition_ok()
    asset = db.get_asset(settings, str(job["asset_id"]))
    if not asset:
        return _precondition_blocked("asset_not_found", "资产不存在，请返回资产库重新选择")
    params = job.get("params") if isinstance(job.get("params"), dict) else {}
    version_name = str(
        params.get("source_version")
        or resolve_source_version_name(settings, asset, str(job.get("type")), params)
    )
    latest = str(asset.get("latest_version") or "")
    if latest and version_name and version_name != latest:
        return _precondition_blocked(
            "source_version_superseded",
            f"任务冻结的源版本 {version_name} 已被新版本 {latest} 取代，请返回资产库重新选择最新版本",
            recovery=dict(_RECOVERY_TARGETS["library"]),
        )
    result = operation_precondition(
        settings,
        str(job["asset_id"]),
        str(job.get("type")),
        params,
        version_name=version_name,
    )
    return result


def create_row_round(
    settings: Settings,
    snapshot_id: str,
    asset_id: str,
    patch: dict[str, Any],
    *,
    name: str | None = None,
) -> dict[str, Any]:
    """Derive a one-row immutable snapshot for a changed completed/blocked row."""
    parent = get_snapshot(settings, snapshot_id)
    row = next((r for r in parent["rows"] if r["asset_id"] == asset_id), None)
    if row is None:
        raise BatchError("批次中不存在该资产行", code="row_not_found", status=404)
    if not row.get("asset_version"):
        raise BatchError("该行没有冻结资产版本", code="missing_source_version", status=409)
    current = dict(row.get("overrides") or {})
    for key, value in (patch or {}).items():
        if value is None:
            current.pop(key, None)
        else:
            current[key] = value
    derived = db.create_batch_snapshot(
        settings,
        name=name or f"{parent.get('name', '批次')} · 单行复检",
        options=parent["options"],
        rows=[{
            "asset_id": asset_id,
            "asset_version": row["asset_version"],
            "position": 0,
            "selected": True,
            "overrides": current,
        }],
        parent_snapshot_id=snapshot_id,
    )
    return recompute_snapshot(settings, derived["id"])
