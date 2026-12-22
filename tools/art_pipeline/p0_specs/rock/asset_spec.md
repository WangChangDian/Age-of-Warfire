# P0 美术资产生产任务书：古埃及砂岩岩石

> 状态：**P0 PROVISIONAL 技术/视觉原型任务书（IN_REVIEW）**；不属于正式内容包，不代表最终美术规格、风格冻结或已批准批量生产。
> 对应轮次：M1B-R3-C（按 P06–P11 / C v1.2 / MAP_ART_GUIDELINES / ART_DIRECTION 重做）；合规对照见 [PROMPT_COMPLIANCE_M1B-R3.md](../PROMPT_COMPLIANCE_M1B-R3.md)。

## 01 基础信息
- 资产 ID（草稿，非注册 ID）：`p0.environment.rock`
- 中文名：砂岩岩石群（自然障碍物样张）
- 类别：natural_obstacle；文明：古埃及；时代：Age I
- 版本：P0 draft 2026-12-21（2026-12-22 M1B-R3-C 重做）
- 对应章节：P08/P14/P15、C v1.2 §05/§21、MAP_ART_GUIDELINES、ART_DIRECTION、ASSET_SPECIFICATION。参考方式：规范 + 古埃及图鉴配色参考；无专属参考图；脚本不读取/嵌入参考图；全部原创程序化。

## 02 视觉设计
- 由 6 块不规则主岩块（subdivisions 2–3、irregular 0.19–0.24、非对称位置/旋转）+ 7 块基部碎石组成自然轮廓；砂岩（#9A8A73）、暖棕（#B29774）、暗面（#6B6054）、风化顶面（#C1AD8B）四材质，粗糙度 0.88–0.94，体现风化与体积层次。
- 与金矿明确区分：无金色/石英高光/金属矿脉，仅土色砂岩与碎石；与环境灌木/棕榈轮廓区分。

## 03 建模要求
- 保持画布 **256×256**、锚点 **(128,192)**、无裁切（≥4 px）；高度约 0.88 世界单位；逻辑占地/碰撞 UNSET。
- 可编辑源 `sources/egypt_rock.blend`；Manifest 记录 sprite/shadow/views（front/side/top/material_detail 384×384）/palette。

## 04 动画要求
- 本轮静态单态；无破碎/开采动画（BACKLOG）。

## 05 渲染要求
- 标准相机 256×256 透明 RGBA 主 sprite + 独立软阴影；正/侧/顶/材质板 384×384 透明 RGBA；无裁切/无黑白镶边。
- 预览：`previews/environment_views_sheet.png`、`asset_contact_sheet.png`。

## 06 交付要求
- sprite/shadow/views/manifest；Validator 检查 canvas/anchor、RGBA/透明/非空、无裁切、阴影独立柔和、4 项视图文件与哈希；缺视图负向夹具必须失败。

## 07 约束
- 不修改 `game/**`、内容包、Schema/协议、地图/正式资源、`art_assets/**`、A/B/C、P00–P15、ADR/UNSET、`temperate_v1`；不提交二进制/不配 LFS；不出现木材/石材经济资源符号。

## 08 验收状态
- 技术原型：M1B-R3-C 已生成并纳入 Asset Validator v3；状态 **IN_REVIEW**；视觉待负责人确认；变体/动画/正式占地 BACKLOG/UNSET。
- 最终收口：M1B-R3 最终证据目录 `~/.warfire/smoke/m1b-r3-egypt-art-20261222/`（全新从零全量生成；EVIDENCE.md 状态 IN_REVIEW；Validator v3 289/289、runtime 699 files、Godot 6 clean + 6 annotated 截图）；工作目录 `m1b-r3-work-20261222/` 只读保留。
- M1B-R3-E 收口：最终证据目录更新为 `~/.warfire/smoke/m1b-r3e-egypt-art-20261222/`（Validator v3 291/291、699 runtime files；本次修复仅涉地表/水岸/视图表/台账，不改本资产视觉与规格；旧 `m1b-r3-egypt-art-20261222/` 只读保留）。
