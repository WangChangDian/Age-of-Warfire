# AUDIO_GUIDELINES：玩法音频与事件规范

**级别：SHOULD（已落地原创程序化音频基线与混音门槛；正式录音/外部授权资产与真机听感验收待后续）**
**关联：** [ART_DIRECTION.md](ART_DIRECTION.md)、[VFX_GUIDELINES.md](VFX_GUIDELINES.md)、[UI_UX_DESIGN_SYSTEM.md](UI_UX_DESIGN_SYSTEM.md)。

## 1. 目标与边界

音频只提供表现反馈，不得决定命令合法性、伤害、资源、胜负、回放状态或网络结果。所有战斗音效从权威事件或明确允许的可撤销预测事件触发；UI 音效由本地交互状态触发，但不得作为唯一成功/失败反馈。本轮可以只落地总线/音量/静音接口与事件命名，不强制立即生成全部音频资产。

## 2. 音频总线

固定总线层级：

| 总线 | 用途 | 路由 |
|---|---|---|
| `Master` | 总音量与全局静音 | 主输出 |
| `Music` | 主题/菜单/对局音乐 | `Master` |
| `SFX` | UI、命令、单位、战斗、建筑反馈 | `Master` |
| `Ambient` | 风、水、火焰、薄雾等环境循环 | `Master` |

- 运行时接口位于 `game/godot/scripts/audio/audio_manager.gd`，资产/事件清单位于 `game/godot/assets/audio/AUDIO_MANIFEST.json`；当前提交的是由 `tools/generate_ui_audio_assets.py` 本地程序化合成的项目原创 WAV，不包含任何外部录音或版权素材。
- 每个播放器必须明确分配目标总线，不直接绕过总线写入 Master。
- 音量/静音设置独立于模拟和回放数据；切换场景、返回大厅、后台/恢复时不得静音整个 Master 后忘记恢复。
- 同一事件短时间并发必须有冷却/并发上限，避免多单位同帧战斗造成削波与噪声；具体并发数在真实音频资产接入后由性能预算冻结。

## 3. 事件 ID 命名

事件 ID 采用 `audio.<domain>.<event>` 稳定小写命名，不绑定具体文件路径或文明名。初始建议清单：

### 3.1 UI / 大厅

| 事件 ID | 触发时机 |
|---|---|
| `audio.ui.click` | 普通按钮/卡片点击 |
| `audio.ui.confirm` | 关键确认/保存成功 |
| `audio.ui.cancel` | 取消/关闭/返回 |
| `audio.ui.error` | 拒绝、校验失败、网络错误 |
| `audio.ui.ready` | 联机准备/取消准备状态变化 |
| `audio.ui.match_found` | 房间/对局启动就绪 |
| `audio.ui.toast` | 轻量成功/信息提示（如回放 Seek 完成） |

### 3.2 战斗与单位

| 事件 ID | 触发时机 |
|---|---|
| `audio.command.move` | 移动命令被权威或本地合法接受 |
| `audio.command.attack` | 攻击命令接受 |
| `audio.command.attack_move` | 攻击移动模式/命令接受 |
| `audio.command.stop` | 停止命令接受 |
| `audio.command.rejected` | 命令拒绝（配合中文反馈） |
| `audio.unit.select` | 选中己方单位/建筑 |
| `audio.unit.produced` | 新单位生产完成 |
| `audio.building.placed` | 建筑放置/开始施工 |
| `audio.building.completed` | 建筑完成 |
| `audio.building.damaged` | 建筑受损提示（限频） |
| `audio.building.destroyed` | 建筑被摧毁 |
| `audio.unit.attack` | 攻击动作开始（按武器/事件限频） |
| `audio.unit.hit` | 命中反馈 |
| `audio.unit.died` | 单位死亡 |
| `audio.research.started` | 科技研究开始 |
| `audio.research.completed` | 科技研究完成 |
| `audio.age.advanced` | 升时代完成 |
| `audio.match.victory` / `audio.match.defeat` / `audio.match.draw` | 结算胜负反馈 |

事件 ID 与资产映射保存在资源清单/音频 Profile 中；未登记事件不得静默回退到无关音效，应记录缺失并保持静默。不得在内容包加载任意脚本或动态库来播放音频。

## 4. 音量、静音与生命周期

- 用户设置分别持久化 `master`、`music`、`sfx`、`ambient` 音量（建议 0.0–1.0 / dB 映射），以及静音状态；设置界面可先占位，接口必须稳定。
- 进入/退出 Battle、Replay、前后台切换、暂停/继续时必须遵守用户设置：后台或暂停可按策略暂停音乐/环境循环，恢复时不得出现重复播放器或音量翻倍。
- 比赛内退出/返回大厅必须先停止对局音频与循环/播放器，再清理场景；不得把残留在常驻引擎中的音频继续播放到大厅。
- 本地回放默认静音或单独的 Replay 音量策略，不得用回放播放器时序决定权威事件。

## 5. 资产、授权与响度记录

新增正式音频资产必须在清单/授权记录中包含：

- 稳定 `audio_asset_id`、文件路径/格式（优先 WAV/OGG）、来源（自制/委托/已授权开源）、作者/供应方、许可证、可商用范围与修改记录。
- 响度/峰值记录：程序化批次采用 `warfire_audio_mix_v3` 校准门槛——全局峰值 ceiling `-1 dBFS`；SFX 峰值窗口 `-10..-4 dBFS` 且 RMS 不高于 `-8 dBFS`；循环不少于 `32 s`、峰值不高于 `-12 dBFS`、RMS 不高于 `-16 dBFS`，且 22050 Hz/16-bit 首尾 PCM 样本差不超过 `128`。每个资产写入峰值、RMS、到 `-1 dBFS` 的 headroom、循环 seam delta 与 SHA；当前未做离线 LUFS/平台实测，不得把 peak/RMS 自动校准写成 LUFS 或真机听感通过。
- 禁止使用来源不明、仅个人使用、未授权商业素材或从其它游戏提取的音频；不得把授权音频提交为无来源二进制。

## 6. 验收边界

- 如未来新增音频但暂无合法自制/授权文件，只落地总线、设置接口与事件契约，并在证据中列出“待补资产清单”，不得伪造音频完成或使用占位侵权素材；当前 28 个项目原创合成资产覆盖 27 个 SFX/UI 事件与 2 个循环事件，并以 9 组确定性运行时音高/增益变化补充高频反馈变化。
- 自动测试可验证总线存在/路由、音量设置持久化、事件常量、后台恢复与场景退出不残留；真机扬声器/耳机/蓝牙与触感反馈仍须人工或真机证据，不能以桌面测试替代。

## 7. 2026-12-17 上一批阶段 2 实施状态（历史基线，非规范）

- 已落地 `game/godot/scripts/audio/audio_manager.gd`：四总线路由、音量/静音/降低动效/画质档位持久化、后台恢复、统一播放器池、每事件冷却与并发限制、Music/SFX/Ambient 路由及缺失资产安全 no-op；Boot/Battle/Replay 启动时统一 `apply_settings()`，移除会覆盖用户静音的强制解除。
- 已生成 28 个项目原创程序化 WAV，覆盖 29 个稳定事件 ID（27 个 SFX/UI 事件 + `audio.music.lobby`、`audio.ambient.battle`）；`AUDIO_MANIFEST.json` 与 `AUDIO_LICENSES.json` 记录来源、许可、时长、采样率、声道、峰值/均方根、哈希和事件映射，生成器为 `tools/generate_ui_audio_assets.py`。其中 4 秒循环和“修改即写盘”已被第二批收口的 16 秒循环/延迟落盘替代，见 §9。
- Boot 已提供真实设置面板（主音量/音乐/音效/环境、总静音、降低界面动效、Low/Medium/High 画质档位）；Boot/OnlineLobby/Battle/Replay 关键交互与权威事件已调用统一事件播放。
- 仍待项目负责人真机人工确认：扬声器/耳机/蓝牙听感、后台恢复实际听感、音量/静音在真机系统音频中断下的表现；自动化与桌面截图不能代替人工听感验收。

## 8. 2026-12-17 下一批阶段 5 实施状态（非规范）

- 本轮未新增外部音频文件，继续使用阶段 2 的 28 个项目原创程序化 WAV 与 29 个稳定事件映射；战斗/建造/升级表现继续只通过 `WarfireAudioManager.play_event()` 触发。
- `DAMAGE_DEALT` 事件本身不携带 `target_kind`；`BattleController` 在表现层依据 `target_definition_id` 从 ContentRegistry 推导单位/建筑类型，使 `audio.unit.hit`、`audio.building.damaged` 与“主基地/建筑/部队遭到攻击”提示进入正确分支，不修改事件负载、模拟、回放或网络协议。
- `ENTITY_DIED` 使用 `DAMAGE_DEALT` 已记录的目标格缓存播放单位死亡帧或建筑摧毁脉冲；`BUILDING_COMPLETED`、`AGE_RESEARCHED`、`TECH_RESEARCHED` 触发对应的世界脉冲反馈。所有视觉/音频计时与 `reduce_motion`/画质降级只属于表现层，不决定 Tick、伤害、资源或胜负。
- 真机扬声器/耳机/蓝牙听感、真实战斗并发噪声与后台恢复听感仍待项目负责人人工验收；自动化测试与桌面截图不能替代。

## 9. 2026-12-17 视觉/音频第二批收口实施状态（非规范）

- `lobby_music` 与 `battle_ambient` 延长为 16.0 秒无缝循环：单声道 22050 Hz WAV，峰值 `-13.98 dBFS`，RMS 分别 `-26.81` / `-25.94 dBFS`；Audio Manager 测试额外校验循环首尾 PCM 样本连续。
- 29 个稳定事件 ID、28 个原创 WAV 与外部授权边界保持不变；6 个高频事件（`ui_click`、`command_move`、`unit_select`、`unit_attack`、`unit_hit`、`building_damaged`）加入确定性运行时音高/增益变化组，不新增事件 ID、不引入随机系统时间，也不改变模拟或回放。
- `AUDIO_MANIFEST.json` 增加 `warfire_audio_mix_v2`、峰值/响度目标、每资产 `mix_role`/headroom/`variation_steps` 与 `variation_groups`；`AUDIO_LICENSES.json` 继续逐资产记录原创来源与 SHA-256。
- Boot 设置滑杆在拖动时只预览（更新百分比与总线音量），不逐档写盘；`drag_ended` 或关闭面板（返回/`ui_cancel`/Android Back）时保存。设置副标题明确“音量与界面动效立即生效；画质在进入战斗或回放后生效，关闭时自动保存”。
- Battle 与 Replay 的 `_exit_tree()` 均停止共享 `audio.ambient.battle` 循环，避免场景直接释放或退回大厅时残留环境音；测试覆盖 Battle 启动与环境循环退出收口。
- 仍需项目负责人真机扬声器/耳机/蓝牙听感、长时间循环接缝听感、高并发战斗混音与前后台恢复听感验收；自动 peak/RMS 校准与桌面截图不得替代人工听感结论。

## 10. 2026-12-17 视觉/音频第三批阶段 0：真机无声根因修复（非规范）

- **根因**：`AudioManager._ensure_pool()` 首次在 Boot `_ready` 创建 `WarfireAudioPool` 时直接调用 `SceneTree.root.add_child()`；Android 导出模板此时根节点正忙于装配场景子节点，`add_child()` 失败（logcat：`Parent node is busy setting up children`）。代码仍把未入树的孤儿节点写入静态 `_pool_root` 并在后续调用中直接复用，导致其下所有 `AudioStreamPlayer.play()` 被引擎拒绝（`Playback can only happen when a node is inside the scene tree`），系统 `AudioTrack` 持续输出全零 PCM。总线未静音、音量正常、28 个资产/29 个事件已加载，设置文件也不存在残留静音，因此问题不是“用户把声音关了”或 QOA 解码。
- **A/B 结论**：在未修复音频池前，将 `compress/mode=2`（QOA）临时改为 `compress/mode=0`（16-bit PCM）重建诊断包，`player_playing` 仍为 `false`；切回 QOA 后仅修复池入树，QOA 的 28 个资产全部可正常播放。因此保留 QOA 导入配置，不引入 PCM 体积膨胀，也不改变 28 个资产语义。
- **修复**：`_ensure_pool()` 仅复用“有效且在场景树内”的池；若静态缓存是孤儿则释放。首次创建时优先挂到当前活动的调用上下文（Boot/Battle/Replay 等），下一帧通过 `process_frame` 一次性回调安全 `reparent` 到 `SceneTree.root`，池设置 `PROCESS_MODE_ALWAYS` 以保持暂停覆盖层期间音频语义稳定。`play_event` 的 `context` 继续作为生命周期提示，不改变事件 ID、总线名或播放池上限。
- **统一加载与诊断**：`_load_stream()` 在编辑器和导出模板中均先走 `ResourceLoader.exists()/load()` 的导入资源路径；仅编辑器下导入资源不可用时才回退 `AudioStreamWAV.load_from_file()`。`WARFIRE_AUDIO_DIAG=1` 或 Debug 包存在 `user://warfire_audio_diag.flag` 时，输出单行、安全、非每帧的 `WARFIRE_AUDIO_DIAG` 日志（`settings_applied`、`boot_ready`、首事件、`master_capture`；包含驱动、总线音量/静音、资产与流格式/长度、播放器 `playing/in_tree`、非零帧数与峰值，不含 Token/密钥）。设置面板新增 `SettingsAudioStatus`，以“当前输出：正常 / 已静音 / 主音量为 0%”显示当前音量与总静音状态，避免开关含义误判。
- **自动验证**：`run_audio_manager_tests`（796 checks）覆盖孤立池恢复、播放器入树与首帧播放、导入资源加载、总线/静音/音量、循环与 AudioEffectCapture 非零解码输出；`run_lobby_tests`（144 checks）覆盖设置状态自证与保存语义；`tools/verify_exported_audio_resources.py` 导出 Android PCK 并运行 `audio_export_probe.gd`（243 checks），验证 28 个资源、29 个事件、池恢复/重挂、循环与解码输出；可选 `--apk` 检查 APK 内 28 个 `.wav.import` 与 28 个 imported sample。
- **Android 诊断证据**：Xiaomi `22081281AC`（`581a52db`）修复前 `AudioTrackImpl` 持续 `[zero]`；修复后 QOA 大厅循环与 UI 点击均 `player_in_tree=true`、`player_playing=true`，主总线 0.35 秒捕获 15360 帧中 15312 帧为非零（峰值 `0.0854`），系统 `AudioTrackImpl` 转为 `[fine] z:0`，5–25 秒 `maxAmplitude 245–255`。证据归档 `~/.warfire/smoke/task1-audio-silence-20261217/EVIDENCE.md`。真机扬声器/耳机听感仍按任务约束推迟到最终阶段由项目负责人确认，本轮不要求复测、不写成人工听感通过。

## 11. 2026-12-17 视觉/音频第三批阶段 2：音频正式化与混音（非规范）

- `tools/generate_ui_audio_assets.py` 继续本地程序化合成全部原创 WAV，不引入外部或未授权素材；29 个稳定事件 ID 与 28 个资产映射语义保持不变。`lobby_music` 与 `battle_ambient` 均延长为 **32.0 秒**（705600 帧 @ 22050 Hz、16-bit PCM 单声道），采用整数周期持续层与事件尾音回卷实现无缝循环：大厅包含四段 16 步旋律、循环和弦铺底、低音脉冲、木打击与钟声点缀；战斗环境包含分层夜风、阵风噪声、远鼓、号角与营火余烬。两轨峰值均为 `-13.98 dBFS`，RMS 分别为 `-27.82` / `-26.00 dBFS`，实测首尾 PCM 样本差为 `24` / `65`（门槛 `<=128`），无削波。
- 混音门槛升级为 `warfire_audio_mix_v3`：全局 ceiling `-1 dBFS`，SFX 峰值窗口 `-10..-4 dBFS`、RMS 不高于 `-8 dBFS`，循环不少于 `32 s`、峰值不高于 `-12 dBFS`、RMS 不高于 `-16 dBFS`、`loop_seam_max_sample_delta=128`；每个资产记录峰值、RMS、headroom、`loop_seam_sample_delta` 与 SHA-256。`AUDIO_MANIFEST.json` 与 `AUDIO_LICENSES.json` 已由生成器更新，继续声明项目原创来源与许可。
- 27 个 SFX/UI 事件均有实际调用路径且映射语义不变；确定性音高/增益变化组由 6 组扩展为 9 组，新增 `command_attack`（3 档）、`unit_produced`（2 档）与 `building_placed`（2 档），按事件顺序轮转，不引入系统随机、时间或模拟/回放依赖。回放 Seek 完成的轻量反馈使用 `audio.ui.toast`，不增加事件 ID。
- 设置默认值保持主音量 `1.0`、音乐 `0.8`、音效 `0.9`、环境 `0.7`、总静音关闭、降低界面动效关闭、画质 `High`；滑杆拖动仅实时预览、不写盘，`drag_ended` 或关闭面板保存，设置副标题继续为“音量与界面动效立即生效；画质在进入战斗或回放后生效，关闭时自动保存”。Battle/Replay 生命周期与后台暂停恢复仍由 `AudioManager` 统一管理。
- 自动验证：Audio Manager 835 checks、Lobby 144 checks、Battle Integration 165 checks、Replay UI 19 checks 通过；导出 Android PCK 的 `audio_export_probe.gd` 250 checks（28 资产、29 事件、2 条 32 秒循环、`warfire_audio_mix_v3`）通过；源码调用点审计确认 29 个事件均有调用且 27 个 SFX 无缺失。设置面板 1280×720 与 960×540 截图、日志与证据归档 `~/.warfire/smoke/ui-ux-third-batch-20261217/stage2/`。
- 真机扬声器/耳机/蓝牙听感、32 秒循环长时间接缝听感、高并发战斗混音与前后台恢复听感仍待最终阶段由项目负责人人工确认；桌面 peak/RMS 校准、自动输出捕获与截图不得替代真机主观听感结论。

## 12. 2026-12-18 iOS 真机无声修复：Playback 音频会话（非规范）

- **现象与诊断边界**：Android 真机音乐/音效正常；iPhone 11 上旧 local-only Debug QA 无声。iOS 27 的 `devicectl --console` 不转发 GDScript stdout，因此显式开启 `WARFIRE_AUDIO_DIAG=1` 时，除现有 stdout 日志外增加安全 JSONL 持久化到 `user://warfire_audio_diag.jsonl`，由 `devicectl device copy from` 取回；只记录音频驱动、总线、播放器、流摘要与会话配置，不写 Token、密钥或个人信息。
- **修复前根因证据**：旧包诊断显示 `driver=CoreAudio`、`mix_rate=48000`、`event_count=29`、`asset_count=28`、四路总线 `mute=false`、大厅音乐 `playing=true`、播放位置持续推进，且主总线捕获 15316/15360 帧非零（峰值 `0.12435`）；同时 `ios_session_category=0`（Ambient）。因此资源缺失、QOA 解码、播放池未入树与总线静音已被排除；旧包使用 `AVAudioSessionCategoryAmbient`，该类别在硬件 Ring/Silent 开关打开时会被系统静音，本轮将修复目标定位于切换为 `AVAudioSessionCategoryPlayback`。
- **修复内容**：`game/godot/project.godot` 设置 `audio/general/ios/session_category=3`（Playback）并保持 `audio/general/ios/mix_with_others=false`；`AudioManager.log_diagnostics()` 的载荷补充 `os`、`mix_rate`、`output_latency_ms`、`ios_session_category`、`ios_mix_with_others`、`stream_cache_count`、`variation_group_count`，并在显式 Debug 诊断启用时写 JSONL 文件（默认不启用）。本轮未修改 28 个音频资产、29 个事件 ID、32 秒循环、混音校准、内容包或网络/模拟规则。
- **修复后验证**：新构建的 local-only Debug QA IPA 已 fresh uninstall 后安装到 iPhone 11；真机诊断确认 `ios_session_category=3`、`ios_mix_with_others=false`、CoreAudio 48000 Hz、大厅循环 `playing=true`、主总线捕获 16339/16384 帧非零（峰值 `0.20480`）。`run_audio_manager_tests.gd` 842 checks（含 Playback 会话与诊断文件回归）、`run_lobby_tests.gd` 147 checks 与 `tools/ci.sh` 快速门禁 `CI QUICK PASSED` 通过；未运行 `--full`。证据 `~/.warfire/smoke/ios-audio-nosound-20261218/EVIDENCE.md`。
- **人工边界**：引擎内部非零音频与 Playback 会话配置不替代项目负责人真机扬声器/耳机主观听感；Playback 不受 Ring/Silent 开关静音，但仍遵守 iPhone 媒体音量。Android 包不受该 iOS 会话设置影响，继续沿用既有事件/混音资产。
