# 第十一轮收尾批次 9 证据：大文件性能与后台生命周期

- 状态：**R11-B9-01、R11-B9-02、R11-B9-03 均为“整改中 / 待监督独立复验”**，批次 9 不自行关闭、不进入批次 10。批次 8（R11-B8-01/B8-02/B8-03）及批次 7（含 7.1）已由监督独立复验通过并关闭。
- 基线：worktree `/Users/wangchangdian/Desktop/gitee/Age-of-Warfire-was-batch0`，分支 `was-final-audit-batch0`，HEAD `1d0cc46c36886d3a2a9d51ae9765d3b4595ce976`；保留批次 0～8 全部未提交改动；未 commit/push、未改 `.supervision/`、未改用户原始 GLB。
- 环境：macOS 27.3.1 arm64（Mac17,3 / Apple M5 / 24GB 统一内存）、Blender 5.3.1、Godot 4.8、Google Chrome headless；完整回归使用默认 TMPDIR。

## 1. 真实只读文件与瓶颈

- 56MB 建筑白模：`WarfireAssetStudio/测试GLB模型/古埃及/建筑/white_mesh (4).glb`，**58,814,128 bytes**，SHA-256 `c2e9cdadf431268bf05ea74a889f344665bbb776d936c4c411b8470785d065b6`；1,225,268 顶点、**2,450,558 三角面**、1 mesh / 1 primitive、0 材质 / 0 贴图 / 0 skin / 0 动画；拓扑 27 边界边、123 退化面、0 非法索引/非流形边/松散顶点。
- 贴图角色：`WarfireAssetStudio/测试GLB模型/古埃及/士兵/textured_mesh.glb`，**4,274,744 bytes**，SHA-256 `31ba67149709859a8470984d0936b4446fe70bc24fc94084f236903aeb58efe8`；24,696 顶点、**40,000 三角面**、1 材质 / 1 贴图 / 1 图像。
- 两份文件与 Downloads 原件的 SHA 相同；它们是**只读性能输入，非正式授权美术样本**，未做减面/扁平化/覆盖。

根因：

1. `glb_inspect.py` 把百万级 POSITION/NORMAL/INDICES 全部解码为 Python tuple/list，并用 `Counter[tuple]` 保存数百万条边；56MB 建筑单次检查耗时约 **6.4s**、进程峰值 RSS 约 **1.67GB**。
2. `inspect_glb` 先完整读文件算 SHA 再重读解析；资产详情/前置条件重复触发检查；API 上传 `request.body()` 整包读入并在事件循环同步检查，重复上传大文件仍重算。
3. 图书馆每张资产卡与右侧预览各自创建完整 Three.js `GlbViewer`，大建筑被缩略图/预览/页面重复解析；KeepAlive 对打开资产不限制常驻 WebGL/GLB 数量；OrbitControls damping 条件使活动静态视图每帧重绘 2.45M 三角面；失活恢复还会重置用户相机；加载中取消会留下空 WebGL renderer。

整改：

- **后端紧凑检查**：新增紧凑 `_Vec3Sequence`、零拷贝 `memoryview.cast('f'/'I')` 路径、流式 NORMAL、紧凑拓扑焊接/打包边计数；新增按文件 SHA 强校验的路径 LRU + 内容 SHA 缓存（上限 16，防同字节副本重复解析，修改内容即使恢复 mtime 也失效）；`inspect_glb` 单次读取共享 BIN 视图。实测 56MB 建筑单次检查从约 **6.4s / 1.67GB** 降到约 **3.8s / 588MB**；同路径后续 SHA 复核缓存约 **0.02s**；最终探针后端峰值组 RSS **595.83MB**，首次资产详情 **0.416s**、缓存详情 **0.074s**，重复大文件导入 **0.05s**（内容缓存命中，deduplicated）。
- **流式上传**：前端 `uploadGlb`/`uploadBinary` 直接以 `File/Blob` 作为 fetch body，不再 `arrayBuffer()` 复制；后端 `/api/assets/import` 用 `request.stream()` 分块写临时文件、限制 256MB、`asyncio.to_thread(import_glb_path)` 在线程中检查和提交，临时文件 finally 清理；导入后把检查报告缓存迁移到只读源路径。
- **资源缓存与恢复**：新增 `modelViewCache.ts` 显式策略 **maxResidentViews=6、maxResidentBytes=384MiB（按几何/纹理源字节估算）**，LRU 淘汰最久未用**非活动**视图；淘汰只释放 WebGLRenderer/几何/纹理/骨骼叠加并保留 Vue 实例、未保存草稿与 Blob URL 租约，返回时从缓存 URL 重新装载并恢复相机/片段/播放时间/草稿；活动视图不会被淘汰。
- **大文件缩略图止损**：`LibraryView` 对估算三角面 >100,000 的资产跳过列表缩略 3D 实例，使用轻量占位；选中后的右侧预览与 Inspect 仍加载完整原 GLB（无减面）。库内小模型缩略图/预览带 `cache-when-inactive=false`，离开库即释放 renderer 但保留 Blob 租约。
- **按需绘制与可见性**：`GlbViewer` 仅在有 `needsRender`（动画播放、拖拽/阻尼、显式变更）时调用 `renderer.render`；活动空闲循环不再重复绘制，后台标签/`document.hidden`/离屏停止 RAF；动画失活停止 `<audio>` 并保留 timeline draft/选区/播放时间；websocket 生命周期计数写入 `__WAS_LIFECYCLE__`。
- **取消/失败清理**：加载中的标签离开时 abort `apiBlob` 请求、释放 Blob lease、销毁空 renderer/监听；错误态不保留半加载 model；页面刷新恢复 open tabs/选中资产并只建立一个 WebSocket。

## 2. 聚焦自动化回归

`apps/warfire_asset_studio/backend/tests/test_round11_batch9.py`（5 项）：

- 真实 56MB/40k 文件字节/SHA/几何规模与紧凑路径（拦截大 accessor 回退 tuple list）；精确拓扑/法线/包围盒。
- 同路径 SHA 校验缓存命中、内容变化（保持大小与 mtime）时绝不返回旧报告。
- `/api/assets/import` 流式临时文件、大小限制 413、空文件清理、导入详情前置条件与临时目录清空。
- 前端生命周期接线静态回归（cacheWhenInactive、相机恢复、scheduleRender、visibilitychange、modelViewCache、render frame/websocket 计数、库大模型缩略图止损、fetch body 直接传 File）。

结果：**Ran 5 tests in 4.712s — OK**（`logs/batch9_unit.log`）。

## 3. 真实 Mac 探针（`round11_batch9_probe.py`）

命令：`WAS_BLENDER_PATH=/Applications/Blender.app/Contents/MacOS/Blender WAS_GODOT_PATH=/Applications/Godot.app/Contents/MacOS/Godot PYTHONPATH=apps/warfire_asset_studio/backend apps/warfire_asset_studio/backend/.venv/bin/python apps/warfire_asset_studio/tests/round11_batch9_probe.py`。

- 结果：**`ROUND11_BATCH9_REAL_PROBE_OK`**，**21/21 检查通过**（`probe.json`、`logs/probe.log`）；`probe.json` 含环境、文件 SHA/几何、导入/详情/冷热计时、每切换采样、生命周期/缓存/错误/取消/刷新证据。
- 冷预览（大建筑，读取真实 56MB）：带 40ms/24MBps 临时节流时加载遮罩截图成功，选择到首帧 **477.86ms**（`modelLoadedAt=1492.0ms`、`firstFrameAt=1517.8ms` 为页面相对时钟）；进入大建筑 Inspect **217.18ms**；其余 4 个主视图首次进入约 **211–212ms**。
- 活动空闲：`active_idle_render_delta=0`（循环心跳存在但不再无意义重绘）；隐藏页 `activeRenderLoops=0` 且隐藏 0.6s 内 `renderedFrames` 增量 **0**；恢复可见 `activeRenderLoops>=1`。
- 大建筑相机拖动真实响应约 **90–105ms**；跨标签/缓存淘汰后恢复：`yaw 97.662→97.656`、`elevation 2.103→2.101`（<0.01° 漂移）。
- 动画（真实 `elbow_test` + 本地 `sound.hit_metal`）：播放时音频 `activeAudio>=1`；失活后 `activeAudio=0` 且 `audioStops` 增量为 1；未保存新增事件 `eventCount=2` 保留、选中片段 `elbow_test` 保留、`playhead 0.083→0.083`、相机 `yaw 75.141→75.133 / elevation -6.305→-6.307`；返回后 `playing=false`（按既有策略暂停而非后台继续）。
- 五主标签连续真实点击切换 **20 次**：延迟 average **23.79ms** / max **102.50ms**（含首次缓存重载，无绝对毫秒硬门禁）；DOM nodes **3860→3853**，JS heap **15.0MB→14.1MB**（末样本较首样本下降，未出现无界增长），Chrome 进程组 RSS 采样峰值 **1858.27MB** / 末样本 **1710.45MB**（含 headless Chrome 约 816MB 空载基线及软件 WebGL/共享页重复计，GPU/VRAM 对沙箱不可见）；`activeRenderLoops` 每样本 ≤1，`activeAudio=0`，WebSocket opened=1/active=1，Blob URL 创建数在 20 次切换前后不增。
- 缓存压力：打开 5 主视图 + 动画 + 第 7 静态视图后 `modelCacheEvictions=8`；最终缓存策略 `6 resident / 384MiB` 下 `residentViews=6`、`suspendedViews=9`、`estimatedResidentModelBytes=77,363,004`、resident geometries/textures=6/3；`blobUrlsCreated` 在切换期保持不变，证明恢复复用租约而非重复下载。最终设置页 `activeRenderLoops=0`、render loop `88 starts / 88 stops`、audio `1/1`。
- 错误态：临时 workspace 内错误夹具源文件缺失时 UI 显示“预览加载失败：版本文件缺失”，`hasModel=false`，无半加载 model；截图 `was_round11_batch9_error_1440x849.png`。
- 取消加载：大文件节流加载遮罩出现后离开，`cancel_wall_ms=207.06ms`、`blobLeasesReleased` +1、`activeRenderers` 减少（空 renderer/监听释放），`activeRenderLoops=0`，无半加载状态。
- 刷新：重载后恢复 **9 个 app tabs**、非空选中资产、单一 WebSocket，`browser_errors=[]`。

截图（均真实 Chrome，1440×849/480px/浅色/加载/错误）：

- [加载态 1440×849](screenshots/was_round11_batch9_loading_1440x849.png)
- [大建筑 Inspect 1440×849](screenshots/was_round11_batch9_big_inspect_1440x849.png)
- [大建筑 Inspect 480×849](screenshots/was_round11_batch9_big_inspect_480x849.png)
- [浅色主题 1440×849](screenshots/was_round11_batch9_big_inspect_light_1440x849.png)
- [动画 1440×849](screenshots/was_round11_batch9_animation_1440x849.png)
- [错误态 1440×849](screenshots/was_round11_batch9_error_1440x849.png)

## 4. 回归/构建/只读核对

- `tests/ui_smoke.py`：**`UI_SMOKE_OK`**，18 屏、cards=6、0 browser error（`logs/ui_smoke.log`、`screenshots/ui_smoke_*`）。
- `memory_probe.py`（小模型 5 标签 20 切换既有回归）：**`MEMORY_PROBE_OK`**（`logs/memory_probe_small_5tabs_20switches.log`）。
- `apps/warfire_asset_studio/scripts/run_tests.sh`（Mac 5.3.1/4.8，默认 TMPDIR）：**Ran 315 tests in 884.746s — OK，0 failure / 0 error / 0 skipped**（`logs/full_run_tests.log`）；前端 `vue-tsc --noEmit` 通过，Vite **109 modules / built in 1.10s**。
- 开发者单独前端构建：`vue-tsc` 通过，Vite 109 modules / built in 1.09s（`logs/frontend_build.log`）。
- 只读 SHA：`logs/sha256_verify.log` → **`READ_ONLY_SHA_OK=True`**；原始大/小夹具、两份用户原件、底账 SHA 未变；`git diff --check`、文档链接检查见 `git_diff_check.log` / `docs_links.log`。

## 5. 边界与未验证项

- **不设新产品硬门禁**：本批记录真实耗时、RSS、JS heap、DOM nodes、renderer/cache 轨迹与非回退不变量；没有把毫秒或 MB 阈值晋升为产品验收门槛，后续阈值建议须负责人单独批准。
- 大文件仍只在隔离临时 workspace/Chrome 中读取；未对原件做减面/扁平化，未把开发夹具当正式授权复杂美术样本。
- headless Chrome 进程组 RSS 含约 816MB 空载基线及共享页重复计；无法从浏览器沙箱读取独立 GPU/VRAM 数值，仅记录 Chrome group RSS、JS heap、DOM nodes、CDP TaskDuration 与生命周期资源计数。
- 未做长时浸泡/Retina 2× 压力/多显示器、未在真机移动端或 Tauri 原生 WKWebView 逐按钮验收；未实机 Linux/Blender 4.3.2/Godot 4.7.2，未调用收费 API/上传/安装 TRELLIS.2。
- 旧独立脚本 `frontend_remediation_ui.py` 本轮重跑仍在装配应用按钮处失败，原因是其直接用无 `was_bone_rest v2` 的原始 `mannequin_rig.glb` 期待可应用装配，已被现行权威骨架门禁阻断；该脚本不在 315 项 `run_tests.sh` 内，错误日志保存在 `logs/legacy_frontend_remediation_ui.log`，未放宽任何业务门禁。
