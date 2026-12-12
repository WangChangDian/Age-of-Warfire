# 烽火纪元（Age of Warfire）

移动端 2D 即时战略游戏。当前仓库处于 **P0 原生集成 PoC** 阶段，先验证 uni-app x 宿主启动全屏 Godot，再进入玩法垂直切片。

## 当前进度

- [x] v1.4 规范、Schema、模板与 ADR 入库
- [x] 开发环境准备与真机 smoke 验证（见 `docs/ENVIRONMENT.md`）
- [x] Godot 4.8 最小工程与启动场景
- [x] uni-app x 蒸汽模式 App 外壳
- [x] Android 原生宿主嵌入 Godot（AAR）
- [x] iOS Xcode 工程与设备 arm64 构建
- [x] iOS 真机签名、安装与启动（`com.warfire.game`）
- [x] Godot P0 调试 EXIT 按钮
- [x] iOS 触控与 EXIT 人工确认
- [ ] iOS 前后台恢复与正式宿主返回大厅
- [x] GodotRuntime UTS 插件与 Android AAR 依赖
- [x] GodotRuntime Android 自定义基座云打包
- [x] GodotRuntime 自定义基座真机启动/返回验证
- [ ] uni-app x `native-view` 内嵌（P0 后优化）
- [ ] Spring Boot 后端骨架与 `warfire_dev` 连接

## 目录结构

```text
.
├── AGENTS.md                         # 项目宪法，所有任务必读
├── Fenghuo_Jiyuan_Technical_Blueprint_v1.4.md
├── apps/
│   ├── mobile/                       # uni-app x 蒸汽模式 App 外壳
│   │   ├── pages/index/index.uvue
│   │   ├── manifest.json
│   │   ├── pages.json
│   │   └── uni_modules/godot-runtime/ # UTS 启动桥接 + Godot AAR
│   └── native-smoke/
│       ├── android/                  # Android 原生宿主嵌入 smoke test
│       │   ├── app/
│       │   ├── gradlew
│       │   └── README.md
│       └── ios/                      # iOS 原生宿主 smoke test 说明
│           └── README.md
├── game/
│   └── godot/                        # Godot 4.8 客户端 / Headless 工程
│       ├── project.godot
│       ├── scenes/boot/Boot.tscn
│       ├── scripts/boot/Boot.gd
│       └── export_presets.cfg
├── docs/                             # 玩法、美术、地图、内容、Studio、测试规范
├── game/godot/schemas/v1/            # JSON Schema Draft 2020-12
├── tools/validate_content_templates.py
└── backend/                          # 规划中：Spring Boot 业务控制面
```

## 常用验证

```bash
# Schema 与模板
.venv/bin/python tools/validate_content_templates.py

# Godot 导入与启动场景
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot --import
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot --quit-after 2

# Godot Android debug APK
mkdir -p game/godot/build/android
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot \
  --export-debug "Android" game/godot/build/android/warfire-debug.apk

# Godot Android AAR（供原生宿主/uni-app x 接入）
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot \
  --export-release "Android AAR" game/godot/build/android/warfire.aar

# Android 原生宿主 smoke
cd apps/native-smoke/android
./gradlew :app:installDebug

# Godot iOS Xcode 工程（路径不要以 / 结尾）
/Applications/Godot.app/Contents/MacOS/Godot --headless --path game/godot \
  --export-debug "iOS" "$PWD/game/godot/build/ios/Warfire"
```

uni-app x 工程使用 HBuilderX 打开 `apps/mobile`，选择“运行到 Android/iOS 真机”。蒸汽模式已在 `manifest.json` 中开启。

> `uni_modules/godot-runtime` 含原生 AAR，必须使用 **自定义调试基座**（或正式云打包）运行，不能只用 HBuilderX 标准基座。

> Android/iOS Bundle ID `com.warfire.game` 为开发期临时值；iOS 导出预设的 Team ID、图标和 Provisioning Profile 仍需在 P0 阶段配置。

## 必读文档

- `AGENTS.md`：项目宪法与架构不变量
- `Fenghuo_Jiyuan_Technical_Blueprint_v1.4.md`：总体技术蓝图
- `docs/INDEX.md`：按任务查找必读规范
- `docs/ENVIRONMENT.md`：开发机、工具链、远程依赖服务现状
- `docs/gameplay/GAMEPLAY_SPEC.md`、`docs/gameplay/MOBILE_RTS_INPUT_SPEC.md`：进入玩法/输入开发前必读
