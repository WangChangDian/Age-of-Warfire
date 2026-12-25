from __future__ import annotations

import hashlib
import json
import os
import shutil
from pathlib import Path
from typing import Any

from . import db
from .config import Settings
from .glb_inspect import inspect_glb

ALLOWED_IMPORT_KINDS = {"humanoid", "building", "static", "environment", "mount", "vehicle", "chariot", "equipment"}


class ImportRejected(ValueError):
    def __init__(self, message: str, report: dict[str, Any] | None = None):
        super().__init__(message)
        self.report = report or {}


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
    kind = (kind or "humanoid").strip().lower()
    if kind not in ALLOWED_IMPORT_KINDS:
        raise ImportRejected(f"不支持的资产类别: {kind}")
    safe_name = Path(filename or "upload.glb").name
    if not safe_name.lower().endswith(".glb"):
        raise ImportRejected("仅支持导入 GLB 文件")
    if not raw:
        raise ImportRejected("上传内容为空")
    if len(raw) > settings.max_upload_bytes:
        raise ImportRejected("GLB 超过大小上限")
    db.init_db(settings)
    temp_dir = settings.workspace_root / "tmp"
    temp_dir.mkdir(parents=True, exist_ok=True)
    temp_path = temp_dir / f"{db.new_id('upload')}.glb"
    temp_path.write_bytes(raw)
    report = inspect_glb(temp_path)
    if not report.get("ok"):
        temp_path.unlink(missing_ok=True)
        raise ImportRejected("GLB 检查未通过", report)
    report["filename"] = safe_name
    report["path"] = safe_name
    sha = report.get("sha256") or hashlib.sha256(raw).hexdigest()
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
    report_path = source_dir / "inspection.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    db.add_version(
        settings, asset_id=asset["id"], version="v0001", operation="import", state="imported",
        source_sha256=sha, glb_path=str(source_path), report_path=str(report_path),
    )
    db.update_asset(settings, asset["id"], status="inspected" if report.get("ok") else "inspection_failed")
    detail = db.get_asset(settings, asset["id"]) or asset
    return {"asset": detail, "inspection": report, "deduplicated": False}
