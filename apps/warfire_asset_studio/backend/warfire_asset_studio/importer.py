from __future__ import annotations

import hashlib
import json
import os
import shutil
from pathlib import Path
from typing import Any

from . import db
from .config import Settings
from .glb_inspect import inspect_glb, prime_inspection_cache

ALLOWED_IMPORT_KINDS = {"humanoid", "unit", "character", "building", "static", "environment", "mount", "vehicle", "chariot", "equipment"}


class ImportRejected(ValueError):
    def __init__(self, message: str, report: dict[str, Any] | None = None):
        super().__init__(message)
        self.report = report or {}


def _inspection_reason(report: dict[str, Any]) -> str:
    errors = report.get("errors")
    if isinstance(errors, list):
        for error in errors:
            if str(error).strip():
                return str(error).strip()
    checks = report.get("checks")
    if isinstance(checks, list):
        for check in checks:
            if isinstance(check, dict) and check.get("status") == "fail":
                detail = str(check.get("detail") or "").strip()
                label = str(check.get("label") or "GLB 检查").strip()
                return detail or label
    return "检查器未提供失败详情"


def _internal_inspection_report(raw: bytes, exc: Exception) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "ok": False,
        "checks": [{
            "id": "inspection_complete",
            "label": "GLB 检查完成性",
            "status": "fail",
            "detail": f"GLB 检查器异常: {type(exc).__name__}: {exc}",
        }],
        "errors": [f"GLB 检查器异常: {type(exc).__name__}: {exc}"],
        "warnings": [],
        "summary": {},
        "bounds": {},
        "topology": {},
        "normals": {},
        "materials": {},
        "rig": {},
        "animations": {},
    }


def _normalize_import_metadata(filename: str, kind: str) -> tuple[str, str]:
    kind = (kind or "humanoid").strip().lower()
    if kind not in ALLOWED_IMPORT_KINDS:
        raise ImportRejected(f"不支持的资产类别: {kind}")
    safe_name = Path(filename or "upload.glb").name
    if not safe_name.lower().endswith(".glb"):
        raise ImportRejected("仅支持导入 GLB 文件")
    return kind, safe_name


def _finalize_import(
    settings: Settings,
    temp_path: Path,
    *,
    filename: str,
    name: str | None,
    kind: str,
    civilization: str | None,
    unit_type: str | None,
    tags: list[str] | None,
) -> dict[str, Any]:
    """Inspect and commit one already-staged temporary GLB.

    Both the legacy bytes API and the streaming FastAPI upload path converge
    here, so validation, deduplication and atomic source hand-off stay
    identical regardless of how bytes reached the workspace.
    """
    kind, safe_name = _normalize_import_metadata(filename, kind)
    try:
        size = temp_path.stat().st_size
    except OSError as exc:
        raise ImportRejected("上传内容为空") from exc
    if size <= 0:
        temp_path.unlink(missing_ok=True)
        raise ImportRejected("上传内容为空")
    if size > settings.max_upload_bytes:
        temp_path.unlink(missing_ok=True)
        raise ImportRejected("GLB 超过大小上限")
    db.init_db(settings)
    try:
        report = inspect_glb(temp_path)
    except Exception as exc:
        try:
            raw_for_error = temp_path.read_bytes()
        except OSError:
            raw_for_error = b""
        report = _internal_inspection_report(raw_for_error, exc)
    if not isinstance(report, dict):
        try:
            raw_for_error = temp_path.read_bytes()
        except OSError:
            raw_for_error = b""
        report = _internal_inspection_report(raw_for_error, TypeError(f"检查器返回了无效报告类型 {type(report).__name__}"))
    if not report.get("ok"):
        temp_path.unlink(missing_ok=True)
        raise ImportRejected(f"GLB 检查未通过：{_inspection_reason(report)}", report)
    report["filename"] = safe_name
    report["path"] = safe_name
    sha = report.get("sha256")
    if not sha:
        digest = hashlib.sha256()
        with temp_path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        sha = digest.hexdigest()
    with db.get_conn(settings) as conn:
        existing = conn.execute(
            "SELECT a.id FROM assets a JOIN versions v ON v.asset_id=a.id "
            "WHERE v.operation='import' AND v.source_sha256=? AND a.kind=? ORDER BY a.created_at ASC LIMIT 1",
            (sha, kind),
        ).fetchone()
    if existing:
        temp_path.unlink(missing_ok=True)
        asset = db.get_asset(settings, existing["id"]) or {}
        return {"asset": asset, "inspection": report, "deduplicated": True}

    asset_name = (name or Path(safe_name).stem).strip() or Path(safe_name).stem
    asset = db.create_asset(
        settings, name=asset_name, kind=kind, civilization=civilization or None,
        unit_type=unit_type or None, tags=tags or [], source_filename=safe_name,
    )
    source_dir = settings.workspace_root / "assets" / asset["id"] / "source"
    source_dir.mkdir(parents=True, exist_ok=True)
    source_path = source_dir / "source.glb"
    shutil.move(str(temp_path), source_path)
    try:
        os.chmod(source_path, 0o444)
    except OSError:
        pass
    prime_inspection_cache(source_path, report)
    report_path = source_dir / "inspection.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    db.add_version(
        settings, asset_id=asset["id"], version="v0001", operation="import", state="imported",
        source_sha256=sha, glb_path=str(source_path), report_path=str(report_path),
    )
    db.update_asset(settings, asset["id"], status="inspected" if report.get("ok") else "inspection_failed")
    detail = db.get_asset(settings, asset["id"]) or asset
    return {"asset": detail, "inspection": report, "deduplicated": False}


def import_glb_bytes(
    settings: Settings,
    raw: bytes,
    *,
    filename: str,
    name: str | None = None,
    kind: str = "humanoid",
    civilization: str | None = None,
    unit_type: str | None = None,
    tags: list[str] | None = None,
) -> dict[str, Any]:
    kind, _safe_name = _normalize_import_metadata(filename, kind)
    if not raw:
        raise ImportRejected("上传内容为空")
    if len(raw) > settings.max_upload_bytes:
        raise ImportRejected("GLB 超过大小上限")
    db.init_db(settings)
    temp_dir = settings.workspace_root / "tmp"
    temp_dir.mkdir(parents=True, exist_ok=True)
    temp_path = temp_dir / f"{db.new_id('upload')}.glb"
    temp_path.write_bytes(raw)
    return _finalize_import(
        settings, temp_path, filename=filename, name=name, kind=kind,
        civilization=civilization, unit_type=unit_type, tags=tags,
    )


def import_glb_path(
    settings: Settings,
    temp_path: str | Path,
    *,
    filename: str,
    name: str | None = None,
    kind: str = "humanoid",
    civilization: str | None = None,
    unit_type: str | None = None,
    tags: list[str] | None = None,
) -> dict[str, Any]:
    """Import a GLB already streamed into the caller's temporary workspace file."""
    return _finalize_import(
        settings, Path(temp_path), filename=filename, name=name, kind=kind,
        civilization=civilization, unit_type=unit_type, tags=tags,
    )
