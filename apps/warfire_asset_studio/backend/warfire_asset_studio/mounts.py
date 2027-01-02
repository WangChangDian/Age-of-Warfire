"""P5 mount/vehicle composition: independent quadruped/vehicle rigs, seats and capacity gates."""
from __future__ import annotations

import hashlib
import json
import math
import os
import shutil
import subprocess
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import db
from .config import Settings
from .environment import effective_tool_path
from .glb_inspect import inspect_glb, sha256_file
from .godot_mount_verify import verify_mount_glb
from .importer import import_glb_bytes
from .subprocess_env import blender_script_command, clean_subprocess_env


class MountError(Exception):
    def __init__(self, message: str, *, code: str = "mount_error", status: int = 409, details: Any = None):
        super().__init__(message)
        self.code = code
        self.status = status
        self.details = details


class RiderActionError(MountError):
    """Requested rider action is missing or incompatible with the rider rig."""


class MountVersionSuperseded(MountError):
    """A saved combination cannot silently jump to a newly published mount version."""


VALID_RIDER_POSES = ("cross_saddle", "seated_elephant", "standing_chariot")
WHEELED_MOUNT_TYPES = {"vehicle", "chariot"}
WHEEL_MIN_TURN_DEG = 5.0
WHEEL_AXIS_TOLERANCE_DEG = 5.0
WHEEL_ROLL_RATIO_TOLERANCE = 0.02
WHEEL_SYNC_TOLERANCE_RATIO = 0.01
WHEEL_SYNC_MIN_TOLERANCE_DEG = 0.5
POSE_COMPOSITION_TOLERANCE_DEG = 0.5
GODOT_POSE_SAMPLE_TOLERANCE_DEG = 0.5
PROFILE_SNAPSHOT_SCHEMA_VERSION = 1


def validate_rider_pose(pose: Any, *, rider_name: str = "") -> str:
    """Validate the closed set of composed rider postures."""
    value = str(pose or "").strip()
    label = rider_name or "乘员"
    if value not in VALID_RIDER_POSES:
        raise MountError(
            f"{label} 的骑乘姿态非法: {value or '<empty>'}",
            code="invalid_rider_pose",
            status=400,
            details={"pose": value, "allowed_poses": list(VALID_RIDER_POSES)},
        )
    return value


def validate_rider_action(action: str, available_actions: list[str], *, rider_name: str = "") -> str:
    """Validate and return a requested action against the rider's real GLB clips."""
    available = [str(name) for name in (available_actions or []) if str(name)]
    requested = str(action or "").strip()
    label = rider_name or "乘员"
    if not requested:
        raise RiderActionError(
            f"{label} 缺少要保留的真实动作名称", code="rider_action_required", status=400,
            details={"available_actions": available},
        )
    if not available:
        raise RiderActionError(
            f"{label} 的 GLB 没有可保留的真实动作片段", code="rider_actions_missing", status=409,
            details={"action": requested, "available_actions": available},
        )
    if requested not in available:
        raise RiderActionError(
            f"{label} 没有请求的动作: {requested}", code="rider_action_unavailable", status=409,
            details={"action": requested, "available_actions": available},
        )
    return requested


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _stable_sha256(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def _profile_snapshot(validated: dict[str, Any]) -> dict[str, Any]:
    """Return the semantic profile payload frozen into a compose job.

    Timestamps and other bookkeeping columns are excluded so that re-seeding an
    identical fixture profile does not invalidate a queued job, while any change
    to the declared mount profile or normalized wheel specs does.
    """
    profile = validated.get("mount_profile") or {}
    return {
        "schema": PROFILE_SNAPSHOT_SCHEMA_VERSION,
        "asset_id": str(profile.get("asset_id") or ""),
        "mount_type": str(profile.get("mount_type") or ""),
        "rig_template_id": str(profile.get("rig_template_id") or ""),
        "root_bone": str(profile.get("root_bone") or "root"),
        "seats": profile.get("seats") or [],
        "wheels": profile.get("wheels") or [],
        "fixture": bool(profile.get("fixture")),
        "limitations": profile.get("limitations") or [],
        "wheel_specs": validated.get("wheel_specs") or [],
        "wheeled_mount": bool(validated.get("wheeled_mount")),
    }


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _decode(row: Any) -> Any:
    return db._decode_json_fields(dict(row))


def _fixture_catalog(settings: Settings) -> dict[str, Any]:
    path = settings.app_root / "resources" / "mount_fixtures" / "catalog.json"
    if not path.is_file():
        raise MountError("缺少挂载夹具清单 catalog.json", code="fixture_catalog_missing", status=500)
    return json.loads(path.read_text(encoding="utf-8"))


def _version_info(
    settings: Settings,
    asset_id: str,
    version_name: str | None = None,
    *,
    missing_code: str = "version_not_found",
    label: str = "资产",
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    asset = db.get_asset(settings, asset_id)
    if not asset:
        raise MountError("资产不存在", code="asset_not_found", status=404)
    if version_name:
        version = db.get_version(settings, asset_id, version_name)
        if version is None:
            raise MountError(
                f"{label}指定版本不存在: {version_name}", code=missing_code, status=409,
                details={"asset_id": asset_id, "version": version_name},
            )
    else:
        version = None
        if asset.get("latest_version"):
            version = db.get_version(settings, asset_id, asset["latest_version"])
        if version is None:
            version = db.source_version(settings, asset_id)
    if not version or not version.get("glb_path") or not Path(version["glb_path"]).is_file():
        raise MountError(f"资产没有可用 GLB 版本: {asset['name']}", code="missing_version", status=409)
    manifest: dict[str, Any] = {}
    for candidate in (version.get("manifest_path"), version.get("report_path")):
        if candidate and Path(candidate).is_file():
            try:
                raw = json.loads(Path(candidate).read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    manifest = raw
                    break
            except Exception:  # noqa: BLE001
                pass
    inspection = manifest.get("inspection") if isinstance(manifest.get("inspection"), dict) else None
    if not inspection:
        try:
            inspection = inspect_glb(version["glb_path"])
        except Exception:  # noqa: BLE001
            inspection = {}
    return asset, _decode(version), {"manifest": manifest, "inspection": inspection}


def _terminal_composed_asset(version: dict[str, Any], inspection: dict[str, Any]) -> bool:
    """Return whether a source version is a terminal multi-armature composition.

    New imports carry the inspector decision in the manifest. Older manifests
    may predate that field, so re-inspect the actual GLB instead of assuming it
    is a normal single-armature input.
    """
    rig = inspection.get("rig") if isinstance(inspection, dict) else None
    if isinstance(rig, dict) and "terminal_multi_skin_assembly" in rig:
        return bool(rig.get("terminal_multi_skin_assembly"))
    raw = str(version.get("glb_path") or "").strip()
    if not raw or not Path(raw).is_file():
        return False
    try:
        fresh = inspect_glb(raw)
    except Exception:  # noqa: BLE001
        return False
    return bool(((fresh.get("rig") or {}).get("terminal_multi_skin_assembly")))


def _assert_not_terminal_composed(
    asset: dict[str, Any],
    version: dict[str, Any],
    inspection: dict[str, Any],
    *,
    role: str,
) -> None:
    if not _terminal_composed_asset(version, inspection):
        return
    raise MountError(
        f"{role} {asset.get('name') or asset.get('id') or ''} 是终态多骨架组合产物（rest_metadata=missing），"
        "不能再次作为坐骑/载具或乘员输入继续组合或派生；请回到组成前的单骨架资产重新处理",
        code="terminal_multi_armature",
        status=409,
        details={
            "asset_id": asset.get("id"),
            "version": version.get("version"),
            "role": role,
            "derivation_policy": "composed_multi_armature_terminal",
        },
    )


def _upsert_profile(
    settings: Settings,
    *,
    asset_id: str,
    mount_type: str,
    rig_template_id: str,
    root_bone: str,
    seats: list[dict[str, Any]],
    wheels: list[dict[str, Any]],
    fixture: bool,
    limitations: list[str],
) -> None:
    try:
        asset, version, data = _version_info(settings, asset_id)
    except MountError as exc:
        # Profile registration historically supports a versionless asset
        # (the later combination/compose path still requires a real GLB).
        if exc.code != "missing_version":
            raise
    else:
        _assert_not_terminal_composed(
            asset, version, data.get("inspection") or {}, role="坐骑/载具",
        )
    wheeled_profile = str(mount_type or "").strip().lower() in WHEELED_MOUNT_TYPES
    if wheels is None:
        wheels = []
    if not isinstance(wheels, list):
        raise MountError("轮轴配置 wheels 必须是数组", code="invalid_wheel_config", status=409)
    if not wheels:
        if wheeled_profile:
            raise MountError(
                "vehicle/chariot 必须配置非空 wheels，空轮轴配置不能通过门禁",
                code="wheel_config_required", status=409,
            )
    else:
        seen_wheel_bones: set[str] = set()
        sides: set[str] = set()
        for index, raw in enumerate(wheels):
            if not isinstance(raw, dict):
                raise MountError(
                    f"第 {index + 1} 个轮轴配置格式非法", code="invalid_wheel_config", status=409,
                )
            bone = str(raw.get("bone") or "").strip()
            side = str(raw.get("side") or "").strip().upper()
            if not bone:
                raise MountError(
                    f"第 {index + 1} 个轮轴配置缺少 bone", code="invalid_wheel_config", status=409,
                )
            if bone in seen_wheel_bones:
                raise MountError(f"轮轴骨骼重复配置: {bone}", code="duplicate_wheel_bone", status=409)
            seen_wheel_bones.add(bone)
            if side not in {"L", "R"}:
                raise MountError(
                    f"轮轴 {bone} 的 side 必须显式填写 L/R", code="invalid_wheel_config", status=409,
                    details={"bone": bone, "side": side},
                )
            sides.add(side)
        if len(wheels) >= 2 and sides != {"L", "R"}:
            raise MountError(
                "多个轮轴必须同时包含显式左轮(L)和右轮(R)", code="invalid_wheel_config", status=409,
                details={"sides": sorted(sides)},
            )
    now = _now()
    with db.get_conn(settings) as conn:
        conn.execute(
            "INSERT INTO mount_profiles(asset_id, mount_type, rig_template_id, root_bone, seats_json, wheels_json, fixture, limitations_json, created_at, updated_at) "
            "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(asset_id) DO UPDATE SET mount_type=excluded.mount_type, rig_template_id=excluded.rig_template_id, "
            "root_bone=excluded.root_bone, seats_json=excluded.seats_json, wheels_json=excluded.wheels_json, fixture=excluded.fixture, limitations_json=excluded.limitations_json, updated_at=excluded.updated_at",
            (asset_id, mount_type, rig_template_id, root_bone, _json(seats), _json(wheels), 1 if fixture else 0, _json(limitations), now, now),
        )
        conn.commit()


def _profile_rows(settings: Settings) -> list[dict[str, Any]]:
    with db.get_conn(settings) as conn:
        rows = conn.execute("SELECT * FROM mount_profiles ORDER BY fixture DESC, mount_type, asset_id").fetchall()
    result = []
    for row in rows:
        item = db._decode_json_fields(dict(row))
        item["seats"] = item.pop("seats", item.pop("seats_json", [])) if "seats_json" in item else item.get("seats", [])
        # Normalize JSON fields that were decoded before we popped them.
        if isinstance(item.get("seats"), str):
            item["seats"] = json.loads(item["seats"])
        if isinstance(item.get("wheels"), str):
            item["wheels"] = json.loads(item["wheels"])
        if isinstance(item.get("limitations"), str):
            item["limitations"] = json.loads(item["limitations"])
        result.append(item)
    return result


def bootstrap_fixtures(settings: Settings) -> dict[str, Any]:
    catalog = _fixture_catalog(settings)
    fixture_dir = settings.app_root / "resources" / "mount_fixtures"
    for fixture in catalog.get("fixtures") or []:
        glb = fixture_dir / fixture["glb"]
        if not glb.is_file():
            raise MountError(f"开发夹具缺失: {glb}", code="fixture_missing", status=500)
        res = import_glb_bytes(
            settings, glb.read_bytes(), filename=fixture["glb"], name=fixture["name"],
            kind=fixture["kind"], civilization="开发夹具", unit_type=fixture["mount_type"],
            tags=["development_fixture", "p5", "mount_fixture", fixture["mount_type"]],
        )
        asset_id = res["asset"]["id"]
        _upsert_profile(
            settings, asset_id=asset_id, mount_type=fixture["mount_type"],
            rig_template_id=fixture["rig_template_id"], root_bone=fixture.get("root_bone", "root"),
            seats=fixture.get("seats") or [], wheels=fixture.get("wheels") or [],
            fixture=True, limitations=fixture.get("limitations") or [],
        )
    rider_glb = settings.handoff_root / "examples" / "mannequin_rig.glb"
    if rider_glb.is_file():
        import_glb_bytes(
            settings, rider_glb.read_bytes(), filename="rider_fixture.glb", name="骑手测试人形（开发夹具）",
            kind="unit", civilization="开发夹具", unit_type="rider_fixture",
            tags=["development_fixture", "p5", "rider_fixture"],
        )
    return list_catalog(settings)


def list_catalog(settings: Settings) -> dict[str, Any]:
    mounts: list[dict[str, Any]] = []
    for profile in _profile_rows(settings):
        try:
            asset, version, data = _version_info(settings, profile["asset_id"], asset_id_latest(settings, profile["asset_id"]))
        except MountError:
            continue
        inspection = data["inspection"]
        rig = inspection.get("rig") or {}
        if rig.get("terminal_multi_skin_assembly"):
            continue
        mounts.append({
            "asset_id": asset["id"], "name": asset["name"], "kind": asset["kind"],
            "mount_type": profile["mount_type"], "rig_template_id": profile["rig_template_id"],
            "root_bone": profile.get("root_bone", "root"), "seats": profile.get("seats") or [],
            "capacity": len(profile.get("seats") or []), "wheels": profile.get("wheels") or [],
            "fixture": bool(profile.get("fixture")), "limitations": profile.get("limitations") or [],
            "latest_version": version["version"], "rig": rig,
            "glb_url": f"/api/assets/{asset['id']}/versions/{version['version']}/file",
            "has_skin": bool(rig.get("has_skin")), "tags": asset.get("tags") or [],
        })
    # Rider candidates are all rigged non-mount assets.
    riders: list[dict[str, Any]] = []
    with db.get_conn(settings) as conn:
        rows = conn.execute("SELECT * FROM assets WHERE kind IN ('humanoid','unit','character') ORDER BY updated_at DESC").fetchall()
    for row in rows:
        asset = db._decode_json_fields(dict(row))
        try:
            _, version, data = _version_info(settings, asset["id"], asset.get("latest_version"))
        except MountError:
            continue
        rig = (data["inspection"].get("rig") or {})
        if rig.get("terminal_multi_skin_assembly"):
            continue
        if not rig.get("has_skin"):
            continue
        names = set(rig.get("joint_names") or [])
        if not {"hips", "spine", "thigh.L", "thigh.R"}.issubset(names):
            continue
        if "root" in names and "spine" in names and "hips" not in names:
            continue
        clips = (data["inspection"].get("animations") or {}).get("names") or []
        riders.append({
            "asset_id": asset["id"], "name": asset["name"], "kind": asset["kind"],
            "latest_version": version["version"], "rig": rig, "actions": clips,
            "glb_url": f"/api/assets/{asset['id']}/versions/{version['version']}/file",
            "tags": asset.get("tags") or [],
        })
    return {"mounts": mounts, "riders": riders, "fixture_catalog_ready": bool(mounts)}


def asset_id_latest(settings: Settings, asset_id: str) -> str | None:
    asset = db.get_asset(settings, asset_id)
    return asset.get("latest_version") if asset else None


def _profile(settings: Settings, asset_id: str) -> dict[str, Any] | None:
    with db.get_conn(settings) as conn:
        row = conn.execute("SELECT * FROM mount_profiles WHERE asset_id=?", (asset_id,)).fetchone()
    if not row:
        return None
    item = db._decode_json_fields(dict(row))
    # _decode_json_fields turns seats_json into seats, wheels_json into wheels, limitations_json -> limitations
    if isinstance(item.get("seats"), str):
        item["seats"] = json.loads(item["seats"])
    if isinstance(item.get("wheels"), str):
        item["wheels"] = json.loads(item["wheels"])
    if isinstance(item.get("limitations"), str):
        item["limitations"] = json.loads(item["limitations"])
    return item


def validate_combination(
    settings: Settings,
    *,
    mount_asset_id: str,
    riders: list[dict[str, Any]] | None,
    options: dict[str, Any] | None = None,
    mount_version: str | None = None,
    require_current_mount_version: bool = False,
) -> dict[str, Any]:
    profile = _profile(settings, mount_asset_id)
    if not profile:
        raise MountError("该资产没有坐骑/载具配置；请先注册挂载档案或选择开发夹具", code="mount_profile_missing", status=409)
    if options and options.get("root_motion_suppressed") is False:
        raise MountError("骑乘组合必须抑制乘员重复根位移，root_motion_suppressed 不能为 false", code="root_motion_must_be_suppressed", status=400)
    mount_asset, mount_version_row, mount_data = _version_info(
        settings, mount_asset_id, mount_version,
        missing_code="mount_version_missing", label="坐骑/载具",
    )
    _assert_not_terminal_composed(
        mount_asset, mount_version_row, mount_data.get("inspection") or {}, role="坐骑/载具",
    )
    latest_mount_version = mount_asset.get("latest_version")
    mount_version_superseded = bool(
        mount_version and latest_mount_version and str(latest_mount_version) != str(mount_version)
    )
    if mount_version_superseded and require_current_mount_version:
        raise MountVersionSuperseded(
            f"坐骑/载具已发布新版本 {latest_mount_version}，组合锁定版本为 {mount_version}；"
            "请显式更新组合版本或新建组合，不能静默漂移",
            code="mount_version_superseded", status=409,
            details={
                "mount_asset_id": mount_asset_id,
                "locked_version": mount_version,
                "latest_version": latest_mount_version,
            },
        )
    mount_rig = mount_data["inspection"].get("rig") or {}
    if not mount_rig.get("has_skin"):
        raise MountError("坐骑/载具版本缺少骨架与蒙皮", code="mount_rig_missing", status=409)
    bone_names = set(mount_rig.get("joint_names") or [])
    raw_wheels = profile.get("wheels")
    if raw_wheels is None:
        raw_wheels = []
    if not isinstance(raw_wheels, list):
        raise MountError("挂载轮轴配置 wheels 必须是数组", code="invalid_wheel_config", status=409)
    wheeled_mount = (
        str(profile.get("mount_type") or "").strip().lower() in WHEELED_MOUNT_TYPES
        or str(mount_asset.get("kind") or "").strip().lower() in WHEELED_MOUNT_TYPES
    )
    wheel_specs: list[dict[str, Any]] = []
    seen_wheels: set[str] = set()
    for index, raw_wheel in enumerate(raw_wheels):
        if not isinstance(raw_wheel, dict):
            raise MountError(
                f"第 {index + 1} 个轮轴配置格式非法", code="invalid_wheel_config", status=409,
                details={"index": index, "wheel": raw_wheel},
            )
        wheel_bone = str(raw_wheel.get("bone") or "").strip()
        if not wheel_bone:
            raise MountError(
                f"第 {index + 1} 个轮轴配置缺少 bone", code="invalid_wheel_config", status=409,
                details={"index": index, "wheel": raw_wheel},
            )
        if wheel_bone in seen_wheels:
            raise MountError(
                f"轮轴骨骼重复配置: {wheel_bone}", code="duplicate_wheel_bone", status=409,
                details={"bone": wheel_bone},
            )
        seen_wheels.add(wheel_bone)
        side = str(raw_wheel.get("side") or "").strip().upper()
        if side not in {"", "L", "R"}:
            raise MountError(
                f"轮轴 {wheel_bone} 的 side 只能为 L/R", code="invalid_wheel_config", status=409,
                details={"bone": wheel_bone, "side": side},
            )
        spec = dict(raw_wheel)
        spec["bone"] = wheel_bone
        spec["side"] = side
        if raw_wheel.get("radius") is not None:
            try:
                radius = float(raw_wheel["radius"])
            except (TypeError, ValueError) as exc:
                raise MountError(
                    f"轮轴 {wheel_bone} 的 radius 非数值", code="invalid_wheel_config", status=409,
                    details={"bone": wheel_bone, "radius": raw_wheel.get("radius")},
                ) from exc
            if not math.isfinite(radius) or radius <= 0.0:
                raise MountError(
                    f"轮轴 {wheel_bone} 的 radius 必须为正数", code="invalid_wheel_config", status=409,
                    details={"bone": wheel_bone, "radius": radius},
                )
            spec["radius"] = radius
        wheel_specs.append(spec)
    if wheeled_mount and not wheel_specs:
        raise MountError(
            "vehicle/chariot 必须配置非空 wheels，空轮轴配置不能通过门禁",
            code="wheel_config_required", status=409,
            details={"mount_type": profile.get("mount_type"), "asset_kind": mount_asset.get("kind")},
        )
    if wheel_specs:
        missing_sides = [str(spec["bone"]) for spec in wheel_specs if str(spec.get("side") or "") not in {"L", "R"}]
        if missing_sides:
            raise MountError(
                "轮轴必须显式标注 side=L/R: " + ", ".join(missing_sides),
                code="invalid_wheel_config", status=409,
                details={"bones": missing_sides},
            )
        side_values = {str(spec.get("side") or "") for spec in wheel_specs}
        if len(wheel_specs) >= 2 and side_values != {"L", "R"}:
            raise MountError(
                "多个轮轴必须同时包含显式左轮(L)和右轮(R)",
                code="invalid_wheel_config", status=409,
                details={"sides": sorted(side_values)},
            )
    required_mount_bones = {str(profile.get("root_bone") or "root")}
    if wheeled_mount:
        required_mount_bones.add("chassis")
    else:
        required_mount_bones.update({"spine", "neck", "head"})
    required_mount_bones.update(str(wheel["bone"]) for wheel in wheel_specs)
    missing_bones = sorted(required_mount_bones - bone_names)
    if missing_bones:
        raise MountError(f"坐骑/载具骨架缺少必要骨骼: {', '.join(missing_bones)}", code="mount_rig_incompatible", status=409)
    rider_list = list(riders or [])
    seats = list(profile.get("seats") or [])
    if len(rider_list) > 2:
        raise MountError("单个骑乘/载具组合最多允许 2 名乘员，第三名乘员已拒绝", code="max_two_riders", status=409)
    if len(rider_list) > len(seats):
        raise MountError(f"该载具只有 {len(seats)} 个座位，已满员，不能继续添加乘员", code="mount_full", status=409)
    seat_map = {str(s["id"]): s for s in seats}
    seen_seats: set[str] = set()
    normalized: list[dict[str, Any]] = []
    for raw in rider_list:
        if not isinstance(raw, dict):
            raise MountError("乘员项格式非法", code="invalid_rider", status=400)
        seat_id = str(raw.get("seat_id") or "")
        if seat_id not in seat_map:
            raise MountError(f"不存在的座位: {seat_id}", code="seat_not_found", status=409)
        if seat_id in seen_seats:
            raise MountError(f"座位已被占用: {seat_id}", code="seat_occupied", status=409)
        seen_seats.add(seat_id)
        rider_asset_id = str(raw.get("asset_id") or "")
        if not rider_asset_id:
            raise MountError("乘员缺少资产 ID", code="invalid_rider", status=400)
        if rider_asset_id == mount_asset_id:
            raise MountError("坐骑/载具资产不能同时作为自己的乘员", code="self_rider", status=409)
        requested_version = raw.get("version") or raw.get("rider_version")
        rider_asset, rider_version, rider_data = _version_info(
            settings, rider_asset_id, requested_version,
            missing_code="rider_version_missing", label="乘员",
        )
        _assert_not_terminal_composed(
            rider_asset, rider_version, rider_data.get("inspection") or {}, role="乘员",
        )
        rider_rig = rider_data["inspection"].get("rig") or {}
        if not rider_rig.get("has_skin"):
            raise MountError(f"乘员 {rider_asset['name']} 的指定版本没有骨架，不能骑乘", code="rider_rig_missing", status=409)
        rider_bones = set(rider_rig.get("joint_names") or [])
        if not {"hips", "spine", "thigh.L", "thigh.R"}.issubset(rider_bones):
            raise MountError(f"乘员 {rider_asset['name']} 不是兼容人形骨架", code="rider_rig_incompatible", status=409)
        if rider_bones == bone_names or ({"leg_FL_upper", "leg_FR_upper"} & rider_bones):
            raise MountError("乘员不能是四足骨架资产", code="rider_is_quadruped", status=409)
        animation_data = rider_data["inspection"].get("animations") or {}
        raw_actions = animation_data.get("names")
        if not raw_actions:
            raw_actions = [
                item.get("name") for item in (animation_data.get("items") or [])
                if isinstance(item, dict) and item.get("name")
            ]
        actions = [str(name) for name in (raw_actions or []) if str(name)]
        if "action" in raw:
            requested_action = str(raw.get("action") or "")
        else:
            requested_action = actions[0] if actions else ""
        action = validate_rider_action(requested_action, actions, rider_name=f"乘员 {rider_asset['name']}")
        pose_source = raw.get("pose")
        if pose_source in (None, ""):
            pose_source = seat_map[seat_id].get("pose")
        if pose_source in (None, ""):
            pose_source = "cross_saddle"
        pose = validate_rider_pose(pose_source, rider_name=f"乘员 {rider_asset['name']}")
        normalized.append({
            "seat_id": seat_id, "seat_bone": seat_map[seat_id].get("bone") or "spine",
            "asset_id": rider_asset_id, "asset_name": rider_asset["name"], "version": rider_version["version"],
            "glb_path": rider_version["glb_path"], "action": action, "available_actions": actions,
            "pose": pose, "upper_body_only": True, "root_motion_suppressed": True,
        })
    opt = dict(options or {})
    opt["root_motion_suppressed"] = True
    if opt.get("turn_sync") is False:
        raise MountError(
            "组合整体转向与座位/乘员同步不能关闭",
            code="turn_sync_required",
            status=400,
        )
    opt["turn_sync"] = True
    if wheeled_mount:
        if opt.get("wheel_sync") is False:
            raise MountError(
                "vehicle/chariot 的 wheel_sync 不能关闭",
                code="wheel_sync_required", status=400,
            )
        opt["wheel_sync"] = True
    else:
        opt.setdefault("wheel_sync", bool(wheel_specs))
    return {
        "mount_asset": mount_asset,
        "mount_version": mount_version_row,
        "mount_version_locked": bool(mount_version),
        "mount_version_superseded": mount_version_superseded,
        "mount_latest_version": latest_mount_version,
        "mount_profile": profile,
        "mount_bones": bone_names,
        "wheel_specs": wheel_specs,
        "wheeled_mount": wheeled_mount,
        "riders": normalized,
        "options": opt,
    }


def _combination_row(settings: Settings, combo_id: str) -> dict[str, Any] | None:
    with db.get_conn(settings) as conn:
        row = conn.execute("SELECT * FROM mount_combinations WHERE id=?", (combo_id,)).fetchone()
    return db._decode_json_fields(dict(row)) if row else None


def _combo_public(settings: Settings, row: dict[str, Any]) -> dict[str, Any]:
    item = dict(row)
    riders = item.get("riders") or []
    if isinstance(riders, str):
        riders = json.loads(riders)
    options = item.get("options") or {}
    if isinstance(options, str):
        options = json.loads(options)
    enriched_riders = []
    for rider in riders:
        asset = db.get_asset(settings, rider.get("asset_id")) if rider.get("asset_id") else None
        enriched_riders.append({
            **rider,
            "asset_name": asset.get("name") if asset else rider.get("asset_name"),
            "glb_url": f"/api/assets/{rider['asset_id']}/versions/{rider['version']}/file" if rider.get("asset_id") and rider.get("version") else None,
        })
    mount = db.get_asset(settings, item.get("mount_asset_id")) if item.get("mount_asset_id") else None
    profile = _profile(settings, item.get("mount_asset_id")) if item.get("mount_asset_id") else None
    preview_path = item.get("preview_glb_path")
    locked_mount_version = item.get("mount_version")
    latest_mount_version = mount.get("latest_version") if mount else None
    mount_version_superseded = bool(
        locked_mount_version and latest_mount_version and str(locked_mount_version) != str(latest_mount_version)
    )
    return {
        "id": item["id"], "name": item["name"], "mount_asset_id": item["mount_asset_id"],
        "mount_version": locked_mount_version, "mount_version_locked": bool(locked_mount_version),
        "mount_latest_version": latest_mount_version, "mount_version_superseded": mount_version_superseded,
        "mount_name": mount.get("name") if mount else None,
        "mount_type": profile.get("mount_type") if profile else None,
        "capacity": len(profile.get("seats") or []) if profile else 0,
        "seats": profile.get("seats") if profile else [], "wheels": profile.get("wheels") if profile else [],
        "riders": enriched_riders, "rider_count": len(enriched_riders), "options": options,
        "state": item.get("state", "draft"), "job_id": item.get("job_id"),
        "preview_ready": bool(preview_path and Path(preview_path).is_file()),
        "terminal_output": bool(preview_path and Path(preview_path).is_file()),
        "derivation_allowed": False,
        "derivation_policy": "composed_multi_armature_terminal",
        "rest_metadata_status": "missing" if preview_path and Path(preview_path).is_file() else None,
        "preview_url": f"/api/mounts/combinations/{item['id']}/file" if preview_path and Path(preview_path).is_file() else None,
        "report_url": f"/api/mounts/combinations/{item['id']}/report" if item.get("report_path") and Path(item["report_path"]).is_file() else None,
        "error_message": item.get("error_message"),
        "created_at": item.get("created_at"), "updated_at": item.get("updated_at"),
    }


def get_combination(settings: Settings, combo_id: str) -> dict[str, Any]:
    row = _combination_row(settings, combo_id)
    if not row:
        raise MountError("骑乘组合不存在", code="not_found", status=404)
    return _combo_public(settings, row)


def list_combinations(settings: Settings) -> list[dict[str, Any]]:
    with db.get_conn(settings) as conn:
        rows = conn.execute("SELECT * FROM mount_combinations ORDER BY updated_at DESC").fetchall()
    return [_combo_public(settings, db._decode_json_fields(dict(row))) for row in rows]


def create_combination(settings: Settings, *, name: str, mount_asset_id: str, riders: list[dict[str, Any]] | None = None, options: dict[str, Any] | None = None) -> dict[str, Any]:
    validated = validate_combination(settings, mount_asset_id=mount_asset_id, riders=riders, options=options)
    combo_id = db.new_id("combo")
    now = _now()
    mount_version = validated["mount_version"]
    with db.get_conn(settings) as conn:
        conn.execute(
            "INSERT INTO mount_combinations(id, name, mount_asset_id, mount_version, riders_json, options_json, state, created_at, updated_at) "
            "VALUES(?, ?, ?, ?, ?, ?, 'draft', ?, ?)",
            (combo_id, name.strip() or "未命名骑乘组合", mount_asset_id, mount_version["version"], _json(validated["riders"]), _json(validated["options"]), now, now),
        )
        conn.commit()
    return get_combination(settings, combo_id)


def update_combination(settings: Settings, combo_id: str, field_patch: dict[str, Any]) -> dict[str, Any]:
    row = _combination_row(settings, combo_id)
    if not row:
        raise MountError("骑乘组合不存在", code="not_found", status=404)
    name = str(field_patch.get("name", row["name"]))
    mount_asset_id = str(field_patch.get("mount_asset_id", row["mount_asset_id"]))
    riders = field_patch.get("riders", row.get("riders") or [])
    options = field_patch.get("options", row.get("options") or {})
    explicit_mount_version = str(field_patch.get("mount_version") or "").strip() or None
    mount_changed = mount_asset_id != str(row.get("mount_asset_id") or "")
    saved_mount_version = str(row.get("mount_version") or "").strip() or None
    if explicit_mount_version:
        # An explicit version is an intentional re-validation/pin. It may be an
        # older or newer published version, but never an implicit latest lookup.
        validated = validate_combination(
            settings, mount_asset_id=mount_asset_id, riders=riders, options=options,
            mount_version=explicit_mount_version, require_current_mount_version=False,
        )
    elif mount_changed:
        validated = validate_combination(settings, mount_asset_id=mount_asset_id, riders=riders, options=options)
    else:
        validated = validate_combination(
            settings, mount_asset_id=mount_asset_id, riders=riders, options=options,
            mount_version=saved_mount_version,
            require_current_mount_version=bool(saved_mount_version),
        )
    now = _now()
    with db.get_conn(settings) as conn:
        conn.execute(
            "UPDATE mount_combinations SET name=?, mount_asset_id=?, mount_version=?, riders_json=?, options_json=?, state='draft', job_id=NULL, "
            "preview_glb_path=NULL, report_path=NULL, error_message=NULL, updated_at=? WHERE id=?",
            (name.strip() or row["name"], mount_asset_id, validated["mount_version"]["version"], _json(validated["riders"]), _json(validated["options"]), now, combo_id),
        )
        conn.commit()
    return get_combination(settings, combo_id)


def delete_combination(settings: Settings, combo_id: str) -> None:
    with db.get_conn(settings) as conn:
        cur = conn.execute("DELETE FROM mount_combinations WHERE id=?", (combo_id,))
        conn.commit()
        if cur.rowcount == 0:
            raise MountError("骑乘组合不存在", code="not_found", status=404)


def _fsync_file(path: Path) -> None:
    with path.open("rb") as handle:
        os.fsync(handle.fileno())


def _fsync_dir(path: Path) -> None:
    try:
        descriptor = os.open(path, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(descriptor)
    except OSError:
        pass
    finally:
        os.close(descriptor)


def _write_release_staging(
    staging_dir: Path,
    release_dir: Path,
    files: dict[str, Path],
    manifest: dict[str, Any],
) -> None:
    """Populate an immutable release staging directory and atomically expose it."""
    staging_dir.mkdir(parents=True, exist_ok=False)
    for name, source in files.items():
        destination = staging_dir / name
        shutil.copy2(source, destination)
        _fsync_file(destination)
    manifest_path = staging_dir / "release_manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    _fsync_file(manifest_path)
    _fsync_dir(staging_dir)
    staging_dir.rename(release_dir)
    _fsync_dir(release_dir.parent)


def _publish_release_bundle(
    settings: Settings,
    *,
    combo_id: str,
    job_id: str,
    files: dict[str, Path],
) -> dict[str, Any]:
    """Publish immutable files under a unique release directory; never replace old files."""
    for name, source in files.items():
        if Path(name).name != name or not source.is_file():
            raise RuntimeError(f"发布输入无效: {name}={source}")
    combo_root = settings.workspace_root / "combinations" / combo_id
    releases_dir = combo_root / "releases"
    releases_dir.mkdir(parents=True, exist_ok=True)
    release_id = f"{job_id}-{uuid.uuid4().hex[:12]}"
    release_dir = releases_dir / release_id
    staging_dir = combo_root / f".publish-{release_id}.tmp"
    manifest = {
        "schema_version": 1,
        "combination_id": combo_id,
        "job_id": job_id,
        "release_id": release_id,
        "files": [
            {"name": name, "source_name": source.name, "sha256": sha256_file(source), "bytes": source.stat().st_size}
            for name, source in sorted(files.items())
        ],
        "created_at": _now(),
    }
    try:
        _write_release_staging(staging_dir, release_dir, files, manifest)
    except Exception:
        if staging_dir.exists():
            shutil.rmtree(staging_dir, ignore_errors=True)
        raise
    return {
        "release_id": release_id,
        "release_dir": release_dir,
        "manifest_path": release_dir / "release_manifest.json",
        "paths": {name: release_dir / name for name in files},
    }


def _validate_wheel_verification(
    report: dict[str, Any],
    wheel_specs: list[dict[str, Any]],
    *,
    source: str,
    require_rolling: bool = True,
) -> None:
    """Require every rolling action to satisfy axis/direction/ratio/sync gates."""
    expected_bones = [str(spec["bone"]) for spec in wheel_specs]
    if not expected_bones:
        return
    def wheel_radius(spec: dict[str, Any]) -> float:
        try:
            radius = float(spec.get("radius") or 1.0)
            if math.isfinite(radius) and radius > 0.0:
                return radius
        except (TypeError, ValueError):
            pass
        return 1.0

    reference_bone = expected_bones[0]
    expected_pairs: dict[str, float] = {}
    for spec in wheel_specs[1:]:
        expected_pairs[f"{spec['bone']}|{reference_bone}"] = wheel_radius(wheel_specs[0]) / wheel_radius(spec)
    verification = report.get("wheel_verification")
    if not isinstance(verification, dict):
        raise RuntimeError(f"{source} 轮轴验收缺少 wheel_verification 证据")
    errors = [str(item) for item in (verification.get("errors") or []) if str(item)]
    fail_reasons: list[str] = []
    sides = [str(spec.get("side") or "").upper() for spec in wheel_specs]
    if any(side not in {"L", "R"} for side in sides):
        fail_reasons.append("轮轴配置 side 未显式标注 L/R")
    elif len(expected_bones) >= 2 and set(sides) != {"L", "R"}:
        fail_reasons.append("多个轮轴必须同时包含左轮(L)和右轮(R)")
    if not verification.get("ok"):
        fail_reasons.append("联合门禁未通过")
    action = str(verification.get("action") or "").strip()
    if not action:
        fail_reasons.append("缺少统一轮轴动作")
    if verification.get("all_wheels_same_action") is not True:
        fail_reasons.append("左右轮轴必须来自同一动作")
    if verification.get("axis_consistent") is not True:
        fail_reasons.append("轮轴旋转轴不一致")
    if verification.get("direction_consistent") is not True:
        fail_reasons.append("轮轴滚动方向不一致")
    if verification.get("roll_ratio_ok") is not True:
        fail_reasons.append("左右轮滚动比不合格")
    if verification.get("sync_ok") is not True:
        fail_reasons.append("左右轮逐帧同步不合格")
    try:
        sample_count = int(verification.get("sample_count") or 0)
    except (TypeError, ValueError):
        sample_count = 0
    if sample_count < 2:
        fail_reasons.append(f"轮轴采样数不足: {sample_count}")
    try:
        sync_max = float(verification.get("sync_max_error_deg"))
        sync_tolerance = float(verification.get("sync_tolerance_deg"))
        if not math.isfinite(sync_max) or not math.isfinite(sync_tolerance):
            raise ValueError
        if sync_tolerance < 0.0 or sync_max > sync_tolerance + 1e-6:
            fail_reasons.append(f"同步误差超限: {sync_max:.5f} > {sync_tolerance:.5f}")
    except (TypeError, ValueError):
        fail_reasons.append("缺少有效同步误差证据")
    wheel_totals: dict[str, float] = {}

    wheels = verification.get("wheels")
    if not isinstance(wheels, dict) or set(wheels) != set(expected_bones):
        fail_reasons.append("轮轴证据清单与 wheels 配置不一致")
        wheels = wheels if isinstance(wheels, dict) else {}
    for bone in expected_bones:
        evidence = wheels.get(bone)
        if not isinstance(evidence, dict):
            fail_reasons.append(f"{bone} 缺少轮轴逐帧证据")
            continue
        evidence_action = str(evidence.get("action") or evidence.get("clip") or "").strip()
        if action and evidence_action != action:
            fail_reasons.append(f"{bone} 动作不一致: {evidence_action or '<empty>'} != {action}")
        try:
            total = float(evidence.get("total_turn_deg"))
        except (TypeError, ValueError):
            total = 0.0
        if not math.isfinite(total) or total < WHEEL_MIN_TURN_DEG:
            fail_reasons.append(f"{bone} 旋转不足: {total}")
        wheel_totals[bone] = total
        spec_side = str(next((spec.get("side") for spec in wheel_specs if str(spec["bone"]) == bone), "") or "").upper()
        evidence_side = str(evidence.get("side") or "").upper()
        if spec_side in {"L", "R"} and evidence_side != spec_side:
            fail_reasons.append(f"{bone} 轮轴 side 与配置不一致: {evidence_side or '<empty>'} != {spec_side}")
        try:
            signed_total = float(evidence.get("signed_turn_deg"))
            direction_flag = int(evidence.get("direction"))
        except (TypeError, ValueError):
            fail_reasons.append(f"{bone} 缺少滚动方向数值证据")
        else:
            if not math.isfinite(signed_total):
                fail_reasons.append(f"{bone} 滚动方向数值非有限值")
            else:
                expected_direction = 1 if signed_total >= 0.0 else -1
                if direction_flag not in {1, -1} or direction_flag != expected_direction:
                    fail_reasons.append(f"{bone} 滚动方向数值与方向标记不一致")
        axis = evidence.get("axis")
        if not isinstance(axis, list) or len(axis) != 3:
            fail_reasons.append(f"{bone} 旋转轴向量缺失")
        else:
            try:
                axis_vec = [float(value) for value in axis]
                norm = math.sqrt(sum(value * value for value in axis_vec))
                if not all(math.isfinite(value) for value in axis_vec) or not (0.99 <= norm <= 1.01):
                    fail_reasons.append(f"{bone} 旋转轴向量未归一化: norm={norm}")
            except (TypeError, ValueError):
                fail_reasons.append(f"{bone} 旋转轴向量非数值")
        try:
            max_dev = float(evidence.get("axis_max_deviation_deg"))
            if not math.isfinite(max_dev) or max_dev > WHEEL_AXIS_TOLERANCE_DEG + 1e-6:
                fail_reasons.append(f"{bone} 旋转轴偏移过大: {max_dev}")
        except (TypeError, ValueError):
            fail_reasons.append(f"{bone} 缺少旋转轴偏移证据")
        if evidence.get("axis_consistent") is not True:
            fail_reasons.append(f"{bone} 旋转轴未保持一致")
        if evidence.get("direction_consistent") is not True:
            fail_reasons.append(f"{bone} 滚动方向未保持一致")
        try:
            evidence_samples = int(evidence.get("sample_count") or 0)
        except (TypeError, ValueError):
            evidence_samples = 0
        if evidence_samples != sample_count:
            fail_reasons.append(f"{bone} 采样数不一致: {evidence_samples} != {sample_count}")

    top_level = report.get("wheel_rotation_deg")
    if not isinstance(top_level, dict) or set(top_level) != set(expected_bones):
        fail_reasons.append("顶层 wheel_rotation_deg 与 wheels 配置不一致")
    else:
        for bone in expected_bones:
            evidence = top_level.get(bone)
            if not isinstance(evidence, dict):
                fail_reasons.append(f"{bone} 顶层轮轴结果缺失")
                continue
            top_action = str(evidence.get("action") or evidence.get("clip") or "").strip()
            if action and top_action != action:
                fail_reasons.append(f"{bone} 顶层动作不一致: {top_action or '<empty>'} != {action}")
            try:
                top_total = float(evidence.get("total_turn_deg"))
            except (TypeError, ValueError):
                top_total = 0.0
            if not math.isfinite(top_total) or top_total < WHEEL_MIN_TURN_DEG:
                fail_reasons.append(f"{bone} 顶层旋转不足: {top_total}")
            top_axis = evidence.get("axis")
            if not isinstance(top_axis, list) or len(top_axis) != 3:
                fail_reasons.append(f"{bone} 顶层旋转轴缺失")
            else:
                try:
                    top_axis_vec = [float(value) for value in top_axis]
                    top_norm = math.sqrt(sum(value * value for value in top_axis_vec))
                    if not all(math.isfinite(value) for value in top_axis_vec) or not (0.99 <= top_norm <= 1.01):
                        fail_reasons.append(f"{bone} 顶层旋转轴未归一化: norm={top_norm}")
                except (TypeError, ValueError):
                    fail_reasons.append(f"{bone} 顶层旋转轴非数值")

    roll_ratios = verification.get("roll_ratios")
    expected_ratios = verification.get("expected_roll_ratios")
    if expected_pairs:
        if not isinstance(roll_ratios, dict) or not isinstance(expected_ratios, dict):
            fail_reasons.append("缺少左右轮滚动比证据")
        else:
            if set(roll_ratios) != set(expected_pairs):
                fail_reasons.append("滚动比证据键与轮轴配置不一致")
            if set(expected_ratios) != set(expected_pairs):
                fail_reasons.append("期望滚动比键与轮轴配置不一致")
            for key, expected_ratio in expected_pairs.items():
                try:
                    ratio = float(roll_ratios.get(key))
                    reported_expected = float(expected_ratios.get(key))
                except (TypeError, ValueError):
                    fail_reasons.append(f"滚动比 {key} 非数值")
                    continue
                tolerance = max(0.0001, abs(expected_ratio) * WHEEL_ROLL_RATIO_TOLERANCE)
                if not math.isfinite(ratio) or not math.isfinite(reported_expected):
                    fail_reasons.append(f"滚动比 {key} 非有限数值")
                    continue
                if abs(reported_expected - expected_ratio) > 1e-6:
                    fail_reasons.append(
                        f"滚动比 {key} 期望值与配置不一致: {reported_expected} != {expected_ratio}"
                    )
                if abs(ratio - expected_ratio) > tolerance:
                    fail_reasons.append(f"滚动比 {key} 超限: {ratio} != {expected_ratio}")

    left_right = verification.get("left_right")
    has_left = any(str(spec.get("side") or "").upper() == "L" for spec in wheel_specs)
    has_right = any(str(spec.get("side") or "").upper() == "R" for spec in wheel_specs)
    if has_left and has_right:
        if not isinstance(left_right, dict) or left_right.get("checked") is not True or left_right.get("ok") is not True:
            fail_reasons.append("左右轮同步门禁缺失或失败")
        else:
            if left_right.get("same_action") is not True:
                fail_reasons.append("左右轮未确认来自同一动作")
            if action and str(left_right.get("action") or "").strip() != action:
                fail_reasons.append("左右轮动作与联合动作不一致")
            for flag in ("axis_ok", "direction_ok", "roll_ratio_ok", "sync_ok"):
                if left_right.get(flag) is not True:
                    fail_reasons.append(f"左右轮 {flag} 未通过")
            expected_left = next((str(spec["bone"]) for spec in wheel_specs if str(spec.get("side") or "").upper() == "L"), "")
            expected_right = next((str(spec["bone"]) for spec in wheel_specs if str(spec.get("side") or "").upper() == "R"), "")
            if expected_left and str(left_right.get("left_bone") or "") != expected_left:
                fail_reasons.append("左右轮 left_bone 与配置不一致")
            if expected_right and str(left_right.get("right_bone") or "") != expected_right:
                fail_reasons.append("左右轮 right_bone 与配置不一致")
            left_spec = next((spec for spec in wheel_specs if str(spec["bone"]) == expected_left), None)
            right_spec = next((spec for spec in wheel_specs if str(spec["bone"]) == expected_right), None)
            if left_spec is not None and right_spec is not None:
                expected_pair_ratio = wheel_radius(left_spec) / wheel_radius(right_spec)
                try:
                    lr_ratio = float(left_right.get("roll_ratio"))
                    lr_expected_ratio = float(left_right.get("expected_roll_ratio"))
                    lr_sync_max = float(left_right.get("sync_max_error_deg"))
                    lr_sync_tolerance = float(left_right.get("sync_tolerance_deg"))
                except (TypeError, ValueError):
                    fail_reasons.append("左右轮同步数值证据缺失")
                else:
                    if not all(math.isfinite(value) for value in (lr_ratio, lr_expected_ratio, lr_sync_max, lr_sync_tolerance)):
                        fail_reasons.append("左右轮同步数值证据非有限值")
                    else:
                        if abs(lr_expected_ratio - expected_pair_ratio) > 1e-6:
                            fail_reasons.append(
                                f"左右轮期望滚动比与配置不一致: {lr_expected_ratio} != {expected_pair_ratio}"
                            )
                        lr_ratio_tolerance = max(0.0001, abs(expected_pair_ratio) * WHEEL_ROLL_RATIO_TOLERANCE)
                        if abs(lr_ratio - expected_pair_ratio) > lr_ratio_tolerance:
                            fail_reasons.append(
                                f"左右轮滚动比超限: {lr_ratio} != {expected_pair_ratio}"
                            )
                        if lr_sync_tolerance < 0.0 or lr_sync_max > lr_sync_tolerance + 1e-6:
                            fail_reasons.append(
                                f"左右轮同步误差超限: {lr_sync_max:.5f} > {lr_sync_tolerance:.5f}"
                            )

    if expected_pairs and wheel_totals:
        reference_total = wheel_totals.get(reference_bone, 0.0)
        side_totals = [
            wheel_totals.get(str(spec["bone"]), 0.0)
            for spec in wheel_specs
            if str(spec.get("side") or "").upper() in {"L", "R"}
        ]
        allowed_tolerance = max(
            WHEEL_SYNC_MIN_TOLERANCE_DEG,
            WHEEL_SYNC_TOLERANCE_RATIO * max([reference_total, *side_totals]),
        )
        try:
            reported_tolerance = float(verification.get("sync_tolerance_deg"))
        except (TypeError, ValueError):
            reported_tolerance = 0.0
        if math.isfinite(reported_tolerance) and reported_tolerance > allowed_tolerance + 1e-4:
            fail_reasons.append(
                f"同步容差超出上限: {reported_tolerance:.5f} > {allowed_tolerance:.5f}"
            )

    if require_rolling:
        rolling_checks = report.get("rolling_wheel_action_checks")
        if not isinstance(rolling_checks, dict) or not rolling_checks:
            fail_reasons.append("缺少所有应滚动动作的逐动作轮轴证据")
        else:
            if action and action not in rolling_checks:
                fail_reasons.append(f"联合动作 {action} 不在逐动作轮轴证据清单中")
            for action_name, entry in sorted(rolling_checks.items()):
                if not isinstance(entry, dict):
                    fail_reasons.append(f"应滚动动作 {action_name} 证据格式非法")
                    continue
                entry_action = str(entry.get("action") or entry.get("clip") or "").strip()
                if entry_action != str(action_name):
                    fail_reasons.append(
                        f"应滚动动作 {action_name} 证据动作名不一致: {entry_action or '<empty>'}"
                    )
                synthetic = {
                    "wheel_verification": entry,
                    "wheel_rotation_deg": entry.get("wheels") if isinstance(entry.get("wheels"), dict) else {},
                }
                try:
                    _validate_wheel_verification(
                        synthetic, wheel_specs, source=f"{source}[{action_name}]", require_rolling=False,
                    )
                except RuntimeError as exc:
                    fail_reasons.append(str(exc))

    if errors:
        fail_reasons.extend(errors)
    if fail_reasons:
        unique = list(dict.fromkeys(fail_reasons))
        raise RuntimeError(f"{source} 轮轴联合验收失败: " + "；".join(unique))


def _discard_uncommitted_release(settings: Settings, *, combo_id: str, job_id: str, result: dict[str, Any]) -> None:
    """Remove only a release directory created by this failed job and not referenced by the combo."""
    release_value = str(result.get("release_dir") or "").strip()
    if not release_value:
        return
    combo_root = (settings.workspace_root / "combinations" / combo_id).resolve()
    releases_root = (combo_root / "releases").resolve()
    release_dir = Path(release_value).resolve()
    if release_dir.parent != releases_root or not release_dir.name.startswith(f"{job_id}-"):
        return
    with db.get_conn(settings) as conn:
        row = conn.execute("SELECT preview_glb_path FROM mount_combinations WHERE id=?", (combo_id,)).fetchone()
    current_preview = str(row["preview_glb_path"] or "") if row else ""
    candidate_glb = str(result.get("glb_path") or "")
    if current_preview and candidate_glb and Path(current_preview).resolve() == Path(candidate_glb).resolve():
        return
    shutil.rmtree(release_dir, ignore_errors=True)
    _fsync_dir(releases_root)


def _commit_release_pointer(
    settings: Settings,
    *,
    combo_id: str,
    job_id: str,
    result: dict[str, Any],
    finalize_job: bool = False,
    checkpoint_json: str | None = None,
) -> bool:
    """Atomically point the combination at a completed immutable release.

    When ``finalize_job`` is true, the task result/checkpoint/state lives in the
    same SQLite transaction as the combination pointer. The conditional WHERE
    clauses prevent stale/concurrent jobs from overwriting newer state.
    """
    now = _now()
    with db.get_conn(settings) as conn:
        try:
            conn.execute("BEGIN IMMEDIATE")
            cur = conn.execute(
                "UPDATE mount_combinations SET state='passed', preview_glb_path=?, report_path=?, "
                "error_message=NULL, updated_at=? WHERE id=? AND job_id=? AND state IN ('queued','running')",
                (result["glb_path"], result["report_path"], now, combo_id, job_id),
            )
            if cur.rowcount != 1:
                conn.rollback()
                return False
            if finalize_job:
                result_json = _json(result)
                if checkpoint_json is None:
                    job_cur = conn.execute(
                        "UPDATE jobs SET state='passed', step='已完成', progress=100.0, result_json=?, "
                        "finished_at=?, error_code=NULL, error_message=NULL "
                        "WHERE id=? AND type='mount_compose' AND state IN ('queued','running')",
                        (result_json, now, job_id),
                    )
                else:
                    job_cur = conn.execute(
                        "UPDATE jobs SET state='passed', step='已完成', progress=100.0, result_json=?, "
                        "checkpoint_json=?, finished_at=?, error_code=NULL, error_message=NULL "
                        "WHERE id=? AND type='mount_compose' AND state IN ('queued','running')",
                        (result_json, checkpoint_json, now, job_id),
                    )
                if job_cur.rowcount != 1:
                    conn.rollback()
                    return False
            conn.commit()
            return True
        except Exception:
            conn.rollback()
            raise


def _run_blender(settings: Settings, script_name: str, config_path: Path, report_path: Path, job_dir: Path, prefix: str, timeout: int = 180) -> dict[str, Any]:
    blender = effective_tool_path(settings, "blender_path")
    if not blender or not Path(blender).is_file():
        raise RuntimeError(f"Blender 不可用: {blender}")
    script = Path(__file__).resolve().parent / "blender_scripts" / script_name
    command = blender_script_command(
        blender,
        script,
        "--",
        "--config",
        str(config_path),
    )
    proc = subprocess.run(
        command,
        cwd=str(job_dir), text=True, capture_output=True, timeout=timeout,
        env=clean_subprocess_env(temp_dir=job_dir / "tmp_blender"),
    )
    (job_dir / f"{prefix}_stdout.log").write_text(proc.stdout or "", encoding="utf-8")
    (job_dir / f"{prefix}_stderr.log").write_text(proc.stderr or "", encoding="utf-8")
    report = json.loads(report_path.read_text(encoding="utf-8")) if report_path.is_file() else {"ok": False, "error": "Blender 未生成报告"}
    if proc.returncode != 0 or not report.get("ok"):
        raise RuntimeError(str(report.get("error") or (proc.stderr or proc.stdout or "Blender 组合失败"))[-900:])
    return report


def execute_compose_job(settings: Settings, job: dict[str, Any], job_dir: Path, steps: Any, emit: Any) -> dict[str, Any]:
    params = job.get("params") or {}
    combo_id = str(params.get("combination_id") or "")
    row = _combination_row(settings, combo_id)
    if not row:
        raise RuntimeError("骑乘组合不存在")
    saved_mount_version = str(row.get("mount_version") or "").strip() or None
    validated = validate_combination(
        settings, mount_asset_id=row["mount_asset_id"], riders=row.get("riders") or [],
        options=row.get("options") or {}, mount_version=saved_mount_version,
        require_current_mount_version=bool(saved_mount_version),
    )
    expected_profile_sha = str(params.get("profile_sha256") or "")
    stored_snapshot = params.get("profile_snapshot")
    if not expected_profile_sha or not isinstance(stored_snapshot, dict):
        raise RuntimeError("组合任务缺少创建时固化的骑乘配置快照")
    if _stable_sha256(stored_snapshot) != expected_profile_sha:
        raise RuntimeError("组合任务内的骑乘配置快照哈希不一致")
    current_snapshot = _profile_snapshot(validated)
    if _stable_sha256(current_snapshot) != expected_profile_sha:
        raise RuntimeError("坐骑/载具配置在任务创建后发生变化；请重新创建组合任务")
    if current_snapshot != stored_snapshot:
        raise RuntimeError("组合任务的骑乘配置快照与当前配置不一致")
    profile = validated["mount_profile"]
    wheel_specs = validated.get("wheel_specs") or []
    wheel_bones = [str(spec["bone"]) for spec in wheel_specs]
    staged_glb = job_dir / "composed.glb"
    config_path = job_dir / "compose_config.json"
    compose_report_path = job_dir / "compose_report.json"
    config = {
        "mount_glb": validated["mount_version"]["glb_path"],
        "output_glb": str(staged_glb),
        "source_blend": str(job_dir / "composed.blend"),
        "report_json": str(compose_report_path),
        "mount_version": validated["mount_version"]["version"],
        "mount_type": profile.get("mount_type") or "",
        "asset_kind": validated["mount_asset"].get("kind") or "",
        "seats": profile.get("seats") or [],
        "wheels": wheel_specs,
        "limitations": profile.get("limitations") or [],
        "riders": [
            {
                "seat_id": rider["seat_id"], "rider_glb": rider["glb_path"],
                "pose": rider.get("pose"), "action": rider.get("action"),
                "available_actions": rider.get("available_actions") or [],
                "version": rider.get("version"),
            }
            for rider in validated["riders"]
        ],
    }
    from .pipeline import _write_json
    _write_json(config_path, config)

    def run_compose() -> dict[str, Any]:
        report = _run_blender(settings, "compose_mount.py", config_path, compose_report_path, job_dir, "blender_compose")
        if report.get("duplicate_root_motion") or not report.get("root_motion_suppressed"):
            raise RuntimeError("组合根运动检查失败：乘员存在重复根位移")
        composed_riders = report.get("riders") or []
        if len(composed_riders) > 2:
            raise RuntimeError("组合乘员超过 2 人上限")
        if len(composed_riders) != len(validated["riders"]):
            raise RuntimeError("Blender 未完整保留全部乘员")
        for expected, actual in zip(validated["riders"], composed_riders):
            if actual.get("seat_id") != expected["seat_id"]:
                raise RuntimeError("Blender 返回的乘员座位顺序不一致")
            if actual.get("source_action") != expected["action"]:
                raise RuntimeError(
                    f"乘员 {expected['seat_id']} 未保留真实动作 {expected['action']}: {actual.get('source_action')}"
                )
            if actual.get("pose") != expected["pose"]:
                raise RuntimeError(
                    f"乘员 {expected['seat_id']} 姿态未按请求落地: requested={expected['pose']} actual={actual.get('pose')}"
                )
            pose_transform = actual.get("pose_transform") if isinstance(actual.get("pose_transform"), dict) else {}
            evaluated_pose = pose_transform.get("evaluated") if isinstance(pose_transform.get("evaluated"), dict) else {}
            max_pose_delta = 0.0
            for bone_name, pose_evidence in evaluated_pose.items():
                if not isinstance(pose_evidence, dict):
                    continue
                try:
                    max_pose_delta = max(max_pose_delta, float(pose_evidence.get("angle_from_rest_deg") or 0.0))
                except (TypeError, ValueError):
                    continue
            if (
                actual.get("pose_transform_applied") is not True
                or pose_transform.get("applied") is not True
                or pose_transform.get("composition_verified") is not True
                or float(pose_transform.get("max_composition_error_deg") or 0.0) > POSE_COMPOSITION_TOLERANCE_DEG
                or max_pose_delta < 2.0
            ):
                raise RuntimeError(
                    f"乘员 {expected['seat_id']} 姿态变换未精确作用到动作/骨架: "
                    f"pose={expected['pose']} max_delta={max_pose_delta} "
                    f"composition_error={pose_transform.get('max_composition_error_deg')}"
                )
            mapped_actions = actual.get("mapped_actions")
            if not isinstance(mapped_actions, list) or not mapped_actions:
                raise RuntimeError(f"乘员 {expected['seat_id']} 缺少全部映射动作清单")
            for mapped_item in mapped_actions:
                mapped_pose = mapped_item.get("pose_verification") if isinstance(mapped_item, dict) else None
                if (
                    not isinstance(mapped_pose, dict)
                    or mapped_pose.get("composition_verified") is not True
                    or float(mapped_pose.get("max_composition_error_deg") or 0.0) > POSE_COMPOSITION_TOLERANCE_DEG
                ):
                    raise RuntimeError(
                        f"乘员 {expected['seat_id']} 映射动作姿态复验失败: "
                        f"{mapped_item.get('exported_action') if isinstance(mapped_item, dict) else mapped_item}"
                    )
                samples = mapped_item.get("pose_expected_samples_deg")
                if not isinstance(samples, dict) or not samples:
                    raise RuntimeError(
                        f"乘员 {expected['seat_id']} 映射动作缺少姿态样本: "
                        f"{mapped_item.get('exported_action') if isinstance(mapped_item, dict) else mapped_item}"
                    )
            if not actual.get("available_actions") or expected["action"] not in actual.get("available_actions", []):
                raise RuntimeError(f"乘员 {expected['seat_id']} 的真实动作清单缺失")
            if not actual.get("upper_body_preserved"):
                raise RuntimeError(f"乘员 {expected['seat_id']} 的真实上身动作未通过 Blender 求值检查")
            if actual.get("duplicate_root_motion") or not actual.get("root_motion_suppressed"):
                raise RuntimeError(f"乘员 {expected['seat_id']} 的根/髋运动检查失败")
        if report.get("root_motion_channels") != 0:
            raise RuntimeError("组合仍残留 root/hips 位移通道")
        _validate_wheel_verification(report, wheel_specs, source="Blender")
        return {"glb_path": str(staged_glb), "report_path": str(compose_report_path), "report": report}

    composed = steps.run("compose_blender", progress=28, step="Blender 骑乘/载具合成", fn=run_compose, outputs=lambda r: [r["glb_path"], r["report_path"]])
    inspect_path = job_dir / "inspect_result.json"

    def inspect_composite() -> dict[str, Any]:
        report = inspect_glb(staged_glb)
        _write_json(inspect_path, report)
        if not report.get("ok"):
            raise RuntimeError("组合 GLB 完整性检查失败: " + "；".join(report.get("errors") or []))
        if int((report.get("summary") or {}).get("mesh_count") or 0) < 1:
            raise RuntimeError("组合 GLB 不含网格")
        if int((report.get("rig") or {}).get("unweighted_vertices") or 0) != 0:
            raise RuntimeError("组合 GLB 存在未绑定顶点")
        if len(validated["riders"]) and int((report.get("summary") or {}).get("mesh_count") or 0) < 2:
            raise RuntimeError("组合 GLB 未包含骑手网格")
        return {"report_path": str(inspect_path), "inspection": report}

    inspected = steps.run("inspect_composite", progress=52, step="组合网格/骨骼/权重检查", fn=inspect_composite, outputs=lambda r: [r["report_path"]])
    godot_path = job_dir / "godot_mount_report.json"

    def godot_verify() -> dict[str, Any]:
        compose_report = composed.get("report") or {}
        composed_riders = compose_report.get("riders") or []
        rider_actions = [r["action"] for r in composed_riders]
        rider_clips = [
            {
                "seat_id": r["seat_id"],
                "clip": str(item.get("exported_action") or ""),
                "source_action": item.get("source_action") or r.get("source_action"),
                "pose": r.get("pose"),
                "pose_expected_samples_deg": item.get("pose_expected_samples_deg") or {},
                "selected": str(item.get("exported_action") or "") == str(r.get("action") or ""),
            }
            for r in composed_riders
            for item in (r.get("mapped_actions") or [])
            if item.get("exported_action")
        ]
        preserved_clips = [
            str(item["exported_action"])
            for r in composed_riders
            for item in (r.get("mapped_actions") or [])
            if item.get("exported_action")
        ]
        rolling_actions = sorted(
            str(name) for name in (compose_report.get("rolling_wheel_action_checks") or {})
        )
        report = verify_mount_glb(
            settings, glb_path=staged_glb, out_dir=job_dir / "godot_mount",
            expected_riders=len(validated["riders"]), expected_seats=[r["seat_id"] for r in validated["riders"]],
            expected_rider_actions=rider_actions, expected_wheels=wheel_bones,
            expected_wheel_specs=wheel_specs,
            expected_rider_clips=rider_clips,
            expected_mount_actions=[str(name) for name in compose_report.get("mount_actions") or []],
            expected_preserved_clips=preserved_clips,
            expected_rolling_actions=rolling_actions,
        )
        _write_json(godot_path, report)
        if not report.get("ok"):
            raise RuntimeError("Godot 骑乘组合验收失败: " + "；".join(report.get("errors") or []))
        godot_result = report.get("godot_result") or {}
        checks_by_clip = godot_result.get("rider_action_checks_by_clip")
        if not isinstance(checks_by_clip, dict):
            raise RuntimeError("Godot 骑乘验收缺少逐映射动作检查表")
        for expected_clip in rider_clips:
            clip_name = str(expected_clip.get("clip") or "")
            check = checks_by_clip.get(clip_name)
            if not isinstance(check, dict):
                raise RuntimeError(f"Godot 未验收映射骑手动作: {clip_name}")
            if str(check.get("seat_id") or "") != str(expected_clip.get("seat_id") or ""):
                raise RuntimeError(f"Godot 映射动作座位不一致: {clip_name}")
            if (
                check.get("pose_transform_applied") is not True
                or check.get("pose_samples_checked") is not True
                or check.get("pose_samples_ok") is not True
                or float(check.get("pose_sample_max_error_deg") or 0.0) > GODOT_POSE_SAMPLE_TOLERANCE_DEG
            ):
                raise RuntimeError(
                    f"Godot 骑手姿态逐样本复验失败: clip={clip_name} "
                    f"error={check.get('pose_sample_max_error_deg')}"
                )
        _validate_wheel_verification(godot_result, wheel_specs, source="Godot")
        godot_rolling = godot_result.get("rolling_wheel_action_checks") or {}
        missing_rolling = [name for name in rolling_actions if name not in godot_rolling]
        if missing_rolling:
            raise RuntimeError(
                "Godot 未验收 Blender 观测到的应滚动动作: " + ", ".join(missing_rolling)
            )
        return {"report_path": str(godot_path), "godot_ok": True, "godot_result": godot_result}

    godot = steps.run("godot_mount_verify", progress=78, step="Godot 组合多骨架/座位/动作/轮轴验收", fn=godot_verify, outputs=lambda r: [r["report_path"]])

    def publish_combo() -> dict[str, Any]:
        compose_report = composed.get("report") or {}
        godot_result = godot.get("godot_result") or {}
        published = _publish_release_bundle(
            settings,
            combo_id=combo_id,
            job_id=str(job["id"]),
            files={
                "composed.glb": staged_glb,
                "compose_report.json": compose_report_path,
                "inspect_report.json": inspect_path,
                "godot_report.json": godot_path,
            },
        )
        paths = published["paths"]
        return {
            "combination_id": combo_id,
            "terminal_output": True,
            "derivation_allowed": False,
            "derivation_policy": "composed_multi_armature_terminal",
            "rest_metadata_status": "missing",
            "mount_version": validated["mount_version"]["version"],
            "mount_version_locked": bool(saved_mount_version),
            "release_id": published["release_id"],
            "release_dir": str(published["release_dir"]),
            "release_manifest_path": str(published["manifest_path"]),
            "glb_path": str(paths["composed.glb"]),
            "report_path": str(paths["compose_report.json"]),
            "inspect_report_path": str(paths["inspect_report.json"]),
            "godot_report_path": str(paths["godot_report.json"]),
            "rider_count": len(validated["riders"]),
            "seat_ids": [r["seat_id"] for r in validated["riders"]],
            "root_motion_suppressed": bool(compose_report.get("root_motion_suppressed")),
            "duplicate_root_motion": bool(compose_report.get("duplicate_root_motion")),
            "root_motion_channels": int(compose_report.get("root_motion_channels") or 0),
            "root_motion_channels_removed": int(compose_report.get("root_motion_channels_removed") or 0),
            "wheel_bones": wheel_bones,
            "wheel_rotation_deg": compose_report.get("wheel_rotation_deg") or {},
            "wheel_verification": compose_report.get("wheel_verification") or {},
            "rolling_wheel_action_checks": compose_report.get("rolling_wheel_action_checks") or {},
            "godot_wheel_verification": godot_result.get("wheel_verification") or {},
            "godot_rolling_wheel_action_checks": godot_result.get("rolling_wheel_action_checks") or {},
            "seat_verification": compose_report.get("seat_verification") or {},
            "mount_actions": compose_report.get("mount_actions") or [],
            "riders": compose_report.get("riders") or [],
            "mount_bones": compose_report.get("mount_bones") or [],
            "limitations": profile.get("limitations") or [],
            "godot": godot_result,
        }

    result = steps.run("publish", progress=94, step="发布骑乘组合预览产物", fn=publish_combo, outputs=lambda r: [r["glb_path"], r["report_path"], r["godot_report_path"]])
    checkpoint_json = json.dumps(
        {"completed": steps.completed, "data": steps.data},
        ensure_ascii=False, separators=(",", ":"),
    )

    def revert_uncommitted_publish_checkpoint() -> None:
        steps.completed.pop("publish", None)
        try:
            db.update_job(
                settings,
                str(job["id"]),
                checkpoint_json=json.dumps(
                    {"completed": steps.completed, "data": steps.data},
                    ensure_ascii=False, separators=(",", ":"),
                ),
            )
        except Exception:  # noqa: BLE001
            pass

    try:
        committed = _commit_release_pointer(
            settings,
            combo_id=combo_id,
            job_id=str(job["id"]),
            result=result,
            finalize_job=True,
            checkpoint_json=checkpoint_json,
        )
    except Exception:
        revert_uncommitted_publish_checkpoint()
        _discard_uncommitted_release(settings, combo_id=combo_id, job_id=str(job["id"]), result=result)
        raise
    if not committed:
        revert_uncommitted_publish_checkpoint()
        _discard_uncommitted_release(settings, combo_id=combo_id, job_id=str(job["id"]), result=result)
        raise RuntimeError("组合发布冲突：组合已有更新任务或状态已变化；原发布产物保持可用")
    return result


def finish_compose_job(settings: Settings, *, job_id: str, state: str, result: dict[str, Any] | None = None, error: str | None = None) -> None:
    if state != "passed":
        normalized = "cancelled" if str(state or "").strip().lower() == "cancelled" else "failed"
        fail_compose_job_atomic(
            settings,
            job_id=job_id,
            error=error or ("任务已取消" if normalized == "cancelled" else "组合失败"),
            state=normalized,
            error_code="cancelled" if normalized == "cancelled" else "compose_failed",
        )
        return
    with db.get_conn(settings) as conn:
        row = conn.execute("SELECT id, state, preview_glb_path FROM mount_combinations WHERE job_id=?", (job_id,)).fetchone()
        if not row:
            return
        if row["state"] == "passed" and row["preview_glb_path"]:
            conn.execute(
                "UPDATE jobs SET state='passed', step='已完成', progress=100.0, error_code=NULL, error_message=NULL, "
                "finished_at=COALESCE(finished_at, ?) WHERE id=?",
                (_now(), job_id),
            )
            conn.commit()
            return
        if result:
            conn.execute(
                "UPDATE mount_combinations SET state='passed', preview_glb_path=?, report_path=?, error_message=NULL, updated_at=? "
                "WHERE id=? AND job_id=?",
                (result.get("glb_path"), result.get("report_path"), _now(), row["id"], job_id),
            )
            conn.commit()


def fail_compose_job_atomic(
    settings: Settings,
    *,
    job_id: str,
    error: str,
    state: str = "failed",
    error_code: str = "compose_failed",
) -> None:
    """Finalize job + combination in one SQLite transaction."""
    now = _now()
    message = (error or "组合失败")[:2000]
    normalized_state = "cancelled" if str(state or "").strip().lower() == "cancelled" else "failed"
    normalized_code = error_code or ("cancelled" if normalized_state == "cancelled" else "compose_failed")
    if normalized_state == "cancelled" and normalized_code == "compose_failed":
        normalized_code = "cancelled"
    with db.get_conn(settings) as conn:
        try:
            conn.execute("BEGIN IMMEDIATE")
            combo = conn.execute(
                "SELECT id, state, preview_glb_path FROM mount_combinations WHERE job_id=?", (job_id,)
            ).fetchone()
            job = conn.execute("SELECT id, state FROM jobs WHERE id=?", (job_id,)).fetchone()
            if job is not None and str(job["state"]) not in {"passed", "failed", "interrupted", "cancelled"}:
                conn.execute(
                    "UPDATE jobs SET state=?, step=?, progress=0.0, error_code=?, error_message=?, finished_at=? "
                    "WHERE id=? AND state IN ('queued','running')",
                    (normalized_state, "已取消" if normalized_state == "cancelled" else "失败", normalized_code, message, now, job_id),
                )
            if combo is not None and str(combo["state"]) != "passed":
                conn.execute(
                    "UPDATE mount_combinations SET state='failed', error_message=?, updated_at=? WHERE id=? AND job_id=?",
                    (message, now, combo["id"], job_id),
                )
            conn.commit()
        except Exception:
            conn.rollback()
            raise


def recover_compose_state(settings: Settings) -> dict[str, Any]:
    """Reconcile interrupted combo jobs and remove unreferenced release directories."""
    now = _now()
    workspace_root = settings.workspace_root.resolve()
    with db.get_conn(settings) as conn:
        combo_rows = [dict(row) for row in conn.execute("SELECT * FROM mount_combinations").fetchall()]
        reconciled = 0
        for combo in combo_rows:
            job_id = str(combo.get("job_id") or "")
            combo_state = str(combo.get("state") or "")
            if not job_id or combo_state not in {"queued", "running"}:
                continue
            job = conn.execute("SELECT state, error_message FROM jobs WHERE id=?", (job_id,)).fetchone()
            if not job:
                conn.execute(
                    "UPDATE mount_combinations SET state='failed', error_message=?, updated_at=? WHERE id=?",
                    ("后台重启：组合任务记录丢失", now, combo["id"]),
                )
                reconciled += 1
                continue
            job_state = str(job["state"] or "")
            if job_state in {"failed", "interrupted", "cancelled"}:
                conn.execute(
                    "UPDATE mount_combinations SET state='failed', error_message=?, updated_at=? WHERE id=?",
                    (str(job["error_message"] or f"组合任务{job_state}"), now, combo["id"]),
                )
                reconciled += 1
            elif job_state == "passed":
                if combo.get("preview_glb_path"):
                    conn.execute(
                        "UPDATE mount_combinations SET state='passed', error_message=NULL, updated_at=? WHERE id=?",
                        (now, combo["id"]),
                    )
                else:
                    conn.execute(
                        "UPDATE mount_combinations SET state='failed', error_message=?, updated_at=? WHERE id=?",
                        ("组合任务已完成但缺少发布产物", now, combo["id"]),
                    )
                reconciled += 1
        conn.commit()
        combo_rows = [dict(row) for row in conn.execute("SELECT * FROM mount_combinations").fetchall()]
        active_combo_ids = {
            str(row["id"])
            for row in combo_rows
            if str(row.get("state") or "") in {"queued", "running"}
        }
        referenced: set[Path] = set()
        for combo in combo_rows:
            preview = str(combo.get("preview_glb_path") or "")
            if not preview:
                continue
            try:
                candidate = Path(preview).resolve().parent
                candidate.relative_to(workspace_root)
                referenced.add(candidate)
            except (OSError, ValueError):
                continue
        for job_row in conn.execute(
            "SELECT result_json FROM jobs WHERE type='mount_compose' AND state='passed'"
        ).fetchall():
            try:
                payload = json.loads(job_row["result_json"] or "{}")
            except (TypeError, ValueError):
                continue
            if not isinstance(payload, dict):
                continue
            candidates: list[Path] = []
            release_dir = str(payload.get("release_dir") or "").strip()
            if release_dir:
                candidates.append(Path(release_dir))
            for key in ("glb_path", "report_path", "inspect_report_path", "godot_report_path"):
                raw = str(payload.get(key) or "").strip()
                if raw:
                    candidates.append(Path(raw).parent)
            for candidate in candidates:
                try:
                    resolved = candidate.resolve()
                    resolved.relative_to(workspace_root)
                except (OSError, ValueError):
                    continue
                referenced.add(resolved)

    removed = 0
    removed_staging = 0
    combinations_root = settings.workspace_root / "combinations"
    if combinations_root.is_dir():
        for combo_root in combinations_root.iterdir():
            if not combo_root.is_dir() or combo_root.name in active_combo_ids:
                continue
            releases = combo_root / "releases"
            if releases.is_dir():
                for release_dir in list(releases.iterdir()):
                    if not release_dir.is_dir():
                        continue
                    try:
                        resolved = release_dir.resolve()
                        resolved.relative_to(workspace_root)
                    except (OSError, ValueError):
                        continue
                    if resolved in referenced:
                        continue
                    quarantine = releases / f".orphan-{release_dir.name}-{uuid.uuid4().hex[:8]}"
                    try:
                        release_dir.rename(quarantine)
                        shutil.rmtree(quarantine, ignore_errors=True)
                        _fsync_dir(releases)
                        removed += 1
                    except OSError:
                        continue
            for staging_dir in list(combo_root.glob(".publish-*.tmp")):
                if not staging_dir.is_dir():
                    continue
                try:
                    staging_dir.resolve().relative_to(workspace_root)
                except (OSError, ValueError):
                    continue
                try:
                    shutil.rmtree(staging_dir, ignore_errors=True)
                    removed_staging += 1
                except OSError:
                    continue
            _fsync_dir(combo_root)
    return {
        "reconciled_combinations": reconciled,
        "removed_orphan_releases": removed,
        "removed_staging_dirs": removed_staging,
    }


def create_compose_job(settings: Settings, combo_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
    row = _combination_row(settings, combo_id)
    if not row:
        raise MountError("骑乘组合不存在", code="not_found", status=404)
    existing_job_id = str(row.get("job_id") or "")
    if existing_job_id:
        existing_job = db.get_job(settings, existing_job_id)
        if existing_job and existing_job.get("state") in {"queued", "running"}:
            raise MountError(
                "该骑乘组合已有生成任务运行中，禁止并发生成覆盖",
                code="compose_in_progress", status=409,
                details={"job_id": existing_job_id, "state": existing_job.get("state")},
            )
    saved_mount_version = str(row.get("mount_version") or "").strip() or None
    validated = validate_combination(
        settings, mount_asset_id=row["mount_asset_id"], riders=row.get("riders") or [],
        options=row.get("options") or {}, mount_version=saved_mount_version,
        require_current_mount_version=bool(saved_mount_version),
    )
    resolved_mount_version = str(validated["mount_version"]["version"])
    snapshot = (
        str(row.get("mount_asset_id") or ""),
        str(row.get("mount_version") or ""),
        _json(row.get("riders") or []),
        _json(row.get("options") or {}),
    )
    profile_snapshot = _profile_snapshot(validated)
    profile_sha256 = _stable_sha256(profile_snapshot)
    job_id = db.new_id("job")
    now = _now()
    with db.get_conn(settings) as conn:
        try:
            conn.execute("BEGIN IMMEDIATE")
            current_raw = conn.execute("SELECT * FROM mount_combinations WHERE id=?", (combo_id,)).fetchone()
            if not current_raw:
                raise MountError("骑乘组合不存在", code="not_found", status=404)
            current = _decode(current_raw)
            current_job_id = str(current.get("job_id") or "")
            if current_job_id:
                active = conn.execute("SELECT state FROM jobs WHERE id=?", (current_job_id,)).fetchone()
                if active and str(active["state"]) in {"queued", "running"}:
                    raise MountError(
                        "该骑乘组合已有生成任务运行中，禁止并发生成覆盖",
                        code="compose_in_progress", status=409,
                        details={"job_id": current_job_id, "state": active["state"]},
                    )
            current_snapshot = (
                str(current.get("mount_asset_id") or ""),
                str(current.get("mount_version") or ""),
                _json(current.get("riders") or []),
                _json(current.get("options") or {}),
            )
            if current_snapshot != snapshot:
                raise MountError(
                    "骑乘组合在创建任务前已变化，请重新提交",
                    code="combination_changed", status=409,
                )
            conn.execute(
                "INSERT INTO jobs(id, asset_id, type, state, params_json, checkpoint_json, result_json, created_at) "
                "VALUES(?, NULL, 'mount_compose', 'queued', ?, '{}', '{}', ?)",
                (job_id, _json({
                    "combination_id": combo_id,
                    "mount_version": resolved_mount_version,
                    "profile_sha256": profile_sha256,
                    "profile_snapshot": profile_snapshot,
                }), now),
            )
            cur = conn.execute(
                "UPDATE mount_combinations SET mount_version=COALESCE(mount_version, ?), state='queued', job_id=?, "
                "error_message=NULL, updated_at=? WHERE id=? AND COALESCE(job_id,'')=?",
                (resolved_mount_version, job_id, now, combo_id, current_job_id),
            )
            if cur.rowcount != 1:
                raise MountError(
                    "骑乘组合状态已变化，未能原子创建任务",
                    code="combination_changed", status=409,
                )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    job = db.get_job(settings, job_id)
    if not job:
        raise MountError("任务创建后不可读取", code="job_create_failed", status=500)
    return get_combination(settings, combo_id), job
