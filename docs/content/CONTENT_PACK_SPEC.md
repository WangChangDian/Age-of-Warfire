# CONTENT_PACK_SPEC：Warfire 内容包规范

> **M0 状态（2026-12-21，TARGET / DEFERRED）：** 保留声明式内容包与白名单安全边界（ADR-0004）；TARGET 允许离线分包、Manifest、SHA-256/结构/依赖/兼容校验、受控离线切换/回滚与对局版本锁定（ADR-0022）。在线下载内容包/文明包/地图包、远程规则替换、局中热更新、任意 PCK 动态加载、不可信脚本、公网更新服务器/CDN 当前继续禁止并标为 DEFERRED；未来另立专项 ADR/负责人确认。旧 `core.base 0.2.1` 与新规则集/新内容包隔离，不得同局混用。

**级别：MUST**
**关键约束：内容包只承载声明式数据与白名单媒体资源，不承载可执行逻辑。**

## 1. 术语

- **Content Pack / WCP**：离线内容生产/构建工具输出的内容源包（编辑器形态另立 ADR），建议扩展名 `.wcp`，容器为受控 ZIP；用于版本管理、审核、校验和构建输入。
- **Content Catalog**：本次游戏构建包含的内容包/定义/资产完整索引及哈希。
- **PCK**：Godot 引擎资源容器，由可信构建流程从已审核项目输入生成。PCK 不是 WCP，也不是天然可信的内容格式。
- **Delta Pack**：声明相对某个确定基线版本新增、修改、删除内容的差异包；必须有 base hash 和 target hash。

## 2. 包类型

首版允许：`map`、`civilization`、`shared_assets`、`visual_effects`、`content_bundle`。如需新类型，先更新 Schema 和 ADR。

## 3. 目录结构

```text
<pack_id>.wcp
├── manifest.json
├── content/
│   ├── maps/ 或 civilizations/ 或 assets/
│   ├── definitions/
│   ├── localization/
│   └── rules/                  # 仅声明式规则 JSON
├── media/
│   ├── images/
│   └── audio/
├── reports/
│   └── validation-summary.json # 可选构建报告，不参与权威规则
└── manifest.sig               # 发布工件签名；源开发包可不存在
```

实际文件可以按内容类型精简，不要求空目录。所有路径必须相对包根，统一 `/`，拒绝绝对路径、`..`、符号链接逃逸、重复归一化路径和大小写冲突。

## 4. Manifest 最低字段

- `schema_version`
- `pack_id`
- `pack_type`
- `content_version`
- `min_game_version`
- `max_game_version`（可空）
- `dependencies[]`（pack_id、version_range、expected_hash 可选）
- `entry_definitions[]`
- `files[]`（path、size_bytes、sha256、media_type）
- `root_hash`
- `authoring_tool_version`
- `art_profile_version`（美术/视觉资产需引用）
- `license_manifest_ref`

`schema_version` 与 `content_version` 必须分离。依赖必须显式声明，依赖图不能有环。

## 5. 文件白名单与拒绝清单

### 5.1 默认允许的源内容

- JSON：经 Schema 校验的内容定义、清单和本地化。
- PNG/WebP 等经项目导入链路验证的静态图片。
- OGG/WAV 等经音频链路验证的音频。
- 经项目明确注册的、版本化压缩地图网格数据（如 `.bin`），必须有格式头、Schema 版本、校验和。

最终白名单由 `content_file_policy.json` 固化；未登记扩展名一律拒绝。字体、视频、脚本化资源等需单独 ADR，不得默认放行。

### 5.2 默认禁止

`.gd`、`.cs`、`.dll`、`.so`、`.dylib`、`.framework`、`.a`、`.gdextension`、脚本字节码、任意可执行文件、`.tscn`、`.tres`、`.res`、`.pck`、未知 Shader 源码、含脚本引用的资源和任何可调用外部方法的对象定义。

内容包不能携带一个可以通过场景/资源脚本执行逻辑的 Godot 场景文件。表现由核心已注册 Renderer/VFX/Animation Profile 驱动。

## 6. 依赖和资产解析

- 包不得引用另一文明包的私有资产。
- 公共资源放入 `shared_assets` 或核心内容包，并显式声明依赖。
- 所有 `asset_id`、`unit_id`、`terrain_id` 等引用必须能由同一 Content Catalog 解析。
- 包内禁止使用外部网络 URL 作为比赛运行时资源；所有正式资源在构建期落入已审核资产集合。

## 7. 确定性与哈希

- 文件路径归一化后按字典序排序。
- JSON 采用项目固定的 UTF-8、LF 和规范序列化规则；字段顺序不得被用于语义判断。
- 每个文件计算 SHA-256；`root_hash` 根据排序后的 `path + size + file_hash` 列表计算，明确排除 `manifest.json` 中的 `root_hash` 自身、签名和报告文件，避免哈希循环。
- 压缩包写入顺序、时间戳和权限元数据固定，尽可能实现可复现构建。
- 包校验失败时整个包拒绝，不允许部分注册。

### 7.1 模板哈希占位符约束

模板中的全零 SHA-256 仅用于满足 JSON 结构示例，不代表有效内容哈希。Pack Builder 必须从实际文件字节重新计算所有文件哈希和 `root_hash`；Release/READY 工件不得包含全零哈希、`TODO`、`PLACEHOLDER` 或未计算的哈希值。校验阶段应拒绝此类工件。

## 8. 签名

正式发布包由受信任 CI/CD 使用批准的非对称签名方案签名（建议 Ed25519）。私钥只存放在受保护的签名服务/CI Secret 中，不进入仓库、客户端配置或 WCP 源目录。客户端/服务端只信任内置公钥或受控信任根。

SHA-256 检查文件完整性；数字签名验证发行来源。两者不可替代。签名失效、未知签名者或签名范围不完整时必须拒绝。

## 9. 正式发行限制

- v1.4 正式模式：WCP 经验证后集成进 Godot 构建/应用资源，随 Android/iOS App 更新发行。
- 不启用线上下载文明包，不允许运行中安装新规则，不允许比赛中热替换地图、文明、技能和 Registry。
- PCK 只由可信构建流水线生成。不得把用户上传 PCK、网络未知 PCK 或未经白名单解析的 PCK 交给 `load_resource_pack()`。
- 未来若要开放远程资源更新，必须另立 ADR，完成平台政策审查、签名验证、路径/文件白名单、原子回滚、版本兼容、回放和反作弊验证；本规范不预先授权该能力。

## 10. 完成标准

每个 WCP 可独立解析、校验、计算哈希、建立依赖图、运行测试、生成报告；正式构建时能被确定性集成。拒绝清单测试通过后才允许签名。
