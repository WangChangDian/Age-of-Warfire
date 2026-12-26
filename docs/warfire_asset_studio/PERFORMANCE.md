# Warfire Asset Studio V1.0 · 本机性能与资源记录

测量日期：2026-12-26；机器：Apple M5（`Mac17,3`）/ 24 GB 统一内存（25,769,803,776 bytes）/ macOS 27.3.1 arm64；Blender 5.3.1；Godot 4.8；Python 3.13.16。
脚本：`apps/warfire_asset_studio/tests/performance_probe.py`、`tests/memory_probe.py`、`tests/p6_remediation_ui.py`；原始机器可读结果：`build/warfire_asset_studio_performance.json`、`build/warfire_asset_studio_ui/memory_probe.json`、`build/warfire_asset_studio_ui/p6_compare_probe.json`。

> 监督者第四轮独立复验（2026-12-26 16:59 冻结）：memory probe 通过（JS 堆 +314,900 B、切换平均 11.96ms/最大 21.47ms、rAF 66/66 最终 0、audio 0/0）；performance probe 通过（render 8×12×2ch 15.295s、rig 4.729s、actions 4.713s、compose 3.5s、峰值 RSS 80.6MB）。下表为开发方第三轮隔离副本记录，保留作明细。

| 项目 | 实测值（第三轮隔离副本） | 条件 |
|---|---:|---|
| 后端启动至 `/api/health` | 0.197 s | 本地 FastAPI/WebSocket，临时工作区 |
| GLB 导入 + 真实完整性/拓扑/骨骼检查 | 0.036 s | `mannequin_static.glb`（2754 顶点/5504 三角） |
| 18 骨模板绑定 + 自动权重 + GLB 导出 + Godot 验证 | 4.478 s | 后台 Blender 5.3.1 + Godot 4.8 |
| 多动作生成（idle/attack）+ GLB 导出 + Godot 验证 | 4.673 s | 复用已绑定版本 |
| 8 方向 × 12 帧 × 2 通道渲染/打包/Godot 验收 | 15.363 s | 64px 单元，192 张 PNG，96 帧 × 2 通道 |
| 双人战车组合合成 + Godot 多骨架验收 | 3.397 s | 2 名骑手 + 独立底盘/轮轴 |
| 后端进程峰值 RSS（处理链路探针） | 80.6 MB | `performance_probe.py`；仅 Python 后端进程，不含 Blender/Godot 子进程 |
| 5 标签探针 · 后端进程组 RSS | 67.14 → 67.16 MB | `memory_probe.py` 基线至最终；不含 Blender/Godot |
| 5 标签 × 20 次切换 · Chrome JS 堆（强制 GC 后） | 10,252,536 → 10,565,608 bytes；最终增长 313,072 bytes（最大增长 316,204 bytes） | 隔离副本 `memory_probe.py` @ 1440×813 / DPR 1，5 个真实 GLB、关闭标签 prune KeepAlive、无网络/无付费请求 |
| 5 标签 × 20 次切换 · 进程组 RSS | Chrome 1163.72 → 1168.03 MB；后端 67.14 → 67.16 MB | 同一探针；Chrome 多进程 RSS 含共享页、可能重复计，不是独立显存值 |
| 标签切换延迟 | 平均 12.71 ms；最大 22.06 ms | 同一探针，20 次真实标签激活并等到视图可用 |
| 5 标签 × 20 次切换 · 生命周期 | 渲染循环 65 启动/65 停止、最终活跃 0；blob 5 创建/5 活跃；音频 0/0；disposedModels=4 | 同一探针；浏览器错误 0 |
| 四窗对照真实帧采样 | 16.7 ms/帧（约 60 fps，74 帧样本，run1） | 隔离副本 `p6_remediation_ui.py` 第三轮 4/4，Apple M5 ANGLE Metal，1440×813，4 个真实 GLB 视口 |
| Release `.app` 大小（第三轮最终） | 85.16 MiB（磁盘 92M；2382 文件/98 Mach-O/514 SBOM/377 Cargo crates） | 自包含 CPython 3.13.18 + 24 wheel、包内后端源码/资源/夹具/前端/复用脚本、SBOM/许可证/锁文件、613 个 Cargo 许可文件 + 36 metadata；无 `.venv` |

## 说明与边界

- 96 帧性能测量使用 64px 单元；128px/12fps/8 方向真实浏览器冒烟也已通过，但该次是功能验收，未单独重复采样。
- 峰值 RSS 只记录后端常驻进程；Blender 与 Godot 是隔离子进程，会占用额外瞬时内存，未在此表中混算。
- 浏览器 UI 通过标签级 `assetId` 隔离，关闭标签从 KeepAlive `include` 精确移除并按动态上限 prune，失活停止 WebGL/音频并释放模型、bitmap、undo/audio 与对象 URL；`memory_probe.py` 已完成 5 标签 × 20 次切换的 JS 堆、进程组 RSS、切换延迟与生命周期记录（见上表和原始 JSON）。Apple Silicon 使用统一内存，Chrome 沙箱不暴露按进程/GPU 隔离的显存分配；RSS 含共享页且可能重复计，不把 JS 堆或 RSS 直接等同于 GPU 显存。
- 四窗正常帧采样与连续两窗超过 50 ms 自动降级均由 `CompareView.vue` 真实 `requestAnimationFrame` 采样实现；本次本机 60 fps 未触发降级，降级路径已由定向浏览器测试注入慢帧验证。真实 Retina 2× 全页压力和长时间浸泡仍未测量。
- 本机未运行任何付费 AI 推理；真实 Ark/fal 调用的耗时与资源未测试。
