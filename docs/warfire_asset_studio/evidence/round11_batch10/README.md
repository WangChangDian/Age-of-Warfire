# 第十一轮收尾批次 10：预处理页、界面简化与 Mac WebView 验收

> 状态：**R11-B10-01 / R11-B10-02 / R11-B10-03 整改中 / 待监督独立复验**。未 commit/push、未修改 `.supervision/`、未修改用户原始 GLB、未调用收费 API/上传/安装 TRELLIS.2。
> 基线与正式环境：`was-final-audit-batch0` / `HEAD=1d0cc46c36886d3a2a9d51ae9765d3b4595ce976`；macOS 27.3.1 arm64 + Blender 5.3.1 + Godot 4.8。

## 1. 结论摘要

- **R11-B10-01（预处理页能力边界）**：逐项校正页面的真实行为——统一尺寸/自动贴地仅是后续绑前校准/绑定默认值，本页只读不改原件；静态/非人形明确禁用；校正朝向继续禁用并给出可见原因与重新导入入口；3D 定位继续禁用并显示原因；居中复位变为真实相机复位；重新检测显式绑定页面当前版本；无边界孔洞时禁用“填补”；退出修复预览明确“候选保留”；确认应用只应用预览阶段已复检的不可变候选；已发布缓存预览不得再伪装成候选；修复结果展示贴图/UV 人工复核提示；资产类别与下一步按钮/路由一致；治理加载完成前不让主按钮误放行。
- **R11-B10-02（界面简化与交互一致性）**：通知支持多条堆叠、逐条关闭、悬停/键盘聚焦暂停恢复、错误/成功可访问语义、操作入口（查看快捷键/打开任务中心）、模态上方可关闭且焦点不逃逸；54 条术语全部由帮助索引逐项触发，单一 tooltip、外部点击关闭、Esc 只关 tooltip、键盘还焦；帮助弹窗补齐双栏/快捷键/可滚动索引样式；长名称在状态栏、标签、Equipment 徽标、Batch 单元格、Library 列表与未保存模态中不再越界；补齐模型子导航“模型对比”真实入口；WKWebView 480px 为原生 macOS 交通灯预留安全区，抽屉实际鼠标可点。
- **R11-B10-03（真实 Tauri/WKWebView 与回归）**：重建最新 Release `.app`（`WAS_BUNDLE_VERIFY_OK files=2414 macho=98 bytes=91456554`、`WAS_RELOCATED_SMOKE_OK`、strict codesign 通过）；真实 Tauri/WKWebView 在同源生产 payload 上跑通 13 页 × 4 布局（1440×849、1024×768、480×849、1440×849 浅色），**52 个页面场景 / 60 张 WKWebView 截图**，另验证通知、键盘焦点、54 术语、长文件名、预处理居中、错误态与 480 抽屉真实鼠标点击；真实 Chrome **63 张截图 / 52 布局场景 / 0 browser error**。
- **UI54**：本批逐条结果见 [`ui54_results.csv`](ui54_results.csv)：**通过 15、部分 9、未执行 30（不计通过）**；只有本批实际验证的 15 个布局/窗口/键盘子项计为通过，缺样或超出本批范围的 30 项保持“未执行”。

## 2. 根因与修复

### 2.1 R11-B10-01

| 根因 | 修复 |
|---|---|
| `InspectView.vue` 把“统一尺寸/自动贴地”显示成当前页开关，但只写设置；静态/非人形看起来也可操作 | 增加只读边界横幅与资产类别判断；仅人形可编辑后续绑定默认值，静态/非人形禁用并解释；目标身高输入保存后经真实绑定链消费，检查/修复/静态导出不暗中变换原件 |
| “居中”按钮禁用；`GlbViewer` 已有 `applyCameraView` 但未暴露 | `GlbViewer` 暴露 `resetView()`，切换 `glbUrl` 清除旧相机状态；Inspect 按钮等待 viewer ready 后真实复位，不改模型 |
| 无边界孔洞仍可勾“填补”；重新检测不带版本，派生版本后检查旧源 | 边界边为 0 时禁用填孔并解释；重新检测携带当前显示版本 `source_version`，按钮/提示明确“当前版本结构检查” |
| 预览缓存命中已发布版本时仍标“候选未发布”；应用文案暗示再次复检；退出预览文案暗示销毁候选；纹理人工复检提示未显示 | 仅 `result.candidate===true` 进入候选；候选必须 `state=candidate` 才可确认；文案改为“预览阶段已通过技术复检，确认应用只激活不可变候选”；退出文案明确候选保留；显示 `texture_recheck_required` 人工复核提示 |
| 下一步按钮只区分人形与静态，equipment/mount/vehicle/chariot 文案与路由不符；治理异步加载存在状态窗口 | `nextMode/nextActionLabel/nextActionIcon` 统一映射静态导出、绑骨、装备挂点、骑乘装配；治理 key 未加载完成时禁用下一步与修复按钮，并在变化时清空旧治理状态 |

真实正反例：`round11_batch10_ui.py` 在临时 workspace 生成真实开口盒 GLB → Blender 5.3.1 + Godot 4.8 生成候选 `v0002`，`latest` 保持 `v0001`、源 GLB SHA 不变；退出预览候选保留；再次进入并确认后 `v0002` 发布、源 SHA 仍不变；对旧源同参数缓存 preview 返回 `candidate=false/cache_hit=true/v0002`，前端不会再次显示为候选。证据：[`chrome_ui_probe.json`](chrome_ui_probe.json)、[`chrome_repair_candidate_1440x849.png`](screenshots/chrome_repair_candidate_1440x849.png)。

### 2.2 R11-B10-02

- **通知**：`store.ts` 为每条 toast 维护独立剩余时间，新增 `setToastStackPaused` / `removeToast` / `ToastAction`；`App.vue` 在 `pointerenter/leave/focusin/focusout` 暂停/恢复；错误 `role=alert` 与 `x` 图标、成功 `role=status`；操作按钮可路由或打开帮助；模态上方通知可关闭且显式还焦到当前 dialog 的 autofocus；`api.ts` 提取结构化 `detail.message/code`。
- **54 术语**：新增 `termHelpRegistry.ts` 保证单活动提示；`TermHelp.vue` 支持 hover/focus/click/Enter/Space、外部 pointerdown、Esc 捕获关闭并还焦；滚动时重定位 tooltip 而不是因内部列表滚动误关；帮助索引把 54 个词全部变成真实 `TermHelp` 按钮。
- **布局/长名称**：新增帮助双栏与快捷键样式、`term-index-list` 可滚动网格；状态栏/未保存模态 `overflow-wrap:anywhere`；Equipment 中央徽标 ellipsis；Batch `min-width:0` 与单元格 ellipsis；Library 列表名称 ellipsis/title；`ModelSubnav` 补真实“模型对比”链接。
- **原生 WKWebView 发现并修复**：小窗口 Tauri 覆盖式标题栏在 480px 时原生交通灯压住“打开主导航”。原始 AX 证据：toggle `x=36,w=48`，交通灯 `x=38..100`；修复 `html.is-tauri .titlebar { padding-left: 92px; }` 后 toggle `x=122,w=48`，与交通灯无重叠，真实鼠标点开抽屉并导航到动画页。

### 2.3 R11-B10-03

- 构建最新 Release：`apps/warfire_asset_studio/scripts/build_app.sh release` 真实执行 `vue-tsc --noEmit`、Vite build、payload、Tauri app、strict codesign、`package_verify --smoke`、 relocated smoke 与发布到 `apps/warfire_asset_studio/dist/Warfire Asset Studio.app`；最终产物 93MB，未修改任何签名/公证配置。
- 真实 WKWebView 探针 [`round11_batch10_wkwebview.py`](../../../../apps/warfire_asset_studio/tests/round11_batch10_wkwebview.py) 使用打包 App 的临时副本（仅临时改 `CFBundleIdentifier` 并 ad-hoc 重签以隔离 WKWebView 存储）、隔离 HOME/workspace/run 环境，通过 macOS Accessibility API + `screencapture -l` 驱动真实 Tauri 窗口；不启用 Chrome，不碰真实 workspace/安装 App。

## 3. 红 → 绿证据

| 发现（失败态） | 触发/证据 | 修复后结果 |
|---|---|---|
| Chrome 1440 Batch 长名称导致 workspace 横向溢出 | `wsScrollW=1406 > wsClientW=1348`，截图显示长资产名撑开表格/布局 | `min-width:0` + ellipsis 后 52/52 布局 `docW/bodyW/wsScrollW` 不溢出；`chrome_ui_probe.json` 全绿 |
| Chrome 未保存模态长标签横向溢出 | 1024 宽 `scrollW=1426 > clientW=518` | 加 `.unsaved-modal .modal-body{min-width:0}` 与列表 `overflow-wrap:anywhere` 后 480/1024 均无溢出，按钮在视口内 |
| 真实 WKWebView Equipment 长名称徽标越界 | AX 检测 `long_name_out_of_bounds=1`，截图显示长名称覆盖中央面板 | `.phase-asset-badge` ellipsis 后 52 个 WKWebView 场景 `long_name_out_of_bounds=0` |
| 真实 WKWebView 480 交通灯遮挡抽屉入口 | AX toggle `x=36,w=48` 与交通灯 `x=38..100` 重叠；Chrome 无 Tauri 标题栏不出现此问题 | `padding-left:92px` 后 toggle `x=122,w=48`，`native_480_drawer.mouse_opened=true/mouse_navigated=动作库`，无重叠 |
| a11y 480 toast 增加操作按钮后高度超过标题栏区 | 旧断言 `bottom=56.375 > 48`（叠加动作按钮与较长提示） | 缩短全局保存提示文案；新增按钮与关闭按钮仍可命中，最终 `bottom=42`，`A11Y_UI_OK` |
| WKWebView 不暴露 `role=tooltip` 的 AX 节点，AXPress 也不触发 ARIA `span` click | 原生探针初次按 AXPress 未出现 tooltip 文本；截图可确认真实鼠标 hover/click 后 tooltip 可见 | 改为真实鼠标点击 + WKWebView 窗口截图像素差；54 个术语按钮全部出现在 AX 集合并与 `terms.ts` 精确匹配，Chrome 逐条验证 54 条完整 tooltip 文本；原生 hover/popup/second/outside/Esc 图像差均通过，详见 `wkwebview_probe.json` |

> 中间失败探针快照保存在 `logs/red_probe_attempts/`，其中包含探针适配阶段失败，不作为最终产品状态；最终状态只以 `chrome_ui_probe.json` / `wkwebview_probe.json` 与本 README 为准。

## 4. 回归与真实命令

### 4.1 聚焦后端契约

命令：

```bash
PYTHONPATH=apps/warfire_asset_studio/backend apps/warfire_asset_studio/backend/.venv/bin/python \
  -m unittest apps.warfire_asset_studio.backend.tests.test_round11_batch10 -v
```

结果：**Ran 3 tests in 0.001s — OK**。覆盖：预处理边界/相机/候选语义、通知暂停/动作/焦点/错误语义、54 术语索引与外部点击/Esc/还焦契约（`backend/tests/test_round11_batch10.py`）。

### 4.2 完整 Mac 回归

```bash
export WAS_BLENDER_PATH=/Applications/Blender.app/Contents/MacOS/Blender
export WAS_GODOT_PATH=/Applications/Godot.app/Contents/MacOS/Godot
apps/warfire_asset_studio/scripts/run_tests.sh
```

结果：**Ran 318 tests in 934.261s — OK（0 skipped）**；前端 `vue-tsc` 通过，Vite **110 modules / built in 1.58s**；日志 [`logs/full_run_tests.log`](logs/full_run_tests.log)。既有 315 项保留 + 3 项新契约回归，无删除/跳过/xfail。

### 4.3 真实 Chrome 聚焦回归

```bash
WAS_BLENDER_PATH=/Applications/Blender.app/Contents/MacOS/Blender \
WAS_GODOT_PATH=/Applications/Godot.app/Contents/MacOS/Godot \
apps/warfire_asset_studio/backend/.venv/bin/python apps/warfire_asset_studio/tests/round11_batch10_ui.py
```

结果：**`ROUND11_BATCH10_UI_OK`，screenshots=63，layouts=52，browser_errors=0**。覆盖空库/加载（延迟 fetch）/错误+重连接、13 页×4 布局、480 抽屉、真机中预处理边界/目标身高持久化/相机复位/当前版本重检、equipment/mount/static 下一步、真实开口盒修复候选边界、通知堆叠/暂停/动作/模态还焦、帮助键盘、54 术语逐条文本、480 术语布局、长名称未保存模态（480/1024）。证据：`chrome_ui_probe.json`、`logs/chrome_ui_probe.log`、`screenshots/chrome_*`。

### 4.4 真实 Tauri / WKWebView

```bash
WAS_BLENDER_PATH=/Applications/Blender.app/Contents/MacOS/Blender \
WAS_GODOT_PATH=/Applications/Godot.app/Contents/MacOS/Godot \
apps/warfire_asset_studio/backend/.venv/bin/python apps/warfire_asset_studio/tests/round11_batch10_wkwebview.py
```

结果：**`ROUND11_BATCH10_WKWEBVIEW_OK`，pages=52（13×4），screenshots=60，terms=54**。环境：macOS 27.3.1 (26C91) arm64，WebKit `CFBundleShortVersionString=22626`，链接 WebKit current version `626.1.17`；隔离 backend 使用复制 App 的 bundled Python、health ok，真实 App 副本主二进制/前端索引 SHA 写入 `wkwebview_probe.json`。覆盖：13 页四布局、浅色实际亮屏（dark mean 39.42 → light mean 239.10）、真实相机拖动后居中复位（图差 0.9076 → 0.0378）、通知堆叠/逐条关闭/动作打开帮助/模态关闭还焦“关闭帮助”、Tab 焦点陷阱 10 步全留在 dialog、Esc 还焦“打开帮助与快捷键”、54 术语按钮集合与 `terms.ts` 精确匹配、hover/click/second/outside/Esc 像素级验证、480 抽屉真实鼠标打开并导航、错误态重试按钮。证据：`wkwebview_probe.json`、`logs/wkwebview_probe.log`、`logs/wkwebview_ax/*.json`、`screenshots/wkwebview_*`。

### 4.5 既有 Chrome UI 回归与打包

- `tests/ui_smoke.py` → **`UI_SMOKE_OK`**，18 屏、cards=6、0 browser error（`logs/ui_smoke.log`、`screenshots/ui_smoke_*`）。
- `tests/a11y_ui.py` → **`A11Y_UI_OK`**，含深/浅对比度、帮助/模态焦点、480 抽屉、toast 还焦、任务筛选、标签语义；`logs/a11y_ui.log`、`screenshots/a11y_*`。
- `tests/round11_batch2_precondition_ui.py` → **`ROUND11_BATCH2_PRECONDITION_UI_OK`**；`logs/round11_batch2_precondition_ui.log`。
- `tests/round11_batch3_governance_ui.py` → **`ROUND11_BATCH3_GOVERNANCE_UI_OK`**；`logs/round11_batch3_governance_ui.log`。
- `tests/round11_batch4_calibration_ui.py` → **`ROUND11_BATCH4_CALIBRATION_UI_OK`**；`logs/round11_batch4_calibration_ui.log`。
- `scripts/build_app.sh release` → **`WAS_APP_READY .../dist/Warfire Asset Studio.app`**；`WAS_BUNDLE_VERIFY_OK files=2414 macho=98 symlinks=0 sbom_packages=514 bytes=91456554`；`WAS_RELOCATED_SMOKE_OK`；strict codesign 通过；`logs/build_app_release.log`。

## 5. UI54 逐条口径

`ui54_results.csv` 以审计原始 54 行为底稿，保留原列并追加 `实际结果 / 证据路径 / 环境 / 说明`：

- **通过 15 项**：13 个页面/主要子页布局（四布局 Chrome+WKWebView 实测），以及 WAS-051 小屏/大屏、WAS-052 键盘帮助焦点。
- **部分 9 项**：WAS-003/004/024/027/039/040/044/048/050（其中部分项覆盖了本批新焦点但未重跑完整业务链，逐条说明在 CSV）；WAS-026 的布局主项计通过，但其执行就绪项仍未在本批重跑，CSV 中保留该边界说明。
- **未执行 30 项**：生成分组/拆并、真实装备/骑乘/遮罩/渲染异常、批量/重试/性能/凭据等不由本批重跑；缺真实独立马/象/车/剑盾/剑鞘样本的条目保持缺样阻塞，未计为通过。

## 6. 文件清单（批次 10 相关）

前端：`src/App.vue`、`src/api.ts`、`src/store.ts`、`src/types.ts`、`src/termHelpRegistry.ts`（新增）、`src/components/TermHelp.vue`、`src/components/ModelSubnav.vue`、`src/components/GlbViewer.vue`、`src/views/InspectView.vue`、`src/views/BatchView.vue`、`src/views/EquipmentView.vue`、`src/views/LibraryView.vue`、`src/styles/main.css`。

测试/证据：`backend/tests/test_round11_batch10.py`（新增）、`tests/round11_batch10_ui.py`（新增）、`tests/round11_batch10_wkwebview.py`（新增）、`tests/wkwebview_ax.swift`（新增）、`docs/warfire_asset_studio/evidence/round11_batch10/**`（新增/本轮证据）。文档同步：`apps/warfire_asset_studio/README.md`、`docs/STATUS.md`、`docs/PROJECT_LOG.md`、`.development/{FIX_LOG,PROGRESS,TEST_RESULTS}.md`、`docs/warfire_asset_studio/{PROGRESS,QA_RESULTS}.md`。

## 7. 未验证 / 边界

- 用户原始 GLB、夹具与 `test_asset_ledger.json` SHA 前后一致（见 `original_sha256.txt` 与 `wkwebview_probe.json`）；但本批未重跑真实缺样类别（独立马/象/车/剑盾/剑鞘/宽衣农民等），底账仍为 9 路径 / 7 唯一 SHA / 2 重复组 / 0 eligible / 9 类缺样阻塞、`delivery_ready=false`。
- 真实 Tauri 窗口的本次证据使用临时 App 副本（唯一 bundle id + ad-hoc re-sign）与隔离 HOME/workspace/run；未触碰用户安装 App/workspace。原生文件/文件夹选择器、OS 下载保存、拖放、关闭确认中所有按钮、原生菜单与跨显示器缩放未逐按钮自动化；未做正式 Developer ID/公证或对外分发（本阶段暂缓）。
- WKWebView 的 Accessibility 不暴露 `role=tooltip` 节点、AXPress 不触发 ARIA `span`；因此真实 WKWebView 的 tooltip 通过真实鼠标与窗口截图像素差验证，54 条完整文案由 Chrome DOM 逐条验证；这不是把 Chrome 结果冒充 WKWebView。
- 原生截图以 2× Retina 像素抓取后按窗口点尺寸下采样保存，`raw_pixels` 保留在 JSON；未做长时浸泡、Retina 全页压力或独立 GPU/VRAM 统计。
- 未实机 Linux/Blender 4.3.2/Godot 4.7.2；未调用收费 API、上传资产或安装 TRELLIS.2；未改 `.supervision/`、未 commit/push。等待监督方基于新冻结快照独立复验后再决定是否关闭批次 10，不进入批次 11。
