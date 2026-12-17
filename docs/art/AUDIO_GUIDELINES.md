# AUDIO_GUIDELINES：玩法音频与事件规范

**级别：SHOULD（本轮先建立契约与接口；正式音频资产另行制作/授权）**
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
| `audio.ui.toast` | 轻量成功/信息提示（可选） |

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
- 响度/峰值记录：建议 UI/战斗单次音效峰值不高于 `-3 dBFS`，常用短音效约 `-18` 至 `-12 dBFS`；音乐/环境目标响度约 `-16` 至 `-14 LUFS`（最终以未来平台实测与混音审查为准）。响度测量值和工具版本写入资产记录。
- 禁止使用来源不明、仅个人使用、未授权商业素材或从其它游戏提取的音频；不得把授权音频提交为无来源二进制。

## 6. 验收边界

- 如未来新增音频但暂无合法自制/授权文件，只落地总线、设置接口与事件契约，并在证据中列出“待补资产清单”，不得伪造音频完成或使用占位侵权素材；当前批次已用项目原创合成资产覆盖 27 个既有事件与 2 个循环事件。
- 自动测试可验证总线存在/路由、音量设置持久化、事件常量、后台恢复与场景退出不残留；真机扬声器/耳机/蓝牙与触感反馈仍须人工或真机证据，不能以桌面测试替代。

## 7. 2026-12-17 下一批阶段 2 实施状态（非规范）

- 已落地 `game/godot/scripts/audio/audio_manager.gd`：四总线路由、音量/静音/降低动效/画质档位持久化、后台恢复、统一播放器池、每事件冷却与并发限制、Music/SFX/Ambient 路由及缺失资产安全 no-op；Boot/Battle/Replay 启动时统一 `apply_settings()`，移除会覆盖用户静音的强制解除。
- 已生成 28 个项目原创程序化 WAV（含 4 秒大厅音乐与战斗环境循环），覆盖 29 个稳定事件 ID（27 个 SFX/UI 事件 + `audio.music.lobby`、`audio.ambient.battle`）；`AUDIO_MANIFEST.json` 与 `AUDIO_LICENSES.json` 记录来源、许可、时长、采样率、声道、峰值/均方根、哈希和事件映射，生成器为 `tools/generate_ui_audio_assets.py`。
- Boot 已提供真实设置面板（主音量/音乐/音效/环境、总静音、降低界面动效、Low/Medium/High 画质档位），修改立即应用并自动保存；Boot/OnlineLobby/Battle/Replay 关键交互与权威事件已调用统一事件播放。
- 仍待项目负责人真机人工确认：扬声器/耳机/蓝牙听感、后台恢复实际听感、音量/静音在真机系统音频中断下的表现；自动化与桌面截图不能代替人工听感验收。

## 8. 2026-12-17 下一批阶段 5 实施状态（非规范）

- 本轮未新增外部音频文件，继续使用阶段 2 的 28 个项目原创程序化 WAV 与 29 个稳定事件映射；战斗/建造/升级表现继续只通过 `WarfireAudioManager.play_event()` 触发。
- `DAMAGE_DEALT` 事件本身不携带 `target_kind`；`BattleController` 在表现层依据 `target_definition_id` 从 ContentRegistry 推导单位/建筑类型，使 `audio.unit.hit`、`audio.building.damaged` 与“主基地/建筑/部队遭到攻击”提示进入正确分支，不修改事件负载、模拟、回放或网络协议。
- `ENTITY_DIED` 使用 `DAMAGE_DEALT` 已记录的目标格缓存播放单位死亡帧或建筑摧毁脉冲；`BUILDING_COMPLETED`、`AGE_RESEARCHED`、`TECH_RESEARCHED` 触发对应的世界脉冲反馈。所有视觉/音频计时与 `reduce_motion`/画质降级只属于表现层，不决定 Tick、伤害、资源或胜负。
- 真机扬声器/耳机/蓝牙听感、真实战斗并发噪声与后台恢复听感仍待项目负责人人工验收；自动化测试与桌面截图不能替代。
