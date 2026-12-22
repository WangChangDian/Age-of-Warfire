# BLD-CAP-03：本地开源 Image-to-3D 可行性验证（TripoSR / Shap-E，IN_REVIEW）

> 状态：**IN_REVIEW**；仅可行性/评审记录，输出**不是正式资产**、不接入 `art_assets/**`/产品/内容包/Godot；不上传任何项目素材；不提交二进制/权重/依赖；未改 A-B-C/P00–P15/ADR/UNSET/`temperate_v1`。
> 证据目录：`~/.warfire/smoke/m1-blender-capability-20261222/image_to_3d/`（`install_manifest.json`、`cleanup.json`、`logs/`、`inputs/`、`outputs/run_ref_town_center_mps_128/`、`github/`）。
> 结论：**TripoSR 在本机 Apple M5 / macOS 27.2.1 / Blender 5.3.1 上技术可行**（隔离安装、权重校验、MPS 推理 1.208s、总 6.089s、14,002 顶点 / 27,880 三角面、OBJ/GLB 可导入 Blender 并可减面/自动权重），但**质量远未达到 P0 半写实生产标准**（无 UV、非水密、9 个连通分量、任意尺度、128 分辨率粗略块面，预览近似板状泥块）；仅候选可行性，不替代 P0 原创程序化管线/授权审查。**无 BLOCKED**（Shap-E 为元数据评估未安装/未运行）。

## 1. 候选评估（1–2 个本地开源候选）

| 项目 | TripoSR（选定实测） | Shap-E（元数据评估，未安装/未运行） |
|---|---|---|
| 仓库 URL | https://github.com/VAST-AI-Research/TripoSR | https://github.com/openai/shap-e |
| 固定版本 / commit | `107cefdc244c39106fa830359024f6a2f1c78871`（2026-06-04 最新 HEAD；GitHub 无 release/tag；源码归档 SHA-256 `bcb414550dcfcb9f5ea6a7b9c12f2bbff889f5b4a564a493178393360d9034ec`，31,241,354 bytes） | `50131012ee11c9d2617f3886c10f000d3c7a3b43`（2023-11-08；仓库 2024-06-22 最后 push，较旧） |
| License（代码/权重） | **MIT**（README 明示源码、预训练模型、demo 均为 MIT；仓库 `LICENSE` 为 MIT）；权重 `stabilityai/TripoSR` HF 卡片 `license: mit`、gated=false；HF commit `5b521936b01fbe1890f6f9baed0254ab6351c04a` | **MIT**（仓库 LICENSE MIT；`model-card.md` 仅作说明；权重托管于 OpenAI 公共 CDN，未下载核对权重许可文本） |
| 权重 / 体积 / SHA-256 | `model.ckpt` **1,677,246,742 bytes（1.6 GiB）** SHA-256 `429e2c6b22a0923967459de24d67f05962b235f79cde6b032aa7ed2ffcd970ee`；`config.yaml` 987 bytes SHA-256 `74ca708ce086bf68e97709ea6b3d91f14717921c04691e84043f0eb8fcc68e62`；DINO config 454 bytes SHA-256 `b87c0270b97db085fd82cf114a761fd0f62ae7914fbd407c752a2260646b689c` | 3 个 `.pt` 权重合计约 **3,945,173,438 bytes（3.67 GiB）**：`image_cond.pt` 1,263,925,407、`transmitter.pt` 1,776,048,343、`vector_decoder.pt` 905,199,688（另 5 个 yaml config）；已记录官方 SHA-256 清单于 `github/openai__shap-e_shap_e_models_download.py`，未下载 |
| 依赖 | Python>=3.8；torch（本轮隔离环境 `2.6.0`）、transformers `4.35.0`、omegaconf `2.3.0`、einops `0.7.0`、trimesh、Pillow、huggingface-hub；`torchmcubes`（本轮从源码编译 CPU 版，MPL-2.0）；rembg/xatlas/imageio 仅 `run.py` 依赖，本轮 runner 把输入预处理为灰底 RGB 并直接调用 `TSR`（未用 rembg 推理） | `setup.py`：torch、filelock、Pillow、fire、humanize、requests、tqdm、matplotlib、scikit-image、scipy、numpy、blobfile、**CLIP（git+github.com/openai/CLIP.git）**；依赖旧且需 git 安装 CLIP |
| Apple Silicon / CPU / MPS 兼容性 | **实测 MPS 可用**：torch 2.6.0 `torch.backends.mps.is_available()=True`；模型前向在 MPS（scene_codes `mps:0`）1.208s；**兼容补丁两处**见 §3。CPU 同样可运行（torchmcubes 必须 CPU；本轮未另测 CPU 端到端） | 未实测；仓库未声明 MPS 验证，依赖老版本栈；diffusion 多步生成在 CPU 可能很慢、MPS 支持不确定；权重更大（3.7 GiB） |
| 延迟/质量特征（公开描述 + 本轮实测） | 前馈 LRM，官方称 A100 <0.5s；本轮 MPS 128 分辨率总 6.089s；128 marching cubes 分辨率输出粗糙（见 §4） | 扩散式生成，需多步采样，预期更慢；文本/图像条件；OpenAI 样例较卡通，但本轮未验证 |
| 来源可信度 / 风险 | 7,753 stars，Tripo AI + Stability AI 官方；MIT 许可清晰；代码/权重需从公共镜像下载（本轮 HF 直连超时，使用 hf-mirror + ModelScope 公共镜像并校验官方 SHA-256）；`torchmcubes` 需 C++20/CMake 编译；输入参考图可能含第三方设计，输出仅可行性不得直接用作正式资产 | 12,301 stars，OpenAI 官方；MIT；权重 3.67 GiB；CLIP 依赖 git；旧仓库维护低；未选作本轮实测 |
| 处置 | **隔离安装并完成本地推理/Blender 导入/清理**；仅候选可行性 | **仅评估，不安装/不推理**（时间盒 60–90 分钟聚焦可运行候选；保留元数据与风险记录） |

## 2. 隔离安装记录（2026-12-22，`~/.warfire/env/image-to-3d-triposr/`）

- 隔离方式：`/opt/homebrew/bin/python3.12 -m venv ~/.warfire/env/image-to-3d-triposr/venv`（Python 3.12.15）；源码解包至 `.../src/TripoSR`；权重至 `.../weights/TripoSR`；`HF_HOME` 指向 env 内 `hf_home`；未改系统 Python/全局 PATH/全局 pip 包；没有全局安装 uv/torch。
- 安装大小（清理前实测）：隔离 env 总计 **2.7G**（venv 1.1G、weights 1.6G、src 63M、hf_home 12K）；安装日期 2026-12-22（文件时间 11:21–11:25 CST）。pip 安装日志见 `logs/pip_upgrade.log`、`pip_core_install.log`、`pip_extra_install.log`、`pip_onnxruntime.log`、`pip_trimesh_upgrade.log`、`pip_numpy_pin.log`、`torchmcubes_build.log`、`pip_freeze.log`。
- 关键环境版本（`logs/pip_freeze.log`）：torch 2.6.0、transformers 4.35.0、huggingface-hub 0.17.3、omegaconf 2.3.0、einops 0.7.0、Pillow 13.0.0、numpy 2.5.5、trimesh 5.2.6、xatlas 0.0.11、rembg 2.0.95、onnxruntime 1.32.0、torchmcubes 0.1.0（源码编译 CPU 版）。
- 权重下载：`huggingface.co` 在该主机连接超时；`hf-mirror.com` 与 ModelScope 公共镜像可访问。`model.ckpt` 从 ModelScope 公有仓库 `AI-ModelScope/TripoSR` 下载后 SHA-256 与 HF 官方 LFS SHA-256 **完全一致**（`429e2c6b…`）；`config.yaml` SHA-256 与官方一致（`74ca708c…`）；DINO config 通过 hf-mirror 获取。**未上传任何图片/素材/提示词**。
- 输入：仓库内已有参考图 `art_assets/480p/02_civilizations/egypt/egypt_town_center_a1/references/egypt_town_center_a1_concept_game_0001.png`（480×438 RGB，灰底角落 `(211,211,222)`），只读复制到 smoke `inputs/`，SHA-256 `f18b8edce23660890625fe9f961597364a1865fe757f782dee6bfed6f9785887`。因灰底+居中被 TripoSR `--no-remove-bg` 路径兼容，直接作为单图输入；未修改 `art_assets`。

## 3. 兼容性问题与隔离补丁（如实记录）

1. **MPS + torchmcubes CPU 张量错误**：首次执行 `--device mps --mc-resolution 128` 时，MPS 前向成功但网格提取失败：`RuntimeError: vol must be a CPU tensor`（`torchmcubes.marching_cubes` 0.1.0 CPU 构建只接受 CPU 张量；上游只捕获 `AttributeError`）。对隔离副本 `src/TripoSR/tsr/models/isosurface.py` 的 `MarchingCubeHelper.forward` 打两行兼容补丁：`v_pos, t_pos_idx = self.mc_func(level.detach().cpu(), 0.0)`，结果仍 `.to(level.device)` 返回；原始/补丁 SHA-256 `94c9a2ec…` → `67a7bceb…`，完整 diff `logs/triposr_isosurface_mps_cpu_compat.patch`。仅改隔离 env，不入库；未修改算法/权重。
2. **依赖冲突**：按 TripoSR `requirements.txt` 尝试 Pin `numpy==1.26.4` 时，rembg 2.0.95 自动升级 numpy 2.5.5/Pillow 13.0.0/scipy 1.18.1；numpy 1.26.4 与 scipy 1.18 不兼容；随后 `trimesh 4.0.5` 在 numpy 2.5.5 下 `.ptp()` 报 `AttributeError: 'numpy.ndarray' object has no attribute 'ptp'`。最终保留 numpy 2.5.5 并将 trimesh 升级到 **5.2.6**（Trimesh/export API 兼容，推理/导出成功）；记录这一处与上游 Pin 的偏差。
3. **torchmcubes 编译**：上游 PyPI 无 `torchmcubes` 包；从 GitHub `tatsy/torchmcubes` main 源码（tarball SHA-256 见 `install_manifest.json`，MPL-2.0）在隔离 venv 使用 cmake/ninja/scikit-build-core/pybind11 + CPU-only 编译成功（`torchmcubes-0.1.0-cp312-cp312-macosx_27_0_arm64.whl`，77,283 bytes，见 `logs/torchmcubes_build.log`），未安装 CUDA。
4. **推理路径**：未运行 `run.py`（其强制 `if not cuda: device='cpu'` 且 import rembg）；使用 `tools/blender_capability/scripts/triposr_local_run.py` 直接调用 `TSR.from_pretrained(local weights)` + `model([image], device='mps')` + `extract_mesh` + OBJ/GLB 导出；未使用 rembg 去背景，无外网请求（仅加载本地权重/本地 DINO config 缓存）。

## 4. 本地推理实测结果（`outputs/run_ref_town_center_mps_128/`）

命令（清理前执行，环境变量 `HF_ENDPOINT=https://hf-mirror.com`）：

```bash
~/.warfire/env/image-to-3d-triposr/venv/bin/python \
  tools/blender_capability/scripts/triposr_local_run.py \
  --image "$HOME/.warfire/smoke/m1-blender-capability-20261222/image_to_3d/inputs/triposr_input_ref_egypt_town_center_a1.png" \
  --weights-dir "$HOME/.warfire/env/image-to-3d-triposr/weights/TripoSR" \
  --code-dir "$HOME/.warfire/env/image-to-3d-triposr/src/TripoSR" \
  --output-dir "$HOME/.warfire/smoke/m1-blender-capability-20261222/image_to_3d/outputs/run_ref_town_center_mps_128" \
  --device mps --mc-resolution 128 --chunk-size 4096 --render-views 0
```

| 指标 | 实测值（来源） |
|---|---|
| 输入 | 480×438 RGB，灰底角落 (211,211,222)，单张参考图（本地只读副本） |
| 设备 | 实测 `mps`（`scene_codes.device=mps:0`）；torch 2.6.0，`torch_mps_available=true` |
| 加载模型 | 2.768s（本地 1.6GiB ckpt -> MPS） |
| 推理前向 | **1.208s**（MPS） |
| Marching cubes 提取 | 2.036s（`mc-resolution=128`，CPU torchmcubes 补丁后） |
| 导出 | 0.023s |
| 进程总耗时 | 6.089s（脚本内）；`/usr/bin/time -l` **real 7.40s**，user 7.06s，sys 1.35s |
| 峰值内存 | 脚本 `ru_maxrss` **3,597.1 MiB**；`/usr/bin/time -l` maximum resident set size **3,771,875,328 bytes（约 3.51 GiB）** |
| 输出网格 | **14,002 顶点 / 27,880 三角面**（全部三角面）；winding consistent=true；is_watertight=false；euler=-26；9 个连通分量；bounds extent `[0.6531, 0.9441, 0.7367]`（任意归一化单位） |
| 材质/纹理 | 含 **顶点色**（`ColorVisuals`/Blender 属性 `Color`）；**无 UV 图层、无 PBR 材质/贴图**（TripoSR `has_vertex_color` 路径） |
| 文件格式与大小 | `triposr_mesh.obj` **1,461,127 bytes** SHA-256 `d0cb26b775c86755b720c26b011f4e8e35f7e87db70ab5453b167f4eedd5e717`；`triposr_mesh.glb` **559,580 bytes** SHA-256 `15d85a96dd0e8109a3ab88d8f345ee74e5356b66b7cb0b92c9d257030984805c` |
| 预览 | `outputs/.../blender_import/triposr_import_preview.png`（306,792 bytes，512×512；实际多模态读取查看，呈粗糙板状/块状低模泥块，不能辨认城镇中心细节/纹饰） |

### Blender 5.3.1 导入、后处理与绑定测试（`outputs/.../blender_import/triposr_blender_import_check.json`）

- 通过 `tools/blender_capability/scripts/triposr_blender_import_check.py` 在独立 `BLENDER_USER_CONFIG/SCRIPTS` 下实际执行（日志 `logs/triposr_blender_import.log`）：
  - **OBJ 导入成功**：1 个 mesh 对象，14,002 顶点 / 27,880 三角面，0 材质槽，0 UV 图层，颜色属性 `Color`；耗时 0.031s。
  - **GLB 导入成功**：同拓扑 14,002/27,880，1 个 `DefaultMaterial`，0 UV，`Color` 属性；耗时 0.100s。
  - **Decimate 0.25**：通过 modifier 求值降至 3,527 顶点 / 6,969 面（0.25 比例，验证可在 Blender 后处理减面）。
  - **Armature/自动权重可行性**：建立 2 骨骼 Armature 后 `ARMATURE_AUTO` 返回 `FINISHED`（0.279s），14,002/14,002 顶点被赋权（ratio 1.0，生成 root/top 顶点组）；**但这是未清理 marching-cubes 网格上的直接测试，不代表绑定质量**——9 个连通分量/非水密/无 UV/无重拓扑，生产绑定需重拓扑、UV、清理、骨骼权重质量验证。
  - **UV/材质**：两个导入均无 UV；需 `xatlas`/Blender 重新 UV、烘焙/重做材质（TripoSR 只有顶点色）。

### 与 P0 风格/授权适配性评估

- **可用性**：可作为快速 3D 块面/占位参考或后续候选输入；本机 MPS 延迟低（1.2s 前向 + 2s 提取），内存约 3.5GiB，可自动化。
- **不满足生产标准**：128 分辨率输出仅 14k 三角面且形体粗略、非水密、9 分量，无 UV/PBR；要达到 `ART_DIRECTION`/`ASSET_SPECIFICATION`/P00 要求的古埃及 2.5D 半写实、比例/8 方向/局部队色/可读剪影/可绑定拓扑，需要大量人工/自动重拓扑、UV、纹理、材质、尺度归一、朝向/锚点标定与视觉验收——不是“一键生产”。
- **授权/来源**：TripoSR 代码与权重 MIT（可商用需保留许可声明）；但输入参考图（`art_assets` 概念图）本身是项目既有外部参考图，**不得**把生成结果直接视为原创正式资产；输出仅供可行性评审、未写入 `art_assets`/运行时/内容包。若未来采用，需另行批准并做输入/输出授权链路审查与自有原创资产验证。
- **结论**：**技术可行（实验级），生产不适用（当前）**；保留为后续候选研究，不作为 P0/P1 主美术管线，不批量生成。

## 5. 时间盒、清理与残留检查

- 时间盒约 60–90 分钟：本轮集中在 TripoSR 安装/编译/权重校验/两次兼容修复/一次推理/Blender 导入检查，未对 Shap-E 做重型安装/推理（避免超时与 3.7GiB 权重下载）。
- **清理**（`image_to_3d/cleanup.json`、`logs/cleanup.log`、`logs/processes_before_cleanup.log`）：
  - 删除隔离 `~/.warfire/env/image-to-3d-triposr`（2.7G：venv/weights/source/hf cache）与空的 `~/.warfire/env`（当前不存在）；
  - 删除 smoke 内临时 `image_to_3d/weights`、`blender_config`、`blender_scripts`；保留 `outputs/`（OBJ/GLB/预览/json，约 3MB）、`logs/`、`inputs/`、`install_manifest.json`、`cleanup.json`（smoke 证据总计约 6.4MB）；
  - 无后台进程/无监听端口/无服务；没有向 Git 提交任何二进制/权重/依赖；未修改全局 Python/Blender 配置/系统 PATH。
- `install_manifest.json` 记录：候选 URL/commit/license、权重与源码 SHA-256/字节数、依赖版本、兼容补丁原始/新 SHA、测试输入、清理说明。

## 6. 复现提示（需重新隔离安装；当前 env 已卸载）

- 重新验证须：在 `~/.warfire/env/` 新建 venv（Python 3.12）；按 `install_manifest.json` 安装 torch 2.6.0/transformers 4.35.0 等；从原型源码固定 commit 下载 TripoSR 并打 `logs/triposr_isosurface_mps_cpu_compat.patch`；构建 torchmcubes 0.1.0 CPU 版；获取权重并校验 `model.ckpt` SHA-256 `429e2c6b…`；运行 `triposr_local_run.py` 与 `triposr_blender_import_check.py`。**注意**：`huggingface.co` 在本机直连超时，需网络可达的官方/公共镜像并校验官方 SHA；禁止上传素材。
- 本记录不表示当前仍处于已安装状态：`~/.warfire/env/` 当前不存在，权重/二进制不在仓库；如未来采用须重新审批/安装/验证。
