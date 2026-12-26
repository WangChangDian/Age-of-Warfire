from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import Settings
from .subprocess_env import clean_subprocess_env

TOOL_MANIFEST_NAME = "was-tool.json"
TOOL_MANIFEST_SCHEMA_VERSION = 1
TOOL_PATH_KEYS = ("blender_path", "godot_path", "unirig_manifest", "kimodo_manifest")


class ToolConfigError(ValueError):
    def __init__(self, message: str, *, code: str = "tool_config_invalid", status: int = 400):
        super().__init__(message)
        self.code = code
        self.status = status


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _run_version(command: list[str], timeout: float = 5.0) -> tuple[bool, str, str | None]:
    try:
        proc = subprocess.run(
            command,
            text=True,
            capture_output=True,
            timeout=timeout,
            env=clean_subprocess_env(),
        )
        output = (proc.stdout or proc.stderr).strip().splitlines()
        if proc.returncode != 0:
            return False, output[0] if output else "", (proc.stderr or proc.stdout or "").strip()[:500]
        return True, output[0] if output else "", None
    except Exception as exc:  # noqa: BLE001
        return False, "", f"{type(exc).__name__}: {exc}"[:500]


def _path_exists(path: str | Path) -> bool:
    return bool(path) and Path(path).exists()


def get_tool_path_overrides(settings: Settings) -> dict[str, str]:
    """Read workspace-local path overrides without creating or migrating a DB."""
    if not settings.db_path.is_file():
        return {}
    try:
        from . import db
        raw = db.get_setting(settings, "tool_paths", {})
    except Exception:  # noqa: BLE001
        return {}
    if not isinstance(raw, dict):
        return {}
    return {
        key: str(value).strip()
        for key, value in raw.items()
        if key in TOOL_PATH_KEYS and isinstance(value, str) and value.strip()
    }


def effective_tool_path(settings: Settings, key: str) -> str:
    overrides = get_tool_path_overrides(settings)
    if overrides.get(key):
        return overrides[key]
    if key == "blender_path":
        return settings.blender_path
    if key == "godot_path":
        return settings.godot_path
    if key == "unirig_manifest":
        return os.environ.get("WAS_UNIRIG_MANIFEST", "").strip()
    if key == "kimodo_manifest":
        return os.environ.get("WAS_KIMODO_MANIFEST", "").strip()
    return ""


def tool_paths_config(settings: Settings) -> dict[str, Any]:
    overrides = get_tool_path_overrides(settings)
    return {
        "overrides": overrides,
        "effective": {key: effective_tool_path(settings, key) for key in TOOL_PATH_KEYS},
        "sources": {key: ("workspace_override" if key in overrides else "environment") for key in TOOL_PATH_KEYS},
    }


def update_tool_path_overrides(
    settings: Settings,
    patch: dict[str, Any],
    *,
    confirmed: bool,
) -> dict[str, Any]:
    """Validate and persist path overrides; never installs or modifies a tool."""
    supplied = {key: value for key, value in patch.items() if key in TOOL_PATH_KEYS}
    if supplied and not confirmed:
        raise ToolConfigError("修改工具路径会影响后续任务，必须先显式确认", code="confirmation_required", status=409)
    current = dict(get_tool_path_overrides(settings))
    for key, raw in supplied.items():
        if raw is None or (isinstance(raw, str) and not raw.strip()):
            current.pop(key, None)
            continue
        if not isinstance(raw, str):
            raise ToolConfigError(f"{key} 必须是路径字符串", code="invalid_tool_path")
        candidate = Path(raw.strip()).expanduser()
        if not candidate.is_absolute():
            raise ToolConfigError(f"{key} 必须是绝对路径", code="path_not_absolute")
        candidate = candidate.resolve()
        if not candidate.is_file():
            raise ToolConfigError(f"{key} 指向的文件不存在: {candidate}", code="path_missing")
        if key in {"blender_path", "godot_path"}:
            if not _is_executable_file(candidate):
                raise ToolConfigError(f"{key} 必须指向有执行权限的文件: {candidate}", code="path_not_executable")
        elif candidate.suffix.lower() != ".json":
            raise ToolConfigError(f"{key} 必须指向 JSON 清单文件: {candidate}", code="manifest_not_json")
        current[key] = str(candidate)
    from . import db
    db.set_setting(settings, "tool_paths", current)
    return tool_paths_config(settings)


def _resolve_manifest_path(tool_id: str, home: Path, override: str | None = None) -> Path:
    if override and override.strip():
        return Path(override.strip()).expanduser().resolve()
    env_key = f"WAS_{tool_id.upper()}_MANIFEST"
    configured = os.environ.get(env_key, "").strip()
    if configured:
        return Path(configured).expanduser().resolve()
    return (home / TOOL_MANIFEST_NAME).resolve()


def _resolve_tool_path(raw: str, base: Path) -> Path:
    candidate = Path(raw).expanduser()
    if not candidate.is_absolute():
        candidate = base / candidate
    return candidate.resolve()


def _is_executable_file(path: Path) -> bool:
    if not path.is_file():
        return False
    if os.name == "nt":
        return True
    return os.access(path, os.X_OK)


def _nonempty_file_stats(path: Path) -> tuple[int, int]:
    if not path.exists():
        return 0, 0
    if path.is_file():
        try:
            size = path.stat().st_size
        except OSError:
            return 0, 0
        return (1, size) if size > 0 else (0, 0)
    if not path.is_dir():
        return 0, 0
    files = 0
    total_bytes = 0
    try:
        for directory, _, names in os.walk(path, followlinks=False):
            for name in names:
                candidate = Path(directory) / name
                try:
                    if candidate.is_file() and candidate.stat().st_size > 0:
                        files += 1
                        total_bytes += candidate.stat().st_size
                except OSError:
                    continue
    except OSError:
        return 0, 0
    return files, total_bytes


def _license_summary(raw: Any, base: Path) -> tuple[bool, str, str, str | None]:
    if isinstance(raw, str):
        declared = raw.strip()
        return bool(declared), declared, "", None if declared else "缺少许可证名称/SPDX 声明"
    if not isinstance(raw, dict):
        return False, "", "", "license 必须是字符串或包含 name/spdx 的对象"
    declared = str(raw.get("spdx") or raw.get("name") or "").strip()
    if not declared:
        return False, "", "", "license 缺少 name 或 spdx"
    license_file_raw = str(raw.get("file") or "").strip()
    if not license_file_raw:
        return True, declared, "", None
    license_file = _resolve_tool_path(license_file_raw, base)
    files, _ = _nonempty_file_stats(license_file)
    if not files:
        return False, declared, str(license_file), f"许可证文件不存在或为空: {license_file}"
    return True, declared, str(license_file), None


def _validate_tool_manifest(raw: Any, tool_id: str, path: Path) -> tuple[dict[str, Any] | None, list[str]]:
    errors: list[str] = []
    if not isinstance(raw, dict):
        return None, ["元数据清单根节点必须是对象"]
    if raw.get("schema_version") != TOOL_MANIFEST_SCHEMA_VERSION:
        errors.append(f"schema_version 必须为 {TOOL_MANIFEST_SCHEMA_VERSION}")
    if raw.get("id") != tool_id:
        errors.append(f"id 必须为 {tool_id}")
    for key in ("version", "entrypoint"):
        value = raw.get(key)
        if not isinstance(value, str) or not value.strip():
            errors.append(f"{key} 必须是非空字符串")
    weights = raw.get("weights")
    if not isinstance(weights, list) or not weights or not all(isinstance(item, str) and item.strip() for item in weights):
        errors.append("weights 必须是非空路径数组")
    license_value = raw.get("license")
    if not isinstance(license_value, (str, dict)) or not license_value:
        errors.append("license 必须是许可证声明字符串或对象")
    if errors:
        return None, [f"{path}: {message}" for message in errors]
    return raw, []


def _probe_optional_tool(
    *,
    tool_id: str,
    name: str,
    role: str,
    home: Path,
    fallback: str,
    manifest_override: str | None = None,
) -> dict[str, Any]:
    manifest_path = _resolve_manifest_path(tool_id, home, manifest_override)
    checks: dict[str, dict[str, Any]] = {
        "manifest": {"ok": False, "path": str(manifest_path), "message": ""},
        "entrypoint": {"ok": False, "path": "", "message": ""},
        "weights": {"ok": False, "paths": [], "files": 0, "bytes": 0, "message": ""},
        "license": {"ok": False, "declared": "", "file": None, "message": ""},
    }
    version = ""
    reason_code = "manifest_missing"

    if not manifest_path.is_file():
        if not home.is_dir():
            checks["manifest"]["message"] = f"工具目录不存在: {home}"
            reason_code = "home_missing"
        else:
            checks["manifest"]["message"] = (
                f"缺少 {TOOL_MANIFEST_NAME} 元数据清单；必须声明 id、version、entrypoint、weights、license"
            )
    else:
        raw_manifest: Any
        try:
            raw_manifest = json.loads(
                manifest_path.read_text(encoding="utf-8"),
                parse_constant=lambda value: (_ for _ in ()).throw(ValueError(f"非法数值: {value}")),
            )
        except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
            checks["manifest"]["message"] = f"元数据清单无法解析: {type(exc).__name__}: {exc}"
            reason_code = "manifest_invalid"
            raw_manifest = None
        if raw_manifest is not None:
            manifest, errors = _validate_tool_manifest(raw_manifest, tool_id, manifest_path)
            if manifest is None:
                checks["manifest"]["message"] = "；".join(errors)
                reason_code = "manifest_invalid"
            else:
                checks["manifest"]["ok"] = True
                checks["manifest"]["message"] = "元数据清单有效"
                version = str(manifest["version"])
                base = manifest_path.parent

                entry_path = _resolve_tool_path(str(manifest["entrypoint"]), base)
                checks["entrypoint"]["path"] = str(entry_path)
                if not entry_path.is_file():
                    checks["entrypoint"]["message"] = f"可执行入口不存在: {entry_path}"
                    reason_code = "entrypoint_missing"
                elif not _is_executable_file(entry_path):
                    checks["entrypoint"]["message"] = f"入口文件没有执行权限: {entry_path}"
                    reason_code = "entrypoint_not_executable"
                else:
                    checks["entrypoint"]["ok"] = True
                    checks["entrypoint"]["message"] = "可执行入口存在"

                weight_paths: list[str] = []
                total_files = 0
                total_bytes = 0
                weight_errors: list[str] = []
                for raw_weight in manifest["weights"]:
                    weight_path = _resolve_tool_path(str(raw_weight), base)
                    weight_paths.append(str(weight_path))
                    files, size = _nonempty_file_stats(weight_path)
                    if not weight_path.exists():
                        weight_errors.append(f"权重路径不存在: {weight_path}")
                    elif files == 0:
                        weight_errors.append(f"权重路径没有非空文件: {weight_path}")
                    total_files += files
                    total_bytes += size
                checks["weights"]["paths"] = weight_paths
                checks["weights"]["files"] = total_files
                checks["weights"]["bytes"] = total_bytes
                if not weight_errors and total_files > 0 and total_bytes > 0:
                    checks["weights"]["ok"] = True
                    checks["weights"]["message"] = f"已找到 {total_files} 个非空权重文件"
                else:
                    checks["weights"]["message"] = "；".join(weight_errors) or "未找到非空权重文件"
                    if reason_code == "manifest_missing":
                        reason_code = "weights_missing"

                license_ok, declared, license_file, license_error = _license_summary(manifest.get("license"), base)
                checks["license"]["declared"] = declared
                checks["license"]["file"] = license_file
                checks["license"]["ok"] = license_ok
                checks["license"]["message"] = "许可元数据有效" if license_ok else (license_error or "缺少许可元数据")
                if not license_ok and reason_code == "manifest_missing":
                    reason_code = "license_missing"

    ready = all(check["ok"] for check in checks.values())
    if ready:
        reason_code = ""
        reason = ""
    else:
        messages = [check["message"] for check in checks.values() if not check["ok"] and check["message"]]
        reason = "；".join(dict.fromkeys(messages))
        if reason_code == "manifest_missing" and not manifest_path.is_file() and home.is_dir():
            reason_code = "manifest_missing"
    return {
        "id": tool_id,
        "name": name,
        "role": role,
        "status": "ready" if ready else "blocked",
        "version": version if ready else "",
        "path": str(manifest_path.parent),
        "home": str(home),
        "manifest_path": str(manifest_path),
        "ready": ready,
        "reason_code": reason_code,
        "reason": reason,
        "fallback": fallback,
        "checks": checks,
    }


def _probe_optional(settings: Settings) -> list[dict[str, Any]]:
    home = Path.home()
    overrides = get_tool_path_overrides(settings)
    unirig_home = Path(os.environ.get("WAS_UNIRIG_HOME", home / ".warfire" / "env" / "unirig")).expanduser()
    kimodo_home = Path(os.environ.get("WAS_KIMODO_HOME", home / ".warfire" / "env" / "kimodo")).expanduser()
    trellis_home = Path(os.environ.get("WAS_TRELLIS2_HOME", home / ".warfire" / "models" / "trellis2")).expanduser()
    return [
        {
            "id": "trellis2",
            "name": "TRELLIS.2",
            "role": "本机图生模型",
            "status": "blocked",
            "version": "",
            "path": str(trellis_home),
            "ready": False,
            "reason_code": "policy_blocked",
            "reason": "负责人约束：不在 MacBook 安装 TRELLIS.2；只允许 P4 的用户主动线上静态建模入口",
            "fallback": "现成 GLB 导入 / 本地模板与 Blender 路线",
        },
        _probe_optional_tool(
            tool_id="unirig",
            name="UniRig",
            role="自动骨骼绑定",
            home=unirig_home,
            fallback="standard_humanoid_18 模板 + Blender 自动权重",
            manifest_override=overrides.get("unirig_manifest") or effective_tool_path(settings, "unirig_manifest"),
        ),
        _probe_optional_tool(
            tool_id="kimodo",
            name="Kimodo",
            role="动作生成",
            home=kimodo_home,
            fallback="内置动作库/Blender 动画预览",
            manifest_override=overrides.get("kimodo_manifest") or effective_tool_path(settings, "kimodo_manifest"),
        ),
    ]


def _fallback_summary(optional: list[dict[str, Any]]) -> str:
    by_id = {item["id"]: item for item in optional}
    parts: list[str] = []
    unirig = by_id.get("unirig") or {}
    kimodo = by_id.get("kimodo") or {}
    if not unirig.get("ready"):
        parts.append("UniRig 不可用，使用标准模板与 Blender 自动权重")
    if not kimodo.get("ready"):
        parts.append("Kimodo 不可用，使用内置动作库")
    if not parts:
        return "UniRig/Kimodo 可选能力均已通过本地清单与文件检查。"
    return "；".join(parts) + "。"


def probe_environment(settings: Settings) -> dict[str, Any]:
    overrides = get_tool_path_overrides(settings)
    blender_path = effective_tool_path(settings, "blender_path")
    godot_path = effective_tool_path(settings, "godot_path")
    blender_ok, blender_version, blender_err = _run_version([blender_path, "--version"]) if blender_path else (False, "", "Blender 路径为空")
    godot_ok, godot_version, godot_err = _run_version([godot_path, "--version"]) if godot_path else (False, "", "Godot 路径为空")
    core = [
        {
            "id": "blender",
            "name": "Blender",
            "role": "后台绑定/加工/渲染",
            "path": blender_path,
            "path_source": "workspace_override" if overrides.get("blender_path") else "environment",
            "version": blender_version.replace("Blender ", "") if blender_ok else "",
            "status": "ready" if blender_ok and _path_exists(blender_path) else "blocked",
            "ready": bool(blender_ok and _path_exists(blender_path)),
            "reason": blender_err or "",
            "fallback": "",
        },
        {
            "id": "python",
            "name": "Python",
            "role": "本地任务执行",
            "path": sys.executable,
            "version": platform.python_version(),
            "status": "ready",
            "ready": True,
            "reason": "",
            "fallback": "",
        },
        {
            "id": "godot",
            "name": "Godot",
            "role": "游戏导入验证",
            "path": godot_path,
            "path_source": "workspace_override" if overrides.get("godot_path") else "environment",
            "version": godot_version.replace("Godot Engine ", "") if godot_ok else "",
            "status": "ready" if godot_ok and _path_exists(godot_path) else "blocked",
            "ready": bool(godot_ok and _path_exists(godot_path)),
            "reason": godot_err or "",
            "fallback": "",
        },
    ]
    optional = _probe_optional(settings)
    fallback_active = any(not item["ready"] for item in optional if item["id"] in {"unirig", "kimodo"})
    try:
        import sqlite3
        sqlite_version = sqlite3.sqlite_version
    except Exception:  # noqa: BLE001
        sqlite_version = ""
    return {
        "schema_version": 1,
        "checked_at": _now(),
        "platform": {
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
            "python": platform.python_version(),
            "sqlite": sqlite_version,
            "cpu": platform.processor(),
        },
        "workspace": str(settings.workspace_root),
        "core_tools": core,
        "optional_tools": optional,
        "tool_paths": tool_paths_config(settings),
        "offline_ready": all(item["ready"] for item in core),
        "fallback_active": fallback_active,
        "fallback_summary": _fallback_summary(optional),
        "paid_cloud_enabled": False,
    }
