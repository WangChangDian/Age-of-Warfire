# 内容模板说明

这些模板是编辑器/开发者创建内容的起始样例，并非未经验证即可直接发布的正式 JSON Schema。

正式机器 Schema 放在 `game/godot/schemas/v1/`，使用 Schema 版本控制、自动测试和 Validator。修改模板必须同步更新实现 Schema、Validator、示例和规约。模板中的示例 ID、数值和引用均应按实际内容替换。


新增 `building.template.json`、`civilization.template.json`、`technology.template.json`、`technology-tree.template.json`、`ai-profile.template.json`；所有游戏内容 Definition/Manifest JSON 模板必须通过 `game/godot/schemas/v1/` 中对应 Schema；`content-file-policy.template.json` 是工具策略配置，应由 ContentValidator 的策略配置校验器单独验证。技能模板 Target Selector 使用 `OWNER_UNITS`。
