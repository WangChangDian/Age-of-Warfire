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
from urllib.parse import quote

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from . import __version__, asset_governance, batch, db, generation, mounts, rig_calibration
from .config import Settings, load_settings
from .environment import ToolConfigError, probe_environment, require_verified_blender_runtime, tool_paths_config, update_tool_path_overrides
from .glb_inspect import inspect_glb, sha256_file
from .importer import ImportRejected, import_glb_path
from .pipeline import (
    JobRunner,
    _assert_derived_source_rest_ready,
    _normalize_bone_edit_params,
    compact_inspection,
    confirm_bone_edit_candidate,
    promote_version,
    reconcile_workspace_state,
    resolve_render_action_profile,
)
from .templates import load_templates

ALLOWED_IMPORT_KINDS = {"humanoid", "unit", "character", "building", "static", "environment", "mount", "vehicle", "chariot", "equipment"}
STATIC_KINDS = {"building", "static", "environment"}
HUMANOID_KINDS = {"humanoid", "unit", "character"}
JOB_TYPES = {"inspect", "rig", "static_export", "equip", "action", "actions", "mesh_repair", "weight_edit", "bone_edit", "batch_item", "binding_diagnosis", "retarget_preview"}


class JobCreateBody(BaseModel):
    type: Literal["inspect", "rig", "static_export", "equip", "action", "actions", "mesh_repair", "weight_edit", "bone_edit", "retarget_preview"]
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


class AssetGovernanceRegistrationBody(BaseModel):
    sample_id: str | None = None
    category: str = Field(min_length=1, max_length=80)
    role: str = Field(min_length=1, max_length=80)
    purpose: Literal["acceptance_coverage", "delivery_coverage", "diagnostic_only"] = "acceptance_coverage"
    source: dict[str, Any] = Field(default_factory=dict)
    authorization: dict[str, Any] = Field(default_factory=dict)
    diagnostic_policy: Literal["structural", "binding_required"] = "structural"


class GovernanceDiagnosisBody(BaseModel):
    version_name: str | None = None
    force: bool = False


class RigCalibrationCreateBody(BaseModel):
    version_name: str | None = None
    template_id: str = "standard_humanoid_18"
    auto_ground: bool = True
    target_height: float | None = None
    facing: Literal["front", "back"] = "front"


class RigCalibrationUpdateBody(BaseModel):
    markers: dict[str, Any] | None = None
    options: dict[str, Any] | None = None
    views_reviewed: list[str] | None = None
    user_confirmed: bool | None = None
    # Optional at the schema layer only so a missing revision is returned as
    # the contractually required HTTP 409 instead of a generic 422.
    revision: int | None = None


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
    fps: int | None = Field(default=None, ge=1, le=60)
    frame_size: int = Field(default=128, ge=32, le=512)
    supersample: int = Field(default=1, ge=1, le=3)
    loop: bool | None = None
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
    source_version: str | None = None
    mask_png_base64: str


class TimelinePutBody(BaseModel):
    action: str
    events: list[dict[str, Any]] = Field(default_factory=list)
    expected_revision: int | None = Field(default=None, ge=0)
    revision: int | None = Field(default=None, ge=0)


class RetargetMappingBody(BaseModel):
    version: str | None = None
    template_id: str | None = None
    revision: int | None = Field(default=None, ge=0)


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


def _precondition_headers(code: str, recovery: Any = None) -> dict[str, str]:
    headers = {"X-WAS-Precondition-Code": str(code or "blocked")}
    if isinstance(recovery, dict):
        route = str(recovery.get("route") or "").strip()
        action = str(recovery.get("action") or "").strip()
        if route:
            headers["X-WAS-Recovery-Route"] = quote(route, safe="/:")
        if action:
            headers["X-WAS-Recovery-Action"] = quote(action, safe="_-")
    return headers


def _raise_batch(exc: "batch.BatchError") -> None:
    detail: Any = exc.code
    if exc.details is not None:
        detail = {"code": exc.code, "message": str(exc), "details": exc.details}
    headers = _precondition_headers(exc.code, (exc.details or {}).get("recovery") if isinstance(exc.details, dict) else None)
    if exc.code != "asset_version_busy" and not str(exc.code).startswith("sample_"):
        headers.pop("X-WAS-Precondition-Code", None)
    raise HTTPException(status_code=exc.status, detail=detail, headers=headers) from exc


def _raise_precondition(result: dict[str, Any]) -> None:
    message = str(result.get("message") or result.get("code") or "前置条件未满足")
    raise HTTPException(
        status_code=409,
        detail=message,
        headers=_precondition_headers(str(result.get("code") or "blocked"), result.get("recovery")),
    )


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
    if str(item.get("state") or "") in {"failed", "interrupted", "cancelled"}:
        item["retry_precondition"] = batch.retry_precondition(settings, item)
    if detail:
        events = db.job_events(settings, item["id"])
        item["events"] = events
        item["steps"] = _derive_steps(item, events)
    return item


def _render_public(settings: Settings, record: dict[str, Any], *, detail: bool = False) -> dict[str, Any]:
    item = dict(record)
    if item.get("loop") is not None:
        item["loop"] = bool(item["loop"])
    manifest_path = record.get("manifest_path")
    if manifest_path and Path(str(manifest_path)).is_file():
        from .render_events import render_edit_lock

        with render_edit_lock(Path(str(manifest_path)).resolve().parent):
            manifest = _read_json_file(manifest_path)
    else:
        manifest = _read_json_file(manifest_path)
    if isinstance(manifest, dict):
        if detail:
            item["manifest"] = manifest
        item["quality"] = manifest.get("quality")
        item["godot"] = manifest.get("godot")
        item["profile"] = manifest.get("profile")
        item["events"] = manifest.get("events")
        item["atlas"] = manifest.get("atlas")
        item["mask_atlas"] = manifest.get("mask_atlas")
        item["source_glb"] = manifest.get("source_glb")
        item["dual_export"] = manifest.get("dual_export")
        item["glb_godot"] = manifest.get("glb_godot")
    if record.get("id"):
        item["atlas_url"] = f"/api/renders/{record['id']}/file?kind=atlas"
        item["mask_atlas_url"] = f"/api/renders/{record['id']}/file?kind=mask_atlas"
        item["model_glb_url"] = f"/api/renders/{record['id']}/file?kind=glb"
        item["manifest_url"] = f"/api/renders/{record['id']}/file?kind=manifest"
        item["events_url"] = f"/api/renders/{record['id']}/file?kind=events"
        item["dual_export_url"] = f"/api/renders/{record['id']}/dual-export"
    return item


def _validate_render_dual_package(settings: Settings, record: dict[str, Any]) -> dict[str, Any]:
    """Validate a render record as a same-version dual-artifact bundle."""
    from . import rendering

    manifest_raw = str(record.get("manifest_path") or "")
    if not manifest_raw or not Path(manifest_raw).is_file():
        return {"ok": False, "errors": ["manifest_missing"], "checks": []}
    manifest_path = Path(manifest_raw).resolve()
    try:
        manifest = _read_json_file(manifest_path)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "errors": [f"manifest_unreadable:{exc}"], "checks": []}
    if not isinstance(manifest, dict):
        return {"ok": False, "errors": ["manifest_not_object"], "checks": []}
    binding_errors: list[str] = []
    if str(record.get("state") or "") != "passed":
        binding_errors.append("render_state_not_passed")
    manifest_sha256 = sha256_file(manifest_path).lower()
    anchored_manifest_sha256 = _render_manifest_anchor(record)
    if not anchored_manifest_sha256:
        binding_errors.append("manifest_anchor_missing")
    elif anchored_manifest_sha256 != manifest_sha256:
        binding_errors.append("manifest_anchor_mismatch")
    version = db.get_version(settings, str(record.get("asset_id") or ""), str(record.get("source_version") or ""))
    expected_sha: str | None = None
    expected_bytes: int | None = None
    if not version:
        binding_errors.append("source_version_missing")
    else:
        glb_path_raw = str(version.get("glb_path") or "")
        glb_path = Path(glb_path_raw) if glb_path_raw else None
        if glb_path is None or not glb_path.is_file():
            binding_errors.append("source_version_glb_missing")
        else:
            expected_sha = sha256_file(glb_path).lower()
            expected_bytes = glb_path.stat().st_size
            recorded = str(version.get("artifact_sha256") or "").lower()
            if recorded and recorded != expected_sha:
                binding_errors.append("source_version_glb_sha_mismatch")
    validation = rendering.validate_dual_export_bundle(
        manifest_path.parent, manifest,
        expected_asset_id=str(record.get("asset_id") or ""),
        expected_source_version=str(record.get("source_version") or ""),
        expected_action=str(record.get("action") or ""),
        expected_glb_sha256=expected_sha,
        expected_glb_bytes=expected_bytes,
        manifest_path=manifest_path,
    )
    if binding_errors:
        validation["ok"] = False
        validation["errors"] = binding_errors + list(validation.get("errors") or [])
    validation["render_id"] = record.get("id")
    validation["asset_id"] = record.get("asset_id")
    validation["source_version"] = record.get("source_version")
    validation["expected_source_glb_sha256"] = expected_sha
    validation["manifest_sha256"] = manifest_sha256
    validation["manifest_anchor_sha256"] = anchored_manifest_sha256
    validation["manifest_bytes"] = manifest_path.stat().st_size
    return validation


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


def _swap_journal_path(out_dir: Path) -> Path:
    return out_dir.parent / f".was-render-swap-{out_dir.name}.json"


def _write_swap_journal(out_dir: Path, payload: dict[str, Any]) -> None:
    journal = _swap_journal_path(out_dir)
    journal.parent.mkdir(parents=True, exist_ok=True)
    temp = journal.with_name(f".{journal.name}.{time.time_ns()}.tmp")
    temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with temp.open("rb") as handle:
        os.fsync(handle.fileno())
    os.replace(temp, journal)


def _swap_render_dir(out_dir: Path, staging_dir: Path) -> Path:
    backup = Path(tempfile.mkdtemp(prefix=f".{out_dir.name}.backup-", dir=str(out_dir.parent)))
    backup.rmdir()
    journal_path = _swap_journal_path(out_dir)
    journal = {
        "schema_version": 1,
        "out_dir": str(out_dir.resolve()),
        "staging_dir": str(staging_dir.resolve()),
        "backup_dir": str(backup.resolve()),
        "phase": "prepared",
    }
    _write_swap_journal(out_dir, journal)
    try:
        os.replace(out_dir, backup)
    except Exception:
        try:
            journal_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    journal["phase"] = "backed_up"
    _write_swap_journal(out_dir, journal)
    try:
        os.replace(staging_dir, out_dir)
    except Exception:
        try:
            os.replace(backup, out_dir)
        except Exception:
            pass
        else:
            try:
                journal_path.unlink(missing_ok=True)
            except OSError:
                pass
        raise
    journal["phase"] = "installed"
    _write_swap_journal(out_dir, journal)
    return backup


def _finish_render_swap(out_dir: Path, backup_dir: Path) -> None:
    journal_path = _swap_journal_path(out_dir)
    payload = _read_json_file(journal_path) if journal_path.is_file() else None
    if isinstance(payload, dict):
        payload["phase"] = "committed"
        _write_swap_journal(out_dir, payload)
    if backup_dir.is_dir():
        try:
            shutil.rmtree(backup_dir)
        except OSError:
            # Leave the committed journal in place so startup recovery retries
            # cleanup instead of leaking a backup directory.
            return
    journal_path.unlink(missing_ok=True)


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
        _swap_journal_path(out_dir).unlink(missing_ok=True)


def recover_render_swaps(workspace_root: Path) -> dict[str, int]:
    """Recover interrupted directory swaps before serving render files again."""
    from .render_events import render_edit_lock

    root = Path(workspace_root).resolve()
    renders_root = root / "renders"
    result = {"journals": 0, "rolled_back": 0, "committed_cleaned": 0, "ignored": 0, "orphans_cleaned": 0}
    if not renders_root.is_dir():
        return result
    referenced: set[Path] = set()
    for journal_path in sorted(renders_root.rglob(".was-render-swap-*.json")):
        result["journals"] += 1
        try:
            payload = _read_json_file(journal_path)
            if not isinstance(payload, dict) or payload.get("schema_version") != 1:
                raise ValueError("journal schema invalid")
            out_dir = Path(str(payload.get("out_dir") or "")).resolve()
            staging_dir = Path(str(payload.get("staging_dir") or "")).resolve()
            backup_dir = Path(str(payload.get("backup_dir") or "")).resolve()
            for candidate in (out_dir, staging_dir, backup_dir):
                candidate.relative_to(root)
            if journal_path.resolve().parent != out_dir.parent:
                raise ValueError("journal path mismatch")
            phase = str(payload.get("phase") or "")
            with render_edit_lock(out_dir):
                if phase == "committed":
                    if not out_dir.is_dir():
                        raise ValueError("committed swap lost output directory")
                    if backup_dir.is_dir():
                        shutil.rmtree(backup_dir)
                    if staging_dir.is_dir():
                        shutil.rmtree(staging_dir)
                    result["committed_cleaned"] += 1
                elif backup_dir.is_dir():
                    if out_dir.is_dir():
                        failed = Path(tempfile.mkdtemp(prefix=f".{out_dir.name}.recovered-", dir=str(out_dir.parent)))
                        failed.rmdir()
                        os.replace(out_dir, failed)
                        os.replace(backup_dir, out_dir)
                        shutil.rmtree(failed, ignore_errors=True)
                    else:
                        os.replace(backup_dir, out_dir)
                    result["rolled_back"] += 1
                    if staging_dir.is_dir():
                        shutil.rmtree(staging_dir)
                elif out_dir.is_dir():
                    # Crash happened before the first rename: the original
                    # output directory is intact and only staging is orphaned.
                    if staging_dir.is_dir():
                        shutil.rmtree(staging_dir)
                    result["committed_cleaned"] += 1
                else:
                    raise ValueError("swap recovery lost both current and backup directories")
                journal_path.unlink(missing_ok=True)
        except Exception:  # noqa: BLE001
            result["ignored"] += 1
            try:
                payload = _read_json_file(journal_path) if journal_path.is_file() else None
                if isinstance(payload, dict):
                    for key in ("out_dir", "staging_dir", "backup_dir"):
                        value = payload.get(key)
                        if value:
                            referenced.add(Path(str(value)).resolve())
            except Exception:  # noqa: BLE001
                pass

    # Interrupted journal writes and staging/backup directories created before
    # a journal existed must not accumulate across restarts.
    for temp_journal in renders_root.rglob(".was-render-swap-*.tmp"):
        try:
            if temp_journal.is_file():
                temp_journal.unlink()
        except OSError:
            pass
    tags = (".edit-", ".backup-", ".cow-", ".failed-", ".recovered-")
    for directory in sorted(renders_root.rglob(".*"), key=lambda item: len(item.parts), reverse=True):
        if not directory.is_dir() or directory.resolve() in referenced:
            continue
        parent = directory.parent
        matched_out_dir = False
        for sibling in parent.iterdir():
            if not sibling.is_dir() or sibling.name.startswith("."):
                continue
            if any(directory.name.startswith(f".{sibling.name}{tag}") for tag in tags):
                matched_out_dir = True
                break
        if not matched_out_dir:
            continue
        try:
            shutil.rmtree(directory)
            result["orphans_cleaned"] += 1
        except OSError:
            pass
    return result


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


def _validate_mask_edit_identity(
    record: dict[str, Any],
    manifest: Any,
    *,
    render_id: str,
    expected_action: str | None,
    expected_version: str | None,
    require_owner: bool = False,
) -> None:
    """Reject mask edits whose action/version/ownership disagree with the manifest."""
    if not isinstance(manifest, dict):
        raise HTTPException(status_code=409, detail="渲染尚未完成或 manifest 不存在")
    manifest_action = str(manifest.get("action") or "").strip()
    if not manifest_action:
        raise HTTPException(status_code=409, detail="渲染 manifest 缺少 action")
    record_action = str(record.get("action") or "").strip()
    if record_action != manifest_action:
        raise HTTPException(status_code=409, detail="渲染记录的 action 与 manifest 不一致")
    if expected_action is not None and str(expected_action) != manifest_action:
        raise HTTPException(status_code=400, detail="遮罩编辑 action 与渲染 manifest 不一致")
    manifest_version = str(manifest.get("source_version") or "").strip()
    record_version = str(record.get("source_version") or "").strip()
    if not manifest_version or manifest_version != record_version:
        raise HTTPException(status_code=409, detail="渲染 manifest 的 source_version 与记录不一致")
    if expected_version is not None and str(expected_version) != manifest_version:
        raise HTTPException(status_code=400, detail="遮罩编辑 source_version 与渲染 manifest 不一致")
    manifest_asset = str(manifest.get("asset_id") or "").strip()
    record_asset = str(record.get("asset_id") or "").strip()
    if not manifest_asset or manifest_asset != record_asset:
        raise HTTPException(status_code=409, detail="渲染 manifest 的 asset_id 与记录不一致")
    manifest_render_id = str(manifest.get("render_id") or "").strip()
    if not manifest_render_id:
        raise HTTPException(status_code=409, detail="渲染 manifest 缺少 render_id")
    if require_owner and manifest_render_id != render_id:
        raise HTTPException(status_code=409, detail="渲染目录归其他记录所有，无法原地编辑缓存别名")


def _render_record_result(record: dict[str, Any]) -> dict[str, Any]:
    raw = record.get("result")
    if isinstance(raw, dict):
        return dict(raw)
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            return {}
        return dict(parsed) if isinstance(parsed, dict) else {}
    return {}


def _render_manifest_anchor(record: dict[str, Any]) -> str:
    raw = _render_record_result(record).get("manifest_sha256")
    value = str(raw or "").strip().lower()
    return value if len(value) == 64 else ""


def _render_result_json_with_manifest(record: dict[str, Any], manifest_path: Path | str) -> str:
    path = Path(manifest_path)
    result = _render_record_result(record)
    result["manifest_sha256"] = sha256_file(path)
    result["manifest_bytes"] = path.stat().st_size
    return json.dumps(result, ensure_ascii=False, separators=(",", ":"))


def _update_render_record_paths(settings: Settings, render_id: str, target_dir: Path, manifest: dict[str, Any]) -> None:
    atlas = manifest.get("atlas") if isinstance(manifest.get("atlas"), dict) else {}
    mask_atlas = manifest.get("mask_atlas") if isinstance(manifest.get("mask_atlas"), dict) else {}
    godot = manifest.get("godot") if isinstance(manifest.get("godot"), dict) else {}
    manifest_path = target_dir / "manifest.json"
    fields: dict[str, Any] = {"manifest_path": str(manifest_path)}
    if atlas.get("path"):
        fields["atlas_path"] = str(_render_rel_path(target_dir, atlas["path"]))
    if mask_atlas.get("path"):
        fields["mask_atlas_path"] = str(_render_rel_path(target_dir, mask_atlas["path"]))
    report_name = str(godot.get("report") or "godot_sprite_report.json")
    fields["report_path"] = str(_render_rel_path(target_dir, report_name))
    if manifest_path.is_file():
        record = db.get_render_export(settings, render_id) or {}
        fields["result_json"] = _render_result_json_with_manifest(record, manifest_path)
    db.update_render_export(settings, render_id, **fields)


def _recompute_render_cache_key(
    settings: Settings,
    record: dict[str, Any],
    *,
    asset_id: str,
    version_name: str,
    action: str,
    manifest: dict[str, Any],
) -> str | None:
    """Recompute a synced render's content key after its timeline changed.

    The render cache key includes the normalized event/sound/template dependency
    fingerprint.  Timeline synchronization rewrites ``events.json`` and the
    manifest, so the DB record must move to the new key or the next identical
    render misses the cache and re-runs Blender needlessly.
    """
    job_id = str(record.get("job_id") or "")
    if not job_id:
        return None
    job = db.get_job(settings, job_id)
    version = db.get_version(settings, asset_id, version_name)
    if not job or not version:
        return None
    params = job.get("params") if isinstance(job.get("params"), dict) else {}
    if not params:
        return None
    try:
        from . import pipeline as pipeline_module
        from . import rendering as rendering_module

        glb_path = Path(str(version.get("glb_path") or ""))
        if not glb_path.is_file():
            return None
        parent_artifact_sha256 = str(
            version.get("resolved_artifact_sha256")
            or pipeline_module._version_artifact_sha256(version, glb_path)
        )
        static_flag = bool(params.get("static"))
        record_action = str(params.get("action") or record.get("action") or action)
        if static_flag:
            record_action = "static"
        requested_loop = bool(params["loop"]) if params.get("loop") is not None else None
        try:
            effective_profile = pipeline_module.resolve_render_action_profile(
                settings, record_action, static=static_flag, requested_loop=requested_loop,
            )
        except ValueError:
            return None
        if static_flag:
            fps = 1
            loop_flag = False
        else:
            fps = int(params.get("fps") or effective_profile.get("fps") or record.get("fps") or 12)
            loop_flag = bool(effective_profile["loop"])
        frame_size = int(params.get("frame_size") or record.get("frame_size") or 128)
        supersample = int(params.get("supersample") or 1)
        if supersample not in {1, 2, 3}:
            return None
        directions = params.get("directions") if isinstance(params.get("directions"), list) and params.get("directions") else None
        if static_flag:
            directions = [str(params.get("static_direction") or "S").upper()]
        elif not directions:
            directions = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
        directions = [str(d).upper() for d in directions]
        normalize = {
            "action": record_action, "static": static_flag, "fps": fps, "loop": loop_flag,
            "frame_size": frame_size, "supersample": supersample, "directions": directions,
            "mask_mode": str(params.get("mask_mode") or "combined"),
            "mask_material_indices": [int(x) for x in (params.get("mask_material_indices") or [])],
            "mask_material_names": [str(x) for x in (params.get("mask_material_names") or [])],
            "mask_z_min_frac": float(params.get("mask_z_min_frac", 0.34)),
            "mask_z_max_frac": float(params.get("mask_z_max_frac", 0.68)),
            "include_equipment_in_mask": bool(params.get("include_equipment_in_mask", False)),
            "samples": int(params.get("samples") or 8),
            "frame_count": int(params["frame_count"]) if params.get("frame_count") is not None else None,
            "artifact_contract_version": rendering_module.DUAL_EXPORT_CONTRACT_VERSION,
            "sprite_verify_rule_version": pipeline_module.GODOT_SPRITE_VERIFY_RULE_VERSION,
            "glb_verify_rule_version": pipeline_module.GODOT_ANIMATION_VERIFY_RULE_VERSION,
        }
        events_list = manifest.get("events") if isinstance(manifest.get("events"), list) else []
        dependencies, sounds = pipeline_module._render_cache_dependencies(settings, events_list)
        dependency_sha = str(dependencies["sha256"])
        declared_dependency_sha = str(manifest.get("render_dependencies_sha256") or "").lower()
        if declared_dependency_sha and declared_dependency_sha != dependency_sha.lower():
            return None
        normalize["events_sha256"] = dependencies["events_sha256"]
        normalize["sounds_sha256"] = pipeline_module._fingerprint(sounds)
        normalize["templates_sha256"] = dependencies["templates_sha256"]
        normalize["render_dependencies_sha256"] = dependency_sha
        return pipeline_module.make_cache_key(
            "render", parent_artifact_sha256, normalize,
            parent_version=str(version.get("version") or version_name),
        )
    except Exception:  # noqa: BLE001
        return None


def _materialize_render_alias(
    settings: Settings,
    record: dict[str, Any],
    *,
    render_id: str,
    source_manifest_path: Path,
    expected_action: str | None,
    expected_version: str | None,
) -> dict[str, Any]:
    """Copy a legacy cache-alias render into its own directory before editing."""
    from .render_events import render_edit_lock

    asset_id = str(record.get("asset_id") or "")
    if not asset_id:
        raise HTTPException(status_code=409, detail="渲染记录缺少 asset_id")
    asset_root = (settings.workspace_root / "renders" / asset_id).resolve()
    target_dir = (asset_root / render_id).resolve()
    try:
        target_dir.relative_to(asset_root)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail="缓存副本目标目录非法") from exc
    source_dir = source_manifest_path.parent.resolve()
    if source_dir == target_dir:
        raise HTTPException(status_code=409, detail="渲染 manifest 的 render_id 与记录不一致")
    target_dir.parent.mkdir(parents=True, exist_ok=True)
    with ExitStack() as stack:
        for lock_root in sorted({source_dir, target_dir}, key=str):
            stack.enter_context(render_edit_lock(lock_root))
        fresh = db.get_render_export(settings, render_id) or record
        fresh_manifest_path = Path(str(fresh.get("manifest_path") or "")).resolve()
        fresh_dir = fresh_manifest_path.parent
        fresh_manifest = _read_json_file(fresh_manifest_path) if fresh_manifest_path.is_file() else None
        _validate_mask_edit_identity(
            fresh, fresh_manifest, render_id=render_id,
            expected_action=expected_action, expected_version=expected_version,
        )
        if fresh_dir == target_dir and str(fresh_manifest.get("render_id") or "") == render_id:
            return fresh
        target_manifest_path = target_dir / fresh_manifest_path.name
        if target_manifest_path.is_file():
            target_manifest = _read_json_file(target_manifest_path)
            if isinstance(target_manifest, dict) and str(target_manifest.get("render_id") or "") == render_id:
                _update_render_record_paths(settings, render_id, target_dir, target_manifest)
                return db.get_render_export(settings, render_id) or fresh
        if target_dir.exists():
            raise HTTPException(status_code=409, detail="目标渲染目录已存在且不属于当前缓存副本")
        staging = Path(tempfile.mkdtemp(prefix=f".{target_dir.name}.cow-", dir=str(target_dir.parent)))
        try:
            shutil.copytree(fresh_dir, staging, dirs_exist_ok=True)
            (staging / "edit_audit.jsonl").unlink(missing_ok=True)
            staged_manifest_path = staging / fresh_manifest_path.name
            staged_manifest = _read_json_file(staged_manifest_path)
            if not isinstance(staged_manifest, dict):
                raise HTTPException(status_code=409, detail="渲染 manifest 非法，无法复制缓存")
            previous_owner = str(staged_manifest.get("render_id") or "")
            staged_manifest["render_id"] = render_id
            if previous_owner and previous_owner != render_id:
                staged_manifest["cached_from"] = previous_owner
            godot = staged_manifest.get("godot")
            if isinstance(godot, dict):
                report_name = str(godot.get("report") or "")
                if report_name:
                    report_path = _render_rel_path(staging, report_name)
                    report_payload = _read_json_file(report_path) if report_path.is_file() else None
                    if isinstance(report_payload, dict):
                        report_payload["source_manifest"] = str(target_manifest_path)
                        report_payload["render_id"] = render_id
                        _atomic_render_json(report_path, report_payload)
                        godot["report_sha256"] = sha256_file(report_path)
            glb_godot = staged_manifest.get("glb_godot")
            if isinstance(glb_godot, dict):
                glb_report_name = str(glb_godot.get("report") or "godot_glb_report.json")
                glb_report_path = _render_rel_path(staging, glb_report_name)
                glb_report_payload = _read_json_file(glb_report_path) if glb_report_path.is_file() else None
                if isinstance(glb_report_payload, dict):
                    glb_report_payload["render_id"] = render_id
                    _atomic_render_json(glb_report_path, glb_report_payload)
                    glb_godot["report_sha256"] = sha256_file(glb_report_path)
            dual = staged_manifest.get("dual_export")
            if isinstance(dual, dict):
                dual["render_id"] = render_id
            _atomic_render_json(staged_manifest_path, staged_manifest)
            os.replace(staging, target_dir)
            staging = None
        finally:
            if staging is not None and staging.exists():
                shutil.rmtree(staging, ignore_errors=True)
        copied_manifest = _read_json_file(target_manifest_path)
        if not isinstance(copied_manifest, dict):
            raise HTTPException(status_code=409, detail="复制后的渲染 manifest 非法")
        _update_render_record_paths(settings, render_id, target_dir, copied_manifest)
        return db.get_render_export(settings, render_id) or fresh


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

    groups: dict[Path, dict[str, Any]] = {}
    for record in db.list_render_exports(settings, asset_id, source_version=version_name, action=action):
        if str(record.get("state") or "") != "passed":
            continue
        manifest_raw = str(record.get("manifest_path") or "")
        if not manifest_raw:
            continue
        manifest_path = Path(manifest_raw).resolve()
        if not manifest_path.is_file():
            continue
        manifest = _read_json_file(manifest_path)
        if not isinstance(manifest, dict):
            raise RenderTimelineError("渲染 manifest 非法，无法同步时间轴", code="manifest_invalid", status_code=409)
        if str(manifest.get("action") or "").strip() != action:
            # Never rewrite a directory owned by a different action.
            continue
        manifest_version = str(manifest.get("source_version") or "").strip()
        if manifest_version and manifest_version != version_name:
            raise RenderTimelineError("渲染 manifest 的 source_version 与时间轴版本不一致", code="manifest_version_mismatch", status_code=409)
        manifest_asset = str(manifest.get("asset_id") or "").strip()
        if manifest_asset and manifest_asset != asset_id:
            raise RenderTimelineError("渲染 manifest 的 asset_id 与时间轴资产不一致", code="manifest_asset_mismatch", status_code=409)
        out_dir = manifest_path.parent
        group = groups.setdefault(out_dir, {"manifest_path": manifest_path, "records": []})
        group["records"].append(record)
    if not groups:
        return 0
    # Deterministic lock order prevents ABBA deadlocks when two edits touch
    # overlapping render sets.
    target_dirs = sorted(groups, key=str)
    staged: list[tuple[Path, Path, Path]] = []
    old_record_fields = {
        str(record["id"]): {
            "report_path": record.get("report_path"),
            "cache_key": record.get("cache_key"),
            "result_json": json.dumps(_render_record_result(record), ensure_ascii=False, separators=(",", ":")),
        }
        for group in groups.values() for record in group["records"]
    }
    try:
        with ExitStack() as stack:
            for out_dir in target_dirs:
                stack.enter_context(render_edit_lock(out_dir))
            for out_dir in target_dirs:
                manifest_path = groups[out_dir]["manifest_path"]
                staging = _stage_render_dir(out_dir)
                staged.append((out_dir, staging, manifest_path))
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
                    report_manifest_path=out_dir / manifest_path.name,
                )
                if not report.get("ok"):
                    failures = report.get("errors") or ["Godot 重验失败"]
                    raise RenderTimelineError(
                        "时间轴更新后的 Godot 事件/音频验收失败: " + "；".join(str(x) for x in failures[:4]),
                        code="render_timeline_godot_failed",
                        status_code=409,
                    )
            backups: list[tuple[Path, Path]] = []
            try:
                for out_dir, staging, _manifest_path in staged:
                    backups.append((out_dir, _swap_render_dir(out_dir, staging)))
                for out_dir, _backup in backups:
                    synced_manifest = _read_json_file(out_dir / groups[out_dir]["manifest_path"].name)
                    if not isinstance(synced_manifest, dict):
                        raise RenderTimelineError("时间轴同步后的渲染 manifest 无法读取", code="manifest_invalid", status_code=409)
                    for record in groups[out_dir]["records"]:
                        next_cache_key = _recompute_render_cache_key(
                            settings, record, asset_id=asset_id, version_name=version_name,
                            action=action, manifest=synced_manifest,
                        )
                        synced_manifest_path = out_dir / groups[out_dir]["manifest_path"].name
                        db.update_render_export(
                            settings, record["id"],
                            report_path=str(out_dir / "godot_sprite_report.json"),
                            result_json=_render_result_json_with_manifest(record, synced_manifest_path),
                            error_message=None,
                            **(
                                {"cache_key": next_cache_key}
                                if next_cache_key is not None
                                else {}
                            ),
                        )
                for out_dir, backup in backups:
                    _finish_render_swap(out_dir, backup)
                    for record in groups[out_dir]["records"]:
                        _audit_render_edit(
                            out_dir,
                            render_id=str(record["id"]),
                            kind="timeline_update",
                            status="passed",
                            detail={"action": action, "events_count": len(events)},
                        )
                return len(staged)
            except Exception:
                for out_dir, backup in reversed(backups):
                    try:
                        _restore_render_dir(out_dir, backup)
                    except Exception:  # noqa: BLE001
                        pass
                for record_id, old_fields in old_record_fields.items():
                    try:
                        db.update_render_export(settings, record_id, **old_fields)
                    except Exception:  # noqa: BLE001
                        pass
                raise
    except Exception as exc:
        for out_dir in target_dirs:
            for record in groups[out_dir]["records"]:
                _audit_render_edit(
                    out_dir,
                    render_id=str(record["id"]),
                    kind="timeline_update",
                    status="failed",
                    errors=[str(exc)],
                    detail={"action": action},
                )
        raise
    finally:
        for _out_dir, staging, _manifest_path in staged:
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
        recover_render_swaps(settings.workspace_root)
        reconcile_workspace_state(settings)
        db.recover_interrupted_jobs(settings)
        mounts.recover_compose_state(settings)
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
        result = _asset_public(settings, asset, detail=True)
        result["preconditions"] = batch.precondition_bundle(settings, asset_id)
        result["governance"] = asset_governance.asset_status(settings, asset_id)
        return result

    @api.get("/assets/{asset_id}/preconditions")
    def asset_preconditions(asset_id: str, version: str | None = None):
        if not db.get_asset(settings, asset_id):
            raise HTTPException(status_code=404, detail="资产不存在")
        return batch.precondition_bundle(settings, asset_id, version)

    def _retarget_public(asset: dict[str, Any], version: dict[str, Any]) -> dict[str, Any]:
        from . import skeleton_retarget

        templates = load_templates(settings.templates_path)
        resolved = str(version.get("version") or "")
        glb_path = Path(str(version.get("glb_path") or ""))
        response: dict[str, Any] = {
            "asset_id": asset["id"],
            "version": resolved,
            "template_id": skeleton_retarget.TARGET_HUMANOID_TEMPLATE,
            "supported_actions": list(skeleton_retarget.RETARGET_PREVIEW_ACTIONS),
            "preview_versions": [],
        }
        record = db.get_retarget_mapping(settings, asset["id"])
        if record:
            response["record"] = {
                key: record.get(key) for key in (
                    "asset_id", "asset_version", "content_sha256", "content_bytes", "template_id",
                    "rule_version", "correction_version", "source_joint_count",
                    "source_joint_names_sha256", "mapped_count", "total_roles", "status",
                    "report_sha256", "revision", "created_at", "updated_at",
                )
            }
        else:
            response["record"] = None
        if not glb_path.is_file():
            response.update({"status": "blocked", "mapping_state": "blocked",
                             "message": "源版本 GLB 文件缺失",
                             "analysis": None, "gate": {"ok": False, "code": "missing_source", "message": "源版本 GLB 文件缺失"},
                             "preview_precondition": {"ok": False, "code": "missing_source"}})
            return response
        try:
            report = skeleton_retarget.analyze_skeleton_mapping(
                glb_path, templates, template_id=skeleton_retarget.TARGET_HUMANOID_TEMPLATE,
            )
        except ValueError as exc:
            response.update({"status": "blocked", "mapping_state": "blocked",
                             "message": f"源 GLB 无法分析骨架映射: {exc}",
                             "analysis": None,
                             "gate": {"ok": False, "code": "retarget_source_not_skinned", "message": str(exc)},
                             "preview_precondition": {"ok": False, "code": "retarget_source_not_skinned", "message": str(exc)}})
            return response
        gate = skeleton_retarget.mapping_record_state(
            record,
            asset_version=resolved,
            actual_sha256=str((report.get("source") or {}).get("glb_sha256") or ""),
            actual_bytes=int((report.get("source") or {}).get("bytes") or 0),
            joint_names=list((report.get("source") or {}).get("joint_names") or []),
            template_id=skeleton_retarget.TARGET_HUMANOID_TEMPLATE,
        )
        response["analysis"] = skeleton_retarget.summarize_retarget_report(report)
        response["gate"] = gate
        response["status"] = report.get("status")
        if report.get("status") != "mapped":
            response["mapping_state"] = "blocked"
            response["message"] = "；".join(str(item.get("message") or "") for item in (report.get("blockers") or [])[:3])
        elif not gate.get("ok"):
            response["mapping_state"] = gate.get("state") or "stale"
            response["message"] = gate.get("message") or ""
        else:
            response["mapping_state"] = "current"
            response["message"] = ""
        precondition = batch.retarget_preview_precondition(
            settings, asset["id"], {"source_version": resolved},
            version_name=resolved, check_tools=False,
        )
        response["preview_precondition"] = {
            "ok": bool(precondition.get("ok")),
            "code": precondition.get("code"),
            "message": precondition.get("message") or "",
            "recovery": precondition.get("recovery"),
            "details": precondition.get("details"),
        }
        detail = db.get_asset(settings, asset["id"]) or asset
        previews: list[dict[str, Any]] = []
        for row in detail.get("versions") or []:
            if row.get("operation") != "retarget_preview":
                continue
            manifest = _read_json_file(row.get("manifest_path")) or {}
            retarget = manifest.get("retarget") if isinstance(manifest, dict) else {}
            retarget = retarget if isinstance(retarget, dict) else {}
            previews.append({
                "version": row.get("version"),
                "state": row.get("state"),
                "parent_version": row.get("parent_version"),
                "created_at": row.get("created_at"),
                "glb_url": f"/api/assets/{asset['id']}/versions/{row.get('version')}/file",
                "preview_actions": retarget.get("preview_actions") or [],
                "original_actions": retarget.get("original_actions") or [],
                "correction": retarget.get("correction"),
                "correction_applied": retarget.get("correction_applied"),
                "godot_geometry": retarget.get("godot_geometry"),
                "validation": retarget.get("validation"),
                "godot_deformation": retarget.get("godot_deformation"),
                "mapping_sha256": retarget.get("mapping_sha256"),
                "state_label": "预览候选（未发布）" if row.get("state") == "candidate" else str(row.get("state")),
            })
        response["preview_versions"] = previews
        response["candidate_version"] = previews[-1]["version"] if previews else None
        return response

    @api.get("/assets/{asset_id}/retarget")
    def asset_retarget_status(asset_id: str, version: str | None = None):
        asset = db.get_asset(settings, asset_id)
        if not asset:
            raise HTTPException(status_code=404, detail="资产不存在")
        resolved = version or str(asset.get("latest_version") or "")
        row = db.get_version(settings, asset_id, resolved) if resolved else None
        if not row:
            raise HTTPException(status_code=404, detail="版本不存在")
        return _retarget_public(asset, row)

    @api.put("/assets/{asset_id}/retarget/mapping")
    def save_retarget_mapping(asset_id: str, body: RetargetMappingBody):
        from . import skeleton_retarget

        asset = db.get_asset(settings, asset_id)
        if not asset:
            raise HTTPException(status_code=404, detail="资产不存在")
        resolved = str(body.version or asset.get("latest_version") or "")
        row = db.get_version(settings, asset_id, resolved) if resolved else None
        if not row:
            raise HTTPException(status_code=404, detail="版本不存在")
        template_id = str(body.template_id or skeleton_retarget.TARGET_HUMANOID_TEMPLATE)
        if template_id != skeleton_retarget.TARGET_HUMANOID_TEMPLATE:
            raise HTTPException(status_code=400, detail={"code": "retarget_template_unsupported", "message": f"不支持的骨架模板: {template_id}"})
        glb_path = Path(str(row.get("glb_path") or ""))
        if not glb_path.is_file():
            raise HTTPException(status_code=409, detail={"code": "retarget_source_missing", "message": "源版本 GLB 文件缺失"})
        templates = load_templates(settings.templates_path)
        try:
            report = skeleton_retarget.analyze_skeleton_mapping(glb_path, templates, template_id=template_id)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail={"code": "retarget_source_not_skinned", "message": f"源 GLB 无法分析骨架映射: {exc}"}) from exc
        existing = db.get_retarget_mapping(settings, asset_id)
        current_revision = int(existing["revision"]) if existing else 0
        requested = body.revision if body.revision is not None else (0 if existing is None else None)
        if requested is None:
            raise HTTPException(status_code=409, detail={
                "code": "retarget_mapping_revision_required",
                "message": f"已存在骨架映射记录（revision={current_revision}），更新必须携带当前 revision",
                "current_revision": current_revision,
            })
        if int(requested) != current_revision:
            raise HTTPException(status_code=409, detail={
                "code": "retarget_mapping_revision_conflict",
                "message": f"骨架映射版本已变化: expected={requested}, current={current_revision}",
                "current_revision": current_revision,
            })
        if report.get("status") != "mapped":
            return {
                "ok": False,
                "status": "blocked",
                "mapping_state": "blocked",
                "version": resolved,
                "revision": current_revision,
                "record": existing,
                "analysis": skeleton_retarget.summarize_retarget_report(report),
                "message": "；".join(str(item.get("message") or "") for item in (report.get("blockers") or [])[:3]),
            }
        source = report.get("source") or {}
        try:
            record = db.upsert_retarget_mapping(
                settings,
                asset_id=asset_id,
                asset_version=resolved,
                content_sha256=str(source.get("glb_sha256") or ""),
                content_bytes=int(source.get("bytes") or 0),
                template_id=template_id,
                rule_version=skeleton_retarget.RETARGET_RULE_VERSION,
                correction_version=skeleton_retarget.RETARGET_CORRECTION_VERSION,
                source_joint_count=int(source.get("joint_count") or 0),
                source_joint_names_sha256=str(source.get("joint_names_sha256") or ""),
                mapped_count=int(report.get("mapped_count") or 0),
                total_roles=int(report.get("total_roles") or 0),
                status="mapped",
                report_sha256=str(report.get("mapping_sha256") or ""),
                report=report,
                expected_revision=current_revision,
            )
        except db.StaleRevisionError as exc:
            raise HTTPException(status_code=409, detail={"code": "retarget_mapping_revision_conflict", "message": str(exc)}) from exc
        return {"ok": True, "status": "mapped", "mapping_state": "current", "version": resolved, "record": record, **_retarget_public(asset, row)}

    @api.get("/assets/{asset_id}/governance")
    def asset_governance_detail(asset_id: str, version_name: str | None = None):
        try:
            return asset_governance.asset_status(settings, asset_id, version_name=version_name)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="资产不存在") from exc

    @api.put("/assets/{asset_id}/governance")
    def register_asset_governance(asset_id: str, body: AssetGovernanceRegistrationBody):
        try:
            registration = asset_governance.register_asset(settings, asset_id, body.model_dump())
            governance = asset_governance.asset_status(settings, asset_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="资产不存在") from exc
        except asset_governance.GovernanceError as exc:
            raise HTTPException(status_code=409, detail={"code": exc.code, "message": str(exc)}) from exc
        return {"registration": registration, "governance": governance}

    @api.delete("/assets/{asset_id}/governance")
    def unregister_asset_governance(asset_id: str):
        try:
            deleted = asset_governance.unregister_asset(settings, asset_id)
            governance = asset_governance.asset_status(settings, asset_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="资产不存在") from exc
        return {"deleted": deleted, "governance": governance}

    @api.delete("/assets/{asset_id}/governance/tags")
    def remove_asset_coverage_tags(asset_id: str):
        try:
            tags = asset_governance.remove_coverage_tags(settings, asset_id)
            governance = asset_governance.asset_status(settings, asset_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="资产不存在") from exc
        return {"tags": tags, "governance": governance}

    def _binding_diagnoses_payload(asset_id: str, version_name: str) -> dict[str, Any]:
        version = db.get_version(settings, asset_id, version_name) if version_name else None
        glb_path = Path(str(version["glb_path"])) if version and version.get("glb_path") else None
        records = db.list_binding_diagnoses(
            settings, asset_id=asset_id, asset_version=version_name or None,
        )
        described = [
            asset_governance.describe_binding_diagnosis(
                settings, record, asset_id=asset_id, asset_version=version_name or str(record.get("asset_version") or ""),
                glb_path=glb_path,
            )
            for record in records
        ]
        current = asset_governance.binding_diagnosis_status(
            settings, asset_id=asset_id, asset_version=version_name, glb_path=glb_path,
        )
        return {
            "asset_id": asset_id,
            "version": version_name,
            "latest": current,
            "diagnoses": described,
        }

    @api.get("/assets/{asset_id}/governance/diagnoses")
    def asset_governance_diagnoses(asset_id: str, version_name: str | None = None):
        asset = db.get_asset(settings, asset_id)
        if not asset:
            raise HTTPException(status_code=404, detail="资产不存在")
        resolved = str(version_name or asset.get("latest_version") or "")
        return _binding_diagnoses_payload(asset_id, resolved)

    @api.post("/assets/{asset_id}/governance/diagnose")
    def create_binding_diagnosis(asset_id: str, body: GovernanceDiagnosisBody | None = None):
        asset = db.get_asset(settings, asset_id)
        if not asset:
            raise HTTPException(status_code=404, detail="资产不存在")
        version_name = str((body.version_name if body else None) or asset.get("latest_version") or "")
        version = db.get_version(settings, asset_id, version_name) if version_name else None
        if version is None:
            source = db.source_version(settings, asset_id)
            if source:
                version = source
                version_name = str(source.get("version") or version_name)
        if not version or not version.get("glb_path") or not Path(str(version["glb_path"])).is_file():
            raise HTTPException(
                status_code=409,
                detail={"code": "binding_diagnosis_source_missing", "message": "资产没有可诊断的 GLB 源版本"},
            )
        glb_path = Path(str(version["glb_path"]))
        actual_sha = sha256_file(glb_path)
        actual_bytes = int(glb_path.stat().st_size)
        current = asset_governance.binding_diagnosis_status(
            settings, asset_id=asset_id, asset_version=version_name, glb_path=glb_path,
        )
        force = bool(body.force) if body is not None else False
        payload = _binding_diagnoses_payload(asset_id, version_name)
        if current.get("valid") and not force:
            return {"job": None, "reused_active_job": False, "reused_existing_diagnosis": True, **payload}
        for existing in db.list_jobs(settings, asset_id=asset_id):
            if existing.get("type") != asset_governance.BINDING_DIAGNOSIS_JOB_TYPE:
                continue
            if existing.get("state") not in {"queued", "running"}:
                continue
            existing_params = existing.get("params") if isinstance(existing.get("params"), dict) else {}
            if str(existing_params.get("asset_version") or existing_params.get("source_version") or "") == version_name:
                return {
                    "job": _job_public(settings, existing, detail=True),
                    "reused_active_job": True,
                    "reused_existing_diagnosis": False,
                    **payload,
                }
        try:
            require_verified_blender_runtime(settings)
        except RuntimeError as exc:
            raise HTTPException(
                status_code=409,
                detail={"code": "blender_runtime_unavailable", "message": str(exc)},
            ) from exc
        job = db.create_job(
            settings,
            asset_id=asset_id,
            type=asset_governance.BINDING_DIAGNOSIS_JOB_TYPE,
            params={
                "source_version": version_name,
                "asset_version": version_name,
                "expected_sha256": actual_sha,
                "expected_bytes": actual_bytes,
                "template_id": "standard_humanoid_18",
            },
        )
        return {
            "job": _job_public(settings, job, detail=True),
            "reused_active_job": False,
            "reused_existing_diagnosis": False,
            **payload,
        }

    @api.post("/assets/{asset_id}/rig-calibration")
    def prepare_rig_calibration(asset_id: str, body: RigCalibrationCreateBody | None = None):
        asset = db.get_asset(settings, asset_id)
        if not asset:
            raise HTTPException(status_code=404, detail="资产不存在")
        if str(asset.get("kind") or "").lower() in {"building", "static", "environment"}:
            raise HTTPException(
                status_code=409,
                detail={"code": "static_asset_no_rig_calibration", "message": "静态建筑/环境资产无需绑前校准"},
            )
        requested = str((body.version_name if body else None) or asset.get("latest_version") or "")
        version = db.get_version(settings, asset_id, requested) if requested else None
        if version is None:
            version = db.source_version(settings, asset_id)
            requested = str((version or {}).get("version") or requested)
        if not version or not version.get("glb_path") or not Path(str(version["glb_path"])).is_file():
            raise HTTPException(
                status_code=409,
                detail={"code": "rig_calibration_source_missing", "message": "当前资产版本没有可校准的 GLB 文件"},
            )
        try:
            draft = rig_calibration.prepare_draft(
                settings,
                asset=asset,
                version=version,
                version_name=requested,
                template_id=str(body.template_id if body else "standard_humanoid_18"),
                auto_ground=bool(body.auto_ground) if body else True,
                target_height=body.target_height if body else None,
                facing=str(body.facing if body else "front"),
            )
        except (RuntimeError, ValueError) as exc:
            raise HTTPException(
                status_code=409,
                detail={"code": "rig_calibration_preview_failed", "message": str(exc)},
            ) from exc
        return draft

    @api.get("/assets/{asset_id}/rig-calibration")
    def list_rig_calibration(asset_id: str, version_name: str | None = None):
        if not db.get_asset(settings, asset_id):
            raise HTTPException(status_code=404, detail="资产不存在")
        drafts = db.list_rig_calibration_drafts(settings, asset_id=asset_id, asset_version=version_name)
        return {"asset_id": asset_id, "drafts": [rig_calibration.draft_public(item) for item in drafts]}

    @api.get("/assets/{asset_id}/rig-calibration/{draft_id}")
    def get_rig_calibration(asset_id: str, draft_id: str):
        draft = db.get_rig_calibration_draft(settings, draft_id)
        if not draft or str(draft.get("asset_id") or "") != asset_id:
            raise HTTPException(status_code=404, detail="绑前校准草稿不存在")
        return rig_calibration.draft_public(draft)

    @api.put("/assets/{asset_id}/rig-calibration/{draft_id}")
    def update_rig_calibration(asset_id: str, draft_id: str, body: RigCalibrationUpdateBody):
        draft = db.get_rig_calibration_draft(settings, draft_id)
        if not draft or str(draft.get("asset_id") or "") != asset_id:
            raise HTTPException(status_code=404, detail="绑前校准草稿不存在")
        if body.revision is None:
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "rig_calibration_revision_required",
                    "message": "绑前校准草稿更新必须提供 revision，请刷新草稿后再保存",
                },
            )
        try:
            updated = rig_calibration.update_draft(
                settings,
                draft=draft,
                markers=body.markers,
                options=body.options,
                views_reviewed=body.views_reviewed,
                user_confirmed=body.user_confirmed,
                revision=body.revision,
            )
        except ValueError as exc:
            message = str(exc)
            code = (
                "rig_calibration_revision_conflict"
                if "revision" in message.lower() or "已被更新" in message
                else "rig_calibration_update_rejected"
            )
            raise HTTPException(
                status_code=409,
                detail={"code": code, "message": message},
            ) from exc
        return updated

    @api.delete("/assets/{asset_id}/rig-calibration/{draft_id}")
    def cancel_rig_calibration(asset_id: str, draft_id: str):
        draft = db.get_rig_calibration_draft(settings, draft_id)
        if not draft or str(draft.get("asset_id") or "") != asset_id:
            raise HTTPException(status_code=404, detail="绑前校准草稿不存在")
        return rig_calibration.cancel_draft(settings, draft)

    @api.get("/governance/ledger")
    def governance_ledger():
        return asset_governance.evaluate_ledger(settings)

    @api.get("/governance/summary")
    def governance_summary():
        report = asset_governance.evaluate_ledger(settings)
        return {
            "ok": report.get("ok"),
            "delivery_ready": report.get("delivery_ready"),
            "summary": report.get("summary"),
            "blockers": report.get("blockers"),
            "blocker_details": report.get("blocker_details"),
            "coverage_matrix": report.get("coverage_matrix"),
            "diagnostic_policy_by_category": report.get("diagnostic_policy_by_category"),
            "binding_diagnosis_rule_version": report.get("binding_diagnosis_rule_version"),
        }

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
        tag_list = [item.strip() for item in (tags or "").split(",") if item.strip()]
        temp_dir = settings.workspace_root / "tmp"
        temp_dir.mkdir(parents=True, exist_ok=True)
        temp_path = temp_dir / f"{db.new_id('upload')}.glb"
        try:
            total_bytes = 0
            with temp_path.open("wb") as handle:
                async for chunk in request.stream():
                    if not chunk:
                        continue
                    total_bytes += len(chunk)
                    if total_bytes > settings.max_upload_bytes:
                        raise ImportRejected("GLB 超过大小上限")
                    handle.write(chunk)
            if total_bytes <= 0:
                raise ImportRejected("上传内容为空")
            result = await asyncio.to_thread(
                import_glb_path, settings, temp_path,
                filename=filename, name=name, kind=kind,
                civilization=civilization, unit_type=unit_type, tags=tag_list,
            )
        except ImportRejected as exc:
            status = 413 if "上限" in str(exc) else 400
            body: dict[str, Any] = {"detail": str(exc)}
            if exc.report:
                body["inspection"] = compact_inspection(exc.report)
            return JSONResponse(status_code=status, content=body)
        finally:
            temp_path.unlink(missing_ok=True)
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

    @api.post("/assets/{asset_id}/versions/{version}/confirm")
    def confirm_bone_edit_version(asset_id: str, version: str, body: VersionPromotionBody | None = None):
        try:
            result = confirm_bone_edit_candidate(
                settings,
                asset_id,
                version,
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

    def check_derivation(asset_id: str, operation: str, params: dict[str, Any]) -> None:
        asset = db.get_asset(settings, asset_id)
        if not asset:
            raise HTTPException(404, "资产不存在")
        if not params.get("source_version"):
            params["source_version"] = batch.resolve_source_version_name(settings, asset, operation, params)
        result = batch.operation_precondition(
            settings,
            asset_id,
            operation,
            params,
            version_name=str(params.get("source_version") or ""),
        )
        if not result.get("ok"):
            _raise_precondition(result)

    @api.post("/assets/{asset_id}/assembly/apply")
    def apply_assembly(asset_id: str, body: AssemblyBody):
        asset = db.get_asset(settings, asset_id)
        if not asset:
            raise HTTPException(status_code=404, detail="资产不存在")
        params: dict[str, Any] = {"items": body.items}
        if asset.get("latest_version"):
            params["source_version"] = asset["latest_version"]
        check_derivation(asset_id, "equip", params)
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
            snapshot = batch.get_snapshot(settings, snapshot_id)
            if batch.snapshot_needs_recompute(settings, snapshot):
                snapshot = batch.recompute_snapshot(settings, snapshot_id)
            return snapshot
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
        try:
            effective_profile = resolve_render_action_profile(
                settings, action, static=static, requested_loop=body.loop,
            )
        except ValueError as exc:
            message = str(exc)
            status_code = 409 if "缺少循环语义" in message else 400
            code = "unknown_action_loop_required" if status_code == 409 else "action_loop_conflict"
            raise HTTPException(status_code=status_code, detail={"code": code, "message": message}) from exc
        if static:
            directions = ["S"]
            fps = 1
            loop = bool(effective_profile.get("loop", False))
            frame_count = 1
            duration = float(effective_profile.get("duration_seconds") or 0.0)
        else:
            fps = int(body.fps if body.fps is not None else (effective_profile.get("fps") or 12))
            loop = bool(effective_profile["loop"])
            directions = [str(d).upper() for d in (body.directions or directions_all)]
            invalid_dirs = [d for d in directions if d not in directions_all]
            if invalid_dirs:
                raise HTTPException(status_code=400, detail=f"非法方向: {invalid_dirs}")
            duration = 0.0
            for item in (inspection.get("animations") or {}).get("items") or []:
                if item.get("name") == action:
                    duration = float(item.get("duration_seconds") or 0.0)
                    break
            if duration <= 0:
                duration = float(effective_profile.get("duration_seconds") or 1.0) or 1.0
            if body.frame_count is not None:
                frame_count = int(body.frame_count)
            elif loop:
                frame_count = max(2, int(round(duration * fps)))
            else:
                frame_count = max(2, int(round(duration * fps)) + 1)
        job_params = {
            "source_version": version["version"], "action": action, "static": static,
            "fps": fps, "frame_size": body.frame_size, "supersample": body.supersample,
            "loop": loop, "loop_source": str(effective_profile.get("loop_source") or ""),
            "duration_seconds": duration, "frame_count": frame_count, "directions": directions,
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

    @api.get("/renders/{render_id}/dual-export")
    def render_dual_export(render_id: str):
        record = db.get_render_export(settings, render_id)
        if not record:
            raise HTTPException(status_code=404, detail="渲染记录不存在")
        manifest_raw = str(record.get("manifest_path") or "")
        if not manifest_raw:
            raise HTTPException(status_code=409, detail={"code": "dual_export_unavailable", "message": "渲染 manifest 尚未生成"})
        from .render_events import render_edit_lock
        lock_dir = Path(manifest_raw).resolve().parent
        with render_edit_lock(lock_dir):
            fresh = db.get_render_export(settings, render_id) or record
            return _validate_render_dual_package(settings, fresh)

    @api.get("/renders/{render_id}/file")
    def render_file(render_id: str, kind: str = "atlas", direction: str | None = None, frame: int | None = None, action: str | None = None, sound_id: str | None = None):
        from . import rendering

        record = db.get_render_export(settings, render_id)
        if not record:
            raise HTTPException(status_code=404, detail="渲染记录不存在")
        from .render_events import render_edit_lock

        manifest_raw = record.get("manifest_path")
        lock_dir = Path(str(manifest_raw)).resolve().parent if manifest_raw else Path(str(record.get("atlas_path") or settings.workspace_root)).resolve().parent
        with render_edit_lock(lock_dir):
            record = db.get_render_export(settings, render_id)
            if not record:
                raise HTTPException(status_code=404, detail="渲染记录不存在")
            manifest_path = record.get("manifest_path")
            if not manifest_path:
                raise HTTPException(status_code=404, detail="渲染 manifest 不存在")
            manifest = _read_json_file(manifest_path)
            if not isinstance(manifest, dict):
                raise HTTPException(status_code=409, detail="渲染 manifest 非法")
            manifest_action = str(manifest.get("action") or "")
            if str(manifest.get("asset_id") or "") != str(record.get("asset_id") or "") or str(manifest.get("source_version") or "") != str(record.get("source_version") or ""):
                raise HTTPException(status_code=409, detail="渲染 manifest 身份与记录不一致")
            if str(record.get("action") or "") != manifest_action:
                raise HTTPException(status_code=409, detail="渲染记录的 action 与 manifest 不一致")
            if action is not None and str(action) != manifest_action:
                raise HTTPException(status_code=400, detail="action 与渲染 manifest 不一致")
            if kind in {"manifest", "glb", "events", "sound"}:
                if str(manifest.get("artifact_contract_version") or "") != rendering.DUAL_EXPORT_CONTRACT_VERSION:
                    raise HTTPException(status_code=409, detail={"code": "dual_export_unavailable", "message": "该渲染不是同版本双产物包"})
                validation = _validate_render_dual_package(settings, record)
                if not validation.get("ok"):
                    raise HTTPException(
                        status_code=409,
                        detail={"code": "dual_export_invalid", "message": "；".join(str(x) for x in (validation.get("errors") or ["双产物校验失败"]))[:1200], "details": validation},
                    )
                if kind == "manifest":
                    return Response(content=Path(manifest_path).read_bytes(), media_type="application/json")
            artifact: Any
            media_type = "image/png"
            if kind == "atlas":
                path_str = record.get("atlas_path")
                artifact = manifest.get("atlas")
            elif kind == "mask_atlas":
                path_str = record.get("mask_atlas_path")
                artifact = manifest.get("mask_atlas")
            elif kind == "glb":
                artifact = manifest.get("source_glb")
                if not isinstance(artifact, dict) or not artifact.get("path"):
                    raise HTTPException(status_code=409, detail={"code": "dual_export_invalid", "message": "双产物缺少 GLB 产物条目"})
                path_str = str(Path(manifest_path).parent / str(artifact["path"]))
                media_type = "model/gltf-binary"
            elif kind == "events":
                artifact = {
                    "path": str(manifest.get("events_manifest") or "events.json"),
                    "sha256": manifest.get("events_manifest_sha256"),
                    "bytes": manifest.get("events_manifest_bytes"),
                }
                path_str = str(Path(manifest_path).parent / artifact["path"])
                media_type = "application/json"
            elif kind == "sound":
                if not sound_id:
                    raise HTTPException(status_code=400, detail="sound 文件需要 sound_id")
                artifact = next((item for item in (manifest.get("sounds") or []) if isinstance(item, dict) and str(item.get("id") or "") == str(sound_id)), None)
                if not isinstance(artifact, dict) or not artifact.get("path"):
                    raise HTTPException(status_code=404, detail="打包音效不存在")
                path_str = str(Path(manifest_path).parent / str(artifact["path"]))
                media_type = "audio/wav"
            elif kind in {"frame", "mask_frame"}:
                if not direction or frame is None:
                    raise HTTPException(status_code=400, detail="帧文件需要 direction 与 frame")
                entry = next((x for x in (manifest.get("frames") or {}).get(direction.upper(), []) if int(x.get("frame", -1)) == int(frame)), None)
                if not entry:
                    raise HTTPException(status_code=404, detail="帧不存在")
                artifact = entry.get("beauty") if kind == "frame" else entry.get("mask")
                if not isinstance(artifact, dict) or not artifact.get("path"):
                    raise HTTPException(status_code=409, detail="帧产物元数据缺失")
                rel = artifact["path"]
                path_str = str(Path(manifest_path).parent / rel)
            else:
                raise HTTPException(status_code=400, detail="不支持的渲染文件类型")
            if not path_str:
                raise HTTPException(status_code=404, detail="渲染文件不存在")
            path = _inside_workspace(settings, Path(path_str))
            if not path.is_file():
                raise HTTPException(status_code=404, detail="渲染文件缺失")
            payload = path.read_bytes()
            expected_sha = str((artifact or {}).get("sha256") or "").lower() if isinstance(artifact, dict) else ""
            expected_bytes = artifact.get("bytes") if isinstance(artifact, dict) else None
            if (
                len(expected_sha) != 64
                or not isinstance(expected_bytes, int)
                or isinstance(expected_bytes, bool)
                or len(payload) != expected_bytes
                or hashlib.sha256(payload).hexdigest() != expected_sha
            ):
                raise HTTPException(status_code=409, detail="渲染产物校验失败：SHA-256 或字节数不一致")
        return Response(content=payload, media_type=media_type)

    @api.post("/renders/{render_id}/retry")
    def retry_render(render_id: str):
        record = db.get_render_export(settings, render_id)
        if not record:
            raise HTTPException(status_code=404, detail="渲染记录不存在")
        job_id = record.get("job_id")
        if not job_id:
            raise HTTPException(status_code=409, detail="渲染记录没有任务")
        current_job = db.get_job(settings, str(job_id))
        if current_job:
            gate = batch.retry_precondition(settings, current_job)
            if not gate.get("ok") and str(gate.get("code") or "") == "asset_version_busy":
                _raise_precondition(gate)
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

        # Preflight action/version/ownership before any staging, copy or audit
        # write.  A rejected request must leave every render directory intact.
        initial_manifest_path = Path(str(manifest_path_raw)).resolve()
        with render_edit_lock(initial_manifest_path.parent):
            fresh = db.get_render_export(settings, render_id) or record
            fresh_manifest_path = Path(str(fresh.get("manifest_path") or "")).resolve()
            fresh_manifest = _read_json_file(fresh_manifest_path) if fresh_manifest_path.is_file() else None
            _validate_mask_edit_identity(
                fresh, fresh_manifest, render_id=render_id,
                expected_action=body.action, expected_version=body.source_version,
            )
            needs_materialize = str(fresh_manifest.get("render_id") or "").strip() != render_id
        if needs_materialize:
            record = _materialize_render_alias(
                settings, fresh, render_id=render_id,
                source_manifest_path=fresh_manifest_path,
                expected_action=body.action, expected_version=body.source_version,
            )
            manifest_path = Path(str(record.get("manifest_path") or "")).resolve()
            out_dir = manifest_path.parent
        else:
            record = fresh
            manifest_path = fresh_manifest_path
            out_dir = manifest_path.parent

        staging: Path | None = None
        try:
            with render_edit_lock(out_dir):
                record = db.get_render_export(settings, render_id) or record
                manifest_path = Path(str(record.get("manifest_path") or "")).resolve()
                out_dir = manifest_path.parent
                manifest = _read_json_file(manifest_path) if manifest_path.is_file() else None
                _validate_mask_edit_identity(
                    record, manifest, render_id=render_id,
                    expected_action=body.action, expected_version=body.source_version,
                    require_owner=True,
                )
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
                entry["mask_stats"] = rendering._mask_region_stats(out_img)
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
                if str(manifest.get("artifact_contract_version") or "") == rendering.DUAL_EXPORT_CONTRACT_VERSION:
                    all_mask_stats = [
                        frame_entry.get("mask_stats")
                        for d in directions for frame_entry in (manifest.get("frames") or {}).get(d, [])
                        if isinstance(frame_entry, dict) and isinstance(frame_entry.get("mask_stats"), dict)
                    ]
                    if len(all_mask_stats) == len(directions) * frame_count:
                        manifest["mask_stats"] = {
                            "frames_checked": len(all_mask_stats),
                            "frames_with_forbidden_region": sum(1 for item in all_mask_stats if int(item.get("forbidden_pixels", 0)) > 0),
                            "frames_with_tintable_region": sum(1 for item in all_mask_stats if int(item.get("tintable_pixels", 0)) > 0),
                            "min_forbidden_pixels": min(int(item.get("forbidden_pixels", 0)) for item in all_mask_stats),
                            "min_tintable_pixels": min(int(item.get("tintable_pixels", 0)) for item in all_mask_stats),
                            "forbidden_threshold_luminance": 8,
                            "tintable_threshold_luminance": 32,
                        }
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
                    report_manifest_path=out_dir / manifest_path.name,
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
                        result_json=_render_result_json_with_manifest(record, out_dir / manifest_path.name),
                        error_message=None,
                    )
                except Exception:
                    _restore_render_dir(out_dir, backup)
                    raise
                _finish_render_swap(out_dir, backup)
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
        return {
            "asset_id": asset_id, "version": version, "action": action, "duration_seconds": duration,
            "revision": db.get_timeline_revision(settings, asset_id, version, action),
            "events": events, "source": source, "sounds": _sound_library_public(settings),
        }

    @api.put("/assets/{asset_id}/versions/{version}/timeline")
    def put_timeline(asset_id: str, version: str, body: TimelinePutBody):
        version_row = db.get_version(settings, asset_id, version)
        if not version_row:
            raise HTTPException(status_code=404, detail="版本不存在")
        # A version that owns animation clips may only receive timeline events for its
        # own clips.  Candidate-only clips (e.g. was_retarget_walk on a retarget preview
        # candidate) must never be written into the original published/imported version.
        known_actions: list[str] = []
        manifest = _read_json_file(version_row.get("manifest_path")) or {}
        if isinstance(manifest, dict):
            inspection_payload = manifest.get("inspection") if isinstance(manifest.get("inspection"), dict) else {}
            animations_payload = inspection_payload.get("animations") if isinstance(inspection_payload.get("animations"), dict) else {}
            known_actions = [str(name) for name in (animations_payload.get("names") or [])]
            if not known_actions and isinstance(manifest.get("actions"), list):
                known_actions = [str(name) for name in manifest.get("actions") or []]
        if not known_actions and version_row.get("report_path"):
            report_payload = _read_json_file(version_row.get("report_path"))
            if isinstance(report_payload, dict):
                animations_payload = report_payload.get("animations") if isinstance(report_payload.get("animations"), dict) else {}
                known_actions = [str(name) for name in (animations_payload.get("names") or [])]
        if known_actions and body.action != "static" and body.action not in known_actions:
            raise HTTPException(status_code=409, detail={
                "code": "timeline_action_not_found",
                "message": f"版本 {version} 不包含动作片段 {body.action}，不能写入时间轴事件；候选预览片段只存在于候选版本，不会写入原版本",
                "version": version,
                "action": body.action,
                "known_actions": known_actions,
            })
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
        from .render_events import RenderTimelineError, timeline_edit_lock

        if body.expected_revision is not None and body.revision is not None and body.expected_revision != body.revision:
            raise HTTPException(status_code=400, detail="expected_revision 与 revision 冲突")
        client_expected = body.expected_revision if body.expected_revision is not None else body.revision
        with timeline_edit_lock(settings, asset_id, version, body.action):
            previous = db.list_timeline_events(settings, asset_id, version, body.action)
            current_revision = db.get_timeline_revision(settings, asset_id, version, body.action)
            if client_expected is not None and int(client_expected) != int(current_revision):
                raise HTTPException(
                    status_code=409,
                    detail={
                        "code": "timeline_revision_conflict",
                        "message": f"时间轴版本已变化: expected={client_expected}, current={current_revision}",
                    },
                )
            try:
                saved = db.replace_timeline_events(
                    settings, asset_id=asset_id, version=version, action=body.action,
                    events=normalized, expected_revision=current_revision,
                )
            except db.TimelineRevisionConflict as exc:
                raise HTTPException(
                    status_code=409,
                    detail={"code": "timeline_revision_conflict", "message": str(exc)},
                ) from exc
            new_revision = current_revision + 1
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
                try:
                    db.replace_timeline_events(
                        settings, asset_id=asset_id, version=version, action=body.action,
                        events=previous, expected_revision=new_revision,
                    )
                except db.TimelineRevisionConflict as rollback_exc:
                    # Another writer (or replica) already committed a newer
                    # revision.  Never overwrite that successful write with the
                    # stale ``previous`` snapshot captured at request start.
                    raise HTTPException(
                        status_code=409,
                        detail={
                            "code": "timeline_revision_conflict",
                            "message": f"时间轴同步失败且检测到并发更新，已保留较新的成功写入: {exc}",
                        },
                    ) from rollback_exc
                except Exception as rollback_exc:  # noqa: BLE001
                    raise HTTPException(
                        status_code=500,
                        detail={
                            "code": "timeline_rollback_failed",
                            "message": f"时间轴同步失败且数据库回滚失败: {exc}; rollback={rollback_exc}",
                        },
                    ) from rollback_exc
                if isinstance(exc, RenderTimelineError):
                    raise HTTPException(
                        status_code=exc.status_code,
                        detail={"code": exc.code, "message": str(exc)},
                    ) from exc
                raise HTTPException(status_code=500, detail=f"渲染时间轴同步失败: {exc}") from exc
            final_revision = db.get_timeline_revision(settings, asset_id, version, body.action)
        return {
            "asset_id": asset_id, "version": version, "action": body.action, "duration_seconds": duration,
            "revision": final_revision, "events": saved, "sounds": _sound_library_public(settings),
            "source": "stored", "synced_renders": synced,
        }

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
        params = dict(body.params)
        if body.type != "inspect":
            if not params.get("source_version"):
                if body.type == "retarget_preview":
                    params["source_version"] = str(asset.get("latest_version") or "")
                else:
                    params["source_version"] = batch.resolve_source_version_name(settings, asset, body.type, params)
            if body.type == "bone_edit":
                try:
                    params.update(batch.normalize_bone_edit_params(params))
                except RuntimeError as exc:
                    _raise_precondition(batch._precondition_blocked("invalid_bone_edit", str(exc)))
            if body.type == "weight_edit":
                try:
                    params["strokes"] = batch.normalize_weight_strokes(params.get("strokes"))
                except RuntimeError as exc:
                    _raise_precondition(batch._precondition_blocked("invalid_weight_edit", str(exc)))
            if body.type == "retarget_preview":
                # Specific retarget gate first: blocked skeletons, missing/stale
                # mappings and unsupported actions report their own precise code
                # (still before any job row is created).
                retarget_gate = batch.retarget_preview_precondition(
                    settings, body.asset_id, params,
                    version_name=str(params.get("source_version") or ""),
                )
                if not retarget_gate.get("ok"):
                    _raise_precondition(retarget_gate)
            result = batch.operation_precondition(
                settings,
                body.asset_id,
                body.type,
                params,
                version_name=str(params.get("source_version") or ""),
            )
            if not result.get("ok"):
                _raise_precondition(result)
            details = result.get("details") if isinstance(result.get("details"), dict) else {}
            if body.type in {"action", "actions"} and not params.get("template_id"):
                template_id = str(details.get("action_template_id") or "")
                if template_id:
                    params["template_id"] = template_id
            if body.type == "rig" and not params.get("template_id"):
                template_id = str(details.get("rig_template_id") or "")
                if template_id:
                    params["template_id"] = template_id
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
        current = db.get_job(settings, job_id)
        if not current:
            raise HTTPException(status_code=404, detail="任务不存在")
        retry_gate = batch.retry_precondition(settings, current)
        if not retry_gate.get("ok"):
            _raise_precondition(retry_gate)
        if current.get("type") == "batch_item":
            params = current.get("params") if isinstance(current.get("params"), dict) else {}
            snapshot_id = str(params.get("snapshot_id") or "")
            asset_id = str(params.get("asset_id") or current.get("asset_id") or "")
            try:
                job, _snapshot = batch.retry_row(settings, snapshot_id, asset_id)
            except batch.BatchError as exc:
                _raise_batch(exc)
            return _job_public(settings, job, detail=True)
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
