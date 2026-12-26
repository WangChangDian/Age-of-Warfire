# P4 生成 Provider / 付费闸门 / 恢复：`api.py` 接线契约

> 本契约对应 P4 模块整改（SUP2-06）。本轮仅修改 P4 后端模块、资源契约与定向测试，**未修改 `api.py`、`pipeline.py` 或前端**。主代理按本文件接线即可，不需要重写生成逻辑。
>
> 硬约束：`ARK_API_KEY`、`FAL_KEY` 只允许从服务进程环境读取；不得出现在请求体、SQLite、确认快照、事件日志、错误信息或 API 响应中。开发与自动测试不得发起真实计费调用。

## 1. 接口总览

```text
POST /api/generation/preview
POST /api/generation/confirmations        # 新端点：生成一次性 nonce + 快照
POST /api/generation/batches              # 扩展：live 必须带 nonce + fingerprint
POST /api/generation/items/{item_id}/retry # 新端点：仅重试 not_submitted
POST /api/generation/items/{item_id}/cancel # 已存在；现在支持未提交/已接受任务
```

模拟模式（`mode="simulated"`）保持旧请求兼容，不要求 nonce，也不发起网络或计费请求。真实计费模式（`mode="live"`）必须经过「live 预览 → 服务端 confirmations → 提交 nonce/fingerprint」；**`live_confirmed=true` 单独不构成授权**，只会得到 `403 live_confirmation_required`。

## 2. Helper 函数签名（`generation.py`）

```python
preview_generation(
    settings: Settings,
    *,
    group_ids: list[str] | None = None,
    mode: str = "simulated",                    # "simulated" | "live"
) -> dict[str, Any]

create_confirmation(
    settings: Settings,
    *,
    group_ids: list[str] | None = None,
    mode: str = "simulated",                    # live 付费调用传 "live"
    idempotency_key: str,                       # 8..240 字符
    manifest_hash: str,                         # 必须等于 live preview_hash
    live_confirmed: bool = False,               # live 必须为 True（用户当次确认）
    ttl_seconds: int = 300,                     # 1..900
) -> dict[str, Any]

create_batch(
    settings: Settings,
    *,
    idempotency_key: str,
    manifest_hash: str,
    mode: str = "simulated",
    group_ids: list[str] | None = None,
    live_confirmed: bool = False,               # 仅兼容旧调用；不能授权 live
    confirmation_nonce: str | None = None,      # live 必填
    confirmation_fingerprint: str | None = None,# live 必填
) -> dict[str, Any]

retry_item(settings: Settings, item_id: str) -> dict[str, Any]
cancel_item(settings: Settings, item_id: str) -> dict[str, Any]
```

`GenerationError` 及 `ConfirmationStoreError` 均带 `code`、`status`、可选 `details`；现有 `api._raise_generation` 可直接映射为 HTTP 4xx。

## 3. `POST /api/generation/preview`

### 请求体（Pydantic 建议）

```python
class GenerationPreviewBody(BaseModel):
    group_ids: list[str] | None = None
    mode: Literal["simulated", "live"] = "simulated"
```

### 路由接线

```python
return generation.preview_generation(
    settings,
    group_ids=body.group_ids,
    mode=body.mode,
)
```

### 响应字段

保留现有字段：`contract_version`、`contract_sha256`、`default_mode`、`preview_hash`、`groups`、`selected_group_count`、`ready_group_count`、`blocked_group_count`、`total_images`、`output_count`、`can_submit`、`blocked_groups`、`prompt_and_draft_preserved`。

新增/扩展字段：

- `mode`: `"simulated"` 或 `"live"`。
- `confirmation_ready`: 请求无阻断且 live 闸门可用。
- `live_gate_available`: live 模式下的闸门布尔值；simulated 固定为 `true`。
- `confirmation_fingerprint`: 聚合快照指纹，供审计/调试；真正提交仍以 confirmations 返回的 nonce 为准。
- `confirmation_snapshot`: 聚合快照：
  - `schema_version`, `mode`, `group_ids`, `contract_sha256`, `paid`, `preview_hash`, `complete`, `request_fingerprint`
  - `gate`: `{required, available, groups:[live_gate_status...]}`
  - `snapshots`: 每个组的完整请求快照。

每个组快照至少包含：

```json
{
  "group_id": "gen_...",
  "provider_id": "rodin|trellis|ark_hyper3d",
  "provider": "fal|volcengine-ark",
  "model": "rodin",
  "model_id": "rodin",
  "request_model": "fal-ai/hyper3d/rodin/v2",
  "endpoint_id": "fal-ai/hyper3d/rodin/v2",
  "endpoint_url": "https://queue.fal.run/fal-ai/hyper3d/rodin/v2",
  "api_base": "https://queue.fal.run",
  "request_body_sha256": "<canonical JSON SHA-256>",
  "references": [
    {
      "id": "ref_...",
      "position": 0,
      "sha256": "<image SHA-256>",
      "mime": "image/png",
      "bytes": 1234,
      "source_kind": "upload|url",
      "source_url_sha256": null
    }
  ],
  "mode": "live",
  "paid": true,
  "cost_mode": "per_call",
  "cost": {
    "billing_mode": "per_call",
    "billable": true,
    "currency": "USD",
    "estimated_amount": 0.4,
    "maximum": 0.4,
    "forbidden_options": ["HighPack"],
    "note": "..."
  },
  "contract_sha256": "<provider contract set hash>",
  "provider_contract_sha256": "<provider entry hash>",
  "request_fingerprint": "<request identity hash>",
  "gate": {
    "gate_env": "WAS_ALLOW_PAID_GENERATION",
    "gate_open": true,
    "stop_switch": false,
    "credentials_present": {"FAL_KEY": true},
    "missing_credentials": [],
    "transport_enabled": true,
    "supported_live_upload_modes": ["https_url", "data_url_unverified"],
    "available": true,
    "reason_code": "available",
    "reason": "..."
  }
}
```

说明：`request_body_sha256` 是**完整请求体 canonical JSON** 的 SHA-256（FAL 的 fixed 字段、图片 URL/data URL、prompt、TAPose；Ark 的 model/content），快照不返回完整请求体，避免泄漏大体积参考图 data URL。`source_url` 原文不入快照，只保存哈希。

### 错误码（4xx）

- `invalid_mode` `400`：模式不是 `simulated|live`。
- `not_found` `404`：`group_ids` 中的资产组不存在。
- 请求/闸门阻断返回 `200`，通过 `can_submit=false`、`blocked_groups`、各组 `blockers` 和 `gate.reason_code` 表达；不得用 200 伪造 `can_submit=true`。

## 4. `POST /api/generation/confirmations`（confirm / nonce 端点）

### 请求体（Pydantic 建议）

```python
class GenerationConfirmationBody(BaseModel):
    group_ids: list[str] | None = None
    mode: Literal["simulated", "live"] = "live"
    idempotency_key: str = Field(min_length=8, max_length=240)
    manifest_hash: str = Field(min_length=16)
    live_confirmed: bool = False
    ttl_seconds: int = Field(default=300, ge=1, le=900)
```

### 路由接线

```python
return generation.create_confirmation(
    settings,
    group_ids=body.group_ids,
    mode=body.mode,
    idempotency_key=body.idempotency_key,
    manifest_hash=body.manifest_hash,
    live_confirmed=body.live_confirmed,
    ttl_seconds=body.ttl_seconds,
)
```

### 响应字段

```json
{
  "confirmation_nonce": "<opaque URL-safe 32+ chars>",
  "confirmation_fingerprint": "<aggregate snapshot fingerprint>",
  "expires_at": "2026-12-26T00:05:00Z",
  "expires_in_seconds": 300,
  "mode": "live",
  "idempotency_key": "idem-...",
  "manifest_hash": "<preview_hash>",
  "preview_hash": "<preview_hash>",
  "group_ids": ["gen_..."],
  "gate": {"required": true, "available": true, "groups": []},
  "snapshot": {"...": "同 preview.confirmation_snapshot"}
}
```

服务端行为：

1. 重新执行 preview，并核对 `manifest_hash` 与当前 `preview_hash` 一致。
2. live 模式下必须 `live_confirmed=true` 且 `live_gate_available=true`，并限制本次 1 个资产组。
3. 生成随机 nonce，连同快照、请求绑定（mode/group_ids/idempotency_key/manifest_hash）写入工作区 `generation/confirmations/<nonce>.json`（权限 0600，默认 TTL 300s）。
4. nonce 一次性使用；提交批次时原子消费。过期、重复、fingerprint/绑定不匹配均在创建批次前拒绝。
5. 响应不包含 Provider key；`snapshot` 只包含上述公开字段。

### 错误码（4xx）

- `invalid_idempotency` `400`
- `invalid_manifest_hash` `400`
- `invalid_mode` `400`
- `confirmation_ttl_invalid` `400`
- `not_found` `404`（组不存在）
- `no_groups` `409`
- `manifest_changed` `409`（调用方使用旧预览 hash）
- `blocked_groups` `409`（请求校验失败，`details` 为阻断项）
- `live_confirmation_required` `403`（live 未传 `live_confirmed=true`）
- `live_group_limit` `403`（live 一次超过 1 组）
- `live_blocked` `403`（无 key、闸门关闭、transport 未启用、上传模式未启用；`details.gate` 提供凭证存在性布尔值和原因码，不返回密钥）

## 5. `POST /api/generation/batches`（执行端点扩展）

### 请求体（Pydantic 建议）

```python
class GenerationBatchBody(BaseModel):
    idempotency_key: str = Field(min_length=8, max_length=240)
    manifest_hash: str = Field(min_length=16)
    mode: Literal["simulated", "live"] = "simulated"
    group_ids: list[str] | None = None
    live_confirmed: bool = False                 # 保留兼容，但永不作为 live 授权依据
    confirmation_nonce: str | None = None
    confirmation_fingerprint: str | None = None
```

### 路由接线

```python
return generation.create_batch(
    settings,
    idempotency_key=body.idempotency_key,
    manifest_hash=body.manifest_hash,
    mode=body.mode,
    group_ids=body.group_ids,
    live_confirmed=body.live_confirmed,
    confirmation_nonce=body.confirmation_nonce,
    confirmation_fingerprint=body.confirmation_fingerprint,
)
```

### 执行前检查顺序

1. 同 `idempotency_key` 已存在时返回原批次（不重复提交、不重复消费）。
2. 检查 `manifest_hash`、`group_ids`、阻断项和 live 单组限制。
3. **live 必须同时提供 `confirmation_nonce` 与 `confirmation_fingerprint`**；缺少一个或只给 `live_confirmed=true` 返回 `403 live_confirmation_required`（闸门本身关闭时返回 `403 live_blocked`）。
4. 服务端读取并校验 nonce：存在、未使用、未撤销、未过期、fingerprint 匹配、绑定字段匹配。
5. 从当前 `generation_providers.json`、运行环境 endpoint 覆盖、当前资产组和参考图文件重新构造完整请求快照；比较 provider、api_base、endpoint_id/URL、model、请求体 canonical hash、参考图 SHA、成本模式、contract hash、provider contract hash。任何差异返回 `409 confirmation_drift`（`details.changed_fields` 列出字段），**不消费 nonce、不创建批次、不发网络**。
6. 重新检查 live gate/停止开关；关闭返回 `403 live_gate_closed`。闸门关闭不会把任务写成 `unknown`。
7. 原子消费 nonce 后创建批次与条目；`request_snapshot_json` 保存该组确认快照供后台 Worker 再次核对。
8. Worker 真正 `submit` 前再次执行第 5/6 步；配置/端点/模型/请求体/图片漂移仍会拒绝发送。

### 错误码（4xx）

- `invalid_idempotency` / `invalid_manifest_hash` / `invalid_mode` / `invalid_confirmation` `400`
- `live_confirmation_required` `403`（live 无 nonce，或仅传 `live_confirmed=true`）
- `live_blocked` `403`（旧式 live 调用且闸门未满足）
- `live_group_limit` `403`
- `live_gate_closed` `403`（确认后 key/闸门/停止开关变化）
- `confirmation_not_found` / `confirmation_corrupt` / `confirmation_used` / `confirmation_revoked` / `confirmation_expired` `409`
- `confirmation_mismatch` `409`（提交的 fingerprint 不匹配）
- `confirmation_binding_mismatch` `409`（idempotency_key / group_ids / manifest_hash / mode 不符）
- `confirmation_drift` `409`（Provider 配置、endpoint、api_base、model、完整请求体、图片或 contract hash 漂移）
- `manifest_changed` / `blocked_groups` / `no_groups` `409`
- `not_found` `404`

## 6. `POST /api/generation/items/{item_id}/retry`（新端点）

```python
return generation.retry_item(settings, item_id)
```

- 仅允许 `submit_state="not_submitted"` 的条目（例如缺少 `ARK_API_KEY`/`FAL_KEY`、transport 未启用、重启时尚未发送）。
- 重试前重新校验 live gate 与确认快照；通过后把条目重置为 `intent_recorded`、`dispatch_attempt=0`，由 Worker 用原确认快照重新校验并最多发送一次。
- `unknown`（提交结果未知）严禁自动或手动重发；`retry_not_allowed` `409`。
- 返回条目公共视图，含 `display_state`（`未提交（可重试）` → `待提交`）。

错误码：`not_found` `404`、`retry_not_allowed` `409`、`live_blocked`/`credential_missing`/`transport_disabled`/`stop_switch`/`live_gate_closed` `403`、`confirmation_drift`/`confirmation_missing` `409`。

## 7. 取消与恢复语义（现有端点的行为更新）

- `POST /api/generation/items/{item_id}/cancel`：
  - `not_submitted` 或 `intent_recorded` 且 `dispatch_attempt=0`：直接转为 `cancelled`，不发请求。
  - `accepted`：设置 `cancel_requested=1`，清除轮询退避使 Worker 尽快处理；FAL 通过 `PUT /requests/{id}/cancel` 取消，Ark 无有效取消接口时保留任务 ID 并继续只读查询。
  - `unknown`：仍拒绝 `409 unknown_cannot_cancel`，不得伪造已取消。
- 后台轮询：
  - 状态查询指数退避：`1s, 2s, 4s, 8s, 16s, 30s`（上限 30s），轮询状态持久化在 SQLite settings（无敏感信息）。
  - 已 `accepted` 的条目在每次状态查询前复核 live gate/停止开关（`WAS_ALLOW_PAID_GENERATION=1` 与 `WAS_PAID_GENERATION_STOP=1` 或 `settings["paid_generation_stop"]/["queue_paused"]`）；关闭时停止查询、保留远端 `remote_id`，`error_code` 记录 `live_gate_closed`/`stop_switch`/`credential_missing`/`transport_disabled`，显示为「轮询已暂停」。
  - `GenerationRunner` 仅按 1 秒检查本地到期任务，不对远端执行 0.35 秒空转；每项的实际远端查询由上述退避控制。
- 未提交状态：
  - 缺少 `ARK_API_KEY`/`FAL_KEY`、transport 未启用、配置漂移或重启时尚未发送，写 `submit_state="not_submitted"`（不是 `unknown`），`dispatch_attempt=0`，可取消/重试。
  - 只有 `dispatching` 或 `intent_recorded` 且 `dispatch_attempt>0` 的崩溃恢复写 `unknown`；`unknown` 永不自动重发。

## 8. Provider 能力与价格边界（`resources/generation_providers.json`）

- `rodin`（fal 队列）：`https://queue.fal.run` + `fal-ai/hyper3d/rodin/v2`，1–5 张参考图，`input_image_urls` 列表，prompt ≤1024，TAPose 可选；固定字段 `geometry_file_format=glb`、`material=PBR`、`quality_mesh_option=20K Triangle`；结果路径 `model_mesh.url`；`pricing.maximum=$0.40`，禁用 `HighPack`。
- `trellis`（fal 队列）：`https://queue.fal.run` + `fal-ai/trellis-2`，1 张参考图，`image_url` 标量，不支持 prompt/pose；固定 `resolution=512`、`decimation_target=40000`、`texture_size=1024`；结果路径 `model_glb.url`；512/1024/1536 价档 $0.25/$0.30/$0.35，`maximum=$0.35`。
- `ark_hyper3d`（火山方舟）：保留 `ep-20261226002922-4wkgv` 与现有 `POST https://ark.cn-beijing.volces.com/api/v3/contents/generations/tasks` 契约；`model + content(text + image_url)`；只需 `ARK_API_KEY` 环境变量。
- 所有 Provider 均只声明「参考图→静态 GLB」付费操作，`auto_resubmit=false`；`data_url_unverified` 明确标注本地上传 data URL 兼容性未真实计费实测。
- FAL 传输使用 `Authorization: Key <FAL_KEY>`，Ark 使用 `Authorization: Bearer <ARK_API_KEY>`；查询/结果/取消 URL 始终由 `api_base + endpoint + remote_id` 推导，不信任数据库/调用方传入的 locator；结果下载不带任何授权头，并执行 HTTPS 公网 SSRF 校验与大小上限。

## 9. 仍待主代理接线/验证

1. 在 `api.py` 增加 `GenerationPreviewBody.mode`、`GenerationConfirmationBody`、`GenerationBatchBody.confirmation_nonce/confirmation_fingerprint`，并注册 `/generation/confirmations` 与 `/generation/items/{item_id}/retry`。
2. 前端 live 流程改为：选 `mode=live` 预览 → 调 confirmations 获取 nonce/fingerprint → 提交批次带两者；显示 `gate.reason_code`、`estimated_amount/maximum` 与 `confirmation_drift`/`live_gate_closed` 中文提示。不要在前端拼 shell，也不要把 key 送到前端。
3. 人工真实单件调用只有在用户主动确认、运行环境存在 key 且 `WAS_ALLOW_PAID_GENERATION=1` 时进行；自动测试保持 fake transport 与无真实网络。
4. FAL 的本地 data URL 兼容性、真实价格/许可条款与真实结果字段仍需有授权的线上单件验收；未实测前继续保持 `unverified` 标记并默认 simulated。
