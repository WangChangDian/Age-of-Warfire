# P0 美术资产生产任务书：古埃及浆果丛（食物资源视觉）

> 状态：**P0 PROVISIONAL 技术/视觉原型任务书（IN_REVIEW）**；不属于正式内容包，不代表最终美术规格、风格冻结或已批准批量生产。
> 对应轮次：M1B-R3-C（按 P06–P11 / C v1.2 / MAP_ART_GUIDELINES / ART_DIRECTION 重做）；合规对照见 [PROMPT_COMPLIANCE_M1B-R3.md](../PROMPT_COMPLIANCE_M1B-R3.md)。

## 01 基础信息
- 资产 ID（草稿，非注册 ID）：`p0.environment.berry_bush`
- 中文名：浆果丛（食物资源视觉样张）
- 类别：resource_visual（food）；文明：古埃及；时代：Age I
- 版本：P0 draft 2026-12-21（2026-12-22 M1B-R3-C 重做）
- 对应章节：P11/P14/P15、C v1.2 §05/§21、MAP_ART_GUIDELINES、ART_DIRECTION、ASSET_SPECIFICATION、B 古埃及 §02/04。参考方式：规范 + 古埃及图鉴配色参考；无专属参考图；脚本不读取/嵌入参考图；全部原创程序化。

## 02 视觉设计
- 26 片放射排列扁平叶簇（深/中/浅三绿）+ 4 个绿色核心体形成饱满体积；56 颗红/橙/紫红浆果（半径 0.062，部分成对）分布于外层前/上部，小尺寸即可读作可采集食物；浆果粗糙度 0.42–0.46 高光区别于哑光叶片。
- 不出现木材/石材/金矿符号；与装饰性沙漠灌木明确区分（红色果实 + 更圆润叶丛）。

## 03 建模要求
- 保持画布 **256×256**、锚点 **(128,192)**、无裁切（≥4 px）；高度约 0.98 世界单位；逻辑储量/采集值/碰撞 UNSET（仅 `resource_visual_only="food"`，不写玩法数值）。
- 可编辑源 `sources/egypt_berry_bush.blend`；Manifest 记录 sprite/shadow/views（front/side/top/material_detail 384×384）/palette/gameplay_values=UNSET_NOT_MODIFIED。

## 04 动画要求
- 本轮静态单态；采集消耗/再生状态/晃动动画未实现（BACKLOG）。

## 05 渲染要求
- 标准相机 256×256 透明 RGBA + 独立软阴影；正/侧/顶/材质板 384×384 透明 RGBA；不裁切。
- 预览：`previews/environment_views_sheet.png`、`asset_contact_sheet.png`。

## 06 交付要求
- sprite/shadow/views/manifest；Validator 检查 canvas/anchor、RGBA/透明/非空、无裁切、阴影独立柔和、4 项视图文件与哈希；缺视图负向夹具必须失败。

## 07 约束
- 不修改 `game/**`、内容包、Schema/协议、地图/正式资源、`art_assets/**`、A/B/C、P00–P15、ADR/UNSET、`temperate_v1`；不提交二进制/不配 LFS；不引入木材/石材资源符号。

## 08 验收状态
- 技术原型：M1B-R3-C 已生成并纳入 Asset Validator v3；状态 **IN_REVIEW**；视觉待负责人确认；耗尽/采集动画、正式资源数值 BACKLOG/UNSET。
- 最终收口：M1B-R3 最终证据目录 `~/.warfire/smoke/m1b-r3-egypt-art-20261222/`（全新从零全量生成；EVIDENCE.md 状态 IN_REVIEW；Validator v3 289/289、runtime 699 files、Godot 6 clean + 6 annotated 截图）；工作目录 `m1b-r3-work-20261222/` 只读保留。
- M1B-R3-E 收口：最终证据目录更新为 `~/.warfire/smoke/m1b-r3e-egypt-art-20261222/`（Validator v3 291/291、699 runtime files；本次修复仅涉地表/水岸/视图表/台账，不改本资产视觉与规格；旧 `m1b-r3-egypt-art-20261222/` 只读保留）。
