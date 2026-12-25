# 烽火纪元文档归档索引

> 本目录保存被新规范或现行状态文档取代的历史材料，只用于追溯，不作为当前实现、验收或发布门禁依据。
> 当前基线、设备状态、验收事实与未完成项以 [docs/STATUS.md](../STATUS.md) 为唯一事实源；现行规范入口见 [docs/INDEX.md](../INDEX.md)。

## 1. 验收与联机文档归档

以下文件于 2026-12-17 文档治理中移出 `docs/testing/`；其中仍然有效的联机/后端契约已合并到 [NETWORK_AND_BACKEND.md](../testing/NETWORK_AND_BACKEND.md)。

| 文件 | 原位置 | 内容与使用边界 |
|---|---|---|
| [BACKEND_SMOKE.md](acceptance/BACKEND_SMOKE.md) | `docs/testing/BACKEND_SMOKE.md` | Spring Boot/Control Plane Smoke 历史说明；当前入口见 NETWORK_AND_BACKEND §5 |
| [GAME_SERVER_AGENT.md](acceptance/GAME_SERVER_AGENT.md) | `docs/testing/GAME_SERVER_AGENT.md` | Headless Game Server Agent 历史运行与端口说明；当前入口见 NETWORK_AND_BACKEND |
| [P0_NATIVE_INTEGRATION.md](acceptance/P0_NATIVE_INTEGRATION.md) | `docs/testing/P0_NATIVE_INTEGRATION.md` | Godot 独立客户端 App 与旧宿主集成的历史验收矩阵；当前状态见 STATUS |
| [P1_ACCEPTANCE_REPORT.md](acceptance/P1_ACCEPTANCE_REPORT.md) | `docs/testing/P1_ACCEPTANCE_REPORT.md` | P1 可体验版历史验收报告、自动 QA 计数与人工验收边界 |
| [P1_D_ACCEPTANCE.md](acceptance/P1_D_ACCEPTANCE.md) | `docs/testing/P1_D_ACCEPTANCE.md` | P1-D 平衡、性能和四时代闭环历史验收契约 |
| [P1_VERTICAL_SLICE.md](acceptance/P1_VERTICAL_SLICE.md) | `docs/testing/P1_VERTICAL_SLICE.md` | 第一张 1V1 地图的可玩垂直切片历史记录 |
| [P2_CLIENT.md](acceptance/P2_CLIENT.md) | `docs/testing/P2_CLIENT.md` | 客户端控制面、联机大厅、房间与重连的历史实现/测试说明 |
| [P2_NETWORK.md](acceptance/P2_NETWORK.md) | `docs/testing/P2_NETWORK.md` | Room 控制面、Battle Remote、快照过滤与重连历史规范 |
| [P3_4V4_NETWORK.md](acceptance/P3_4V4_NETWORK.md) | `docs/testing/P3_4V4_NETWORK.md` | 4V4 地图、八席位 Room 与多客户端历史基线 |
| [P4_REPLAY.md](acceptance/P4_REPLAY.md) | `docs/testing/P4_REPLAY.md` | 回放播放、Seek、倍速与检查点历史基线；当前限制见 REGRESSION_TESTS/STATUS |

## 2. 历史快照

| 文件 | 说明 |
|---|---|
| [Fenghuo_Jiyuan_Technical_Blueprint_v1.4_pre_m0.md](history/Fenghuo_Jiyuan_Technical_Blueprint_v1.4_pre_m0.md) | M0 前的蓝图 v1.4 原始状态快照；与基线 `a31f0335a7b7ac48f5db4f5f87cab68e564f8d4e` 的 `Fenghuo_Jiyuan_Technical_Blueprint_v1.4.md` 逐字节一致（98,033 bytes，SHA-256 `660223c8b1c41be653139220342fd3e0a75ee3f91773b640d7be16da1305d2ea`）；只作追溯，当前过渡工程合同见根目录已加状态注的蓝图 |
| [ENVIRONMENT_HISTORY.md](history/ENVIRONMENT_HISTORY.md) | 2026-12-16 前 `docs/ENVIRONMENT.md` 原始快照，含旧宿主与工具链流水 |
| [PROJECT_LOG_HISTORY.md](history/PROJECT_LOG_HISTORY.md) | 2026-12-16 前 `docs/PROJECT_LOG.md` 逐日流水 |
| [CHANGELOG_v1.3.md](history/CHANGELOG_v1.3.md) | 历史 v1.3 变更记录 |
| [CHANGELOG_v1.4.md](history/CHANGELOG_v1.4.md) | 历史 v1.4 变更记录 |
| [README_交付说明.md](history/README_交付说明.md) | v1.4 原始交付规范快照（ADR-0013 前的架构表述仅作历史） |

## 3. 旧宿主与构建归档

| 文件 | 说明 |
|---|---|
| [BUILD_SIGNING_HISTORY.md](legacy-hosts/BUILD_SIGNING_HISTORY.md) | 2026-12-16 前 `docs/BUILD_SIGNING.md` 快照，包含已移除的 uni-app x/UTS/HBuilderX/DCloud 云打包记录 |
| [GODOT_RUNTIME_CONTRACT.md](legacy-hosts/GODOT_RUNTIME_CONTRACT.md) | 已由 ADR-0013 取代的 Android/iOS Engine-resident Runtime Bridge 契约 |
| [IOS_EMBED_SPIKE.md](legacy-hosts/IOS_EMBED_SPIKE.md) | 已归档的 iOS 嵌入可行性调查；当前路线为 Godot 独立 App 导出 |

仓库根目录 `archive/` 另保留蓝图 v1.2/v1.3 原始输入包，不属于当前规范入口。

## 4. 已退役 Warfire Studio 规范

2026-12-24 项目负责人决定取消原 Warfire Studio（Godot EditorPlugin 开发工具）。以下旧规范已移出活跃文档并归档：

| 文件 | 原位置 | 边界 |
|---|---|---|
| [WARFIRE_STUDIO_SPEC.md](studio/WARFIRE_STUDIO_SPEC.md) | `docs/studio/` | 原开发工具总规范；已退役，不再作为现行约束 |
| [ENTITY_EDITOR_SPEC.md](studio/ENTITY_EDITOR_SPEC.md) | `docs/studio/` | 原实体编辑器规范；已退役 |
| [FX_EDITOR_SPEC.md](studio/FX_EDITOR_SPEC.md) | `docs/studio/` | 原特效编辑器规范；已退役 |
| [RULE_EDITOR_SPEC.md](studio/RULE_EDITOR_SPEC.md) | `docs/studio/` | 原规则编辑器规范；已退役 |
| [MAP_EDITOR_SPEC.md](studio/MAP_EDITOR_SPEC.md) | `docs/studio/` | 旧开发期地图工具规范；已退役；玩家游戏内地图编辑/上传另见 ADR-0026（DEFERRED） |

## 5. 归档维护规则

- 现行规范、ADR、Schema、模板、字体、签名材料和有效构建/测试入口保留在 `docs/`、`game/`、`backend/`、`contracts/`、`tools/`；不得以治理为由删除历史或产品契约。
- 归档文件保持历史事实，不因新实现而倒改；但移动归档后必须修正其相对链接，保证文档链接检查通过。
- 当前状态变化只更新 [docs/STATUS.md](../STATUS.md) 与 [docs/PROJECT_LOG.md](../PROJECT_LOG.md)，不在归档中维护“当前”结论。
