# ADR-0003：建设 Warfire Studio 开发者内容创作工具

- 状态：已批准（项目负责人在 2026-12-12 确认）
- 关联版本：技术设计蓝图 v1.3

## 背景

随着地图、文明、单位、技能和特效增加，直接手写配置和重复手工测试会造成低效率和规则漂移。

## 决策

基于 Godot EditorPlugin、`@tool` 和标准 Godot UI 建设 Warfire Studio。工具提供地图、资产、文明、实体、声明式规则、特效、校验、影响分析和打包能力。

Warfire Studio 是开发者工具，不属于玩家端功能，也不是玩家上传脚本的 Mod 平台。编辑器、CLI、Headless 和游戏运行时共享 Definition、Schema、Validator 和 Registry。

## 影响

所有编辑操作需 Undo/Redo；编辑器预览不复制权威模拟；规则节点只生成声明式 JSON Definition。

## 验收

完成 Map Studio MVP，能够创建地图、验证逻辑并导出由 Headless Simulation 加载的可玩地图。
