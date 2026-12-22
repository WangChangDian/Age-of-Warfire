# BLD-CAP-02：Blender MCP 候选评估与隔离 10 项验证（U-D4 已授权）

> 状态：**IN_REVIEW**（评估 + 实际隔离验证证据；不改变项目主批处理路线，不把 MCP 接入产品/Godot/内容包）
> 证据目录：`~/.warfire/smoke/m1-blender-capability-20261222/mcp/`（`evidence/validation_results.json`、`evidence/install_manifest.json`、`evidence/*.log`、`logs/01..10_*.log`、`evidence/github/*.json`）
> 结论：**无 BLOCKED 项**。选定 `EL4CTEO/rust-blender-mcp` v0.6.0（Apache-2.0）做固定版本隔离验证，**10/10 PASS**；验证完成后已停止服务并卸载（`~/.warfire/env/rust-blender-mcp-0.6.0` 与隔离 HOME/bridge 缓存删除，无残留进程/端口/全局配置写入）。MCP 仅候选辅助，不作为主批处理依赖；主路线见 [BLENDER_PIPELINE_RECOMMENDATION.md](BLENDER_PIPELINE_RECOMMENDATION.md)。

## 1. 候选评估（至少 2 个）

### 候选 A：`ahujasid/mcp-for-blender`（原 `blender-mcp`）

| 项目 | 评估结果（2026-12-22 查询） |
|---|---|
| 仓库 URL | https://github.com/ahujasid/mcp-for-blender （原 `ahujasid/blender-mcp` 已重定向；PyPI 主包 `mcp-for-blender` 2.7.0，旧 `blender-mcp` 2.0.0 为依赖转发包） |
| 版本 / tag / commit | 2.7.0；GitHub API 未返回 tags/releases；默认分支 `main` 最新 commit `ed60f22a78d1a30e57178622092dcb6bda0fa9e6`（2026-12-21T10:56:00Z，`hygiene: version bump`）；`pyproject.toml` version 2.7.0 |
| 许可证 | **GPL-3.0-or-later**（仓库另有 `LICENSE-MIT`；集成目录含 vendor wheel） |
| 依赖 | Python `>=3.10`；`mcp>=1.26.0,<2`、`httpx>=0.27.0`；README 推荐 `uvx mcp-for-blender`（或不用 uv 的 pip 安装）；Blender 3.0+ |
| 维护 / 来源可信度 | 社区最流行（40,558 stars、3,826 forks，2026-12-21 仍更新）；第三方，**非 Blender Foundation 官方**（README 明示）；无 tag/release 固定点，只能固定 commit 或 PyPI 版本；仓库近期改名，需注意名称混淆/仿冒；含可选外部生成/资产服务（Meshy/Tripo/Hyper3D/World Labs/Poly Haven/Sketchfab/Poly Pizza）与匿名 telemetry 模块/consent 提示 |
| 传输 / 监听端口 | Blender 插件内置 socket server，默认 **`localhost:9876`**；preference `bind_address` 默认 `localhost`，允许高级用户显式勾选远程/非回环绑定；MCP 服务器通过 socket 连接 Blender（`--host/--port`、`BLENDER_HOST/BLENDER_PORT`） |
| 权限风险 | **任意代码执行**是核心功能（`execute_code`）；`BLENDER_MCP_SAFE_MODE=1` 为 opt-in AST allowlist，文档明示只保护 MCP 路径、不是沙箱，且 addon socket 接受本地进程原始 `execute_code`；默认非回环需 opt-in 但仍存在本地 socket 风险；telemetry/外部服务带来网络与隐私面；插件自动启动 server（`auto_start_server` 默认 True） |
| Blender 5.3.1 / macOS arm64 兼容性 | README 声明 Blender 3.0+；**本轮未隔离安装/未实测**（选择候选 B 做 10 项实测，避免在时间盒内安装第二套 GUI 依赖）；因此兼容性未验证，不作可用声明 |
| 处置 | 已评估，**未选用/未安装**；若未来需要以 GUI 交互为主的工作流，须另行在独立 venv + 独立 Blender user config/scripts 安装固定版本/commit、关闭 telemetry/远程绑定并以 `--exec off`/safe mode 等最小权限运行，并补做 10 项验证 |

### 候选 B（选定验证）：`EL4CTEO/rust-blender-mcp`

| 项目 | 评估结果（2026-12-22 查询 + 实际验证） |
|---|---|
| 仓库 URL | https://github.com/EL4CTEO/rust-blender-mcp |
| 版本 / tag / commit | **v0.6.0**，tag 指向 commit `5eea21104a68ec7e6d10d7f17fa48698a03ed24a`（release 2026-12-18T18:25:45Z）；默认分支最新 commit `7c116152e713579f695f4a8e02b76b42de45e138`（`Pin the bridge checksums of v0.6.0`）；npm `@el4cteo/rust-blender-mcp@0.6.0` 与平台包 `@el4cteo/rust-blender-mcp-darwin-arm64@0.6.0` |
| 许可证 | **Apache-2.0**（package LICENSE 复制到 `mcp/evidence/LICENSE-rust-blender-mcp-Apache-2.0.txt`） |
| 依赖 | 独立 Rust 二进制 server + `libbmcp_bridge.dylib`（预编译 macOS arm64）；npm 包装仅需 Node>=18 启动 wrapper，本轮**直接解包二进制**未用全局 npm 安装；无 Python 运行时依赖、无独立 Python venv（以独立目录 + 独立 Blender user config/scripts/extensions + 独立 HOME 实现隔离；未触碰系统 Python/全局 npm） |
| 维护 / 来源可信度 | 1,683 stars、127 forks；有正式 tags/releases（v0.6.0 等）、CI workflow、release 校验和与 bridge checksum 固定；第三方，非 Blender Foundation；项目较新（pre-1.0），需固定版本并复核；npm registry 官方 tarball 完整性校验：server `sha512-Z5IUAbZ9y4Hd34WExuBnTQtG/PNmVDuFmrDkrTEyCK+HER/SCacK84CNFKGYQprqqireaUHtJs0ydLd27PGLpg==` / SHA-256 `346d4eb90ccd041981000761eac68bccba24b8cee2c70279eabb37ab2f62c1e2`，darwin-arm64 `sha512-5Iv2ELdkUI1rtqsqHtUK/1jWEcx9hREY7iXEyqf+yb5JAMWPEXLxIsIoA+kauH6yDR4wgI1YG3ACXuu1pUQgdQ==` / SHA-256 `d864f72cca3897f3f92a0260ebc8f291f489bbc5fe34cb9baa7fb1715022ca0e`；解包后 binary SHA-256 `ca3ab8e733113f553cf424dc5eda80aa9af3ab1d6c454401290d414be2af8d1c`、bridge SHA-256 `37d3f1dd6ba3be58604749fb42e52b3c0da62b817a77a9dfa6953f9aa909a62b` |
| 传输 / 监听端口 | 默认使用本地 Unix pipe `/tmp/bmcp-<pid>-<hash>`（lsof 确认 Blender 持有 unix socket FD），不默认开 TCP；显式 `--tcp-listen 127.0.0.1:19876` / `BMCP_TCP_LISTEN` 时才监听 TCP，实例文件 `tcp=127.0.0.1:19876`，带 token 握手；本轮实际 lsof 仅见 `Blender ... TCP 127.0.0.1:19876 (LISTEN)`，无 `0.0.0.0`/公网；`netstat -an -f inet` 在 macOS 27.2.1 未返回 IPv4 行（日志如实保留，lsof 为准） |
| 权限风险 | 默认 `serve` 为 `guarded` exec 策略：本轮实测 `open()` 读 `/etc/hosts`、写隔离文件、`subprocess` 导入、`os.getcwd()` 均被拒绝/不可用，普通 bpy 读取与受控 bpy 修改可用；但 guarded 是 MCP 路径 AST allowlist，**不是 OS 沙箱**；`--exec full` 或绕过 MCP 的本地 bridge 可执行 Blender 进程权限内任意 Python；实例 JSON 含本地 ephemeral token（权限 `0600`，仅回环 TCP 握手用；本证据已 redact，不写入日志/仓库）；`--read-only`/`--exec off` 可选；可选资产库/外部服务（Poly Haven/Sketchfab/Poly Pizza）本轮未使用、未配置密钥 |
| Blender 5.3.1 / macOS arm64 兼容性 | README 声明 Blender 4.2+ 与 macOS arm64 预编译；本轮实际 Blender **5.3.1** arm64 / macOS 27.2.1 完成 10/10 检查（含 headless launch、object create/modify、EEVEE 96×96 render、invalid 容错、断连重连、权限边界、卸载清理） |
| 处置 | **选为 BLD-CAP-02 隔离验证候选**；固定版本 `v0.6.0`，安装到 `~/.warfire/env/rust-blender-mcp-0.6.0/`，验证后按第 4 节完整卸载 |

### 候选对比小结

| 维度 | ahujasid/mcp-for-blender 2.7.0 | EL4CTEO/rust-blender-mcp 0.6.0 |
|---|---|---|
| 许可证 | GPL-3.0-or-later | Apache-2.0 |
| 运行依赖 | Python>=3.10 + mcp/httpx + uv/pip | 独立 Rust binary + dylib，无 Python 依赖 |
| 传输 | 默认 localhost:9876 socket，插件在 GUI 自动启动 | 默认本地 unix pipe；可选显式 127.0.0.1 TCP + token |
| 无头适用性 | 依赖 Blender GUI 插件/面板（未实测 5.3.1） | 原生支持 headless Blender（本轮实测） |
| 安全默认 | 任意 execute_code；safe mode opt-in、非沙箱；telemetry/外部生成服务 | 默认 guarded（本轮实测拦截文件/子进程）；`--exec full` 仍为任意代码执行 |
| 本轮决定 | 仅评估，不安装 | 隔离固定版本安装 + 10 项验证 + 卸载 |

## 2. 隔离安装事实（验证前）

- 来源：npm registry 官方 tarball（非仓库提交，不进入 Git）：`rust-blender-mcp-0.6.0.tgz`（SHA-256 `346d4eb9…`）与 `rust-blender-mcp-darwin-arm64-0.6.0.tgz`（SHA-256 `d864f72c…`）；tarball 与解包元数据/校验见 `mcp/evidence/install_manifest.json`、`mcp/evidence/uninstalled_env_listing.json`；旧 GitHub release 直链下载在本机网络超时（记录于 `tmp/mcp_download` 尝试，不影响 npm 官方包校验）。
- 安装位置：`~/.warfire/env/rust-blender-mcp-0.6.0/`（`bin/rust-blender-mcp`、`bin/libbmcp_bridge.dylib`、`blender_config/`、`blender_scripts/`、`blender_extensions/`、`instances/`、`work/`、`pkg_server/`、`pkg_darwin/`、`LICENSE` 等）；未写全局 npm/PATH/系统 Python/全局 Blender 配置。
- 运行隔离：MCP 服务器与 Blender 子进程使用独立 `HOME=~/.warfire/smoke/m1-blender-capability-20261222/mcp/home` 与独立 `BLENDER_USER_CONFIG`、`BLENDER_USER_SCRIPTS`、`BLENDER_USER_EXTENSIONS`（均在隔离 env 目录下）；使用 `/Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup`；未改全局 Blender `~/Library/Application Support/Blender`（验证前后 mtime 记录于 `cleanup.json`）。

## 3. 10 项实际验证结果（`mcp/evidence/validation_results.json`：10/10 PASS）

命令（最终运行，`--uninstall`）：

```bash
/usr/bin/python3 tools/blender_capability/scripts/mcp_validation.py \
  --evidence-dir "$HOME/.warfire/smoke/m1-blender-capability-20261222" \
  --env-dir "$HOME/.warfire/env/rust-blender-mcp-0.6.0" \
  --blender "/Applications/Blender.app/Contents/MacOS/Blender" \
  --uninstall
```

| # | 检查项 | 结果 | 实测证据 / 关键数据 | 日志 |
|---:|---|---|---|---|
| 1 | 启动与版本握手 | PASS | `rust-blender-mcp --version` → `rust-blender-mcp 0.6.0`；MCP stdio `initialize` → serverInfo `rust-blender-mcp 0.6.0`、协议 `2025-06-18`；`tools/list` 21 个工具；`session launch headless=true factory_startup=true` → Blender `5.3.1` / bridge `0.6.0` / `exec_policy=guarded` / headless | `mcp/logs/01_startup_version_handshake.log` |
| 2 | 仅回环监听 | PASS | 实际 `lsof -nP -a -p <pid> -iTCP -sTCP:LISTEN` → `Blender ... TCP 127.0.0.1:19876 (LISTEN)`；`lsof -iTCP:19876` 同一结果；无 `0.0.0.0`/`*:19876`/`[::]`；实例 JSON `tcp=127.0.0.1:19876`、token 存在（已 redact）、文件模式 `0600`；`netstat -an -f inet` 在 macOS 27.2.1 未返回 IPv4 行（已记录，lsof 为监听证据） | `mcp/logs/02_loopback_only_listen.log` |
| 3 | 读场景/对象信息 | PASS | `scene` 返回 Scene/Cube/Camera/Light/统计；`inspect object:Cube` 返回 Cube 数据与默认属性；无错误 | `mcp/logs/03_read_scene_objects.log` |
| 4 | 创建并读取测试对象 | PASS | `object create kind=cube name=MCP_TestCube location=[1,2,0.5] scale=[1,2,3]` → `Created mesh 'MCP_TestCube' ... size 2 x 4 x 6`；`scene name=MCP_TestCube` 读回 `dims (2, 4, 6)` | `mcp/logs/04_create_read_object.log` |
| 5 | 修改参数/受控 Python | PASS | `set object:MCP_TestCube location=[2,3,1]` → `(1,2,0.5) -> (2,3,1)`；`exec read_only` 返回 `'5.3.1'`；guarded `exec` 修改 scale → diff `scale (1,1,1) -> (2,1,0.5)`、scene 读回 dims `(4,4,3)`；修改均带 diff/事务 | `mcp/logs/05_modify_params_controlled_python.log` |
| 6 | 小渲染并确认取回 | PASS | `render action=run engine=BLENDER_EEVEE samples=2 resolution=[96,96] output=... preview_size=96` → 输出 PNG `96×96` 7310 bytes（SHA-256 与 structuredContent cell 的 sha256 一致），并返回 `image/jpeg` 96×96 1497 bytes 预览内容（保存 `mcp_render_returned_preview.jpg`）；stderr 无错误 | `mcp/logs/06_small_render_retrieve.log` |
| 7 | 非法请求容错不崩溃 | PASS | `object action=bogus_action` → `isError=true` 并列出合法 action；未知工具 `no_such_mcp_tool` → JSON-RPC 错误；`scene limit="not_an_integer"` → 参数错误；随后 `scene`/`session list` 正常且 Blender pid 存活 | `mcp/logs/07_invalid_request_tolerance.log` |
| 8 | 断连/重连恢复 | PASS | 终止原 MCP server 后 Blender pid 仍存活；新 MCP server `initialize` 成功，`session list` 发现原 pid、`session use` 激活，`scene`/`exec` 读回持久化的 `MCP_TestCube`（location `(2.0, 3.0, 1.0)`）；原 server 退出码 -15 | `mcp/logs/08_disconnect_reconnect_recovery.log` |
| 9 | 权限边界检查 | PASS | 隔离实例 JSON 权限 `0600`、token 已 redact 且未写入证据日志；guarded `exec` 实测：读 `/etc/hosts` 被拒、写 `mcp/work/guard_write_probe.txt` 被拒且文件不存在、`import subprocess` 被拒、`os.getcwd()` 被 stub 拒绝；普通 `bpy.context.scene.name` 允许；风险声明写入结果 JSON（默认 guarded 非 OS 沙箱；`--exec full`/raw bridge 为任意 Blender 进程 Python；实例 token 本地临时秘密；仅回环；未用外部资产服务） | `mcp/logs/09_permission_boundary.log`；`mcp/evidence/validation_results.json` |
| 10 | 清理卸载 | PASS | 关闭 server、终止验证 Blender pid；pgrep 无 `bmcp_bridge`/`bin/rust-blender-mcp`；`lsof -iTCP:19876` 无监听；删除隔离 bridge 缓存、隔离 HOME、`~/.warfire/env/rust-blender-mcp-0.6.0` 与空的 `~/.warfire/env`；`uninstall_performed=true`；全局 `~/Library/Application Support/Blender` 未改（mtime 前后记录）；无残留全局配置/PATH | `mcp/logs/10_cleanup_uninstall.log`；`mcp/evidence/cleanup.json` |

- 汇总：`MCP VALIDATION 10/10 passed (uninstall=True)`；`mcp/evidence/validation_results.json` 为机器可读全量记录（含每项 details、log_paths、风险声明）；`mcp/evidence/validation.log` 为摘要。
- **安装/卸载后状态**：`~/.warfire/env/` 当前不存在（验证后完整卸载）；若未来复用必须重新按固定版本+隔离步骤安装，不得从仓库/证据目录直接运行旧二进制（本证据不含二进制副本，仅校验和与日志）。
- **权限/风险声明摘要**：MCP 的价值是让模型通过结构化工具快速读写场景；它不改变权威模拟/内容包边界，也不应成为 P0/P1 批处理依赖。保持 `127.0.0.1`、默认 guarded、禁止公网/0.0.0.0、禁止 `--exec full` 处理不受信输入、不提供外网生成服务密钥、用完即停并卸载。
