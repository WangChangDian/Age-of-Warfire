# Live Preview（DUAL-MCP-01 双通道：CLI 生产 + GUI/MCP 预览）

> 状态：**IN_REVIEW**（Phase 0 最小可行性验证完成，执行者门禁评估 `PHASE0_PASS`，待 OpenCode / 项目负责人独立复核）。
> 证据：`~/.warfire/smoke/dual-mcp-mvp-20261223/`（`EVIDENCE.md`、`ROUTE_GATE.md`、`PREVIEW_USAGE.md`、`evidence/phase0_results.json`）。
> 原则：**CLI + bpy + BMesh/Geometry Nodes 永远是权威生产主线**；GUI + MCP 只做实时预览、观察、真实雕刻与视觉反馈；MCP 不得成为构建/发布强制依赖；不得用临时 GUI 修改掩盖 Python 源码缺失。

## 文件

| 文件 | 说明 |
|---|---|
| `preview_bridge.py` | 生产端快照发布 + 校验 + keep-N 清理；纯 Python 自测 `python3 tools/art_pipeline/live_preview/preview_bridge.py selftest` |
| `gui_listener.py` | GUI 内 `bpy.app.timers` 只读监听：校验 inbox 的 `vNNNN.json` → 追加到 `PREVIEW_SCENE` → 写 `outbox/gui_status.json` / `gui_loaded_vNNNN.json` / `preview_vNNNN.png` |
| `gui_preview_session.py` | GUI 启动入口：可选 `--sculpt-first-pass` + 启动 listener；写 `outbox/gui_session_info.json` |
| `sculpt_replay.py` | GUI Sculpt 笔触录制/重放（`bpy.ops.sculpt.brush_stroke` in VIEW_3D/WINDOW context）；支持独立 fresh-GUI 重放（无 MCP）与确定性顶点 digest |

## 快照协议（`dual-mcp-preview-snapshot-v1`）

- CLI 侧：`preview_bridge.publish_snapshot(scene, inbox, label=..., source_commit=..., source_script=..., keep=4)`
  - `save_as_mainfile(copy=True)` 到同目录临时文件 → 计算 sha256/bytes → `os.replace` 为 `vNNNN.blend` → 原子写 `vNNNN.json`（含 `version`/`file`/`bytes`/`sha256`/`created_at`/`label`/`source_commit`/`source_script`/`keep`）。
  - 自动保留最近 `keep` 版；**永不覆盖权威源 `.blend`**。
- GUI 侧：`gui_listener` 每 0.75 s 低频轮询；仅接受 `version > last_loaded` 且 schema/bytes/sha256 校验通过的最新快照；拒绝半写/过期/重复/哈希不符项并写入 `rejected` 记录；旧预览对象与孤立数据全部清理，追加到独立 `PREVIEW_SCENE`。

## GUI + MCP 附着（Phase 0 已验证的 guarded 路径）

`rust-blender-mcp` 默认 `guarded` 禁止 `exec` 访问 `bpy.app.timers`/`sys`/`open` 等，因此由本地 GUI 启动命令安装 bridge + listener（真正可见的 Blender GUI 窗口），MCP 以 guarded 模式附着观察：

```bash
ISO="$HOME/.warfire/smoke/<task>/isolated"; INBOX=...; OUTBOX=...; BRIDGE_DIR=...
HOME="$ISO/home" BLENDER_USER_CONFIG="$ISO/config" BLENDER_USER_SCRIPTS="$ISO/scripts" \
BLENDER_USER_EXTENSIONS="$ISO/extensions" BMCP_TCP_LISTEN="127.0.0.1:19876" \
PYTHONPATH="$PWD/tools/art_pipeline/live_preview" \
/Applications/Blender.app/Contents/MacOS/Blender --factory-startup --python-exit-code 1 \
  --python-expr "import sys; sys.path.insert(0, '$BRIDGE_DIR'); __import__('bmcp_bridge').start()" \
  --python tools/art_pipeline/live_preview/gui_preview_session.py -- \
  --inbox "$INBOX" --outbox "$OUTBOX" --poll-interval 0.75 \
  [--sculpt-first-pass strokes.json result.json first_pass.blend]
```

MCP server（同隔离 HOME，固定 `rust-blender-mcp 0.6.0`，仅回环，禁止 `--exec full`；验证后卸载）：
`rust-blender-mcp serve --blender /Applications/Blender.app/Contents/MacOS/Blender --factory-startup` → `session list` → `session use <pid>` → `scene` / `look` / `exec`(guarded)。

完整重装、使用与清理步骤见 Phase 0 证据目录 `PREVIEW_USAGE.md`。

## 自测

```bash
/usr/bin/python3 -m py_compile tools/art_pipeline/live_preview/*.py
/usr/bin/python3 tools/art_pipeline/live_preview/preview_bridge.py selftest
/usr/bin/python3 tools/art_pipeline/test_art_pipeline.py
```
