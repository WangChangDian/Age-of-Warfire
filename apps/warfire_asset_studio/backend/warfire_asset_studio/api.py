from __future__ import annotations

import asyncio
import hashlib
import json
import os
import shutil
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from . import __version__, db
from .config import Settings, load_settings
from .environment import probe_environment
from .glb_inspect import inspect_glb, sha256_file
from .importer import ImportRejected, import_glb_bytes
from .pipeline import JobRunner, compact_inspection
from .templates import load_templates

ALLOWED_IMPORT_KINDS = {"humanoid", "building", "static", "environment", "mount", "vehicle", "chariot", "equipment"}
STATIC_KINDS = {"building", "static", "environment"}
HUMANOID_KINDS = {"humanoid", "unit", "character"}
JOB_TYPES = {"inspect", "rig", "static_export"}


class JobCreateBody(BaseModel):
    type: Literal["inspect", "rig", "static_export"]
    asset_id: str = Field(min_length=1)
    params: dict[str, Any] = Field(default_factory=dict)


class SettingsPatch(BaseModel):
    value: Any


class SettingValueBody(BaseModel):
    value: Any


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
        db.recover_interrupted_jobs(settings)
        runner = JobRunner(settings)
        app.state.runner = runner
        runner.start()
        try:
            yield
        finally:
            runner.stop()

    app = FastAPI(title="Warfire Asset Studio V1.0", version=__version__, lifespan=lifespan)
    app.state.settings = settings
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.allowed_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Accept", "Origin"],
        expose_headers=["Content-Disposition"],
    )

    api = APIRouter(prefix="/api", dependencies=[Depends(_require_token)])

    @api.get("/health")
    def health(request: Request):
        return {
            "ok": True,
            "name": "Warfire Asset Studio",
            "version": __version__,
            "workspace": str(settings.workspace_root),
            "database": str(settings.db_path),
            "paid_cloud_enabled": False,
        }

    @api.get("/environment")
    def environment():
        return probe_environment(settings)

    @api.get("/templates")
    def templates():
        return load_templates(settings.templates_path)

    @api.get("/library")
    def library(category: str | None = None):
        return db.list_library(settings, category)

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
        job = db.create_job(settings, asset_id=body.asset_id, type=body.type, params=body.params)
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
        job = db.get_job(settings, job_id)
        if not job:
            raise HTTPException(status_code=404, detail="任务不存在")
        if job["state"] in {"passed", "failed", "cancelled"}:
            raise HTTPException(status_code=409, detail=f"任务已为终态: {job['state']}")
        db.update_job(settings, job_id, cancel_requested=1)
        if job["state"] == "queued":
            db.update_job(settings, job_id, state="cancelled", error_code="cancelled", error_message="用户取消", finished_at=db.utc_now())
            db.append_event(settings, job_id, event_type="cancelled", message="排队任务已取消", level="warning", data={})
        return _job_public(settings, db.get_job(settings, job_id) or job, detail=True)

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

    app.include_router(api)

    @app.websocket("/api/ws")
    async def websocket_events(websocket: WebSocket):
        # Loopback WebSocket auth uses the same per-process token; browsers cannot
        # attach Authorization headers to WebSocket handshakes.
        token = websocket.query_params.get("token", "")
        origin = websocket.headers.get("origin")
        if settings.api_token and token != settings.api_token:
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
