# BLD-CAP-03：AI 多模态视觉反馈闭环（M1B-R3 审计 → CAP 沙盒 2 轮迭代，IN_REVIEW）

> 状态：**IN_REVIEW**；AI 视觉仅作**评审辅助**，不替代项目负责人视觉验收，不代表正式资产/P0 冻结。仅修改 CAP 沙盒脚本/场景与 smoke 证据；未修改已提交 M1B-R3 证据、`art_assets/**`、`tools/art_pipeline` 资产、产品/内容包/Schema/协议/地图/A-B-C/P00–P15/ADR/UNSET/`temperate_v1`。
> 证据目录：`~/.warfire/smoke/m1-blender-capability-20261222/visual_loop/`

## 1. 多模态读图事实声明（是否真实使用）

- **是，真实使用当前 Agent 多模态读图能力**：本轮通过 OpenCode `read` 工具实际打开并查看 5 张已提交 M1B-R3 最终渲染/预览 PNG 以及随后生成的沙盒渲染图；工具返回了真实图片附件，下面的观察来自可见画面而非记忆或猜测。
- 未使用图片生成/编辑模型伪造“修复前后”；沙盒修改全部是确定性的 Blender Python 脚本/场景参数变更（`tools/blender_capability/scripts/visual_loop_sandbox.py`），由 Blender 5.3.1 实际重渲染。
- 审计输入（只读，未修改）：
  - `~/.warfire/smoke/m1b-r3-egypt-art-20261222/screenshots/01_standard_1280x720.png`
  - `.../screenshots/04_directions_idle_walk_1280x720.png`
  - `.../screenshots/05_teamcolor_quality_tiers_1280x720.png`
  - `.../previews/town_center_views_sheet.png`
  - `.../previews/environment_views_sheet.png`
  - 路径/SHA-256/操作记录：`visual_loop/input_images.json`（5 张均实际读图；未写入旧目录）。

## 2. 首轮缺陷清单（按检查表，真实画面观察）

完整表见证据 `visual_loop/round1_checklist.md`；摘要：

| 检查维度 | 观察 | 缺陷/改进机会 |
|---|---|---|
| 人体比例/轮廓剪影 | 村民头巾/头部偏大、四肢偏短粗、手臂外展生硬；小尺寸下手/工具/编篮与躯干轮廓易粘连；背面/侧面可读但偏钝 | 头身比、颈肩腰分离、腿长与手臂弯曲需改善 |
| 历史文化特征 | 蓝白条纹头巾、宽领、白裙/蓝前板、凉鞋、锄具/编篮、棕榈节纹、泥砖塔门/木梁/遮阳棚等古埃及母题可辨 | 宽领/前板/褶裥/金饰层次在小尺寸不够突出；建筑表面层次有限 |
| 材质粗糙度与层次 | 泥砖/砂岩/岩石/金矿/浆果区分较好；地表/叶面有程序化颗粒 | 皮肤/亚麻略均匀偏塑料；棕榈叶/灌木叶片块面偏亮；水面/沙地重复 |
| 光照阴影 | 三点光/暖冷关系已建立，透明输出与阴影可读 | 角色/树木/建筑接触阴影弱、落地感不足；角色与沙地/木色接近时分离度有限 |
| 队色局部与饱和度 | 05 四队色与 High/Low 蓝/红可辨，未整身染色 | 远处局部面积偏小、饱和度偏低；可在头带/腰封/臂带/盾缘加强 |
| 构图与 P00 风格 | 01 城镇中心居中、环境/资源/角色成组，半写实历史幻想方向可辨 | 前景棕榈叶遮挡屋顶、角色分散；整体仍偏低模/玩具感（P0 PROVISIONAL 预期） |
| 方向 | 04 严格 N,NE,E,SE,S,SW,W,NW；N 背面/S 正面/E 右侧/W 左侧正确 | 方向无错误；暗背景/低档细节损失属预期 |
| 移动端可读性 | 约 100px 高角色轮廓/头巾/裙子/工具可辨 | 手指、工具细端、浆果、高光在缩小/低档损失；接触阴影弱降低落地感 |

## 3. CAP 沙盒两轮迭代（before → round1 → after）

证据：`visual_loop/renders/{before,round1,after}_1280x720.png` + `*_params.json`、`visual_loop/before_after_comparison.png`、`visual_loop/round1_modifications.md`、`visual_loop/round2_modifications.md`、`visual_loop/modifications.json`、`visual_loop/render_stats.json`、`visual_loop/logs/render_*.log`。

- 沙盒脚本：`tools/blender_capability/scripts/visual_loop_sandbox.py`（独立的程序化古埃及守卫/路边神龛/棕榈/岩石/地表小场景；只输出到 smoke `visual_loop/`，不接入资产）。
- **before**：复现首轮典型缺陷：`head_scale=1.28`、`leg_len=0.58`、`arm_len=0.62`、手偏大；无宽领/褶裥/金饰；材质无噪声/凹凸；单平光；无接触阴影；队色 `sat=0.35` 且面积小；角色/神龛/棕榈构图拥挤重叠。
- **round 1**（针对首轮缺陷的沙盒修改，实渲染后再多模态读图复检）：
  - 比例：头 `0.94`、手 `0.95`、腿 `0.78`、躯干 `0.66`、臂 `0.72`、肩宽 `0.44`；增加肘/膝/手体块与微曲手臂。
  - 文化/服饰：头巾条纹 `3→7`、侧垂片、四层 usekh 宽领圆环、短裙 7 道褶裥、蓝前板、腰带/队色腰封/臂带/盾缘/盾心/垂饰。
  - 材质：皮肤/亚麻/泥砖/石/木/叶/水全加 Noise→Bump 与粗糙度变化；金色/青铜 metallic/roughness 区分。
  - 光照：单平光 → 暖主光 Area + 冷补光 Area + 暖背光 Rim；AgX + Medium High Contrast、exposure +0.15；启动接触阴影。
  - 队色：`team_sat 0.35→0.95`、面积 `small→medium`（仍只局部）。
  - 构图：ortho_scale `14.0→11.8`、目标点调整；角色分开、主体放大；背景饱和 `1.0→0.88`。
- **第 2 轮复检（实际再次读取 round1/before 图）发现的遗留缺陷**：
  1. 角色下装/脚部仍与神龛屋顶木梁局部重叠；
  2. 四层宽领为独立圆环，像浮空套环而非贴合肩部；
  3. 棕榈叶仍是平板矩形，缺少弯曲/收尖；
  4. 前板/腰布缺金色边饰层次；
  5. 接触阴影偏硬/偏淡；
  6. 整体仍偏亮偏灰、主次清晰度可再加强。
- **round 2 / after**（针对上述 6 点的沙盒修改）：
  - 构图：守卫重新布置到前景分离位置（蓝队 `(-1.35,-1.45)` 略大、红队 `(0.95,-1.55)` 略小），避开神龛梁；`ortho_scale=11.8`、`exposure=+0.18`、look=`High Contrast`。
  - 比例微调：头 `0.90`、腿 `0.82`、躯干 `0.68`、臂 `0.74`、手 `0.92`。
  - 宽领：改为 4 层贴合肩部的浅锥台 usekh 宽领 + 金珠，倾角 18°。
  - 金饰：新增金色眉带、额前 uraeus 蛇饰、前板金边与裙摆暗边；头巾条纹 `7→8`。
  - 棕榈叶：9 片平板矩形叶替换为 11 片程序化菱形截面、弯曲下垂、收尖的叶片网格。
  - 接触阴影/配色：径向 alpha 渐变的软接触阴影（DITHERED，中心约 0.45–0.58 向边缘淡出）；背景降饱和 `0.72`；皮肤改低饱和暖棕 `#9E6038`、亚麻略压亮、bump/roughness 微调。
- **量化辅助（320×180 采样，非正式指标）**：before → round1 → after：平均亮度 `64.0→110.07→111.66`，亮度标准差 `41.36→49.64→47.75`，平均饱和 `0.2031→0.2536→0.2419`，鲜明蓝/红像素计数 `0/36→189/222→213/194`；体现队色与对比度从 before 显著增强，round2 在控饱和同时保住队色可读性（准确统计见 `visual_loop/render_stats.json`）。
- **最终观察**：after 图中棕榈叶形态、两名守卫分离度、蓝/红队色局部（头带/臂带/腰封/盾缘）、层叠宽领/金眉带/金边、软接触阴影和构图对比均较 before/round1 改善；画面仍为 CAP 沙盒程序化几何，非生产级资产。
- **遗留限制（如实披露）**：蓝队角色下装与神龛梁仍存在轻微遮挡，需第 3 轮或改镜头/布局；角色仍为基础体块，没有生产级雕刻/拓扑/手指/布料褶皱；软接触阴影近看有轻微 dither 噪点；只验证单帧 1280×720，未做动画/多视角/性能评估。该闭环证明“AI 读图 → 缺陷清单 → 沙盒修改 → 重渲染 → 复核/对比”流程可行，不代替负责人验收或正式资产审核。

## 4. 复现命令

```bash
VL="$HOME/.warfire/smoke/m1-blender-capability-20261222/visual_loop"
BLENDER="/Applications/Blender.app/Contents/MacOS/Blender"
for stage in before round1 after; do
  BLENDER_USER_CONFIG="$VL/blender_config" BLENDER_USER_SCRIPTS="$VL/blender_scripts" \
    "$BLENDER" --background --factory-startup \
    --python tools/blender_capability/scripts/visual_loop_sandbox.py -- \
    "$stage" "$VL/renders/${stage}_1280x720.png" "$VL/renders/${stage}_params.json" \
    > "$VL/logs/render_${stage}.log" 2>&1
done
```

`before_after_comparison.png` 由外部 `/usr/bin/python3` + Pillow 合成；`input_images.json`/`modifications.json`/`render_stats.json` 为证据记录。未引入任何 Blender 插件/外部模型/二进制。
