"""P2 batch snapshot, independent-step precheck and configuration resolution.

The precheck is computed only from frozen source versions, library metadata and
the requested independent steps. Fixture ``expected`` fields are never read.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from . import db
from .config import Settings
from .templates import load_templates

STEP_KEYS = ("rig", "equip", "action")
STATIC_KINDS = {"building", "static", "environment"}
BUILTIN_SLOTS = ("hand.R", "hand.L")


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
    if socket and equipment.get("equipment_type") not in (socket.get("allowed_types") or []):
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
        rig_templates = definition.get("rig_templates") or []
        if rig_templates and effective["rig_template_id"] not in rig_templates:
            blockers.append(f"action_rig_incompatible:{action_id}")
            operations.append({"step": "action", "action": "blocked", "action_id": action_id, "reason_code": "action_rig_incompatible", "reason": f"{definition.get('name', action_id)} 需要动作骨架 {rig_templates[0]}，当前为 {effective['rig_template_id']}"})
            continue
        missing_slots = [slot for slot in (definition.get("requires_equipment_slots") or []) if slot not in merged_equipment]
        if missing_slots:
            blockers.append(f"action_equipment_missing:{action_id}:{missing_slots[0]}")
            operations.append({"step": "action", "action": "blocked", "action_id": action_id, "reason_code": "action_equipment_missing", "reason": f"{definition.get('name', action_id)} 需要 {missing_slots[0]} 上的装备"})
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


def precheck_row(
    settings: Settings,
    asset: dict[str, Any],
    version_name: str | None,
    options: dict[str, Any],
    overrides: dict[str, Any] | None = None,
    *,
    selected: bool = True,
    resources: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    resources = resources or _resources(settings)
    options = normalize_options(options)
    effective = _effective_config(asset, options, overrides or {})
    version, payload = _read_manifest(settings, asset["id"], version_name)
    manifest = payload["manifest"] if payload else {}
    inspection = payload["inspection"] if payload else {}
    payload_error = str(payload.get("error_code") or "") if payload else ""
    payload_error_message = str(payload.get("error_message") or "") if payload else ""
    rig_info = inspection.get("rig") or {}
    has_rig = bool(rig_info.get("has_skin"))
    kind = str(asset.get("kind") or "").lower()
    selected = bool(selected)
    blockers: list[str] = []
    reasons: list[str] = []
    operations: list[dict[str, Any]] = []
    merged_equipment = _existing_equipment(manifest)
    if not selected:
        state = "excluded"
        reason_code = "excluded"
        reasons.append("用户已排除，不进入执行范围")
    elif not version_name or not version:
        state = "blocked"
        reason_code = "missing_source"
        blockers.append(reason_code)
        reasons.append("资产没有冻结源版本")
    elif payload_error:
        state = "blocked"
        reason_code = "manifest_corrupt"
        blockers.append("manifest_corrupt")
        reasons.append(f"版本清单损坏，禁止自动写入：{payload_error_message or version_name}")
        operations.append({
            "step": "*",
            "action": "blocked",
            "reason_code": "manifest_corrupt",
            "reason": "版本清单解析或内容哈希校验失败",
        })
    elif not any((options.get("steps") or {}).values()):
        state = "blocked"
        reason_code = "no_steps_enabled"
        blockers.append(reason_code)
        reasons.append("未开启骨骼绑定、装备装配或动作步骤")
    elif kind in (resources["data"].get("static_categories") or list(STATIC_KINDS)):
        state = "skipped"
        reason_code = "static_bypass"
        reasons.append("静态建筑/环境自动跳过绑骨、装配与动作")
        for step in STEP_KEYS:
            operations.append({"step": step, "action": "skip", "reason_code": "static_bypass", "reason": "静态资产旁路"})
        effective["config_hash"] = _config_hash(effective, version_name, resources, _existing_equipment(manifest))
        return {
            "state": state,
            "reason_code": reason_code,
            "reason": "；".join(reasons),
            "reasons": reasons,
            "effective": effective,
            "operations": operations,
            "blocking": [],
            "has_rig": has_rig,
            "existing_rig_template": manifest.get("rig", {}).get("template_id") if isinstance(manifest.get("rig"), dict) else None,
            "merged_equipment": _existing_equipment(manifest),
        }
    else:
        state = "ready"
        reason_code = None
        steps = options["steps"]
        template_id = effective["rig_template_id"] if not effective["locked"].get("rig") else effective["rig_template_id"]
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
        if steps["rig"]:
            if blockers:
                pass
            elif has_rig and effective["keep_valid_rigs"]:
                operations.append({"step": "rig", "action": "reuse", "template_id": template_id, "reason_code": "existing_rig_reused", "reason": f"保留已有绑定（{int(rig_info.get('joint_count') or 0)} 骨）"})
            elif has_rig:
                operations.append({"step": "rig", "action": "replace", "template_id": template_id, "reason_code": "force_rebind", "reason": "按请求重绑并检查下游"})
            else:
                operations.append({"step": "rig", "action": "create", "template_id": template_id, "reason_code": "auto_bind", "reason": "将执行自动绑定与蒙皮"})
        else:
            operations.append({"step": "rig", "action": "skip", "reason_code": "step_disabled", "reason": "未启用绑骨"})
        will_have_rig = has_rig or (steps["rig"] and not blockers and any(op.get("action") in {"create", "replace"} for op in operations if op.get("step") == "rig"))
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
                merged_equipment, equip_blockers, equip_ops = _resolve_requested_equipment(resources, effective, existing_equipment)
                blockers.extend(equip_blockers)
                reasons.extend(op.get("reason", "") for op in equip_ops if op.get("action") == "blocked")
                operations.extend(equip_ops)
            else:
                merged_equipment = existing_equipment
        else:
            merged_equipment = existing_equipment
            operations.append({"step": "equip", "action": "skip", "reason_code": "step_disabled", "reason": "未启用装配"})
        if steps["action"]:
            if not blockers:
                _, action_blockers, action_ops = _resolve_actions(resources, effective, inspection, manifest, merged_equipment)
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
        else:
            has_change = any(
                op.get("step") in {k for k, enabled in options["steps"].items() if enabled}
                and op.get("action") in {"create", "replace", "remove"}
                for op in operations
            )
            if has_change:
                state = "ready"
                reason_code = "ready"
            else:
                state = "skipped"
                reason_code = "no_changes"
                reasons.append("所有启用步骤均可复用，无需写入")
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
        precheck = precheck_row(
            settings,
            asset,
            row.get("asset_version"),
            options,
            row.get("overrides") or {},
            selected=bool(row.get("selected")),
            resources=resources,
        )
        # A failed row stays failed until explicit retry, but keeps fresh precheck metadata.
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
    if frozen and any(v is not None for v in (options, selected_asset_ids, row_overrides)):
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
    # A cancelled queued row is re-evaluated on explicit re-execution. This keeps
    # the cancellation visible immediately while allowing the same snapshot to
    # dispatch remaining/new ready rows without being permanently blocked.
    if any(row.get("state") == "cancelled" for row in snapshot["rows"]):
        snapshot = recompute_snapshot(settings, snapshot_id)
    options = snapshot["options"]
    if not any(options["steps"].values()):
        raise BatchError("未选择任何批量步骤", code="no_steps_enabled", status=409)
    if any(r.get("state") in {"queued", "running"} for r in snapshot["rows"]):
        raise BatchError("批次已有任务正在执行", code="batch_running", status=409)
    ready_rows = [r for r in snapshot["rows"] if r.get("selected") and r.get("state") == "ready"]
    blocked_rows = [r for r in snapshot["rows"] if r.get("selected") and r.get("state") == "blocked"]
    if not options.get("skip_blocked", True) and blocked_rows:
        raise BatchError(
            "存在待处理项，且未启用跳过异常策略",
            code="blocked_rows",
            status=409,
            details=[{"asset_id": r["asset_id"], "reason": r.get("reason")} for r in blocked_rows],
        )
    if not ready_rows:
        raise BatchError("当前没有可执行的就绪项", code="no_ready_rows", status=409)
    if preview_only:
        ready_rows = ready_rows[:1]
    elif max_rows is not None:
        ready_rows = ready_rows[: max(0, int(max_rows))]
    if not preview_only and snapshot.get("preview_fingerprint"):
        preview_row = next((r for r in ready_rows if r.get("asset_id") == snapshot.get("preview_row_id")), None)
        current_fp = (preview_row or {}).get("precheck", {}).get("effective", {}).get("config_hash")
        if preview_row is not None and current_fp and current_fp != snapshot.get("preview_fingerprint"):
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
        effective = dict(precheck.get("effective") or _effective_config(db.get_asset(settings, row["asset_id"]), options, row.get("overrides") or {}))
        params = {
            "snapshot_id": snapshot_id,
            "asset_id": row["asset_id"],
            "asset_version": row.get("asset_version"),
            "revision": snapshot["revision"],
            "effective": effective,
            "precheck": precheck,
            "preview": bool(preview_only),
        }
        job = db.create_job(settings, asset_id=row["asset_id"], type="batch_item", params=params)
        if not preview_only:
            db.update_batch_row(settings, snapshot_id, row["asset_id"], state="queued", job_id=job["id"], reason_code=None, reason=None)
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
    row = db.get_batch_row(settings, snapshot_id, asset_id)
    if not row:
        raise BatchError("批次行不存在", code="row_not_found", status=404)
    job_id = row.get("job_id")
    if not job_id:
        raise BatchError("该行没有可重试的任务", code="no_job", status=409)
    try:
        job = db.create_retry_job(settings, job_id)
    except KeyError as exc:
        raise BatchError(str(exc), code="job_not_found", status=404) from exc
    except ValueError as exc:
        raise BatchError(str(exc), code="job_not_retryable", status=409) from exc
    db.update_batch_row(settings, snapshot_id, asset_id, state="queued", job_id=job["id"], reason_code=None, reason=None)
    db.update_batch_snapshot(settings, snapshot_id, state="queued")
    return job, get_snapshot(settings, snapshot_id)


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
