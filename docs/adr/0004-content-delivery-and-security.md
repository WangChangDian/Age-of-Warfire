# ADR-0004：Warfire Content Pack 与正式内容交付边界

- 状态：已批准（继承 v1.2 文明包决策并在 v1.3 明确）
- 关联版本：技术设计蓝图 v1.3、附录 A

## 背景

项目需要内容增量导出和资源复用，但移动平台发行、安全、回放版本一致性和反作弊要求不允许任意内容代码运行。

## 决策

WCP 是数据与白名单媒体资源的源归档；PCK 是可信构建流水线生成的 Godot 资源容器。正式版本将已验证内容集成进 Android/iOS App 随版本发布。当前不启用外部内容下载、任意 PCK 热加载、脚本执行或比赛中热替换。

每个 Pack 具备版本、依赖、文件哈希、根哈希和发布签名；比赛锁定 Game/Simulation/Protocol/Rules/Content/Map/Civilization 版本。

## 影响

Pack Builder 负责白名单、路径安全、哈希、签名、可复现打包和差异分析。任何远程动态更新能力必须另立 ADR。

## 验收

非法类型、非法路径、Hash/Signature 不匹配均拒绝；同一输入得到相同逻辑 Catalog Hash；Android/iOS 逻辑 Catalog Hash 一致。
