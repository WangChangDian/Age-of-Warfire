# Warfire Asset Studio V1.0 · 开发进度

> 唯一进度入口。每个阶段记录实际完成、测试证据、启动方式、已知问题与下一阶段任务；不把计划写成已完成。

- 当前阶段：**P0 完成；P1 实施中**
- 最近更新：2026-12-25
- 现行架构：[ADR-0028](../adr/0028-lightweight-warfire-asset-studio.md)
- 复用审计：[P0_REUSE_AUDIT.md](P0_REUSE_AUDIT.md)

## 阶段总览

| 阶段 | 状态 | 完成标准摘要 |
|---|---|---|
| P0 复用检查 | **完成** | 环境/既有模块/移交基线/离线测试记录在 `P0_REUSE_AUDIT.md` |
| P1 离线单件 | **进行中** | 静态人偶→检查→模板绑定→动作→动态 GLB→Godot；建筑旁路；失败重试/恢复/版本 |
| P2 批量核心 | 待开始 | 04/09/12，三种勾选、模板覆盖、资源库、批量样例 |
| P3 双产物 | 待开始 | 07/08/06，遮罩、八方向图集、音效事件、Godot 导入 |
| P4 线上静态建模 | 待开始 | 仅静态图生 GLB，fal 队列/模拟响应/计费保护；真实调用不自动发起 |
| P5 骑乘与复杂资产 | 待开始 | 05，战马/战象/战车，座位/乘员/根运动 |
| P6 交付 | 待开始 | 13 页验收、安装包、性能/兼容/恢复记录 |

## P0 记录（2026-12-25）

- 已完整读取 `WarfireAssetStudio/`（README、START_CODEX、docs、ui specs/13 张图、contracts、baseline、examples、tests）。
- 已执行：`tests/offline.py` 通过；`tests/engine.py` 通过 `MANNEQUIN_OK`；`game/godot/tests/run_art_pipeline_tests.gd` 通过 3932 checks。
- 已发现既有基线问题：`tools/ci.sh quick` 在 `check_p1d_age_budget` 缺 `tools/fixtures/p1d_age_budget_scenario.json`；根 `.venv` 缺 numpy 导致旧 `tools/art_pipeline/test_art_pipeline.py` 无法运行；不阻塞本 App，已记录。
- 交接包 `SHA256SUMS` 仅 `START_CODEX.md` 因负责人写入绝对路径而失配，未覆盖该文件。

## P1 实施日志

- 待填：App 骨架、SQLite API、Blender 绑定、Godot 验证、UI 页面、自动化测试与启动方式。

## 启动方式（P1 完成后补充准确命令）

- 后端：`apps/warfire_asset_studio/scripts/run_backend.sh`
- 前端开发：`apps/warfire_asset_studio/scripts/run_frontend.sh`
- 全链路验证：`apps/warfire_asset_studio/scripts/run_tests.sh`
- 桌面 App（P1/P6）：`apps/warfire_asset_studio/scripts/build_app.sh`

## 已知问题 / 未验证

- 交接包测试未在真实付费云服务上执行（约束要求开发/测试禁止发起收费请求）。
- UniRig/Kimodo 未安装，TRELLIS.2 不在 MacBook 安装；P1 使用模板 + Blender 自动权重降级。
- 既有 `tools/ci.sh quick` 在 `check_p1d_age_budget` 因缺旧 fixture 提前退出，不能宣称仓库全量 quick 通过。
- P2-P6 尚未实现；其余页面的占位必须在界面明确标注阶段状态，不伪造完成状态。

## 下一阶段任务

1. 完成 P1 后端 API/SQLite/Job runner：导入、检查、绑定、静态旁路、重试、恢复、版本。
2. 完成 P1 前端高保真中文工作台（优先 01/13/03/06/08/10/11）与真实 Three.js 预览。
3. 跑通 `mannequin_static.glb`、`mannequin_rig.glb`、静态样本的端到端测试与 Chrome/桌面截图。
4. 完成 Tauri 本地服务壳最小启动验证；更新 P1 证据后进入 P2（批量核心）。
