from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from .config import Settings, ensure_workspace
from .templates import TemplateBundle, load_template_bundle

SCHEMA_VERSION = 15


class StaleRevisionError(RuntimeError):
    """Raised when an optimistic conditional update loses a revision race."""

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

CREATE TABLE IF NOT EXISTS asset_governance_registrations (
  asset_id TEXT PRIMARY KEY,
  sample_id TEXT NOT NULL,
  category TEXT NOT NULL,
  role TEXT NOT NULL,
  purpose TEXT NOT NULL,
  source_json TEXT NOT NULL DEFAULT '{}',
  authorization_json TEXT NOT NULL DEFAULT '{}',
  diagnostic_policy TEXT NOT NULL DEFAULT 'structural',
  diagnostic_json TEXT NOT NULL DEFAULT '{}',
  asset_version TEXT,
  expected_sha256 TEXT NOT NULL,
  expected_bytes INTEGER NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  FOREIGN KEY(asset_id) REFERENCES assets(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS rig_calibration_drafts (
  id TEXT PRIMARY KEY,
  asset_id TEXT NOT NULL,
  asset_version TEXT NOT NULL,
  source_sha256 TEXT NOT NULL,
  source_bytes INTEGER NOT NULL,
  template_id TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'prepared',
  revision INTEGER NOT NULL DEFAULT 1,
  options_json TEXT NOT NULL DEFAULT '{}',
  auto_markers_json TEXT NOT NULL DEFAULT '{}',
  markers_json TEXT NOT NULL DEFAULT '{}',
  probe_json TEXT NOT NULL DEFAULT '{}',
  assessment_json TEXT NOT NULL DEFAULT '{}',
  report_path TEXT,
  report_sha256 TEXT,
  user_confirmed INTEGER NOT NULL DEFAULT 0,
  views_reviewed_json TEXT NOT NULL DEFAULT '[]',
  confirmed_at TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  FOREIGN KEY(asset_id) REFERENCES assets(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS retarget_mappings (
  asset_id TEXT PRIMARY KEY,
  asset_version TEXT NOT NULL,
  content_sha256 TEXT NOT NULL,
  content_bytes INTEGER NOT NULL,
  template_id TEXT NOT NULL,
  rule_version TEXT NOT NULL,
  correction_version TEXT NOT NULL,
  source_joint_count INTEGER NOT NULL,
  source_joint_names_sha256 TEXT NOT NULL,
  mapped_count INTEGER NOT NULL,
  total_roles INTEGER NOT NULL,
  status TEXT NOT NULL DEFAULT 'mapped',
  report_sha256 TEXT NOT NULL,
  report_json TEXT NOT NULL DEFAULT '{}',
  revision INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  FOREIGN KEY(asset_id) REFERENCES assets(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS asset_binding_diagnoses (
  id TEXT PRIMARY KEY,
  asset_id TEXT NOT NULL,
  asset_version TEXT NOT NULL,
  content_sha256 TEXT NOT NULL,
  bytes INTEGER NOT NULL,
  job_id TEXT NOT NULL,
  report_path TEXT NOT NULL,
  report_sha256 TEXT NOT NULL,
  rule_version TEXT NOT NULL,
  blender_version TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'passed',
  evidence_json TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL,
  FOREIGN KEY(asset_id) REFERENCES assets(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS versions (
  asset_id TEXT NOT NULL,
  version TEXT NOT NULL,
  parent_version TEXT,
  operation TEXT NOT NULL,
  state TEXT NOT NULL,
  source_sha256 TEXT NOT NULL,
  artifact_sha256 TEXT,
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
CREATE INDEX IF NOT EXISTS idx_versions_cache ON versions(asset_id, cache_key, state);
CREATE INDEX IF NOT EXISTS idx_jobs_state ON jobs(state, created_at);
CREATE INDEX IF NOT EXISTS idx_rig_cal_draft_asset ON rig_calibration_drafts(asset_id, asset_version, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_binding_diag_asset_version ON asset_binding_diagnoses(asset_id, asset_version, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_binding_diag_content ON asset_binding_diagnoses(content_sha256, bytes, status);
CREATE INDEX IF NOT EXISTS idx_retarget_mappings_asset ON retarget_mappings(asset_id, asset_version);
CREATE INDEX IF NOT EXISTS idx_job_events_job ON job_events(job_id, seq);
CREATE INDEX IF NOT EXISTS idx_library_category ON library_items(category, name);

CREATE TABLE IF NOT EXISTS batch_snapshots (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  state TEXT NOT NULL DEFAULT 'draft',
  revision INTEGER NOT NULL DEFAULT 1,
  options_json TEXT NOT NULL DEFAULT '{}',
  counts_json TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  parent_snapshot_id TEXT,
  preview_row_id TEXT,
  preview_job_id TEXT,
  preview_fingerprint TEXT
);

CREATE TABLE IF NOT EXISTS batch_rows (
  snapshot_id TEXT NOT NULL,
  asset_id TEXT NOT NULL,
  asset_version TEXT,
  position INTEGER NOT NULL DEFAULT 0,
  selected INTEGER NOT NULL DEFAULT 1,
  overrides_json TEXT NOT NULL DEFAULT '{}',
  state TEXT NOT NULL DEFAULT 'pending',
  reason_code TEXT,
  reason TEXT,
  precheck_json TEXT NOT NULL DEFAULT '{}',
  job_id TEXT,
  result_json TEXT NOT NULL DEFAULT '{}',
  updated_at TEXT NOT NULL,
  PRIMARY KEY(snapshot_id, asset_id),
  FOREIGN KEY(snapshot_id) REFERENCES batch_snapshots(id) ON DELETE CASCADE,
  FOREIGN KEY(asset_id) REFERENCES assets(id)
);

CREATE TABLE IF NOT EXISTS assembly_drafts (
  asset_id TEXT PRIMARY KEY,
  items_json TEXT NOT NULL DEFAULT '[]',
  updated_at TEXT NOT NULL,
  FOREIGN KEY(asset_id) REFERENCES assets(id)
);

CREATE TABLE IF NOT EXISTS assemblies (
  id TEXT PRIMARY KEY,
  asset_id TEXT NOT NULL,
  source_version TEXT,
  version TEXT,
  state TEXT NOT NULL,
  items_json TEXT NOT NULL DEFAULT '[]',
  report_path TEXT,
  glb_path TEXT,
  cache_key TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS asset_actions (
  asset_id TEXT NOT NULL,
  version TEXT NOT NULL,
  action_id TEXT NOT NULL,
  source TEXT NOT NULL,
  metadata_json TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL,
  PRIMARY KEY(asset_id, version, action_id)
);

CREATE INDEX IF NOT EXISTS idx_batch_rows_snapshot ON batch_rows(snapshot_id, position);
CREATE INDEX IF NOT EXISTS idx_assemblies_asset ON assemblies(asset_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_asset_actions_version ON asset_actions(asset_id, version);

CREATE TABLE IF NOT EXISTS render_exports (
  id TEXT PRIMARY KEY,
  asset_id TEXT NOT NULL,
  source_version TEXT NOT NULL,
  action TEXT NOT NULL,
  state TEXT NOT NULL DEFAULT 'queued',
  job_id TEXT,
  fps INTEGER NOT NULL DEFAULT 12,
  frame_size INTEGER NOT NULL DEFAULT 128,
  frame_count INTEGER NOT NULL DEFAULT 12,
  direction_count INTEGER NOT NULL DEFAULT 8,
  loop INTEGER NOT NULL DEFAULT 1,
  cache_key TEXT,
  atlas_path TEXT,
  mask_atlas_path TEXT,
  manifest_path TEXT,
  report_path TEXT,
  result_json TEXT NOT NULL DEFAULT '{}',
  error_message TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS timeline_events (
  id TEXT PRIMARY KEY,
  asset_id TEXT NOT NULL,
  version TEXT NOT NULL,
  action TEXT NOT NULL,
  time_seconds REAL NOT NULL,
  event_type TEXT NOT NULL,
  label TEXT,
  sound_id TEXT,
  target_json TEXT NOT NULL DEFAULT '{}',
  metadata_json TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_renders_asset ON render_exports(asset_id, source_version, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_renders_job ON render_exports(job_id);
CREATE INDEX IF NOT EXISTS idx_renders_cache ON render_exports(asset_id, cache_key, state);
CREATE INDEX IF NOT EXISTS idx_timeline_asset_action ON timeline_events(asset_id, version, action, time_seconds);

CREATE TABLE IF NOT EXISTS timeline_revisions (
  asset_id TEXT NOT NULL,
  version TEXT NOT NULL,
  action TEXT NOT NULL,
  revision INTEGER NOT NULL DEFAULT 0,
  updated_at TEXT NOT NULL,
  PRIMARY KEY (asset_id, version, action)
);

CREATE TABLE IF NOT EXISTS generation_groups (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  target_kind TEXT NOT NULL DEFAULT 'static',
  model_id TEXT NOT NULL DEFAULT 'trellis',
  prompt TEXT NOT NULL DEFAULT '',
  pose_enabled INTEGER NOT NULL DEFAULT 0,
  selected INTEGER NOT NULL DEFAULT 1,
  revision INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS generation_references (
  id TEXT PRIMARY KEY,
  group_id TEXT NOT NULL,
  position INTEGER NOT NULL,
  view_label TEXT,
  rel_path TEXT NOT NULL,
  mime TEXT NOT NULL,
  bytes INTEGER NOT NULL,
  width INTEGER,
  height INTEGER,
  sha256 TEXT NOT NULL,
  source_url TEXT,
  created_at TEXT NOT NULL,
  UNIQUE(group_id, position),
  FOREIGN KEY(group_id) REFERENCES generation_groups(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS generation_batches (
  id TEXT PRIMARY KEY,
  idempotency_key TEXT NOT NULL UNIQUE,
  mode TEXT NOT NULL,
  contract_version INTEGER NOT NULL,
  contract_sha256 TEXT NOT NULL,
  manifest_hash TEXT NOT NULL,
  selected_group_count INTEGER NOT NULL,
  total_images INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS generation_items (
  id TEXT PRIMARY KEY,
  batch_id TEXT NOT NULL,
  group_id TEXT,
  group_name_snapshot TEXT NOT NULL,
  model_id TEXT NOT NULL,
  provider TEXT NOT NULL,
  request_snapshot_json TEXT NOT NULL,
  request_fingerprint TEXT NOT NULL,
  submit_state TEXT NOT NULL DEFAULT 'intent_recorded',
  remote_state TEXT NOT NULL DEFAULT 'none',
  download_state TEXT NOT NULL DEFAULT 'pending',
  quality_state TEXT NOT NULL DEFAULT 'pending',
  dispatch_attempt INTEGER NOT NULL DEFAULT 0 CHECK(dispatch_attempt <= 1),
  dispatched_at TEXT,
  cancel_requested INTEGER NOT NULL DEFAULT 0,
  candidate_rel_path TEXT,
  candidate_sha256 TEXT,
  candidate_bytes INTEGER,
  inspection_report_path TEXT,
  asset_id TEXT,
  version TEXT,
  error_code TEXT,
  safe_error_message TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  finished_at TEXT,
  FOREIGN KEY(batch_id) REFERENCES generation_batches(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS generation_remote_refs (
  item_id TEXT PRIMARY KEY,
  remote_id TEXT,
  status_locator_private TEXT,
  result_locator_private TEXT,
  result_expires_at TEXT,
  updated_at TEXT NOT NULL,
  FOREIGN KEY(item_id) REFERENCES generation_items(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS generation_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  item_id TEXT,
  batch_id TEXT,
  ts TEXT NOT NULL,
  level TEXT NOT NULL DEFAULT 'info',
  event_type TEXT NOT NULL,
  message TEXT NOT NULL,
  data_json TEXT NOT NULL DEFAULT '{}'
);

CREATE INDEX IF NOT EXISTS idx_generation_refs_group ON generation_references(group_id, position);
CREATE INDEX IF NOT EXISTS idx_generation_items_batch ON generation_items(batch_id, created_at);
CREATE INDEX IF NOT EXISTS idx_generation_items_state ON generation_items(submit_state, remote_state, download_state);
CREATE INDEX IF NOT EXISTS idx_generation_events_batch ON generation_events(batch_id, id);

CREATE TABLE IF NOT EXISTS mount_profiles (
  asset_id TEXT PRIMARY KEY,
  mount_type TEXT NOT NULL,
  rig_template_id TEXT NOT NULL,
  root_bone TEXT NOT NULL DEFAULT 'root',
  seats_json TEXT NOT NULL DEFAULT '[]',
  wheels_json TEXT NOT NULL DEFAULT '[]',
  fixture INTEGER NOT NULL DEFAULT 0,
  limitations_json TEXT NOT NULL DEFAULT '[]',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  FOREIGN KEY(asset_id) REFERENCES assets(id)
);

CREATE TABLE IF NOT EXISTS mount_combinations (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  mount_asset_id TEXT NOT NULL,
  mount_version TEXT,
  riders_json TEXT NOT NULL DEFAULT '[]',
  options_json TEXT NOT NULL DEFAULT '{}',
  state TEXT NOT NULL DEFAULT 'draft',
  job_id TEXT,
  preview_glb_path TEXT,
  report_path TEXT,
  error_message TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  FOREIGN KEY(mount_asset_id) REFERENCES assets(id)
);

CREATE INDEX IF NOT EXISTS idx_mount_combinations_updated ON mount_combinations(updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_mount_profiles_type ON mount_profiles(mount_type);

CREATE TABLE IF NOT EXISTS version_audit_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  asset_id TEXT NOT NULL,
  from_version TEXT,
  to_version TEXT NOT NULL,
  action TEXT NOT NULL,
  actor TEXT NOT NULL,
  reason TEXT,
  created_at TEXT NOT NULL,
  FOREIGN KEY (asset_id) REFERENCES assets(id)
);

CREATE INDEX IF NOT EXISTS idx_version_audit_asset ON version_audit_events(asset_id, id);

CREATE TABLE IF NOT EXISTS version_sequences (
  asset_id TEXT PRIMARY KEY,
  last_number INTEGER NOT NULL,
  updated_at TEXT NOT NULL,
  FOREIGN KEY (asset_id) REFERENCES assets(id)
);

CREATE TABLE IF NOT EXISTS version_activation_outbox (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  asset_id TEXT NOT NULL,
  version TEXT NOT NULL,
  pointer_json TEXT NOT NULL,
  previous_pointer_json TEXT,
  previous_latest_version TEXT,
  action TEXT NOT NULL,
  actor TEXT NOT NULL,
  reason TEXT,
  status TEXT NOT NULL,
  audit_event_id INTEGER,
  error_message TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  FOREIGN KEY (asset_id) REFERENCES assets(id)
);

CREATE INDEX IF NOT EXISTS idx_activation_outbox_status
  ON version_activation_outbox(status, asset_id, id);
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
        "overrides_json": "overrides",
        "precheck_json": "precheck",
        "result_json": "result",
        "items_json": "items",
        "options_json": "options",
        "counts_json": "counts",
        "action_ids_json": "action_ids",
        "target_json": "target",
        "seats_json": "seats",
        "wheels_json": "wheels",
        "limitations_json": "limitations",
        "riders_json": "riders",
        "source_json": "source",
        "authorization_json": "authorization",
        "diagnostic_json": "diagnostic",
        "evidence_json": "evidence",
        "auto_markers_json": "auto_markers",
        "markers_json": "markers",
        "probe_json": "probe",
        "assessment_json": "assessment",
        "views_reviewed_json": "views_reviewed",
        "report_json": "report",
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
        columns = {row[1] for row in conn.execute("PRAGMA table_info(batch_snapshots)").fetchall()}
        if "preview_job_id" not in columns:
            conn.execute("ALTER TABLE batch_snapshots ADD COLUMN preview_job_id TEXT")
        if "preview_fingerprint" not in columns:
            conn.execute("ALTER TABLE batch_snapshots ADD COLUMN preview_fingerprint TEXT")
        version_columns = {row[1] for row in conn.execute("PRAGMA table_info(versions)").fetchall()}
        if "artifact_sha256" not in version_columns:
            conn.execute("ALTER TABLE versions ADD COLUMN artifact_sha256 TEXT")
        reference_columns = {row[1] for row in conn.execute("PRAGMA table_info(generation_references)").fetchall()}
        if "source_url" not in reference_columns:
            conn.execute("ALTER TABLE generation_references ADD COLUMN source_url TEXT")
        outbox_columns = {row[1] for row in conn.execute("PRAGMA table_info(version_activation_outbox)").fetchall()}
        if "previous_latest_version" not in outbox_columns:
            conn.execute("ALTER TABLE version_activation_outbox ADD COLUMN previous_latest_version TEXT")
        governance_columns = {
            row[1] for row in conn.execute("PRAGMA table_info(asset_governance_registrations)").fetchall()
        }
        if "diagnostic_json" not in governance_columns:
            conn.execute(
                "ALTER TABLE asset_governance_registrations ADD COLUMN diagnostic_json TEXT NOT NULL DEFAULT '{}'"
            )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_versions_cache ON versions(asset_id, cache_key, state)"
        )
        conn.execute(
            "INSERT INTO meta(key, value) VALUES('schema_version', ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (str(SCHEMA_VERSION),),
        )
        template_bundle = load_template_bundle(settings.templates_path)
        _seed_library(conn, template_bundle)
        conn.execute(
            "INSERT INTO meta(key, value) VALUES('template_sha256', ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (template_bundle.sha256,),
        )
        conn.commit()


def _seed_library(conn: sqlite3.Connection, bundle: TemplateBundle) -> None:
    now = utc_now()
    document = bundle.document
    conn.execute(
        "DELETE FROM library_items WHERE category IN ('rig','action','equipment','socket','mount','sound')"
    )
    items: list[tuple[str, str, str, str | None, list[str], dict[str, Any], str | None]] = []
    for template in document.get("rig_templates", []):
        items.append((
            f"rig:{template['id']}", "rig", str(template["name"]), str(template.get("version", "1.0.0")),
            ["humanoid", "标准人形", f"{len(template.get('bones', []))}骨"], template, None,
        ))
    for action in document.get("actions", []):
        items.append((
            f"action:{action['id']}", "action", str(action["name"]), str(action.get("version", "1.0.0")),
            [action["id"], "内置", "循环" if action.get("loop") else "单次"], action, None,
        ))
    for equipment in document.get("equipment", []):
        items.append((
            f"equipment:{equipment['id']}", "equipment", str(equipment["name"]), str(equipment.get("version", "1.0.0")),
            [equipment["equipment_type"], "可装配", "已校准握持"], equipment, None,
        ))
    for socket in document.get("sockets", []):
        items.append((
            f"socket:{socket['id']}", "socket", str(socket["name"]), str(socket.get("version", "1.0.0")),
            [socket["slot"], *socket.get("allowed_types", [])], socket, None,
        ))
    for mount in document.get("mounts", []):
        items.append((
            f"mount:{mount['id']}", "mount", str(mount["name"]), str(mount.get("version", "0.1.0")),
            [mount.get("mount_type", "mount"), "P5"], mount, None,
        ))
    for sound in document.get("sounds", []):
        items.append((
            f"sound:{sound['id']}", "sound", str(sound["name"]), str(sound.get("version", "0.1.0")),
            [sound.get("event_key", "sound"), "P3"], sound, sound.get("path"),
        ))
    for item_id, category, name, version, tags, metadata, path in items:
        conn.execute(
            """INSERT INTO library_items(id, category, name, version, tags_json, metadata_json, path, created_at, updated_at)
               VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(id) DO UPDATE SET name=excluded.name, version=excluded.version,
                 tags_json=excluded.tags_json, metadata_json=excluded.metadata_json,
                 path=excluded.path, updated_at=excluded.updated_at""",
            (item_id, category, name, version, _json(tags), _json(metadata), path, now, now),
        )


def sync_template_library(settings: Settings) -> TemplateBundle:
    """Re-seed library rows when the validated templates.json bundle changes."""
    bundle = load_template_bundle(settings.templates_path)
    with get_conn(settings) as conn:
        row = conn.execute("SELECT value FROM meta WHERE key='template_sha256'").fetchone()
        if row and str(row["value"]) == bundle.sha256:
            return bundle
        _seed_library(conn, bundle)
        conn.execute(
            "INSERT INTO meta(key, value) VALUES('template_sha256', ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (bundle.sha256,),
        )
        conn.commit()
    return bundle


def recover_interrupted_jobs(settings: Settings) -> int:
    now = utc_now()
    with get_conn(settings) as conn:
        conn.execute("BEGIN IMMEDIATE")
        rows = conn.execute("SELECT * FROM jobs WHERE state='running'").fetchall()
        for raw in rows:
            job = _decode_json_fields(dict(raw))
            job_id = str(job["id"])
            if job.get("cancel_requested"):
                # A running task whose cancel request survived a process crash
                # must close job + derived row atomically instead of leaving a
                # cancelled job paired with a queued/running batch row.
                _apply_cancelled_job_state(conn, job=job, error="后端重启时完成任务取消", now=now)
                event_type, message = "cancelled", "后端重启时原子收口已请求的取消"
            else:
                conn.execute(
                    "UPDATE jobs SET state='interrupted', error_code='interrupted', error_message=?, finished_at=? WHERE id=?",
                    ("后端重启时任务中断，可从检查点重试", now, job_id),
                )
                if job.get("type") == "batch_item":
                    _apply_batch_row_finish(
                        conn,
                        job=job,
                        state="interrupted",
                        result=None,
                        error="后端重启时任务中断，可从检查点重试",
                        now=now,
                    )
                event_type, message = "interrupted", "后端重启，任务标记为可恢复/可重试"
            seq = conn.execute("SELECT COALESCE(MAX(seq), 0) + 1 FROM job_events WHERE job_id=?", (job_id,)).fetchone()[0]
            conn.execute(
                "INSERT INTO job_events(job_id, seq, ts, level, event_type, message, data_json) VALUES(?, ?, ?, ?, ?, ?, ?)",
                (job_id, seq, now, "warning", event_type, message, _json({"step": job.get("step")})),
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


def _next_version_in_conn(conn: sqlite3.Connection, asset_id: str) -> str:
    rows = conn.execute("SELECT version FROM versions WHERE asset_id=?", (asset_id,)).fetchall()
    n = 0
    for row in rows:
        value = str(row["version"]).lstrip("v")
        if value.isdigit():
            n = max(n, int(value))
    return f"v{n + 1:04d}"


def _bump_version_sequence_in_conn(conn: sqlite3.Connection, asset_id: str, version: str, now: str) -> None:
    value = str(version).lstrip("v")
    if not value.isdigit():
        return
    number = int(value)
    current = conn.execute(
        "SELECT last_number FROM version_sequences WHERE asset_id=?", (asset_id,)
    ).fetchone()
    highest = max(number, int(current["last_number"]) if current else 0)
    conn.execute(
        "INSERT INTO version_sequences(asset_id, last_number, updated_at) VALUES(?, ?, ?) "
        "ON CONFLICT(asset_id) DO UPDATE SET last_number=excluded.last_number, updated_at=excluded.updated_at",
        (asset_id, highest, now),
    )


def allocate_version(settings: Settings, asset_id: str) -> str:
    """Allocate a monotonic version id in a durable transaction.

    A later publish failure burns the id instead of reusing a directory name
    that may have been exposed before the crash.
    """
    now = utc_now()
    with get_conn(settings) as conn:
        conn.execute("BEGIN IMMEDIATE")
        rows = conn.execute("SELECT version FROM versions WHERE asset_id=?", (asset_id,)).fetchall()
        highest_version = 0
        for row in rows:
            value = str(row["version"]).lstrip("v")
            if value.isdigit():
                highest_version = max(highest_version, int(value))
        sequence = conn.execute(
            "SELECT last_number FROM version_sequences WHERE asset_id=?", (asset_id,)
        ).fetchone()
        highest_sequence = int(sequence["last_number"]) if sequence else 0
        next_number = max(highest_version, highest_sequence) + 1
        conn.execute(
            "INSERT INTO version_sequences(asset_id, last_number, updated_at) VALUES(?, ?, ?) "
            "ON CONFLICT(asset_id) DO UPDATE SET last_number=excluded.last_number, updated_at=excluded.updated_at",
            (asset_id, next_number, now),
        )
        conn.commit()
    return f"v{next_number:04d}"


def next_version(settings: Settings, asset_id: str) -> str:
    with get_conn(settings) as conn:
        return _next_version_in_conn(conn, asset_id)


def add_version(
    settings: Settings,
    *,
    asset_id: str,
    version: str | None = None,
    operation: str,
    source_sha256: str,
    parent_version: str | None = None,
    state: str = "source",
    cache_key: str | None = None,
    artifact_sha256: str | None = None,
    glb_path: str | None = None,
    manifest_path: str | None = None,
    report_path: str | None = None,
) -> dict[str, Any]:
    """Insert a version row.

    When ``version`` is omitted, allocation and insertion happen in the same
    SQLite write transaction. This is the crash-consistency reservation used by
    the publisher: the row exists as ``publishing`` before files are exposed,
    so a later DB failure can never leave an unreferenced version directory.
    """
    now = utc_now()
    with get_conn(settings) as conn:
        conn.execute("BEGIN IMMEDIATE")
        selected_version = version or _next_version_in_conn(conn, asset_id)
        _bump_version_sequence_in_conn(conn, asset_id, selected_version, now)
        conn.execute(
            """INSERT INTO versions(asset_id, version, parent_version, operation, state, source_sha256,
                 artifact_sha256, cache_key, glb_path, manifest_path, report_path, created_at, updated_at)
               VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (asset_id, selected_version, parent_version, operation, state, source_sha256,
             artifact_sha256 or source_sha256, cache_key, glb_path, manifest_path, report_path, now, now),
        )
        if state not in {"candidate", "publishing", "failed"}:
            conn.execute("UPDATE assets SET latest_version=?, updated_at=? WHERE id=?", (selected_version, now, asset_id))
        conn.commit()
    return get_version(settings, asset_id, selected_version) or {}


def get_version(settings: Settings, asset_id: str, version: str) -> dict[str, Any] | None:
    with get_conn(settings) as conn:
        row = conn.execute("SELECT * FROM versions WHERE asset_id=? AND version=?", (asset_id, version)).fetchone()
        return _decode_json_fields(dict(row)) if row else None


def update_version(settings: Settings, asset_id: str, version: str, **fields: Any) -> None:
    if not fields:
        return
    allowed = {"parent_version", "operation", "state", "source_sha256", "artifact_sha256", "cache_key", "glb_path", "manifest_path", "report_path"}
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


def delete_version_if_state(settings: Settings, asset_id: str, version: str, states: tuple[str, ...]) -> bool:
    """Delete a non-published reservation; never removes immutable history."""
    if not states:
        return False
    placeholders = ",".join("?" for _ in states)
    with get_conn(settings) as conn:
        cur = conn.execute(
            f"DELETE FROM versions WHERE asset_id=? AND version=? AND state IN ({placeholders})",
            (asset_id, version, *states),
        )
        conn.commit()
        return cur.rowcount == 1


def list_versions_by_state(
    settings: Settings,
    *,
    asset_id: str | None = None,
    state: str | None = None,
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    args: list[Any] = []
    if asset_id:
        clauses.append("asset_id=?")
        args.append(asset_id)
    if state:
        clauses.append("state=?")
        args.append(state)
    sql = "SELECT * FROM versions"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY created_at ASC, version ASC"
    with get_conn(settings) as conn:
        return [_decode_json_fields(dict(r)) for r in conn.execute(sql, args).fetchall()]


def find_cache_candidates(
    settings: Settings,
    asset_id: str,
    cache_key: str,
    *,
    states: tuple[str, ...] = ("published", "candidate"),
) -> list[dict[str, Any]]:
    if not cache_key or not states:
        return []
    placeholders = ",".join("?" for _ in states)
    with get_conn(settings) as conn:
        rows = conn.execute(
            f"SELECT * FROM versions WHERE asset_id=? AND cache_key=? AND state IN ({placeholders}) "
            "ORDER BY CASE WHEN state='published' THEN 0 ELSE 1 END, created_at DESC, version DESC",
            (asset_id, cache_key, *states),
        ).fetchall()
        return [_decode_json_fields(dict(row)) for row in rows]


def _append_version_audit_in_conn(
    conn: sqlite3.Connection,
    *,
    asset_id: str,
    from_version: str | None,
    to_version: str,
    action: str,
    actor: str,
    reason: str | None,
    now: str,
) -> int:
    cur = conn.execute(
        "INSERT INTO version_audit_events(asset_id, from_version, to_version, action, actor, reason, created_at) "
        "VALUES(?, ?, ?, ?, ?, ?, ?)",
        (asset_id, from_version, to_version, action, actor or "local-user", reason, now),
    )
    return int(cur.lastrowid)


_UNSET_EXPECTED_LATEST = object()


def activate_version(
    settings: Settings,
    asset_id: str,
    version: str,
    *,
    action: str = "publish",
    actor: str = "local-user",
    reason: str | None = None,
    outbox_id: int | None = None,
    expected_latest_version: str | None | object = _UNSET_EXPECTED_LATEST,
) -> dict[str, Any]:
    """Make an existing version current without changing historical files."""
    now = utc_now()
    with get_conn(settings) as conn:
        conn.execute("BEGIN IMMEDIATE")
        outbox = None
        if outbox_id is not None:
            outbox = conn.execute(
                "SELECT * FROM version_activation_outbox WHERE id=?", (int(outbox_id),)
            ).fetchone()
            if outbox is None:
                raise RuntimeError("版本激活 outbox 不存在")
            if str(outbox["asset_id"]) != str(asset_id) or str(outbox["version"]) != str(version):
                raise RuntimeError("版本激活 outbox 与目标版本不一致")
            if outbox["status"] == "completed":
                audit = None
                if outbox["audit_event_id"] is not None:
                    audit = conn.execute(
                        "SELECT * FROM version_audit_events WHERE id=?", (int(outbox["audit_event_id"]),)
                    ).fetchone()
                return {
                    "asset_id": asset_id,
                    "version": version,
                    "previous_version": audit["from_version"] if audit else None,
                    "action": str(audit["action"]) if audit else action,
                    "actor": str(audit["actor"]) if audit else (actor or "local-user"),
                    "reason": audit["reason"] if audit else reason,
                    "audit_event_id": int(outbox["audit_event_id"]) if outbox["audit_event_id"] is not None else None,
                    "created_at": str(outbox["created_at"]),
                }
            if outbox["status"] == "aborted":
                conn.rollback()
                raise RuntimeError("版本激活 outbox 已中止，禁止激活")
            if outbox["status"] != "pointer_written":
                conn.rollback()
                raise RuntimeError(f"版本激活 outbox 状态不允许激活: {outbox['status']}")
            if expected_latest_version is _UNSET_EXPECTED_LATEST:
                # NULL means a legacy/direct outbox created without a latest
                # snapshot; an explicit empty string records "no latest yet".
                stored_latest = outbox["previous_latest_version"]
                if stored_latest is not None:
                    expected_latest_version = stored_latest
        asset = conn.execute("SELECT latest_version FROM assets WHERE id=?", (asset_id,)).fetchone()
        if asset is None:
            conn.rollback()
            raise KeyError("资产不存在")
        row = conn.execute(
            "SELECT state FROM versions WHERE asset_id=? AND version=?", (asset_id, version)
        ).fetchone()
        if row is None:
            conn.rollback()
            raise KeyError("版本不存在")
        previous = asset["latest_version"]
        if expected_latest_version is not _UNSET_EXPECTED_LATEST:
            expected_value = str(expected_latest_version) if expected_latest_version is not None else ""
            actual_value = str(previous) if previous is not None else ""
            if actual_value != expected_value:
                conn.rollback()
                raise RuntimeError(
                    f"版本激活 CAS 冲突: expected_latest={expected_latest_version!r}, actual_latest={previous!r}"
                )
        conn.execute(
            "UPDATE versions SET state='published', updated_at=? WHERE asset_id=? AND version=?",
            (now, asset_id, version),
        )
        asset_update = conn.execute(
            "UPDATE assets SET latest_version=?, status='ready', updated_at=? "
            "WHERE id=? AND COALESCE(latest_version, '')=?",
            (version, now, asset_id, str(previous) if previous is not None else ""),
        )
        if asset_update.rowcount != 1:
            conn.rollback()
            raise RuntimeError("版本激活 CAS 冲突：资产 latest_version 已变化")
        event_id = _append_version_audit_in_conn(
            conn,
            asset_id=asset_id,
            from_version=previous,
            to_version=version,
            action=action,
            actor=actor,
            reason=reason,
            now=now,
        )
        if outbox is not None:
            outbox_update = conn.execute(
                "UPDATE version_activation_outbox SET status='completed', audit_event_id=?, "
                "error_message=NULL, updated_at=? WHERE id=? AND status='pointer_written'",
                (event_id, now, int(outbox_id)),
            )
            if outbox_update.rowcount != 1:
                conn.rollback()
                raise RuntimeError("版本激活 outbox 状态在提交前发生变化")
        conn.commit()
    return {
        "asset_id": asset_id,
        "version": version,
        "previous_version": previous,
        "action": action,
        "actor": actor or "local-user",
        "reason": reason,
        "audit_event_id": event_id,
        "created_at": now,
    }


def create_activation_outbox(
    settings: Settings,
    *,
    asset_id: str,
    version: str,
    pointer: dict[str, Any],
    previous_pointer: dict[str, Any] | None,
    action: str,
    actor: str,
    reason: str | None,
    previous_latest_version: str | None = None,
) -> dict[str, Any]:
    now = utc_now()
    with get_conn(settings) as conn:
        cur = conn.execute(
            "INSERT INTO version_activation_outbox(asset_id, version, pointer_json, previous_pointer_json, previous_latest_version, "
            "action, actor, reason, status, created_at, updated_at) VALUES(?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)",
            (
                asset_id,
                version,
                _json(pointer),
                _json(previous_pointer) if previous_pointer is not None else None,
                previous_latest_version,
                action,
                actor or "local-user",
                reason,
                now,
                now,
            ),
        )
        outbox_id = int(cur.lastrowid)
        conn.commit()
    return get_activation_outbox(settings, outbox_id) or {}


def get_activation_outbox(settings: Settings, outbox_id: int) -> dict[str, Any] | None:
    with get_conn(settings) as conn:
        row = conn.execute(
            "SELECT * FROM version_activation_outbox WHERE id=?", (int(outbox_id),)
        ).fetchone()
        if not row:
            return None
        data = dict(row)
        data["pointer"] = json.loads(data.pop("pointer_json"))
        raw_previous = data.pop("previous_pointer_json")
        data["previous_pointer"] = json.loads(raw_previous) if raw_previous else None
        return data


def list_activation_outbox(
    settings: Settings,
    *,
    asset_id: str | None = None,
    states: tuple[str, ...] | None = None,
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    args: list[Any] = []
    if asset_id:
        clauses.append("asset_id=?")
        args.append(asset_id)
    if states:
        clauses.append(f"status IN ({','.join('?' for _ in states)})")
        args.extend(states)
    sql = "SELECT * FROM version_activation_outbox"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY id ASC"
    with get_conn(settings) as conn:
        rows = conn.execute(sql, args).fetchall()
    result = []
    for row in rows:
        data = dict(row)
        data["pointer"] = json.loads(data.pop("pointer_json"))
        raw_previous = data.pop("previous_pointer_json")
        data["previous_pointer"] = json.loads(raw_previous) if raw_previous else None
        result.append(data)
    return result


def update_activation_outbox(
    settings: Settings,
    outbox_id: int,
    *,
    status: str,
    error_message: str | None = None,
    audit_event_id: int | None = None,
) -> None:
    now = utc_now()
    with get_conn(settings) as conn:
        conn.execute(
            "UPDATE version_activation_outbox SET status=?, error_message=?, "
            "audit_event_id=COALESCE(?, audit_event_id), updated_at=? WHERE id=?",
            (status, error_message, audit_event_id, now, int(outbox_id)),
        )
        conn.commit()


def list_version_audit_events(settings: Settings, asset_id: str) -> list[dict[str, Any]]:
    with get_conn(settings) as conn:
        rows = conn.execute(
            "SELECT * FROM version_audit_events WHERE asset_id=? ORDER BY id DESC", (asset_id,)
        ).fetchall()
        return [dict(row) for row in rows]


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


def upsert_asset_governance_registration(
    settings: Settings,
    *,
    asset_id: str,
    sample_id: str,
    category: str,
    role: str,
    purpose: str,
    source: dict[str, Any],
    authorization: dict[str, Any],
    diagnostic_policy: str,
    diagnostic: dict[str, Any] | None = None,
    asset_version: str | None,
    expected_sha256: str,
    expected_bytes: int,
) -> dict[str, Any]:
    now = utc_now()
    with get_conn(settings) as conn:
        existing = conn.execute(
            "SELECT created_at FROM asset_governance_registrations WHERE asset_id=?",
            (asset_id,),
        ).fetchone()
        created_at = str(existing["created_at"]) if existing else now
        conn.execute(
            """INSERT INTO asset_governance_registrations(
                   asset_id, sample_id, category, role, purpose, source_json, authorization_json,
                   diagnostic_policy, diagnostic_json, asset_version, expected_sha256, expected_bytes,
                   created_at, updated_at
               ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(asset_id) DO UPDATE SET
                   sample_id=excluded.sample_id, category=excluded.category, role=excluded.role,
                   purpose=excluded.purpose, source_json=excluded.source_json,
                   authorization_json=excluded.authorization_json,
                   diagnostic_policy=excluded.diagnostic_policy,
                   diagnostic_json=excluded.diagnostic_json,
                   asset_version=excluded.asset_version,
                   expected_sha256=excluded.expected_sha256, expected_bytes=excluded.expected_bytes,
                   updated_at=excluded.updated_at""",
            (
                asset_id, sample_id, category, role, purpose, _json(source), _json(authorization),
                diagnostic_policy, _json(diagnostic or {}), asset_version, expected_sha256,
                int(expected_bytes), created_at, now,
            ),
        )
        conn.commit()
    return get_asset_governance_registration(settings, asset_id) or {}


def get_asset_governance_registration(settings: Settings, asset_id: str) -> dict[str, Any] | None:
    with get_conn(settings) as conn:
        row = conn.execute(
            "SELECT * FROM asset_governance_registrations WHERE asset_id=?",
            (asset_id,),
        ).fetchone()
        return _decode_json_fields(dict(row)) if row else None


def list_asset_governance_registrations(settings: Settings) -> list[dict[str, Any]]:
    with get_conn(settings) as conn:
        rows = conn.execute(
            "SELECT * FROM asset_governance_registrations ORDER BY updated_at ASC, asset_id ASC"
        ).fetchall()
        return [_decode_json_fields(dict(row)) for row in rows]


def get_retarget_mapping(settings: Settings, asset_id: str) -> dict[str, Any] | None:
    with get_conn(settings) as conn:
        row = conn.execute(
            "SELECT * FROM retarget_mappings WHERE asset_id=?",
            (asset_id,),
        ).fetchone()
        return _decode_json_fields(dict(row)) if row else None


def list_retarget_mappings(settings: Settings) -> list[dict[str, Any]]:
    with get_conn(settings) as conn:
        rows = conn.execute(
            "SELECT * FROM retarget_mappings ORDER BY updated_at ASC, asset_id ASC"
        ).fetchall()
        return [_decode_json_fields(dict(row)) for row in rows]


def upsert_retarget_mapping(
    settings: Settings,
    *,
    asset_id: str,
    asset_version: str,
    content_sha256: str,
    content_bytes: int,
    template_id: str,
    rule_version: str,
    correction_version: str,
    source_joint_count: int,
    source_joint_names_sha256: str,
    mapped_count: int,
    total_roles: int,
    status: str,
    report_sha256: str,
    report: dict[str, Any],
    expected_revision: int | None = None,
) -> dict[str, Any]:
    """Create or update the versioned retarget mapping with an atomic CAS gate.

    When expected_revision is provided it must equal the stored revision
    (0 for a first write); otherwise StaleRevisionError is raised and nothing
    is modified.  Passing None performs an unconditional write (used when the
    server refreshes a mapping it computed itself in the same transaction).
    """
    now = utc_now()
    with get_conn(settings) as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT revision, created_at FROM retarget_mappings WHERE asset_id=?",
            (asset_id,),
        ).fetchone()
        current_revision = int(row["revision"]) if row else 0
        if expected_revision is not None and int(expected_revision) != current_revision:
            conn.rollback()
            raise StaleRevisionError(
                f"骨架映射版本已变化: expected={expected_revision}, current={current_revision}"
            )
        created_at = str(row["created_at"]) if row else now
        new_revision = current_revision + 1
        conn.execute(
            """INSERT INTO retarget_mappings(
                   asset_id, asset_version, content_sha256, content_bytes, template_id,
                   rule_version, correction_version, source_joint_count, source_joint_names_sha256,
                   mapped_count, total_roles, status, report_sha256, report_json,
                   revision, created_at, updated_at
               ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(asset_id) DO UPDATE SET
                   asset_version=excluded.asset_version, content_sha256=excluded.content_sha256,
                   content_bytes=excluded.content_bytes, template_id=excluded.template_id,
                   rule_version=excluded.rule_version, correction_version=excluded.correction_version,
                   source_joint_count=excluded.source_joint_count,
                   source_joint_names_sha256=excluded.source_joint_names_sha256,
                   mapped_count=excluded.mapped_count, total_roles=excluded.total_roles,
                   status=excluded.status, report_sha256=excluded.report_sha256,
                   report_json=excluded.report_json, revision=excluded.revision,
                   updated_at=excluded.updated_at""",
            (
                asset_id, asset_version, content_sha256, int(content_bytes), template_id,
                rule_version, correction_version, int(source_joint_count), source_joint_names_sha256,
                int(mapped_count), int(total_roles), status, report_sha256, _json(report),
                new_revision, created_at, now,
            ),
        )
        conn.commit()
    return get_retarget_mapping(settings, asset_id) or {}


def delete_retarget_mapping(settings: Settings, asset_id: str) -> bool:
    with get_conn(settings) as conn:
        cur = conn.execute("DELETE FROM retarget_mappings WHERE asset_id=?", (asset_id,))
        conn.commit()
        return bool(cur.rowcount)


def delete_asset_governance_registration(settings: Settings, asset_id: str) -> bool:
    with get_conn(settings) as conn:
        cur = conn.execute(
            "DELETE FROM asset_governance_registrations WHERE asset_id=?",
            (asset_id,),
        )
        conn.commit()
        return bool(cur.rowcount)


def issue_binding_diagnosis(
    settings: Settings,
    *,
    asset_id: str,
    asset_version: str,
    content_sha256: str,
    bytes_: int,
    job_id: str,
    report_path: str,
    report_sha256: str,
    rule_version: str,
    blender_version: str,
    status: str = "passed",
    evidence: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if not asset_id or not asset_version or not content_sha256 or not job_id:
        raise ValueError("绑定诊断记录缺少必要标识")
    if not report_path or not report_sha256 or not rule_version or not blender_version:
        raise ValueError("绑定诊断记录缺少报告或规则版本信息")
    if int(bytes_) <= 0:
        raise ValueError("绑定诊断记录字节数无效")
    if status not in {"passed", "failed"}:
        raise ValueError("绑定诊断状态无效")
    now = utc_now()
    with get_conn(settings) as conn:
        existing = conn.execute(
            "SELECT * FROM asset_binding_diagnoses WHERE job_id=? AND content_sha256=? ORDER BY created_at DESC LIMIT 1",
            (job_id, content_sha256),
        ).fetchone()
        if existing:
            return _decode_json_fields(dict(existing))
        diagnosis_id = new_id("binddiag")
        conn.execute(
            """INSERT INTO asset_binding_diagnoses(
                   id, asset_id, asset_version, content_sha256, bytes, job_id, report_path,
                   report_sha256, rule_version, blender_version, status, evidence_json, created_at
               ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                diagnosis_id, asset_id, asset_version, content_sha256, int(bytes_), job_id,
                report_path, report_sha256, rule_version, blender_version, status,
                _json(evidence or {}), now,
            ),
        )
        conn.commit()
    return get_binding_diagnosis(settings, diagnosis_id) or {}


def get_binding_diagnosis(settings: Settings, diagnosis_id: str) -> dict[str, Any] | None:
    with get_conn(settings) as conn:
        row = conn.execute(
            "SELECT * FROM asset_binding_diagnoses WHERE id=?", (diagnosis_id,)
        ).fetchone()
        return _decode_json_fields(dict(row)) if row else None


def list_binding_diagnoses(
    settings: Settings,
    *,
    asset_id: str | None = None,
    asset_version: str | None = None,
) -> list[dict[str, Any]]:
    sql = "SELECT * FROM asset_binding_diagnoses"
    clauses: list[str] = []
    args: list[Any] = []
    if asset_id:
        clauses.append("asset_id=?")
        args.append(asset_id)
    if asset_version:
        clauses.append("asset_version=?")
        args.append(asset_version)
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY created_at DESC, id DESC"
    with get_conn(settings) as conn:
        return [_decode_json_fields(dict(row)) for row in conn.execute(sql, args).fetchall()]


def get_latest_binding_diagnosis(
    settings: Settings,
    *,
    asset_id: str,
    asset_version: str,
    content_sha256: str | None = None,
    bytes_: int | None = None,
) -> dict[str, Any] | None:
    sql = "SELECT * FROM asset_binding_diagnoses WHERE asset_id=? AND asset_version=?"
    args: list[Any] = [asset_id, asset_version]
    if content_sha256 is not None:
        sql += " AND content_sha256=?"
        args.append(content_sha256)
    if bytes_ is not None:
        sql += " AND bytes=?"
        args.append(int(bytes_))
    sql += " ORDER BY created_at DESC, id DESC LIMIT 1"
    with get_conn(settings) as conn:
        row = conn.execute(sql, args).fetchone()
        return _decode_json_fields(dict(row)) if row else None


def create_rig_calibration_draft(
    settings: Settings,
    *,
    draft_id: str | None = None,
    asset_id: str,
    asset_version: str,
    source_sha256: str,
    source_bytes: int,
    template_id: str,
    options: dict[str, Any],
    auto_markers: dict[str, Any],
    markers: dict[str, Any],
    probe: dict[str, Any],
    assessment: dict[str, Any],
    report_path: str | None = None,
    report_sha256: str | None = None,
) -> dict[str, Any]:
    identifier = draft_id or new_id("cal")
    now = utc_now()
    with get_conn(settings) as conn:
        conn.execute(
            """INSERT INTO rig_calibration_drafts(
                   id, asset_id, asset_version, source_sha256, source_bytes, template_id,
                   status, revision, options_json, auto_markers_json, markers_json,
                   probe_json, assessment_json, report_path, report_sha256,
                   user_confirmed, views_reviewed_json, confirmed_at, created_at, updated_at
               ) VALUES(?, ?, ?, ?, ?, ?, 'prepared', 1, ?, ?, ?, ?, ?, ?, ?, 0, '[]', NULL, ?, ?)""",
            (
                identifier, asset_id, asset_version, source_sha256, int(source_bytes), template_id,
                _json(options), _json(auto_markers), _json(markers), _json(probe), _json(assessment),
                report_path, report_sha256, now, now,
            ),
        )
        conn.commit()
    return get_rig_calibration_draft(settings, identifier) or {}


def get_rig_calibration_draft(settings: Settings, draft_id: str) -> dict[str, Any] | None:
    with get_conn(settings) as conn:
        row = conn.execute(
            "SELECT * FROM rig_calibration_drafts WHERE id=?", (draft_id,)
        ).fetchone()
        return _decode_json_fields(dict(row)) if row else None


def list_rig_calibration_drafts(
    settings: Settings,
    *,
    asset_id: str | None = None,
    asset_version: str | None = None,
    include_cancelled: bool = False,
) -> list[dict[str, Any]]:
    sql = "SELECT * FROM rig_calibration_drafts"
    clauses: list[str] = []
    args: list[Any] = []
    if asset_id:
        clauses.append("asset_id=?")
        args.append(asset_id)
    if asset_version:
        clauses.append("asset_version=?")
        args.append(asset_version)
    if not include_cancelled:
        clauses.append("status!='cancelled'")
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY created_at DESC, id DESC"
    with get_conn(settings) as conn:
        return [_decode_json_fields(dict(row)) for row in conn.execute(sql, args).fetchall()]


def update_rig_calibration_draft(
    settings: Settings,
    draft_id: str,
    *,
    expected_revision: int | None = None,
    **fields: Any,
) -> dict[str, Any]:
    allowed = {
        "status", "revision", "options", "auto_markers", "markers", "probe",
        "assessment", "report_path", "report_sha256", "user_confirmed",
        "views_reviewed", "confirmed_at",
    }
    json_keys = {"options": "options_json", "auto_markers": "auto_markers_json", "markers": "markers_json",
                 "probe": "probe_json", "assessment": "assessment_json", "views_reviewed": "views_reviewed_json"}
    pairs: list[str] = []
    values: list[Any] = []
    for key, value in fields.items():
        if key not in allowed:
            raise KeyError(key)
        if key in json_keys:
            pairs.append(f"{json_keys[key]}=?")
            values.append(_json(value))
        elif key == "user_confirmed":
            pairs.append("user_confirmed=?")
            values.append(1 if value else 0)
        else:
            pairs.append(f"{key}=?")
            values.append(value)
    if not pairs:
        return get_rig_calibration_draft(settings, draft_id) or {}
    pairs.append("updated_at=?")
    values.append(utc_now())
    where = "id=?"
    values.append(draft_id)
    if expected_revision is not None:
        where += " AND revision=?"
        values.append(int(expected_revision))
    with get_conn(settings) as conn:
        cursor = conn.execute(
            f"UPDATE rig_calibration_drafts SET {', '.join(pairs)} WHERE {where}",
            values,
        )
        if cursor.rowcount != 1:
            conn.rollback()
            raise StaleRevisionError("rig calibration draft revision no longer matches")
        conn.commit()
    return get_rig_calibration_draft(settings, draft_id) or {}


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
    sql += " ORDER BY created_at DESC, id DESC"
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
        # Allocate MAX(seq)+1 under the same write lock as the insert. Without
        # BEGIN IMMEDIATE two worker/event threads can read the same sequence
        # and one hits UNIQUE(job_id, seq).
        conn.execute("BEGIN IMMEDIATE")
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


def create_retry_job(
    settings: Settings,
    job_id: str,
    *,
    params: dict[str, Any] | None = None,
    checkpoint: dict[str, Any] | None = None,
) -> dict[str, Any]:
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
        updates = [
            "state='queued'",
            "error_code=NULL",
            "error_message=NULL",
            "finished_at=NULL",
            "cancel_requested=0",
            "attempt=attempt+1",
        ]
        values: list[Any] = []
        if params is not None:
            updates.append("params_json=?")
            values.append(_json(params))
        if checkpoint is not None:
            updates.append("checkpoint_json=?")
            values.append(_json(checkpoint))
        values.append(job_id)
        conn.execute(
            f"UPDATE jobs SET {', '.join(updates)} WHERE id=?",
            values,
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


def _sha256_path(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def find_cached_version(
    settings: Settings,
    asset_id: str,
    cache_key: str,
    *,
    expected_parent_version: str | None = None,
    include_candidate: bool = False,
) -> dict[str, Any] | None:
    """Return a cache row only after on-disk hash/manifest validation.

    The pipeline uses the richer candidate-aware helper in ``pipeline.py``;
    this public DB helper remains safe for callers that only need a published
    cache lookup and must never return a missing or corrupted artifact.
    """
    states = ("published", "candidate") if include_candidate else ("published",)
    for row in find_cache_candidates(settings, asset_id, cache_key, states=states):
        glb_path = Path(str(row.get("glb_path") or ""))
        if not glb_path.is_file():
            continue
        try:
            actual = _sha256_path(glb_path)
        except OSError:
            continue
        recorded = str(row.get("artifact_sha256") or "")
        if recorded and recorded != actual:
            continue
        manifest_path = Path(str(row.get("manifest_path") or ""))
        if not manifest_path.is_file():
            continue
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            continue
        if not isinstance(manifest, dict):
            continue
        if manifest.get("cache_key") != cache_key:
            continue
        if expected_parent_version and manifest.get("parent_version") != expected_parent_version:
            continue
        manifest_glb = manifest.get("glb") if isinstance(manifest.get("glb"), dict) else {}
        if str(manifest_glb.get("sha256") or "") != actual:
            continue
        return row
    return None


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


# ---------------------------------------------------------------------------
# P2 batch snapshots, assemblies and action records


def _batch_counts_from_rows(rows: list[sqlite3.Row | dict[str, Any]]) -> dict[str, Any]:
    def get(row: sqlite3.Row | dict[str, Any], key: str, default: Any = None) -> Any:
        return row[key] if isinstance(row, sqlite3.Row) else row.get(key, default)

    values = [
        {
            "selected": bool(get(row, "selected", True)),
            "state": str(get(row, "state", "pending")),
        }
        for row in rows
    ]
    preflight = {
        "total": len(values),
        "selected": sum(1 for row in values if row["selected"]),
        "excluded": sum(1 for row in values if not row["selected"]),
        "ready": sum(1 for row in values if row["selected"] and row["state"] == "ready"),
        "pending": sum(1 for row in values if row["selected"] and row["state"] == "blocked"),
        "not_applicable": sum(1 for row in values if row["selected"] and row["state"] == "skipped"),
    }
    execution = {
        "not_dispatched": sum(
            1 for row in values if row["selected"] and row["state"] in {"ready", "blocked", "skipped"}
        ),
        "queued": sum(1 for row in values if row["state"] == "queued"),
        "running": sum(1 for row in values if row["state"] == "running"),
        "passed": sum(1 for row in values if row["state"] == "passed"),
        "failed": sum(1 for row in values if row["state"] == "failed"),
        "cancelled": sum(1 for row in values if row["state"] == "cancelled"),
        "interrupted": sum(1 for row in values if row["state"] == "interrupted"),
    }
    return {
        **preflight,
        "blocked": preflight["pending"],
        "bypassed": preflight["not_applicable"],
        "passed": execution["passed"],
        "failed": execution["failed"],
        "running": execution["queued"] + execution["running"],
        "preflight": preflight,
        "execution": execution,
    }


def _batch_state_from_rows(rows: list[sqlite3.Row | dict[str, Any]], current: str | None = None) -> str:
    def get(row: sqlite3.Row | dict[str, Any], key: str, default: Any = None) -> Any:
        return row[key] if isinstance(row, sqlite3.Row) else row.get(key, default)

    states = [str(get(row, "state", "pending")) for row in rows]
    selected_states = [str(get(row, "state", "pending")) for row in rows if int(get(row, "selected", 0) or 0)]
    if any(state in {"queued", "running"} for state in states):
        return "running" if any(state == "running" for state in states) else "queued"
    if any(state == "failed" for state in states):
        return "partial" if any(state == "passed" for state in states) else "failed"
    if any(state == "interrupted" for state in states):
        return "partial" if any(state in {"passed", "cancelled"} for state in states) else "interrupted"
    if selected_states and all(state == "passed" for state in selected_states):
        return "passed"
    if any(state == "passed" for state in states):
        return "partial" if any(state in {"cancelled", "failed", "interrupted"} for state in states) else "passed"
    if any(state == "cancelled" for state in states) and not any(state in {"ready", "blocked", "pending"} for state in states):
        return "cancelled"
    if any(state == "ready" for state in states):
        return "ready"
    if any(state in {"blocked", "pending"} for state in states):
        return "blocked"
    return current or "draft"


def create_batch_snapshot(
    settings: Settings,
    *,
    name: str,
    options: dict[str, Any],
    rows: list[dict[str, Any]],
    parent_snapshot_id: str | None = None,
) -> dict[str, Any]:
    snapshot_id = new_id("batch")
    now = utc_now()
    with get_conn(settings) as conn:
        conn.execute(
            "INSERT INTO batch_snapshots(id, name, state, revision, options_json, counts_json, created_at, updated_at, parent_snapshot_id) "
            "VALUES(?, ?, 'draft', 1, ?, '{}', ?, ?, ?)",
            (snapshot_id, name, _json(options), now, now, parent_snapshot_id),
        )
        for index, row in enumerate(rows):
            conn.execute(
                "INSERT INTO batch_rows(snapshot_id, asset_id, asset_version, position, selected, overrides_json, state, updated_at) "
                "VALUES(?, ?, ?, ?, ?, ?, 'pending', ?)",
                (
                    snapshot_id,
                    row["asset_id"],
                    row.get("asset_version"),
                    int(row.get("position", index)),
                    1 if row.get("selected", True) else 0,
                    _json(row.get("overrides") or {}),
                    now,
                ),
            )
        conn.commit()
    return get_batch_snapshot(settings, snapshot_id) or {}


def get_batch_snapshot(settings: Settings, snapshot_id: str) -> dict[str, Any] | None:
    with get_conn(settings) as conn:
        row = conn.execute("SELECT * FROM batch_snapshots WHERE id=?", (snapshot_id,)).fetchone()
        if row is None:
            return None
        snap = _decode_json_fields(dict(row))
        rows = conn.execute(
            "SELECT * FROM batch_rows WHERE snapshot_id=? ORDER BY position ASC, asset_id ASC", (snapshot_id,)
        ).fetchall()
        snap["rows"] = [_decode_json_fields(dict(r)) for r in rows]
        return snap


def list_batch_snapshots(settings: Settings) -> list[dict[str, Any]]:
    with get_conn(settings) as conn:
        rows = conn.execute("SELECT * FROM batch_snapshots ORDER BY created_at DESC").fetchall()
        result = []
        for row in rows:
            item = _decode_json_fields(dict(row))
            count_row = conn.execute("SELECT COUNT(*) AS n FROM batch_rows WHERE snapshot_id=?", (row["id"],)).fetchone()
            item["row_count"] = int(count_row["n"] if count_row else 0)
            result.append(item)
        return result


def update_batch_snapshot(settings: Settings, snapshot_id: str, **fields: Any) -> None:
    allowed = {"name", "state", "revision", "options_json", "counts_json", "preview_row_id", "preview_job_id", "preview_fingerprint"}
    pairs, values = [], []
    for key, value in fields.items():
        if key in allowed:
            pairs.append(f"{key}=?")
            values.append(value)
    if not pairs:
        return
    pairs.append("updated_at=?")
    values.append(utc_now())
    values.append(snapshot_id)
    with get_conn(settings) as conn:
        conn.execute(f"UPDATE batch_snapshots SET {', '.join(pairs)} WHERE id=?", values)
        conn.commit()


def update_batch_row(settings: Settings, snapshot_id: str, asset_id: str, **fields: Any) -> None:
    allowed = {"asset_version", "selected", "overrides_json", "state", "reason_code", "reason", "precheck_json", "job_id", "result_json"}
    pairs, values = [], []
    for key, value in fields.items():
        if key in allowed:
            pairs.append(f"{key}=?")
            values.append(value)
    if not pairs:
        return
    pairs.append("updated_at=?")
    values.append(utc_now())
    values.extend([snapshot_id, asset_id])
    with get_conn(settings) as conn:
        conn.execute(f"UPDATE batch_rows SET {', '.join(pairs)} WHERE snapshot_id=? AND asset_id=?", values)
        conn.commit()


def update_batch_atomic(
    settings: Settings,
    snapshot_id: str,
    *,
    expected_revision: int | None = None,
    name: str | None = None,
    options_json: str | None = None,
    selected_rows: dict[str, int] | None = None,
    row_overrides: dict[str, str] | None = None,
) -> None:
    """Apply a multi-row snapshot edit atomically and bump revision once.

    All validation and writes happen under one ``BEGIN IMMEDIATE`` transaction.
    A missing row, locked row, or stale revision rolls back every earlier write.
    """
    now = utc_now()
    with get_conn(settings) as conn:
        conn.execute("BEGIN IMMEDIATE")
        snapshot = conn.execute(
            "SELECT revision, state FROM batch_snapshots WHERE id=?", (snapshot_id,)
        ).fetchone()
        if snapshot is None:
            raise KeyError("批次不存在")
        if expected_revision is not None and int(expected_revision) != int(snapshot["revision"]):
            raise ValueError("revision_conflict")
        rows = {
            str(row["asset_id"]): row
            for row in conn.execute(
                "SELECT asset_id, state FROM batch_rows WHERE snapshot_id=?", (snapshot_id,)
            ).fetchall()
        }
        for asset_id in (row_overrides or {}):
            row = rows.get(asset_id)
            if row is None:
                raise KeyError(f"row_not_found:{asset_id}")
            if str(row["state"]) in {"passed", "queued", "running"}:
                raise ValueError(f"row_locked:{asset_id}")
        for asset_id in (selected_rows or {}):
            row = rows.get(asset_id)
            if row is None:
                raise KeyError(f"row_not_found:{asset_id}")
            if str(row["state"]) in {"passed", "queued", "running"}:
                raise ValueError(f"row_locked:{asset_id}")
        updates: list[str] = []
        values: list[Any] = []
        if name is not None:
            updates.append("name=?")
            values.append(name)
        if options_json is not None:
            updates.append("options_json=?")
            values.append(options_json)
        updates.extend([
            "revision=revision+1",
            "preview_row_id=NULL",
            "preview_job_id=NULL",
            "preview_fingerprint=NULL",
            "updated_at=?",
        ])
        values.append(now)
        conn.execute(
            f"UPDATE batch_snapshots SET {', '.join(updates)} WHERE id=?",
            (*values, snapshot_id),
        )
        for asset_id, selected in (selected_rows or {}).items():
            conn.execute(
                "UPDATE batch_rows SET selected=?, updated_at=? WHERE snapshot_id=? AND asset_id=?",
                (int(selected), now, snapshot_id, asset_id),
            )
        for asset_id, overrides_json in (row_overrides or {}).items():
            conn.execute(
                "UPDATE batch_rows SET overrides_json=?, updated_at=? WHERE snapshot_id=? AND asset_id=?",
                (overrides_json, now, snapshot_id, asset_id),
            )
        conn.commit()


def get_batch_row(settings: Settings, snapshot_id: str, asset_id: str) -> dict[str, Any] | None:
    with get_conn(settings) as conn:
        row = conn.execute(
            "SELECT * FROM batch_rows WHERE snapshot_id=? AND asset_id=?", (snapshot_id, asset_id)
        ).fetchone()
        return _decode_json_fields(dict(row)) if row else None


def cancel_job_transaction(settings: Settings, job_id: str) -> dict[str, Any]:
    """Cancel a job and, for a queued batch item, synchronize row/snapshot/counts."""
    now = utc_now()
    event: tuple[str, str, str, dict[str, Any]] | None = None
    with get_conn(settings) as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        if row is None:
            raise KeyError("任务不存在")
        job = _decode_json_fields(dict(row))
        state = str(job["state"])
        if state in {"passed", "failed", "cancelled"}:
            raise ValueError(f"任务已为终态: {state}")
        if state == "queued":
            conn.execute(
                "UPDATE jobs SET state='cancelled', cancel_requested=1, error_code='cancelled', "
                "error_message='用户取消', finished_at=? WHERE id=? AND state='queued'",
                (now, job_id),
            )
            if job.get("type") == "batch_item":
                params = job.get("params") or {}
                snapshot_id = str(params.get("snapshot_id") or "")
                asset_id = str(params.get("asset_id") or job.get("asset_id") or "")
                preview = bool(params.get("preview"))
                if snapshot_id and asset_id:
                    if preview:
                        existing = conn.execute(
                            "SELECT result_json FROM batch_rows WHERE snapshot_id=? AND asset_id=?",
                            (snapshot_id, asset_id),
                        ).fetchone()
                        previous: dict[str, Any] = {}
                        if existing and existing["result_json"]:
                            try:
                                previous = json.loads(existing["result_json"])
                            except json.JSONDecodeError:
                                previous = {}
                        previous["preview"] = {
                            "job_id": job_id,
                            "state": "cancelled",
                            "result": {},
                            "error": "用户取消",
                        }
                        conn.execute(
                            "UPDATE batch_rows SET result_json=?, updated_at=? WHERE snapshot_id=? AND asset_id=?",
                            (_json(previous), now, snapshot_id, asset_id),
                        )
                    else:
                        conn.execute(
                            "UPDATE batch_rows SET state='cancelled', reason_code='cancelled', reason='用户取消', "
                            "job_id=?, result_json=?, updated_at=? WHERE snapshot_id=? AND asset_id=?",
                            (job_id, _json({"error": "用户取消", "cancelled": True}), now, snapshot_id, asset_id),
                        )
                    batch_rows = conn.execute(
                        "SELECT state, selected FROM batch_rows WHERE snapshot_id=?", (snapshot_id,)
                    ).fetchall()
                    snap = conn.execute(
                        "SELECT state FROM batch_snapshots WHERE id=?", (snapshot_id,)
                    ).fetchone()
                    counts = _batch_counts_from_rows(batch_rows)
                    snap_state = _batch_state_from_rows(batch_rows, str(snap["state"]) if snap else None)
                    conn.execute(
                        "UPDATE batch_snapshots SET state=?, counts_json=?, updated_at=? WHERE id=?",
                        (snap_state, _json(counts), now, snapshot_id),
                    )
            event = (
                "cancelled",
                "排队任务已取消",
                "warning",
                {"state": "cancelled"},
            )
        else:
            conn.execute("UPDATE jobs SET cancel_requested=1 WHERE id=?", (job_id,))
            event = (
                "cancel_requested",
                "已请求在阶段边界取消任务",
                "warning",
                {"state": state},
            )
        seq = conn.execute(
            "SELECT COALESCE(MAX(seq), 0) + 1 FROM job_events WHERE job_id=?", (job_id,)
        ).fetchone()[0]
        conn.execute(
            "INSERT INTO job_events(job_id, seq, ts, level, event_type, message, data_json) VALUES(?, ?, ?, ?, ?, ?, ?)",
            (job_id, seq, now, event[2], event[0], event[1], _json(event[3])),
        )
        conn.commit()
    return get_job(settings, job_id) or {}


def _apply_batch_row_finish(
    conn: Any,
    *,
    job: dict[str, Any],
    state: str,
    result: dict[str, Any] | None,
    error: str | None,
    now: str,
) -> None:
    params = job.get("params") or {}
    snapshot_id = params.get("snapshot_id")
    asset_id = job.get("asset_id") or params.get("asset_id")
    if not snapshot_id or not asset_id:
        return
    if bool(params.get("preview")):
        # Preview stores candidate-only stage outputs and never consumes or
        # overwrites the formal row execution state.
        existing = conn.execute(
            "SELECT result_json FROM batch_rows WHERE snapshot_id=? AND asset_id=?",
            (snapshot_id, asset_id),
        ).fetchone()
        previous: dict[str, Any] = {}
        if existing and existing["result_json"]:
            try:
                previous = json.loads(existing["result_json"])
            except json.JSONDecodeError:
                previous = {}
        previous["preview"] = {"job_id": job["id"], "state": state, "result": result or {}, "error": error}
        conn.execute(
            "UPDATE batch_rows SET result_json=?, updated_at=? WHERE snapshot_id=? AND asset_id=?",
            (_json(previous), now, snapshot_id, asset_id),
        )
        return
    conn.execute(
        "UPDATE batch_rows SET state=?, reason_code=?, reason=?, result_json=?, job_id=?, updated_at=? "
        "WHERE snapshot_id=? AND asset_id=?",
        (
            state,
            state if state in {"failed", "cancelled", "interrupted"} else None,
            (error or "")[:2000] if state in {"failed", "cancelled", "interrupted"} else None,
            _json(result or {}),
            job["id"],
            now,
            snapshot_id,
            asset_id,
        ),
    )
    rows = conn.execute("SELECT state, selected FROM batch_rows WHERE snapshot_id=?", (snapshot_id,)).fetchall()
    counts = _batch_counts_from_rows(rows)
    snap = conn.execute("SELECT state FROM batch_snapshots WHERE id=?", (snapshot_id,)).fetchone()
    snap_state = _batch_state_from_rows(rows, str(snap["state"]) if snap else None)
    conn.execute(
        "UPDATE batch_snapshots SET state=?, counts_json=?, updated_at=? WHERE id=?",
        (snap_state, _json(counts), now, snapshot_id),
    )


def finish_batch_row(
    settings: Settings,
    *,
    job_id: str,
    state: str,
    result: dict[str, Any] | None = None,
    error: str | None = None,
) -> None:
    job = get_job(settings, job_id)
    if not job or job.get("type") != "batch_item":
        return
    with get_conn(settings) as conn:
        _apply_batch_row_finish(
            conn, job=job, state=state, result=result, error=error, now=utc_now(),
        )
        conn.commit()


def _apply_cancelled_job_state(
    conn: Any,
    *,
    job: dict[str, Any],
    error: str,
    now: str,
) -> None:
    job_id = str(job["id"])
    message = (error or "用户取消任务")[:2000]
    conn.execute(
        "UPDATE jobs SET state='cancelled', cancel_requested=1, error_code='cancelled', "
        "error_message=?, finished_at=?, step='已取消' WHERE id=?",
        (message, now, job_id),
    )
    job_type = job.get("type")
    if job_type == "batch_item":
        _apply_batch_row_finish(
            conn, job=job, state="cancelled", result=None, error=message, now=now,
        )
    elif job_type == "render":
        conn.execute(
            "UPDATE render_exports SET state='failed', error_message=?, updated_at=? WHERE job_id=?",
            (message, now, job_id),
        )
    elif job_type == "mount_compose":
        conn.execute(
            "UPDATE mount_combinations SET state='failed', error_message=?, updated_at=? WHERE job_id=?",
            (message, now, job_id),
        )


def finalize_cancelled_job(
    settings: Settings,
    *,
    job_id: str,
    error: str = "用户取消任务",
) -> dict[str, Any]:
    """Atomically cancel a running job together with its derived record.

    The API only flips ``cancel_requested`` while the task is running; the
    worker stops at the next stage boundary. This function closes the last
    crash window between job state and batch/render/mount state by committing
    both in one SQLite transaction.
    """
    now = utc_now()
    with get_conn(settings) as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        if row is None:
            conn.rollback()
            raise KeyError("任务不存在")
        job = _decode_json_fields(dict(row))
        if job.get("state") in {"passed", "failed", "cancelled", "interrupted"}:
            conn.rollback()
            return job
        _apply_cancelled_job_state(conn, job=job, error=error, now=now)
        conn.commit()
    return get_job(settings, job_id) or {}


def get_assembly_draft(settings: Settings, asset_id: str) -> dict[str, Any]:
    with get_conn(settings) as conn:
        row = conn.execute("SELECT * FROM assembly_drafts WHERE asset_id=?", (asset_id,)).fetchone()
        if not row:
            return {"asset_id": asset_id, "items": []}
        data = _decode_json_fields(dict(row))
        data.setdefault("items", [])
        return data


def set_assembly_draft(settings: Settings, asset_id: str, items: list[dict[str, Any]]) -> dict[str, Any]:
    now = utc_now()
    with get_conn(settings) as conn:
        conn.execute(
            "INSERT INTO assembly_drafts(asset_id, items_json, updated_at) VALUES(?, ?, ?) "
            "ON CONFLICT(asset_id) DO UPDATE SET items_json=excluded.items_json, updated_at=excluded.updated_at",
            (asset_id, _json(items), now),
        )
        conn.commit()
    return get_assembly_draft(settings, asset_id)


def record_assembly(
    settings: Settings,
    *,
    asset_id: str,
    source_version: str | None,
    version: str | None,
    state: str,
    items: list[dict[str, Any]],
    report_path: str | None = None,
    glb_path: str | None = None,
    cache_key: str | None = None,
) -> dict[str, Any]:
    assembly_id = new_id("assembly")
    now = utc_now()
    with get_conn(settings) as conn:
        conn.execute(
            "INSERT INTO assemblies(id, asset_id, source_version, version, state, items_json, report_path, glb_path, cache_key, created_at, updated_at) "
            "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (assembly_id, asset_id, source_version, version, state, _json(items), report_path, glb_path, cache_key, now, now),
        )
        conn.commit()
    return {"id": assembly_id, "asset_id": asset_id, "version": version, "items": items, "state": state}


def record_asset_actions(settings: Settings, asset_id: str, version: str, actions: list[dict[str, Any]]) -> None:
    now = utc_now()
    with get_conn(settings) as conn:
        for action in actions:
            action_id = str(action.get("id") or action.get("name") or "")
            if not action_id:
                continue
            conn.execute(
                "INSERT INTO asset_actions(asset_id, version, action_id, source, metadata_json, created_at) "
                "VALUES(?, ?, ?, ?, ?, ?) ON CONFLICT(asset_id, version, action_id) DO UPDATE SET "
                "source=excluded.source, metadata_json=excluded.metadata_json",
                (asset_id, version, action_id, str(action.get("source", "generated")), _json(action), now),
            )
        conn.commit()


def list_asset_actions(settings: Settings, asset_id: str, version: str | None = None) -> list[dict[str, Any]]:
    sql = "SELECT * FROM asset_actions WHERE asset_id=?"
    args: list[Any] = [asset_id]
    if version:
        sql += " AND version=?"
        args.append(version)
    sql += " ORDER BY action_id"
    with get_conn(settings) as conn:
        return [_decode_json_fields(dict(r)) for r in conn.execute(sql, args).fetchall()]


# ---------------------------------------------------------------------------
# P3 sprite renders and action/audio timeline events


def create_render_export(
    settings: Settings,
    *,
    asset_id: str,
    source_version: str,
    action: str,
    job_id: str,
    fps: int,
    frame_size: int,
    frame_count: int,
    direction_count: int,
    loop: bool,
    cache_key: str | None = None,
) -> dict[str, Any]:
    render_id = new_id("render")
    now = utc_now()
    with get_conn(settings) as conn:
        conn.execute(
            "INSERT INTO render_exports(id, asset_id, source_version, action, state, job_id, fps, frame_size, frame_count, direction_count, loop, cache_key, created_at, updated_at) "
            "VALUES(?, ?, ?, ?, 'queued', ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (render_id, asset_id, source_version, action, job_id, int(fps), int(frame_size), int(frame_count), int(direction_count), 1 if loop else 0, cache_key, now, now),
        )
        conn.commit()
    return get_render_export(settings, render_id) or {}


def get_render_export(settings: Settings, render_id: str) -> dict[str, Any] | None:
    with get_conn(settings) as conn:
        row = conn.execute("SELECT * FROM render_exports WHERE id=?", (render_id,)).fetchone()
        return _decode_json_fields(dict(row)) if row else None


def get_render_by_job(settings: Settings, job_id: str) -> dict[str, Any] | None:
    with get_conn(settings) as conn:
        row = conn.execute("SELECT * FROM render_exports WHERE job_id=? ORDER BY created_at DESC LIMIT 1", (job_id,)).fetchone()
        return _decode_json_fields(dict(row)) if row else None


def list_render_exports(settings: Settings, asset_id: str, source_version: str | None = None, action: str | None = None) -> list[dict[str, Any]]:
    sql = "SELECT * FROM render_exports WHERE asset_id=?"
    args: list[Any] = [asset_id]
    if source_version:
        sql += " AND source_version=?"
        args.append(source_version)
    if action:
        sql += " AND action=?"
        args.append(action)
    sql += " ORDER BY created_at DESC, id DESC"
    with get_conn(settings) as conn:
        return [_decode_json_fields(dict(r)) for r in conn.execute(sql, args).fetchall()]


def find_cached_render(settings: Settings, asset_id: str, cache_key: str) -> dict[str, Any] | None:
    with get_conn(settings) as conn:
        row = conn.execute(
            "SELECT * FROM render_exports WHERE asset_id=? AND cache_key=? AND state='passed' ORDER BY created_at DESC, id DESC LIMIT 1",
            (asset_id, cache_key),
        ).fetchone()
        return _decode_json_fields(dict(row)) if row else None


def update_render_export(settings: Settings, render_id: str, **fields: Any) -> None:
    allowed = {"state", "job_id", "fps", "frame_size", "frame_count", "direction_count", "loop", "cache_key", "atlas_path", "mask_atlas_path", "manifest_path", "report_path", "result_json", "error_message"}
    pairs, values = [], []
    for key, value in fields.items():
        if key in allowed:
            pairs.append(f"{key}=?")
            values.append(value)
    if not pairs:
        return
    pairs.append("updated_at=?")
    values.append(utc_now())
    values.append(render_id)
    with get_conn(settings) as conn:
        conn.execute(f"UPDATE render_exports SET {', '.join(pairs)} WHERE id=?", values)
        conn.commit()


def finish_render_job(settings: Settings, *, job_id: str, state: str, result: dict[str, Any] | None = None, error: str | None = None) -> None:
    record = get_render_by_job(settings, job_id)
    if not record:
        return
    fields: dict[str, Any] = {"state": state, "result_json": _json(result or {}), "error_message": error}
    if result:
        fields.update({
            "atlas_path": result.get("atlas_path"),
            "mask_atlas_path": result.get("mask_atlas_path"),
            "manifest_path": result.get("manifest_path"),
            "report_path": result.get("godot_report_path") or result.get("manifest_path"),
        })
    update_render_export(settings, record["id"], **fields)


class TimelineRevisionConflict(RuntimeError):
    """Raised when a timeline CAS write observes a newer revision."""


def get_timeline_revision(
    settings: Settings,
    asset_id: str,
    version: str,
    action: str,
) -> int:
    with get_conn(settings) as conn:
        row = conn.execute(
            "SELECT revision FROM timeline_revisions WHERE asset_id=? AND version=? AND action=?",
            (asset_id, version, action),
        ).fetchone()
        return int(row["revision"]) if row else 0


def list_timeline_revisions(
    settings: Settings,
    asset_id: str,
    version: str,
) -> dict[str, int]:
    """Return every stored timeline revision for one asset version, keyed by action."""
    with get_conn(settings) as conn:
        rows = conn.execute(
            "SELECT action, revision FROM timeline_revisions WHERE asset_id=? AND version=?",
            (asset_id, version),
        ).fetchall()
        return {str(row["action"]): int(row["revision"]) for row in rows}


def replace_timeline_events(
    settings: Settings,
    *,
    asset_id: str,
    version: str,
    action: str,
    events: list[dict[str, Any]],
    expected_revision: int | None = None,
) -> list[dict[str, Any]]:
    now = utc_now()
    with get_conn(settings) as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT revision FROM timeline_revisions WHERE asset_id=? AND version=? AND action=?",
            (asset_id, version, action),
        ).fetchone()
        current_revision = int(row["revision"]) if row else 0
        if expected_revision is not None and current_revision != int(expected_revision):
            conn.rollback()
            raise TimelineRevisionConflict(
                f"时间轴版本已变化: expected={expected_revision}, current={current_revision}"
            )
        conn.execute(
            "DELETE FROM timeline_events WHERE asset_id=? AND version=? AND action=?",
            (asset_id, version, action),
        )
        for event in sorted(events, key=lambda e: (float(e.get("time_seconds", 0.0)), str(e.get("event_type", "")))):
            event_id = str(event.get("id") or new_id("evt"))
            conn.execute(
                "INSERT INTO timeline_events(id, asset_id, version, action, time_seconds, event_type, label, sound_id, target_json, metadata_json, created_at, updated_at) "
                "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    event_id, asset_id, version, action,
                    float(event.get("time_seconds", 0.0)),
                    str(event.get("event_type") or event.get("type") or "event"),
                    event.get("label"),
                    event.get("sound_id"),
                    _json(event.get("target") or {}),
                    _json(event.get("metadata") or {}) if isinstance(event.get("metadata"), dict) else _json({}),
                    now, now,
                ),
            )
        conn.execute(
            "INSERT INTO timeline_revisions(asset_id, version, action, revision, updated_at) "
            "VALUES(?, ?, ?, ?, ?) "
            "ON CONFLICT(asset_id, version, action) DO UPDATE SET "
            "revision=excluded.revision, updated_at=excluded.updated_at",
            (asset_id, version, action, current_revision + 1, now),
        )
        conn.commit()
    return list_timeline_events(settings, asset_id, version, action)


def list_timeline_events(settings: Settings, asset_id: str, version: str, action: str | None = None) -> list[dict[str, Any]]:
    sql = "SELECT * FROM timeline_events WHERE asset_id=? AND version=?"
    args: list[Any] = [asset_id, version]
    if action:
        sql += " AND action=?"
        args.append(action)
    sql += " ORDER BY action, time_seconds, id"
    with get_conn(settings) as conn:
        return [_decode_json_fields(dict(r)) for r in conn.execute(sql, args).fetchall()]
