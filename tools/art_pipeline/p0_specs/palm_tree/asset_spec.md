# P0 美术资产生产任务书：古埃及尼罗河棕榈树

> 状态：**P0 PROVISIONAL 技术/视觉原型任务书（IN_REVIEW）**；不属于正式内容包，不代表最终美术规格、风格冻结或已批准批量生产。
> 对应轮次：M1B-R3-C（按 P06–P11 / C v1.2 / MAP_ART_GUIDELINES / ART_DIRECTION 重做）；合规对照见 [PROMPT_COMPLIANCE_M1B-R3.md](../PROMPT_COMPLIANCE_M1B-R3.md)。

## 01 基础信息
- 资产 ID（草稿，非注册 ID）：`p0.environment.nile_palm`
- 中文名：尼罗河枣椰棕榈（trunk / canopy / shadow / full 分层 + 2 个外观变体）
- 类别：tree；文明：古埃及；时代：Age I「尼罗聚落」
- 版本：P0 draft 2026-12-21（2026-12-22 M1B-R3-C 重做：节纹树干、分层弯曲羽叶/叶脉折面、2 变体、正/侧/顶/材质视图）
- 对应章节：P06/P14/P15、C v1.2 §05/§20、MAP_ART_GUIDELINES、ART_DIRECTION、ASSET_SPECIFICATION、B 古埃及 §02/04。参考方式：以规范与古埃及图鉴配色/生态为参考，无专属棕榈参考图；生成脚本不读取/嵌入参考图；全部原创程序化。
- 参考图路径/SHA 记录：见 PROMPT_COMPLIANCE_M1B-R3.md §1（古埃及图鉴 5 张；`image2.jpg` 已被负责人提交 `47e5cd0` 删除，不再可引用/无需查看，历史记录保留）。

## 02 视觉设计
- 树干：14 段略 S 弯曲收分锥段（底半径 0.175 → 顶 0.097）+ 13 道凸起叶痕环（深浅交替、轻微倾斜/厚度变化）+ 冠部叶鞘/根盘（7 条板根）+ 棕榈纤维噪声材质，避免光滑圆柱。
- 树冠：21 片分层羽叶（外圈 10、中圈 7、内层 4）沿二次曲线拱起下垂，V 形折面 + 中肋 + 锯齿状叶缘 + 轻微扭转；深/中/浅三档叶色分层；4 串椰枣（每串 8 颗）垂挂冠下。
- 变体：`variant_a`（默认）与 `variant_b`（树干倾角/高度 +0.05、叶序角度偏移、叶片长度微差、日期位置微差）为轻微外观变体；4–8 全变体列 BACKLOG。两变体共享同一材质库/比例/锚点。
- 分层：`trunk`、`canopy`、`shadow`（独立径向软阴影，可单独隐藏）、`full_preview` 同锚点 (192,392)，重叠时 trunk+canopy 同 sort_y，shadow 为对象下方独立层。

## 03 建模要求
- 画布/锚点保持 **384×448 / (192, 392)**；模型总高约 3.0–3.05 世界单位；所有图层不裁切（alpha bbox 距边 ≥4 px）。
- 可编辑源 `sources/egypt_palm_tree.blend`；Manifest 记录 layers、variants（variant_a/variant_b 路径与哈希）、views（front/side/top/material_detail 384×384）、palette 材质标签。
- 逻辑占地/碰撞/遮挡规则 UNSET；sort-key 位置关系仅作 P0 演示。

## 04 动画要求
- 本轮为静态样张；风摆/摇曳动画、LOD 变体切换策略未实现（BACKLOG）。

## 05 渲染要求
- 统一标准正交 Yaw45/Elev30 相机渲染主图层（384×448 透明 RGBA）；正/侧/顶正交与材质细节 384×384（材质板使用与模型相同材质库）；阴影为独立软 alpha 渐变；透明边缘无黑白镶边（Validator 保持林冠半透明边缘亮度/极端值检查）。
- 预览：`previews/environment_views_sheet.png`（含 variant_a/variant_b 与四视图）、`asset_contact_sheet.png`、`palm_tree_full_preview.png`、`palm_tree_trunk.png`、`palm_tree_canopy.png`、`palm_tree_shadow.png`、`palm_tree_variant_b_full_preview.png`。

## 06 交付要求
- 图层 PNG、变体 PNG、四视图 PNG、材质细节板、Manifest 哈希与视图清单；Validator 检查 canvas/anchor、图层 RGBA/透明/非空、阴影独立柔和、林冠透明边缘、无裁切、两变体哈希不同、4 项视图文件/哈希；负向夹具缺 props 视图必须失败。

## 07 约束
- 不修改 `game/**`、内容包、Schema/协议、地图/正式资源、`art_assets/**`、A/B/C、P00–P15、ADR/UNSET、`temperate_v1`；不提交二进制、不配置 LFS；不引入非古埃及生态物种或外部素材。

## 08 验收状态
- 技术原型：M1B-R3-C 已生成并纳入 Asset Validator v3；状态 **IN_REVIEW**。
- 视觉/负责人验收待确认；4–8 全变体、风摆动画、正式占地/遮挡规则 BACKLOG/UNSET。
- 最终收口：M1B-R3 最终证据目录 `~/.warfire/smoke/m1b-r3-egypt-art-20261222/`（全新从零全量生成；EVIDENCE.md 状态 IN_REVIEW；Validator v3 289/289、runtime 699 files、Godot 6 clean + 6 annotated 截图）；工作目录 `m1b-r3-work-20261222/` 只读保留。
- M1B-R3-E 收口：最终证据目录更新为 `~/.warfire/smoke/m1b-r3e-egypt-art-20261222/`（Validator v3 291/291、699 runtime files；本次修复仅涉地表/水岸/视图表/台账，不改本资产视觉与规格；旧 `m1b-r3-egypt-art-20261222/` 只读保留）。
