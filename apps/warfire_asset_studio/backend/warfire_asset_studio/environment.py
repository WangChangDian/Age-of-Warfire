from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import Settings


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _run_version(command: list[str], timeout: float = 5.0) -> tuple[bool, str, str | None]:
    try:
        proc = subprocess.run(command, text=True, capture_output=True, timeout=timeout)
        output = (proc.stdout or proc.stderr).strip().splitlines()
        if proc.returncode != 0:
            return False, output[0] if output else "", (proc.stderr or proc.stdout or "").strip()[:500]
        return True, output[0] if output else "", None
    except Exception as exc:  # noqa: BLE001
        return False, "", f"{type(exc).__name__}: {exc}"[:500]


def _path_exists(path: str | Path) -> bool:
    return bool(path) and Path(path).exists()


def _probe_optional(settings: Settings) -> list[dict[str, Any]]:
    home = Path.home()
    unirig_home = Path(os.environ.get("WAS_UNIRIG_HOME", home / ".warfire" / "env" / "unirig"))
    unirig_ready = unirig_home.exists() and any((unirig_home / name).exists() for name in ("weights", "checkpoints", "skeleton.ckpt", "skin.ckpt"))
    unirig_reason = "未安装 UniRig 权重/依赖（Apple Silicon 无 NVIDIA CUDA 路径）"
    kimodo_home = Path(os.environ.get("WAS_KIMODO_HOME", home / ".warfire" / "env" / "kimodo"))
    kimodo_ready = kimodo_home.exists()
    trellis_home = Path(os.environ.get("WAS_TRELLIS2_HOME", home / ".warfire" / "models" / "trellis2"))
    return [
        {
            "id": "trellis2",
            "name": "TRELLIS.2",
            "role": "本机图生模型",
            "status": "blocked",
            "version": "",
            "path": str(trellis_home),
            "ready": False,
            "reason": "负责人约束：不在 MacBook 安装 TRELLIS.2；只允许 P4 的用户主动线上静态建模入口",
            "fallback": "现成 GLB 导入 / 本地模板与 Blender 路线",
        },
        {
            "id": "unirig",
            "name": "UniRig",
            "role": "自动骨骼绑定",
            "status": "ready" if unirig_ready else "blocked",
            "version": "",
            "path": str(unirig_home),
            "ready": unirig_ready,
            "reason": "" if unirig_ready else unirig_reason,
            "fallback": "standard_humanoid_18 模板 + Blender 自动权重",
        },
        {
            "id": "kimodo",
            "name": "Kimodo",
            "role": "动作生成",
            "status": "ready" if kimodo_ready else "not_configured",
            "version": "",
            "path": str(kimodo_home),
            "ready": kimodo_ready,
            "reason": "" if kimodo_ready else "未配置 Kimodo；P1 使用内置肘部回归动作",
            "fallback": "内置动作库/Blender 动画预览",
        },
    ]


def probe_environment(settings: Settings) -> dict[str, Any]:
    blender_ok, blender_version, blender_err = _run_version([settings.blender_path, "--version"]) if settings.blender_path else (False, "", "Blender 路径为空")
    godot_ok, godot_version, godot_err = _run_version([settings.godot_path, "--version"]) if settings.godot_path else (False, "", "Godot 路径为空")
    core = [
        {
            "id": "blender",
            "name": "Blender",
            "role": "后台绑定/加工/渲染",
            "path": settings.blender_path,
            "version": blender_version.replace("Blender ", "") if blender_ok else "",
            "status": "ready" if blender_ok and _path_exists(settings.blender_path) else "blocked",
            "ready": bool(blender_ok and _path_exists(settings.blender_path)),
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
            "path": settings.godot_path,
            "version": godot_version.replace("Godot Engine ", "") if godot_ok else "",
            "status": "ready" if godot_ok and _path_exists(settings.godot_path) else "blocked",
            "ready": bool(godot_ok and _path_exists(settings.godot_path)),
            "reason": godot_err or "",
            "fallback": "",
        },
    ]
    optional = _probe_optional(settings)
    fallback_active = any(item["status"] != "ready" for item in optional)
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
        "offline_ready": all(item["ready"] for item in core),
        "fallback_active": fallback_active,
        "fallback_summary": "UniRig 不可用，已选用标准骨架与自动权重。" if not next((x for x in optional if x["id"] == "unirig"), {}).get("ready", False) else "UniRig 可选能力已探测就绪。",
        "paid_cloud_enabled": False,
    }
