# VFX_GUIDELINES：粒子、特效与环境动效规范

> **M0 状态（2026-12-21，TARGET / TRANSITIONAL）：** VFX 继续事件驱动、由权威/回放确认事件触发、受上限/镜头裁剪与 low/reduce_motion 降级约束，不新增每单位粒子节点或 Shader；不得实现玩法规则。2.5D Blender 资产与旧矢量回退边界见 [ADR-0019](../adr/0019-2p5d-blender-art-pipeline.md)，经济只保留食物/黄金与农田永久停用等规则见 ADR-0017。


**级别：MUST**
**目标：有冲击力但不遮挡战局；可降级但不改变玩法。**

## 1. 效果类型

- 命中/受击：闪光、火花、尘土、血迹/替代性命中反馈（依产品内容分级）。
- 弹道/投射物：箭矢轨迹、投射物尾迹、命中爆点。
- 技能/范围：地面范围标记、持续效果、爆发效果。
- 建筑/环境：烟囱、营火、锻造、火灾、旗帜和瀑布。
- 地图气氛：风、雨、雪、薄雾、灰尘和萤火。

## 2. 权威与表现绑定

- 技能伤害、范围、持续时间、冷却、状态附加由 Simulation 处理。
- VFX 仅根据服务器确认事件或回放事件播放；客户端预测特效必须明确标记为可撤销的临时反馈。
- VFX Definition 引用白名单效果模板和参数，不允许内容包执行自定义 GDScript、任意 Shader 代码或场景脚本。
- 视觉效果的持续时间不得作为权威技能持续时间来源。

## 3. 可读性

- 大面积/高亮效果必须短暂且有明确中心，不能覆盖大量单位血条和战术标识。
- 敌我技能范围和伤害区域必须在颜色、形状、边缘动画或图标上可辨。
- 重要技能先显示预警/范围，再表现冲击和持续阶段（按技能设计决定）。
- 视觉噪声与背景纹理冲突时，优先降低背景微细节，不得牺牲关键反馈。
- 特效色彩需遵循语义 Token 和文明表现规范；不能让全部技能只靠颜色区分。

## 4. 质量等级与性能

提供 Low/Medium/High 三档 Presentation Profile：

- Low：降低粒子数量/生命周期/透明叠层，关闭非必要环境粒子和昂贵屏幕后处理。
- Medium：默认目标体验。
- High：允许更多粒子、细节和局部光效，但仍需性能上限。

具体粒子数和发射器并发数不得在没有设备实测时拍脑袋固定；由 `PERFORMANCE_BUDGET.md` 的设备矩阵测量后建立。所有效果支持镜头可见性裁剪、距离 LOD、离屏暂停或降低采样。

## 5. 2D 实现约束

- 优先使用共享 GPUParticles2D/CPUParticles2D 模板、Sprite 动画和轻量 Shader Profile。
- 不为每一棵树、每一个地面 Tile 创建独立高成本发射器。
- 大面积烟雾/天气应考虑分区或屏幕空间共享实现。
- 光照/阴影效果需核实目标移动 GPU 成本，避免全屏多层透明混合。
- 所有 Shader 必须由核心项目审核并登记为模板；内容包只配置允许参数。

## 6. 音效与镜头反馈

VFX 绑定稳定 `audio_event_id` 和 `camera_feedback_profile_id`；音量、衰减、冷却和同类声音并发需由公共音频系统管理。镜头震动/闪屏必须设置强度上限和可关闭选项。

## 7. 验收

- [ ] 不遮挡重要单位、资源和 UI。
- [ ] 只响应权威事件或明确可撤销预测事件。
- [ ] Low 档能明显降成本且信息不丢失。
- [ ] 离屏/远景效果正确裁剪。
- [ ] 没有未登记 Shader/脚本/动态逻辑。
- [ ] 特效并发压力测试通过。
- [ ] 音效/镜头反馈不产生过度干扰。

## 8. 2026-12-17 阶段 5 垂直切片实施状态（历史，非规范）

- 已落地轻量表现：近战命中、远程箭矢/命中线、单位受击瞬态与死亡帧、建筑在建/受损态、建筑完成/摧毁脉冲、科技/升时代脉冲；攻击/死亡/脉冲列表分别上限 32/24/16，绘制前按镜头可见范围裁剪，不创建每单位粒子发射器或 Shader。
- `low` 画质关闭箭头多边形与死亡精灵，改用简化线段/圆点；`reduce_motion=true` 关闭脉冲扩散、放射火花线、动态命中帧与箭矢高亮，仅保留静态目标/线段反馈。
- 当前仅完成 3 建筑、3 单位和 1 个近战命中帧的桌面垂直切片；远程投射物、死亡与脉冲仍以程序化绘制为主，其他建筑/单位继续程序化回退。尚未完成真机性能、并发压力与真实触控/战斗观感人工验收；本节不替代第 7 节正式验收清单。

## 9. 2026-12-17 第二批 VFX 铺量实施状态（非规范）

- 原创图集已包含 7 个 VFX/资源反馈帧：`resource.gather.spark`、`vfx.melee_hit`、`vfx.arrow_flight`、`vfx.arrow_hit`、`vfx.building_destroyed`、`vfx.gather_pulse`、`vfx.build_hammer`。箭矢飞行按方向旋转绘制，命中、建筑摧毁、采集与施工锤击由权威状态/已有表现事件驱动，不改变 Simulation 事件载荷、回放或网络协议。
- Battlefield 保持攻击/死亡/脉冲列表上限与镜头裁剪，不创建每单位粒子发射器或 Shader；`low` 画质与 `reduce_motion=true` 继续走既有降级/静态路径。地形 tile 的无缝边界与轻微重叠只影响地形绘制，不改变地图逻辑、阻挡、视野或小地图语义。
- 桌面 1280×720/960×540 截图归档 `~/.warfire/smoke/ui-ux-batch2-20261217/stage1-*`；真机性能、并发压力、动画观感与真实战斗/触控观感仍待项目负责人人工验收，本节不替代第 7 节正式验收清单。

## 10. 2026-12-17 视觉/音频第三批阶段 3 实施记录（历史基线，非规范）

> 以下为阶段 3 当时 101 帧基线的 VFX 复核；当前 15 个正式 VFX 帧与映射以 §11 为准。

- 三档画质与 `reduce_motion` 复核通过：atlas-backed VFX（近战命中、箭矢飞行/命中、建筑摧毁）在 medium/high 启用，low 关闭并退回简化线段/圆点/单环；`reduce_motion=true` 优先关闭所有动态扩散、箭矢高亮与动态受击帧，仅保留静态目标/线段/环反馈。两者均不改变 Simulation、事件载荷、回放、缩放或小地图语义。
- Battlefield 继续对攻击/死亡/脉冲列表做上限与镜头裁剪；新增 `get_art_metrics()` 暴露 `vfx_art_assets_enabled`、`vfx_motion_enabled` 与可见动画单位数，Art Pipeline 1843 checks 与 Battle Integration 168 checks 通过。桌面 1280×720 / 960×540 截图与观测归档 `~/.warfire/smoke/ui-ux-third-batch-20261217/stage3/`；真机并发压力、真实战斗观感与性能验收仍未完成。

## 11. 2026-12-18 视觉/音频第三批阶段 1 关键 VFX 实施记录（非规范）

- 当前原创 `temperate_v1` 图集提供 15 个正式 VFX/资源反馈帧：`resource.gather.spark`、`vfx.melee_hit`、`vfx.arrow_flight`、`vfx.arrow_hit`、`vfx.building_destroyed`、`vfx.gather_pulse`、`vfx.build_hammer`、`vfx.command_move`、`vfx.command_attack`、`vfx.attack_move`、`vfx.repair_spark`、`vfx.building_completed`、`vfx.age_researched`、`vfx.tech_researched`、`vfx.unit_died`；全部登记于 `ART_MANIFEST.json`/`ART_LICENSES.json`，不引入外部素材或 Shader。
- 事件/状态绑定：MOVE、ATTACK、ATTACK_MOVE、REPAIR 命令标记由 Battlefield `_command_vfx_id()` 解析到对应命令/修复帧，其余 RALLY/BUILD/GATHER 保持既有程序化标记回退；建筑完成、建筑摧毁、升时代、科技完成由权威事件经 `_pulse_vfx_id()` 映射；单位死亡事件携带两帧死亡序列并叠加 `vfx.unit_died`；建造中的建筑绘制 `vfx.build_hammer`，采集资源在确认采集状态下绘制 `resource.gather.spark` 与 `vfx.gather_pulse`，近战与远程攻击分别在命中/投射/命中点使用对应 VFX。表现层不推导或改写权威伤害、资源或胜负。
- 性能与降级：保持既有 attack/death/pulse 列表上限 32/24/16 与屏幕可见性裁剪，不创建每单位粒子节点或 Shader；low 画质关闭 atlas-backed 命中/箭矢/死亡精灵并退回简化线段/圆点/环，medium/high 使用正式帧；`reduce_motion=true` 关闭脉冲扩散、箭矢高亮与动态受击帧，只保留静态反馈。命令标记和瞬态列表清空/过期不触 Simulation。
- 自动验证：Art Pipeline 3932 checks 与 Battle Integration 243 checks 覆盖 15 个 VFX ID、命令/脉冲映射、2 帧死亡反馈、low/reduce 降级及瞬态过期；阶段 1 双分辨率 VFX 截图以分隔网格展示全部正式帧及命令回退，归档 `~/.warfire/smoke/ui-ux-third-batch-20261217/stage1/`。真机并发压力、视觉观感与性能仍待最终人工验收，不写成真机通过。
