from __future__ import annotations

import json
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from .config import Settings, ensure_workspace
from .templates import ACTIONS, STANDARD_HUMANOID_18

SCHEMA_VERSION = 1

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS meta (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS assets (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  kind TEXT NOT NULL,
  civilization TEXT,
  unit_type TEXT,
  status TEXT NOT NULL DEFAULT 'imported',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  tags_json TEXT NOT NULL DEFAULT '[]',
  source_filename TEXT,
  latest_version TEXT,
  notes TEXT
);

CREATE TABLE IF NOT EXISTS versions (
  asset_id TEXT NOT NULL,
  version TEXT NOT NULL,
  parent_version TEXT,
  operation TEXT NOT NULL,
  state TEXT NOT NULL,
  source_sha256 TEXT NOT NULL,
  cache_key TEXT,
  glb_path TEXT,
  manifest_path TEXT,
  report_path TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  PRIMARY KEY (asset_id, version),
  FOREIGN KEY (asset_id) REFERENCES assets(id)
);

CREATE TABLE IF NOT EXISTS jobs (
  id TEXT PRIMARY KEY,
  asset_id TEXT,
  type TEXT NOT NULL,
  state TEXT NOT NULL,
  step TEXT,
  progress REAL NOT NULL DEFAULT 0,
  params_json TEXT NOT NULL DEFAULT '{}',
  checkpoint_json TEXT NOT NULL DEFAULT '{}',
  result_json TEXT NOT NULL DEFAULT '{}',
  error_code TEXT,
  error_message TEXT,
  created_at TEXT NOT NULL,
  started_at TEXT,
  finished_at TEXT,
  attempt INTEGER NOT NULL DEFAULT 1,
  parent_job_id TEXT,
  cancel_requested INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS job_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  job_id TEXT NOT NULL,
  seq INTEGER NOT NULL,
  ts TEXT NOT NULL,
  level TEXT NOT NULL,
  event_type TEXT NOT NULL,
  message TEXT NOT NULL,
  data_json TEXT NOT NULL DEFAULT '{}',
  UNIQUE(job_id, seq),
  FOREIGN KEY (job_id) REFERENCES jobs(id)
);

CREATE TABLE IF NOT EXISTS settings (
  key TEXT PRIMARY KEY,
  value_json TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS library_items (
  id TEXT PRIMARY KEY,
  category TEXT NOT NULL,
  name TEXT NOT NULL,
  version TEXT,
  tags_json TEXT NOT NULL DEFAULT '[]',
  metadata_json TEXT NOT NULL DEFAULT '{}',
  path TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_assets_updated ON assets(updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_versions_asset ON versions(asset_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_jobs_state ON jobs(state, created_at);
CREATE INDEX IF NOT EXISTS idx_job_events_job ON job_events(job_id, seq);
CREATE INDEX IF NOT EXISTS idx_library_category ON library_items(category, name);
"""


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def new_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(6)}"


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _row(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    data = dict(row)
    for key in ("tags_json", "params_json", "checkpoint_json", "result_json", "data_json", "metadata_json"):
        if key in data and isinstance(data[key], str) and key.removesuffix("_json") in data:
            pass
    return data


def _decode_json_fields(data: dict[str, Any]) -> dict[str, Any]:
    pairs = {
        "tags_json": "tags",
        "params_json": "params",
        "checkpoint_json": "checkpoint",
        "result_json": "result",
        "data_json": "data",
        "metadata_json": "metadata",
        "value_json": "value",
    }
    for raw_key, key in pairs.items():
        if raw_key in data:
            value = data.pop(raw_key)
            try:
                data[key] = json.loads(value) if isinstance(value, str) else value
            except json.JSONDecodeError:
                data[key] = value
    return data


@contextmanager
def get_conn(settings: Settings) -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(str(settings.db_path), timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=5000")
    try:
        yield conn
    finally:
        conn.close()


def init_db(settings: Settings) -> None:
    ensure_workspace(settings)
    with get_conn(settings) as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript(SCHEMA_SQL)
        conn.execute(
            "INSERT INTO meta(key, value) VALUES('schema_version', ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (str(SCHEMA_VERSION),),
        )
        _seed_library(conn)
        conn.commit()


def _seed_library(conn: sqlite3.Connection) -> None:
    now = utc_now()
    items = [
        (
            "rig:standard_humanoid_18",
            "rig",
            STANDARD_HUMANOID_18["name"],
            STANDARD_HUMANOID_18["version"],
            _json(["humanoid", "标准人形", "18骨"]),
            _json(STANDARD_HUMANOID_18),
            None,
        )
    ]
    for action in ACTIONS:
        items.append(
            (
                f"action:{action['id']}",
                "action",
                action["name"],
                "1.0.0",
                _json([action["id"], "内置"]),
                _json(action),
                None,
            )
        )
    for item_id, category, name, version, tags, metadata, path in items:
        conn.execute(
            """INSERT INTO library_items(id, category, name, version, tags_json, metadata_json, path, created_at, updated_at)
               VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(id) DO UPDATE SET name=excluded.name, version=excluded.version,
                 tags_json=excluded.tags_json, metadata_json=excluded.metadata_json, updated_at=excluded.updated_at""",
            (item_id, category, name, version, tags, metadata, path, now, now),
        )


def recover_interrupted_jobs(settings: Settings) -> int:
    now = utc_now()
    with get_conn(settings) as conn:
        rows = conn.execute("SELECT id, step FROM jobs WHERE state='running'").fetchall()
        for row in rows:
            conn.execute(
                "UPDATE jobs SET state='interrupted', error_code='interrupted', error_message=?, finished_at=? WHERE id=?",
                ("后端重启时任务中断，可从检查点重试", now, row["id"]),
            )
            seq = conn.execute("SELECT COALESCE(MAX(seq), 0) + 1 FROM job_events WHERE job_id=?", (row["id"],)).fetchone()[0]
            conn.execute(
                "INSERT INTO job_events(job_id, seq, ts, level, event_type, message, data_json) VALUES(?, ?, ?, ?, ?, ?, ?)",
                (row["id"], seq, now, "warning", "interrupted", "后端重启，任务标记为可恢复/可重试", _json({"step": row["step"]})),
            )
        conn.commit()
        return len(rows)


def list_assets(settings: Settings, query: str | None = None) -> list[dict[str, Any]]:
    sql = "SELECT * FROM assets"
    args: list[Any] = []
    if query:
        sql += " WHERE name LIKE ? OR id LIKE ? OR kind LIKE ? OR COALESCE(civilization,'') LIKE ?"
        like = f"%{query}%"
        args = [like, like, like, like]
    sql += " ORDER BY updated_at DESC, id ASC"
    with get_conn(settings) as conn:
        rows = conn.execute(sql, args).fetchall()
        result = []
        for row in rows:
            item = _decode_json_fields(dict(row))
            latest = item.get("latest_version")
            if latest:
                v = conn.execute(
                    "SELECT * FROM versions WHERE asset_id=? AND version=?",
                    (item["id"], latest),
                ).fetchone()
                item["latest"] = _decode_json_fields(dict(v)) if v else None
            result.append(item)
        return result


def get_asset(settings: Settings, asset_id: str) -> dict[str, Any] | None:
    with get_conn(settings) as conn:
        row = conn.execute("SELECT * FROM assets WHERE id=?", (asset_id,)).fetchone()
        if row is None:
            return None
        item = _decode_json_fields(dict(row))
        versions = [ _decode_json_fields(dict(v)) for v in conn.execute(
            "SELECT * FROM versions WHERE asset_id=? ORDER BY created_at DESC, version DESC", (asset_id,)
        ).fetchall()]
        item["versions"] = versions
        return item


def create_asset(
    settings: Settings,
    *,
    name: str,
    kind: str,
    civilization: str | None = None,
    unit_type: str | None = None,
    tags: list[str] | None = None,
    source_filename: str | None = None,
    notes: str | None = None,
) -> dict[str, Any]:
    asset_id = new_id("asset")
    now = utc_now()
    with get_conn(settings) as conn:
        conn.execute(
            """INSERT INTO assets(id, name, kind, civilization, unit_type, status, created_at, updated_at,
                 tags_json, source_filename, notes) VALUES(?, ?, ?, ?, ?, 'imported', ?, ?, ?, ?, ?)""",
            (asset_id, name, kind, civilization, unit_type, now, now, _json(tags or []), source_filename, notes),
        )
        conn.commit()
        return get_asset(settings, asset_id) or {}


def next_version(settings: Settings, asset_id: str) -> str:
    with get_conn(settings) as conn:
        rows = conn.execute("SELECT version FROM versions WHERE asset_id=?", (asset_id,)).fetchall()
    n = 0
    for row in rows:
        value = str(row["version"]).lstrip("v")
        if value.isdigit():
            n = max(n, int(value))
    return f"v{n + 1:04d}"


def add_version(
    settings: Settings,
    *,
    asset_id: str,
    version: str,
    operation: str,
    source_sha256: str,
    parent_version: str | None = None,
    state: str = "source",
    cache_key: str | None = None,
    glb_path: str | None = None,
    manifest_path: str | None = None,
    report_path: str | None = None,
) -> dict[str, Any]:
    now = utc_now()
    with get_conn(settings) as conn:
        conn.execute(
            """INSERT INTO versions(asset_id, version, parent_version, operation, state, source_sha256,
                 cache_key, glb_path, manifest_path, report_path, created_at, updated_at)
               VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (asset_id, version, parent_version, operation, state, source_sha256, cache_key, glb_path, manifest_path, report_path, now, now),
        )
        conn.execute("UPDATE assets SET latest_version=?, updated_at=? WHERE id=?", (version, now, asset_id))
        conn.commit()
    return get_version(settings, asset_id, version) or {}


def get_version(settings: Settings, asset_id: str, version: str) -> dict[str, Any] | None:
    with get_conn(settings) as conn:
        row = conn.execute("SELECT * FROM versions WHERE asset_id=? AND version=?", (asset_id, version)).fetchone()
        return _decode_json_fields(dict(row)) if row else None


def update_version(settings: Settings, asset_id: str, version: str, **fields: Any) -> None:
    if not fields:
        return
    allowed = {"parent_version", "operation", "state", "source_sha256", "cache_key", "glb_path", "manifest_path", "report_path"}
    pairs = []
    values = []
    for key, value in fields.items():
        if key not in allowed:
            continue
        pairs.append(f"{key}=?")
        values.append(value)
    if not pairs:
        return
    pairs.append("updated_at=?")
    values.append(utc_now())
    values.extend([asset_id, version])
    with get_conn(settings) as conn:
        conn.execute(f"UPDATE versions SET {', '.join(pairs)} WHERE asset_id=? AND version=?", values)
        conn.commit()


def update_asset(settings: Settings, asset_id: str, **fields: Any) -> None:
    allowed = {"name", "kind", "civilization", "unit_type", "status", "tags_json", "notes", "latest_version", "source_filename"}
    pairs, values = [], []
    for key, value in fields.items():
        if key in allowed:
            pairs.append(f"{key}=?")
            values.append(value)
    if not pairs:
        return
    pairs.append("updated_at=?")
    values.append(utc_now())
    values.append(asset_id)
    with get_conn(settings) as conn:
        conn.execute(f"UPDATE assets SET {', '.join(pairs)} WHERE id=?", values)
        conn.commit()


def create_job(
    settings: Settings,
    *,
    asset_id: str | None,
    type: str,
    params: dict[str, Any] | None = None,
    parent_job_id: str | None = None,
) -> dict[str, Any]:
    job_id = new_id("job")
    now = utc_now()
    with get_conn(settings) as conn:
        conn.execute(
            """INSERT INTO jobs(id, asset_id, type, state, params_json, checkpoint_json, result_json, created_at, parent_job_id)
               VALUES(?, ?, ?, 'queued', ?, '{}', '{}', ?, ?)""",
            (job_id, asset_id, type, _json(params or {}), now, parent_job_id),
        )
        conn.commit()
    return get_job(settings, job_id) or {}


def get_job(settings: Settings, job_id: str) -> dict[str, Any] | None:
    with get_conn(settings) as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        return _decode_json_fields(dict(row)) if row else None


def list_jobs(settings: Settings, state: str | None = None, asset_id: str | None = None) -> list[dict[str, Any]]:
    sql = "SELECT * FROM jobs"
    clauses, args = [], []
    if state:
        clauses.append("state=?")
        args.append(state)
    if asset_id:
        clauses.append("asset_id=?")
        args.append(asset_id)
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY created_at DESC"
    with get_conn(settings) as conn:
        return [_decode_json_fields(dict(r)) for r in conn.execute(sql, args).fetchall()]


def update_job(settings: Settings, job_id: str, **fields: Any) -> None:
    allowed = {"state", "step", "progress", "params_json", "checkpoint_json", "result_json",
               "error_code", "error_message", "started_at", "finished_at", "attempt", "cancel_requested"}
    pairs, values = [], []
    for key, value in fields.items():
        if key in allowed:
            pairs.append(f"{key}=?")
            values.append(value)
    if not pairs:
        return
    values.append(job_id)
    with get_conn(settings) as conn:
        conn.execute(f"UPDATE jobs SET {', '.join(pairs)} WHERE id=?", values)
        conn.commit()


def append_event(
    settings: Settings,
    job_id: str,
    *,
    event_type: str,
    message: str,
    level: str = "info",
    data: dict[str, Any] | None = None,
    progress: float | None = None,
    step: str | None = None,
) -> int:
    now = utc_now()
    payload = dict(data or {})
    if step:
        payload.setdefault("step", step)
    with get_conn(settings) as conn:
        seq = conn.execute("SELECT COALESCE(MAX(seq), 0) + 1 FROM job_events WHERE job_id=?", (job_id,)).fetchone()[0]
        conn.execute(
            "INSERT INTO job_events(job_id, seq, ts, level, event_type, message, data_json) VALUES(?, ?, ?, ?, ?, ?, ?)",
            (job_id, seq, now, level, event_type, message, _json(payload)),
        )
        updates, values = [], []
        if progress is not None:
            updates.append("progress=?")
            values.append(float(progress))
        if step is not None:
            updates.append("step=?")
            values.append(step)
        if updates:
            values.append(job_id)
            conn.execute(f"UPDATE jobs SET {', '.join(updates)} WHERE id=?", values)
        conn.commit()
        return int(seq)


def job_events(settings: Settings, job_id: str, after_seq: int = 0) -> list[dict[str, Any]]:
    with get_conn(settings) as conn:
        rows = conn.execute(
            "SELECT * FROM job_events WHERE job_id=? AND seq>? ORDER BY seq ASC", (job_id, after_seq)
        ).fetchall()
        return [_decode_json_fields(dict(r)) for r in rows]


def create_retry_job(settings: Settings, job_id: str) -> dict[str, Any]:
    """Retry in-place for failed/interrupted jobs to preserve step checkpoints.

    A retry reuses the same job row and checkpoint so completed outputs are not
    regenerated or republished. A separate retry attempt number is retained.
    """
    with get_conn(settings) as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        if row is None:
            raise KeyError("任务不存在")
        state = row["state"]
        if state not in {"failed", "interrupted", "cancelled"}:
            raise ValueError(f"当前状态不可重试: {state}")
        conn.execute(
            "UPDATE jobs SET state='queued', error_code=NULL, error_message=NULL, finished_at=NULL, "
            "cancel_requested=0, attempt=attempt+1 WHERE id=?",
            (job_id,),
        )
        conn.commit()
    append_event(settings, job_id, event_type="retry", message="任务已重新排队，将从最后检查点继续", level="info")
    return get_job(settings, job_id) or {}


def list_library(settings: Settings, category: str | None = None) -> list[dict[str, Any]]:
    sql = "SELECT * FROM library_items"
    args = []
    if category:
        sql += " WHERE category=?"
        args.append(category)
    sql += " ORDER BY category, name"
    with get_conn(settings) as conn:
        return [_decode_json_fields(dict(r)) for r in conn.execute(sql, args).fetchall()]


def get_setting(settings: Settings, key: str, default: Any = None) -> Any:
    with get_conn(settings) as conn:
        row = conn.execute("SELECT value_json FROM settings WHERE key=?", (key,)).fetchone()
        if not row:
            return default
        try:
            return json.loads(row["value_json"])
        except json.JSONDecodeError:
            return default


def set_setting(settings: Settings, key: str, value: Any) -> None:
    now = utc_now()
    with get_conn(settings) as conn:
        conn.execute(
            "INSERT INTO settings(key, value_json, updated_at) VALUES(?, ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json, updated_at=excluded.updated_at",
            (key, _json(value), now),
        )
        conn.commit()


def find_cached_version(settings: Settings, asset_id: str, cache_key: str) -> dict[str, Any] | None:
    with get_conn(settings) as conn:
        row = conn.execute(
            "SELECT * FROM versions WHERE asset_id=? AND cache_key=? AND state='published' ORDER BY created_at DESC LIMIT 1",
            (asset_id, cache_key),
        ).fetchone()
        return _decode_json_fields(dict(row)) if row else None


def source_version(settings: Settings, asset_id: str) -> dict[str, Any] | None:
    with get_conn(settings) as conn:
        row = conn.execute(
            "SELECT * FROM versions WHERE asset_id=? ORDER BY CASE WHEN operation='import' THEN 0 ELSE 1 END, created_at ASC, version ASC LIMIT 1",
            (asset_id,),
        ).fetchone()
        return _decode_json_fields(dict(row)) if row else None


def events_after(settings: Settings, after_id: int = 0, limit: int = 200) -> list[dict[str, Any]]:
    with get_conn(settings) as conn:
        rows = conn.execute(
            "SELECT * FROM job_events WHERE id>? ORDER BY id ASC LIMIT ?", (int(after_id), int(limit))
        ).fetchall()
        return [_decode_json_fields(dict(r)) for r in rows]


def all_settings(settings: Settings) -> dict[str, Any]:
    with get_conn(settings) as conn:
        rows = conn.execute("SELECT key, value_json FROM settings ORDER BY key").fetchall()
    result: dict[str, Any] = {}
    for row in rows:
        try:
            result[row["key"]] = json.loads(row["value_json"])
        except json.JSONDecodeError:
            result[row["key"]] = row["value_json"]
    return result
