from __future__ import annotations

import copy
import hashlib
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

TEMPLATE_SCHEMA_VERSION = 2
TEMPLATE_HASH_ALGORITHM = "sha256"
DEFAULT_TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "resources" / "templates.json"

_COLLECTIONS = ("rig_templates", "actions", "equipment", "sockets", "mounts", "sounds")
_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


class TemplateError(ValueError):
    """Base error for template loading and validation."""

    def __init__(self, message: str, *, code: str, path: str = "$"):
        self.code = code
        self.path = path
        super().__init__(f"{path} [{code}]: {message}")


class TemplateLoadError(TemplateError):
    """Raised when the template source cannot be read or parsed."""


class TemplateSchemaError(TemplateError):
    """Raised when template data does not satisfy the supported schema."""


@dataclass(frozen=True)
class TemplateBundle:
    source_path: Path
    schema_version: int
    sha256: str
    document: dict[str, Any]


def _fail(path: str, code: str, message: str) -> None:
    raise TemplateSchemaError(message, code=code, path=path)


def _require_mapping(value: Any, path: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        _fail(path, "invalid_type", "必须是对象")
    return value


def _require_list(value: Any, path: str, *, allow_empty: bool = True) -> list[Any]:
    if not isinstance(value, list):
        _fail(path, "invalid_type", "必须是数组")
    if not allow_empty and not value:
        _fail(path, "empty_list", "不能为空")
    return value


def _require_str(mapping: dict[str, Any], key: str, path: str) -> str:
    value = mapping.get(key)
    if not isinstance(value, str) or not value.strip():
        _fail(f"{path}.{key}", "invalid_string", "必须是非空字符串")
    return value


def _finite_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value))


def _require_vec3(value: Any, path: str) -> None:
    values = _require_list(value, path, allow_empty=False)
    if len(values) != 3 or not all(_finite_number(item) for item in values):
        _fail(path, "invalid_vector3", "必须是 3 个有限数值")


def _require_transform(value: Any, path: str) -> None:
    transform = _require_mapping(value, path)
    location_key = next((key for key in ("offset", "translation", "location") if key in transform), None)
    rotation_key = next((key for key in ("rotation_deg", "rotation") if key in transform), None)
    if location_key is None:
        _fail(f"{path}.offset", "missing_field", "缺少位置分量")
    if rotation_key is None:
        _fail(f"{path}.rotation_deg", "missing_field", "缺少旋转变换")
    if "scale" not in transform:
        _fail(f"{path}.scale", "missing_field", "缺少缩放分量")
    _require_vec3(transform[location_key], f"{path}.{location_key}")
    _require_vec3(transform[rotation_key], f"{path}.{rotation_key}")
    _require_vec3(transform["scale"], f"{path}.scale")


def _require_unique_strings(value: Any, path: str, *, allow_empty: bool = True) -> list[str]:
    items = _require_list(value, path, allow_empty=allow_empty)
    seen: set[str] = set()
    for index, raw in enumerate(items):
        item_path = f"{path}[{index}]"
        if not isinstance(raw, str) or not raw.strip():
            _fail(item_path, "invalid_string", "必须是非空字符串")
        if raw in seen:
            _fail(item_path, "duplicate_value", f"重复值: {raw}")
        seen.add(raw)
    return items


def _validate_bones(item: dict[str, Any], path: str) -> set[str]:
    bones = _require_list(item.get("bones"), f"{path}.bones", allow_empty=False)
    names: set[str] = set()
    parents: dict[str, str | None] = {}
    parent_paths: dict[str, str] = {}
    for index, raw_bone in enumerate(bones):
        bone_path = f"{path}.bones[{index}]"
        bone = _require_mapping(raw_bone, bone_path)
        name = _require_str(bone, "name", bone_path)
        if name in names:
            _fail(f"{bone_path}.name", "duplicate_bone", f"骨骼名重复: {name}")
        names.add(name)
        _require_vec3(bone.get("head"), f"{bone_path}.head")
        _require_vec3(bone.get("tail"), f"{bone_path}.tail")
        parent = bone.get("parent")
        if parent is not None and (not isinstance(parent, str) or not parent.strip()):
            _fail(f"{bone_path}.parent", "invalid_string", "parent 必须是非空字符串或 null")
        parents[name] = parent
        parent_paths[name] = f"{bone_path}.parent"

    for name, parent in parents.items():
        if parent is not None and parent not in names:
            _fail(parent_paths[name], "unknown_bone_parent", f"未知父骨骼: {parent}")
        visited: set[str] = set()
        current: str | None = name
        while current is not None:
            if current in visited:
                _fail(parent_paths[name], "bone_cycle", f"骨骼层级存在循环: {name}")
            visited.add(current)
            current = parents.get(current)
    return names


def _validate_rig_templates(items: list[Any]) -> dict[str, set[str]]:
    rig_bones: dict[str, set[str]] = {}
    for index, raw in enumerate(items):
        path = f"$.rig_templates[{index}]"
        item = _require_mapping(raw, path)
        rig_id = _require_str(item, "id", path)
        rig_bones[rig_id] = _validate_bones(item, path)
        topology = item.get("joint_topology")
        if topology is not None:
            topology_path = f"{path}.joint_topology"
            mapping = _require_mapping(topology, topology_path)
            unknown_topology_keys = sorted(set(mapping) - {"connections", "primary_children"})
            if unknown_topology_keys:
                _fail(topology_path, "unknown_topology_key", f"joint_topology 含未知字段: {unknown_topology_keys}")
            parents = {
                str(bone.get("name")): bone.get("parent")
                for bone in item.get("bones", [])
                if isinstance(bone, dict)
            }
            connections = mapping.get("connections")
            if connections is not None:
                for bone_name, raw_connection in _require_mapping(connections, f"{topology_path}.connections").items():
                    connection_path = f"{topology_path}.connections.{bone_name}"
                    if bone_name not in parents:
                        _fail(connection_path, "unknown_bone", f"未知骨骼: {bone_name}")
                    if parents.get(bone_name) is None:
                        _fail(connection_path, "root_connection", "根骨骼不能声明父连接类型")
                    connection = _require_mapping(raw_connection, connection_path)
                    unknown_connection_keys = sorted(set(connection) - {"type", "anchor"})
                    if unknown_connection_keys:
                        _fail(connection_path, "unknown_connection_key", f"连接定义含未知字段: {unknown_connection_keys}")
                    conn_type = _require_str(connection, "type", connection_path)
                    if conn_type not in {"shared", "offset", "detached"}:
                        _fail(f"{connection_path}.type", "invalid_connection_type", "仅允许 shared/offset/detached")
                    if conn_type == "offset" and "anchor" not in connection:
                        _fail(f"{connection_path}.anchor", "missing_anchor", "offset 连接必须声明 anchor=head/tail")
                    if "anchor" in connection and connection["anchor"] not in {"head", "tail"}:
                        _fail(f"{connection_path}.anchor", "invalid_anchor", "anchor 仅允许 head/tail")
                    if conn_type != "offset" and "anchor" in connection:
                        _fail(f"{connection_path}.anchor", "unexpected_anchor", "仅 offset 连接允许声明 anchor")
            primary = mapping.get("primary_children")
            if primary is not None:
                for parent, child in _require_mapping(primary, f"{topology_path}.primary_children").items():
                    child_path = f"{topology_path}.primary_children.{parent}"
                    if parent not in parents or not isinstance(child, str) or child not in parents:
                        _fail(child_path, "unknown_bone", "primary_children 引用了未知骨骼")
                    if parents.get(child) != parent:
                        _fail(child_path, "invalid_primary_child", f"{child} 不是 {parent} 的直接子骨骼")
        for key in ("x_normalizer", "y_normalizer"):
            if key in item and (not _finite_number(item[key]) or float(item[key]) <= 0):
                _fail(f"{path}.{key}", "invalid_number", "必须是大于 0 的有限数值")
        if "z_min_frac" in item and not _finite_number(item["z_min_frac"]):
            _fail(f"{path}.z_min_frac", "invalid_number", "必须是有限数值")
        if "compatible_kinds" in item:
            _require_unique_strings(item["compatible_kinds"], f"{path}.compatible_kinds")
    return rig_bones


def _validate_actions(
    items: list[Any],
    rig_bones: dict[str, set[str]],
    socket_slots: set[str],
    sound_ids: set[str],
) -> None:
    for index, raw in enumerate(items):
        path = f"$.actions[{index}]"
        item = _require_mapping(raw, path)
        duration = item.get("duration_seconds")
        if not _finite_number(duration) or float(duration) <= 0:
            _fail(f"{path}.duration_seconds", "invalid_number", "必须是大于 0 的有限数值")
        fps = item.get("fps")
        if not isinstance(fps, int) or isinstance(fps, bool) or fps <= 0:
            _fail(f"{path}.fps", "invalid_integer", "必须是正整数")
        frame_end = item.get("frame_end")
        if not isinstance(frame_end, int) or isinstance(frame_end, bool) or frame_end < 0:
            _fail(f"{path}.frame_end", "invalid_integer", "必须是非负整数")
        if not isinstance(item.get("loop"), bool):
            _fail(f"{path}.loop", "invalid_type", "必须是布尔值")
        rig_ids = _require_unique_strings(item.get("rig_templates"), f"{path}.rig_templates", allow_empty=False)
        for rig_index, rig_id in enumerate(rig_ids):
            if rig_id not in rig_bones:
                _fail(f"{path}.rig_templates[{rig_index}]", "unknown_reference", f"未知骨架模板: {rig_id}")
        if "requires_equipment_slots" in item:
            required_slots = _require_unique_strings(item["requires_equipment_slots"], f"{path}.requires_equipment_slots")
            for slot_index, slot in enumerate(required_slots):
                if slot not in socket_slots:
                    _fail(f"{path}.requires_equipment_slots[{slot_index}]", "unknown_reference", f"未知装备挂点: {slot}")
        tracks = _require_list(item.get("tracks", []), f"{path}.tracks")
        for track_index, raw_track in enumerate(tracks):
            track_path = f"{path}.tracks[{track_index}]"
            track = _require_mapping(raw_track, track_path)
            bone_name = _require_str(track, "bone", track_path)
            for rig_id in rig_ids:
                if bone_name not in rig_bones[rig_id]:
                    _fail(f"{track_path}.bone", "unknown_bone_reference", f"{rig_id} 不存在骨骼 {bone_name}")
            frames = _require_list(track.get("frames"), f"{track_path}.frames", allow_empty=False)
            rotations = _require_list(track.get("rotation_euler_deg"), f"{track_path}.rotation_euler_deg", allow_empty=False)
            if len(frames) != len(rotations):
                _fail(track_path, "track_length_mismatch", "frames 与 rotation_euler_deg 数量必须一致")
            for frame_index, frame in enumerate(frames):
                if not isinstance(frame, int) or isinstance(frame, bool) or frame < 0:
                    _fail(f"{track_path}.frames[{frame_index}]", "invalid_integer", "必须是非负整数")
            for rotation_index, rotation in enumerate(rotations):
                _require_vec3(rotation, f"{track_path}.rotation_euler_deg[{rotation_index}]")
        events = _require_list(item.get("events", []), f"{path}.events")
        for event_index, raw_event in enumerate(events):
            event_path = f"{path}.events[{event_index}]"
            event = _require_mapping(raw_event, event_path)
            _require_str(event, "type", event_path)
            event_time = event.get("time")
            if not _finite_number(event_time) or not 0 <= float(event_time) <= float(duration):
                _fail(f"{event_path}.time", "invalid_event_time", "事件时间必须在动作时长范围内")
            if event.get("type") == "socket_switch":
                for key in ("from", "to"):
                    slot = _require_str(event, key, event_path)
                    if slot not in socket_slots:
                        _fail(f"{event_path}.{key}", "unknown_reference", f"未知装备挂点: {slot}")
            if "sound_id" in event:
                sound_id = _require_str(event, "sound_id", event_path)
                if sound_id not in sound_ids:
                    _fail(f"{event_path}.sound_id", "unknown_reference", f"未知音效: {sound_id}")
        if "data_grade" in item:
            _require_str(item, "data_grade", path)
        if "quality" in item:
            quality = _require_mapping(item["quality"], f"{path}.quality")
            for key in ("grip", "foot_slide", "loop", "events"):
                if key in quality and not isinstance(quality[key], str):
                    _fail(f"{path}.quality.{key}", "invalid_type", "必须是字符串")
            if "requires_equipment" in quality:
                _require_unique_strings(quality["requires_equipment"], f"{path}.quality.requires_equipment")
            if "limitations" in quality:
                _require_unique_strings(quality["limitations"], f"{path}.quality.limitations")


def _validate_equipment(items: list[Any], socket_types: dict[str, set[str]]) -> None:
    for index, raw in enumerate(items):
        path = f"$.equipment[{index}]"
        item = _require_mapping(raw, path)
        _require_str(item, "equipment_type", path)
        allowed_slots = _require_unique_strings(item.get("allowed_slots"), f"{path}.allowed_slots", allow_empty=False)
        equipment_type = str(item.get("equipment_type") or "")
        for slot_index, slot in enumerate(allowed_slots):
            if slot not in socket_types:
                _fail(f"{path}.allowed_slots[{slot_index}]", "unknown_reference", f"未知装备挂点: {slot}")
            if equipment_type not in socket_types[slot]:
                _fail(
                    f"{path}.allowed_slots[{slot_index}]",
                    "incompatible_socket_type",
                    f"挂点 {slot} 不接受装备类型 {equipment_type}",
                )
        if not isinstance(item.get("grip_calibrated"), bool):
            _fail(f"{path}.grip_calibrated", "invalid_type", "必须是布尔值")
        if item["grip_calibrated"]:
            _require_transform(item.get("grip_transform"), f"{path}.grip_transform")


def _validate_sockets(items: list[Any], rig_bones: dict[str, set[str]]) -> dict[str, set[str]]:
    socket_types: dict[str, set[str]] = {}
    all_bones = {bone for bones in rig_bones.values() for bone in bones}
    for index, raw in enumerate(items):
        path = f"$.sockets[{index}]"
        item = _require_mapping(raw, path)
        slot = _require_str(item, "slot", path)
        bone = _require_str(item, "bone", path)
        if bone not in all_bones:
            _fail(f"{path}.bone", "unknown_bone_reference", f"没有骨架模板包含骨骼 {bone}")
        allowed_types = _require_unique_strings(item.get("allowed_types"), f"{path}.allowed_types", allow_empty=False)
        if slot in socket_types:
            _fail(f"{path}.slot", "duplicate_slot", f"挂点重复: {slot}")
        socket_types[slot] = set(allowed_types)
        _require_transform(item.get("local_transform"), f"{path}.local_transform")
    return socket_types


def _validate_mounts(items: list[Any], rig_ids: set[str]) -> None:
    for index, raw in enumerate(items):
        path = f"$.mounts[{index}]"
        item = _require_mapping(raw, path)
        _require_str(item, "mount_type", path)
        rig_id = _require_str(item, "rig_template_id", path)
        seats = item.get("seats")
        if not isinstance(seats, int) or isinstance(seats, bool) or seats < 1:
            _fail(f"{path}.seats", "invalid_integer", "必须是正整数")
        if item.get("status") != "p5_pending" and rig_id not in rig_ids:
            _fail(f"{path}.rig_template_id", "unknown_reference", f"未知骨架模板: {rig_id}")


def _validate_sounds(items: list[Any]) -> None:
    for index, raw in enumerate(items):
        path = f"$.sounds[{index}]"
        item = _require_mapping(raw, path)
        _require_str(item, "event_key", path)
        _require_str(item, "path", path)


def validate_template_document(document: Any) -> dict[str, Any]:
    """Validate a template document and return it without mutating the caller."""
    root = _require_mapping(document, "$")
    schema_version = root.get("schema_version")
    if not isinstance(schema_version, int) or isinstance(schema_version, bool):
        _fail("$.schema_version", "invalid_integer", "必须是整数")
    if schema_version != TEMPLATE_SCHEMA_VERSION:
        _fail("$.schema_version", "unsupported_schema", f"仅支持 schema_version={TEMPLATE_SCHEMA_VERSION}")
    if "compatible_kinds" in root:
        _require_mapping(root["compatible_kinds"], "$.compatible_kinds")

    collections: dict[str, list[Any]] = {}
    seen_global_ids: dict[str, str] = {}
    for name in _COLLECTIONS:
        items = _require_list(root.get(name), f"$.{name}", allow_empty=False)
        collections[name] = items
        seen_local: set[str] = set()
        for index, raw in enumerate(items):
            path = f"$.{name}[{index}]"
            item = _require_mapping(raw, path)
            item_id = _require_str(item, "id", path)
            if not _ID_PATTERN.fullmatch(item_id):
                _fail(f"{path}.id", "invalid_id", f"非法稳定 ID: {item_id}")
            _require_str(item, "name", path)
            _require_str(item, "version", path)
            if item_id in seen_local:
                _fail(f"{path}.id", "duplicate_id", f"同一集合内重复 ID: {item_id}")
            if item_id in seen_global_ids:
                _fail(f"{path}.id", "duplicate_id", f"跨集合重复 ID: {item_id}（已见 {seen_global_ids[item_id]}）")
            seen_local.add(item_id)
            seen_global_ids[item_id] = path

    _require_unique_strings(root.get("static_categories"), "$.static_categories", allow_empty=False)
    _require_unique_strings(root.get("humanoid_categories"), "$.humanoid_categories", allow_empty=False)

    rig_bones = _validate_rig_templates(collections["rig_templates"])
    socket_types = _validate_sockets(collections["sockets"], rig_bones)
    socket_slots = set(socket_types)
    sound_ids = {str(item.get("id")) for item in collections["sounds"] if isinstance(item, dict)}
    _validate_actions(collections["actions"], rig_bones, socket_slots, sound_ids)
    _validate_equipment(collections["equipment"], socket_types)
    _validate_mounts(collections["mounts"], set(rig_bones))
    _validate_sounds(collections["sounds"])

    if "compatible_kinds" in root:
        for rig_id, kinds in root["compatible_kinds"].items():
            if rig_id not in rig_bones:
                _fail(f"$.compatible_kinds.{rig_id}", "unknown_reference", f"未知骨架模板: {rig_id}")
            _require_unique_strings(kinds, f"$.compatible_kinds.{rig_id}")

    if "action_capabilities" in root:
        capabilities = _require_mapping(root["action_capabilities"], "$.action_capabilities")
        if "two_handed_constraint" in capabilities:
            two_handed = _require_mapping(
                capabilities["two_handed_constraint"], "$.action_capabilities.two_handed_constraint"
            )
            if not isinstance(two_handed.get("supported"), bool):
                _fail(
                    "$.action_capabilities.two_handed_constraint.supported",
                    "invalid_type",
                    "必须是布尔值",
                )
            _require_str(two_handed, "reason", "$.action_capabilities.two_handed_constraint")
    if "action_quality_policy" in root:
        policy = _require_mapping(root["action_quality_policy"], "$.action_quality_policy")
        if "note" in policy:
            _require_str(policy, "note", "$.action_quality_policy")
        if "hard_foot_slide_threshold" in policy and policy["hard_foot_slide_threshold"] is not None:
            if not _finite_number(policy["hard_foot_slide_threshold"]) or float(policy["hard_foot_slide_threshold"]) <= 0:
                _fail(
                    "$.action_quality_policy.hard_foot_slide_threshold",
                    "invalid_number",
                    "未批准脚滑硬阈值时必须为 null 或正有限数值",
                )

    return root


def canonical_template_bytes(document: dict[str, Any]) -> bytes:
    """Return canonical UTF-8 JSON so hashes ignore formatting and object order."""
    return json.dumps(
        document,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def template_sha256(document: dict[str, Any]) -> str:
    return hashlib.sha256(canonical_template_bytes(document)).hexdigest()


def _reject_duplicate_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            _fail("$", "duplicate_json_key", f"JSON 对象包含重复键: {key}")
        result[key] = value
    return result


def _reject_json_constant(value: str) -> None:
    _fail("$", "invalid_json_number", f"JSON 不允许非有限数值: {value}")


def load_template_bundle(path: str | Path | None = None) -> TemplateBundle:
    """Load, validate and hash the canonical template document.

    An explicit path must exist. There is no silent fallback to an embedded copy;
    resources/templates.json is the single source of truth.
    """
    source = Path(path).expanduser().resolve() if path is not None else DEFAULT_TEMPLATE_PATH.resolve()
    if not source.is_file():
        raise TemplateLoadError(f"模板文件不存在或不是普通文件: {source}", code="file_not_found")
    try:
        raw = source.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise TemplateLoadError(f"无法读取模板文件 {source}: {exc}", code="read_failed") from exc
    try:
        document = json.loads(
            raw,
            object_pairs_hook=_reject_duplicate_pairs,
            parse_constant=_reject_json_constant,
        )
    except TemplateError:
        raise
    except json.JSONDecodeError as exc:
        raise TemplateLoadError(
            f"模板 JSON 解析失败（第 {exc.lineno} 行第 {exc.colno} 列）: {exc.msg}",
            code="invalid_json",
        ) from exc
    validated = validate_template_document(document)
    return TemplateBundle(
        source_path=source,
        schema_version=TEMPLATE_SCHEMA_VERSION,
        sha256=template_sha256(validated),
        document=validated,
    )


def load_templates(path: str | Path | None = None) -> dict[str, Any]:
    return copy.deepcopy(load_template_bundle(path).document)


def template_by_id(template_id: str, path: str | Path | None = None) -> dict[str, Any]:
    data = load_templates(path)
    for item in data.get("rig_templates", []):
        if item.get("id") == template_id:
            return item
    raise KeyError(f"未知骨架模板: {template_id}")


# Backwards-compatible import-time snapshot for tooling/tests only. Runtime API,
# pipeline, render sound packaging and timeline code must call
# load_templates()/db.sync_template_library() so on-disk runtime edits stay live.
DEFAULT_TEMPLATE_BUNDLE = load_template_bundle(DEFAULT_TEMPLATE_PATH)
TEMPLATE_SHA256 = DEFAULT_TEMPLATE_BUNDLE.sha256
DEFAULT_RESOURCE_LIBRARY = copy.deepcopy(DEFAULT_TEMPLATE_BUNDLE.document)
RIG_TEMPLATES = DEFAULT_RESOURCE_LIBRARY["rig_templates"]
ACTIONS = DEFAULT_RESOURCE_LIBRARY["actions"]
EQUIPMENT = DEFAULT_RESOURCE_LIBRARY["equipment"]
SOCKETS = DEFAULT_RESOURCE_LIBRARY["sockets"]
MOUNTS = DEFAULT_RESOURCE_LIBRARY["mounts"]
SOUNDS = DEFAULT_RESOURCE_LIBRARY["sounds"]
STANDARD_HUMANOID_18 = next(item for item in RIG_TEMPLATES if item["id"] == "standard_humanoid_18")
STANDARD_QUADRUPED_14 = next(item for item in RIG_TEMPLATES if item["id"] == "standard_quadruped_14")
VEHICLE_CHASSIS_4 = next(item for item in RIG_TEMPLATES if item["id"] == "vehicle_chassis_4")
QUADRUPED_ACTIONS = [
    item for item in ACTIONS if "standard_quadruped_14" in item.get("rig_templates", [])
]
