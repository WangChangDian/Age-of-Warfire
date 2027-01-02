"""Atomic P3 render timeline, event-index and packaged-sound synchronization.

The render exporter owns three coupled artifacts under one render directory:
``manifest.json`` (event/sound metadata), ``events.json`` and the referenced
files below ``sounds/``.  The API timeline editor must never mutate those files
piecemeal.  This module validates a complete replacement first, stages every
file on the same filesystem, and commits with rollback on any replacement
failure.
"""
from __future__ import annotations

import copy
import fcntl
import hashlib
import json
import math
import os
import re
import shutil
import tempfile
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from . import db
from .config import Settings

EVENTS_FILENAME = "events.json"
MANIFEST_FILENAME = "manifest.json"
SOUNDS_DIRNAME = "sounds"
ALLOWED_AUDIO_SUFFIXES = {".wav", ".ogg", ".mp3"}
_SOUND_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
_THREAD_LOCKS: dict[str, threading.RLock] = {}
_THREAD_LOCKS_GUARD = threading.Lock()


class RenderTimelineError(ValueError):
    """Structured validation or atomic-commit failure for render timelines."""

    def __init__(self, message: str, *, code: str = "render_timeline_invalid", status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.status_code = int(status_code)


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _json_bytes(value: Any) -> bytes:
    try:
        text = json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    except (TypeError, ValueError) as exc:
        raise RenderTimelineError(f"时间轴数据无法序列化为 JSON: {exc}") from exc
    return text.encode("utf-8")


def _compact_events_hash(events: Sequence[Mapping[str, Any]]) -> str:
    payload = json.dumps(
        list(events), ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")
    return _sha256_bytes(payload)


def _read_manifest(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise RenderTimelineError(f"渲染 manifest 不存在: {path}", code="manifest_missing", status_code=404)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RenderTimelineError(f"渲染 manifest 无法读取或解析: {exc}", code="manifest_invalid", status_code=409) from exc
    if not isinstance(payload, dict):
        raise RenderTimelineError("渲染 manifest 根节点必须是对象", code="manifest_invalid", status_code=409)
    return payload


def _finite_float(value: Any, *, field: str) -> float:
    if isinstance(value, bool):
        raise RenderTimelineError(f"{field} 不能是布尔值")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise RenderTimelineError(f"{field} 必须是数字") from exc
    if not math.isfinite(number):
        raise RenderTimelineError(f"{field} 必须是有限数字")
    return number


def _profile_duration(profile: Mapping[str, Any]) -> tuple[float, bool]:
    loop = bool(profile.get("loop", False))
    raw = profile.get("duration_seconds")
    duration = 0.0
    if raw is not None:
        duration = _finite_float(raw, field="profile.duration_seconds")
        if duration < 0:
            raise RenderTimelineError("profile.duration_seconds 不能为负数")
    fps = int(_finite_float(profile.get("fps", 0) or 0, field="profile.fps"))
    columns = int(_finite_float(profile.get("frame_count", 0) or 0, field="profile.frame_count"))
    if duration <= 0 and fps > 0 and columns > 0:
        # Loop clips sample [0, T); non-loop clips keep both endpoints.
        duration = float(columns if loop else max(0, columns - 1)) / float(fps)
    return duration, loop


def _normalize_event(
    raw: Any,
    *,
    action: str,
    duration: float,
    loop: bool,
    index: int,
) -> dict[str, Any]:
    if not isinstance(raw, Mapping):
        raise RenderTimelineError(f"事件 #{index} 必须是对象")
    raw_event = dict(raw)
    raw_action = raw_event.get("action")
    if raw_action not in (None, "") and str(raw_action) != action:
        raise RenderTimelineError(f"事件 #{index} 的 action 与渲染片段不一致: {raw_action!r} != {action!r}")

    # Accept the legacy `type` key on input, but emit only canonical `event_type`.
    et_raw = raw_event.get("event_type")
    legacy_raw = raw_event.get("type")
    et = str(et_raw).strip() if et_raw is not None and str(et_raw).strip() else ""
    legacy = str(legacy_raw).strip() if legacy_raw is not None and str(legacy_raw).strip() else ""
    if et and legacy and et != legacy:
        raise RenderTimelineError(f"事件 #{index} 的 event_type 与旧 type 冲突: {et!r} != {legacy!r}")
    event_type = et or legacy or "event"
    if not event_type:
        raise RenderTimelineError(f"事件 #{index} 缺少 event_type")

    time_raw = raw_event.get("time_seconds", raw_event.get("time", 0.0))
    time_seconds = _finite_float(time_raw, field=f"events[{index}].time_seconds")
    if time_seconds < 0:
        raise RenderTimelineError(f"事件 #{index} 时间不能为负: {time_seconds}")
    time_seconds = round(time_seconds, 6)
    if time_seconds < 0.0:
        time_seconds = 0.0
    if duration > 0:
        if loop:
            # Loop clips live on [0, T).  An event exactly on the wrap point would
            # have ambiguous identity between the old and new cycle.
            if time_seconds >= duration - 1e-9:
                raise RenderTimelineError(
                    f"循环事件 #{index} 必须位于 [0, {duration:.6f})，当前 {time_seconds:.6f}"
                )
        elif time_seconds > duration + 1e-6:
            raise RenderTimelineError(
                f"事件 #{index} 超出片段时长 {duration:.6f}s: {time_seconds:.6f}s"
            )
    elif time_seconds > 1e-6:
        raise RenderTimelineError(f"零时长片段只允许 0 秒事件，当前 {time_seconds:.6f}s")

    event_id_raw = raw_event.get("id")
    event_id: str | None
    if event_id_raw is None or str(event_id_raw).strip() == "":
        event_id = None
    else:
        event_id = str(event_id_raw).strip()

    sound_raw = raw_event.get("sound_id")
    sound_id: str | None
    if sound_raw is None or str(sound_raw).strip() == "":
        sound_id = None
    else:
        sound_id = str(sound_raw).strip()
        if not _SOUND_ID_RE.fullmatch(sound_id):
            raise RenderTimelineError(f"事件 #{index} 的 sound_id 非法: {sound_id!r}")

    target_raw = raw_event.get("target", {})
    if target_raw is None:
        target_raw = {}
    if not isinstance(target_raw, Mapping):
        raise RenderTimelineError(f"事件 #{index} 的 target 必须是对象")
    target = copy.deepcopy(dict(target_raw))

    metadata_raw = raw_event.get("metadata")
    if metadata_raw is not None and not isinstance(metadata_raw, Mapping):
        raise RenderTimelineError(f"事件 #{index} 的 metadata 必须是对象")

    label_raw = raw_event.get("label")
    label = None if label_raw is None else str(label_raw)

    canonical: dict[str, Any] = {
        "id": event_id,
        "action": action,
        "time_seconds": time_seconds,
        "event_type": event_type,
        "label": label,
        "sound_id": sound_id,
        "target": target,
    }
    if isinstance(metadata_raw, Mapping) and metadata_raw:
        canonical["metadata"] = copy.deepcopy(dict(metadata_raw))

    try:
        json.dumps(canonical, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise RenderTimelineError(f"事件 #{index} 包含不可序列化字段: {exc}") from exc
    return canonical


def _sound_library(settings: Settings) -> dict[str, dict[str, Any]]:
    db.sync_template_library(settings)
    resolved: dict[str, dict[str, Any]] = {}
    for item in db.list_library(settings, "sound"):
        meta = item.get("metadata") if isinstance(item.get("metadata"), dict) else {}
        candidates = {
            str(meta.get("id") or "").strip(),
            str(item.get("id") or "").strip(),
            str(item.get("id") or "").removeprefix("sound:").strip(),
        }
        for key in candidates:
            if key:
                resolved[key] = item
    return resolved


def _resolve_source_sound(settings: Settings, item: Mapping[str, Any], sound_id: str) -> Path:
    rel = item.get("path")
    if not rel:
        raise RenderTimelineError(
            f"音效 {sound_id!r} 缺少库文件路径", code="sound_path_missing", status_code=409
        )
    src = Path(str(rel))
    if not src.is_absolute():
        src = settings.app_root / src
    src = src.resolve()
    allowed_root = (settings.app_root / "resources" / "sounds").resolve()
    if src != allowed_root and allowed_root not in src.parents:
        raise RenderTimelineError(
            f"音效 {sound_id!r} 路径超出 resources/sounds: {src}",
            code="sound_path_invalid",
            status_code=409,
        )
    if not src.is_file():
        raise RenderTimelineError(
            f"音效 {sound_id!r} 源文件不存在: {src}", code="sound_missing", status_code=409
        )
    if src.suffix.lower() not in ALLOWED_AUDIO_SUFFIXES:
        raise RenderTimelineError(
            f"音效 {sound_id!r} 格式不受支持: {src.suffix or '(无扩展名)'}",
            code="sound_format_invalid",
            status_code=409,
        )
    return src


def _build_sound_entries(
    settings: Settings,
    events: Sequence[Mapping[str, Any]],
) -> tuple[list[dict[str, Any]], dict[Path, bytes]]:
    referenced = sorted({str(e["sound_id"]) for e in events if e.get("sound_id")})
    if not referenced:
        return [], {}
    library = _sound_library(settings)
    entries: list[dict[str, Any]] = []
    files: dict[Path, bytes] = {}
    for sound_id in referenced:
        item = library.get(sound_id)
        if item is None:
            raise RenderTimelineError(
                f"未知音效 sound_id: {sound_id}", code="sound_unknown", status_code=400
            )
        src = _resolve_source_sound(settings, item, sound_id)
        try:
            data = src.read_bytes()
        except OSError as exc:
            raise RenderTimelineError(
                f"无法读取音效 {sound_id!r}: {exc}", code="sound_unreadable", status_code=409
            ) from exc
        if not data:
            raise RenderTimelineError(
                f"音效 {sound_id!r} 为空文件", code="sound_empty", status_code=409
            )
        filename = f"{sound_id.replace('.', '_')}{src.suffix.lower()}"
        rel_path = Path(SOUNDS_DIRNAME) / filename
        entries.append({
            "id": sound_id,
            "path": rel_path.as_posix(),
            "sha256": _sha256_bytes(data),
            "bytes": len(data),
        })
        files[rel_path] = data
    return entries, files


def _write_staged(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())


def _thread_lock(key: str) -> threading.RLock:
    with _THREAD_LOCKS_GUARD:
        return _THREAD_LOCKS.setdefault(key, threading.RLock())


_LOCK_STATE = threading.local()


@contextmanager
def _named_lock(key: str):
    lock = _thread_lock(key)
    with lock:
        active = getattr(_LOCK_STATE, "active", None)
        if active is None:
            active = {}
            _LOCK_STATE.active = active
        if key in active:
            active[key] = int(active[key]) + 1
            try:
                yield
            finally:
                active[key] = int(active[key]) - 1
            return
        lock_root = Path(tempfile.gettempdir()) / f"warfire-render-events-{getattr(os, 'getuid', lambda: 0)()}"
        lock_root.mkdir(parents=True, exist_ok=True)
        lock_name = hashlib.sha256(key.encode("utf-8")).hexdigest() + ".lock"
        with (lock_root / lock_name).open("a+b") as handle:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            active[key] = 1
            try:
                yield
            finally:
                active.pop(key, None)
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


@contextmanager
def _timeline_lock(out_dir: Path):
    with _named_lock(f"render-dir:{Path(out_dir).resolve()}"):
        yield


def render_edit_lock(out_dir: Path | str):
    """Public per-render-directory advisory lock shared by timeline/mask edits.

    Re-entrant within the same thread so a caller may hold the edit lock while
    invoking ``sync_render_timeline`` (which takes the same lock internally).
    """
    return _timeline_lock(Path(out_dir).resolve())


def timeline_edit_lock(
    settings: Settings,
    asset_id: str,
    version: str,
    action: str,
):
    """Serialize DB timeline CAS and render synchronization for one timeline."""
    workspace = Path(settings.workspace_root).resolve()
    return _named_lock(f"timeline:{workspace}:{asset_id}:{version}:{action}")


def append_render_edit_audit(
    out_dir: Path | str,
    *,
    render_id: str,
    kind: str,
    status: str,
    errors: Sequence[Any] | None = None,
    detail: Mapping[str, Any] | None = None,
) -> None:
    """Append a durable JSONL audit record for timeline/mask edit attempts."""
    root = Path(out_dir)
    if not root.is_dir():
        return
    payload: dict[str, Any] = {
        "ts": _now(),
        "render_id": str(render_id),
        "kind": str(kind),
        "status": str(status),
        "errors": [str(item) for item in (errors or [])],
    }
    if detail:
        payload["detail"] = dict(detail)
    line = json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n"
    audit_path = root / "edit_audit.jsonl"
    with audit_path.open("a", encoding="utf-8") as handle:
        handle.write(line)
        handle.flush()
        os.fsync(handle.fileno())


def _replace_file(source: Path, target: Path) -> None:
    """Indirection used by commit (and fault-injection tests)."""
    os.replace(source, target)


def _remove_file(path: Path) -> None:
    """Indirection used by stale-sound cleanup (and fault-injection tests)."""
    path.unlink()


def _relative_target(out_dir: Path, rel: Path) -> Path:
    target = (out_dir / rel).resolve()
    if target != out_dir and out_dir not in target.parents:
        raise RenderTimelineError(f"导出相对路径越界: {rel}")
    return target


def sync_render_timeline(
    settings: Settings,
    *,
    manifest_path: Path | str,
    events: Sequence[Mapping[str, Any]],
    action: str | None = None,
) -> dict[str, Any]:
    """Atomically replace a completed P3 render's timeline metadata and sounds.

    Parameters
    ----------
    settings:
        Current application settings (used to resolve the seeded sound library).
    manifest_path:
        Existing render ``manifest.json``.  Its parent directory is the render
        export directory containing ``events.json`` and ``sounds/``.
    events:
        The complete replacement timeline.  ``event_type`` and legacy ``type``
        are accepted; output is always canonical ``event_type`` only.
    action:
        Optional guard supplied by the API.  Must match ``manifest["action"]``.

    Returns
    -------
    dict
        Structured summary with the new event/sound counts, hashes and staged
        target paths.  No file is touched until every validation and staging
        step has succeeded.
    """
    manifest_path = Path(manifest_path).expanduser().resolve()
    out_dir = manifest_path.parent
    if not out_dir.is_dir():
        raise RenderTimelineError(f"渲染输出目录不存在: {out_dir}", code="render_dir_missing", status_code=404)
    with _timeline_lock(out_dir):
        if not manifest_path.is_file():
            raise RenderTimelineError(
                f"渲染 manifest 不存在: {manifest_path}", code="manifest_missing", status_code=404
            )
        try:
            manifest_original_bytes = manifest_path.read_bytes()
        except OSError as exc:
            raise RenderTimelineError(
                f"渲染 manifest 无法读取: {exc}", code="manifest_invalid", status_code=409
            ) from exc
        manifest = _read_manifest(manifest_path)
        manifest_action = str(manifest.get("action") or "").strip()
        if not manifest_action:
            raise RenderTimelineError("渲染 manifest 缺少 action", code="manifest_invalid", status_code=409)
        if action is not None and str(action) != manifest_action:
            raise RenderTimelineError(
                f"时间轴 action 与渲染不一致: {action!r} != {manifest_action!r}",
                code="action_mismatch",
                status_code=400,
            )
        profile = manifest.get("profile")
        if not isinstance(profile, Mapping):
            raise RenderTimelineError("渲染 manifest 缺少 profile", code="manifest_invalid", status_code=409)
        duration, loop = _profile_duration(profile)

        if isinstance(events, (str, bytes, Mapping)) or not isinstance(events, Sequence):
            raise RenderTimelineError("events 必须是事件对象数组")
        canonical_events: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        for index, raw in enumerate(events):
            normalized = _normalize_event(
                raw, action=manifest_action, duration=duration, loop=loop, index=index
            )
            event_id = normalized.get("id")
            if event_id:
                if event_id in seen_ids:
                    raise RenderTimelineError(f"重复事件 ID: {event_id}")
                seen_ids.add(event_id)
            canonical_events.append(normalized)
        canonical_events.sort(
            key=lambda e: (
                float(e["time_seconds"]),
                str(e.get("id") or ""),
                str(e["event_type"]),
            )
        )

        sound_entries, sound_files = _build_sound_entries(settings, canonical_events)
        sound_ids = [entry["id"] for entry in sound_entries]
        if len(sound_ids) != len(set(sound_ids)):
            raise RenderTimelineError("打包音效 ID 重复", code="sound_duplicate", status_code=409)

        events_payload = {
            "schema_version": 1,
            "action": manifest_action,
            "events": canonical_events,
        }
        events_bytes = _json_bytes(events_payload)
        events_manifest_sha256 = _sha256_bytes(events_bytes)
        events_hash = _compact_events_hash(canonical_events)
        # Verify the file bytes round-trip before adding their digest to manifest.
        try:
            decoded = json.loads(events_bytes.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise RenderTimelineError(f"events.json 序列化校验失败: {exc}") from exc
        if decoded != events_payload:
            raise RenderTimelineError("events.json 序列化往返不一致")

        new_manifest = copy.deepcopy(manifest)
        new_manifest["events"] = canonical_events
        new_manifest["events_manifest"] = EVENTS_FILENAME
        new_manifest["events_hash"] = events_hash
        new_manifest["events_manifest_sha256"] = events_manifest_sha256
        new_manifest["events_manifest_bytes"] = len(events_bytes)
        new_manifest["events_count"] = len(canonical_events)
        new_manifest["sounds"] = sound_entries
        new_manifest["sounds_count"] = len(sound_entries)
        new_manifest["events_updated_at"] = _now()
        try:
            from .pipeline import _render_cache_dependencies

            dependency_snapshot, _ = _render_cache_dependencies(settings, canonical_events)
            new_manifest["render_dependencies_sha256"] = dependency_snapshot["sha256"]
        except Exception as exc:  # noqa: BLE001
            raise RenderTimelineError(
                f"渲染依赖指纹计算失败: {exc}",
                code="render_dependency_invalid",
                status_code=409,
            ) from exc
        manifest_bytes = _json_bytes(new_manifest)
        manifest_sha256 = _sha256_bytes(manifest_bytes)

        events_path = out_dir / EVENTS_FILENAME
        sounds_dir = out_dir / SOUNDS_DIRNAME
        desired_sound_paths = {
            _relative_target(out_dir, Path(entry["path"])) for entry in sound_entries
        }
        existing_sound_files: set[Path] = set()
        if sounds_dir.is_dir():
            for child in sounds_dir.iterdir():
                if child.is_symlink():
                    raise RenderTimelineError(
                        f"sounds/ 中不允许符号链接: {child.name}",
                        code="sound_layout_invalid",
                        status_code=409,
                    )
                if child.is_dir():
                    raise RenderTimelineError(
                        f"sounds/ 中出现未预期子目录: {child.name}",
                        code="sound_layout_invalid",
                        status_code=409,
                    )
                existing_sound_files.add(child.resolve())
        stale_sound_files = sorted(existing_sound_files - desired_sound_paths)

        stage_dir = Path(tempfile.mkdtemp(prefix=".render-timeline-", dir=str(out_dir)))
        try:
            staged_root = stage_dir / "staged"
            backup_root = stage_dir / "backup"
            staged_files: dict[Path, Path] = {}
            for rel_path, data in sound_files.items():
                staged = staged_root / rel_path
                _write_staged(staged, data)
                staged_files[_relative_target(out_dir, rel_path)] = staged
                if _sha256_bytes(staged.read_bytes()) != next(
                    entry["sha256"] for entry in sound_entries
                    if entry["path"] == rel_path.as_posix()
                ):
                    raise RenderTimelineError(f"暂存音效哈希不一致: {rel_path}")
            staged_events = staged_root / EVENTS_FILENAME
            _write_staged(staged_events, events_bytes)
            if _sha256_bytes(staged_events.read_bytes()) != events_manifest_sha256:
                raise RenderTimelineError("暂存 events.json 哈希不一致")
            staged_manifest = staged_root / MANIFEST_FILENAME
            _write_staged(staged_manifest, manifest_bytes)
            if _sha256_bytes(staged_manifest.read_bytes()) != manifest_sha256:
                raise RenderTimelineError("暂存 manifest.json 哈希不一致")

            # Every path we may modify is backed up before the first target write.
            all_targets = sorted(
                {manifest_path, events_path, *desired_sound_paths, *stale_sound_files},
                key=str,
            )
            backups: dict[Path, Path] = {}
            existed: dict[Path, bool] = {}
            for index, target in enumerate(all_targets):
                if target.exists():
                    backup = backup_root / f"{index:03d}-{target.name}"
                    backup.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(target, backup)
                    backups[target] = backup
                    existed[target] = True
                else:
                    existed[target] = False

            sounds_dir_existed = sounds_dir.exists()
            applied = False
            try:
                # Optimistic conflict detection: a concurrent mask edit may
                # have replaced manifest.json while we staged this timeline.
                if manifest_path.read_bytes() != manifest_original_bytes:
                    raise RenderTimelineError(
                        "manifest.json 在时间轴同步期间被其他操作修改，已取消提交",
                        code="manifest_conflict",
                        status_code=409,
                    )
                sounds_dir.mkdir(parents=True, exist_ok=True)
                applied = True
                for target in sorted(staged_files, key=str):
                    _replace_file(staged_files[target], target)
                for target in stale_sound_files:
                    _remove_file(target)
                _replace_file(staged_events, events_path)
                _replace_file(staged_manifest, manifest_path)
            except Exception as exc:  # noqa: BLE001
                rollback_errors: list[str] = []
                if applied:
                    for target in all_targets:
                        try:
                            if existed.get(target) and target in backups:
                                target.parent.mkdir(parents=True, exist_ok=True)
                                os.replace(backups[target], target)
                            elif target.exists():
                                target.unlink()
                        except Exception as rollback_exc:  # noqa: BLE001
                            rollback_errors.append(f"{target}: {rollback_exc}")
                if not sounds_dir_existed and sounds_dir.is_dir():
                    try:
                        sounds_dir.rmdir()
                    except OSError:
                        pass
                detail = f"时间轴原子同步失败: {exc}"
                if rollback_errors:
                    detail += "；回滚异常: " + " | ".join(rollback_errors)
                code = exc.code if isinstance(exc, RenderTimelineError) else "render_timeline_commit_failed"
                status_code = exc.status_code if isinstance(exc, RenderTimelineError) else 409
                raise RenderTimelineError(detail, code=code, status_code=status_code) from exc
        finally:
            shutil.rmtree(stage_dir, ignore_errors=True)

        return {
            "ok": True,
            "synced": 1,
            "manifest_path": str(manifest_path),
            "events_manifest": EVENTS_FILENAME,
            "events_manifest_path": str(events_path),
            "events_count": len(canonical_events),
            "events_hash": events_hash,
            "events_manifest_sha256": events_manifest_sha256,
            "sounds_count": len(sound_entries),
            "sounds": copy.deepcopy(sound_entries),
            "manifest_sha256": manifest_sha256,
        }


def validate_render_timeline(
    out_dir: Path | str,
    manifest: Mapping[str, Any] | None = None,
    *,
    manifest_path: Path | str | None = None,
) -> dict[str, Any]:
    """Read-only consistency check for an exported P3 render timeline.

    Legacy initial exports created before this helper are accepted when they
    already have matching ``events.json``/``sounds``; optional hash/count fields
    are verified whenever present.  Outputs of :func:`sync_render_timeline` are
    checked strictly for those fields.
    """
    out_dir = Path(out_dir).expanduser().resolve()
    checks: list[dict[str, Any]] = []
    errors: list[str] = []

    def check(cid: str, ok: bool, detail: str) -> None:
        checks.append({"id": cid, "status": "pass" if ok else "fail", "detail": detail})
        if not ok:
            errors.append(f"{cid}: {detail}")

    if manifest is None:
        mpath = Path(manifest_path).expanduser().resolve() if manifest_path else out_dir / MANIFEST_FILENAME
        try:
            loaded = json.loads(mpath.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            check("manifest_readable", False, str(exc))
            return {"ok": False, "checks": checks, "errors": errors}
        if not isinstance(loaded, dict):
            check("manifest_object", False, "manifest 根节点不是对象")
            return {"ok": False, "checks": checks, "errors": errors}
        manifest = loaded
    else:
        manifest = dict(manifest)

    action = str(manifest.get("action") or "").strip()
    check("manifest_action", bool(action), action or "缺少 action")
    manifest_events = manifest.get("events")
    check("manifest_events_array", isinstance(manifest_events, list), f"type={type(manifest_events).__name__}")
    events_list: list[dict[str, Any]] = []
    if isinstance(manifest_events, list):
        valid_shape = True
        no_legacy_type = True
        unique_ids = True
        seen_ids: set[str] = set()
        for index, raw in enumerate(manifest_events):
            if not isinstance(raw, dict):
                valid_shape = False
                continue
            if "type" in raw:
                no_legacy_type = False
            if not isinstance(raw.get("event_type"), str) or not str(raw.get("event_type")).strip():
                valid_shape = False
            event_id = raw.get("id")
            if event_id:
                if str(event_id) in seen_ids:
                    unique_ids = False
                seen_ids.add(str(event_id))
            events_list.append(dict(raw))
        check("event_structure", valid_shape, f"{len(events_list)} events")
        check("event_type_canonical", no_legacy_type, "事件仅使用 event_type，不写出旧 type")
        check("event_ids_unique", unique_ids, f"{len(seen_ids)} unique IDs")

    events_path = out_dir / EVENTS_FILENAME
    events_payload: dict[str, Any] | None = None
    events_file_bytes: bytes | None = None
    if not events_path.is_file():
        check("events_json_exists", False, str(events_path))
    else:
        try:
            events_file_bytes = events_path.read_bytes()
            parsed = json.loads(events_file_bytes.decode("utf-8"))
            if isinstance(parsed, dict):
                events_payload = parsed
            else:
                check("events_json_object", False, "events.json 根节点不是对象")
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            check("events_json_parse", False, str(exc))
    if events_payload is not None and isinstance(manifest_events, list):
        check("events_json_matches_manifest", events_payload.get("events") == manifest_events, "events.json 与 manifest.events 一致")
        check("events_json_action", events_payload.get("action") == action, str(events_payload.get("action")))
        check("events_json_schema_version", events_payload.get("schema_version") == 1, str(events_payload.get("schema_version")))
        if "events_hash" in manifest and isinstance(manifest_events, list):
            expected_hash = _compact_events_hash(manifest_events)
            check("events_hash", manifest.get("events_hash") == expected_hash, str(manifest.get("events_hash")))
        if "events_manifest_sha256" in manifest and events_file_bytes is not None:
            check(
                "events_manifest_sha256",
                manifest.get("events_manifest_sha256") == _sha256_bytes(events_file_bytes),
                str(manifest.get("events_manifest_sha256")),
            )
        if "events_count" in manifest and isinstance(manifest_events, list):
            check("events_count", manifest.get("events_count") == len(manifest_events), str(manifest.get("events_count")))
    check("events_manifest_field", manifest.get("events_manifest") == EVENTS_FILENAME, str(manifest.get("events_manifest")))

    referenced_sounds = sorted({
        str(ev.get("sound_id")) for ev in events_list
        if isinstance(ev, dict) and ev.get("sound_id")
    })
    manifest_sounds = manifest.get("sounds")
    check("manifest_sounds_array", isinstance(manifest_sounds, list), f"type={type(manifest_sounds).__name__}")
    sound_ok = isinstance(manifest_sounds, list)
    sound_ids: list[str] = []
    listed_paths: set[Path] = set()
    if isinstance(manifest_sounds, list):
        for index, raw in enumerate(manifest_sounds):
            if not isinstance(raw, dict):
                sound_ok = False
                continue
            sid = str(raw.get("id") or "")
            rel = str(raw.get("path") or "")
            sound_ids.append(sid)
            rel_path = Path(rel)
            target = None
            if rel and not rel_path.is_absolute():
                try:
                    target = _relative_target(out_dir, rel_path)
                except RenderTimelineError:
                    target = None
            if target is None or target.parent != (out_dir / SOUNDS_DIRNAME).resolve():
                check(f"sound_path_{index}", False, rel or "缺少 path")
                sound_ok = False
                continue
            if not target.is_file():
                check(f"sound_exists_{index}", False, rel)
                sound_ok = False
                continue
            data = target.read_bytes()
            if raw.get("sha256") != _sha256_bytes(data):
                check(f"sound_sha256_{index}", False, rel)
                sound_ok = False
            if raw.get("bytes") != len(data):
                check(f"sound_bytes_{index}", False, rel)
                sound_ok = False
            listed_paths.add(target.resolve())
        check("manifest_sounds", sound_ok, f"{len(manifest_sounds)} entries")
        check("sound_ids_unique", len(sound_ids) == len(set(sound_ids)), f"{len(sound_ids)} entries")
        check(
            "sounds_match_event_references",
            sorted(set(sound_ids)) == referenced_sounds,
            f"manifest={sorted(set(sound_ids))}, events={referenced_sounds}",
        )
        if "sounds_count" in manifest:
            check("sounds_count", manifest.get("sounds_count") == len(manifest_sounds), str(manifest.get("sounds_count")))

    sounds_dir = out_dir / SOUNDS_DIRNAME
    if sounds_dir.is_dir():
        actual_files = {
            child.resolve() for child in sounds_dir.iterdir() if child.is_file()
        }
        unexpected = sorted(str(p.name) for p in actual_files - listed_paths)
        check("sounds_no_stale_files", not unexpected, "残留: " + ", ".join(unexpected) if unexpected else "无残留")
    elif listed_paths:
        check("sounds_dir_exists", False, str(sounds_dir))

    return {"ok": all(c["status"] == "pass" for c in checks), "checks": checks, "errors": errors}
