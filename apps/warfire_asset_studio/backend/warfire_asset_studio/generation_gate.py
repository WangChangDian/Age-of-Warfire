"""Server-side paid-generation confirmation records.

The store is intentionally filesystem-backed so it does not require a schema
migration outside the P4 module.  A confirmation is a short-lived, one-time
record bound to one exact batch request and snapshot fingerprint.  Records
never contain provider credentials, request bodies or signed result URLs.
"""
from __future__ import annotations

import fcntl
import json
import os
import re
import secrets
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from .config import Settings

NONCE_RE = re.compile(r"^[A-Za-z0-9_-]{32,128}$")
DEFAULT_TTL_SECONDS = 300
MIN_TTL_SECONDS = 1
MAX_TTL_SECONDS = 900
PRUNE_AFTER_SECONDS = 86400


class ConfirmationStoreError(Exception):
    def __init__(self, message: str, *, code: str, status: int = 409, details: Any = None):
        super().__init__(message)
        self.code = code
        self.status = status
        self.details = details


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def isoformat_utc(value: datetime) -> str:
    return value.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def parse_utc(value: str) -> datetime:
    text = str(value or "").strip()
    if not text:
        raise ValueError("empty timestamp")
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def new_nonce() -> str:
    return secrets.token_urlsafe(32)


def confirmation_dir(settings: Settings) -> Path:
    return settings.workspace_root / "generation" / "confirmations"


@contextmanager
def _store_lock(root: Path) -> Iterator[None]:
    root.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(root, 0o700)
    except OSError:
        pass
    lock_path = root / ".store.lock"
    fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)


def _record_path(root: Path, nonce: str) -> Path:
    if not NONCE_RE.fullmatch(str(nonce or "")):
        raise ConfirmationStoreError(
            "确认 nonce 格式非法",
            code="invalid_confirmation",
            status=400,
        )
    return root / f"{nonce}.json"


def _write_record(path: Path, record: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.stem}.", suffix=".tmp", dir=path.parent)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(record, handle, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, path)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    finally:
        try:
            Path(temp_name).unlink(missing_ok=True)
        except OSError:
            pass


def _prune_locked(root: Path, now: datetime) -> None:
    cutoff = now.timestamp() - PRUNE_AFTER_SECONDS
    try:
        entries = list(root.glob("*.json"))
    except OSError:
        return
    for path in entries[:500]:
        try:
            if path.stat().st_mtime < cutoff:
                path.unlink(missing_ok=True)
        except OSError:
            continue


def store_confirmation(
    settings: Settings,
    *,
    nonce: str,
    fingerprint: str,
    expires_at: datetime,
    binding: dict[str, Any],
    snapshot: dict[str, Any],
    now: datetime | None = None,
) -> dict[str, Any]:
    current = now or utc_now()
    root = confirmation_dir(settings)
    record = {
        "schema_version": 1,
        "confirmation_nonce": nonce,
        "confirmation_fingerprint": fingerprint,
        "created_at": isoformat_utc(current),
        "expires_at": isoformat_utc(expires_at),
        "used_at": None,
        "used_by": None,
        "binding": binding,
        "snapshot": snapshot,
    }
    with _store_lock(root):
        path = _record_path(root, nonce)
        if path.exists():
            raise ConfirmationStoreError("确认 nonce 冲突，请重新生成", code="confirmation_conflict", status=409)
        _prune_locked(root, current)
        _write_record(path, record)
    return record


def consume_confirmation(
    settings: Settings,
    *,
    nonce: str,
    fingerprint: str,
    binding: dict[str, Any],
    batch_id: str,
    now: datetime | None = None,
) -> dict[str, Any]:
    current = now or utc_now()
    root = confirmation_dir(settings)
    with _store_lock(root):
        path, record = _validate_locked(root, nonce=nonce, fingerprint=fingerprint, binding=binding, current=current)
        record["used_at"] = isoformat_utc(current)
        record["used_by"] = {"batch_id": batch_id, **binding}
        _write_record(path, record)
        return record


def inspect_confirmation(
    settings: Settings,
    *,
    nonce: str,
    fingerprint: str,
    binding: dict[str, Any],
    now: datetime | None = None,
) -> dict[str, Any]:
    """Validate a confirmation without consuming it (used before snapshot drift checks)."""
    current = now or utc_now()
    root = confirmation_dir(settings)
    with _store_lock(root):
        _, record = _validate_locked(root, nonce=nonce, fingerprint=fingerprint, binding=binding, current=current)
        return record


def _validate_locked(
    root: Path,
    *,
    nonce: str,
    fingerprint: str,
    binding: dict[str, Any],
    current: datetime,
) -> tuple[Path, dict[str, Any]]:
    path = _record_path(root, nonce)
    if not path.is_file():
        raise ConfirmationStoreError(
            "确认记录不存在或已失效，请重新预览并确认",
            code="confirmation_not_found",
            status=409,
        )
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise ConfirmationStoreError(
            "确认记录损坏，请重新预览并确认",
            code="confirmation_corrupt",
            status=409,
        ) from exc
    if not isinstance(record, dict):
        raise ConfirmationStoreError("确认记录结构非法", code="confirmation_corrupt", status=409)
    if record.get("used_at"):
        raise ConfirmationStoreError(
            "确认 nonce 已使用，不能重复提交",
            code="confirmation_used",
            status=409,
        )
    if record.get("revoked_at"):
        raise ConfirmationStoreError(
            "确认已被撤销，请重新预览并确认",
            code="confirmation_revoked",
            status=409,
        )
    try:
        expires_at = parse_utc(str(record.get("expires_at") or ""))
    except ValueError as exc:
        raise ConfirmationStoreError(
            "确认记录过期时间非法",
            code="confirmation_corrupt",
            status=409,
        ) from exc
    if current >= expires_at:
        raise ConfirmationStoreError(
            "确认已过期，请重新预览并确认",
            code="confirmation_expired",
            status=409,
        )
    stored_fingerprint = str(record.get("confirmation_fingerprint") or "")
    if not secrets.compare_digest(stored_fingerprint, str(fingerprint or "")):
        raise ConfirmationStoreError(
            "确认 fingerprint 与当前服务端快照不匹配",
            code="confirmation_mismatch",
            status=409,
        )
    stored_binding = record.get("binding") if isinstance(record.get("binding"), dict) else {}
    changed_binding = [
        key for key, expected in binding.items()
        if stored_binding.get(key) != expected
    ]
    if changed_binding:
        raise ConfirmationStoreError(
            "确认 nonce 与当前请求绑定不一致",
            code="confirmation_binding_mismatch",
            status=409,
            details={"fields": sorted(changed_binding)},
        )
    return path, record


def revoke_confirmation(settings: Settings, nonce: str, *, now: datetime | None = None) -> dict[str, Any]:
    """Revoke an unused confirmation; used records remain immutable audit evidence."""
    current = now or utc_now()
    root = confirmation_dir(settings)
    with _store_lock(root):
        path = _record_path(root, nonce)
        if not path.is_file():
            raise ConfirmationStoreError("确认记录不存在", code="confirmation_not_found", status=404)
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            raise ConfirmationStoreError("确认记录损坏", code="confirmation_corrupt", status=409) from exc
        if record.get("used_at"):
            raise ConfirmationStoreError("已使用的确认不能撤销", code="confirmation_used", status=409)
        record["revoked_at"] = isoformat_utc(current)
        _write_record(path, record)
        return {"confirmation_nonce": nonce, "revoked_at": record["revoked_at"]}
