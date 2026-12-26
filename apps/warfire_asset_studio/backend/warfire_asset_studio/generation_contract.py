"""P4 provider capability contract and request validation.

Only static model generation is representable here. The module never performs
network I/O and never persists credentials. Provider endpoints are constrained
to the capability file; callers cannot inject arbitrary URLs.
"""
from __future__ import annotations

import base64
import hashlib
import ipaddress
import json
import os
import re
import urllib.parse
from pathlib import Path
from typing import Any

from .config import Settings

ALLOWED_PAID_MODES = ("image_to_static_glb", "multi_image_to_static_glb")
ALLOWED_LIVE_UPLOAD_MODES = {"data_url_unverified", "https_url"}
PAID_GATE_STOP_ENV = "WAS_PAID_GENERATION_STOP"
_IMPLEMENTED_PROVIDERS = {"volcengine-ark", "fal"}
_FAL_ENDPOINT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{1,240}$")


class GenerationValidationError(ValueError):
    def __init__(self, message: str, *, code: str = "generation_invalid", status: int = 400):
        super().__init__(message)
        self.code = code
        self.status = status


def _json_bytes(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def canonical_sha256(value: Any) -> str:
    return hashlib.sha256(_json_bytes(value)).hexdigest()


def _read_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def _truthy_env(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in {"1", "true", "yes", "on"}


def _https_base(value: str) -> bool:
    parsed = urllib.parse.urlsplit(str(value or "").strip())
    return parsed.scheme == "https" and bool(parsed.hostname) and not parsed.username and not parsed.password


def _valid_fal_endpoint(value: str) -> bool:
    text = str(value or "").strip().strip("/")
    return bool(_FAL_ENDPOINT_RE.fullmatch(text)) and ".." not in text.split("/") and "://" not in text


def _provider_endpoint_url(provider: dict[str, Any]) -> str:
    api_base = str(provider.get("api_base") or "").strip().rstrip("/")
    if not _https_base(api_base):
        return ""
    if provider.get("provider") == "fal":
        endpoint = str(provider.get("endpoint") or "").strip().strip("/")
        return f"{api_base}/{endpoint}" if _valid_fal_endpoint(endpoint) else ""
    return api_base


def _normalise_live_modes(provider: dict[str, Any]) -> list[str]:
    raw: list[str] = []
    explicit = provider.get("live_upload_modes")
    if isinstance(explicit, list):
        raw.extend(str(item) for item in explicit)
    primary = str(provider.get("live_upload_mode") or "")
    if primary and primary != "unsupported_in_local_app":
        raw.append(primary)
    result: list[str] = []
    for mode in raw:
        if mode in ALLOWED_LIVE_UPLOAD_MODES and mode not in result:
            result.append(mode)
    return result


def supported_live_upload_modes(provider: dict[str, Any]) -> list[str]:
    return _normalise_live_modes(provider)


def load_provider_contract(settings: Settings) -> dict[str, Any]:
    handoff = _read_json(settings.handoff_root / "contracts" / "generation.json")
    local = _read_json(settings.app_root / "resources" / "generation_providers.json")
    providers: dict[str, dict[str, Any]] = {}

    # Handoff fal capabilities remain the fallback if the local capability file
    # is incomplete. Local entries below override/merge field-by-field.
    for model_id, model in (handoff.get("models") or {}).items():
        if not isinstance(model, dict):
            continue
        endpoint = str(model.get("endpoint") or "").strip().strip("/")
        image_field = str(model.get("image_field") or "input_image_urls")
        max_images = max(1, int(model.get("max", 1)))
        modes = ["image_to_static_glb"]
        if max_images > 1:
            modes.append("multi_image_to_static_glb")
        providers[model_id] = {
            "id": model_id,
            "label": "Rodin v2" if model_id == "rodin" else ("TRELLIS.2（线上）" if model_id == "trellis" else model_id),
            "provider": "fal",
            "endpoint": endpoint,
            "endpoint_id": endpoint,
            "api_base": "https://queue.fal.run",
            "model": endpoint,
            "image_field": image_field,
            "image_field_mode": "scalar" if image_field in {"image_url", "input_image"} else "list",
            "min_images": max(1, int(model.get("min", 1))),
            "max_images": max_images,
            "prompt_limit": int(model.get("prompt_limit", 0)),
            "prompt_required": bool(model.get("prompt_required", False)),
            "supports_pose": model_id == "rodin",
            "fixed": dict(model.get("fixed") or {}),
            "result_path": str(model.get("result") or ""),
            "live_env_keys": ["FAL_KEY"],
            "live_upload_mode": "unsupported_in_local_app",
            "live_upload_modes": [],
            "supported_reference_sources": [],
            "transport_enabled": True,
            "modes": modes,
            "note": "与交接包 contracts/generation.json 保持一致；真实调用默认关闭。",
        }

    for model_id, raw in (local.get("providers") or {}).items():
        if not isinstance(raw, dict):
            continue
        item = dict(providers.get(model_id) or {})
        item.update(raw)
        item["id"] = model_id
        item.setdefault("label", model_id)
        item.setdefault("supports_pose", False)
        provider_name = str(item.get("provider") or "")
        endpoint = str(item.get("endpoint") or item.get("endpoint_id") or "").strip().strip("/")
        api_base = str(item.get("api_base") or item.get("base_url") or "").strip().rstrip("/")
        item["endpoint"] = endpoint
        item["endpoint_id"] = str(item.get("endpoint_id") or endpoint)
        item["api_base"] = api_base
        item["model"] = str(item.get("model") or (endpoint if provider_name == "fal" else item["endpoint_id"]) or "")
        if provider_name == "fal":
            item.setdefault("image_field_mode", "scalar" if item.get("image_field") in {"image_url", "input_image"} else "list")
            item.setdefault("result_path", "model_glb.url" if model_id == "trellis" else "model_mesh.url")
        if not item.get("live_env_keys"):
            if provider_name == "volcengine-ark":
                item["live_env_keys"] = ["ARK_API_KEY"]
            elif provider_name == "fal":
                item["live_env_keys"] = ["FAL_KEY"]
            else:
                item["live_env_keys"] = []
        if isinstance(item.get("live_upload_modes"), list):
            item["live_upload_modes"] = [
                str(mode) for mode in item["live_upload_modes"] if str(mode) in ALLOWED_LIVE_UPLOAD_MODES
            ]
        else:
            primary = str(item.get("live_upload_mode") or "")
            item["live_upload_modes"] = [primary] if primary in ALLOWED_LIVE_UPLOAD_MODES else []
        if not item.get("live_upload_mode") and item["live_upload_modes"]:
            item["live_upload_mode"] = item["live_upload_modes"][0]
        if "transport_enabled" in raw:
            item["transport_enabled"] = bool(raw.get("transport_enabled"))
        else:
            item["transport_enabled"] = provider_name in _IMPLEMENTED_PROVIDERS and bool(api_base)
        # The product budget permits only reference-image -> static GLB as a
        # paid operation. Never let stale config resurrect text-to-3D or any
        # downstream paid operation.
        item["min_images"] = max(1, int(item.get("min_images", 1)))
        item["max_images"] = max(item["min_images"], int(item.get("max_images", 1)))
        raw_modes = item.get("modes") if isinstance(item.get("modes"), list) else []
        modes = [str(mode) for mode in raw_modes if str(mode) in ALLOWED_PAID_MODES]
        if not modes:
            modes = ["image_to_static_glb"]
            if item["max_images"] > 1:
                modes.append("multi_image_to_static_glb")
        item["modes"] = modes
        providers[model_id] = item

    return {
        "schema_version": int(local.get("schema_version") or 1),
        "default_mode": str(local.get("default_mode") or "simulated"),
        "paid_operation": str(handoff.get("paid_operation") or local.get("paid_operation") or "static_model_generation_only"),
        "auto_resubmit": False,
        "live_gate_env": str(local.get("live_gate_env") or "WAS_ALLOW_PAID_GENERATION"),
        "providers": providers,
        "handoff_contract": handoff,
        "local_contract": local,
    }


def contract_hash(contract: dict[str, Any]) -> str:
    public = {
        "schema_version": contract.get("schema_version"),
        "default_mode": contract.get("default_mode"),
        "paid_operation": contract.get("paid_operation"),
        "auto_resubmit": False,
        "live_gate_env": contract.get("live_gate_env"),
        "providers": contract.get("providers") or {},
    }
    return canonical_sha256(public)


def provider_contract_hash(provider: dict[str, Any]) -> str:
    return canonical_sha256(provider)


def credential_presence(provider: dict[str, Any]) -> dict[str, bool]:
    """Report only presence, never credential values."""
    keys = [str(k) for k in (provider.get("live_env_keys") or [])]
    # Keyring lookup is intentionally not used in automated tests; env is the
    # supported developer interface. A future keyring adapter must return bool only.
    return {key: bool(os.environ.get(key, "").strip()) for key in keys}


def live_gate_status(
    contract: dict[str, Any],
    provider: dict[str, Any],
    *,
    manual_stop: bool = False,
) -> dict[str, Any]:
    """Return a credential-free snapshot of every live-generation gate."""
    gate_env = str(contract.get("live_gate_env") or "WAS_ALLOW_PAID_GENERATION")
    gate_open = os.environ.get(gate_env, "").strip() == "1"
    stop_switch = bool(manual_stop or _truthy_env(PAID_GATE_STOP_ENV))
    credentials = credential_presence(provider)
    missing = [name for name, present in credentials.items() if not present]
    modes = supported_live_upload_modes(provider)
    provider_name = str(provider.get("provider") or "")
    transport_enabled = bool(provider.get("transport_enabled", provider_name in _IMPLEMENTED_PROVIDERS))
    endpoint_ok = _provider_endpoint_url(provider) != ""
    if provider_name == "volcengine-ark":
        endpoint_ok = endpoint_ok and bool(str(provider.get("endpoint_id") or "").strip())
    elif provider_name == "fal":
        endpoint_ok = endpoint_ok and _valid_fal_endpoint(str(provider.get("endpoint") or ""))

    if stop_switch:
        available, code, reason = False, "stop_switch", "付费生成停止开关已启用，已停止提交与远端查询"
    elif not gate_open:
        available, code, reason = False, "live_gate_closed", f"付费真实调用默认关闭：需要显式设置 {gate_env}=1 并由用户当次确认"
    elif missing:
        available, code, reason = False, "credential_missing", f"缺少运行环境凭据：{'、'.join(missing)}"
    elif not transport_enabled:
        available, code, reason = False, "transport_disabled", "该 Provider 的真实传输未启用；请使用本地模拟"
    elif not endpoint_ok:
        available, code, reason = False, "transport_config_invalid", "Provider 的 API 基址或端点配置非法/缺失"
    elif not modes:
        available, code, reason = False, "live_upload_unsupported", "该 Provider 的参考图上传适配未启用；请使用本地模拟"
    else:
        available, code, reason = True, "available", "真实调用已满足环境门槛（仍未执行；需用户当次确认）"

    return {
        "gate_env": gate_env,
        "gate_open": gate_open,
        "stop_switch": stop_switch,
        "credentials_present": credentials,
        "missing_credentials": missing,
        "transport_enabled": transport_enabled,
        "supported_live_upload_modes": modes,
        "available": available,
        "reason_code": code,
        "reason": reason,
    }


def live_available(
    contract: dict[str, Any],
    provider: dict[str, Any],
    *,
    manual_stop: bool = False,
) -> tuple[bool, str]:
    status = live_gate_status(contract, provider, manual_stop=manual_stop)
    return bool(status["available"]), str(status["reason"])


def public_capabilities(settings: Settings) -> dict[str, Any]:
    contract = load_provider_contract(settings)
    providers = []
    for model_id, raw in contract["providers"].items():
        provider = dict(raw)
        gate = live_gate_status(contract, provider)
        provider["credential_presence"] = gate["credentials_present"]
        provider["live_gate"] = gate
        provider["live_available"] = bool(gate["available"])
        provider["live_block_reason"] = "" if gate["available"] else gate["reason"]
        modes = list(gate["supported_live_upload_modes"])
        provider["live_supported"] = bool(gate["transport_enabled"] and modes)
        primary_mode = str(provider.get("live_upload_mode") or "")
        provider["live_validation"] = (
            "unverified_upload" if "data_url_unverified" in modes
            else ("contract_only" if primary_mode == "https_url" and modes else "not_supported")
        )
        provider["allowed_operations"] = list(provider.get("modes") or [])
        # Never expose environment names that imply secret values; names themselves are safe.
        providers.append(provider)
    return {
        "schema_version": contract["schema_version"],
        "contract_sha256": contract_hash(contract),
        "default_mode": contract["default_mode"],
        "paid_operation": contract["paid_operation"],
        "auto_resubmit": False,
        "paid_cloud_enabled": False,
        "live_gate_env": contract["live_gate_env"],
        "providers": sorted(providers, key=lambda x: (x["provider"] != "volcengine-ark", x["id"])),
        "policy": {
            "only_static_model_generation": True,
            "downstream_paid_operations_forbidden": ["retopology", "texture_repair", "rigging", "motion", "rendering", "assistant", "storage"],
            "development_and_tests_no_real_calls": True,
        },
    }


def _validate_group(provider: dict[str, Any], group: dict[str, Any], refs: list[dict[str, Any]]) -> None:
    image_count = len(refs)
    min_images = int(provider.get("min_images", 1))
    max_images = int(provider.get("max_images", 1))
    if image_count < 1:
        raise GenerationValidationError(
            "仅允许参考图生成静态 GLB；纯文字生成不属于可收费操作",
            code="image_required",
        )
    modes = [str(mode) for mode in (provider.get("modes") or []) if str(mode) in ALLOWED_PAID_MODES]
    if not modes:
        raise GenerationValidationError("该 Provider 未声明任何允许的付费静态建模模式", code="provider_operation_forbidden")
    required_mode = "image_to_static_glb" if image_count == 1 else "multi_image_to_static_glb"
    if required_mode not in modes:
        raise GenerationValidationError(
            f"{provider.get('label', provider.get('id'))} 不支持当前图片数量对应的图生静态 GLB 模式",
            code="provider_mode_incompatible",
        )
    if image_count < min_images or image_count > max_images:
        raise GenerationValidationError(
            f"{provider.get('label', provider.get('id'))} 需要 {min_images}–{max_images} 张参考图，当前 {image_count} 张",
            code="image_count_incompatible",
        )
    prompt = str(group.get("prompt") or "").strip()
    limit = int(provider.get("prompt_limit", 0))
    if provider.get("prompt_required") and not prompt:
        raise GenerationValidationError(f"{provider.get('label')} 需要文字提示词", code="prompt_required")
    if limit <= 0 and prompt:
        raise GenerationValidationError(f"{provider.get('label')} 不支持提示词；请清空或切换 Provider（草稿已保留）", code="prompt_incompatible")
    if limit > 0 and len(prompt) > limit:
        raise GenerationValidationError(f"提示词超过 {limit} 字符上限（当前 {len(prompt)}）", code="prompt_too_long")
    if bool(group.get("pose_enabled")) and not bool(provider.get("supports_pose")):
        raise GenerationValidationError(f"{provider.get('label')} 不支持姿势开关；请关闭姿势或切换 Provider（草稿已保留）", code="pose_incompatible")
    if group.get("target_kind") not in {None, "", "static", "building", "equipment", "mount", "environment"}:
        raise GenerationValidationError("仅允许生成静态模型目标", code="target_incompatible")
    if group.get("operation") not in {None, "", provider.get("id"), "static_model_generation"}:
        raise GenerationValidationError("该 Provider 只允许静态模型生成操作", code="operation_forbidden")


def _validate_public_source_url(url: str) -> str:
    parsed = urllib.parse.urlsplit(str(url or "").strip())
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise GenerationValidationError(
            "参考图源地址必须为不含凭据的 HTTPS 公共地址",
            code="reference_public_url_invalid",
            status=409,
        )
    try:
        address = ipaddress.ip_address(parsed.hostname)
    except ValueError:
        address = None
    if address is not None and not address.is_global:
        raise GenerationValidationError(
            "参考图源地址不得指向回环或私网地址",
            code="reference_public_url_invalid",
            status=409,
        )
    return str(url).strip()


def _local_ref_path(settings: Settings, ref: dict[str, Any]) -> Path:
    raw = str(ref.get("abs_path") or "").strip()
    if raw:
        return Path(raw)
    rel = str(ref.get("rel_path") or "").strip()
    if not rel:
        raise GenerationValidationError("参考图路径缺失", code="reference_missing", status=409)
    return (settings.workspace_root / rel).resolve()


def _live_image_values(
    settings: Settings,
    provider: dict[str, Any],
    refs: list[dict[str, Any]],
    *,
    simulated: bool,
) -> tuple[list[str], str]:
    values: list[str] = []
    effective_modes: set[str] = set()
    modes = supported_live_upload_modes(provider)
    for ref in refs:
        if simulated:
            values.append(f"https://assets.invalid/{ref.get('sha256')}")
            continue
        source_url = str(ref.get("source_url") or "").strip()
        if source_url:
            values.append(_validate_public_source_url(source_url))
            effective_modes.add("https_url")
        elif "data_url_unverified" in modes:
            path = _local_ref_path(settings, ref)
            if not path.is_file():
                raise GenerationValidationError("参考图文件缺失", code="reference_missing", status=409)
            encoded = base64.b64encode(path.read_bytes()).decode("ascii")
            values.append(f"data:{ref.get('mime') or 'image/png'};base64,{encoded}")
            effective_modes.add("data_url_unverified")
        elif "https_url" in modes:
            raise GenerationValidationError(
                "该 Provider 需要每张参考图提供 HTTPS 公共地址",
                code="reference_public_url_missing",
                status=409,
            )
        else:
            raise GenerationValidationError(
                "该 Provider 的本地图片上传适配未启用",
                code="live_upload_unsupported",
                status=403,
            )
    if simulated:
        live_mode = "simulated_placeholder"
    elif len(effective_modes) == 1:
        live_mode = next(iter(effective_modes))
    elif effective_modes:
        live_mode = "mixed"
    else:
        live_mode = "unsupported"
    return values, live_mode


def build_request(
    settings: Settings,
    *,
    model_id: str,
    group: dict[str, Any],
    refs: list[dict[str, Any]],
    mode: str = "simulated",
    enforce_live_gate: bool = True,
) -> dict[str, Any]:
    contract = load_provider_contract(settings)
    provider = contract["providers"].get(model_id)
    if not provider:
        raise GenerationValidationError(f"未知生成模型: {model_id}", code="unknown_provider", status=404)
    _validate_group(provider, group, refs)
    prompt = str(group.get("prompt") or "").strip()
    simulated = mode != "live"
    if not simulated and enforce_live_gate:
        ok, reason = live_available(contract, provider)
        if not ok:
            raise GenerationValidationError(reason, code="live_blocked", status=403)
    provider_name = str(provider.get("provider") or "")
    if provider_name == "fal":
        api_base = str(provider.get("api_base") or "").strip().rstrip("/")
        if not _https_base(api_base):
            raise GenerationValidationError("fal API 基址必须为 HTTPS", code="api_base_invalid", status=409)
        endpoint = str(provider.get("endpoint") or "").strip().strip("/")
        if not _valid_fal_endpoint(endpoint):
            raise GenerationValidationError("fal 模型端点缺失或非法", code="endpoint_missing", status=409)
        image_field = str(provider.get("image_field") or "input_image_urls")
        scalar = str(provider.get("image_field_mode") or "").lower() == "scalar" or image_field in {"image_url", "input_image"}
        image_values, live_upload_mode = _live_image_values(settings, provider, refs, simulated=simulated)
        body = dict(provider.get("fixed") or {})
        body[image_field] = image_values[0] if scalar else image_values
        if prompt:
            body["prompt"] = prompt
        if bool(group.get("pose_enabled")):
            body["TAPose"] = True
        return {
            "provider": provider_name,
            "model": model_id,
            "model_id": model_id,
            "endpoint": endpoint,
            "endpoint_id": endpoint,
            "api_base": api_base,
            "endpoint_url": f"{api_base}/{endpoint}",
            "body": body,
            "mode": "simulated" if simulated else "live",
            "live_upload_mode": live_upload_mode,
            "result_path": str(provider.get("result_path") or ""),
        }
    if provider_name == "volcengine-ark":
        endpoint_id = os.environ.get("WAS_ARK_ENDPOINT_ID", "").strip() or str(provider.get("endpoint_id") or "")
        if not endpoint_id:
            raise GenerationValidationError("未配置 Ark 推理接入点 ID", code="endpoint_missing", status=409)
        api_base = str(provider.get("api_base") or "").strip().rstrip("/")
        if not _https_base(api_base):
            raise GenerationValidationError("Ark API 基址必须为 HTTPS", code="api_base_invalid", status=409)
        content: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
        image_values, live_upload_mode = _live_image_values(settings, provider, refs, simulated=simulated)
        for url in image_values:
            content.append({"type": "image_url", "image_url": {"url": url}})
        body = {"model": endpoint_id, "content": content}
        return {
            "provider": provider_name,
            "model": model_id,
            "model_id": model_id,
            "endpoint_id": endpoint_id,
            "api_base": api_base,
            "endpoint_url": api_base,
            "body": body,
            "mode": "simulated" if simulated else "live",
            "live_upload_mode": live_upload_mode,
        }
    raise GenerationValidationError(f"不支持的 Provider: {provider_name}", code="provider_unsupported", status=400)


def request_fingerprint(request: dict[str, Any]) -> str:
    return canonical_sha256(request)
