# ADR-0007：机器可执行 Schema 与确定性回放验证

- 状态：已批准
- 日期：2026-12-12
- 关联蓝图版本：v1.4

## 背景

v1.3 有字段文字规范和 JSON 样例，但 ZIP 中未提供可执行 JSON Schema；现有 ID 描述和 Target Selector 示例存在轻微不一致。模拟/回放已有固定 Seed 要求，但缺少状态 Hash 分歧定位合同。

## 决策

正式 Schema 位于 `game/godot/schemas/v1/`，采用 JSON Schema Draft 2020-12。ID 允许类型前缀后有一个或多个语义段；Target Selector 采用统一的 `OWNER_UNITS` 等规范枚举。所有游戏内容 Definition/Manifest 模板必须通过对应 Schema；工具策略模板由专用配置校验器验证。

回放与原始比赛在同一 simulation/content/rules/seed/命令输入下比较规范化 WorldState Hash；测试报告定位首次分歧 Tick 和字段路径。权威逻辑避免非确定性浮点/时间/容器顺序。

## 影响

- 模块：Content Loader、Validator、Studio、Headless Simulation、Replay、CI。
- 兼容：Schema 结构改动升级 schema_version；Simulation 规则语义变化升级 simulation_version。

## 验证

所有内容 Definition/Manifest 模板自动校验，工具策略配置由专用校验器检查；负向样例拒绝；相同固定比赛重复运行和回放 Hash 一致；不兼容版本明确拒绝。
