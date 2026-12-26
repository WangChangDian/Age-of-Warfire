"""P4 static-model generation workflow: drafts, explicit batches, safe fake transport and Ark adapter.

No function in this module performs a live network request during import,
development or tests. Live dispatch is gated by environment + per-batch explicit
confirmation and never uses a persisted credential.
"""
from __future__ import annotations

import hashlib
import io
import ipaddress
import json
import os
import shutil
import socket
import threading
import time
import urllib.parse
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from PIL import Image

from . import db
from .config import Settings
from .generation_contract import (
    GenerationValidationError,
    build_request,
    canonical_sha256,
    contract_hash,
    live_gate_status,
    load_provider_contract,
    provider_contract_hash,
    request_fingerprint,
)
from .generation_gate import (
    ConfirmationStoreError,
    DEFAULT_TTL_SECONDS,
    MAX_TTL_SECONDS,
    MIN_TTL_SECONDS,
    confirmation_dir,
    consume_confirmation,
    inspect_confirmation,
    isoformat_utc,
    new_nonce,
    store_confirmation,
    utc_now,
)

MAX_REFERENCE_BYTES = 20 * 1024 * 1024
MAX_DOWNLOAD_BYTES = 256 * 1024 * 1024
ALLOWED_MIME = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}
POLL_BACKOFF_INITIAL_SECONDS = 1.0
POLL_BACKOFF_FACTOR = 2.0
POLL_BACKOFF_MAX_SECONDS = 30.0
POLL_GATE_RECHECK_SECONDS = 5.0
POLL_PAUSED_CODES = {
    "live_gate_closed", "stop_switch", "credential_missing", "transport_disabled",
    "transport_config_invalid", "live_upload_unsupported", "confirmation_drift",
    "confirmation_missing", "polling_stopped",
}


class GenerationError(Exception):
    def __init__(self, message: str, *, code: str = "generation_error", status: int = 409, details: Any = None):
        super().__init__(message)
        self.code = code
        self.status = status
        self.details = details


@dataclass
class SubmitOutcomeError(Exception):
    kind: str  # rejected | unknown
    message: str
    code: str = "submit_error"

    def __str__(self) -> str:
        return self.message


class DownloadError(Exception):
    def __init__(self, message: str, *, code: str = "download_failed"):
        super().__init__(message)
        self.code = code


@dataclass
class TransportResult:
    remote_id: str
    status_locator_private: str
    result_locator_private: str | None = None
    result_expires_at: str | None = None


class BaseTransport:
    def submit(self, request: dict[str, Any]) -> TransportResult:
        raise NotImplementedError

    def status(self, remote_id: str, status_locator_private: str | None) -> dict[str, Any]:
        raise NotImplementedError

    def download(self, result_locator_private: str | None, dest: Path, max_bytes: int) -> dict[str, Any]:
        raise NotImplementedError

    def cancel(self, remote_id: str, status_locator_private: str | None) -> dict[str, Any]:
        return {"supported": False, "state": "unknown"}


class SimulatedTransport(BaseTransport):
    """Deterministic local transport used by UI/dev/tests; never opens a socket."""

    def __init__(
        self,
        *,
        fixture_path: Path | None = None,
        submit_mode: str = "ok",
        status_sequence: list[str] | None = None,
        download_mode: str = "ok",
    ):
        self.fixture_path = fixture_path or (Path(__file__).resolve().parents[4] / "WarfireAssetStudio" / "baseline" / "cases" / "static.glb")
        self.submit_mode = submit_mode
        self.status_sequence = list(status_sequence or ["completed"])
        self.download_mode = download_mode
        self.submit_count = 0
        self.status_count = 0
        self.download_count = 0
        self.cancel_count = 0
        self._tasks: dict[str, dict[str, Any]] = {}

    def submit(self, request: dict[str, Any]) -> TransportResult:
        self.submit_count += 1
        if self.submit_mode == "timeout":
            raise SubmitOutcomeError("unknown", "模拟提交响应超时；未获得 request_id")
        if self.submit_mode == "rejected":
            raise SubmitOutcomeError("rejected", "模拟供应商拒绝请求", code="provider_rejected")
        fingerprint = request_fingerprint(request)
        remote_id = f"sim_{fingerprint[:16]}"
        self._tasks[remote_id] = {"request": request, "status_calls": 0}
        return TransportResult(
            remote_id=remote_id,
            status_locator_private=f"sim://status/{remote_id}",
            result_locator_private=f"sim://result/{remote_id}",
        )

    def status(self, remote_id: str, status_locator_private: str | None) -> dict[str, Any]:
        self.status_count += 1
        task = self._tasks.setdefault(remote_id, {"status_calls": 0})
        idx = min(int(task.get("status_calls", 0)), len(self.status_sequence) - 1)
        task["status_calls"] = int(task.get("status_calls", 0)) + 1
        state = self.status_sequence[idx]
        return {
            "remote_state": state,
            "result_locator_private": f"sim://result/{remote_id}" if state == "completed" else None,
            "result_expires_at": None,
        }

    def download(self, result_locator_private: str | None, dest: Path, max_bytes: int) -> dict[str, Any]:
        self.download_count += 1
        if self.download_mode == "missing":
            raise DownloadError("远端未返回模型文件", code="missing_output")
        if self.download_mode == "fail":
            raise DownloadError("模拟下载失败", code="download_failed")
        if self.download_mode == "oversize":
            raise DownloadError("下载超过大小上限", code="download_too_large")
        if self.download_mode == "bad_file":
            raw = b"not-a-valid-glb"
        elif self.download_mode == "no_texture":
            raw = (Path(__file__).resolve().parents[4] / "WarfireAssetStudio" / "baseline" / "cases" / "bob_static.glb").read_bytes()
        else:
            raw = self.fixture_path.read_bytes()
        if len(raw) > max_bytes:
            raise DownloadError("下载超过大小上限", code="download_too_large")
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(dest.suffix + ".part")
        tmp.write_bytes(raw)
        tmp.replace(dest)
        return {"path": str(dest), "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}

    def cancel(self, remote_id: str, status_locator_private: str | None) -> dict[str, Any]:
        self.cancel_count += 1
        return {"supported": True, "state": "cancelled"}


_PUBLIC_BACKEND_CLASS: Any = None


def _public_network_backend():
    """Return an HTTP core backend that re-validates DNS at connect time.

    The pre-flight URL check alone is vulnerable to DNS rebinding between
    validation and socket connect. Every resolved address is checked again
    here, and the socket is opened to the validated IP literal while TLS keeps
    the original hostname for SNI/certificate verification.
    """
    global _PUBLIC_BACKEND_CLASS
    if _PUBLIC_BACKEND_CLASS is None:
        import httpcore

        class PublicOnlySyncBackend(httpcore.SyncBackend):
            def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
                try:
                    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
                except OSError as exc:
                    raise httpcore.ConnectError(f"无法解析远端域名: {host}") from exc
                if not infos:
                    raise httpcore.ConnectError(f"远端域名未解析到地址: {host}")
                targets: list[str] = []
                for info in infos:
                    raw_ip = str(info[4][0]).split("%", 1)[0]
                    try:
                        ip = ipaddress.ip_address(raw_ip)
                    except ValueError as exc:
                        raise httpcore.ConnectError("远端地址解析结果非法") from exc
                    if not ip.is_global:
                        raise httpcore.ConnectError("远端地址解析到非公网地址，已拒绝连接")
                    targets.append(raw_ip)
                last_error: Exception | None = None
                for raw_ip in targets:
                    try:
                        return super().connect_tcp(
                            raw_ip, port, timeout=timeout,
                            local_address=local_address, socket_options=socket_options,
                        )
                    except (httpcore.ConnectError, httpcore.ConnectTimeout) as exc:
                        last_error = exc
                if last_error is not None:
                    raise last_error
                raise httpcore.ConnectError("远端地址连接失败")

        _PUBLIC_BACKEND_CLASS = PublicOnlySyncBackend
    return _PUBLIC_BACKEND_CLASS()


def _public_http_client(
    *,
    timeout: float,
    follow_redirects: bool = False,
    client_factory: Callable[..., Any] | None = None,
):
    """Create an HTTPX client with environment proxies disabled.

    When a test/transport injects ``client_factory`` it is honoured unchanged;
    otherwise the default client uses a network backend that pins validated
    public IPs at connect time and never reads proxy environment variables.
    """
    if client_factory is not None:
        return client_factory(timeout=timeout, follow_redirects=follow_redirects)
    import httpx

    transport = httpx.HTTPTransport(trust_env=False)
    transport._pool._network_backend = _public_network_backend()
    return httpx.Client(
        transport=transport,
        timeout=timeout,
        follow_redirects=follow_redirects,
        trust_env=False,
    )


def _validate_remote_download_url(url: str) -> urllib.parse.SplitResult:
    """Validate a provider/user supplied URL before any unauthenticated GET."""
    parsed = urllib.parse.urlsplit(str(url or "").strip())
    if parsed.scheme.lower() != "https" or not parsed.hostname:
        raise DownloadError("远端地址必须为 HTTPS", code="unsafe_result_url")
    if parsed.username or parsed.password:
        raise DownloadError("远端地址不得包含内嵌凭据", code="unsafe_result_url")
    try:
        port = parsed.port or 443
    except ValueError as exc:
        raise DownloadError("远端地址端口非法", code="unsafe_result_url") from exc
    try:
        addresses = socket.getaddrinfo(parsed.hostname, port, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise DownloadError("无法解析远端域名", code="download_dns_failed") from exc
    if not addresses:
        raise DownloadError("远端域名未解析到地址", code="download_dns_failed")
    for info in addresses:
        raw_ip = str(info[4][0]).split("%", 1)[0]
        try:
            ip = ipaddress.ip_address(raw_ip)
        except ValueError as exc:
            raise DownloadError("远端地址解析结果非法", code="unsafe_result_url") from exc
        if not ip.is_global:
            raise DownloadError("远端地址解析到非公网地址，已拒绝下载", code="unsafe_result_url")
    return parsed


def _download_public_https(
    url: str,
    dest: Path,
    max_bytes: int,
    timeout: float = 30.0,
    *,
    client_factory: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Stream a public HTTPS resource without credentials, follow safe redirects only."""
    import httpx
    current = str(url or "").strip()
    if not current:
        raise DownloadError("缺少远端地址", code="missing_output")
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    try:
        for _ in range(4):
            _validate_remote_download_url(current)
            with _public_http_client(
                timeout=timeout, follow_redirects=False, client_factory=client_factory,
            ) as client:
                with client.stream("GET", current) as response:
                    if response.status_code in {301, 302, 303, 307, 308}:
                        location = response.headers.get("location")
                        if not location:
                            raise DownloadError("远端下载重定向缺少目标地址", code="download_failed")
                        current = urllib.parse.urljoin(current, location)
                        continue
                    if response.status_code != 200:
                        raise DownloadError(f"下载远端资源失败 HTTP {response.status_code}", code="download_failed")
                    declared = response.headers.get("content-length")
                    if declared and str(declared).isdigit() and int(declared) > max_bytes:
                        raise DownloadError("下载结果超过大小上限", code="download_too_large")
                    digest = hashlib.sha256()
                    total = 0
                    with tmp.open("wb") as handle:
                        for chunk in response.iter_bytes(64 * 1024):
                            if not chunk:
                                continue
                            total += len(chunk)
                            if total > max_bytes:
                                raise DownloadError("下载结果超过大小上限", code="download_too_large")
                            digest.update(chunk)
                            handle.write(chunk)
                    if total == 0:
                        raise DownloadError("远端文件为空", code="download_empty")
                    tmp.replace(dest)
                    return {"path": str(dest), "bytes": total, "sha256": digest.hexdigest()}
        raise DownloadError("远端下载重定向次数过多", code="download_failed")
    except DownloadError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise DownloadError(f"下载远端资源失败: {type(exc).__name__}", code="download_failed") from exc
    finally:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass


class ArkHyper3DTransport(BaseTransport):
    """Volcengine Ark Hyper3D Gen2 queue adapter (live; never exercised in tests).

    The bearer credential is only sent to the configured Ark API origin. Result
    downloads are unauthenticated, HTTPS-only, SSRF-checked and size-limited.
    """

    def __init__(self, *, api_key: str, api_base: str, timeout: float = 60.0):
        if not api_key:
            raise ValueError("ARK_API_KEY missing")
        parsed_base = urllib.parse.urlsplit(str(api_base or "").strip())
        if parsed_base.scheme != "https" or not parsed_base.netloc or parsed_base.username or parsed_base.password:
            raise ValueError("Ark api_base must be an HTTPS URL")
        self._api_key = api_key
        self.api_base = api_base.rstrip("/")
        self.timeout = timeout

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json"}

    def submit(self, request: dict[str, Any]) -> TransportResult:
        try:
            with _public_http_client(timeout=self.timeout, follow_redirects=False) as client:
                response = client.post(self.api_base, headers=self._headers(), json=request["body"])
        except Exception as exc:  # noqa: BLE001
            raise SubmitOutcomeError("unknown", f"提交结果未知（连接异常）: {type(exc).__name__}") from exc
        if 400 <= response.status_code < 500:
            raise SubmitOutcomeError("rejected", f"供应商拒绝请求（HTTP {response.status_code}）", code="provider_rejected")
        if response.status_code < 200 or response.status_code >= 300:
            raise SubmitOutcomeError("unknown", f"提交结果未知（HTTP {response.status_code}）")
        try:
            payload = response.json()
        except Exception as exc:  # noqa: BLE001
            raise SubmitOutcomeError("unknown", "提交响应不是合法 JSON，结果未知") from exc
        if not isinstance(payload, dict):
            raise SubmitOutcomeError("unknown", "提交响应结构非法，结果未知")
        data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
        result = payload.get("result") if isinstance(payload.get("result"), dict) else {}
        remote_id = str(payload.get("id") or payload.get("task_id") or data.get("id") or result.get("id") or "")
        if not remote_id:
            raise SubmitOutcomeError("unknown", "提交响应缺少任务 ID，结果未知")
        return TransportResult(
            remote_id=remote_id,
            status_locator_private=f"{self.api_base}/{urllib.parse.quote(remote_id, safe='')}",
        )

    @staticmethod
    def _extract_url(payload: Any) -> str | None:
        found: list[tuple[int, int, str]] = []
        image_suffixes = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".svg")
        model_keys = {"model_url", "glb_url", "download_url", "file_url", "model_glb"}
        generic_keys = {"url", "uri", "result_url", "file", "result"}

        def walk(node: Any, key_name: str = "") -> None:
            if isinstance(node, dict):
                for key, value in node.items():
                    walk(value, str(key).lower())
            elif isinstance(node, list):
                for value in node:
                    walk(value, key_name)
            elif isinstance(node, str) and node.startswith("https://"):
                parsed = urllib.parse.urlsplit(node)
                path = parsed.path.lower()
                if path.endswith(image_suffixes):
                    return
                priority = 0
                if path.endswith(".glb") or ".glb" in parsed.query.lower():
                    priority = 3
                elif key_name in model_keys:
                    priority = 2
                elif key_name in generic_keys:
                    priority = 1
                if priority:
                    found.append((priority, len(found), node))

        walk(payload)
        if not found:
            return None
        found.sort(key=lambda item: (-item[0], item[1]))
        return found[0][2]

    def status(self, remote_id: str, status_locator_private: str | None) -> dict[str, Any]:
        # Strictly derive the query URL from the configured Ark origin. Never use
        # a DB/user-supplied locator as a destination for the bearer credential.
        url = f"{self.api_base}/{urllib.parse.quote(str(remote_id), safe='')}"
        with _public_http_client(timeout=self.timeout, follow_redirects=False) as client:
            response = client.get(url, headers=self._headers())
        if response.status_code >= 400:
            raise DownloadError(f"查询远端任务失败 HTTP {response.status_code}", code="status_failed")
        try:
            payload = response.json()
        except Exception as exc:  # noqa: BLE001
            raise DownloadError("查询响应不是合法 JSON", code="status_invalid_payload") from exc
        if not isinstance(payload, dict):
            raise DownloadError("查询响应结构非法", code="status_invalid_payload")
        data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
        raw = str(payload.get("status") or payload.get("state") or data.get("status") or data.get("state") or "running").lower()
        mapping = {
            "pending": "queued", "queued": "queued", "running": "running", "processing": "running", "in_progress": "running",
            "succeeded": "completed", "success": "completed", "completed": "completed", "done": "completed",
            "failed": "failed", "error": "failed", "cancelled": "cancelled", "canceled": "cancelled",
            "expired": "expired", "timeout": "expired",
        }
        remote_state = mapping.get(raw, "running")
        result_url = self._extract_url(payload) if remote_state == "completed" else None
        expires = payload.get("expire_at") or payload.get("expires_at") or data.get("expire_at") or data.get("expires_at")
        return {"remote_state": remote_state, "result_locator_private": result_url, "result_expires_at": expires}

    def download(self, result_locator_private: str | None, dest: Path, max_bytes: int) -> dict[str, Any]:
        """Download a completed GLB without forwarding the Ark bearer token."""
        if not result_locator_private:
            raise DownloadError("缺少远端结果地址", code="missing_output")
        return _download_public_https(result_locator_private, dest, max_bytes, self.timeout)

class FalQueueTransport(BaseTransport):
    """fal queue adapter using an injected/patched HTTP client.

    The bearer/key is sent only to the configured queue origin. Stored locators
    are never used as authenticated destinations; status/result/cancel URLs are
    always derived from ``api_base + endpoint + remote_id``. Result downloads
    are unauthenticated public HTTPS fetches with SSRF and size protection.
    """

    def __init__(
        self,
        api_key: str,
        timeout: float = 60.0,
        *,
        endpoint: str | None = None,
        api_base: str = "https://queue.fal.run",
        result_path: str | None = None,
        client_factory: Callable[..., Any] | None = None,
        download_fn: Callable[[str, Path, int, float], dict[str, Any]] | None = None,
    ):
        if not str(api_key or "").strip():
            raise ValueError("FAL_KEY missing")
        parsed = urllib.parse.urlsplit(str(api_base or "").strip())
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError("fal api_base must be an HTTPS URL")
        self._api_key = str(api_key)
        self.api_base = str(api_base).rstrip("/")
        self.endpoint = str(endpoint or "").strip().strip("/")
        if self.endpoint and not _valid_fal_endpoint(self.endpoint):
            raise ValueError("fal endpoint is invalid")
        self.timeout = timeout
        self.result_path = str(result_path or ("model_glb.url" if "trellis" in self.endpoint else "model_mesh.url"))
        self._client_factory = client_factory
        self._download_fn = download_fn

    def __repr__(self) -> str:
        return f"FalQueueTransport(api_base={self.api_base!r}, endpoint={self.endpoint!r})"

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Key {self._api_key}", "Content-Type": "application/json"}

    def _client(self):
        return _public_http_client(
            timeout=self.timeout, follow_redirects=False,
            client_factory=self._client_factory,
        )

    def _endpoint(self, requested: Any = None) -> str:
        candidate = str(requested or self.endpoint or "").strip().strip("/")
        if not _valid_fal_endpoint(candidate):
            raise SubmitOutcomeError("rejected", "fal 模型端点缺失或非法", code="endpoint_missing")
        if self.endpoint and candidate != self.endpoint:
            raise SubmitOutcomeError("rejected", "请求模型端点与传输配置不一致", code="endpoint_mismatch")
        return candidate

    def _request_url(self, endpoint: str, suffix: str = "") -> str:
        return f"{self.api_base}/{endpoint}{suffix}"

    @staticmethod
    def _json_dict(response: Any, *, message: str, code: str) -> dict[str, Any]:
        try:
            payload = response.json()
        except Exception as exc:  # noqa: BLE001
            raise DownloadError(message, code=code) from exc
        if not isinstance(payload, dict):
            raise DownloadError(message, code=code)
        return payload

    def submit(self, request: dict[str, Any]) -> TransportResult:
        try:
            endpoint = self._endpoint(request.get("endpoint"))
        except SubmitOutcomeError:
            raise
        requested_base = str(request.get("api_base") or "").strip().rstrip("/")
        if requested_base and requested_base != self.api_base:
            raise SubmitOutcomeError("rejected", "请求 API 基址与传输配置不一致", code="api_base_mismatch")
        if not self.endpoint:
            self.endpoint = endpoint
        body = request.get("body")
        if not isinstance(body, dict):
            raise SubmitOutcomeError("rejected", "fal 请求体非法", code="invalid_request_body")
        try:
            with self._client() as client:
                response = client.post(self._request_url(endpoint), headers=self._headers(), json=body)
        except Exception as exc:  # noqa: BLE001
            raise SubmitOutcomeError("unknown", f"fal 提交结果未知（连接异常）: {type(exc).__name__}") from exc
        if 400 <= response.status_code < 500:
            raise SubmitOutcomeError("rejected", f"fal 拒绝请求（HTTP {response.status_code}）", code="provider_rejected")
        if response.status_code < 200 or response.status_code >= 300:
            raise SubmitOutcomeError("unknown", f"fal 提交结果未知（HTTP {response.status_code}）")
        try:
            payload = response.json()
        except Exception as exc:  # noqa: BLE001
            raise SubmitOutcomeError("unknown", "fal 提交响应不是合法 JSON，结果未知") from exc
        if not isinstance(payload, dict):
            raise SubmitOutcomeError("unknown", "fal 提交响应结构非法，结果未知")
        data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
        remote_id = str(payload.get("request_id") or payload.get("id") or data.get("request_id") or data.get("id") or "").strip()
        if not remote_id:
            raise SubmitOutcomeError("unknown", "fal 提交响应缺少 request_id，结果未知")
        return TransportResult(
            remote_id=remote_id,
            status_locator_private=f"fal://{endpoint}/{remote_id}",
        )

    @staticmethod
    def _lookup_path(payload: Any, dotted_path: str) -> str | None:
        current = payload
        for part in [segment for segment in str(dotted_path or "").split(".") if segment]:
            if not isinstance(current, dict) or part not in current:
                return None
            current = current[part]
        return current.strip() if isinstance(current, str) and current.strip().startswith("https://") else None

    def _extract_result_url(self, payload: dict[str, Any], result_path: str) -> str | None:
        candidates = [payload]
        for key in ("output", "response", "result"):
            nested = payload.get(key)
            if isinstance(nested, dict):
                candidates.append(nested)
        for path in (result_path, "model_mesh.url", "model_glb.url"):
            if not path:
                continue
            for candidate in candidates:
                url = self._lookup_path(candidate, path)
                if url:
                    return url
        return None

    def _fetch_result(self, endpoint: str, remote_id: str) -> dict[str, Any]:
        url = self._request_url(endpoint, f"/requests/{urllib.parse.quote(remote_id, safe='')}")
        with self._client() as client:
            response = client.get(url, headers=self._headers())
        if response.status_code >= 400:
            raise DownloadError(f"fal 查询结果失败 HTTP {response.status_code}", code="status_failed")
        return self._json_dict(response, message="fal 结果响应不是合法 JSON", code="status_invalid_payload")

    def status(self, remote_id: str, status_locator_private: str | None) -> dict[str, Any]:
        endpoint = self._endpoint(None)
        request_id = str(remote_id or "").strip()
        if not request_id:
            raise DownloadError("缺少 fal 任务 ID", code="status_failed")
        status_url = self._request_url(endpoint, f"/requests/{urllib.parse.quote(request_id, safe='')}/status")
        try:
            with self._client() as client:
                response = client.get(status_url, headers=self._headers())
        except Exception as exc:  # noqa: BLE001
            raise DownloadError(f"fal 状态查询失败: {type(exc).__name__}", code="status_failed") from exc
        if response.status_code in {404, 410}:
            return {"remote_state": "expired", "result_locator_private": None, "result_expires_at": None}
        if response.status_code >= 400:
            raise DownloadError(f"fal 状态查询失败 HTTP {response.status_code}", code="status_failed")
        payload = self._json_dict(response, message="fal 状态响应不是合法 JSON", code="status_invalid_payload")
        raw = str(payload.get("status") or payload.get("state") or "IN_PROGRESS").strip().upper()
        mapping = {
            "IN_QUEUE": "queued", "QUEUED": "queued", "PENDING": "queued",
            "IN_PROGRESS": "running", "RUNNING": "running", "PROCESSING": "running",
            "COMPLETED": "completed", "SUCCESS": "completed", "SUCCEEDED": "completed",
            "FAILED": "failed", "ERROR": "failed",
            "CANCELLED": "cancelled", "CANCELED": "cancelled",
            "EXPIRED": "expired", "TIMEOUT": "expired",
        }
        remote_state = mapping.get(raw, "running")
        result_url = None
        if remote_state == "completed":
            result_path = self.result_path
            result_payload = payload
            if isinstance(payload.get("response"), dict):
                result_payload = payload["response"]
            result_url = self._extract_result_url(result_payload, result_path)
            if not result_url:
                try:
                    fetched = self._fetch_result(endpoint, request_id)
                except Exception as exc:  # noqa: BLE001
                    raise DownloadError(f"fal 结果查询失败: {type(exc).__name__}", code="status_failed") from exc
                result_url = self._extract_result_url(fetched, result_path)
        return {"remote_state": remote_state, "result_locator_private": result_url, "result_expires_at": None}

    def download(self, result_locator_private: str | None, dest: Path, max_bytes: int) -> dict[str, Any]:
        if not result_locator_private:
            raise DownloadError("fal 缺少远端结果地址", code="missing_output")
        if self._download_fn is not None:
            return self._download_fn(str(result_locator_private), dest, max_bytes, self.timeout)
        if self._client_factory is not None:
            return _download_public_https(
                str(result_locator_private), dest, max_bytes, self.timeout, client_factory=self._client_factory
            )
        return _download_public_https(str(result_locator_private), dest, max_bytes, self.timeout)

    def cancel(self, remote_id: str, status_locator_private: str | None) -> dict[str, Any]:
        endpoint = self._endpoint(None)
        cancel_url = self._request_url(endpoint, f"/requests/{urllib.parse.quote(str(remote_id), safe='')}/cancel")
        try:
            with self._client() as client:
                response = client.put(cancel_url, headers=self._headers())
        except Exception as exc:  # noqa: BLE001
            raise DownloadError(f"fal 取消请求失败: {type(exc).__name__}", code="cancel_failed") from exc
        if 200 <= response.status_code < 300:
            return {"supported": True, "state": "cancelled" if response.status_code == 200 else "cancelling"}
        if response.status_code in {404, 405}:
            return {"supported": False, "state": "unknown"}
        raise DownloadError(f"fal 取消请求失败 HTTP {response.status_code}", code="cancel_failed")


def _valid_fal_endpoint(value: str) -> bool:
    import re
    text = str(value or "").strip().strip("/")
    return bool(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]{1,240}", text)) and ".." not in text.split("/") and "://" not in text


def _utc_now() -> datetime:
    return utc_now()


def _now() -> str:
    return isoformat_utc(_utc_now())


def _epoch_now(now_epoch: float | None = None) -> float:
    return float(now_epoch) if now_epoch is not None else time.time()


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _sanitize_public(value: Any) -> Any:
    if isinstance(value, dict):
        clean = {}
        for key, item in value.items():
            low = str(key).lower()
            if any(token in low for token in ("authorization", "api_key", "apikey", "token", "secret", "password", "locator_private", "url_private")):
                continue
            if low in {"url", "source_url", "image_url", "model_url", "status_url", "result_url"}:
                clean[key] = "[已脱敏 URL]"
                continue
            clean[key] = _sanitize_public(item)
        return clean
    if isinstance(value, list):
        return [_sanitize_public(item) for item in value]
    if isinstance(value, str) and ("Bearer " in value or "Signature=" in value or "X-Amz-" in value):
        return "[已脱敏]"
    return value


def _event(settings: Settings, *, item_id: str | None, batch_id: str | None, event_type: str, message: str, data: dict[str, Any] | None = None, level: str = "info") -> None:
    with db.get_conn(settings) as conn:
        conn.execute(
            "INSERT INTO generation_events(item_id, batch_id, ts, level, event_type, message, data_json) VALUES(?, ?, ?, ?, ?, ?, ?)",
            (item_id, batch_id, _now(), level, event_type, message, _json(_sanitize_public(data or {}))),
        )
        conn.commit()


def _group_public(settings: Settings, group: dict[str, Any], refs: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "id": group["id"], "name": group["name"], "target_kind": group["target_kind"],
        "model_id": group["model_id"], "prompt": group["prompt"],
        "pose_enabled": bool(group["pose_enabled"]), "selected": bool(group["selected"]),
        "revision": int(group["revision"]), "created_at": group["created_at"], "updated_at": group["updated_at"],
        "references": [
            {
                "id": r["id"], "group_id": r["group_id"], "position": r["position"], "view_label": r.get("view_label"),
                "mime": r["mime"], "bytes": r["bytes"], "width": r.get("width"), "height": r.get("height"),
                "sha256": r["sha256"], "url": f"/api/generation/references/{r['id']}/image",
                "source_kind": "url" if r.get("source_url") else "upload",
                "source_host": urllib.parse.urlsplit(str(r.get("source_url") or "")).hostname,
            }
            for r in refs
        ],
    }


def _get_refs(settings: Settings, group_id: str) -> list[dict[str, Any]]:
    with db.get_conn(settings) as conn:
        rows = conn.execute("SELECT * FROM generation_references WHERE group_id=? ORDER BY position ASC", (group_id,)).fetchall()
    result = []
    for row in rows:
        item = dict(row)
        item["abs_path"] = str((settings.workspace_root / item["rel_path"]).resolve())
        result.append(item)
    return result


def get_group(settings: Settings, group_id: str) -> dict[str, Any] | None:
    with db.get_conn(settings) as conn:
        row = conn.execute("SELECT * FROM generation_groups WHERE id=?", (group_id,)).fetchone()
        if not row:
            return None
        group = dict(row)
    return _group_public(settings, group, _get_refs(settings, group_id))


def _group_internal(settings: Settings, group_id: str) -> dict[str, Any] | None:
    with db.get_conn(settings) as conn:
        row = conn.execute("SELECT * FROM generation_groups WHERE id=?", (group_id,)).fetchone()
        if not row:
            return None
        group = dict(row)
    group["references"] = _get_refs(settings, group_id)
    return group


def list_groups(settings: Settings) -> list[dict[str, Any]]:
    with db.get_conn(settings) as conn:
        rows = conn.execute("SELECT * FROM generation_groups ORDER BY created_at ASC").fetchall()
    return [_group_public(settings, dict(row), _get_refs(settings, row["id"])) for row in rows]


def create_group(settings: Settings, *, name: str, model_id: str = "trellis", prompt: str = "", pose_enabled: bool = False, target_kind: str = "static") -> dict[str, Any]:
    contract = load_provider_contract(settings)
    if model_id not in contract["providers"]:
        raise GenerationError(f"未知生成模型: {model_id}", code="unknown_provider", status=400)
    group_id = db.new_id("gen")
    now = _now()
    with db.get_conn(settings) as conn:
        conn.execute(
            "INSERT INTO generation_groups(id, name, target_kind, model_id, prompt, pose_enabled, selected, revision, created_at, updated_at) VALUES(?, ?, ?, ?, ?, ?, 1, 1, ?, ?)",
            (group_id, name.strip() or "未命名资产组", target_kind or "static", model_id, prompt or "", 1 if pose_enabled else 0, now, now),
        )
        conn.commit()
    return get_group(settings, group_id) or {}


def update_group(settings: Settings, group_id: str, fields: dict[str, Any]) -> dict[str, Any]:
    group = _group_internal(settings, group_id)
    if not group:
        raise GenerationError("资产组不存在", code="not_found", status=404)
    contract = load_provider_contract(settings)
    model_id = str(fields.get("model_id", group["model_id"]))
    if model_id not in contract["providers"]:
        raise GenerationError(f"未知生成模型: {model_id}", code="unknown_provider", status=400)
    allowed = ["name", "model_id", "prompt", "pose_enabled", "selected", "target_kind"]
    changed = False
    for key in allowed:
        if key not in fields:
            continue
        value = fields[key]
        if key == "pose_enabled":
            value = 1 if bool(value) else 0
        elif key == "selected":
            value = 1 if bool(value) else 0
        old = group.get(key)
        if old != value:
            group[key] = value
            changed = True
    now = _now()
    with db.get_conn(settings) as conn:
        conn.execute(
            "UPDATE generation_groups SET name=?, model_id=?, prompt=?, pose_enabled=?, selected=?, target_kind=?, revision=?, updated_at=? WHERE id=?",
            (group["name"], group["model_id"], group["prompt"], group["pose_enabled"], group["selected"], group["target_kind"], int(group["revision"]) + (1 if changed else 0), now, group_id),
        )
        conn.commit()
    return get_group(settings, group_id) or {}


def delete_group(settings: Settings, group_id: str) -> None:
    group = _group_internal(settings, group_id)
    if not group:
        raise GenerationError("资产组不存在", code="not_found", status=404)
    with db.get_conn(settings) as conn:
        conn.execute("DELETE FROM generation_groups WHERE id=?", (group_id,))
        conn.commit()


def add_reference(
    settings: Settings,
    group_id: str,
    *,
    filename: str,
    raw: bytes,
    view_label: str | None = None,
    source_url: str | None = None,
) -> dict[str, Any]:
    group = _group_internal(settings, group_id)
    if not group:
        raise GenerationError("资产组不存在", code="not_found", status=404)
    if not raw or len(raw) > MAX_REFERENCE_BYTES:
        raise GenerationError("参考图为空或超过 20MB 上限", code="image_too_large", status=413)
    try:
        image = Image.open(io.BytesIO(raw))
        image.verify()
        image = Image.open(io.BytesIO(raw))
        width, height = image.size
        fmt = (image.format or "").upper()
    except Exception as exc:  # noqa: BLE001
        raise GenerationError(f"参考图不是有效图片: {exc}", code="invalid_image", status=400) from exc
    mime = {"PNG": "image/png", "JPEG": "image/jpeg", "JPG": "image/jpeg", "WEBP": "image/webp"}.get(fmt)
    if not mime:
        raise GenerationError("仅支持 PNG/JPEG/WebP 参考图", code="unsupported_image_type", status=400)
    if width < 32 or height < 32 or width > 8192 or height > 8192:
        raise GenerationError("参考图尺寸超出 32..8192 范围", code="invalid_image_size", status=400)
    sha = hashlib.sha256(raw).hexdigest()
    ext = ALLOWED_MIME[mime]
    rel = Path("generation") / "inputs" / sha[:2] / f"{sha}{ext}"
    target = settings.workspace_root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        tmp = target.with_suffix(target.suffix + ".part")
        tmp.write_bytes(raw)
        tmp.replace(target)
    with db.get_conn(settings) as conn:
        row = conn.execute("SELECT COALESCE(MAX(position), -1) + 1 FROM generation_references WHERE group_id=?", (group_id,)).fetchone()
        position = int(row[0] if row else 0)
        ref_id = db.new_id("ref")
        now = _now()
        conn.execute(
            "INSERT INTO generation_references(id, group_id, position, view_label, rel_path, mime, bytes, width, height, sha256, source_url, created_at) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (ref_id, group_id, position, view_label or Path(filename).stem or f"视图 {position + 1}", rel.as_posix(), mime, len(raw), width, height, sha, source_url, now),
        )
        conn.execute("UPDATE generation_groups SET revision=revision+1, updated_at=? WHERE id=?", (now, group_id))
        conn.commit()
    refs = _get_refs(settings, group_id)
    return _group_public(settings, _group_internal(settings, group_id) or group, refs)  # type: ignore[arg-type]


def add_reference_url(settings: Settings, group_id: str, *, url: str, view_label: str | None = None) -> dict[str, Any]:
    """Download a user-provided public HTTPS reference image and keep a local copy.

    The original URL is retained for providers whose API accepts HTTPS image
    URLs; it is never exposed in public group responses or event logs.
    """
    normalized = str(url or "").strip()
    try:
        _validate_remote_download_url(normalized)
    except DownloadError as exc:
        raise GenerationError(str(exc), code=exc.code, status=400) from exc
    temp_path = settings.workspace_root / "tmp" / f"{db.new_id('refurl')}.download"
    try:
        try:
            _download_public_https(normalized, temp_path, MAX_REFERENCE_BYTES, timeout=30.0)
        except DownloadError as exc:
            raise GenerationError(str(exc), code=exc.code, status=413 if exc.code == "download_too_large" else 400) from exc
        raw = temp_path.read_bytes()
        filename = urllib.parse.unquote(Path(urllib.parse.urlsplit(normalized).path).name) or "remote-image.png"
        return add_reference(settings, group_id, filename=filename, raw=raw, view_label=view_label, source_url=normalized)
    finally:
        try:
            temp_path.unlink(missing_ok=True)
        except OSError:
            pass


def reference_file(settings: Settings, ref_id: str) -> tuple[Path, str]:
    with db.get_conn(settings) as conn:
        row = conn.execute("SELECT * FROM generation_references WHERE id=?", (ref_id,)).fetchone()
    if not row:
        raise GenerationError("参考图不存在", code="not_found", status=404)
    path = (settings.workspace_root / row["rel_path"]).resolve()
    root = (settings.workspace_root / "generation" / "inputs").resolve()
    if root not in path.parents or not path.is_file():
        raise GenerationError("参考图文件缺失", code="not_found", status=404)
    return path, row["mime"]


def delete_reference(settings: Settings, ref_id: str) -> dict[str, Any]:
    with db.get_conn(settings) as conn:
        row = conn.execute("SELECT * FROM generation_references WHERE id=?", (ref_id,)).fetchone()
        if not row:
            raise GenerationError("参考图不存在", code="not_found", status=404)
        group_id = row["group_id"]
        conn.execute("DELETE FROM generation_references WHERE id=?", (ref_id,))
        remaining = conn.execute("SELECT id FROM generation_references WHERE group_id=? ORDER BY position ASC", (group_id,)).fetchall()
        for index, item in enumerate(remaining):
            conn.execute("UPDATE generation_references SET position=? WHERE id=?", (index, item["id"]))
        conn.execute("UPDATE generation_groups SET revision=revision+1, updated_at=? WHERE id=?", (_now(), group_id))
        conn.commit()
    return get_group(settings, group_id) or {}


def reorder_references(settings: Settings, group_id: str, ids: list[str]) -> dict[str, Any]:
    refs = _get_refs(settings, group_id)
    current = {r["id"] for r in refs}
    if set(ids) != current or len(ids) != len(current):
        raise GenerationError("参考图顺序列表必须包含该组全部图片", code="invalid_order", status=400)
    with db.get_conn(settings) as conn:
        # Avoid transient UNIQUE(group_id, position) collisions with a two-phase update.
        for offset, ref_id in enumerate(ids):
            conn.execute("UPDATE generation_references SET position=? WHERE id=?", (10000 + offset, ref_id))
        for index, ref_id in enumerate(ids):
            conn.execute("UPDATE generation_references SET position=? WHERE id=?", (index, ref_id))
        conn.execute("UPDATE generation_groups SET revision=revision+1, updated_at=? WHERE id=?", (_now(), group_id))
        conn.commit()
    return get_group(settings, group_id) or {}


def _manual_stop_requested(settings: Settings) -> bool:
    try:
        return bool(
            db.get_setting(settings, "paid_generation_stop", False)
            or db.get_setting(settings, "queue_paused", False)
        )
    except Exception:  # noqa: BLE001
        return False


def _resolve_group_ids(settings: Settings, group_ids: list[str] | None) -> list[str]:
    with db.get_conn(settings) as conn:
        rows = conn.execute("SELECT id, selected FROM generation_groups ORDER BY created_at ASC").fetchall()
    known = [row["id"] for row in rows]
    if group_ids is None:
        return [row["id"] for row in rows if bool(row["selected"])]
    result: list[str] = []
    for gid in group_ids:
        if gid not in known:
            raise GenerationError(f"资产组不存在: {gid}", code="not_found", status=404)
        if gid not in result:
            result.append(gid)
    return result


def _reference_snapshot(settings: Settings, refs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    root = (settings.workspace_root / "generation" / "inputs").resolve()
    result: list[dict[str, Any]] = []
    for ref in refs:
        raw_path = str(ref.get("abs_path") or "").strip()
        if raw_path:
            path = Path(raw_path).resolve()
        elif ref.get("rel_path"):
            path = (settings.workspace_root / str(ref["rel_path"])).resolve()
        else:
            raise GenerationError("参考图路径缺失", code="reference_missing", status=409)
        if root not in path.parents or not path.is_file():
            raise GenerationError("参考图文件缺失或路径越界", code="reference_missing", status=409)
        raw = path.read_bytes()
        actual_sha = hashlib.sha256(raw).hexdigest()
        expected = str(ref.get("sha256") or "")
        if expected and actual_sha != expected:
            raise GenerationError(
                "参考图内容与登记哈希不一致，请重新导入",
                code="reference_changed",
                status=409,
                details={"reference_id": ref.get("id"), "expected_sha256": expected, "actual_sha256": actual_sha},
            )
        source_url = str(ref.get("source_url") or "").strip()
        result.append({
            "id": ref.get("id"),
            "position": int(ref.get("position") or 0),
            "view_label": ref.get("view_label"),
            "sha256": actual_sha,
            "mime": ref.get("mime"),
            "bytes": len(raw),
            "source_kind": "url" if source_url else "upload",
            "source_url_sha256": canonical_sha256(source_url) if source_url else None,
        })
    result.sort(key=lambda item: (item["position"], str(item["id"] or "")))
    return result


def _cost_snapshot(provider: dict[str, Any], mode: str, body: dict[str, Any]) -> dict[str, Any]:
    pricing = provider.get("pricing") if isinstance(provider.get("pricing"), dict) else {}
    if mode != "live":
        return {
            "billing_mode": "simulated_no_charge",
            "billable": False,
            "currency": pricing.get("currency"),
            "estimated_amount": 0,
            "maximum": 0,
            "forbidden_options": list(pricing.get("forbidden_options") or []),
            "note": "本地模拟不发起网络请求，不产生费用。",
        }
    billing_mode = str(pricing.get("mode") or "provider_account_billed")
    estimated: float | None = None
    explicit = pricing.get("estimated_amount")
    if isinstance(explicit, (int, float)):
        estimated = float(explicit)
    else:
        field = str(pricing.get("selection_field") or "")
        tiers = pricing.get("tiers") if isinstance(pricing.get("tiers"), list) else []
        if field:
            selected = body.get(field)
            for tier in tiers:
                if not isinstance(tier, dict):
                    continue
                if str(tier.get(field)) == str(selected) and isinstance(tier.get("amount"), (int, float)):
                    estimated = float(tier["amount"])
                    break
    raw_max = pricing.get("maximum")
    maximum = float(raw_max) if isinstance(raw_max, (int, float)) else None
    if estimated is not None and maximum is not None and estimated > maximum + 1e-9:
        raise GenerationValidationError(
            f"价格边界校验失败：当前选择估算 ${estimated:.2f} 超过上限 ${maximum:.2f}",
            code="pricing_boundary_exceeded",
            status=409,
        )
    return {
        "billing_mode": billing_mode,
        "billable": True,
        "currency": pricing.get("currency"),
        "estimated_amount": estimated,
        "maximum": maximum,
        "forbidden_options": list(pricing.get("forbidden_options") or []),
        "note": str(pricing.get("note") or ""),
    }


def _build_group_snapshot(
    settings: Settings,
    group: dict[str, Any],
    refs: list[dict[str, Any]],
    contract: dict[str, Any],
    provider: dict[str, Any],
    mode: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    ref_snapshot = _reference_snapshot(settings, refs)
    request = build_request(
        settings,
        model_id=str(group["model_id"]),
        group=group,
        refs=refs,
        mode=mode,
        enforce_live_gate=False,
    )
    body = request.get("body") if isinstance(request.get("body"), dict) else {}
    body_sha = canonical_sha256(body)
    cost = _cost_snapshot(provider, mode, body)
    gate = live_gate_status(contract, provider, manual_stop=_manual_stop_requested(settings))
    endpoint_id = str(request.get("endpoint_id") or request.get("endpoint") or "")
    endpoint_url = str(request.get("endpoint_url") or "")
    api_base = str(request.get("api_base") or "")
    request_model = str(body.get("model") or request.get("model") or group["model_id"])
    identity = {
        "group_id": group["id"],
        "group_revision": int(group.get("revision") or 0),
        "provider_id": str(group["model_id"]),
        "provider": str(request.get("provider") or ""),
        "model": str(request.get("model") or group["model_id"]),
        "model_id": str(request.get("model_id") or group["model_id"]),
        "request_model": request_model,
        "endpoint_id": endpoint_id,
        "endpoint_url": endpoint_url,
        "api_base": api_base,
        "request_body_sha256": body_sha,
        "references": ref_snapshot,
        "mode": mode,
        "paid": mode == "live",
        "cost_mode": cost["billing_mode"],
        "cost": cost,
        "contract_sha256": contract_hash(contract),
        "provider_contract_sha256": provider_contract_hash(provider),
    }
    snapshot = dict(identity)
    snapshot["group_name"] = str(group.get("name") or "")
    snapshot["request_fingerprint"] = canonical_sha256(identity)
    snapshot["gate"] = gate
    return snapshot, request


def _snapshot_drift_fields(stored: dict[str, Any], current: dict[str, Any]) -> list[str]:
    fields = [
        "group_id", "provider_id", "provider", "model", "model_id", "request_model",
        "endpoint_id", "endpoint_url", "api_base", "request_body_sha256", "references",
        "mode", "paid", "cost_mode", "cost", "contract_sha256", "provider_contract_sha256",
    ]
    return [field for field in fields if stored.get(field) != current.get(field)]


def _preview_group(
    settings: Settings,
    group: dict[str, Any],
    contract: dict[str, Any],
    *,
    mode: str = "simulated",
) -> dict[str, Any]:
    provider = contract["providers"].get(group["model_id"])
    refs = group.get("references") or []
    blockers: list[dict[str, str]] = []
    snapshot: dict[str, Any] | None = None
    provider_gate = None
    if not provider:
        blockers.append({"code": "unknown_provider", "message": f"未知生成模型: {group['model_id']}"})
    else:
        provider_gate = live_gate_status(contract, provider, manual_stop=_manual_stop_requested(settings))
        prompt = str(group.get("prompt") or "").strip()
        limit = int(provider.get("prompt_limit", 0))
        count = len(refs)
        min_images = int(provider.get("min_images", 1))
        max_images = int(provider.get("max_images", 1))
        if count < 1:
            blockers.append({"code": "image_required", "message": "仅允许参考图生成静态 GLB；纯文字生成不属于可收费操作"})
        elif not (min_images <= count <= max_images):
            blockers.append({"code": "image_count_incompatible", "message": f"需要 {min_images}–{max_images} 张参考图，当前 {count} 张"})
        elif count > 0:
            required_mode = "image_to_static_glb" if count == 1 else "multi_image_to_static_glb"
            modes = [str(item) for item in (provider.get("modes") or [])]
            if modes and required_mode not in modes:
                blockers.append({"code": "provider_mode_incompatible", "message": "当前 Provider 不支持该图片数量对应的图生静态 GLB 模式"})
        if provider.get("prompt_required") and not prompt:
            blockers.append({"code": "prompt_required", "message": "当前 Provider 需要文字提示词"})
        if limit <= 0 and prompt:
            blockers.append({"code": "prompt_incompatible", "message": "当前 Provider 不支持提示词；草稿已保留，可切换 Provider 或清空"})
        elif limit > 0 and len(prompt) > limit:
            blockers.append({"code": "prompt_too_long", "message": f"提示词超过 {limit} 字符上限（当前 {len(prompt)}）"})
        if bool(group.get("pose_enabled")) and not bool(provider.get("supports_pose")):
            blockers.append({"code": "pose_incompatible", "message": "当前 Provider 不支持姿势开关；草稿已保留"})
        if not blockers:
            try:
                snapshot, _ = _build_group_snapshot(settings, group, refs, contract, provider, mode)
            except GenerationValidationError as exc:
                blockers.append({"code": exc.code, "message": str(exc)})
            except GenerationError as exc:
                blockers.append({"code": exc.code, "message": str(exc)})
        if mode == "live" and snapshot is not None and not bool(snapshot["gate"]["available"]):
            blockers.append({"code": "live_blocked", "message": str(snapshot["gate"]["reason"])})
    images = [
        {"sha256": r.get("sha256"), "position": int(r.get("position") or 0), "view_label": r.get("view_label")}
        for r in refs
    ]
    request_fp = snapshot["request_fingerprint"] if snapshot else None
    return {
        "group_id": group["id"], "group_name": group["name"], "model_id": group["model_id"],
        "provider": (provider or {}).get("provider"), "provider_label": (provider or {}).get("label", group["model_id"]),
        "ok": len(blockers) == 0, "blockers": blockers, "request_fingerprint": request_fp,
        "image_count": len(refs), "prompt_chars": len(str(group.get("prompt") or "")),
        "pose_enabled": bool(group.get("pose_enabled")), "selected": bool(group.get("selected")),
        "images": images, "mode": mode, "snapshot": snapshot,
        "gate": snapshot["gate"] if snapshot else provider_gate,
        "cost": snapshot["cost"] if snapshot else None,
        "endpoint_id": snapshot["endpoint_id"] if snapshot else None,
        "api_base": snapshot["api_base"] if snapshot else None,
        "endpoint_url": snapshot["endpoint_url"] if snapshot else None,
        "provider_contract_sha256": snapshot["provider_contract_sha256"] if snapshot else None,
    }


def _manifest_hash(contract: dict[str, Any], groups: list[dict[str, Any]], mode: str = "simulated") -> str:
    payload = {
        "contract_sha256": contract_hash(contract),
        "paid_operation": contract["paid_operation"],
        "mode": mode,
        "groups": [
            {
                "group_id": g["group_id"], "model_id": g["model_id"], "provider": g["provider"],
                "request_fingerprint": g["request_fingerprint"], "prompt_chars": g["prompt_chars"],
                "pose_enabled": g["pose_enabled"], "images": g["images"],
                # Gate availability is a separate snapshot field checked at
                # confirmation/execution; a transient closed gate must not be
                # misclassified as request/contract drift.
                "blockers": sorted(
                    b["code"] for b in g.get("blockers", []) if b.get("code") != "live_blocked"
                ),
            }
            for g in groups
        ],
    }
    return canonical_sha256(payload)


def _aggregate_snapshot(
    contract: dict[str, Any],
    mode: str,
    preview_hash: str,
    preview_groups: list[dict[str, Any]],
) -> dict[str, Any]:
    snapshots = [g["snapshot"] for g in preview_groups if g.get("snapshot")]
    gates = [g["gate"] for g in preview_groups if isinstance(g.get("gate"), dict)]
    live_gate_available = bool(gates) and all(bool(g.get("available")) for g in gates)
    if mode != "live":
        live_gate_available = True
    groups_identity = [
        {"group_id": g["group_id"], "request_fingerprint": g["request_fingerprint"]}
        for g in preview_groups
    ]
    identity = {
        "schema_version": 1,
        "mode": mode,
        "group_ids": [g["group_id"] for g in preview_groups],
        "groups": groups_identity,
        "contract_sha256": contract_hash(contract),
        "paid": mode == "live",
        "preview_hash": preview_hash,
    }
    return {
        **identity,
        "complete": len(snapshots) == len(preview_groups) and len(preview_groups) > 0,
        "request_fingerprint": canonical_sha256(identity),
        "gate": {
            "required": mode == "live",
            "available": live_gate_available,
            "groups": gates,
        },
        "snapshots": snapshots,
    }


def preview_generation(
    settings: Settings,
    *,
    group_ids: list[str] | None = None,
    mode: str = "simulated",
) -> dict[str, Any]:
    if mode not in {"simulated", "live"}:
        raise GenerationError("仅支持 simulated 或 live 模式", code="invalid_mode", status=400)
    contract = load_provider_contract(settings)
    ids = _resolve_group_ids(settings, group_ids)
    groups = [_group_internal(settings, gid) for gid in ids]
    internal_groups = [g for g in groups if g is not None]
    preview_groups = [_preview_group(settings, g, contract, mode=mode) for g in internal_groups]
    ready = [g for g in preview_groups if g["ok"]]
    blocked = [g for g in preview_groups if not g["ok"]]
    preview_hash = _manifest_hash(contract, preview_groups, mode)
    aggregate = _aggregate_snapshot(contract, mode, preview_hash, preview_groups)
    live_gate_available = bool(aggregate["gate"]["available"])
    return {
        "contract_version": contract["schema_version"],
        "contract_sha256": contract_hash(contract),
        "default_mode": "simulated",
        "mode": mode,
        "preview_hash": preview_hash,
        "groups": preview_groups,
        "selected_group_count": len(preview_groups),
        "ready_group_count": len(ready),
        "blocked_group_count": len(blocked),
        "total_images": sum(g["image_count"] for g in preview_groups),
        "output_count": len(ready),
        "can_submit": len(preview_groups) > 0 and len(blocked) == 0,
        "confirmation_ready": (
            len(preview_groups) > 0 and len(blocked) == 0
            and (mode != "live" or live_gate_available)
        ),
        "confirmation_snapshot": aggregate,
        "confirmation_fingerprint": aggregate["request_fingerprint"],
        "live_gate_available": live_gate_available,
        "blocked_groups": blocked,
        "prompt_and_draft_preserved": True,
    }


def _wrap_gate_error(exc: ConfirmationStoreError) -> GenerationError:
    return GenerationError(str(exc), code=exc.code, status=exc.status, details=exc.details)


def _validate_confirmation_inputs(
    *,
    idempotency_key: str,
    mode: str,
    manifest_hash: str,
    ttl_seconds: Any,
) -> int:
    if not idempotency_key or len(idempotency_key) > 240:
        raise GenerationError("需要稳定的 Idempotency-Key", code="invalid_idempotency", status=400)
    if mode not in {"simulated", "live"}:
        raise GenerationError("仅支持 simulated 或 live 模式", code="invalid_mode", status=400)
    if not manifest_hash or len(manifest_hash) < 16:
        raise GenerationError("需要有效的 manifest_hash", code="invalid_manifest_hash", status=400)
    try:
        ttl = int(ttl_seconds)
    except (TypeError, ValueError) as exc:
        raise GenerationError("确认有效期秒数非法", code="confirmation_ttl_invalid", status=400) from exc
    if ttl < MIN_TTL_SECONDS or ttl > MAX_TTL_SECONDS:
        raise GenerationError(
            f"确认有效期必须在 {MIN_TTL_SECONDS}–{MAX_TTL_SECONDS} 秒之间",
            code="confirmation_ttl_invalid",
            status=400,
        )
    return ttl


def create_confirmation(
    settings: Settings,
    *,
    group_ids: list[str] | None = None,
    mode: str = "simulated",
    idempotency_key: str,
    manifest_hash: str,
    live_confirmed: bool = False,
    ttl_seconds: int = DEFAULT_TTL_SECONDS,
) -> dict[str, Any]:
    """Issue a short-lived one-time server nonce bound to an exact preview snapshot."""
    ttl = _validate_confirmation_inputs(
        idempotency_key=idempotency_key, mode=mode, manifest_hash=manifest_hash, ttl_seconds=ttl_seconds
    )
    preview = preview_generation(settings, group_ids=group_ids, mode=mode)
    if preview["selected_group_count"] == 0:
        raise GenerationError("请至少选择一个资产生成组", code="no_groups", status=409)
    if manifest_hash != preview["preview_hash"]:
        raise GenerationError("清单已变化，请重新确认本次提交内容", code="manifest_changed", status=409)
    request_blockers = [
        b for g in preview["groups"] for b in g.get("blockers", []) if b.get("code") != "live_blocked"
    ]
    if request_blockers:
        raise GenerationError(
            "存在不兼容或待补齐的资产组，请修正或取消选择",
            code="blocked_groups",
            status=409,
            details=request_blockers,
        )
    if mode == "live":
        if not live_confirmed:
            raise GenerationError(
                "真实调用必须由用户在确认清单后显式确认",
                code="live_confirmation_required",
                status=403,
            )
        if preview["selected_group_count"] != 1:
            raise GenerationError("真实计费模式首版每次只允许提交 1 个资产组", code="live_group_limit", status=403)
        if not preview["live_gate_available"]:
            groups_gate = preview["confirmation_snapshot"]["gate"]["groups"]
            reason = next((str(g.get("reason") or "") for g in groups_gate if not g.get("available")), "真实调用闸门未开启")
            raise GenerationError(
                reason,
                code="live_blocked",
                status=403,
                details={"gate": groups_gate},
            )
    snapshot = preview["confirmation_snapshot"]
    now = _utc_now()
    expires = now + timedelta(seconds=ttl)
    nonce = new_nonce()
    resolved_ids = [g["group_id"] for g in preview["groups"]]
    binding = {
        "mode": mode,
        "group_ids": resolved_ids,
        "idempotency_key": idempotency_key,
        "manifest_hash": manifest_hash,
    }
    try:
        store_confirmation(
            settings,
            nonce=nonce,
            fingerprint=snapshot["request_fingerprint"],
            expires_at=expires,
            binding=binding,
            snapshot=snapshot,
            now=now,
        )
    except ConfirmationStoreError as exc:
        raise _wrap_gate_error(exc) from exc
    return {
        "confirmation_nonce": nonce,
        "confirmation_fingerprint": snapshot["request_fingerprint"],
        "expires_at": isoformat_utc(expires),
        "expires_in_seconds": ttl,
        "mode": mode,
        "idempotency_key": idempotency_key,
        "manifest_hash": manifest_hash,
        "preview_hash": preview["preview_hash"],
        "group_ids": resolved_ids,
        "gate": snapshot["gate"],
        "snapshot": snapshot,
    }


def _confirmation_record_for_batch(
    settings: Settings,
    *,
    nonce: str,
    fingerprint: str,
    binding: dict[str, Any],
) -> dict[str, Any]:
    try:
        return inspect_confirmation(
            settings,
            nonce=nonce,
            fingerprint=fingerprint,
            binding=binding,
            now=_utc_now(),
        )
    except ConfirmationStoreError as exc:
        raise _wrap_gate_error(exc) from exc


def _consume_confirmation_for_batch(
    settings: Settings,
    *,
    nonce: str,
    fingerprint: str,
    binding: dict[str, Any],
    batch_id: str,
) -> dict[str, Any]:
    try:
        return consume_confirmation(
            settings,
            nonce=nonce,
            fingerprint=fingerprint,
            binding=binding,
            batch_id=batch_id,
            now=_utc_now(),
        )
    except ConfirmationStoreError as exc:
        raise _wrap_gate_error(exc) from exc


def _recompute_confirmation_snapshot(
    settings: Settings,
    *,
    group_ids: list[str],
    mode: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    preview = preview_generation(settings, group_ids=group_ids, mode=mode)
    snapshot = preview["confirmation_snapshot"]
    if not snapshot.get("complete") or not preview["confirmation_ready"]:
        blockers = [b for g in preview["groups"] for b in g.get("blockers", [])]
        raise GenerationError(
            "当前配置或请求已不再满足确认条件",
            code="confirmation_drift",
            status=409,
            details={"changed_fields": ["request"], "blockers": blockers},
        )
    return preview, snapshot


def _batch_internal(settings: Settings, batch_id: str) -> dict[str, Any] | None:
    with db.get_conn(settings) as conn:
        row = conn.execute("SELECT * FROM generation_batches WHERE id=?", (batch_id,)).fetchone()
        if not row:
            return None
        batch = dict(row)
        items = [dict(r) for r in conn.execute("SELECT * FROM generation_items WHERE batch_id=? ORDER BY created_at ASC, id ASC", (batch_id,)).fetchall()]
    for item in items:
        item["request_snapshot"] = json.loads(item.pop("request_snapshot_json", "{}") or "{}")
    batch["items"] = items
    return batch


def _item_public(settings: Settings, item: dict[str, Any], *, detail: bool = False) -> dict[str, Any]:
    with db.get_conn(settings) as conn:
        ref = conn.execute("SELECT * FROM generation_remote_refs WHERE item_id=?", (item["id"],)).fetchone()
    item = dict(item)
    item.pop("request_snapshot_json", None)
    item.pop("request_snapshot", None)
    item["display_state"] = item_display_state(item)
    if detail:
        item["events"] = list_item_events(settings, item["id"])
    return _sanitize_public(item)


def _batch_public(settings: Settings, batch: dict[str, Any]) -> dict[str, Any]:
    items = [_item_public(settings, item, detail=False) for item in batch.get("items", [])]
    counts: dict[str, int] = {}
    for item in items:
        counts[item["display_state"]] = counts.get(item["display_state"], 0) + 1
    return {
        "id": batch["id"], "idempotency_key": batch["idempotency_key"], "mode": batch["mode"],
        "contract_version": batch["contract_version"], "contract_sha256": batch["contract_sha256"],
        "manifest_hash": batch["manifest_hash"], "selected_group_count": batch["selected_group_count"],
        "total_images": batch["total_images"], "created_at": batch["created_at"], "items": items,
        "state_counts": counts,
    }


def get_batch(settings: Settings, batch_id: str) -> dict[str, Any]:
    batch = _batch_internal(settings, batch_id)
    if not batch:
        raise GenerationError("生成批次不存在", code="not_found", status=404)
    return _batch_public(settings, batch)


def list_batches(settings: Settings) -> list[dict[str, Any]]:
    with db.get_conn(settings) as conn:
        rows = conn.execute("SELECT id FROM generation_batches ORDER BY created_at DESC").fetchall()
    return [get_batch(settings, row["id"]) for row in rows]


def list_items(settings: Settings) -> list[dict[str, Any]]:
    with db.get_conn(settings) as conn:
        rows = [dict(r) for r in conn.execute("SELECT * FROM generation_items ORDER BY created_at DESC, id ASC").fetchall()]
    return [_item_public(settings, row, detail=False) for row in rows]


def item_display_state(item: dict[str, Any]) -> str:
    if item.get("submit_state") == "intent_recorded":
        return "待提交"
    if item.get("submit_state") == "not_submitted":
        return "未提交（可重试）"
    if item.get("submit_state") == "dispatching":
        return "提交中"
    if item.get("submit_state") == "unknown":
        return "提交结果未知"
    if item.get("submit_state") == "rejected":
        return "提交被拒绝"
    if item.get("submit_state") == "cancelled":
        return "已取消"
    if item.get("cancel_requested") and str(item.get("remote_state")) not in {"cancelled", "failed", "expired"}:
        return "取消中"
    if item.get("submit_state") == "accepted" and item.get("error_code") in POLL_PAUSED_CODES:
        return "轮询已暂停"
    if item.get("remote_state") in {"queued", "running"}:
        return "远端排队" if item.get("remote_state") == "queued" else "远端执行"
    if item.get("remote_state") == "cancelled":
        return "已取消"
    if item.get("remote_state") == "failed":
        return "远端失败"
    if item.get("remote_state") == "expired":
        return "结果已过期"
    if item.get("quality_state") == "passed":
        return "可进入检查"
    if item.get("quality_state") == "rejected":
        return "质检未通过"
    if item.get("download_state") == "failed":
        return "下载失败"
    if item.get("download_state") == "downloaded" and item.get("quality_state") in {"pending", "checking"}:
        return "本地质检中"
    if item.get("remote_state") == "completed":
        return "待下载"
    return "等待远端"


def _snapshot_group_map(snapshot: dict[str, Any]) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for item in snapshot.get("snapshots") or []:
        if isinstance(item, dict) and item.get("group_id"):
            result[str(item["group_id"])] = item
    return result


def _validate_confirmation_against_current(
    settings: Settings,
    record: dict[str, Any],
    *,
    group_ids: list[str],
    mode: str,
) -> dict[str, Any]:
    preview = preview_generation(settings, group_ids=group_ids, mode=mode)
    current = preview["confirmation_snapshot"]
    stored = record.get("snapshot") if isinstance(record.get("snapshot"), dict) else {}
    changed: list[str] = []
    for field in ("mode", "group_ids", "contract_sha256", "paid", "preview_hash"):
        if stored.get(field) != current.get(field):
            changed.append(field)
    stored_groups = _snapshot_group_map(stored)
    current_groups = _snapshot_group_map(current)
    if set(stored_groups) != set(current_groups):
        changed.append("groups")
    else:
        for gid, old_group in stored_groups.items():
            for field in _snapshot_drift_fields(old_group, current_groups[gid]):
                changed.append(f"{gid}.{field}")
    if current.get("request_fingerprint") != stored.get("request_fingerprint"):
        changed.append("request_fingerprint")
    if changed:
        raise GenerationError(
            "Provider 配置、端点、模型、请求体或参考图已变化，已拒绝使用旧确认",
            code="confirmation_drift",
            status=409,
            details={"changed_fields": sorted(set(changed))},
        )
    if mode == "live" and not preview["live_gate_available"]:
        gates = current.get("gate", {}).get("groups", [])
        reason = next((str(g.get("reason") or "") for g in gates if not g.get("available")), "真实调用闸门未开启")
        raise GenerationError(
            reason,
            code="live_gate_closed",
            status=403,
            details={"gate": gates},
        )
    if not preview["confirmation_ready"]:
        blockers = [b for g in preview["groups"] for b in g.get("blockers", [])]
        raise GenerationError(
            "当前请求存在阻断项，无法使用旧确认",
            code="confirmation_drift",
            status=409,
            details={"changed_fields": ["blockers"], "blockers": blockers},
        )
    return preview


def create_batch(
    settings: Settings,
    *,
    idempotency_key: str,
    manifest_hash: str,
    mode: str = "simulated",
    group_ids: list[str] | None = None,
    live_confirmed: bool = False,
    confirmation_nonce: str | None = None,
    confirmation_fingerprint: str | None = None,
) -> dict[str, Any]:
    if not idempotency_key or len(idempotency_key) > 240:
        raise GenerationError("需要稳定的 Idempotency-Key", code="invalid_idempotency", status=400)
    # Re-check idempotency first: replay returns the exact existing batch.
    with db.get_conn(settings) as conn:
        existing = conn.execute("SELECT id FROM generation_batches WHERE idempotency_key=?", (idempotency_key,)).fetchone()
    if existing:
        return get_batch(settings, existing["id"])
    if mode not in {"simulated", "live"}:
        raise GenerationError("仅支持 simulated 或 live 模式", code="invalid_mode", status=400)
    if not manifest_hash or len(manifest_hash) < 16:
        raise GenerationError("需要有效的 manifest_hash", code="invalid_manifest_hash", status=400)
    resolved_ids = _resolve_group_ids(settings, group_ids)
    if not resolved_ids:
        raise GenerationError("请至少选择一个资产生成组", code="no_groups", status=409)

    confirmation_record: dict[str, Any] | None = None
    has_confirmation = bool(confirmation_nonce or confirmation_fingerprint)
    if has_confirmation:
        if not confirmation_nonce or not confirmation_fingerprint:
            raise GenerationError(
                "confirmation nonce 与 fingerprint 必须成对提交",
                code="invalid_confirmation",
                status=400,
            )
        binding = {
            "mode": mode,
            "group_ids": resolved_ids,
            "idempotency_key": idempotency_key,
            "manifest_hash": manifest_hash,
        }
        confirmation_record = _confirmation_record_for_batch(
            settings,
            nonce=str(confirmation_nonce),
            fingerprint=str(confirmation_fingerprint),
            binding=binding,
        )
        preview = _validate_confirmation_against_current(
            settings, confirmation_record, group_ids=resolved_ids, mode=mode
        )
    else:
        if mode == "live":
            # A bare live_confirmed boolean is never sufficient. When the gate
            # itself is closed, report the stable live_blocked code first;
            # otherwise the caller must go through server-side confirmation.
            preview = preview_generation(settings, group_ids=resolved_ids, mode=mode)
            if preview["selected_group_count"] == 0:
                raise GenerationError("请至少选择一个资产生成组", code="no_groups", status=409)
            if not preview["live_gate_available"]:
                gates = preview["confirmation_snapshot"].get("gate", {}).get("groups", [])
                reason = next((str(g.get("reason") or "") for g in gates if not g.get("available")), "真实调用闸门未开启")
                raise GenerationError(reason, code="live_blocked", status=403, details={"gate": gates})
            if manifest_hash != preview["preview_hash"]:
                raise GenerationError(
                    "真实调用必须使用 live 模式预览并提交服务端一次性确认 nonce；live_confirmed 布尔值不能授权提交",
                    code="live_confirmation_required",
                    status=403,
                )
            raise GenerationError(
                "真实调用必须提交服务端一次性确认 nonce 与 fingerprint；live_confirmed 布尔值不能授权提交",
                code="live_confirmation_required",
                status=403,
            )
        preview = preview_generation(settings, group_ids=resolved_ids, mode=mode)
        if preview["selected_group_count"] == 0:
            raise GenerationError("请至少选择一个资产生成组", code="no_groups", status=409)
        if manifest_hash != preview["preview_hash"]:
            raise GenerationError("清单已变化，请重新确认本次提交内容", code="manifest_changed", status=409)
        if not preview["can_submit"]:
            raise GenerationError("存在不兼容或待补齐的资产组，请修正或取消选择", code="blocked_groups", status=409, details=preview["blocked_groups"])

    if mode == "live" and preview["selected_group_count"] != 1:
        raise GenerationError("真实计费模式首版每次只允许提交 1 个资产组", code="live_group_limit", status=403)
    if not preview["can_submit"]:
        raise GenerationError(
            "存在不兼容或待补齐的资产组，请修正或取消选择",
            code="blocked_groups",
            status=409,
            details=preview["blocked_groups"],
        )

    contract = load_provider_contract(settings)
    now = _now()
    batch_id = db.new_id("genbatch")
    group_map = {g["id"]: g for g in (_group_internal(settings, gid) for gid in resolved_ids) if g}
    snapshot_by_group = _snapshot_group_map(preview["confirmation_snapshot"])
    if confirmation_record is not None:
        binding = {
            "mode": mode,
            "group_ids": resolved_ids,
            "idempotency_key": idempotency_key,
            "manifest_hash": manifest_hash,
        }
        _consume_confirmation_for_batch(
            settings,
            nonce=str(confirmation_nonce),
            fingerprint=str(confirmation_fingerprint),
            binding=binding,
            batch_id=batch_id,
        )

    # Browser/API clients cannot inject arbitrary endpoints/fields; only contract-defined providers.
    try:
        with db.get_conn(settings) as conn:
            conn.execute(
                "INSERT INTO generation_batches(id, idempotency_key, mode, contract_version, contract_sha256, manifest_hash, selected_group_count, total_images, created_at) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    batch_id, idempotency_key, mode, preview["contract_version"], preview["contract_sha256"],
                    manifest_hash, preview["selected_group_count"], preview["total_images"], now,
                ),
            )
            for group in preview["groups"]:
                full_group = group_map.get(group["group_id"])
                if not full_group:
                    continue
                item_id = db.new_id("genitem")
                request_snapshot = {
                    "group": {
                        "id": full_group["id"], "name": full_group["name"], "model_id": full_group["model_id"],
                        "prompt": full_group["prompt"], "pose_enabled": bool(full_group["pose_enabled"]),
                        "target_kind": full_group["target_kind"], "revision": int(full_group.get("revision") or 0),
                    },
                    "references": [
                        {
                            "id": r["id"], "position": r["position"], "view_label": r.get("view_label"),
                            "rel_path": (Path(r["rel_path"]) if not Path(r["rel_path"]).is_absolute() else Path(r["rel_path"]).relative_to(settings.workspace_root)).as_posix(),
                            "mime": r["mime"], "bytes": r["bytes"], "width": r.get("width"), "height": r.get("height"), "sha256": r["sha256"],
                            "source_url": r.get("source_url"),
                        }
                        for r in full_group["references"]
                    ],
                    "confirmation_snapshot": snapshot_by_group.get(group["group_id"]),
                }
                conn.execute(
                    "INSERT INTO generation_items(id, batch_id, group_id, group_name_snapshot, model_id, provider, request_snapshot_json, request_fingerprint, created_at, updated_at) "
                    "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        item_id, batch_id, full_group["id"], full_group["name"], full_group["model_id"], group["provider"] or "",
                        _json(request_snapshot), group["request_fingerprint"] or "", now, now,
                    ),
                )
            conn.commit()
    except Exception as exc:  # sqlite race on idempotency_key
        if "UNIQUE" in str(exc).upper():
            with db.get_conn(settings) as conn:
                existing = conn.execute("SELECT id FROM generation_batches WHERE idempotency_key=?", (idempotency_key,)).fetchone()
            if existing:
                return get_batch(settings, existing["id"])
        raise
    _event(
        settings, item_id=None, batch_id=batch_id, event_type="batch_created",
        message="已记录提交意图；尚未发起网络请求",
        data={"mode": mode, "groups": preview["selected_group_count"], "images": preview["total_images"],
              "confirmed": confirmation_record is not None},
    )
    return get_batch(settings, batch_id)


def _claim_dispatch(settings: Settings, item_id: str) -> bool:
    with db.get_conn(settings) as conn:
        cur = conn.execute(
            "UPDATE generation_items SET dispatch_attempt=1, submit_state='dispatching', dispatched_at=?, updated_at=? "
            "WHERE id=? AND submit_state='intent_recorded' AND dispatch_attempt=0",
            (_now(), _now(), item_id),
        )
        conn.commit()
        return cur.rowcount == 1


def _save_remote_ref(settings: Settings, item_id: str, remote_id: str, status_locator: str | None, result_locator: str | None = None, expires: str | None = None) -> None:
    with db.get_conn(settings) as conn:
        conn.execute(
            "INSERT INTO generation_remote_refs(item_id, remote_id, status_locator_private, result_locator_private, result_expires_at, updated_at) "
            "VALUES(?, ?, ?, ?, ?, ?) ON CONFLICT(item_id) DO UPDATE SET remote_id=excluded.remote_id, "
            "status_locator_private=excluded.status_locator_private, result_locator_private=COALESCE(excluded.result_locator_private, generation_remote_refs.result_locator_private), "
            "result_expires_at=COALESCE(excluded.result_expires_at, generation_remote_refs.result_expires_at), updated_at=excluded.updated_at",
            (item_id, remote_id, status_locator, result_locator, expires, _now()),
        )
        conn.commit()


def _remote_ref(settings: Settings, item_id: str) -> dict[str, Any]:
    with db.get_conn(settings) as conn:
        row = conn.execute("SELECT * FROM generation_remote_refs WHERE item_id=?", (item_id,)).fetchone()
    return dict(row) if row else {}


def _update_item(settings: Settings, item_id: str, **fields: Any) -> None:
    allowed = {
        "submit_state", "remote_state", "download_state", "quality_state", "cancel_requested",
        "candidate_rel_path", "candidate_sha256", "candidate_bytes", "inspection_report_path",
        "asset_id", "version", "error_code", "safe_error_message", "finished_at", "updated_at",
        "dispatch_attempt", "dispatched_at",
    }
    pairs, values = [], []
    for key, value in fields.items():
        if key in allowed:
            pairs.append(f"{key}=?")
            values.append(value)
    if not pairs:
        return
    if "updated_at" not in fields:
        pairs.append("updated_at=?")
        values.append(_now())
    values.append(item_id)
    with db.get_conn(settings) as conn:
        conn.execute(f"UPDATE generation_items SET {', '.join(pairs)} WHERE id=?", values)
        conn.commit()


def _load_item_internal(settings: Settings, item_id: str) -> dict[str, Any] | None:
    with db.get_conn(settings) as conn:
        row = conn.execute("SELECT * FROM generation_items WHERE id=?", (item_id,)).fetchone()
        if not row:
            return None
        item = dict(row)
        batch = conn.execute("SELECT * FROM generation_batches WHERE id=?", (item["batch_id"],)).fetchone()
    item["request_snapshot"] = json.loads(item.get("request_snapshot_json") or "{}")
    item["batch"] = dict(batch) if batch else {}
    return item


def _poll_setting_key(item_id: str) -> str:
    return f"generation_poll_state:{item_id}"


def _load_poll_state(settings: Settings, item_id: str) -> dict[str, Any]:
    try:
        state = db.get_setting(settings, _poll_setting_key(item_id), {})
    except Exception:  # noqa: BLE001
        return {}
    return dict(state) if isinstance(state, dict) else {}


def _save_poll_state(settings: Settings, item_id: str, state: dict[str, Any]) -> None:
    db.set_setting(settings, _poll_setting_key(item_id), state)


def _clear_poll_state(settings: Settings, item_id: str) -> None:
    try:
        _save_poll_state(settings, item_id, {})
    except Exception:  # noqa: BLE001
        pass


def _poll_delay(attempt: int) -> float:
    exponent = max(0, int(attempt) - 1)
    return float(min(POLL_BACKOFF_MAX_SECONDS, POLL_BACKOFF_INITIAL_SECONDS * (POLL_BACKOFF_FACTOR ** exponent)))


def _schedule_poll(
    settings: Settings,
    item_id: str,
    *,
    now_epoch: float,
    increment: bool = True,
    delay: float | None = None,
    paused_reason: str | None = None,
) -> dict[str, Any]:
    state = _load_poll_state(settings, item_id)
    attempts = int(state.get("attempts") or 0)
    if delay is None:
        attempts += 1
        effective_delay = _poll_delay(attempts)
    else:
        effective_delay = float(delay)
    next_state = {
        "attempts": attempts,
        "last_poll_epoch": float(now_epoch),
        "next_poll_epoch": float(now_epoch) + effective_delay,
        "next_delay_seconds": effective_delay,
        "paused_reason": paused_reason,
    }
    _save_poll_state(settings, item_id, next_state)
    return next_state


def _poll_due(settings: Settings, item_id: str, now_epoch: float, *, force: bool = False) -> bool:
    if force:
        return True
    state = _load_poll_state(settings, item_id)
    next_poll = state.get("next_poll_epoch")
    return next_poll is None or now_epoch >= float(next_poll)


def _mark_not_submitted(
    settings: Settings,
    item: dict[str, Any],
    *,
    code: str,
    message: str,
    event_type: str = "not_submitted",
) -> dict[str, Any]:
    item_id = str(item["id"])
    _update_item(
        settings, item_id,
        submit_state="not_submitted", remote_state="none", dispatch_attempt=0, dispatched_at=None,
        error_code=code, safe_error_message=message, finished_at=None,
    )
    _event(
        settings, item_id=item_id, batch_id=item.get("batch_id"), event_type=event_type,
        message="未提交：" + message, data={"code": code}, level="warning",
    )
    return _item_public(settings, _load_item_internal(settings, item_id) or item, detail=True)


def _pause_accepted_polling(
    settings: Settings,
    item: dict[str, Any],
    *,
    code: str,
    message: str,
    now_epoch: float,
) -> dict[str, Any]:
    item_id = str(item["id"])
    changed = str(item.get("error_code") or "") != code or str(item.get("safe_error_message") or "") != message
    if changed:
        _update_item(settings, item_id, error_code=code, safe_error_message=message)
        _event(
            settings, item_id=item_id, batch_id=item.get("batch_id"), event_type="polling_paused",
            message="轮询已暂停（保留远端任务 ID）：" + message,
            data={"code": code, "remote_id_preserved": bool(_remote_ref(settings, item_id).get("remote_id"))},
            level="warning",
        )
    _schedule_poll(
        settings, item_id, now_epoch=now_epoch, increment=False,
        delay=POLL_GATE_RECHECK_SECONDS, paused_reason=code,
    )
    return _item_public(settings, _load_item_internal(settings, item_id) or item, detail=True)


def _item_snapshot_parts(settings: Settings, item: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]:
    snapshot = item.get("request_snapshot") if isinstance(item.get("request_snapshot"), dict) else {}
    group = dict(snapshot.get("group") or {})
    refs: list[dict[str, Any]] = []
    for raw_ref in snapshot.get("references") or []:
        if not isinstance(raw_ref, dict):
            continue
        ref = dict(raw_ref)
        rel = Path(str(ref.get("rel_path") or ""))
        ref["abs_path"] = str(rel if rel.is_absolute() else (settings.workspace_root / rel).resolve())
        refs.append(ref)
    return snapshot, group, refs


def _current_item_snapshot(
    settings: Settings,
    item: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
    contract = load_provider_contract(settings)
    provider = contract["providers"].get(str(item.get("model_id") or ""))
    if not provider:
        raise GenerationError("当前 Provider 配置已不存在", code="transport_unavailable", status=409)
    snapshot, group, refs = _item_snapshot_parts(settings, item)
    mode = str((item.get("batch") or {}).get("mode") or "simulated")
    current, request = _build_group_snapshot(settings, group, refs, contract, provider, mode)
    return contract, provider, current, request


def _validate_stored_item_snapshot(
    settings: Settings,
    item: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
    snapshot, _, _ = _item_snapshot_parts(settings, item)
    stored = snapshot.get("confirmation_snapshot")
    if not isinstance(stored, dict) or not stored.get("request_fingerprint"):
        raise GenerationError(
            "该任务缺少服务端确认快照，已禁止提交或继续远端查询",
            code="confirmation_missing",
            status=409,
        )
    try:
        contract, provider, current, request = _current_item_snapshot(settings, item)
    except GenerationError as exc:
        if exc.code in {"reference_changed", "reference_missing"}:
            raise GenerationError(
                "Provider 配置、端点、模型、请求体或参考图已变化，已拒绝旧确认",
                code="confirmation_drift",
                status=409,
                details={"changed_fields": ["references"], "cause": exc.code},
            ) from exc
        raise
    changed = _snapshot_drift_fields(stored, current)
    if stored.get("request_fingerprint") != current.get("request_fingerprint"):
        changed.append("request_fingerprint")
    if changed:
        raise GenerationError(
            "Provider 配置、端点、模型、请求体或参考图已变化，已拒绝旧确认",
            code="confirmation_drift",
            status=409,
            details={"changed_fields": sorted(set(changed))},
        )
    return contract, provider, current, request


def _live_item_preflight(
    settings: Settings,
    item: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
    contract = load_provider_contract(settings)
    provider = contract["providers"].get(str(item.get("model_id") or ""))
    if not provider:
        raise GenerationError("当前 Provider 配置已不存在", code="transport_unavailable", status=409)
    gate = live_gate_status(contract, provider, manual_stop=_manual_stop_requested(settings))
    if not gate["available"]:
        raise GenerationError(str(gate["reason"]), code=str(gate["reason_code"]), status=403, details={"gate": gate})
    contract, provider, current, request = _validate_stored_item_snapshot(settings, item)
    return contract, provider, gate, current, request


def _build_live_transport(provider: dict[str, Any], request: dict[str, Any]) -> BaseTransport:
    provider_name = str(provider.get("provider") or "")
    if provider_name == "volcengine-ark":
        key = os.environ.get("ARK_API_KEY", "").strip()
        if not key:
            raise GenerationError("缺少运行环境 ARK_API_KEY，未发起请求", code="credential_missing", status=403)
        return ArkHyper3DTransport(api_key=key, api_base=str(request.get("api_base") or provider.get("api_base") or ""))
    if provider_name == "fal":
        key = os.environ.get("FAL_KEY", "").strip()
        if not key:
            raise GenerationError("缺少运行环境 FAL_KEY，未发起请求", code="credential_missing", status=403)
        return FalQueueTransport(
            api_key=key,
            endpoint=str(request.get("endpoint") or provider.get("endpoint") or ""),
            api_base=str(request.get("api_base") or provider.get("api_base") or ""),
            result_path=str(request.get("result_path") or provider.get("result_path") or ""),
        )
    raise GenerationError("该 Provider 的真实传输未启用", code="transport_unavailable", status=409)


def _download_candidate(
    settings: Settings,
    item: dict[str, Any],
    transport: BaseTransport | None,
    result_locator: str,
) -> dict[str, Any]:
    item_id = str(item["id"])
    batch = item.get("batch") or {}
    candidate = settings.workspace_root / "generation" / "candidates" / item_id / "candidate.glb"
    try:
        if transport is not None:
            transport.download(str(result_locator), candidate, MAX_DOWNLOAD_BYTES)
        else:
            _download_public_https(str(result_locator), candidate, MAX_DOWNLOAD_BYTES)
    except DownloadError as exc:
        _update_item(settings, item_id, download_state="failed", error_code=exc.code, safe_error_message=str(exc))
        _event(settings, item_id=item_id, batch_id=batch.get("id"), event_type="download_failed", message=f"下载失败：{exc}（可仅重新下载同一任务）", level="error")
        return _item_public(settings, _load_item_internal(settings, item_id) or item, detail=True)
    report = validate_generated_glb(settings, candidate)
    report_path = settings.workspace_root / "generation" / "reports" / item_id / "inspection.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if not report["generation_quality"]["ok"]:
        rejected_dir = settings.workspace_root / "generation" / "candidates" / item_id / "rejected"
        rejected_dir.mkdir(parents=True, exist_ok=True)
        rejected_file = rejected_dir / "candidate.glb"
        if candidate.is_file() and candidate != rejected_file:
            shutil.copy2(candidate, rejected_file)
        try:
            candidate.unlink(missing_ok=True)
        except OSError:
            pass
        _update_item(
            settings, item_id, download_state="downloaded", quality_state="rejected",
            error_code="quality_failed", safe_error_message="；".join(report["generation_quality"]["reasons"]),
            inspection_report_path=str(report_path), finished_at=_now(),
        )
        _event(
            settings, item_id=item_id, batch_id=batch.get("id"), event_type="quality_rejected",
            message="生成 GLB 本地质检未通过：" + "；".join(report["generation_quality"]["reasons"]), level="error",
        )
        return _item_public(settings, _load_item_internal(settings, item_id) or item, detail=True)
    rel_candidate = candidate.relative_to(settings.workspace_root).as_posix()
    _update_item(
        settings, item_id, download_state="downloaded", quality_state="checking",
        candidate_rel_path=rel_candidate, candidate_sha256=report.get("sha256"),
        candidate_bytes=report.get("bytes"), inspection_report_path=str(report_path),
    )
    current = _load_item_internal(settings, item_id) or item
    asset_id, version = _accept_candidate(settings, current, candidate, report)
    _update_item(
        settings, item_id, quality_state="passed", asset_id=asset_id, version=version,
        error_code=None, safe_error_message=None, finished_at=_now(),
    )
    _clear_poll_state(settings, item_id)
    _event(
        settings, item_id=item_id, batch_id=batch.get("id"), event_type="completed",
        message="生成结果已下载、通过本地静态 GLB 质检并进入待人工审核资产库",
        data={"asset_id": asset_id, "version": version, "quality_ok": True},
    )
    return _item_public(settings, _load_item_internal(settings, item_id) or item, detail=True)


def validate_generated_glb(settings: Settings, candidate: Path) -> dict[str, Any]:
    from .glb_inspect import inspect_glb
    report = inspect_glb(candidate)
    reasons: list[str] = []
    if not report.get("ok"):
        reasons.append("GLB 完整性检查未通过")
    summary = report.get("summary") or {}
    if int(summary.get("mesh_count") or 0) < 1:
        reasons.append("GLB 不含网格")
    if int(summary.get("material_count") or 0) < 1:
        reasons.append("GLB 不含材质")
    if int(summary.get("image_count") or 0) < 1 and int(summary.get("texture_count") or 0) < 1:
        reasons.append("GLB 缺少内嵌贴图/纹理")
    if (report.get("rig") or {}).get("has_skin"):
        reasons.append("静态建模结果不应包含骨架蒙皮")
    report["generation_quality"] = {"ok": len(reasons) == 0, "reasons": reasons}
    return report


def _accept_candidate(settings: Settings, item: dict[str, Any], candidate: Path, report: dict[str, Any]) -> tuple[str, str]:
    batch = item.get("batch") or {}
    group = item["request_snapshot"]["group"]
    asset = db.create_asset(
        settings,
        name=group.get("name") or "AI 生成静态模型",
        kind="static",
        unit_type="ai_generated_static",
        tags=["ai_generated", "simulated_generation" if batch.get("mode") != "live" else "live_generation", "pending_art_review"],
        notes=f"Source: {item.get('provider')} / {item.get('model_id')}; batch={batch.get('id')}; item={item.get('id')}",
    )
    asset_id = asset["id"]
    source_dir = settings.workspace_root / "assets" / asset_id / "source"
    source_dir.mkdir(parents=True, exist_ok=True)
    target = source_dir / "generated.glb"
    shutil.copy2(candidate, target)
    try:
        os.chmod(target, 0o444)
    except OSError:
        pass
    sha = hashlib.sha256(target.read_bytes()).hexdigest()
    report_path = settings.workspace_root / "generation" / "reports" / item["id"] / "inspection.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    manifest = {
        "schema_version": 1,
        "asset_id": asset_id,
        "asset_name": group.get("name"),
        "kind": "static",
        "version": "v0001",
        "operation": "generation_download",
        "source_sha256": sha,
        "glb": {"path": "generated.glb", "sha256": sha, "bytes": target.stat().st_size},
        "inspection": report,
        "quality": {"technical_passed": True, "manual_art_review_required": True, "generation_quality": report.get("generation_quality")},
        "formal_gameplay_asset": False,
        "manual_art_review_required": True,
        "manual_art_review_status": "pending",
        "generation": {
            "provider": item.get("provider"), "model_id": item.get("model_id"), "mode": batch.get("mode"),
            "batch_id": batch.get("id"), "item_id": item.get("id"),
            "request_fingerprint": item.get("request_fingerprint"),
            "input_images": [{"sha256": r["sha256"], "position": r["position"], "view_label": r.get("view_label")} for r in item["request_snapshot"].get("references", [])],
            "simulated": batch.get("mode") != "live",
        },
    }
    manifest_path = settings.workspace_root / "versions" / asset_id / "v0001" / "manifest.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # Store manifest beside source record in the normal versions tree.
    version_dir_glb = manifest_path.parent / "model.glb"
    shutil.copy2(target, version_dir_glb)
    try:
        os.chmod(version_dir_glb, 0o444)
    except OSError:
        pass
    manifest["glb"]["path"] = "model.glb"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    db.add_version(
        settings, asset_id=asset_id, version="v0001", operation="generation_download", state="source",
        source_sha256=sha, glb_path=str(version_dir_glb), manifest_path=str(manifest_path), report_path=str(report_path),
    )
    db.update_asset(settings, asset_id, status="pending_review")
    return asset_id, "v0001"


def _process_accepted_item(
    settings: Settings,
    item_id: str,
    transport: BaseTransport | None,
    *,
    force_poll: bool,
    now_epoch: float,
) -> dict[str, Any]:
    item = _load_item_internal(settings, item_id)
    if not item:
        raise GenerationError("生成项不存在", code="not_found", status=404)
    batch = item.get("batch") or {}
    mode = str(batch.get("mode") or "simulated")
    remote = _remote_ref(settings, item_id)
    if item.get("quality_state") == "passed":
        return _item_public(settings, item, detail=True)
    if item.get("remote_state") in {"failed", "cancelled", "expired"}:
        return _item_public(settings, item, detail=True)
    if (
        item.get("remote_state") == "completed"
        and item.get("download_state") == "pending"
        and remote.get("result_locator_private")
    ):
        return _download_candidate(settings, item, transport, str(remote["result_locator_private"]))
    if not item.get("cancel_requested") and not _poll_due(settings, item_id, now_epoch, force=force_poll):
        return _item_public(settings, item, detail=True)
    if not remote.get("remote_id"):
        return _item_public(settings, item, detail=True)

    request: dict[str, Any] | None = None
    provider: dict[str, Any] | None = None
    if mode == "live":
        try:
            _, provider, _, _, request = _live_item_preflight(settings, item)
        except GenerationError as exc:
            return _pause_accepted_polling(
                settings, item, code=exc.code, message=str(exc), now_epoch=now_epoch
            )
    if transport is None:
        try:
            if mode == "simulated":
                transport = SimulatedTransport()
            else:
                if provider is None or request is None:
                    raise GenerationError("Provider 传输配置缺失", code="transport_unavailable", status=409)
                transport = _build_live_transport(provider, request)
        except GenerationError as exc:
            return _pause_accepted_polling(
                settings, item, code=exc.code, message=str(exc), now_epoch=now_epoch
            )

    remote = _remote_ref(settings, item_id)
    remote_id = str(remote.get("remote_id") or "")
    if item.get("cancel_requested"):
        try:
            cancel_result = transport.cancel(remote_id, remote.get("status_locator_private"))
        except Exception as exc:  # noqa: BLE001
            _schedule_poll(settings, item_id, now_epoch=now_epoch, increment=True)
            _event(
                settings, item_id=item_id, batch_id=batch.get("id"), event_type="cancel_retry",
                message="远端取消请求暂时失败；保留任务 ID，稍后重试",
                data={"error": type(exc).__name__}, level="warning",
            )
            return _item_public(settings, _load_item_internal(settings, item_id) or item, detail=True)
        if cancel_result.get("supported") and cancel_result.get("state") == "cancelled":
            _update_item(
                settings, item_id, remote_state="cancelled", error_code=None,
                safe_error_message=None, finished_at=_now(),
            )
            _clear_poll_state(settings, item_id)
            _event(settings, item_id=item_id, batch_id=batch.get("id"), event_type="cancelled", message="远端任务已取消")
            return _item_public(settings, _load_item_internal(settings, item_id) or item, detail=True)
        if cancel_result.get("state") == "cancelling":
            _schedule_poll(settings, item_id, now_epoch=now_epoch, increment=False, delay=1.0, paused_reason="cancel_requested")
            _event(settings, item_id=item_id, batch_id=batch.get("id"), event_type="cancel_requested", message="远端取消处理中；保留任务 ID")
            return _item_public(settings, _load_item_internal(settings, item_id) or item, detail=True)

    if item.get("remote_state") != "completed" or not remote.get("result_locator_private"):
        try:
            state = transport.status(remote_id, remote.get("status_locator_private"))
        except Exception as exc:  # noqa: BLE001
            _schedule_poll(settings, item_id, now_epoch=now_epoch, increment=True)
            _event(
                settings, item_id=item_id, batch_id=batch.get("id"), event_type="status_retry",
                message="远端状态查询暂时失败；已保留任务 ID，下次只查询不重提",
                data={"error": type(exc).__name__}, level="warning",
            )
            return _item_public(settings, _load_item_internal(settings, item_id) or item, detail=True)
        new_remote_state = str(state.get("remote_state") or "running")
        _save_remote_ref(
            settings, item_id, remote_id, remote.get("status_locator_private"),
            state.get("result_locator_private"), state.get("result_expires_at"),
        )
        fields: dict[str, Any] = {
            "remote_state": new_remote_state,
            "error_code": None,
            "safe_error_message": None,
        }
        if new_remote_state in {"failed", "cancelled", "expired"}:
            fields["error_code"] = f"remote_{new_remote_state}"
            fields["safe_error_message"] = f"远端任务状态：{new_remote_state}"
            fields["finished_at"] = _now()
            _clear_poll_state(settings, item_id)
        elif new_remote_state == "completed":
            _clear_poll_state(settings, item_id)
        else:
            _schedule_poll(settings, item_id, now_epoch=now_epoch, increment=True)
        _update_item(settings, item_id, **fields)
        _event(
            settings, item_id=item_id, batch_id=batch.get("id"), event_type="remote_state",
            message=f"远端任务状态：{new_remote_state}",
            data={"remote_id": remote_id, "state": new_remote_state},
        )
        item = _load_item_internal(settings, item_id) or item

    if item.get("submit_state") == "accepted" and item.get("remote_state") == "completed" and item.get("download_state") == "pending":
        remote = _remote_ref(settings, item_id)
        if not remote.get("result_locator_private"):
            _update_item(
                settings, item_id, download_state="failed", error_code="missing_output",
                safe_error_message="远端完成但未返回模型文件",
            )
            _event(
                settings, item_id=item_id, batch_id=batch.get("id"), event_type="download_failed",
                message="远端完成但缺少模型文件 URL", level="error",
            )
            return _item_public(settings, _load_item_internal(settings, item_id) or item, detail=True)
        return _download_candidate(settings, item, transport, str(remote["result_locator_private"]))
    return _item_public(settings, _load_item_internal(settings, item_id) or item, detail=True)


def process_item(
    settings: Settings,
    item_id: str,
    transport: BaseTransport | None = None,
    *,
    force_poll: bool = True,
    now_epoch: float | None = None,
) -> dict[str, Any]:
    item = _load_item_internal(settings, item_id)
    if not item:
        raise GenerationError("生成项不存在", code="not_found", status=404)
    batch = item["batch"]
    mode = str(batch.get("mode") or "simulated")
    now_e = _epoch_now(now_epoch)

    # Crash recovery rule: a pre-send dispatching state can never be safely retried.
    if item.get("submit_state") == "dispatching" or (
        item.get("submit_state") == "intent_recorded" and int(item.get("dispatch_attempt") or 0) > 0
    ):
        _update_item(
            settings, item_id, submit_state="unknown", remote_state="unknown",
            error_code="submit_unknown",
            safe_error_message="进程中断，无法确认提交是否成功；已禁止自动重发",
        )
        _event(
            settings, item_id=item_id, batch_id=batch.get("id"), event_type="submit_unknown",
            message="提交状态不明，需人工核对；不会自动重发", level="warning",
        )
        return _item_public(settings, _load_item_internal(settings, item_id) or item, detail=True)
    if item.get("submit_state") in {"not_submitted", "rejected", "cancelled", "unknown"}:
        return _item_public(settings, item, detail=True)
    if item.get("submit_state") == "accepted":
        return _process_accepted_item(
            settings, item_id, transport, force_poll=force_poll, now_epoch=now_e
        )
    if item.get("submit_state") == "intent_recorded":
        if int(item.get("dispatch_attempt") or 0) == 0 and db.get_setting(settings, "queue_paused", False):
            return _item_public(settings, item, detail=True)
        request: dict[str, Any]
        provider: dict[str, Any] | None = None
        if mode == "live":
            try:
                _, provider, _, _, request = _live_item_preflight(settings, item)
            except GenerationError as exc:
                return _mark_not_submitted(settings, item, code=exc.code, message=str(exc))
            if transport is None:
                try:
                    transport = _build_live_transport(provider, request)
                except GenerationError as exc:
                    return _mark_not_submitted(settings, item, code=exc.code, message=str(exc))
        else:
            if transport is None:
                transport = SimulatedTransport()
            _, group, refs = _item_snapshot_parts(settings, item)
            try:
                request = build_request(
                    settings, model_id=str(item["model_id"]), group=group, refs=refs,
                    mode="simulated",
                )
            except GenerationValidationError as exc:
                _update_item(
                    settings, item_id, submit_state="rejected", remote_state="none",
                    error_code=exc.code, safe_error_message=str(exc), finished_at=_now(),
                )
                _event(
                    settings, item_id=item_id, batch_id=batch.get("id"), event_type="blocked",
                    message=str(exc), level="error",
                )
                return _item_public(settings, _load_item_internal(settings, item_id) or item, detail=True)
        if not _claim_dispatch(settings, item_id):
            return _item_public(settings, _load_item_internal(settings, item_id) or item, detail=True)
        try:
            result = transport.submit(request)
        except SubmitOutcomeError as exc:
            if exc.kind == "rejected":
                _update_item(
                    settings, item_id, submit_state="rejected", remote_state="none",
                    error_code=exc.code, safe_error_message=exc.message, finished_at=_now(),
                )
                _event(
                    settings, item_id=item_id, batch_id=batch.get("id"), event_type="submit_rejected",
                    message=exc.message, level="error",
                )
            else:
                _update_item(
                    settings, item_id, submit_state="unknown", remote_state="unknown",
                    error_code="submit_unknown",
                    safe_error_message="未能确认远端是否已创建任务；不会自动重复提交",
                )
                _event(
                    settings, item_id=item_id, batch_id=batch.get("id"), event_type="submit_unknown",
                    message="提交响应中断，结果未知；需人工核对，禁止自动重发", level="warning",
                )
            return _item_public(settings, _load_item_internal(settings, item_id) or item, detail=True)
        _save_remote_ref(
            settings, item_id, result.remote_id, result.status_locator_private,
            result.result_locator_private, result.result_expires_at,
        )
        _update_item(
            settings, item_id, submit_state="accepted", remote_state="queued",
            error_code=None, safe_error_message=None, finished_at=None,
        )
        _clear_poll_state(settings, item_id)
        _event(
            settings, item_id=item_id, batch_id=batch.get("id"), event_type="submitted",
            message="已获得远端任务 ID，开始只读查询", data={"remote_id": result.remote_id},
        )
        return _process_accepted_item(
            settings, item_id, transport, force_poll=True, now_epoch=now_e
        )
    return _item_public(settings, item, detail=True)


def process_pending(
    settings: Settings,
    *,
    transport: BaseTransport | None = None,
    limit: int = 50,
    now_epoch: float | None = None,
) -> int:
    now_e = _epoch_now(now_epoch)
    with db.get_conn(settings) as conn:
        rows = conn.execute(
            "SELECT id, submit_state, cancel_requested FROM generation_items WHERE "
            "((submit_state IN ('intent_recorded','dispatching','accepted') AND quality_state IN ('pending','checking') AND (download_state='pending' OR quality_state='checking') AND COALESCE(remote_state,'none') NOT IN ('failed','cancelled','expired')) "
            "OR (remote_state='completed' AND download_state='pending')) "
            "ORDER BY created_at ASC LIMIT ?",
            (int(limit),),
        ).fetchall()
    processed = 0
    for row in rows:
        if row["submit_state"] == "accepted" and not row["cancel_requested"]:
            if not _poll_due(settings, row["id"], now_e):
                continue
        try:
            process_item(settings, row["id"], transport, force_poll=False, now_epoch=now_e)
            processed += 1
        except Exception as exc:  # noqa: BLE001
            item = _load_item_internal(settings, row["id"])
            if item:
                _event(
                    settings, item_id=row["id"], batch_id=item.get("batch_id"),
                    event_type="worker_error", message="生成任务处理异常",
                    data={"error": type(exc).__name__}, level="error",
                )
    return processed


def recover_generation(settings: Settings) -> int:
    recovered = 0
    with db.get_conn(settings) as conn:
        rows = conn.execute(
            "SELECT i.id, i.batch_id, i.submit_state, i.dispatch_attempt, b.mode "
            "FROM generation_items i JOIN generation_batches b ON b.id=i.batch_id "
            "WHERE i.submit_state IN ('dispatching','intent_recorded')"
        ).fetchall()
        for row in rows:
            if row["submit_state"] == "dispatching" or (
                row["submit_state"] == "intent_recorded" and int(row["dispatch_attempt"] or 0) > 0
            ):
                conn.execute(
                    "UPDATE generation_items SET submit_state='unknown', remote_state=COALESCE(remote_state,'unknown'), "
                    "error_code='submit_unknown', safe_error_message=?, updated_at=? WHERE id=?",
                    ("进程重启，无法确认任务是否已提交；已禁止自动重发", _now(), row["id"]),
                )
                recovered += 1
            elif row["submit_state"] == "intent_recorded" and row["mode"] == "live":
                conn.execute(
                    "UPDATE generation_items SET submit_state='not_submitted', remote_state='none', "
                    "dispatch_attempt=0, dispatched_at=NULL, error_code='recovered_not_submitted', "
                    "safe_error_message=?, updated_at=? WHERE id=?",
                    ("进程重启时尚未提交；已停止自动发送，可手动重试或取消", _now(), row["id"]),
                )
                recovered += 1
        conn.commit()
    for row in rows:
        if row["submit_state"] == "dispatching" or (
            row["submit_state"] == "intent_recorded" and int(row["dispatch_attempt"] or 0) > 0
        ):
            _event(
                settings, item_id=row["id"], batch_id=row["batch_id"], event_type="recovered_unknown",
                message="重启恢复：提交结果未知，等待人工核对，不自动重发", level="warning",
            )
        elif row["submit_state"] == "intent_recorded" and row["mode"] == "live":
            _event(
                settings, item_id=row["id"], batch_id=row["batch_id"], event_type="recovered_not_submitted",
                message="重启恢复：尚未发送的 live 意图已转为未提交，不自动重发", level="warning",
            )
    return recovered


def redownload_item(settings: Settings, item_id: str) -> dict[str, Any]:
    item = _load_item_internal(settings, item_id)
    if not item:
        raise GenerationError("生成项不存在", code="not_found", status=404)
    if item.get("remote_state") != "completed":
        raise GenerationError("远端尚未完成，不能重新下载", code="not_completed", status=409)
    if not _remote_ref(settings, item_id).get("result_locator_private"):
        raise GenerationError("缺少远端结果位置，需重新获取结果", code="missing_result_locator", status=409)
    if item.get("quality_state") == "passed":
        raise GenerationError("该项已通过质检", code="already_passed", status=409)
    _update_item(
        settings, item_id, download_state="pending", quality_state="pending",
        error_code=None, safe_error_message=None, finished_at=None,
    )
    _clear_poll_state(settings, item_id)
    _event(settings, item_id=item_id, batch_id=item.get("batch_id"), event_type="redownload_requested", message="仅重新下载同一远端结果，不重新提交生成")
    return _item_public(settings, _load_item_internal(settings, item_id) or item, detail=True)


def retry_item(settings: Settings, item_id: str) -> dict[str, Any]:
    """Manually retry an item that was never sent; never resubmits an unknown task."""
    item = _load_item_internal(settings, item_id)
    if not item:
        raise GenerationError("生成项不存在", code="not_found", status=404)
    if item.get("submit_state") != "not_submitted":
        raise GenerationError("仅未提交项允许手动重试", code="retry_not_allowed", status=409)
    mode = str((item.get("batch") or {}).get("mode") or "simulated")
    if mode == "live":
        try:
            _live_item_preflight(settings, item)
        except GenerationError as exc:
            raise GenerationError(str(exc), code=exc.code, status=exc.status, details=exc.details) from exc
    with db.get_conn(settings) as conn:
        cur = conn.execute(
            "UPDATE generation_items SET submit_state='intent_recorded', remote_state='none', "
            "dispatch_attempt=0, dispatched_at=NULL, cancel_requested=0, error_code=NULL, "
            "safe_error_message=NULL, finished_at=NULL, updated_at=? "
            "WHERE id=? AND submit_state='not_submitted'",
            (_now(), item_id),
        )
        conn.commit()
        if cur.rowcount != 1:
            raise GenerationError("任务状态已变化，无法重试", code="retry_not_allowed", status=409)
    _clear_poll_state(settings, item_id)
    _event(
        settings, item_id=item_id, batch_id=item.get("batch_id"), event_type="retry_requested",
        message="用户手动重试未提交任务；将使用原确认快照重新校验后提交",
    )
    return _item_public(settings, _load_item_internal(settings, item_id) or item, detail=True)


def cancel_item(settings: Settings, item_id: str) -> dict[str, Any]:
    item = _load_item_internal(settings, item_id)
    if not item:
        raise GenerationError("生成项不存在", code="not_found", status=404)
    if item.get("quality_state") == "passed":
        raise GenerationError("已完成项不可取消", code="already_finished", status=409)
    if item.get("submit_state") == "not_submitted":
        _update_item(
            settings, item_id, submit_state="cancelled", remote_state="cancelled",
            error_code=None, safe_error_message=None, finished_at=_now(),
        )
        _event(settings, item_id=item_id, batch_id=item.get("batch_id"), event_type="cancelled", message="未提交任务已取消，未发出任何请求")
        return _item_public(settings, _load_item_internal(settings, item_id) or item, detail=True)
    if item.get("submit_state") == "intent_recorded" and int(item.get("dispatch_attempt") or 0) == 0:
        _update_item(
            settings, item_id, submit_state="cancelled", remote_state="cancelled",
            error_code=None, safe_error_message=None, finished_at=_now(),
        )
        _event(settings, item_id=item_id, batch_id=item.get("batch_id"), event_type="cancelled", message="提交前取消，未发出任何请求")
        return _item_public(settings, _load_item_internal(settings, item_id) or item, detail=True)
    if item.get("submit_state") == "unknown":
        raise GenerationError("提交结果未知，不能伪造已取消；请先人工核对", code="unknown_cannot_cancel", status=409)
    if item.get("submit_state") == "cancelled" or item.get("remote_state") == "cancelled":
        return _item_public(settings, item, detail=True)
    _update_item(settings, item_id, cancel_requested=1)
    _save_poll_state(settings, item_id, {"attempts": 0, "next_poll_epoch": 0, "paused_reason": "cancel_requested"})
    remote = _remote_ref(settings, item_id)
    if remote.get("remote_id") and item.get("batch", {}).get("mode") == "simulated":
        state = SimulatedTransport().cancel(str(remote["remote_id"]), remote.get("status_locator_private"))
        if state.get("state") == "cancelled":
            _update_item(settings, item_id, remote_state="cancelled", finished_at=_now())
            _clear_poll_state(settings, item_id)
    _event(settings, item_id=item_id, batch_id=item.get("batch_id"), event_type="cancel_requested", message="已请求取消；最终状态以远端为准")
    return _item_public(settings, _load_item_internal(settings, item_id) or item, detail=True)


def list_item_events(settings: Settings, item_id: str) -> list[dict[str, Any]]:
    with db.get_conn(settings) as conn:
        rows = conn.execute("SELECT * FROM generation_events WHERE item_id=? ORDER BY id ASC", (item_id,)).fetchall()
    result = []
    for row in rows:
        item = dict(row)
        item["data"] = _sanitize_public(json.loads(item.pop("data_json", "{}") or "{}"))
        result.append(item)
    return result


def list_batch_events(settings: Settings, batch_id: str) -> list[dict[str, Any]]:
    with db.get_conn(settings) as conn:
        rows = conn.execute("SELECT * FROM generation_events WHERE batch_id=? ORDER BY id ASC", (batch_id,)).fetchall()
    result = []
    for row in rows:
        item = dict(row)
        item["data"] = _sanitize_public(json.loads(item.pop("data_json", "{}") or "{}"))
        result.append(item)
    return result


class GenerationRunner:
    """Background reconciliation loop separate from the local Blender job queue."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="was-generation-runner", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=3.0)
        self._thread = None

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                process_pending(self.settings, limit=12)
            except Exception:  # noqa: BLE001
                pass
            # Per-item exponential backoff prevents remote polling storms; the
            # runner only wakes periodically to discover new intents/cancels.
            self._stop.wait(1.0)
