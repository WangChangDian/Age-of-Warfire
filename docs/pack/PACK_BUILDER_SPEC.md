# PACK_BUILDER_SPEC：内容包构建、增量与正式集成

> **M0 状态（2026-12-21，TARGET / DEFERRED）：** TARGET 允许离线 Manifest/版本/SHA-256/结构/依赖/兼容校验、受控离线切换/回滚与对局版本锁定（ADR-0022）；当前不授权在线下载内容包/文明包/地图包、远程规则替换、局中热更新、任意 PCK 加载、不可信脚本或公网更新服务器/CDN，线上能力 DEFERRED/未来独立 ADR。旧 `core.base 0.2.1` 冻结 Legacy，新规则集/内容包独立版本且禁止新旧同局混用。

**级别：MUST**

## 1. 组件职责

Pack Builder 接收已保存并通过 Validator 的内容源，执行依赖解析、变更影响分析、资源清单生成、SHA-256、签名和打包。它不负责修改游戏规则，也不负责绕过 Validator 自动修复内容。

建议提供 GUI 入口与 CI/命令行入口，共用同一套服务：

- `scan`：扫描内容源与稳定 ID。
- `validate`：执行内容全量校验。
- `diff`：对比基线版本，生成新增/修改/删除清单。
- `catalog`：生成规范化 Content Catalog。
- `hash`：生成文件和根哈希。
- `pack`：输出 `.wcp`。
- `verify`：重新解包并验证内容、哈希、签名和路径。
- `integrate`：把通过验证的内容纳入固定 Godot 构建输入。
- `pck`：由可信环境生成 Godot PCK（若构建架构需要）。
- `report`：输出机器可读和人类可读报告。

## 2. 增量算法

以基线 `manifest + content_catalog_hash` 为准，对稳定相对路径和内容 ID 做差异：

- 新文件/定义：`add`。
- 同路径/同 ID 内容哈希改变：`replace`。
- 基线存在但目标缺失：`remove`。
- 依赖改变：更新依赖项并重新验证依赖闭包。

Delta 必须写入精确 Base/Target 版本和哈希；Base 不匹配则拒绝。对稳定 ID 删除、重命名或字段语义变化，额外运行 SemVer 和兼容检查。

## 3. 构建顺序

1. 固定工作区 Commit、Godot 版本、Schema 版本和工具版本。
2. 扫描所有 Pack 与依赖。
3. 执行文件白名单、路径安全和 License 检查。
4. 执行 Schema、引用、规则和地图验证。
5. 生成变更影响图与测试计划。
6. 执行基础门禁与影响分析测试。
7. 生成规范化 Manifest、Content Catalog 和文件哈希；不得沿用模板占位哈希。
8. 打包 WCP 并立即重新解包验证。
9. 生成测试报告、来源清单和 SBOM/依赖清单（按项目供应链策略）。
10. Release 模式下由受信任签名服务签署工件。
11. 将通过校验的内容集成到 Godot 项目构建输入。
12. 构建 Android/iOS，比较逻辑 Catalog Hash。
13. 执行发布回归、设备构建检查和最终报告。
14. 生成发布候选工件和版本说明。

## 4. WCP 和 PCK 的边界

- WCP 是可审核的内容源归档，严格受文件白名单限制。
- PCK 是 Godot 的资源容器；PCK 只由可信 Build Step 从经过校验的输入生成。
- 不要把 WCP 文件直接当作 PCK 加载。
- 不要把 PCK 的存在理解为它可以安全地容纳任意用户内容或脚本。
- 当前把内容离线集成进 App；离线资源包校验/切换/回滚按 ADR-0022，线上动态内容下载/热更新为 DEFERRED，不是当前功能。

## 5. 签名和安全

- 签名私钥不允许出现在仓库、Studio 工程、WCP、App 源码或普通开发机配置中。
- 签名由受保护 CI/CD Secret 或独立签名服务完成。
- `verify` 必须验证签名者、公钥信任、签名范围、根哈希和所有文件哈希。
- 任何文件路径穿越、重复路径、大小写冲突、文件类型非法、包膨胀超限或哈希不匹配均拒绝。

## 6. 可复现构建

- 固定文件排序、编码、行尾、压缩参数和工具版本。
- 排除临时目录、机器绝对路径、用户目录和时间戳噪声。
- 同一 Git Commit、工具版本、Schema、资源输入应产生相同逻辑 Content Catalog Hash。
- 若平台导入资源字节因工具链差异而不同，应分别记录 platform artifact hash，但逻辑定义 Catalog Hash 必须一致。

## 7. 失败和回滚

- 任何阶段失败即停止后续发布步骤。
- 失败工件不得标记为 Release/READY。
- 集成时不覆盖源内容；采用临时 staging 目录，完成校验后原子切换。
- 版本发布支持回滚到上一个已签名 App 工件和内容 Catalog，不允许回滚时复用新版本哈希。

## 8. 输出物

每次打包至少输出：

- `.wcp` 或 Delta WCP；
- `manifest.json` 和 `content_catalog.json`；
- 文件 Hash 清单和 Root Hash；
- validation report；
- automated test report；
- asset/license manifest；
- 签名/签名验证结果（Release）；
- 构建环境和版本锁定信息；
- 发布说明变更摘要。

## 9. 验收标准

- 新增/修改/删除均识别准确。
- Base Hash 不匹配的 Delta 被拒绝。
- 打包后重新解包校验一致。
- 非白名单文件和非法路径拒绝。
- 哈希/签名篡改测试拒绝。
- 同一输入可复现相同逻辑 Catalog Hash。
- Android/iOS 构建逻辑 Catalog Hash 一致。
- Release 必须有质量门禁全绿记录。
