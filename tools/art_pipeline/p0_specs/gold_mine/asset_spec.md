# P0 美术资产生产任务书：古埃及金矿（黄金资源视觉）

> 状态：**P0 PROVISIONAL 技术/视觉原型任务书（IN_REVIEW）**；不属于正式内容包，不代表最终美术规格、风格冻结或已批准批量生产。
> 对应轮次：M1B-R3-C（按 P06–P11 / C v1.2 / MAP_ART_GUIDELINES / ART_DIRECTION 重做）；合规对照见 [PROMPT_COMPLIANCE_M1B-R3.md](../PROMPT_COMPLIANCE_M1B-R3.md)。

## 01 基础信息
- 资产 ID（草稿，非注册 ID）：`p0.environment.gold_mine`
- 中文名：金矿脉（黄金资源视觉样张）
- 类别：resource_visual（gold）；文明：古埃及；时代：Age I
- 版本：P0 draft 2026-12-21（2026-12-22 M1B-R3-C 重做）
- 对应章节：P11/P14/P15、C v1.2 §05/§21、MAP_ART_GUIDELINES、ART_DIRECTION、ASSET_SPECIFICATION、B 古埃及 §02/04。参考方式：规范 + 古埃及图鉴配色参考；无专属参考图；脚本不读取/嵌入参考图；全部原创程序化。

## 02 视觉设计
- 7 块暗岩/赭岩主块（深岩 #4D453E / 赭岩 #7A654D，subdivisions 2–3）+ 4 条浅灰石英脉（#C6BCAF）+ 4 条石英矿脉块 + 14 颗高亮金块（#F2C34D，metallic 0.80，roughness 0.28，emission 0.16）+ 4 条金脉板；上/前面明显高光，小尺寸即可读作金矿。
- 与普通岩石明确区分：更暗岩体 + 石英浅灰 + 金色高光/金属度；不出现木材/石材资源符号。

## 03 建模要求
- 保持画布 **256×256**、锚点 **(128,192)**、无裁切（≥4 px）；高度约 1.0 世界单位；逻辑储量/采集值/碰撞 UNSET（仅 `resource_visual_only="gold"`，不写玩法数值）。
- 可编辑源 `sources/egypt_gold_mine.blend`；Manifest 记录 sprite/shadow/views（front/side/top/material_detail 384×384）/palette/gameplay_values=UNSET_NOT_MODIFIED。

## 04 动画要求
- 本轮静态单态；耗尽/开采动画/再生状态未实现（BACKLOG）。

## 05 渲染要求
- 标准相机 256×256 透明 RGBA + 独立软阴影；正/侧/顶/材质板 384×384 透明 RGBA；不裁切。
- 预览：`previews/environment_views_sheet.png`、`asset_contact_sheet.png`。

## 06 交付要求
- sprite/shadow/views/manifest；Validator 检查 canvas/anchor、RGBA/透明/非空、无裁切、阴影独立柔和、4 项视图文件与哈希；缺视图负向夹具必须失败。

## 07 约束
- 不修改 `game/**`、内容包、Schema/协议、地图/正式资源、`art_assets/**`、A/B/C、P00–P15、ADR/UNSET、`temperate_v1`；不提交二进制/不配 LFS；不出现木材/石材经济资源符号。

## 08 验收状态
- 技术原型：M1B-R3-C 已生成并纳入 Asset Validator v3；状态 **IN_REVIEW**；视觉待负责人确认；耗尽/开采动画、正式资源数值 BACKLOG/UNSET。
- 最终收口：M1B-R3 最终证据目录 `~/.warfire/smoke/m1b-r3-egypt-art-20261222/`（全新从零全量生成；EVIDENCE.md 状态 IN_REVIEW；Validator v3 289/289、runtime 699 files、Godot 6 clean + 6 annotated 截图）；工作目录 `m1b-r3-work-20261222/` 只读保留。
- M1B-R3-E 收口：最终证据目录更新为 `~/.warfire/smoke/m1b-r3e-egypt-art-20261222/`（Validator v3 291/291、699 runtime files；本次修复仅涉地表/水岸/视图表/台账，不改本资产视觉与规格；旧 `m1b-r3-egypt-art-20261222/` 只读保留）。
