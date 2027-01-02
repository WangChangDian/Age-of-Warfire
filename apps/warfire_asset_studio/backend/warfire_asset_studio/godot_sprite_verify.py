"""Real Godot 4.8 playback/event/audio acceptance for P3 sprite atlases."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from .config import Settings
from .environment import effective_tool_path
from .render_events import EVENTS_FILENAME, SOUNDS_DIRNAME, validate_render_timeline
from .subprocess_env import clean_subprocess_env

_REPORT_MARKER = "WAS_SPRITE_VERIFY_JSON "
GODOT_SPRITE_VERIFY_RULE_VERSION = "godot-sprite-atlas-v2"


def _run(
    godot: str,
    project_dir: Path,
    *args: str,
    temp_dir: Path,
    timeout: int = 180,
) -> subprocess.CompletedProcess[str]:
    temp_dir.mkdir(parents=True, exist_ok=True)
    return subprocess.run(
        [godot, "--headless", "--path", str(project_dir), *args],
        text=True,
        capture_output=True,
        timeout=timeout,
        env=clean_subprocess_env(temp_dir=temp_dir),
    )


def _read_json_file(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, path)
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)


def _safe_sound_target(project_dir: Path, rel_path: str) -> Path:
    rel = Path(rel_path)
    if rel.is_absolute() or not rel.parts or rel.parts[0] != SOUNDS_DIRNAME or ".." in rel.parts:
        raise ValueError(f"非法音效相对路径: {rel_path!r}")
    target = (project_dir / rel).resolve()
    allowed = (project_dir / SOUNDS_DIRNAME).resolve()
    if allowed not in target.parents:
        raise ValueError(f"音效路径越界: {rel_path!r}")
    return target


def _prepare_project(
    settings: Settings,
    *,
    atlas_path: Path,
    mask_atlas_path: Path,
    manifest_path: Path,
    project_dir: Path,
    report: dict[str, Any],
) -> bool:
    content_dir = manifest_path.resolve().parent
    try:
        manifest = _read_json_file(manifest_path)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        report["errors"].append(f"manifest 读取失败: {exc}")
        return False
    if not isinstance(manifest, dict):
        report["errors"].append("manifest 根节点必须是对象")
        return False
    report["render_id"] = manifest.get("render_id")

    timeline_validation = validate_render_timeline(content_dir, manifest)
    report["timeline_validation"] = timeline_validation
    if not timeline_validation.get("ok"):
        report["errors"].extend(
            f"时间轴/事件一致性失败: {item}" for item in (timeline_validation.get("errors") or ["未知错误"])
        )
        return False

    if project_dir.exists():
        shutil.rmtree(project_dir)
    shutil.copytree(settings.app_root / "resources" / "godot_acceptance", project_dir)
    shutil.copy2(atlas_path, project_dir / "atlas.png")
    shutil.copy2(mask_atlas_path, project_dir / "mask_atlas.png")
    shutil.copy2(manifest_path, project_dir / "manifest.json")
    events_source = content_dir / EVENTS_FILENAME
    if not events_source.is_file():
        report["errors"].append(f"events.json 缺失: {events_source}")
        return False
    shutil.copy2(events_source, project_dir / EVENTS_FILENAME)

    for index, sound in enumerate(manifest.get("sounds") or []):
        if not isinstance(sound, dict):
            report["errors"].append(f"sounds[{index}] 不是对象")
            return False
        rel_path = str(sound.get("path") or "")
        if not rel_path:
            report["errors"].append(f"sounds[{index}] 缺少 path")
            return False
        source = (content_dir / rel_path).resolve()
        if content_dir not in source.parents or not source.is_file():
            report["errors"].append(f"打包音效缺失: {rel_path}")
            return False
        try:
            target = _safe_sound_target(project_dir, rel_path)
        except ValueError as exc:
            report["errors"].append(str(exc))
            return False
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    return True


def verify_sprite_atlas(
    settings: Settings,
    *,
    atlas_path: Path,
    mask_atlas_path: Path,
    manifest_path: Path,
    out_dir: Path,
    timeout: int = 180,
) -> dict[str, Any]:
    """Import a P3 atlas into Godot and run real playback/event/audio checks.

    The scene is driven by Godot's actual ``_process(delta)`` loop.  It checks
    loop wrapping without double dispatch, non-loop clamping to the last frame,
    event ``event_type`` consistency, real ``AudioStreamPlayer`` start/finish
    callbacks, anchor placement and the beauty/mask atlases.
    """
    atlas_path = Path(atlas_path)
    mask_atlas_path = Path(mask_atlas_path)
    manifest_path = Path(manifest_path)
    project_dir = Path(out_dir) / "godot_sprite_project"
    work_temp = Path(out_dir) / "godot_sprite_tmp"
    report: dict[str, Any] = {
        "ok": False,
        "rule_version": GODOT_SPRITE_VERIFY_RULE_VERSION,
        "source_manifest": str(manifest_path),
        "project_dir": str(project_dir),
        "steps": [],
        "errors": [],
    }
    godot = str(effective_tool_path(settings, "godot_path"))
    if not Path(godot).is_file():
        report["errors"].append(f"Godot 可执行文件不存在: {godot}")
        return report
    for label, path in (("atlas", atlas_path), ("mask_atlas", mask_atlas_path), ("manifest", manifest_path)):
        if not Path(path).is_file():
            report["errors"].append(f"{label} 文件不存在: {path}")
            return report
    if not _prepare_project(
        settings,
        atlas_path=atlas_path,
        mask_atlas_path=mask_atlas_path,
        manifest_path=manifest_path,
        project_dir=project_dir,
        report=report,
    ):
        return report

    try:
        first = _run(godot, project_dir, "--import", temp_dir=work_temp, timeout=timeout)
    except subprocess.TimeoutExpired:
        report["errors"].append("Godot 导入超时")
        return report
    report["steps"].append({
        "name": "godot_import",
        "returncode": first.returncode,
        "stdout_tail": first.stdout[-800:],
        "stderr_tail": first.stderr[-800:],
    })
    if first.returncode != 0:
        report["errors"].append(f"Godot 导入失败: {(first.stderr or first.stdout)[-800:]}")
        return report

    try:
        result = _run(
            godot, project_dir, "-s", "res://verify_sprite.gd", temp_dir=work_temp, timeout=timeout
        )
    except subprocess.TimeoutExpired:
        report["errors"].append("Godot 验收脚本超时")
        return report
    report["steps"].append({
        "name": "godot_verify",
        "returncode": result.returncode,
        "stdout_tail": result.stdout[-4000:],
        "stderr_tail": result.stderr[-1000:],
    })
    parsed = None
    for line in (result.stdout or "").splitlines():
        if line.startswith(_REPORT_MARKER):
            try:
                parsed = json.loads(line[len(_REPORT_MARKER):])
            except json.JSONDecodeError as exc:
                report["errors"].append(f"Godot 验收 JSON 解析失败: {exc}")
    if parsed is None:
        report["errors"].append("Godot 未返回 WAS_SPRITE_VERIFY_JSON")
        return report
    if not isinstance(parsed, dict):
        report["errors"].append("Godot 验收 JSON 根节点不是对象")
        return report
    report["godot_result"] = parsed
    report["rule_version"] = str(parsed.get("rule_version") or GODOT_SPRITE_VERIFY_RULE_VERSION)
    report["godot_version"] = str(parsed.get("godot_version") or "")
    if report["rule_version"] != GODOT_SPRITE_VERIFY_RULE_VERSION:
        report["errors"].append(
            f"Godot 图集验收规则版本不匹配: expected={GODOT_SPRITE_VERIFY_RULE_VERSION} actual={report['rule_version']}"
        )
    report["ok"] = bool(parsed.get("ok")) and result.returncode == 0
    if report["rule_version"] != GODOT_SPRITE_VERIFY_RULE_VERSION:
        report["ok"] = False
    if not report["ok"]:
        report["errors"].extend(str(x) for x in (parsed.get("failures") or ["Godot 图集验收失败"]))
    return report


def reverify_render_after_edit(
    settings: Settings,
    *,
    manifest_path: Path | str,
    out_dir: Path | str | None = None,
    update_manifest: bool = True,
    timeout: int = 180,
    report_filename: str = "godot_sprite_report.json",
    operation: str = "edit",
    report_manifest_path: Path | str | None = None,
) -> dict[str, Any]:
    """Re-run Pillow quality gates and real Godot acceptance after a render edit.

    Works for mask edits and timeline/event/sound edits: it validates the render
    output and timeline, runs a fresh Godot import/playback/event/audio
    acceptance in an isolated temporary project, writes ``manifest["quality"]``
    and ``manifest["godot"]`` atomically when ``update_manifest`` is true, and
    returns the complete report.  Callers must reject the edit (HTTP 409) when
    ``report["ok"]`` is false.
    """
    label = {"mask_edit": "遮罩编辑", "timeline_update": "时间轴更新"}.get(operation, "渲染编辑")
    manifest_path = Path(manifest_path).expanduser().resolve()
    out_dir = Path(out_dir).expanduser().resolve() if out_dir is not None else manifest_path.parent
    reported_manifest = (
        str(Path(report_manifest_path).expanduser().resolve())
        if report_manifest_path is not None
        else str(manifest_path)
    )
    report: dict[str, Any] = {
        "ok": False,
        "source_manifest": reported_manifest,
        "render_id": None,
        "godot_result": None,
        "manifest_path": str(manifest_path),
        "out_dir": str(out_dir),
        "quality": None,
        "timeline_validation": None,
        "godot": None,
        "errors": [],
    }
    try:
        manifest_original_bytes = manifest_path.read_bytes()
        manifest = json.loads(manifest_original_bytes.decode("utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        report["errors"].append(f"manifest 读取失败: {exc}")
        return report
    if not isinstance(manifest, dict):
        report["errors"].append("manifest 根节点必须是对象")
        return report
    report["render_id"] = manifest.get("render_id")

    from . import rendering

    quality: dict[str, Any]
    try:
        quality = rendering.validate_render_output(out_dir, manifest)
    except Exception as exc:  # noqa: BLE001
        quality = {"ok": False, "checks": [], "error": str(exc)}
    report["quality"] = quality
    manifest["quality"] = quality
    if not quality.get("ok"):
        report["errors"].append(f"{label}后图集质量门禁未通过")

    timeline_validation = validate_render_timeline(out_dir, manifest)
    report["timeline_validation"] = timeline_validation
    if not timeline_validation.get("ok"):
        report["errors"].extend(
            f"时间轴一致性失败: {item}" for item in (timeline_validation.get("errors") or ["未知错误"])
        )

    atlas_path = out_dir / str((manifest.get("atlas") or {}).get("path") or "atlases/atlas.png")
    mask_atlas_path = out_dir / str((manifest.get("mask_atlas") or {}).get("path") or "atlases/mask_atlas.png")
    if quality.get("ok") and timeline_validation.get("ok"):
        temp_root = settings.workspace_root / "tmp"
        temp_root.mkdir(parents=True, exist_ok=True)
        try:
            with tempfile.TemporaryDirectory(prefix="was_godot_mask_", dir=str(temp_root)) as temp_dir:
                godot_report = verify_sprite_atlas(
                    settings,
                    atlas_path=atlas_path,
                    mask_atlas_path=mask_atlas_path,
                    manifest_path=manifest_path,
                    out_dir=Path(temp_dir),
                    timeout=timeout,
                )
            report["godot"] = godot_report
            if isinstance(report["godot"], dict):
                report["godot"]["source_manifest"] = reported_manifest
            report["ok"] = bool(godot_report.get("ok"))
            if not report["ok"]:
                report["errors"].extend(str(x) for x in (godot_report.get("errors") or ["Godot 图集验收失败"]))
        except Exception as exc:  # noqa: BLE001
            report["errors"].append(f"Godot 重验异常: {exc}")
    else:
        report["godot"] = {
            "ok": False,
            "errors": ["前置图集/时间轴门禁失败，未运行 Godot"],
            "godot_result": {},
        }

    if update_manifest:
        try:
            godot_result = (report.get("godot") or {}).get("godot_result")
            result_payload = godot_result if isinstance(godot_result, dict) else {}
            report["source_manifest"] = reported_manifest
            report["render_id"] = manifest.get("render_id")
            report["godot_result"] = result_payload
            godot_payload = report.get("godot") if isinstance(report.get("godot"), dict) else {}
            report["rule_version"] = godot_payload.get("rule_version")
            report["godot_version"] = godot_payload.get("godot_version")
            if manifest_path.read_bytes() != manifest_original_bytes:
                raise RuntimeError("manifest.json 在 Godot 重验期间被其他操作修改，已取消写回")
            report_path = out_dir / report_filename
            _atomic_write_json(report_path, report)
            report_sha256 = hashlib.sha256(report_path.read_bytes()).hexdigest()
            manifest["godot"] = {
                "ok": bool(report.get("ok")),
                "rule_version": report.get("rule_version"),
                "godot_version": report.get("godot_version"),
                "result": result_payload,
                "report": report_filename,
                "report_sha256": report_sha256,
            }
            _atomic_write_json(manifest_path, manifest)
        except Exception as exc:  # noqa: BLE001
            report["ok"] = False
            report["errors"].append(f"重验结果写回失败: {exc}")
    return report

def reverify_render_after_mask_edit(
    settings: Settings,
    *,
    manifest_path: Path | str,
    out_dir: Path | str | None = None,
    update_manifest: bool = True,
    timeout: int = 180,
    report_filename: str = "godot_sprite_report.json",
) -> dict[str, Any]:
    return reverify_render_after_edit(
        settings,
        manifest_path=manifest_path,
        out_dir=out_dir,
        update_manifest=update_manifest,
        timeout=timeout,
        report_filename=report_filename,
        operation="mask_edit",
    )

