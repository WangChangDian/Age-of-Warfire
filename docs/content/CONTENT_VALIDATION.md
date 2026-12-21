# CONTENT_VALIDATION：内容校验器规范

> **M0 状态（2026-12-21，TRANSITIONAL / TARGET）：** 现有 Validator/0.2.1 规则作为 P1 过渡/Legacy 合同保留；TARGET 新规则集/新内容包须同步 Schema、模板、Validator、Registry 与测试（ADR-0017/0022）。校验必须覆盖 ID 唯一/命名空间/引用、规则集与内容包版本兼容、离线包哈希/结构/依赖/失败不可加载；TARGET 保留食物/黄金经济账本与功能/确定性/性能/漏洞验证，不建设文明/3V3 阵容胜率或强度统计（ADR-0023）。

**级别：MUST**

## 1. 校验器定位

`ContentValidator` 是编辑器、命令行工具、构建流水线和运行时加载器共用的业务校验契约。Warfire Studio 不得维护一份与游戏 Loader 不同的校验逻辑。运行时仍需进行安全的最小校验，但不能替代构建期完整检查。

## 2. 结果等级

- **ERROR**：必须阻断加载、合并或发布。
- **WARNING**：可以继续开发预览，但必须由负责人处理或接受并记录；正式发布按规则清零或附批准豁免。
- **INFO**：提示优化建议，不影响构建。

每条问题至少包含 `code`、`severity`、`message_key`、`file_path`、`content_id`（可空）、`json_pointer`（可空）、`suggested_action` 和 `validator_version`。

## 3. 必须实现的规则组

### 3.1 Schema

- 必填字段、类型、枚举、数值范围、数组长度、未知字段策略。
- Schema 版本支持范围。
- 字段单位和 Tick/距离/倍率约定。

### 3.2 ID 与引用

- ID 格式和唯一性。
- 跨包引用存在。
- 依赖版本范围满足。
- 不存在循环依赖。
- 删除/修改稳定 ID 的兼容检查。

### 3.3 资产

- 文件扩展名白名单。
- 路径穿越、绝对路径、符号链接和大小写冲突检查。
- 文件存在、文件大小/尺寸/帧数/格式。
- 哈希正确、来源授权字段齐全。
- 禁止脚本、动态库、可执行场景、未登记 Shader 和未知导入对象。

### 3.4 地图

- 地图尺寸和层引用合法。
- 逻辑坐标不越界。
- 出生点、队伍/席位、资源点、建筑区域合法。
- 关键目标和资源采集点连通性。
- 阻挡、导航成本和地形组合一致。
- 对称图、资源公平性和通道宽度符合 balance profile。
- 随机种子和生成版本固定；相同输入结果一致。

### 3.5 规则

- Trigger/Condition/Target/Effect 必须属于注册白名单。
- Effect 参数匹配 Schema，目标类型/权限/执行阶段正确。
- 触发链深度、每 Tick 触发次数和效果数量不超预算。
- 无任意表达式、脚本字符串、反射方法、外部 IO 或非确定性来源。
- 叠加、刷新、覆盖、互斥策略明确。

### 3.6 构建一致性

- Catalog 内容完整，manifest 和文件哈希一致。
- Android/iOS 逻辑内容 Catalog Hash 一致。
- 内容依赖没有缺失。
- 游戏构建、Schema、Simulation、Protocol 兼容矩阵满足。

## 4. 错误码基线

| 错误码 | 等级 | 含义 |
|---|---|---|
| `CONTENT_SCHEMA_INVALID` | ERROR | 数据结构不符合 Schema |
| `CONTENT_ID_DUPLICATE` | ERROR | ID 重复 |
| `CONTENT_ID_INVALID` | ERROR | ID 格式非法 |
| `CONTENT_REF_MISSING` | ERROR | 引用目标不存在 |
| `CONTENT_DEPENDENCY_CYCLE` | ERROR | 包依赖循环 |
| `CONTENT_FILE_TYPE_FORBIDDEN` | ERROR | 出现禁止文件类型 |
| `CONTENT_PATH_INVALID` | ERROR | 路径非法/穿越 |
| `CONTENT_HASH_MISMATCH` | ERROR | 哈希不匹配 |
| `CONTENT_SIGNATURE_INVALID` | ERROR | 签名校验失败 |
| `MAP_SPAWN_INVALID` | ERROR | 出生点无效 |
| `MAP_PATH_UNREACHABLE` | ERROR | 关键目标不可达 |
| `MAP_BALANCE_OUT_OF_RANGE` | WARNING/ERROR | 平衡指标超出 Profile 阈值 |
| `RULE_OPERATOR_UNKNOWN` | ERROR | 未知规则操作符 |
| `RULE_BUDGET_EXCEEDED` | ERROR | 规则执行预算超限 |
| `ASSET_LICENSE_MISSING` | ERROR | 授权信息缺失 |
| `PLATFORM_CATALOG_MISMATCH` | ERROR | 平台逻辑内容哈希不一致 |

## 5. 工作模式

- `preview`：允许 WARNING，ERROR 仍应阻止无效对象注册；可显示问题定位。
- `commit`：ERROR=0；按团队策略处理 WARNING；输出机器可读报告。
- `release`：ERROR=0；所有需要豁免的 WARNING 必须有关联批准记录；必须附完整测试报告、哈希和签名。

## 6. 不自动修复的情况

Validator 只报告，不猜测修复未知字段、缺失资源、未知效果、错误 ID、无效地图通路或不兼容版本。可提供明确、可预览、可撤销的修复命令，但必须由用户确认，并写入 Undo/Redo 记录。

## 7. Validator 自身测试

必须有正向样例、每项负向样例和 Schema 回归。每次增加字段、类型、规则操作符或文件类型白名单，都必须同步新增校验测试和文档。
