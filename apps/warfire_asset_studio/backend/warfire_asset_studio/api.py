from __future__ import annotations

import asyncio
import base64
import hashlib
import io
import json
import os
import secrets
import shutil
import tempfile
import time
from contextlib import ExitStack, asynccontextmanager
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from . import __version__, batch, db, generation, mounts
from .config import Settings, load_settings
from .environment import ToolConfigError, probe_environment, tool_paths_config, update_tool_path_overrides
from .glb_inspect import inspect_glb, sha256_file
from .importer import ImportRejected, import_glb_bytes
from .pipeline import JobRunner, compact_inspection, promote_version, reconcile_workspace_state
from .templates import load_templates

ALLOWED_IMPORT_KINDS = {"humanoid", "unit", "character", "building", "static", "environment", "mount", "vehicle", "chariot", "equipment"}
STATIC_KINDS = {"building", "static", "environment"}
HUMANOID_KINDS = {"humanoid", "unit", "character"}
JOB_TYPES = {"inspect", "rig", "static_export", "equip", "action", "actions", "mesh_repair", "weight_edit", "batch_item"}


class JobCreateBody(BaseModel):
    type: Literal["inspect", "rig", "static_export", "equip", "action", "actions", "mesh_repair", "weight_edit"]
    asset_id: str = Field(min_length=1)
    params: dict[str, Any] = Field(default_factory=dict)


class BatchCreateBody(BaseModel):
    name: str = "批量制作"
    asset_ids: list[str]
    selected_asset_ids: list[str] | None = None
    options: dict[str, Any] = Field(default_factory=dict)
    row_overrides: dict[str, dict[str, Any]] = Field(default_factory=dict)
    parent_snapshot_id: str | None = None


class BatchUpdateBody(BaseModel):
    name: str | None = None
    options: dict[str, Any] | None = None
    selected_asset_ids: list[str] | None = None
    row_overrides: dict[str, dict[str, Any] | None] | None = None
    revision: int | None = None


class BatchExecuteBody(BaseModel):
    revision: int | None = None
    preview_only: bool = False
    max_rows: int | None = Field(default=None, ge=1)


class AssemblyBody(BaseModel):
    items: list[dict[str, Any]] = Field(default_factory=list)


class VersionPromotionBody(BaseModel):
    reason: str | None = None
    actor: str | None = None


class RowRoundBody(BaseModel):
    asset_id: str
    patch: dict[str, Any] = Field(default_factory=dict)
    name: str | None = None


class RenderCreateBody(BaseModel):
    source_version: str | None = None
    action: str | None = None
    fps: int = Field(default=12, ge=1, le=60)
    frame_size: int = Field(default=128, ge=32, le=512)
    supersample: int = Field(default=1, ge=1, le=3)
    loop: bool = True
    frame_count: int | None = Field(default=None, ge=1, le=240)
    directions: list[str] | None = None
    mask_mode: Literal["material", "z_band", "combined"] = "combined"
    mask_material_indices: list[int] = Field(default_factory=list)
    mask_material_names: list[str] = Field(default_factory=list)
    mask_z_min_frac: float = Field(default=0.34, ge=0.0, le=1.0)
    mask_z_max_frac: float = Field(default=0.68, ge=0.0, le=1.0)
    include_equipment_in_mask: bool = False
    samples: int = Field(default=8, ge=1, le=64)


class MaskEditBody(BaseModel):
    direction: str
    frame: int = Field(ge=0)
    action: str | None = None
    mask_png_base64: str


class TimelinePutBody(BaseModel):
    action: str
    events: list[dict[str, Any]] = Field(default_factory=list)


class GenerationGroupBody(BaseModel):
    name: str = "未命名资产组"
    model_id: str = "trellis"
    prompt: str = ""
    pose_enabled: bool = False
    target_kind: str = "static"


class GenerationGroupPatch(BaseModel):
    name: str | None = None
    model_id: str | None = None
    prompt: str | None = None
    pose_enabled: bool | None = None
    selected: bool | None = None
    target_kind: str | None = None


class ReferenceOrderBody(BaseModel):
    ids: list[str]


class ReferenceUrlBody(BaseModel):
    url: str = Field(min_length=8, max_length=4096)
    view_label: str | None = Field(default=None, max_length=120)


class GenerationPreviewBody(BaseModel):
    group_ids: list[str] | None = None
    mode: Literal["simulated", "live"] = "simulated"


class GenerationConfirmationBody(BaseModel):
    group_ids: list[str] | None = None
    mode: Literal["simulated", "live"] = "live"
    idempotency_key: str = Field(min_length=8, max_length=240)
    manifest_hash: str = Field(min_length=16)
    live_confirmed: bool = False
    ttl_seconds: int = Field(default=300, ge=1, le=900)


class GenerationBatchBody(BaseModel):
    idempotency_key: str = Field(min_length=8, max_length=240)
    manifest_hash: str = Field(min_length=16)
    mode: Literal["simulated", "live"] = "simulated"
    group_ids: list[str] | None = None
    live_confirmed: bool = False
    confirmation_nonce: str | None = None
    confirmation_fingerprint: str | None = None


class MountProfileBody(BaseModel):
    asset_id: str
    mount_type: Literal["horse", "elephant", "chariot", "mount", "vehicle"] = "mount"
    rig_template_id: str = "standard_quadruped_14"
    root_bone: str = "root"
    seats: list[dict[str, Any]] = Field(default_factory=list)
    wheels: list[dict[str, Any]] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class MountCombinationBody(BaseModel):
    name: str = "未命名骑乘组合"
    mount_asset_id: str
    riders: list[dict[str, Any]] = Field(default_factory=list)
    options: dict[str, Any] = Field(default_factory=dict)


class MountCombinationPatch(BaseModel):
    name: str | None = None
    mount_asset_id: str | None = None
    mount_version: str | None = None
    riders: list[dict[str, Any]] | None = None
    options: dict[str, Any] | None = None


class SettingsPatch(BaseModel):
    value: Any


class SettingValueBody(BaseModel):
    value: Any


class ToolPathPatchBody(BaseModel):
    blender_path: str | None = None
    godot_path: str | None = None
    unirig_manifest: str | None = None
    kimodo_manifest: str | None = None
    confirm: bool = False


ALLOWED_SETTING_KEYS = {"theme", "render_defaults", "preprocess_defaults", "ui_state"}


def _read_json_file(path: str | None) -> Any:
    if not path:
        return None
    p = Path(path)
    if not p.is_file():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None


def _inside_workspace(settings: Settings, path: Path) -> Path:
    root = settings.workspace_root.resolve()
    resolved = path.resolve()
    if resolved != root and root not in resolved.parents:
        raise HTTPException(status_code=403, detail="路径不在允许的工作区内")
    return resolved


def _raise_batch(exc: "batch.BatchError") -> None:
    detail: Any = exc.code
    if exc.details is not None:
        detail = {"code": exc.code, "message": str(exc), "details": exc.details}
    raise HTTPException(status_code=exc.status, detail=detail) from exc


def _raise_generation(exc: Exception) -> None:
    code = getattr(exc, "code", "generation_error")
    status = int(getattr(exc, "status", 400))
    detail: Any = {"code": code, "message": str(exc)}
    details = getattr(exc, "details", None)
    if details is not None:
        detail["details"] = details
    raise HTTPException(status_code=status, detail=detail) from exc


def _enrich_version(settings: Settings, asset_id: str, version: dict[str, Any]) -> dict[str, Any]:
    item = dict(version)
    item["glb_url"] = f"/api/assets/{asset_id}/versions/{version['version']}/file"
    item["report_url"] = f"/api/assets/{asset_id}/versions/{version['version']}/report"
    manifest = _read_json_file(version.get("manifest_path"))
    if isinstance(manifest, dict):
        item["manifest"] = manifest
        if isinstance(manifest.get("inspection"), dict):
            item["inspection"] = manifest["inspection"]
    elif version.get("report_path"):
        raw = _read_json_file(version.get("report_path"))
        if isinstance(raw, dict):
            item["inspection"] = compact_inspection(raw) if "checks" in raw and "summary" in raw else raw
    # Never return credentials; absolute paths are local-only metadata useful for diagnostics.
    return item


def _asset_public(settings: Settings, asset: dict[str, Any], *, detail: bool = False) -> dict[str, Any]:
    result = {key: value for key, value in asset.items() if key not in {"versions"}}
    if "tags" not in result or not isinstance(result.get("tags"), list):
        result["tags"] = []
    if detail or result.get("versions"):
        versions = asset.get("versions") or []
        result["versions"] = [_enrich_version(settings, asset["id"], v) for v in versions]
    latest_version = result.get("latest_version")
    if latest_version and isinstance(result.get("latest"), dict):
        result["latest"] = _enrich_version(settings, asset["id"], result["latest"])
    elif latest_version and detail:
        for v in result.get("versions", []):
            if v.get("version") == latest_version:
                result["latest"] = v
                break
    if "latest" in result and isinstance(result["latest"], dict):
        result["inspection"] = result["latest"].get("inspection")
    return result


def _job_public(settings: Settings, job: dict[str, Any], *, detail: bool = False) -> dict[str, Any]:
    item = dict(job)
    asset_id = item.get("asset_id")
    asset = db.get_asset(settings, asset_id) if asset_id else None
    item["asset_name"] = asset.get("name") if asset else None
    if detail:
        events = db.job_events(settings, item["id"])
        item["events"] = events
        item["steps"] = _derive_steps(item, events)
    return item


def _render_public(settings: Settings, record: dict[str, Any], *, detail: bool = False) -> dict[str, Any]:
    item = dict(record)
    manifest = _read_json_file(record.get("manifest_path"))
    if isinstance(manifest, dict):
        if detail:
            item["manifest"] = manifest
        item["quality"] = manifest.get("quality")
        item["godot"] = manifest.get("godot")
        item["profile"] = manifest.get("profile")
        item["events"] = manifest.get("events")
        item["atlas"] = manifest.get("atlas")
        item["mask_atlas"] = manifest.get("mask_atlas")
    if record.get("id"):
        item["atlas_url"] = f"/api/renders/{record['id']}/file?kind=atlas"
        item["mask_atlas_url"] = f"/api/renders/{record['id']}/file?kind=mask_atlas"
    return item


def _version_duration_seconds(settings: Settings, asset_id: str, version_name: str, action: str) -> float:
    version = db.get_version(settings, asset_id, version_name)
    if not version:
        return 0.0
    manifest = _read_json_file(version.get("manifest_path")) or {}
    inspection = manifest.get("inspection") if isinstance(manifest, dict) else {}
    if not isinstance(inspection, dict):
        report = _read_json_file(version.get("report_path")) or {}
        inspection = report if isinstance(report, dict) else {}
    for item in (inspection.get("animations") or {}).get("items") or []:
        if item.get("name") == action:
            return float(item.get("duration_seconds") or 0.0)
    return 0.0


def _default_timeline_events(settings: Settings, asset_id: str, version_name: str, action: str) -> list[dict[str, Any]]:
    version = db.get_version(settings, asset_id, version_name)
    manifest = _read_json_file(version.get("manifest_path")) if version else None
    events: list[dict[str, Any]] = []
    if isinstance(manifest, dict):
        for raw in manifest.get("action_events") or []:
            if not isinstance(raw, dict):
                continue
            if raw.get("action") and raw.get("action") != action:
                continue
            events.append({
                "id": None, "action": action,
                "time_seconds": float(raw.get("time_seconds", raw.get("time", 0.0)) or 0.0),
                "event_type": raw.get("type") or raw.get("event_type") or "event",
                "label": raw.get("label"), "sound_id": raw.get("sound_id"),
                "target": {k: raw[k] for k in ("from", "to", "slot") if k in raw},
            })
    if not events:
        for definition in load_templates(settings.templates_path).get("actions", []):
            if definition.get("id") != action:
                continue
            for raw in definition.get("events") or []:
                events.append({
                    "id": None, "action": action,
                    "time_seconds": float(raw.get("time", raw.get("time_seconds", 0.0)) or 0.0),
                    "event_type": raw.get("type") or "event",
                    "label": raw.get("label"), "sound_id": raw.get("sound_id"),
                    "target": {k: raw[k] for k in ("from", "to", "slot") if k in raw},
                })
    return sorted(events, key=lambda e: float(e.get("time_seconds") or 0.0))


def _render_rel_path(root: Path, rel: Any) -> Path:
    if not isinstance(rel, str) or not rel.strip():
        raise HTTPException(status_code=409, detail="渲染产物相对路径缺失")
    candidate = Path(rel)
    if candidate.is_absolute():
        raise HTTPException(status_code=409, detail=f"渲染产物必须使用相对路径: {rel}")
    root_resolved = root.resolve()
    target = (root_resolved / candidate).resolve()
    if root_resolved not in target.parents:
        raise HTTPException(status_code=409, detail=f"渲染产物路径越界: {rel}")
    return target


def _stage_render_dir(out_dir: Path) -> Path:
    staging = Path(tempfile.mkdtemp(prefix=f".{out_dir.name}.edit-", dir=str(out_dir.parent)))
    try:
        shutil.copytree(out_dir, staging, dirs_exist_ok=True)
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    return staging


def _swap_render_dir(out_dir: Path, staging_dir: Path) -> Path:
    backup = Path(tempfile.mkdtemp(prefix=f".{out_dir.name}.backup-", dir=str(out_dir.parent)))
    backup.rmdir()
    os.replace(out_dir, backup)
    try:
        os.replace(staging_dir, out_dir)
    except Exception:
        try:
            os.replace(backup, out_dir)
        except Exception:
            pass
        raise
    return backup


def _restore_render_dir(out_dir: Path, backup_dir: Path) -> None:
    if not backup_dir.is_dir():
        return
    failed = Path(tempfile.mkdtemp(prefix=f".{out_dir.name}.failed-", dir=str(out_dir.parent)))
    failed.rmdir()
    try:
        if out_dir.is_dir():
            os.replace(out_dir, failed)
        os.replace(backup_dir, out_dir)
    finally:
        if failed.is_dir():
            shutil.rmtree(failed, ignore_errors=True)


def _atomic_render_json(path: Path, payload: Any) -> None:
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    tmp = Path(temp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)


def _audit_render_edit(
    out_dir: Path,
    *,
    render_id: str,
    kind: str,
    status: str,
    errors: list[Any] | None = None,
    detail: dict[str, Any] | None = None,
) -> None:
    try:
        from .render_events import append_render_edit_audit
        append_render_edit_audit(
            out_dir, render_id=render_id, kind=kind, status=status,
            errors=errors, detail=detail,
        )
    except Exception:  # noqa: BLE001
        pass


def _sync_render_timeline_events(
    settings: Settings,
    asset_id: str,
    version_name: str,
    action: str,
    events: list[dict[str, Any]],
    *,
    previous_events: list[dict[str, Any]] | None = None,
) -> int:
    from .godot_sprite_verify import reverify_render_after_edit
    from .render_events import RenderTimelineError, render_edit_lock, sync_render_timeline

    targets: list[tuple[dict[str, Any], Path]] = []
    for record in db.list_render_exports(settings, asset_id, source_version=version_name, action=action):
        manifest_raw = str(record.get("manifest_path") or "")
        if not manifest_raw:
            continue
        manifest_path = Path(manifest_raw).resolve()
        if manifest_path.is_file():
            targets.append((record, manifest_path))
    if not targets:
        return 0
    # Deterministic lock order prevents ABBA deadlocks when two edits touch
    # overlapping render sets.
    targets.sort(key=lambda item: str(item[1].parent))
    staged: list[tuple[dict[str, Any], Path, Path]] = []
    old_report_paths = {str(record["id"]): record.get("report_path") for record, _ in targets}
    try:
        with ExitStack() as stack:
            for _record, manifest_path in targets:
                stack.enter_context(render_edit_lock(manifest_path.parent))
            for record, manifest_path in targets:
                out_dir = manifest_path.parent
                staging = _stage_render_dir(out_dir)
                staged.append((record, out_dir, staging))
                staged_manifest = staging / manifest_path.name
                sync_render_timeline(
                    settings, manifest_path=staged_manifest, events=events, action=action,
                )
                report = reverify_render_after_edit(
                    settings,
                    manifest_path=staged_manifest,
                    out_dir=staging,
                    update_manifest=True,
                    operation="timeline_update",
                )
                if not report.get("ok"):
                    failures = report.get("errors") or ["Godot 重验失败"]
                    raise RenderTimelineError(
                        "时间轴更新后的 Godot 事件/音频验收失败: " + "；".join(str(x) for x in failures[:4]),
                        code="render_timeline_godot_failed",
                        status_code=409,
                    )
            backups: list[tuple[dict[str, Any], Path, Path]] = []
            try:
                for record, out_dir, staging in staged:
                    backups.append((record, out_dir, _swap_render_dir(out_dir, staging)))
                for record, out_dir, _backup in backups:
                    db.update_render_export(
                        settings, record["id"],
                        report_path=str(out_dir / "godot_sprite_report.json"),
                        error_message=None,
                    )
                for record, out_dir, backup in backups:
                    shutil.rmtree(backup, ignore_errors=True)
                    _audit_render_edit(
                        out_dir,
                        render_id=str(record["id"]),
                        kind="timeline_update",
                        status="passed",
                        detail={"action": action, "events_count": len(events)},
                    )
                return len(staged)
            except Exception:
                for record, out_dir, backup in reversed(backups):
                    try:
                        _restore_render_dir(out_dir, backup)
                    except Exception:  # noqa: BLE001
                        pass
                for record_id, old_report in old_report_paths.items():
                    try:
                        db.update_render_export(settings, record_id, report_path=old_report)
                    except Exception:  # noqa: BLE001
                        pass
                raise
    except Exception as exc:
        for record, manifest_path in targets:
            _audit_render_edit(
                manifest_path.parent,
                render_id=str(record["id"]),
                kind="timeline_update",
                status="failed",
                errors=[str(exc)],
                detail={"action": action},
            )
        raise
    finally:
        for _record, _out_dir, staging in staged:
            if staging.exists():
                shutil.rmtree(staging, ignore_errors=True)


def _raise_mount(exc: Exception) -> None:
    raise HTTPException(
        status_code=int(getattr(exc, "status", 409)),
        detail={"code": getattr(exc, "code", "mount_error"), "message": str(exc), **({"details": getattr(exc, "details")} if getattr(exc, "details", None) is not None else {})},
    ) from exc


def _sound_library_public(settings: Settings) -> list[dict[str, Any]]:
    db.sync_template_library(settings)
    result = []
    for item in db.list_library(settings, "sound"):
        meta = item.get("metadata") if isinstance(item.get("metadata"), dict) else {}
        result.append({
            "id": str(meta.get("id") or str(item.get("id") or "").removeprefix("sound:")),
            "name": item.get("name"),
            "version": item.get("version"),
            "path": item.get("path"),
            "status": meta.get("status"),
        })
    return result


def _derive_steps(job: dict[str, Any], events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    for ev in events:
        step = ev.get("step") or (ev.get("data") or {}).get("step") or ev.get("step_name")
        if not step:
            continue
        if step not in seen:
            seen[step] = {"name": step, "state": "pending", "started_at": ev.get("ts"), "finished_at": None, "message": ev.get("message")}
            order.append(step)
        if ev.get("event_type") == "step_started":
            seen[step]["state"] = "running"
            seen[step]["started_at"] = ev.get("ts")
        elif ev.get("event_type") in {"step_completed", "cache_hit_step"}:
            seen[step]["state"] = "passed"
            seen[step]["finished_at"] = ev.get("ts")
        elif ev.get("event_type") == "failed":
            seen[step]["state"] = "failed"
            seen[step]["finished_at"] = ev.get("ts")
        seen[step]["message"] = ev.get("message", seen[step].get("message"))
    return [seen[name] for name in order]


def _token_ok(settings: Settings, authorization: str | None) -> bool:
    if not settings.api_token:
        return True
    if not isinstance(authorization, str):
        return False
    scheme, _, supplied = authorization.partition(" ")
    return scheme.lower() == "bearer" and bool(supplied.strip()) and supplied.strip() == settings.api_token


def _require_token(request: Request, authorization: str | None = Header(default=None)) -> None:
    settings: Settings = request.app.state.settings
    if not _token_ok(settings, authorization):
        raise HTTPException(status_code=401, detail="未授权：需要有效的本机会话令牌", headers={"WWW-Authenticate": "Bearer"})


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        db.init_db(settings)
        reconcile_workspace_state(settings)
        db.recover_interrupted_jobs(settings)
        generation.recover_generation(settings)
        runner = JobRunner(settings)
        app.state.runner = runner
        runner.start()
        gen_runner = generation.GenerationRunner(settings) if settings.generation_runner_enabled else None
        if gen_runner:
            gen_runner.start()
        try:
            yield
        finally:
            if gen_runner:
                gen_runner.stop()
            runner.stop()

    app = FastAPI(title="Warfire Asset Studio V1.0", version=__version__, lifespan=lifespan)
    app.state.settings = settings

    @app.get("/api/health")
    def health():
        return {
            "ok": True,
            "name": "Warfire Asset Studio",
            "version": __version__,
            "paid_cloud_enabled": False,
        }

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.allowed_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Accept", "Origin"],
        expose_headers=["Content-Disposition"],
    )

    api = APIRouter(prefix="/api", dependencies=[Depends(_require_token)])
    ws_tickets: dict[str, float] = {}

    @api.get("/environment")
    def environment():
        return probe_environment(settings)

    @api.get("/tools/config")
    def tools_config():
        return tool_paths_config(settings)

    @api.put("/tools/config")
    def update_tools_config(body: ToolPathPatchBody):
        patch = body.model_dump(exclude_unset=True)
        confirmed = bool(patch.pop("confirm", False))
        try:
            config = update_tool_path_overrides(settings, patch, confirmed=confirmed)
        except ToolConfigError as exc:
            raise HTTPException(
                status_code=exc.status,
                detail={"code": exc.code, "message": str(exc)},
            ) from exc
        return {"config": config, "environment": probe_environment(settings)}

    @api.get("/templates")
    def templates():
        return load_templates(settings.templates_path)

    @api.get("/library")
    def library(category: str | None = None):
        db.sync_template_library(settings)
        return db.list_library(settings, category)

    @api.get("/sounds/{sound_id}/file")
    def sound_file(sound_id: str):
        db.sync_template_library(settings)

        def matches(item: dict[str, Any]) -> bool:
            meta = item.get("metadata") if isinstance(item.get("metadata"), dict) else {}
            return sound_id in {str(meta.get("id") or ""), str(item.get("id") or ""), str(item.get("id") or "").removeprefix("sound:")}
        item = next((x for x in db.list_library(settings, "sound") if matches(x)), None)
        if not item or not item.get("path"):
            raise HTTPException(status_code=404, detail="音效资源不存在")
        path = (settings.app_root / item["path"]).resolve()
        root = (settings.app_root / "resources" / "sounds").resolve()
        if root not in path.parents or not path.is_file():
            raise HTTPException(status_code=404, detail="音效文件缺失或不在允许目录")
        return FileResponse(path, media_type="audio/wav")

    @api.get("/assets")
    def assets(query: str | None = None):
        rows = db.list_assets(settings, query)
        response = []
        for row in rows:
            detail = db.get_asset(settings, row["id"]) or row
            response.append(_asset_public(settings, detail, detail=True))
        return response

    @api.get("/assets/{asset_id}")
    def asset_detail(asset_id: str):
        asset = db.get_asset(settings, asset_id)
        if not asset:
            raise HTTPException(status_code=404, detail="资产不存在")
        return _asset_public(settings, asset, detail=True)

    @api.post("/assets/import")
    async def import_asset(
        request: Request,
        filename: str = "upload.glb",
        name: str | None = None,
        kind: str = "humanoid",
        civilization: str | None = None,
        unit_type: str | None = None,
        tags: str | None = None,
    ):
        content_length = request.headers.get("content-length")
        if content_length and int(content_length) > settings.max_upload_bytes:
            raise HTTPException(status_code=413, detail="GLB 超过大小上限")
        raw = await request.body()
        tag_list = [item.strip() for item in (tags or "").split(",") if item.strip()]
        try:
            result = import_glb_bytes(
                settings, raw, filename=filename, name=name, kind=kind,
                civilization=civilization, unit_type=unit_type, tags=tag_list,
            )
        except ImportRejected as exc:
            status = 413 if "上限" in str(exc) else 400
            body: dict[str, Any] = {"detail": str(exc)}
            if exc.report:
                body["inspection"] = compact_inspection(exc.report)
            return JSONResponse(status_code=status, content=body)
        return {
            "asset": _asset_public(settings, result["asset"], detail=True),
            "inspection": compact_inspection(result["inspection"]),
            "deduplicated": result["deduplicated"],
        }

    @api.post("/assets/{asset_id}/inspect")
    def reinspect(asset_id: str):
        asset = db.get_asset(settings, asset_id)
        if not asset:
            raise HTTPException(status_code=404, detail="资产不存在")
        job = db.create_job(settings, asset_id=asset_id, type="inspect", params={})
        return _job_public(settings, job, detail=True)

    @api.get("/assets/{asset_id}/versions/{version}/file")
    def version_file(asset_id: str, version: str):
        v = db.get_version(settings, asset_id, version)
        if not v or not v.get("glb_path"):
            raise HTTPException(status_code=404, detail="版本文件不存在")
        path = _inside_workspace(settings, Path(v["glb_path"]))
        if not path.is_file():
            raise HTTPException(status_code=404, detail="版本文件缺失")
        return FileResponse(path, media_type="model/gltf-binary")

    @api.get("/assets/{asset_id}/versions/{version}/report")
    def version_report(asset_id: str, version: str):
        v = db.get_version(settings, asset_id, version)
        if not v:
            raise HTTPException(status_code=404, detail="版本不存在")
        raw = _read_json_file(v.get("manifest_path")) or _read_json_file(v.get("report_path"))
        if raw is None:
            raise HTTPException(status_code=404, detail="报告不存在")
        return raw

    @api.post("/assets/{asset_id}/versions/{version}/promote")
    def promote_asset_version(asset_id: str, version: str, body: VersionPromotionBody | None = None):
        try:
            result = promote_version(
                settings,
                asset_id,
                version,
                action="promote",
                actor=(body.actor if body else None),
                reason=(body.reason if body else None),
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc).strip("'")) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        asset = db.get_asset(settings, asset_id)
        return {
            "asset": _asset_public(settings, asset or {}, detail=True),
            "activation": result["activation"],
            "version": _enrich_version(settings, asset_id, result["version"]),
        }

    @api.post("/assets/{asset_id}/versions/{version}/rollback")
    def rollback_asset_version(asset_id: str, version: str, body: VersionPromotionBody | None = None):
        try:
            result = promote_version(
                settings,
                asset_id,
                version,
                action="rollback",
                actor=(body.actor if body else None),
                reason=(body.reason if body else None),
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc).strip("'")) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        asset = db.get_asset(settings, asset_id)
        return {
            "asset": _asset_public(settings, asset or {}, detail=True),
            "activation": result["activation"],
            "version": _enrich_version(settings, asset_id, result["version"]),
        }

    @api.get("/assets/{asset_id}/assembly")
    def get_assembly(asset_id: str):
        if not db.get_asset(settings, asset_id):
            raise HTTPException(status_code=404, detail="资产不存在")
        return db.get_assembly_draft(settings, asset_id)

    @api.put("/assets/{asset_id}/assembly")
    def put_assembly(asset_id: str, body: AssemblyBody):
        asset = db.get_asset(settings, asset_id)
        if not asset:
            raise HTTPException(status_code=404, detail="资产不存在")
        try:
            if body.items:
                # Validate slot/type/grip with the same resolver used by the executor.
                from .pipeline import _resolve_equipment_items
                parent_version = db.get_version(settings, asset_id, asset.get("latest_version")) if asset.get("latest_version") else None
                _resolve_equipment_items(
                    settings,
                    {"items": body.items},
                    source_version=parent_version,
                )
            return db.set_assembly_draft(settings, asset_id, body.items)
        except RuntimeError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @api.post("/assets/{asset_id}/assembly/apply")
    def apply_assembly(asset_id: str, body: AssemblyBody):
        asset = db.get_asset(settings, asset_id)
        if not asset:
            raise HTTPException(status_code=404, detail="资产不存在")
        if not body.items:
            raise HTTPException(status_code=409, detail="请选择至少一件装备")
        if str(asset.get("kind", "")) in STATIC_KINDS:
            raise HTTPException(status_code=409, detail="静态建筑/环境资产没有骨骼挂点")
        params: dict[str, Any] = {"items": body.items}
        if asset.get("latest_version"):
            params["source_version"] = asset["latest_version"]
        job = db.create_job(settings, asset_id=asset_id, type="equip", params=params)
        return _job_public(settings, job, detail=True)

    @api.get("/batches")
    def list_batches():
        return batch.db.list_batch_snapshots(settings)

    @api.post("/batches")
    def create_batch(body: BatchCreateBody):
        try:
            return batch.create_snapshot(
                settings,
                name=body.name,
                asset_ids=body.asset_ids,
                selected_asset_ids=body.selected_asset_ids,
                options=body.options,
                row_overrides=body.row_overrides,
                parent_snapshot_id=body.parent_snapshot_id,
            )
        except batch.BatchError as exc:
            _raise_batch(exc)

    @api.get("/batches/{snapshot_id}")
    def get_batch(snapshot_id: str):
        try:
            return batch.get_snapshot(settings, snapshot_id)
        except batch.BatchError as exc:
            _raise_batch(exc)

    @api.put("/batches/{snapshot_id}")
    def update_batch(snapshot_id: str, body: BatchUpdateBody):
        try:
            return batch.update_snapshot(
                settings,
                snapshot_id,
                name=body.name,
                options=body.options,
                selected_asset_ids=body.selected_asset_ids,
                row_overrides=body.row_overrides,
                expected_revision=body.revision,
            )
        except batch.BatchError as exc:
            _raise_batch(exc)

    @api.post("/batches/{snapshot_id}/precheck")
    def precheck_batch(snapshot_id: str):
        try:
            return batch.recompute_snapshot(settings, snapshot_id)
        except batch.BatchError as exc:
            _raise_batch(exc)

    @api.post("/batches/{snapshot_id}/preview")
    def preview_batch(snapshot_id: str, body: BatchExecuteBody):
        try:
            jobs, snapshot = batch.plan_jobs(settings, snapshot_id, expected_revision=body.revision, preview_only=True)
            return {"batch": snapshot, "jobs": [_job_public(settings, job, detail=True) for job in jobs]}
        except batch.BatchError as exc:
            _raise_batch(exc)

    @api.post("/batches/{snapshot_id}/execute")
    def execute_batch(snapshot_id: str, body: BatchExecuteBody):
        try:
            jobs, snapshot = batch.plan_jobs(
                settings, snapshot_id, expected_revision=body.revision,
                preview_only=body.preview_only, max_rows=body.max_rows,
            )
            return {"batch": snapshot, "jobs": [_job_public(settings, job, detail=True) for job in jobs]}
        except batch.BatchError as exc:
            _raise_batch(exc)

    @api.post("/batches/{snapshot_id}/row-rounds")
    def batch_row_round(snapshot_id: str, body: RowRoundBody):
        try:
            return batch.create_row_round(settings, snapshot_id, body.asset_id, body.patch, name=body.name)
        except batch.BatchError as exc:
            _raise_batch(exc)

    @api.post("/batches/{snapshot_id}/rows/{asset_id}/retry")
    def retry_batch_row(snapshot_id: str, asset_id: str):
        try:
            job, snapshot = batch.retry_row(settings, snapshot_id, asset_id)
            return {"batch": snapshot, "job": _job_public(settings, job, detail=True)}
        except batch.BatchError as exc:
            _raise_batch(exc)

    @api.post("/assets/{asset_id}/renders")
    def create_render(asset_id: str, body: RenderCreateBody):
        asset = db.get_asset(settings, asset_id)
        if not asset:
            raise HTTPException(status_code=404, detail="资产不存在")
        version_name = body.source_version or asset.get("latest_version")
        version = db.get_version(settings, asset_id, version_name) if version_name else db.source_version(settings, asset_id)
        if not version:
            raise HTTPException(status_code=409, detail="资产没有可渲染的版本")
        glb_path = Path(version.get("glb_path") or "")
        if not glb_path.is_file():
            raise HTTPException(status_code=409, detail="版本缺少 GLB 文件")
        manifest = _read_json_file(version.get("manifest_path")) or {}
        inspection = manifest.get("inspection") if isinstance(manifest, dict) else None
        if not isinstance(inspection, dict):
            inspection = inspect_glb(glb_path)
        clips = (inspection.get("animations") or {}).get("names") or []
        kind = str(asset.get("kind") or "").lower()
        static = kind in STATIC_KINDS or kind == "equipment" or not (inspection.get("rig") or {}).get("has_skin") or not clips
        action = "static"
        if not static:
            action = body.action or ("idle" if "idle" in clips else str(clips[0]))
            if action not in clips:
                raise HTTPException(status_code=409, detail=f"当前版本不含动作: {action}")
        directions_all = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
        if static:
            directions = ["S"]
            fps = 1
            loop = False
            frame_count = 1
        else:
            fps = int(body.fps)
            loop = bool(body.loop)
            directions = [str(d).upper() for d in (body.directions or directions_all)]
            invalid_dirs = [d for d in directions if d not in directions_all]
            if invalid_dirs:
                raise HTTPException(status_code=400, detail=f"非法方向: {invalid_dirs}")
            duration = 0.0
            for item in (inspection.get("animations") or {}).get("items") or []:
                if item.get("name") == action:
                    duration = float(item.get("duration_seconds") or 0.0)
                    break
            duration = duration or 1.0
            if body.frame_count is not None:
                frame_count = int(body.frame_count)
            elif loop:
                frame_count = max(2, int(round(duration * fps)))
            else:
                frame_count = max(2, int(round(duration * fps)) + 1)
        job_params = {
            "source_version": version["version"], "action": action, "static": static,
            "fps": fps, "frame_size": body.frame_size, "supersample": body.supersample,
            "loop": loop, "frame_count": frame_count, "directions": directions,
            "mask_mode": body.mask_mode, "mask_material_indices": body.mask_material_indices,
            "mask_material_names": body.mask_material_names,
            "mask_z_min_frac": body.mask_z_min_frac, "mask_z_max_frac": body.mask_z_max_frac,
            "include_equipment_in_mask": body.include_equipment_in_mask, "samples": body.samples,
        }
        job = db.create_job(settings, asset_id=asset_id, type="render", params=job_params)
        record = db.create_render_export(
            settings, asset_id=asset_id, source_version=version["version"], action=action, job_id=job["id"],
            fps=fps, frame_size=body.frame_size, frame_count=frame_count,
            direction_count=len(directions), loop=loop,
        )
        return {"render": _render_public(settings, record, detail=True), "job": _job_public(settings, job, detail=True)}

    @api.get("/assets/{asset_id}/renders")
    def list_renders(asset_id: str, source_version: str | None = None, action: str | None = None):
        if not db.get_asset(settings, asset_id):
            raise HTTPException(status_code=404, detail="资产不存在")
        return [_render_public(settings, item, detail=False) for item in db.list_render_exports(settings, asset_id, source_version=source_version, action=action)]

    @api.get("/renders/{render_id}")
    def render_detail(render_id: str):
        record = db.get_render_export(settings, render_id)
        if not record:
            raise HTTPException(status_code=404, detail="渲染记录不存在")
        return _render_public(settings, record, detail=True)

    @api.get("/renders/{render_id}/file")
    def render_file(render_id: str, kind: str = "atlas", direction: str | None = None, frame: int | None = None, action: str | None = None):
        record = db.get_render_export(settings, render_id)
        if not record:
            raise HTTPException(status_code=404, detail="渲染记录不存在")
        if kind == "atlas":
            path_str = record.get("atlas_path")
        elif kind == "mask_atlas":
            path_str = record.get("mask_atlas_path")
        elif kind in {"frame", "mask_frame"}:
            manifest_path = record.get("manifest_path")
            manifest = _read_json_file(manifest_path)
            if not isinstance(manifest, dict):
                raise HTTPException(status_code=404, detail="渲染 manifest 不存在")
            act = action or record.get("action") or "static"
            if not direction or frame is None:
                raise HTTPException(status_code=400, detail="帧文件需要 direction 与 frame")
            entry = next((x for x in (manifest.get("frames") or {}).get(direction, []) if int(x.get("frame", -1)) == int(frame)), None)
            if not entry:
                raise HTTPException(status_code=404, detail="帧不存在")
            rel = entry["beauty"]["path"] if kind == "frame" else entry["mask"]["path"]
            path_str = str(Path(manifest_path).parent / rel)
        else:
            raise HTTPException(status_code=400, detail="不支持的渲染文件类型")
        if not path_str:
            raise HTTPException(status_code=404, detail="渲染文件不存在")
        path = _inside_workspace(settings, Path(path_str))
        if not path.is_file():
            raise HTTPException(status_code=404, detail="渲染文件缺失")
        return FileResponse(path, media_type="image/png")

    @api.post("/renders/{render_id}/retry")
    def retry_render(render_id: str):
        record = db.get_render_export(settings, render_id)
        if not record:
            raise HTTPException(status_code=404, detail="渲染记录不存在")
        job_id = record.get("job_id")
        if not job_id:
            raise HTTPException(status_code=409, detail="渲染记录没有任务")
        try:
            job = db.create_retry_job(settings, job_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        db.update_render_export(settings, render_id, state="queued", error_message=None)
        return {"render": _render_public(settings, db.get_render_export(settings, render_id) or record, detail=True), "job": _job_public(settings, job, detail=True)}

    @api.put("/renders/{render_id}/mask")
    def edit_render_mask(render_id: str, body: MaskEditBody):
        record = db.get_render_export(settings, render_id)
        if not record:
            raise HTTPException(status_code=404, detail="渲染记录不存在")
        manifest_path_raw = record.get("manifest_path")
        if not manifest_path_raw:
            raise HTTPException(status_code=409, detail="渲染尚未完成或 manifest 不存在")
        manifest_path = Path(str(manifest_path_raw)).resolve()
        out_dir = manifest_path.parent
        try:
            raw = body.mask_png_base64.split(",", 1)[-1]
            png = base64.b64decode(raw, validate=True)
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=400, detail="遮罩 PNG base64 非法") from exc
        if len(png) > 4 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="遮罩 PNG 超过大小上限")
        from PIL import Image
        try:
            incoming = Image.open(io.BytesIO(png)).convert("RGBA")
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=400, detail=f"遮罩 PNG 解析失败: {exc}") from exc
        from . import rendering
        from .godot_sprite_verify import reverify_render_after_edit
        from .render_events import RenderTimelineError, render_edit_lock

        staging: Path | None = None
        try:
            with render_edit_lock(out_dir):
                record = db.get_render_export(settings, render_id) or record
                manifest = _read_json_file(manifest_path)
                if not isinstance(manifest, dict):
                    raise HTTPException(status_code=409, detail="渲染尚未完成或 manifest 不存在")
                direction = body.direction.upper()
                items = (manifest.get("frames") or {}).get(direction) or []
                entry = next((x for x in items if int(x.get("frame", -1)) == int(body.frame)), None)
                if not entry:
                    raise HTTPException(status_code=404, detail="遮罩帧不存在")
                mask_path = _render_rel_path(out_dir, (entry.get("mask") or {}).get("path"))
                if not mask_path.is_file():
                    raise HTTPException(status_code=409, detail="原始遮罩帧不存在")
                original = Image.open(mask_path).convert("RGBA")
                frame_size = int((manifest.get("profile") or {}).get("frame_size") or 0)
                if incoming.size != original.size or original.size != (frame_size, frame_size):
                    raise HTTPException(status_code=400, detail=f"遮罩尺寸必须为 {frame_size}×{frame_size}")
                out_img = Image.new("RGBA", original.size, (0, 0, 0, 0))
                op, ip, outp = original.load(), incoming.load(), out_img.load()
                for y in range(frame_size):
                    for x in range(frame_size):
                        a = op[x, y][3]
                        if a <= 0:
                            outp[x, y] = (0, 0, 0, 0)
                        else:
                            r, g, b, _ = ip[x, y]
                            lum = max(0, min(255, round(0.299 * r + 0.587 * g + 0.114 * b)))
                            outp[x, y] = (lum, lum, lum, a)

                staging = _stage_render_dir(out_dir)
                staged_manifest = staging / manifest_path.name
                staged_mask_rel = (entry.get("mask") or {}).get("path")
                staged_mask_path = _render_rel_path(staging, staged_mask_rel)
                staged_mask_path.parent.mkdir(parents=True, exist_ok=True)
                out_img.save(staged_mask_path, format="PNG")
                entry["mask"]["sha256"] = sha256_file(staged_mask_path)
                entry["mask"]["bytes"] = staged_mask_path.stat().st_size
                cells: list[list[Any]] = []
                directions = manifest["profile"]["directions"]
                frame_count = int(manifest["profile"]["frame_count"])
                for d in directions:
                    row = []
                    for i in range(frame_count):
                        frame_entry = next(x for x in manifest["frames"][d] if int(x["frame"]) == i)
                        mask_rel = (frame_entry.get("mask") or {}).get("path")
                        row.append(Image.open(_render_rel_path(staging, mask_rel)).convert("RGBA"))
                    cells.append(row)
                build_atlas = rendering._load_build_atlas(settings.repo_root)
                mask_atlas_path = _render_rel_path(staging, (manifest.get("mask_atlas") or {}).get("path"))
                build_atlas(cells, frame_size, frame_count, len(directions), mask_atlas_path)
                manifest["mask_atlas"]["sha256"] = sha256_file(mask_atlas_path)
                manifest["mask_atlas"]["bytes"] = mask_atlas_path.stat().st_size
                overrides = list(manifest.get("mask_overrides") or [])
                key = f"{direction}/{body.frame}"
                if key not in overrides:
                    overrides.append(key)
                manifest["mask_overrides"] = overrides
                manifest["mask_edited_at"] = db.utc_now()
                quality = rendering.validate_render_output(staging, manifest)
                manifest["quality"] = quality
                _atomic_render_json(staged_manifest, manifest)
                if not quality.get("ok"):
                    raise HTTPException(status_code=409, detail="遮罩编辑后质量门禁未通过")
                reverify = reverify_render_after_edit(
                    settings,
                    manifest_path=staged_manifest,
                    out_dir=staging,
                    update_manifest=True,
                    operation="mask_edit",
                )
                if not reverify.get("ok"):
                    raise HTTPException(
                        status_code=409,
                        detail={
                            "code": "mask_edit_godot_verify_failed",
                            "message": "遮罩编辑后的图集/Godot 重验未通过",
                            "errors": reverify.get("errors") or [],
                        },
                    )
                backup = _swap_render_dir(out_dir, staging)
                staging = None
                try:
                    db.update_render_export(
                        settings, render_id,
                        report_path=str(out_dir / "godot_sprite_report.json"),
                        error_message=None,
                    )
                except Exception:
                    _restore_render_dir(out_dir, backup)
                    raise
                shutil.rmtree(backup, ignore_errors=True)
                _audit_render_edit(
                    out_dir,
                    render_id=render_id,
                    kind="mask_edit",
                    status="passed",
                    detail={"direction": direction, "frame": int(body.frame)},
                )
                return _render_public(settings, db.get_render_export(settings, render_id) or record, detail=True)
        except HTTPException as exc:
            if out_dir.is_dir():
                _audit_render_edit(
                    out_dir, render_id=render_id, kind="mask_edit", status="failed",
                    errors=[str(exc.detail)], detail={"direction": body.direction.upper(), "frame": int(body.frame)},
                )
            raise
        except Exception as exc:
            if out_dir.is_dir():
                _audit_render_edit(
                    out_dir, render_id=render_id, kind="mask_edit", status="failed",
                    errors=[str(exc)], detail={"direction": body.direction.upper(), "frame": int(body.frame)},
                )
            if isinstance(exc, RenderTimelineError):
                raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": str(exc)}) from exc
            raise HTTPException(status_code=500, detail=f"遮罩编辑失败: {exc}") from exc
        finally:
            if staging is not None and staging.exists():
                shutil.rmtree(staging, ignore_errors=True)

    @api.get("/assets/{asset_id}/versions/{version}/timeline")
    def get_timeline(asset_id: str, version: str, action: str = "idle"):
        if not db.get_version(settings, asset_id, version):
            raise HTTPException(status_code=404, detail="版本不存在")
        duration = _version_duration_seconds(settings, asset_id, version, action)
        stored = db.list_timeline_events(settings, asset_id, version, action)
        events = [
            {
                "id": e.get("id"), "action": e.get("action"), "time_seconds": float(e.get("time_seconds") or 0.0),
                "event_type": e.get("event_type"), "label": e.get("label"), "sound_id": e.get("sound_id"),
                "target": e.get("target") or {},
            }
            for e in stored
        ]
        source = "stored"
        if not events:
            events = _default_timeline_events(settings, asset_id, version, action)
            source = "manifest_default"
        return {"asset_id": asset_id, "version": version, "action": action, "duration_seconds": duration, "events": events, "source": source, "sounds": _sound_library_public(settings)}

    @api.put("/assets/{asset_id}/versions/{version}/timeline")
    def put_timeline(asset_id: str, version: str, body: TimelinePutBody):
        if not db.get_version(settings, asset_id, version):
            raise HTTPException(status_code=404, detail="版本不存在")
        duration = _version_duration_seconds(settings, asset_id, version, body.action)
        if duration <= 0:
            duration = 1.0
        normalized: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        for raw in body.events:
            if not isinstance(raw, dict):
                raise HTTPException(status_code=400, detail="事件必须是对象")
            t = float(raw.get("time_seconds", raw.get("time", 0.0)) or 0.0)
            if t < -0.0001 or t > duration + 0.001:
                raise HTTPException(status_code=400, detail=f"事件时间超出片段范围: {t} > {duration:.3f}")
            eid = str(raw.get("id") or db.new_id("evt"))
            if eid in seen_ids:
                raise HTTPException(status_code=400, detail=f"重复事件 ID: {eid}")
            seen_ids.add(eid)
            normalized.append({
                "id": eid,
                "action": body.action,
                "time_seconds": round(max(0.0, t), 6),
                "event_type": str(raw.get("event_type") or raw.get("type") or "event"),
                "label": raw.get("label"),
                "sound_id": raw.get("sound_id"),
                "target": raw.get("target") if isinstance(raw.get("target"), dict) else {},
                "metadata": raw.get("metadata") if isinstance(raw.get("metadata"), dict) else {},
            })
        previous = db.list_timeline_events(settings, asset_id, version, body.action)
        saved = db.replace_timeline_events(settings, asset_id=asset_id, version=version, action=body.action, events=normalized)
        try:
            synced = _sync_render_timeline_events(
                settings,
                asset_id,
                version,
                body.action,
                saved,
                previous_events=previous,
            )
        except Exception as exc:  # noqa: BLE001
            db.replace_timeline_events(settings, asset_id=asset_id, version=version, action=body.action, events=previous)
            from .render_events import RenderTimelineError
            if isinstance(exc, RenderTimelineError):
                raise HTTPException(
                    status_code=exc.status_code,
                    detail={"code": exc.code, "message": str(exc)},
                ) from exc
            raise HTTPException(status_code=500, detail=f"渲染时间轴同步失败: {exc}") from exc
        return {"asset_id": asset_id, "version": version, "action": body.action, "duration_seconds": duration, "events": saved, "sounds": _sound_library_public(settings), "source": "stored", "synced_renders": synced}

    # ------------------------------------------------------------------
    # P4 static-model generation (simulated by default; live gated)

    @api.get("/generation/providers")
    def generation_providers():
        from .generation_contract import public_capabilities
        return public_capabilities(settings)

    @api.get("/generation/groups")
    def generation_groups():
        return generation.list_groups(settings)

    @api.post("/generation/groups")
    def generation_group_create(body: GenerationGroupBody):
        try:
            return generation.create_group(
                settings, name=body.name, model_id=body.model_id, prompt=body.prompt,
                pose_enabled=body.pose_enabled, target_kind=body.target_kind,
            )
        except Exception as exc:  # noqa: BLE001
            if hasattr(exc, "code") and hasattr(exc, "status"):
                _raise_generation(exc)
            raise

    @api.get("/generation/groups/{group_id}")
    def generation_group_get(group_id: str):
        group = generation.get_group(settings, group_id)
        if not group:
            raise HTTPException(status_code=404, detail="资产组不存在")
        return group

    @api.put("/generation/groups/{group_id}")
    def generation_group_update(group_id: str, body: GenerationGroupPatch):
        try:
            return generation.update_group(settings, group_id, body.model_dump(exclude_unset=True))
        except Exception as exc:  # noqa: BLE001
            if hasattr(exc, "code") and hasattr(exc, "status"):
                _raise_generation(exc)
            raise

    @api.delete("/generation/groups/{group_id}")
    def generation_group_delete(group_id: str):
        try:
            generation.delete_group(settings, group_id)
            return {"ok": True}
        except Exception as exc:  # noqa: BLE001
            if hasattr(exc, "code") and hasattr(exc, "status"):
                _raise_generation(exc)
            raise

    @api.post("/generation/groups/{group_id}/references")
    async def generation_reference_upload(group_id: str, request: Request, filename: str = "reference.png", view_label: str | None = None):
        raw = await request.body()
        try:
            return generation.add_reference(settings, group_id, filename=filename, raw=raw, view_label=view_label)
        except Exception as exc:  # noqa: BLE001
            if hasattr(exc, "code") and hasattr(exc, "status"):
                _raise_generation(exc)
            raise

    @api.get("/generation/references/{ref_id}/image")
    def generation_reference_image(ref_id: str):
        try:
            path, mime = generation.reference_file(settings, ref_id)
        except Exception as exc:  # noqa: BLE001
            if hasattr(exc, "code") and hasattr(exc, "status"):
                _raise_generation(exc)
            raise
        return FileResponse(path, media_type=mime)

    @api.post("/generation/groups/{group_id}/references/url")
    def generation_reference_add_url(group_id: str, body: ReferenceUrlBody):
        try:
            return generation.add_reference_url(
                settings,
                group_id,
                url=body.url,
                view_label=body.view_label,
            )
        except Exception as exc:  # noqa: BLE001
            if hasattr(exc, "code") and hasattr(exc, "status"):
                _raise_generation(exc)
            raise

    @api.delete("/generation/references/{ref_id}")
    def generation_reference_delete(ref_id: str):
        try:
            return generation.delete_reference(settings, ref_id)
        except Exception as exc:  # noqa: BLE001
            if hasattr(exc, "code") and hasattr(exc, "status"):
                _raise_generation(exc)
            raise

    @api.put("/generation/groups/{group_id}/references/order")
    def generation_reference_reorder(group_id: str, body: ReferenceOrderBody):
        try:
            return generation.reorder_references(settings, group_id, body.ids)
        except Exception as exc:  # noqa: BLE001
            if hasattr(exc, "code") and hasattr(exc, "status"):
                _raise_generation(exc)
            raise

    @api.post("/generation/preview")
    def generation_preview(body: GenerationPreviewBody):
        try:
            return generation.preview_generation(settings, group_ids=body.group_ids, mode=body.mode)
        except Exception as exc:  # noqa: BLE001
            if hasattr(exc, "code") and hasattr(exc, "status"):
                _raise_generation(exc)
            raise

    @api.post("/generation/confirmations")
    def generation_confirmation(body: GenerationConfirmationBody):
        try:
            return generation.create_confirmation(
                settings,
                group_ids=body.group_ids,
                mode=body.mode,
                idempotency_key=body.idempotency_key,
                manifest_hash=body.manifest_hash,
                live_confirmed=body.live_confirmed,
                ttl_seconds=body.ttl_seconds,
            )
        except Exception as exc:  # noqa: BLE001
            if hasattr(exc, "code") and hasattr(exc, "status"):
                _raise_generation(exc)
            raise

    @api.post("/generation/batches")
    def generation_batch_create(body: GenerationBatchBody):
        try:
            return generation.create_batch(
                settings, idempotency_key=body.idempotency_key, manifest_hash=body.manifest_hash,
                mode=body.mode, group_ids=body.group_ids, live_confirmed=body.live_confirmed,
                confirmation_nonce=body.confirmation_nonce,
                confirmation_fingerprint=body.confirmation_fingerprint,
            )
        except Exception as exc:  # noqa: BLE001
            if hasattr(exc, "code") and hasattr(exc, "status"):
                _raise_generation(exc)
            raise

    @api.get("/generation/batches")
    def generation_batches():
        return generation.list_batches(settings)

    @api.get("/generation/batches/{batch_id}")
    def generation_batch_detail(batch_id: str):
        try:
            return generation.get_batch(settings, batch_id)
        except Exception as exc:  # noqa: BLE001
            if hasattr(exc, "code") and hasattr(exc, "status"):
                _raise_generation(exc)
            raise

    @api.get("/generation/batches/{batch_id}/events")
    def generation_batch_events(batch_id: str):
        if not generation.get_batch(settings, batch_id):
            raise HTTPException(status_code=404, detail="生成批次不存在")
        return generation.list_batch_events(settings, batch_id)

    @api.get("/generation/items")
    def generation_items():
        return generation.list_items(settings)

    @api.post("/generation/items/{item_id}/redownload")
    def generation_item_redownload(item_id: str):
        try:
            return generation.redownload_item(settings, item_id)
        except Exception as exc:  # noqa: BLE001
            if hasattr(exc, "code") and hasattr(exc, "status"):
                _raise_generation(exc)
            raise

    @api.post("/generation/items/{item_id}/retry")
    def generation_item_retry(item_id: str):
        try:
            return generation.retry_item(settings, item_id)
        except Exception as exc:  # noqa: BLE001
            if hasattr(exc, "code") and hasattr(exc, "status"):
                _raise_generation(exc)
            raise

    @api.post("/generation/items/{item_id}/cancel")
    def generation_item_cancel(item_id: str):
        try:
            return generation.cancel_item(settings, item_id)
        except Exception as exc:  # noqa: BLE001
            if hasattr(exc, "code") and hasattr(exc, "status"):
                _raise_generation(exc)
            raise

    @api.get("/generation/items/{item_id}/report")
    def generation_item_report(item_id: str):
        item = generation._load_item_internal(settings, item_id)
        if not item:
            raise HTTPException(status_code=404, detail="生成项不存在")
        path_str = item.get("inspection_report_path")
        if not path_str:
            raise HTTPException(status_code=404, detail="尚无检查报告")
        path = _inside_workspace(settings, Path(path_str))
        if not path.is_file():
            raise HTTPException(status_code=404, detail="检查报告缺失")
        return _read_json_file(str(path)) or {}

    # ------------------------------------------------------------------
    # P5 mount/vehicle combinations

    @api.post("/mounts/bootstrap-fixtures")
    def mounts_bootstrap_fixtures():
        try:
            return mounts.bootstrap_fixtures(settings)
        except Exception as exc:  # noqa: BLE001
            if hasattr(exc, "code") and hasattr(exc, "status"):
                _raise_mount(exc)
            raise

    @api.get("/mounts/catalog")
    def mounts_catalog():
        return mounts.list_catalog(settings)

    @api.post("/mounts/profiles")
    def mounts_profile_create(body: MountProfileBody):
        asset = db.get_asset(settings, body.asset_id)
        if not asset:
            raise HTTPException(status_code=404, detail="资产不存在")
        wheeled = (
            str(body.mount_type or "").strip().lower() in mounts.WHEELED_MOUNT_TYPES
            or str(asset.get("kind") or "").strip().lower() in mounts.WHEELED_MOUNT_TYPES
        )
        try:
            if wheeled and not body.wheels:
                raise mounts.MountError(
                    "vehicle/chariot 必须配置非空 wheels，空轮轴配置不能通过门禁",
                    code="wheel_config_required", status=409,
                )
            if wheeled:
                seen_bones: set[str] = set()
                for index, wheel in enumerate(body.wheels):
                    bone = str((wheel or {}).get("bone") or "").strip()
                    if not bone:
                        raise mounts.MountError(
                            f"第 {index + 1} 个轮轴配置缺少 bone", code="invalid_wheel_config", status=409,
                        )
                    if bone in seen_bones:
                        raise mounts.MountError(
                            f"轮轴骨骼重复配置: {bone}", code="duplicate_wheel_bone", status=409,
                        )
                    seen_bones.add(bone)
            mounts._upsert_profile(
                settings, asset_id=body.asset_id, mount_type=body.mount_type,
                rig_template_id=body.rig_template_id, root_bone=body.root_bone,
                seats=body.seats, wheels=body.wheels, fixture=False, limitations=body.limitations,
            )
        except mounts.MountError as exc:
            _raise_mount(exc)
        return mounts.list_catalog(settings)

    @api.get("/mounts/combinations")
    def mounts_combination_list():
        return mounts.list_combinations(settings)

    @api.post("/mounts/combinations")
    def mounts_combination_create(body: MountCombinationBody):
        try:
            return mounts.create_combination(
                settings, name=body.name, mount_asset_id=body.mount_asset_id,
                riders=body.riders, options=body.options,
            )
        except Exception as exc:  # noqa: BLE001
            if hasattr(exc, "code") and hasattr(exc, "status"):
                _raise_mount(exc)
            raise

    @api.get("/mounts/combinations/{combination_id}")
    def mounts_combination_get(combination_id: str):
        try:
            return mounts.get_combination(settings, combination_id)
        except Exception as exc:  # noqa: BLE001
            if hasattr(exc, "code") and hasattr(exc, "status"):
                _raise_mount(exc)
            raise

    @api.put("/mounts/combinations/{combination_id}")
    def mounts_combination_update(combination_id: str, body: MountCombinationPatch):
        try:
            return mounts.update_combination(settings, combination_id, body.model_dump(exclude_unset=True))
        except Exception as exc:  # noqa: BLE001
            if hasattr(exc, "code") and hasattr(exc, "status"):
                _raise_mount(exc)
            raise

    @api.delete("/mounts/combinations/{combination_id}")
    def mounts_combination_delete(combination_id: str):
        try:
            mounts.delete_combination(settings, combination_id)
            return {"ok": True}
        except Exception as exc:  # noqa: BLE001
            if hasattr(exc, "code") and hasattr(exc, "status"):
                _raise_mount(exc)
            raise

    @api.post("/mounts/combinations/{combination_id}/compose")
    def mounts_combination_compose(combination_id: str):
        try:
            combo, job = mounts.create_compose_job(settings, combination_id)
            return {"combination": combo, "job": _job_public(settings, job, detail=True)}
        except Exception as exc:  # noqa: BLE001
            if hasattr(exc, "code") and hasattr(exc, "status"):
                _raise_mount(exc)
            raise

    @api.get("/mounts/combinations/{combination_id}/file")
    def mounts_combination_file(combination_id: str):
        row = mounts.get_combination(settings, combination_id)
        path_str = None
        raw = mounts._combination_row(settings, combination_id)
        if raw:
            path_str = raw.get("preview_glb_path")
        if not path_str:
            raise HTTPException(status_code=404, detail="组合预览尚未生成")
        path = _inside_workspace(settings, Path(path_str))
        if not path.is_file():
            raise HTTPException(status_code=404, detail="组合预览文件缺失")
        return FileResponse(path, media_type="model/gltf-binary")

    @api.get("/mounts/combinations/{combination_id}/report")
    def mounts_combination_report(combination_id: str):
        raw = mounts._combination_row(settings, combination_id)
        if not raw:
            raise HTTPException(status_code=404, detail="骑乘组合不存在")
        path_str = raw.get("report_path")
        if not path_str or not Path(path_str).is_file():
            raise HTTPException(status_code=404, detail="组合报告不存在")
        path = _inside_workspace(settings, Path(path_str))
        return _read_json_file(str(path)) or {}

    @api.get("/jobs")
    def jobs(state: str | None = None, asset_id: str | None = None):
        return [_job_public(settings, item) for item in db.list_jobs(settings, state=state or None, asset_id=asset_id or None)]

    @api.post("/jobs")
    def create_job(body: JobCreateBody):
        asset = db.get_asset(settings, body.asset_id)
        if not asset:
            raise HTTPException(status_code=404, detail="资产不存在")
        kind = str(asset.get("kind", ""))
        if body.type == "rig" and kind in STATIC_KINDS:
            raise HTTPException(status_code=409, detail="静态建筑/环境资产会跳过骨骼绑定，请直接执行静态导出")
        if body.type == "static_export" and kind in HUMANOID_KINDS:
            raise HTTPException(status_code=409, detail="人形资产应先完成模板绑定，再使用动态 GLB 导出")
        if body.type in {"equip", "action", "actions"} and kind in STATIC_KINDS:
            raise HTTPException(status_code=409, detail="静态建筑/环境资产没有骨骼，不能执行装配或动作步骤")
        params = dict(body.params)
        if body.type in {"equip", "action", "actions"}:
            if not params.get("source_version"):
                params["source_version"] = asset.get("latest_version") or (db.source_version(settings, body.asset_id) or {}).get("version")
            params["asset_version"] = params.get("source_version")
        job = db.create_job(settings, asset_id=body.asset_id, type=body.type, params=params)
        return _job_public(settings, job, detail=True)

    @api.get("/jobs/{job_id}")
    def job_detail(job_id: str):
        job = db.get_job(settings, job_id)
        if not job:
            raise HTTPException(status_code=404, detail="任务不存在")
        return _job_public(settings, job, detail=True)

    @api.get("/jobs/{job_id}/events")
    def job_events(job_id: str, after_seq: int = 0):
        if not db.get_job(settings, job_id):
            raise HTTPException(status_code=404, detail="任务不存在")
        return db.job_events(settings, job_id, after_seq=after_seq)

    @api.post("/jobs/{job_id}/retry")
    def retry_job(job_id: str):
        try:
            job = db.create_retry_job(settings, job_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return _job_public(settings, job, detail=True)

    @api.post("/jobs/{job_id}/cancel")
    def cancel_job(job_id: str):
        try:
            job = db.cancel_job_transaction(settings, job_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="任务不存在") from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return _job_public(settings, job, detail=True)

    @api.get("/queue")
    def queue_state():
        return {"queue_paused": bool(db.get_setting(settings, "queue_paused", False))}

    @api.get("/settings")
    def get_settings():
        return db.all_settings(settings)

    @api.put("/settings/{key}")
    def put_setting(key: str, body: SettingValueBody):
        if key not in ALLOWED_SETTING_KEYS:
            raise HTTPException(status_code=400, detail=f"不支持的设置项: {key}")
        db.set_setting(settings, key, body.value)
        return {"key": key, "value": body.value}

    @api.post("/queue/pause")
    def pause_queue():
        db.set_setting(settings, "queue_paused", True)
        return {"queue_paused": True}

    @api.post("/queue/resume")
    def resume_queue():
        db.set_setting(settings, "queue_paused", False)
        return {"queue_paused": False}

    @api.post("/ws/ticket")
    def create_ws_ticket():
        now = time.monotonic()
        for key, expires_at in list(ws_tickets.items()):
            if expires_at <= now:
                ws_tickets.pop(key, None)
        ticket = secrets.token_urlsafe(32)
        ws_tickets[ticket] = now + 30.0
        return {"ticket": ticket, "expires_in": 30}

    app.include_router(api)

    @app.websocket("/api/ws")
    async def websocket_events(websocket: WebSocket):
        # Browsers cannot attach Authorization headers to WebSocket handshakes.
        # Use a one-time, 30-second ticket obtained through the authenticated API
        # instead of putting the long-lived bearer token in the URL.
        ticket = websocket.query_params.get("ticket", "")
        origin = websocket.headers.get("origin")
        authorized = False
        if not settings.api_token:
            authorized = True
        elif ticket:
            expires_at = ws_tickets.pop(ticket, 0.0)
            authorized = expires_at > time.monotonic()
        if not authorized:
            await websocket.close(code=1008, reason="未授权")
            return
        if origin and settings.allowed_origins and origin.rstrip("/") not in settings.allowed_origins:
            await websocket.close(code=1008, reason="Origin 不被允许")
            return
        await websocket.accept()
        after_id = int(websocket.query_params.get("after_id", "0") or 0)
        last_heartbeat = asyncio.get_event_loop().time()
        try:
            while True:
                events = await asyncio.to_thread(db.events_after, settings, after_id, 200)
                if events:
                    for event in events:
                        after_id = max(after_id, int(event["id"]))
                        await websocket.send_json({"type": "job_event", "after_id": after_id, "event": event})
                now = asyncio.get_event_loop().time()
                if now - last_heartbeat >= 5.0:
                    last_heartbeat = now
                    await websocket.send_json({"type": "heartbeat", "ts": now})
                await asyncio.sleep(0.2)
        except WebSocketDisconnect:
            return
        except Exception:  # noqa: BLE001
            try:
                await websocket.close()
            except Exception:  # noqa: BLE001
                pass

    return app
