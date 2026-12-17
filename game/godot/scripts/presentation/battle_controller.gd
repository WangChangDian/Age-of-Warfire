class_name WarfireBattleController
extends Control

const TICKS_PER_SECOND := 20.0
const MAX_SELECTION := 24
const AI_PERF_WARMUP_TICKS := 20
const BOTTOM_BAR_TOP_OFFSET := 92.0
const BOTTOM_BAR_BOTTOM_OFFSET := 10.0
const CAMERA_HUD_CLEARANCE := 8.0
const LOBBY_SCENE := "res://scenes/boot/Boot.tscn"
const SafeArea = preload("res://scripts/presentation/safe_area.gd")
# Legacy compatibility for native-smoke/remote launch configs; product entry is Boot.
const RuntimeBridge = preload("res://scripts/native/godot_runtime_bridge.gd")
const UiTokens = preload("res://scripts/ui/ui_tokens.gd")
const UiTheme = preload("res://scripts/ui/ui_theme.gd")
const UiComponents = preload("res://scripts/ui/ui_components.gd")
const UiEffects = preload("res://scripts/ui/ui_effects.gd")
const ActionDrawerScript = preload("res://scripts/ui/action_drawer.gd")
const AudioManager = preload("res://scripts/audio/audio_manager.gd")


static func debug_qa_enabled(is_debug_build: bool, environment_enabled: bool, flag_present: bool = false) -> bool:
	return is_debug_build and (environment_enabled or flag_present)


static func is_compact_viewport(viewport_size: Vector2) -> bool:
	return viewport_size.x < float(UiTokens.COMPACT_WIDTH_BREAKPOINT) or viewport_size.y < float(UiTokens.COMPACT_HEIGHT_BREAKPOINT)

var registry: WarfireContentRegistry
var simulation: WarfireSimulationRunner
var ai: WarfireSimpleAIController
var input_modes := WarfireInputModeController.new()
var battlefield: WarfireBattlefieldView
var minimap: WarfireMinimapView
var network_client: WarfireBattleNetworkClient
var reconnect_backend_client: WarfireBackendClient
var network_config: Dictionary = {}
var is_network_mode: bool = false
var network_snapshot_received: bool = false
var network_qa_mode: bool = false
var network_auto_start: bool = false
var network_trace: bool = false
var network_qa_snapshot_count: int = 0
var network_qa_command_sent: bool = false
var network_qa_command_accepted: bool = false
var local_player_id: int = 1
var local_team_id: int = 1
var ai_difficulty: String = "normal"

var selected_ids: Array[int] = []
var control_groups: Dictionary = {1: [], 2: [], 3: [], 4: []}
var control_group_buttons: Dictionary = {}
var pending_build_cell: Vector2i = Vector2i(-1, -1)
var pending_build_valid: bool = false
var _tick_accumulator: float = 0.0
var _last_event_index: int = 0
var _match_end_shown: bool = false
var _last_attack_notice_tick: int = -1000
var simulation_started: bool = false
var _safe_area_reported: bool = false
var _action_signature: String = ""
var _control_group_signature: String = ""
var game_paused: bool = false
var runtime_launch: Dictionary = {}
var local_map_id: String = "map.warfire_crossroads"
var _runtime_match_id: String = ""
var _runtime_match_end_reported: bool = false
var _runtime_error_reported: bool = false
var _runtime_probe_enabled: bool = false
var _runtime_probe_last_us: int = 0
var _runtime_probe_last_tick: int = 0
var _runtime_probe_frames: int = 0
var _runtime_probe_steps: int = 0
var _runtime_probe_sim_us: int = 0
var _runtime_launched_reported: bool = false
var _returning_to_lobby: bool = false
var _network_match_cleaned_up: bool = false
var _last_reconnect_successes_seen: int = 0

var food_label: Label
var wood_label: Label
var gold_label: Label
var population_label: Label
var age_label: Label
var time_label: Label
var status_label: Label
var selection_label: Label
var combat_detail_label: Label
var team_observation: WarfireTeamObservation
var control_group_toggle: Button
var action_bar: HBoxContainer
var action_scroll: ScrollContainer
var action_row: HBoxContainer
var action_context_button: Button
var action_more_button: Button
var action_drawer
var top_bar_panel: PanelContainer
var top_bar_margin: MarginContainer
var top_resource_bar: HBoxContainer
var minimap_panel: PanelContainer
var bottom_bar_panel: PanelContainer
var selection_panel: PanelContainer
var selection_bottom_row: HBoxContainer
var ready_overlay: ColorRect
var ready_subtitle_label: Label
var top_exit_button: Button
var top_home_button: Button
var ready_exit_button: Button
var ready_start_button: Button
var ready_network_status_label: Label
var pause_button: Button
var pause_overlay: ColorRect
var pause_exit_button: Button
var match_overlay: ColorRect
var match_result_label: Label
var match_summary_label: Label
var match_restart_button: Button
var match_replay_button: Button
var match_exit_button: Button
var network_status_overlay: ColorRect
var network_status_title_label: Label
var network_status_message_label: Label
var network_status_exit_button: Button
var minimap_toggle_button: Button
var minimap_title_label: Label
var minimap_collapsed: bool = false
var selection_hp_bar: ProgressBar
var selection_icon: Control
var network_state_badge: PanelContainer
var network_state_label: Label
var status_toast_panel: PanelContainer
var _selection_icon_id: String = ""
var _last_hud_resources: Dictionary = {}
var _minimap_alert_until_tick: int = -1
var _compact_layout: bool = false
var _active_safe_insets: Dictionary = {"left": 0.0, "top": 0.0, "right": 0.0, "bottom": 0.0}
var _selection_panel_expanded_cached: bool = true
var _pending_death_cells: Dictionary = {}

var theme_font: Font
var ui_theme: Theme


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	AudioManager.set_backgrounded(false)
	AudioManager.apply_settings()
	_build_theme()
	RuntimeBridge.connect_app_event(self, &"_on_runtime_app_event")
	var debug_build := OS.is_debug_build()
	# QA-only probes are available only in debug builds.
	_runtime_probe_enabled = debug_qa_enabled(
		debug_build,
		OS.get_environment("WARFIRE_RUNTIME_PROBE") == "1",
		FileAccess.file_exists("user://warfire_runtime_probe.flag")
	)
	_runtime_probe_last_us = Time.get_ticks_usec()
	registry = WarfireContentRegistry.new()
	var errors := registry.load_pack("res://data/content_packs/core.base/manifest.json")
	if not errors.is_empty():
		_show_fatal_error("内容加载失败\n" + "\n".join(errors), "CONTENT_LOAD_FAILED")
		return
	runtime_launch = RuntimeBridge.read_launch_context(registry)
	_runtime_match_id = str(runtime_launch.get("match_id", ""))
	var runtime_error := str(runtime_launch.get("error", ""))
	if not runtime_error.is_empty():
		_runtime_error_reported = true
		_show_fatal_error("原生启动配置无效\n" + runtime_error, runtime_error)
		return
	if bool(runtime_launch.get("configured", false)):
		network_config = runtime_launch.get("network_config", {})
		var runtime_map_id := str(runtime_launch.get("map_id", ""))
		if not runtime_map_id.is_empty():
			local_map_id = runtime_map_id
	else:
		network_config = WarfireBattleSessionConfig.load_remote()
		if str(network_config.get("path", "")) == WarfireBattleSessionConfig.USER_SESSION_PATH:
			var consumed_session := WarfireBattleSessionConfig.clear_user_session()
			if not bool(consumed_session.get("ok", false)):
				_show_fatal_error("联机会话清理失败", str(consumed_session.get("error", "NETWORK_SESSION_CLEAR_FAILED")))
				return
	var config_error := str(network_config.get("error", ""))
	if not config_error.is_empty():
		_show_fatal_error("联机会话配置无效\n" + config_error, config_error)
		return
	is_network_mode = bool(network_config.get("enabled", false))
	network_qa_mode = debug_qa_enabled(debug_build and is_network_mode, OS.get_environment("WARFIRE_NETWORK_QA") == "1")
	network_auto_start = is_network_mode and (network_qa_mode or debug_qa_enabled(debug_build, OS.get_environment("WARFIRE_AUTO_START") == "1"))
	network_trace = debug_qa_enabled(debug_build and is_network_mode, OS.get_environment("WARFIRE_NETWORK_TRACE") == "1")
	if is_network_mode:
		errors = _prepare_network_simulation()
	else:
		WarfireUserSettings.load_settings()
		ai_difficulty = WarfireUserSettings.ai_difficulty
		if not ai_difficulty in WarfireUserSettings.VALID_AI_DIFFICULTIES:
			ai_difficulty = "normal"
		errors = _prepare_local_simulation()
	if not errors.is_empty():
		_show_fatal_error("对局启动失败\n" + "\n".join(errors))
		return
	_build_layout()
	AudioManager.play_loop_event("audio.ambient.battle", self)
	if ready_overlay != null and ready_overlay.visible:
		UiEffects.fade_in(ready_overlay, 0.18, 0.0)
	if not is_network_mode:
		_select_initial_workers()
	_set_status("拖动地图平移，双指缩放。先选农民采集资源，再建兵营出兵。", UiTokens.COLOR_TEXT_PRIMARY)
	_refresh_all()
	if OS.is_debug_build() and OS.get_environment("WARFIRE_CAPTURE") == "1":
		_start_battle()
		call_deferred("_capture_debug_frame")
	if OS.is_debug_build() and not is_network_mode and OS.get_environment("WARFIRE_AUTO_START") == "1":
		_start_battle()
	if OS.is_debug_build() and OS.get_environment("WARFIRE_REPLAY_QA") == "1":
		call_deferred("_open_replay_qa")
	if OS.is_debug_build() and OS.get_environment("WARFIRE_LOCAL_QA") == "1":
		call_deferred("_run_local_qa")
	if OS.is_debug_build() and OS.get_environment("WARFIRE_TIME_LIMIT_QA") == "1":
		call_deferred("_run_time_limit_qa")
	if debug_qa_enabled(debug_build, OS.get_environment("WARFIRE_RENDER_QA") == "1", FileAccess.file_exists("user://warfire_render_qa.flag")):
		call_deferred("_run_render_qa")
	if debug_qa_enabled(debug_build, OS.get_environment("WARFIRE_ZOOM_QA") == "1", FileAccess.file_exists("user://warfire_zoom_qa.flag")):
		call_deferred("_run_zoom_qa")
	if debug_qa_enabled(debug_build, OS.get_environment("WARFIRE_VISIBILITY_QA") == "1", FileAccess.file_exists("user://warfire_visibility_qa.flag")):
		call_deferred("_run_visibility_qa")
	if OS.is_debug_build() and (OS.get_environment("WARFIRE_AGE4_UI_QA") == "1" \
		or FileAccess.file_exists("user://warfire_age4_ui_qa.flag")):
		call_deferred("_run_age4_ui_qa")
	if OS.is_debug_build() and (OS.get_environment("WARFIRE_P1_COMBAT_UI_QA") == "1" \
		or FileAccess.file_exists("user://warfire_p1_combat_ui_qa.flag")):
		call_deferred("_run_p1_combat_ui_qa")
	var ai_perf_qa_enabled := OS.get_environment("WARFIRE_AI_PERF_QA") == "1" \
		or FileAccess.file_exists("user://warfire_ai_perf_qa.flag")
	if OS.is_debug_build() and ai_perf_qa_enabled:
		call_deferred("_run_ai_perf_qa")
	if RuntimeBridge.is_ios_file_bridge_available():
		call_deferred("_report_launched_after_first_frame")


func _prepare_local_simulation() -> Array[String]:
	# QA-only override for desktop/device render and path probes.
	if OS.is_debug_build():
		var debug_map_id := OS.get_environment("WARFIRE_DEBUG_MAP")
		if debug_map_id.is_empty() and FileAccess.file_exists("user://warfire_debug_map.txt"):
			var debug_map_file := FileAccess.open("user://warfire_debug_map.txt", FileAccess.READ)
			if debug_map_file != null:
				debug_map_id = debug_map_file.get_as_text().strip_edges()
		if not debug_map_id.is_empty():
			local_map_id = debug_map_id
	simulation = WarfireSimulationRunner.new()
	var specs := [
		{"player_id": 1, "team_id": 1, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team1.slot1", "team_slot": 1},
		{"player_id": 2, "team_id": 2, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team2.slot1", "team_slot": 1},
	]
	var errors := simulation.start_match(registry, local_map_id, specs, 20261213)
	if errors.is_empty():
		ai = WarfireSimpleAIController.new(simulation, 2, 1)
		_apply_ai_difficulty(ai_difficulty)
		local_player_id = 1
		local_team_id = 1
	return errors


func _prepare_network_simulation() -> Array[String]:
	var errors: Array[String] = []
	var map_id := str(network_config.get("map_id", "map.warfire_crossroads"))
	simulation = WarfireSimulationRunner.new()
	simulation.registry = registry
	simulation.map_state = WarfireMapState.new()
	errors = simulation.map_state.load_from(registry, map_id)
	if not errors.is_empty():
		return errors
	simulation.world = WarfireWorldState.new()
	simulation.world.map_id = map_id
	simulation.world.catalog_hash = registry.catalog_hash
	simulation.world.match_phase = "CONNECTING"
	var existing := get_tree().root.get_node_or_null("NetworkRuntime")
	if existing != null and existing != network_client:
		existing.free()
	network_client = WarfireBattleNetworkClient.new()
	network_client.name = "NetworkRuntime"
	var ticket_provider := Callable()
	if not str(network_config.get("room_id", "")).is_empty():
		reconnect_backend_client = WarfireBackendClient.new()
		reconnect_backend_client.name = "ReconnectBackendClient"
		add_child(reconnect_backend_client)
		ticket_provider = Callable(self, "_fetch_reconnect_ticket")
	var configured := network_client.configure(network_config, registry, ticket_provider)
	if not bool(configured.get("ok", false)):
		errors.append(str(configured.get("error", "NETWORK_CONFIG_INVALID")))
		return errors
	network_client.state_changed.connect(_on_network_state_changed)
	network_client.authenticated.connect(_on_network_authenticated)
	network_client.snapshot_applied.connect(_on_network_snapshot)
	network_client.command_result.connect(_on_network_command_result)
	network_client.game_event.connect(_on_network_game_event)
	network_client.match_ended.connect(_on_network_match_ended)
	network_client.connection_failed.connect(_on_network_connection_failed)
	network_client.tree_entered.connect(_on_network_client_entered_tree)
	get_tree().root.add_child.call_deferred(network_client)
	return errors


func _on_network_client_entered_tree() -> void:
	var started := network_client.start()
	if not bool(started.get("ok", false)) and network_client.state != WarfireBattleNetworkClient.STATE_RECONNECTING:
		_on_network_connection_failed(str(started.get("error", "NETWORK_START_FAILED")))


func _fetch_reconnect_ticket(room_id_value: String) -> Dictionary:
	if reconnect_backend_client == null or not is_instance_valid(reconnect_backend_client):
		return {
			"ok": false,
			"error": "NETWORK_TICKET_REFRESH_UNAVAILABLE",
			"recoverable": false,
		}
	if not reconnect_backend_client.is_configured():
		return {
			"ok": false,
			"error": "NETWORK_TICKET_REFRESH_UNAVAILABLE",
			"recoverable": false,
		}
	var ensured: Dictionary = await reconnect_backend_client.ensure_session()
	if not bool(ensured.get("ok", false)):
		return _reconnect_ticket_error(str(ensured.get("error", "BACKEND_SESSION_MISSING")))
	var issued: Dictionary = await reconnect_backend_client.get_join_ticket(room_id_value)
	if not bool(issued.get("ok", false)):
		return _reconnect_ticket_error(str(issued.get("error", "NETWORK_TICKET_REFRESH_FAILED")))
	var data: Dictionary = issued.get("data", {})
	var expected_match_id := str(network_config.get("match_id", ""))
	if str(data.get("matchId", "")) != expected_match_id:
		return {
			"ok": false,
			"error": "NETWORK_RECONNECT_MATCH_CHANGED",
			"recoverable": false,
		}
	return {
		"ok": true,
		"match_id": str(data.get("matchId", "")),
		"server_host": str(data.get("serverHost", "")),
		"server_port": int(data.get("serverPort", 0)),
		"protocol_version": int(data.get("protocolVersion", 0)),
		"content_catalog_hash": str(data.get("contentCatalogHash", "")),
		"join_ticket": str(data.get("joinTicket", "")),
	}


func _reconnect_ticket_error(error_code: String) -> Dictionary:
	var recoverable := WarfireBattleNetworkClient.is_recoverable_ticket_error(error_code)
	print("WARFIRE_RECONNECT_TICKET_ERROR code=%s recoverable=%s" % [error_code, str(recoverable)])
	return {"ok": false, "error": error_code, "recoverable": recoverable}


func _exit_tree() -> void:
	RuntimeBridge.disconnect_app_event(self, &"_on_runtime_app_event")
	_shutdown_network_client()
	AudioManager.stop_loop_event("audio.ambient.battle")
	if is_network_mode:
		WarfireBattleSessionConfig.clear_user_session()


func _shutdown_network_client() -> void:
	if network_client != null and is_instance_valid(network_client):
		network_client.shutdown()
		if not network_client.is_queued_for_deletion():
			network_client.queue_free()
	network_client = null
	if is_inside_tree():
		var runtime := get_tree().root.get_node_or_null("NetworkRuntime")
		if runtime != null and not runtime.is_queued_for_deletion():
			runtime.queue_free()
	if reconnect_backend_client != null and is_instance_valid(reconnect_backend_client):
		reconnect_backend_client.cancel_pending_request()
		if not reconnect_backend_client.is_queued_for_deletion():
			reconnect_backend_client.queue_free()
	reconnect_backend_client = null
	var multiplayer_api := get_multiplayer()
	if multiplayer_api != null and multiplayer_api.multiplayer_peer != null:
		multiplayer_api.multiplayer_peer = null


func _report_launched_after_first_frame() -> void:
	if _runtime_launched_reported:
		return
	if OS.is_debug_build() and OS.get_environment("WARFIRE_TEST_SKIP_LAUNCHED") == "1":
		return
	if DisplayServer.get_name() == "headless":
		await get_tree().process_frame
	else:
		await RenderingServer.frame_post_draw
	if _runtime_launched_reported:
		return
	_runtime_launched_reported = true
	var tick := simulation.world.tick if simulation != null and simulation.world != null else 0
	RuntimeBridge.report_runtime_event("LAUNCHED", _runtime_match_id, "FIRST_FRAME", tick, {
		"engine": "4.8",
		"contractVersion": 1,
	})
	if OS.is_debug_build() \
		and OS.get_environment("WARFIRE_TEST_END_MATCH") == "1" \
		and _runtime_match_id == "local.filebridge.two" \
		and simulation != null and simulation.world != null:
		simulation.world.match_phase = "ENDED"
		simulation.world.match_end_reason = "QA_MATCH_END"
		simulation.world.winner_team_id = 1
		_show_match_end()


func _process(delta: float) -> void:
	if _returning_to_lobby:
		return
	var probe_start_us := Time.get_ticks_usec() if _runtime_probe_enabled else 0
	if get_tree().paused:
		_flush_runtime_probe(probe_start_us, 0)
		return
	if is_network_mode:
		_flush_runtime_probe(probe_start_us, 0)
		return
	if game_paused:
		_flush_runtime_probe(probe_start_us, 0)
		return
	if not simulation_started or simulation == null or simulation.world.match_phase != "RUNNING":
		_flush_runtime_probe(probe_start_us, 0)
		return
	_tick_accumulator += delta
	var steps := 0
	while _tick_accumulator >= 1.0 / TICKS_PER_SECOND and steps < 5:
		_tick_accumulator -= 1.0 / TICKS_PER_SECOND
		ai.update()
		simulation.step(1)
		steps += 1
		if simulation.world.match_phase == "ENDED":
			break
	if steps > 0:
		_refresh_runtime()
	_flush_runtime_probe(probe_start_us, steps)


func _flush_runtime_probe(probe_start_us: int, steps: int) -> void:
	if not _runtime_probe_enabled:
		return
	var now_us := Time.get_ticks_usec()
	_runtime_probe_frames += 1
	_runtime_probe_steps += steps
	if probe_start_us > 0:
		_runtime_probe_sim_us += now_us - probe_start_us
	var elapsed_us := now_us - _runtime_probe_last_us
	if elapsed_us < 1_000_000:
		return
	var elapsed_s := float(elapsed_us) / 1_000_000.0
	var tick_now := 0
	var path_stats: Dictionary = {}
	var entity_count := 0
	if simulation != null and simulation.world != null:
		tick_now = simulation.world.tick
		entity_count = simulation.world.entities.size()
	if simulation != null and simulation.path_service != null:
		path_stats = simulation.path_service.get_statistics()
	var tick_rate := float(tick_now - _runtime_probe_last_tick) / maxf(0.001, elapsed_s)
	var avg_frame_ms := float(_runtime_probe_sim_us) / 1000.0 / maxf(1.0, float(_runtime_probe_frames))
	var avg_tick_ms := float(_runtime_probe_sim_us) / 1000.0 / maxf(1.0, float(_runtime_probe_steps))
	print("WARFIRE_RUNTIME_PROBE fps=%.1f tick=%d tick_rate=%.2f frames=%d steps=%d sim_frame_ms=%.2f sim_tick_ms=%.2f entities=%d path=%s" % [
		Engine.get_frames_per_second(),
		tick_now,
		tick_rate,
		_runtime_probe_frames,
		_runtime_probe_steps,
		avg_frame_ms,
		avg_tick_ms,
		entity_count,
		str(path_stats),
	])
	_runtime_probe_last_us = now_us
	_runtime_probe_last_tick = tick_now
	_runtime_probe_frames = 0
	_runtime_probe_steps = 0
	_runtime_probe_sim_us = 0


func _notification(what: int) -> void:
	# QA-only escape hatch: headless/desktop performance probes may not own OS focus.
	if what == NOTIFICATION_APPLICATION_PAUSED:
		AudioManager.set_backgrounded(true)
	if what == NOTIFICATION_APPLICATION_RESUMED:
		AudioManager.set_backgrounded(false)
	if what == NOTIFICATION_APPLICATION_FOCUS_OUT and not is_network_mode \
		and not debug_qa_enabled(OS.is_debug_build(), OS.get_environment("WARFIRE_NO_FOCUS_PAUSE") == "1"):
		_set_game_paused(true)
	elif what == NOTIFICATION_WM_GO_BACK_REQUEST:
		_handle_back_request()


func _unhandled_input(event: InputEvent) -> void:
	if event.is_action_pressed("ui_cancel"):
		_handle_back_request()
		get_viewport().set_input_as_handled()


func _handle_back_request() -> void:
	if ready_overlay != null and ready_overlay.visible:
		_exit_game()
		return
	if match_overlay != null and match_overlay.visible:
		_exit_game()
		return
	if network_status_overlay != null and network_status_overlay.visible:
		_exit_game()
		return
	if action_drawer != null and action_drawer.is_open():
		action_drawer.close_drawer()
		AudioManager.play_event("audio.ui.cancel", self)
		_set_status("已关闭指挥面板，当前选择保持不变", UiTokens.COLOR_TEXT_MUTED)
		return
	if not input_modes.is_default():
		input_modes.cancel()
		_clear_build_preview()
		_rebuild_actions()
		_refresh_selection_text_only()
		_set_status("已取消当前操作", UiTokens.COLOR_TEXT_MUTED)
		return
	if is_network_mode:
		_set_status("联机对局请使用右上角退出按钮", UiTokens.COLOR_STATE_WARNING)
		return
	if game_paused:
		_set_status("战斗已暂停，请点击“继续作战”", UiTokens.COLOR_TEXT_PRIMARY)
		return
	_set_game_paused(true)
func _build_theme() -> void:
	ui_theme = UiTheme.build_theme()
	theme_font = ui_theme.default_font
	theme = ui_theme


func _build_layout() -> void:
	var background := ColorRect.new()
	background.color = UiTokens.COLOR_BG_DEEP
	background.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	add_child(background)

	battlefield = WarfireBattlefieldView.new()
	battlefield.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	add_child(battlefield)
	battlefield.configure(simulation, 1, input_modes)
	battlefield.entity_tapped.connect(_on_entity_tapped)
	battlefield.ground_tapped.connect(_on_ground_tapped)
	battlefield.box_selected.connect(_on_box_selected)
	battlefield.camera_changed.connect(_on_camera_changed)

	_build_top_bar()
	_build_minimap()
	_build_bottom_bar()
	_build_selection_panel()
	_build_action_drawer()
	_build_match_overlay()
	_build_ready_overlay()
	_build_pause_overlay()
	_build_network_status_overlay()
	resized.connect(_apply_safe_area_layout)
	_apply_safe_area_layout()


func _add_hud_stat(parent: HBoxContainer, icon_id: String, text: String, tone: Color) -> Label:
	var chip := HBoxContainer.new()
	chip.mouse_filter = Control.MOUSE_FILTER_IGNORE
	chip.add_theme_constant_override("separation", UiTokens.SPACE_XS)
	var icon := UiComponents.make_icon(icon_id, 18.0, tone)
	icon.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	chip.add_child(icon)
	var label := UiComponents.make_label(text, "label", 17)
	label.add_theme_color_override("font_color", tone)
	chip.add_child(label)
	parent.add_child(chip)
	return label


func _update_hud_resource(label: Label, key: String, value: int, text: String) -> void:
	if label == null:
		return
	label.text = text
	if _last_hud_resources.has(key) and int(_last_hud_resources[key]) != value:
		UiEffects.flash_label(label, UiTokens.COLOR_BRASS_BRIGHT, 0.32)
	_last_hud_resources[key] = value


func _toggle_minimap_collapsed() -> void:
	minimap_collapsed = not minimap_collapsed
	if minimap != null:
		minimap.visible = not minimap_collapsed
	if minimap_toggle_button != null:
		_swap_button_icon(minimap_toggle_button, UiTokens.ICON_UI_MORE if minimap_collapsed else UiTokens.ICON_UI_CLOSE, 22.0)
		minimap_toggle_button.tooltip_text = "展开小地图" if minimap_collapsed else "折叠小地图"
	_apply_safe_area_layout()


func _swap_button_icon(button: Button, icon_id: String, pixel_size: float = 22.0) -> void:
	if button == null or button.get_child_count() == 0:
		return
	var container := button.get_child(0)
	if container.get_child_count() == 0:
		return
	var icon := container.get_child(0)
	if icon.has_method("configure"):
		icon.call("configure", icon_id, pixel_size, UiTokens.COLOR_TEXT_PRIMARY)


func _update_selection_visual(first: WarfireEntityState) -> void:
	if selection_hp_bar == null:
		return
	if first == null or selected_ids.is_empty():
		selection_hp_bar.visible = false
		if selection_icon != null and _selection_icon_id != UiTokens.ICON_UI_PROFILE:
			selection_icon.call("configure", UiTokens.ICON_UI_PROFILE, 24.0, UiTokens.COLOR_TEXT_MUTED)
			_selection_icon_id = UiTokens.ICON_UI_PROFILE
		return
	var total_hp := 0
	var total_max := 0
	for entity_id in selected_ids:
		var entity := _view_entity(entity_id)
		if entity != null:
			total_hp += maxi(0, entity.hp)
			total_max += maxi(1, entity.max_hp)
	selection_hp_bar.max_value = maxf(1.0, float(total_max))
	selection_hp_bar.value = minf(float(total_hp), selection_hp_bar.max_value)
	selection_hp_bar.visible = true
	var icon_id := _selection_icon_for(first)
	if selection_icon != null and icon_id != _selection_icon_id:
		selection_icon.call("configure", icon_id, 24.0, UiTokens.COLOR_BRASS_BRIGHT)
		_selection_icon_id = icon_id


func _selection_icon_for(entity: WarfireEntityState) -> String:
	if entity == null:
		return UiTokens.ICON_UI_PROFILE
	if entity.kind == WarfireEntityState.Kind.BUILDING:
		return UiTokens.ICON_COMMAND_BUILD
	if entity.kind == WarfireEntityState.Kind.RESOURCE:
		return UiComponents.icon_id_for_resource(entity.definition_id)
	if entity.has_tag("tag.worker"):
		return UiTokens.ICON_COMMAND_GATHER
	if selected_ids.size() > 1:
		return UiTokens.ICON_COMMAND_FORMATION
	return UiTokens.ICON_COMMAND_ATTACK


func _update_network_badge(state: String) -> void:
	if network_state_badge == null:
		return
	match state:
		WarfireBattleNetworkClient.STATE_CONNECTING, WarfireBattleNetworkClient.STATE_AUTHENTICATING, WarfireBattleNetworkClient.STATE_AUTHENTICATED:
			UiComponents.set_badge_text(network_state_badge, "连接中", "warning")
		WarfireBattleNetworkClient.STATE_LIVE:
			UiComponents.set_badge_text(network_state_badge, "已连接", "success")
		WarfireBattleNetworkClient.STATE_RECONNECTING:
			UiComponents.set_badge_text(network_state_badge, "重连中", "warning")
		WarfireBattleNetworkClient.STATE_FAILED:
			UiComponents.set_badge_text(network_state_badge, "连接失败", "danger")
		WarfireBattleNetworkClient.STATE_ENDED:
			UiComponents.set_badge_text(network_state_badge, "已结束", "neutral")
		_:
			UiComponents.set_badge_text(network_state_badge, "联机", "info")

func _build_top_bar() -> void:
	var panel := _panel("hud")
	top_bar_panel = panel
	panel.anchor_right = 1.0
	panel.offset_left = 236.0
	panel.offset_top = 10.0
	panel.offset_right = -12.0
	panel.offset_bottom = 64.0
	add_child(panel)
	var margin := _margin_container(UiTokens.SPACE_MD, UiTokens.SPACE_SM, UiTokens.SPACE_MD, UiTokens.SPACE_SM)
	top_bar_margin = margin
	panel.add_child(margin)
	var bar := HBoxContainer.new()
	bar.name = "TopResourceBar"
	bar.add_theme_constant_override("separation", UiTokens.SPACE_MD)
	top_resource_bar = bar
	margin.add_child(bar)
	food_label = _add_hud_stat(bar, UiTokens.ICON_RESOURCE_FOOD, "食物 0", UiTokens.COLOR_STATE_WARNING)
	wood_label = _add_hud_stat(bar, UiTokens.ICON_RESOURCE_WOOD, "木材 0", UiTokens.COLOR_STATE_SUCCESS)
	gold_label = _add_hud_stat(bar, UiTokens.ICON_RESOURCE_GOLD, "黄金 0", UiTokens.COLOR_BRASS_BRIGHT)
	population_label = _add_hud_stat(bar, UiTokens.ICON_STATUS_POPULATION, "人口 0/0", UiTokens.COLOR_FACTION_ALLY)
	age_label = _add_hud_stat(bar, UiTokens.ICON_STATUS_AGE, "第一时代", UiTokens.COLOR_TEXT_PRIMARY)
	time_label = _add_hud_stat(bar, UiTokens.ICON_UI_CLOCK, "00:00", UiTokens.COLOR_TEXT_SECONDARY)
	var spacer := Control.new()
	spacer.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	bar.add_child(spacer)
	network_state_badge = UiComponents.make_badge("连接中", "info")
	network_state_badge.visible = is_network_mode
	network_state_label = network_state_badge.get_node_or_null("BadgeLabel") as Label
	bar.add_child(network_state_badge)
	top_home_button = UiComponents.make_icon_text_button(UiTokens.ICON_UI_BACK, "回到基地", "ghost", 15, 112.0)
	top_home_button.name = "TopHomeButton"
	top_home_button.pressed.connect(_focus_home)
	bar.add_child(top_home_button)
	pause_button = UiComponents.make_button("暂停", "secondary", 16)
	pause_button.custom_minimum_size = Vector2(72.0, 48.0)
	pause_button.visible = not is_network_mode
	pause_button.disabled = true
	pause_button.pressed.connect(_toggle_pause)
	bar.add_child(pause_button)
	top_exit_button = UiComponents.make_icon_text_button(UiTokens.ICON_UI_EXIT, "退出", "ghost", 16, 88.0)
	top_exit_button.pressed.connect(_exit_game)
	bar.add_child(top_exit_button)

	status_toast_panel = UiComponents.make_plain_panel("toast")
	status_toast_panel.name = "StatusToast"
	status_toast_panel.mouse_filter = Control.MOUSE_FILTER_IGNORE
	status_toast_panel.anchor_left = 0.5
	status_toast_panel.anchor_right = 0.5
	status_toast_panel.offset_left = -380.0
	status_toast_panel.offset_right = 380.0
	status_toast_panel.offset_top = 70.0
	status_toast_panel.offset_bottom = 112.0
	status_toast_panel.visible = false
	add_child(status_toast_panel)
	var status_margin := _margin_container(UiTokens.SPACE_LG, UiTokens.SPACE_XS, UiTokens.SPACE_LG, UiTokens.SPACE_XS)
	status_toast_panel.add_child(status_margin)
	status_label = UiComponents.make_label("", "body", 16)
	status_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	status_label.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	status_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	status_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	status_label.size_flags_vertical = Control.SIZE_EXPAND_FILL
	status_label.add_theme_color_override("font_color", UiTokens.COLOR_TEXT_PRIMARY)
	status_margin.add_child(status_label)

func _build_minimap() -> void:
	var panel := _panel("hud")
	minimap_panel = panel
	panel.offset_left = 12.0
	panel.offset_top = 10.0
	panel.offset_right = 228.0
	panel.offset_bottom = 186.0
	add_child(panel)
	var margin := _margin_container(UiTokens.SPACE_SM, UiTokens.SPACE_SM, UiTokens.SPACE_SM, UiTokens.SPACE_SM)
	panel.add_child(margin)
	var box := VBoxContainer.new()
	box.add_theme_constant_override("separation", UiTokens.SPACE_XS)
	margin.add_child(box)
	var header := HBoxContainer.new()
	header.add_theme_constant_override("separation", UiTokens.SPACE_XS)
	box.add_child(header)
	header.add_child(UiComponents.make_icon(UiTokens.ICON_UI_MATCHES, 18.0, UiTokens.COLOR_BRASS_BRIGHT))
	minimap_title_label = UiComponents.make_label("战场概览", "caption", 14)
	minimap_title_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	header.add_child(minimap_title_label)
	minimap_toggle_button = UiComponents.make_icon_button(UiTokens.ICON_UI_CLOSE, "折叠小地图", UiTokens.ICON_BUTTON_SIZE)
	minimap_toggle_button.name = "MinimapCollapseButton"
	minimap_toggle_button.pressed.connect(_toggle_minimap_collapsed)
	header.add_child(minimap_toggle_button)
	minimap = WarfireMinimapView.new()
	minimap.custom_minimum_size = Vector2(196.0, 108.0)
	minimap.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	box.add_child(minimap)
	minimap.configure(simulation, 1)
	minimap.camera_cell_requested.connect(_on_minimap_camera_requested)

func _build_bottom_bar() -> void:
	var panel := _panel("hud")
	bottom_bar_panel = panel
	panel.resized.connect(_queue_action_scroll_refresh)
	panel.anchor_top = 1.0
	panel.anchor_right = 1.0
	panel.anchor_bottom = 1.0
	panel.offset_left = 10.0
	panel.offset_right = -10.0
	panel.offset_top = -BOTTOM_BAR_TOP_OFFSET
	panel.offset_bottom = -BOTTOM_BAR_BOTTOM_OFFSET
	add_child(panel)
	var margin := _margin_container(UiTokens.SPACE_MD, UiTokens.SPACE_SM, UiTokens.SPACE_MD, UiTokens.SPACE_SM)
	panel.add_child(margin)
	action_row = HBoxContainer.new()
	action_row.add_theme_constant_override("separation", UiTokens.SPACE_SM)
	action_row.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	action_row.size_flags_vertical = Control.SIZE_EXPAND_FILL
	margin.add_child(action_row)
	action_scroll = ScrollContainer.new()
	action_scroll.name = "ActionScroll"
	action_scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_AUTO
	action_scroll.vertical_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	action_scroll.follow_focus = true
	action_scroll.mouse_filter = Control.MOUSE_FILTER_STOP
	action_scroll.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	action_scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	action_scroll.resized.connect(_queue_action_scroll_refresh)
	action_row.add_child(action_scroll)
	action_bar = HBoxContainer.new()
	action_bar.name = "ActionBar"
	action_bar.alignment = BoxContainer.ALIGNMENT_BEGIN
	action_bar.add_theme_constant_override("separation", UiTokens.SPACE_SM)
	action_bar.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	action_scroll.add_child(action_bar)
	action_context_button = UiComponents.make_icon_text_button(UiTokens.ICON_UI_MORE, "指挥", "primary", 16, 124.0)
	action_context_button.name = "ContextActionButton"
	action_context_button.custom_minimum_size = Vector2(124.0, 58.0)
	action_context_button.tooltip_text = "打开当前选择的操作卡片"
	action_context_button.pressed.connect(_on_context_action_pressed)
	action_row.add_child(action_context_button)
	action_more_button = UiComponents.make_icon_text_button(UiTokens.ICON_UI_MORE, "翻页", "secondary", 14, 72.0)
	action_more_button.name = "MoreActionsButton"
	action_more_button.custom_minimum_size = Vector2(72.0, 58.0)
	action_more_button.tooltip_text = "查看后续操作按钮"
	action_more_button.visible = false
	action_more_button.pressed.connect(_advance_action_scroll)
	action_row.add_child(action_more_button)

func _build_selection_panel() -> void:
	var panel := _panel("hud")
	selection_panel = panel
	panel.anchor_top = 1.0
	panel.anchor_bottom = 1.0
	panel.offset_left = 12.0
	panel.offset_top = -248.0
	panel.offset_right = 652.0
	panel.offset_bottom = -100.0
	add_child(panel)
	var margin := _margin_container(UiTokens.SPACE_SM, UiTokens.SPACE_SM, UiTokens.SPACE_SM, UiTokens.SPACE_SM)
	panel.add_child(margin)
	var box := VBoxContainer.new()
	box.add_theme_constant_override("separation", UiTokens.SPACE_XS)
	margin.add_child(box)
	var top_row := HBoxContainer.new()
	top_row.add_theme_constant_override("separation", UiTokens.SPACE_SM)
	box.add_child(top_row)
	selection_icon = UiComponents.make_icon(UiTokens.ICON_UI_PROFILE, 24.0, UiTokens.COLOR_TEXT_MUTED)
	selection_icon.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	top_row.add_child(selection_icon)
	selection_label = UiComponents.make_label("", "label", 15)
	selection_label.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	selection_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	selection_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	selection_label.max_lines_visible = 2
	top_row.add_child(selection_label)
	selection_hp_bar = UiComponents.make_progress_bar(100.0, false)
	selection_hp_bar.name = "SelectionHealthBar"
	selection_hp_bar.custom_minimum_size = Vector2(0.0, 8.0)
	selection_hp_bar.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	selection_hp_bar.mouse_filter = Control.MOUSE_FILTER_IGNORE
	selection_hp_bar.visible = false
	box.add_child(selection_hp_bar)
	var bottom_row := HBoxContainer.new()
	selection_bottom_row = bottom_row
	bottom_row.add_theme_constant_override("separation", UiTokens.SPACE_XS)
	box.add_child(bottom_row)
	combat_detail_label = UiComponents.make_label("", "caption", 13)
	combat_detail_label.name = "CombatDetail"
	combat_detail_label.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	combat_detail_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	combat_detail_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	combat_detail_label.max_lines_visible = 2
	bottom_row.add_child(combat_detail_label)
	control_group_toggle = UiComponents.make_button("编队", "toggle", 14)
	control_group_toggle.toggle_mode = true
	control_group_toggle.custom_minimum_size = Vector2(64.0, 48.0)
	control_group_toggle.tooltip_text = "编队保存/召回"
	control_group_toggle.pressed.connect(_toggle_control_group_assignment)
	bottom_row.add_child(control_group_toggle)
	for group_index in [1, 2, 3, 4]:
		var group_button := UiComponents.make_button(str(group_index), "secondary", 14)
		group_button.custom_minimum_size = Vector2(48.0, 48.0)
		group_button.tooltip_text = "编队 %d" % group_index
		group_button.pressed.connect(_handle_control_group.bind(group_index))
		bottom_row.add_child(group_button)
		control_group_buttons[group_index] = group_button
	_refresh_control_group_buttons()


func _build_action_drawer() -> void:
	action_drawer = ActionDrawerScript.new()
	action_drawer.name = "ActionDrawer"
	add_child(action_drawer)
	action_drawer.item_selected.connect(_on_action_drawer_item_selected)


func _apply_safe_area_layout() -> void:
	var insets := SafeArea.display_insets(size) if OS.has_feature("mobile") else {"left": 0.0, "top": 0.0, "right": 0.0, "bottom": 0.0}
	var left := float(insets.get("left", 0.0))
	var top := float(insets.get("top", 0.0))
	var right := float(insets.get("right", 0.0))
	var bottom := float(insets.get("bottom", 0.0))
	_active_safe_insets = {"left": left, "top": top, "right": right, "bottom": bottom}
	var effective_size := size
	if DisplayServer.get_name() != "headless":
		var window_size := Vector2(DisplayServer.window_get_size())
		if window_size.x > 0.0 and window_size.y > 0.0:
			effective_size = window_size
	_compact_layout = is_compact_viewport(effective_size)
	if OS.has_feature("mobile") and not _safe_area_reported:
		_safe_area_reported = true
		print("WARFIRE_SAFE_AREA scene=Battle viewport=%s window=%s safe=%s insets=%s" % [size, DisplayServer.window_get_size(), DisplayServer.get_display_safe_area(), insets])
	if bottom_bar_panel != null:
		bottom_bar_panel.offset_left = 10.0 + left
		bottom_bar_panel.offset_right = -10.0 - right
		bottom_bar_panel.offset_top = -BOTTOM_BAR_TOP_OFFSET - bottom
		bottom_bar_panel.offset_bottom = -BOTTOM_BAR_BOTTOM_OFFSET - bottom
	_layout_minimap_and_selection(left, right, top, bottom)
	_apply_compact_hud_layout()
	if battlefield != null:
		battlefield.set_camera_frame_bottom_inset(BOTTOM_BAR_TOP_OFFSET + bottom + CAMERA_HUD_CLEARANCE)
	if minimap != null and battlefield != null:
		minimap.set_camera(battlefield.camera_center, battlefield.get_camera_view_rect())
	if action_drawer != null:
		action_drawer.apply_safe_area(left, top, right, bottom, _compact_layout)
	_sync_observations()
	_queue_action_scroll_refresh()


func _layout_minimap_and_selection(left: float, right: float, top: float, bottom: float) -> void:
	var minimap_width := 176.0 if _compact_layout else 216.0
	var minimap_map_width := minimap_width - 20.0
	var minimap_map_height := 78.0 if _compact_layout else 108.0
	var minimap_right := 12.0 + left + minimap_width
	if minimap_panel != null:
		minimap_panel.offset_left = 12.0 + left
		minimap_panel.offset_right = minimap_right
		minimap_panel.offset_top = 10.0 + top
		minimap_panel.offset_bottom = 10.0 + top + (64.0 if minimap_collapsed else 68.0 + minimap_map_height)
	if minimap != null:
		minimap.custom_minimum_size = Vector2(minimap_map_width, minimap_map_height)
	if top_bar_panel != null:
		top_bar_panel.offset_left = minimap_right + 8.0
		top_bar_panel.offset_top = 10.0 + top
		top_bar_panel.offset_right = -12.0 - right
		top_bar_panel.offset_bottom = 64.0 + top
	_layout_selection_panel(left, right, bottom)
	if status_toast_panel != null:
		var main_left := minimap_right + 8.0
		var main_right := size.x - 12.0 - right
		var toast_width := minf(620.0, maxf(240.0, main_right - main_left))
		var toast_shift := (main_left - 12.0 - right) * 0.5
		status_toast_panel.offset_left = -toast_width * 0.5 + toast_shift
		status_toast_panel.offset_right = toast_width * 0.5 + toast_shift
		status_toast_panel.offset_top = 70.0 + top
		status_toast_panel.offset_bottom = 112.0 + top


func _selection_panel_expanded() -> bool:
	if not selected_ids.is_empty():
		return true
	for group_index in control_group_buttons:
		if not _valid_control_group_ids(int(group_index)).is_empty():
			return true
	return false


func _layout_selection_panel(left: float, right: float, bottom: float) -> void:
	if selection_panel == null:
		return
	var expanded := _selection_panel_expanded()
	_selection_panel_expanded_cached = expanded
	var selection_height := (132.0 if _compact_layout else 148.0) if expanded else (64.0 if _compact_layout else 72.0)
	var selection_width := 640.0 if expanded else (360.0 if _compact_layout else 420.0)
	var selection_left := 12.0 + left
	var selection_right := minf(selection_left + selection_width, size.x - 12.0 - right)
	selection_panel.offset_left = selection_left
	selection_panel.offset_right = maxf(selection_left + 320.0, selection_right)
	selection_panel.offset_top = -100.0 - selection_height - bottom
	selection_panel.offset_bottom = -100.0 - bottom


func _update_selection_panel_compact_state() -> void:
	if selection_panel == null:
		return
	var expanded := _selection_panel_expanded()
	if selection_bottom_row != null:
		selection_bottom_row.visible = expanded
	if expanded == _selection_panel_expanded_cached:
		return
	_layout_selection_panel(
		float(_active_safe_insets.get("left", 0.0)),
		float(_active_safe_insets.get("right", 0.0)),
		float(_active_safe_insets.get("bottom", 0.0))
	)


func _apply_compact_hud_layout() -> void:
	var stat_font_size := 14 if _compact_layout else 17
	for label in [food_label, wood_label, gold_label, population_label, age_label, time_label]:
		if label != null:
			label.add_theme_font_size_override("font_size", stat_font_size)
	if top_resource_bar != null:
		top_resource_bar.add_theme_constant_override("separation", 6 if _compact_layout else UiTokens.SPACE_MD)
	if top_bar_margin != null:
		var side := 8 if _compact_layout else UiTokens.SPACE_MD
		top_bar_margin.add_theme_constant_override("margin_left", side)
		top_bar_margin.add_theme_constant_override("margin_right", side)
	if top_home_button != null:
		top_home_button.custom_minimum_size.x = 92.0 if _compact_layout else 112.0
	if pause_button != null:
		pause_button.custom_minimum_size.x = 64.0 if _compact_layout else 72.0
	if top_exit_button != null:
		top_exit_button.custom_minimum_size.x = 76.0 if _compact_layout else 88.0
	if action_context_button != null:
		action_context_button.custom_minimum_size.x = 108.0 if _compact_layout else 128.0
	if action_more_button != null:
		action_more_button.custom_minimum_size.x = 64.0 if _compact_layout else 72.0

func _build_match_overlay() -> void:
	match_overlay = ColorRect.new()
	match_overlay.color = UiTokens.COLOR_OVERLAY_SCRIM
	match_overlay.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	match_overlay.visible = false
	match_overlay.mouse_filter = Control.MOUSE_FILTER_STOP
	add_child(match_overlay)
	var center := CenterContainer.new()
	center.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	match_overlay.add_child(center)
	var panel := _panel("dialog")
	panel.custom_minimum_size = Vector2(460.0, 360.0)
	center.add_child(panel)
	var margin := _margin_container(UiTokens.SPACE_3XL, UiTokens.SPACE_XXL, UiTokens.SPACE_3XL, UiTokens.SPACE_XXL)
	panel.add_child(margin)
	var box := VBoxContainer.new()
	box.alignment = BoxContainer.ALIGNMENT_CENTER
	box.add_theme_constant_override("separation", UiTokens.SPACE_LG)
	margin.add_child(box)
	match_result_label = UiComponents.make_label("胜利", "display", 44)
	match_result_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	match_result_label.add_theme_color_override("font_color", UiTokens.COLOR_BRASS_BRIGHT)
	box.add_child(match_result_label)
	match_summary_label = UiComponents.make_label("所有敌方主基地已被摧毁", "body", 18)
	match_summary_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	match_summary_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	match_summary_label.add_theme_color_override("font_color", UiTokens.COLOR_TEXT_SECONDARY)
	box.add_child(match_summary_label)
	match_restart_button = UiComponents.make_button("再来一局", "primary", 18)
	match_restart_button.custom_minimum_size = Vector2(200.0, 56.0)
	match_restart_button.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	match_restart_button.visible = not is_network_mode
	match_restart_button.disabled = is_network_mode
	match_restart_button.pressed.connect(func() -> void: get_tree().reload_current_scene())
	box.add_child(match_restart_button)
	match_replay_button = UiComponents.make_button("查看回放", "secondary", 17)
	match_replay_button.custom_minimum_size = Vector2(200.0, 48.0)
	match_replay_button.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	match_replay_button.disabled = is_network_mode or not FileAccess.file_exists("user://local_match_replay.json")
	match_replay_button.pressed.connect(func() -> void: get_tree().change_scene_to_file("res://scenes/game/Replay.tscn"))
	box.add_child(match_replay_button)
	match_exit_button = UiComponents.make_button("返回大厅" if is_network_mode else "退出游戏", "ghost", 17)
	match_exit_button.custom_minimum_size = Vector2(200.0, 48.0)
	match_exit_button.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	match_exit_button.pressed.connect(_exit_game)
	box.add_child(match_exit_button)

func _build_network_status_overlay() -> void:
	network_status_overlay = ColorRect.new()
	network_status_overlay.color = UiTokens.COLOR_OVERLAY_SCRIM
	network_status_overlay.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	network_status_overlay.visible = false
	network_status_overlay.mouse_filter = Control.MOUSE_FILTER_STOP
	add_child(network_status_overlay)
	var center := CenterContainer.new()
	center.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	network_status_overlay.add_child(center)
	var panel := _panel("dialog")
	panel.custom_minimum_size = Vector2(480.0, 270.0)
	center.add_child(panel)
	var margin := _margin_container(UiTokens.SPACE_3XL, UiTokens.SPACE_XXL, UiTokens.SPACE_3XL, UiTokens.SPACE_XXL)
	panel.add_child(margin)
	var box := VBoxContainer.new()
	box.alignment = BoxContainer.ALIGNMENT_CENTER
	box.add_theme_constant_override("separation", UiTokens.SPACE_LG)
	margin.add_child(box)
	var status_icon := UiComponents.make_icon(UiTokens.ICON_UI_WARNING, 36.0, UiTokens.COLOR_STATE_WARNING)
	status_icon.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	box.add_child(status_icon)
	network_status_title_label = UiComponents.make_label("联机重连中", "title", 30)
	network_status_title_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	box.add_child(network_status_title_label)
	network_status_message_label = UiComponents.make_label("正在重新连接权威战场…", "body", 18)
	network_status_message_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	network_status_message_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	network_status_message_label.add_theme_color_override("font_color", UiTokens.COLOR_TEXT_SECONDARY)
	box.add_child(network_status_message_label)
	network_status_exit_button = UiComponents.make_button("返回大厅", "primary", 18)
	network_status_exit_button.custom_minimum_size = Vector2(190.0, 52.0)
	network_status_exit_button.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	network_status_exit_button.pressed.connect(_exit_game)
	box.add_child(network_status_exit_button)

func _build_pause_overlay() -> void:
	pause_overlay = ColorRect.new()
	pause_overlay.color = UiTokens.COLOR_OVERLAY_SCRIM
	pause_overlay.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	pause_overlay.visible = false
	pause_overlay.mouse_filter = Control.MOUSE_FILTER_STOP
	add_child(pause_overlay)
	var center := CenterContainer.new()
	center.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	pause_overlay.add_child(center)
	var panel := _panel("dialog")
	panel.custom_minimum_size = Vector2(440.0, 310.0)
	center.add_child(panel)
	var margin := _margin_container(UiTokens.SPACE_3XL, UiTokens.SPACE_XXL, UiTokens.SPACE_3XL, UiTokens.SPACE_XXL)
	panel.add_child(margin)
	var box := VBoxContainer.new()
	box.alignment = BoxContainer.ALIGNMENT_CENTER
	box.add_theme_constant_override("separation", UiTokens.SPACE_LG)
	margin.add_child(box)
	var pause_icon := UiComponents.make_icon(UiTokens.ICON_UI_PAUSE, 36.0, UiTokens.COLOR_BRASS_BRIGHT)
	pause_icon.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	box.add_child(pause_icon)
	var title := UiComponents.make_label("战斗已暂停", "title", 32)
	title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	box.add_child(title)
	var note := UiComponents.make_label("单机 Tick 已停止。切到后台会自动暂停。", "body", 17)
	note.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	note.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	note.add_theme_color_override("font_color", UiTokens.COLOR_TEXT_SECONDARY)
	box.add_child(note)
	var resume := UiComponents.make_button("继续作战", "primary", 18)
	resume.custom_minimum_size = Vector2(190.0, 54.0)
	resume.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	resume.pressed.connect(_toggle_pause)
	box.add_child(resume)
	pause_exit_button = UiComponents.make_button("退出游戏", "ghost", 17)
	pause_exit_button.custom_minimum_size = Vector2(190.0, 48.0)
	pause_exit_button.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	pause_exit_button.pressed.connect(_exit_game)
	box.add_child(pause_exit_button)

func _build_ready_overlay() -> void:
	ready_overlay = ColorRect.new()
	ready_overlay.color = UiTokens.COLOR_OVERLAY_SCRIM
	ready_overlay.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	ready_overlay.mouse_filter = Control.MOUSE_FILTER_STOP
	add_child(ready_overlay)
	var center := CenterContainer.new()
	center.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	ready_overlay.add_child(center)
	var panel := _panel("dialog")
	panel.custom_minimum_size = Vector2(720.0, 480.0)
	center.add_child(panel)
	var margin := _margin_container(UiTokens.SPACE_4XL, UiTokens.SPACE_3XL, UiTokens.SPACE_4XL, UiTokens.SPACE_3XL)
	panel.add_child(margin)
	var box := VBoxContainer.new()
	box.add_theme_constant_override("separation", UiTokens.SPACE_MD)
	margin.add_child(box)
	var title := UiComponents.make_label("烽火纪元", "display", 44)
	title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	box.add_child(title)
	ready_subtitle_label = UiComponents.make_label(_ready_subtitle_text(), "section", 20)
	ready_subtitle_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	ready_subtitle_label.add_theme_color_override("font_color", UiTokens.COLOR_TEXT_SECONDARY)
	box.add_child(ready_subtitle_label)
	var line := HSeparator.new()
	line.add_theme_constant_override("separation", UiTokens.SPACE_SM)
	box.add_child(line)
	var time_limit_text := "不限时" if simulation.world.match_time_limit_ticks <= 0 else _format_time(float(simulation.world.match_time_limit_ticks) / TICKS_PER_SECOND)
	var objective_text := "胜利目标：摧毁敌方主基地\n比赛时限 %s；时限到达后按存活主基地、生命比例、军事单位价值依次裁决。\n\n" % time_limit_text
	var goals := UiComponents.make_label((objective_text + "所有玩家进入战场后点击开始，服务器将同步权威战斗。\n\n" if is_network_mode else objective_text) + "1  选择农民，点击食物、木材或黄金开始采集\n2  选择主基地：训练农民、研究改良工具、升级时代\n3  选择农民建造住房与兵营，再用兵营训练军队\n4  选择部队点击敌人，或用“攻击移动”向敌方推进", "body", 18)
	goals.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	goals.add_theme_color_override("font_color", UiTokens.COLOR_TEXT_PRIMARY)
	box.add_child(goals)
	var controls := UiComponents.make_label("拖动地图平移  ·  双指缩放  ·  框选启用拖框  ·  选择部队后可用编队 1–4", "caption", 16)
	controls.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	controls.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	box.add_child(controls)
	if is_network_mode:
		ready_network_status_label = UiComponents.make_label("正在连接战场服务器…", "info", 17)
		ready_network_status_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		ready_network_status_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		box.add_child(ready_network_status_label)
	ready_start_button = UiComponents.make_button("连接战场中…" if is_network_mode else "开始作战", "primary", 22)
	ready_start_button.custom_minimum_size = Vector2(220.0, 60.0)
	ready_start_button.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	ready_start_button.disabled = is_network_mode
	ready_start_button.pressed.connect(_start_battle)
	box.add_child(ready_start_button)
	ready_exit_button = UiComponents.make_button("退出游戏", "ghost", 16)
	ready_exit_button.custom_minimum_size = Vector2(140.0, 48.0)
	ready_exit_button.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	ready_exit_button.pressed.connect(_exit_game)
	box.add_child(ready_exit_button)

func _start_battle() -> void:
	if simulation_started:
		return
	if is_network_mode:
		if not network_snapshot_received or network_client == null:
			_set_status("正在等待权威战场快照…", UiTokens.COLOR_STATE_WARNING)
			return
		if network_client.state not in ["AUTHENTICATED", "LIVE"]:
			_set_status("联机链路尚未就绪", UiTokens.COLOR_STATE_DANGER)
			return
	simulation_started = true
	if ready_overlay != null:
		ready_overlay.visible = false
	if pause_button != null:
		pause_button.disabled = false
	AudioManager.play_event("audio.ui.confirm", self)
	_set_game_paused(false)
	_select_initial_workers()
	_focus_home()
	if is_network_mode:
		network_client.send_match_ready()
		_set_status("已进入战场，等待双方部署…", UiTokens.COLOR_TEXT_PRIMARY)
		if network_qa_mode:
			print("WARFIRE_NETWORK_QA_READY player=%d team=%d" % [local_player_id, local_team_id])
	else:
		_set_status("先采集资源并建立经济。敌方 AI 已经开始行动。", UiTokens.COLOR_TEXT_PRIMARY)


func _set_ai_difficulty(value: String) -> void:
	if is_network_mode or ai == null:
		return
	ai_difficulty = value if value in ["easy", "normal", "hard"] else "normal"
	_apply_ai_difficulty(ai_difficulty)
	if ready_subtitle_label != null:
		ready_subtitle_label.text = _ready_subtitle_text()
	var label := "轻松" if ai_difficulty == "easy" else "强硬" if ai_difficulty == "hard" else "标准"
	_set_status("已选择%s AI" % label, UiTokens.COLOR_STATE_SUCCESS)


func _apply_ai_difficulty(value: String) -> void:
	if ai == null or simulation == null or simulation.registry == null:
		return
	var profile: Dictionary = simulation.registry.ai_profiles.get("ai." + value, {})
	if profile.is_empty():
		return
	ai.apply_profile(profile)


func _ai_difficulty_text(value: String = ai_difficulty) -> String:
	if value == "easy":
		return "轻松"
	if value == "hard":
		return "强硬"
	return "标准"


func _ready_subtitle_text() -> String:
	if is_network_mode:
		return "联机标准发展战 · %s" % _match_format_text()
	return "单人标准发展战 · 1V1 · %s AI" % _ai_difficulty_text()


func _on_network_state_changed(next_state: String, message: String) -> void:
	if next_state != WarfireBattleNetworkClient.STATE_STOPPED:
		_update_network_badge(next_state)
	if _returning_to_lobby or next_state == WarfireBattleNetworkClient.STATE_STOPPED:
		return
	if status_label != null:
		var color := UiTokens.COLOR_STATE_INFO
		if next_state == WarfireBattleNetworkClient.STATE_FAILED:
			color = UiTokens.COLOR_STATE_DANGER
		elif next_state == WarfireBattleNetworkClient.STATE_RECONNECTING:
			color = UiTokens.COLOR_STATE_WARNING
		elif next_state == WarfireBattleNetworkClient.STATE_LIVE:
			color = UiTokens.COLOR_STATE_SUCCESS
		_set_status(message, color)
	if ready_network_status_label != null and ready_overlay != null and ready_overlay.visible and not simulation_started:
		match next_state:
			WarfireBattleNetworkClient.STATE_CONNECTING:
				ready_network_status_label.text = "正在连接战场服务器…"
			WarfireBattleNetworkClient.STATE_AUTHENTICATING:
				ready_network_status_label.text = "正在验证联机票据…"
			WarfireBattleNetworkClient.STATE_AUTHENTICATED:
				ready_network_status_label.text = "身份验证完成，等待首个权威快照…"
			WarfireBattleNetworkClient.STATE_LIVE:
				ready_network_status_label.text = "正在同步权威快照…"
			WarfireBattleNetworkClient.STATE_RECONNECTING:
				ready_network_status_label.text = "连接中断，正在重连…"
			WarfireBattleNetworkClient.STATE_FAILED:
				ready_network_status_label.text = "联机连接失败，请返回大厅"
			WarfireBattleNetworkClient.STATE_ENDED:
				ready_network_status_label.text = "对局已结束"
	match next_state:
		WarfireBattleNetworkClient.STATE_RECONNECTING:
			_show_network_status("联机重连中", message + "\n重连期间无法下达新命令，请稍候。")
		WarfireBattleNetworkClient.STATE_LIVE:
			if network_status_overlay != null and network_status_overlay.visible:
				_hide_network_status()
				_set_status("联机连接已恢复，继续作战", UiTokens.COLOR_STATE_SUCCESS)
		WarfireBattleNetworkClient.STATE_FAILED:
			_show_network_status(
				"联机连接失败",
				_network_failure_message(message) + "\n请返回大厅后重新创建或加入房间。"
			)
		WarfireBattleNetworkClient.STATE_ENDED:
			_hide_network_status()


func _show_network_status(title: String, message: String) -> void:
	if network_status_overlay == null or network_status_title_label == null or network_status_message_label == null:
		return
	network_status_title_label.text = title
	network_status_message_label.text = message
	network_status_overlay.visible = true


func _hide_network_status() -> void:
	if network_status_overlay != null:
		network_status_overlay.visible = false


func _network_failure_message(reason: String) -> String:
	match reason:
		"NETWORK_RECONNECT_EXHAUSTED":
			return "多次重连失败，请检查网络后返回大厅重新加入房间"
		"NETWORK_RECONNECT_DEADLINE_EXCEEDED":
			return "重连等待超时，请返回大厅重新加入房间"
		"NETWORK_TICKET_REFRESH_UNAVAILABLE", "BACKEND_NOT_CONFIGURED", "BACKEND_URL_INVALID":
			return "当前会话缺少重连票据能力，请返回大厅重新加入房间"
		"NETWORK_TICKET_REUSED":
			return "服务器未签发新的联机票据，已停止重连"
		"RECONNECT_WINDOW_EXPIRED", "JOIN_REJECTED_RECONNECT_WINDOW_EXPIRED":
			return "重连窗口已过期，无法重新加入本局"
		"AUTH_PROTOCOL_MISMATCH", "NETWORK_PROTOCOL_MISMATCH", "AUTH_SIMULATION_MISMATCH", "AUTH_TICK_RATE_MISMATCH":
			return "客户端与战场版本不一致，请更新后重试"
		"AUTH_CATALOG_MISMATCH", "NETWORK_CATALOG_MISMATCH":
			return "地图内容与当前版本不一致，请返回大厅刷新"
		"RECONNECT_IDENTITY_CHANGED", "AUTH_MATCH_MISMATCH", "NETWORK_RECONNECT_MATCH_CHANGED":
			return "重连身份或对局不匹配，已停止重连"
		"NETWORK_RECONNECT_ENDPOINT_CHANGED":
			return "战场服务器地址发生变化，请返回大厅重新加入"
		"JOIN_REJECTED_PLAYER_ALREADY_CONNECTED", "PLAYER_ALREADY_CONNECTED":
			return "旧连接尚未释放，重连未成功"
		"SERVER_ACTIVITY_TIMEOUT":
			return "战场服务器长时间无响应"
		_:
			return "联机连接失败：" + reason


func _finish_network_match_cleanup() -> void:
	if _network_match_cleaned_up:
		return
	_network_match_cleaned_up = true
	_hide_network_status()
	WarfireBattleSessionConfig.clear_user_session()
	_shutdown_network_client()


func _on_network_authenticated(player_id: int, team_id: int) -> void:
	local_player_id = player_id
	local_team_id = team_id
	if network_trace:
		print("WARFIRE_NETWORK_TRACE_AUTH player=%d team=%d" % [player_id, team_id])
	if battlefield != null:
		battlefield.set_human_player(player_id, team_id)
	if minimap != null:
		minimap.set_human_player(player_id, team_id)
	_sync_observations()


func _on_network_snapshot(world: WarfireWorldState) -> void:
	var first_snapshot := not network_snapshot_received
	simulation.world = world
	simulation.refresh_visibility()
	_sync_observations()
	network_snapshot_received = true
	network_qa_snapshot_count += 1
	if not first_snapshot and network_client != null and network_client.reconnect_successes > _last_reconnect_successes_seen:
		_last_reconnect_successes_seen = network_client.reconnect_successes
		input_modes.cancel()
		_clear_build_preview()
		pending_build_cell = Vector2i(-1, -1)
		pending_build_valid = false
	if first_snapshot:
		if battlefield != null:
			battlefield.set_human_player(local_player_id, local_team_id)
		if minimap != null:
			minimap.set_human_player(local_player_id, local_team_id)
	if network_auto_start and not simulation_started:
		_start_battle()
	if first_snapshot and network_trace:
		print("WARFIRE_NETWORK_TRACE_SNAPSHOT tick=%d entities=%d" % [world.tick, world.entities.size()])
	var valid_selection: Array[int] = []
	for entity_id in selected_ids:
		if world.get_entity(entity_id) != null:
			valid_selection.append(entity_id)
	selected_ids = valid_selection
	if battlefield != null:
		battlefield.set_selection(selected_ids)
	_refresh_control_group_buttons()
	if ready_start_button != null and not simulation_started:
		ready_start_button.disabled = false
		ready_start_button.text = "进入战场"
	if ready_network_status_label != null and ready_overlay != null and ready_overlay.visible and not simulation_started:
		ready_network_status_label.text = "已连接权威战场，点击进入战场"
	if first_snapshot:
		_refresh_all()
	else:
		_refresh_runtime()
	if is_network_mode and simulation.world.match_phase == "ENDED":
		_finish_network_match_cleanup()
	if network_qa_mode:
		_run_network_qa_probe()


func _on_network_game_event(event: Dictionary) -> void:
	if str(event.get("event_type", "")) != "COMMAND_REJECTED":
		return
	_set_status("命令失败：" + _reason_text(str(event.get("reason", ""))), UiTokens.COLOR_STATE_DANGER)
	AudioManager.play_event("audio.command.rejected", self)


func _on_network_command_result(_command_id: String, accepted: bool, reason: String) -> void:
	if not accepted:
		_set_status(_reason_text(reason), UiTokens.COLOR_STATE_DANGER)
	if network_qa_mode and accepted:
		network_qa_command_accepted = true
		_finish_network_qa_if_ready()


func _run_network_qa_probe() -> void:
	if not network_qa_mode or simulation.world.match_phase != "RUNNING":
		return
	if not network_qa_command_sent:
		var resource_id := 0
		for entity_id in simulation.world.entity_ids_sorted(WarfireEntityState.Kind.RESOURCE):
			resource_id = entity_id
			break
		if resource_id > 0:
			_select_initial_workers()
			var result := _issue_gather(resource_id)
			network_qa_command_sent = bool(result.get("accepted", false))
	_finish_network_qa_if_ready()


func _finish_network_qa_if_ready() -> void:
	if network_qa_command_accepted and network_qa_snapshot_count >= 3:
		print("WARFIRE_NETWORK_QA_PASSED tick=%d entities=%d snapshots=%d" % [simulation.world.tick, simulation.world.entities.size(), network_qa_snapshot_count])
		if network_client != null:
			network_client.shutdown()
		get_tree().quit(0)


func _on_network_match_ended(winner_team_id: int, reason: String) -> void:
	simulation.world.winner_team_id = winner_team_id
	simulation.world.match_end_reason = reason
	simulation.world.match_phase = "ENDED"
	_refresh_runtime()
	_finish_network_match_cleanup()


func _on_network_connection_failed(reason: String) -> void:
	if _returning_to_lobby or _network_match_cleaned_up:
		return
	var message := _network_failure_message(reason)
	_set_status(message, UiTokens.COLOR_STATE_DANGER)
	AudioManager.play_event("audio.ui.error", self)
	if ready_network_status_label != null and ready_overlay != null and ready_overlay.visible and not simulation_started:
		ready_network_status_label.text = "联机连接失败，请返回大厅"
	_show_network_status("联机连接失败", message + "\n请返回大厅后重新创建或加入房间。")


func _select_initial_workers() -> void:
	var worker_ids: Array[int] = []
	for entity_id in simulation.world.entity_ids_sorted(WarfireEntityState.Kind.UNIT):
		var entity := simulation.world.get_entity(entity_id)
		if _is_own_entity(entity) and entity.has_tag("tag.worker"):
			worker_ids.append(entity.entity_id)
	_set_selection(worker_ids)


func _on_entity_tapped(entity_id: int, _screen_position: Vector2) -> void:
	var entity := simulation.world.get_entity(entity_id)
	if entity == null:
		return
	match input_modes.mode:
		WarfireInputModeController.Mode.BUILD_PLACEMENT:
			_preview_build(entity.cell)
			return
		WarfireInputModeController.Mode.REPAIR_TARGET:
			_issue_repair(entity_id)
			return
		WarfireInputModeController.Mode.ATTACK_MOVE_TARGET:
			_issue_attack_move(entity.cell)
			return
		WarfireInputModeController.Mode.RALLY_TARGET:
			_issue_rally(entity.cell)
			return
	if _selected_has_workers() and entity.kind == WarfireEntityState.Kind.RESOURCE:
		_issue_gather(entity_id)
		return
	if _selected_has_combat_units() and entity.team_id != local_team_id:
		_issue_attack(entity_id)
		return
	_set_selection([entity_id])


func _on_ground_tapped(cell: Vector2i) -> void:
	if simulation == null or simulation.map_state == null:
		return
	if not simulation.map_state.is_inside(cell):
		_set_status("请在地图内选择", UiTokens.COLOR_STATE_WARNING)
		return
	match input_modes.mode:
		WarfireInputModeController.Mode.BUILD_PLACEMENT:
			_preview_build(cell)
		WarfireInputModeController.Mode.ATTACK_MOVE_TARGET:
			_issue_attack_move(cell)
		WarfireInputModeController.Mode.RALLY_TARGET:
			_issue_rally(cell)
		WarfireInputModeController.Mode.REPAIR_TARGET:
			_set_status("维修模式：请点击受损的己方建筑", UiTokens.COLOR_STATE_WARNING)
		_:
			if _selected_has_usable_units():
				_issue_move(cell)
			else:
				_set_selection([])


func _on_box_selected(entity_ids: Array) -> void:
	if input_modes.mode == WarfireInputModeController.Mode.BOX_SELECT:
		input_modes.cancel()
	_set_selection(entity_ids)


func _sync_observations() -> void:
	if simulation == null:
		return
	team_observation = simulation.get_player_observation(local_player_id)
	if battlefield != null:
		battlefield.set_team_observation(team_observation)
	if minimap != null:
		minimap.set_observation(team_observation)
	if minimap != null and battlefield != null:
		minimap.set_camera(battlefield.camera_center, battlefield.get_camera_view_rect())


func _on_camera_changed(center: Vector2) -> void:
	if minimap != null:
		minimap.set_camera(center, battlefield.get_camera_view_rect())


func _on_minimap_camera_requested(cell: Vector2i) -> void:
	var clamped := Vector2i(clampi(cell.x, 0, simulation.map_state.size_cells.x - 1), clampi(cell.y, 0, simulation.map_state.size_cells.y - 1))
	battlefield.focus_cell(clamped)


func _issue_move(cell: Vector2i) -> void:
	var unit_ids := _selected_unit_ids(false)
	if unit_ids.is_empty():
		return
	var result := _submit_command("MOVE", {"unit_ids": unit_ids, "target_cell": [cell.x, cell.y]})
	_add_command_marker(result, cell, "MOVE")
	_after_command(result, "移动命令已下达", "audio.command.move")


func _issue_attack_move(cell: Vector2i) -> void:
	var unit_ids := _selected_combat_unit_ids()
	if unit_ids.is_empty():
		return
	var result := _submit_command("ATTACK_MOVE", {"unit_ids": unit_ids, "target_cell": [cell.x, cell.y]})
	_add_command_marker(result, cell, "ATTACK_MOVE")
	input_modes.cancel()
	_after_command(result, "攻击移动命令已下达", "audio.command.attack_move")
	_rebuild_actions()


func _issue_attack(target_entity_id: int) -> void:
	var unit_ids := _selected_combat_unit_ids()
	if unit_ids.is_empty():
		return
	var target := simulation.world.get_entity(target_entity_id)
	var result := _submit_command("ATTACK", {"unit_ids": unit_ids, "target_entity_id": target_entity_id})
	if target != null:
		_add_command_marker(result, target.cell, "ATTACK")
	_after_command(result, "攻击命令已下达", "audio.command.attack")


func _issue_gather(target_entity_id: int) -> Dictionary:
	var worker_ids := _selected_unit_ids(true)
	if worker_ids.is_empty():
		return {"accepted": false, "reason": "WORKER_REQUIRED"}
	var target := simulation.world.get_entity(target_entity_id)
	var result := _submit_command("GATHER", {"unit_ids": worker_ids, "target_entity_id": target_entity_id})
	if target != null:
		_add_command_marker(result, target.cell, "GATHER")
	_after_command(result, "采集命令已下达", "audio.command.move")
	return result


func _preview_build(cell: Vector2i) -> void:
	var worker_ids := _selected_unit_ids(true)
	if worker_ids.is_empty() or input_modes.building_definition_id.is_empty():
		return
	pending_build_cell = cell
	var definition: Dictionary = registry.buildings.get(input_modes.building_definition_id, {})
	var affordable := _can_afford_player(local_player_id, definition.get("cost", {}))
	var placement_error := simulation._building_placement_error(input_modes.building_definition_id, cell, local_player_id)
	pending_build_valid = affordable and placement_error.is_empty()
	var footprint_value: Array = definition.get("footprint_cells", [1, 1])
	battlefield.set_build_preview(cell, pending_build_valid, Vector2i(int(footprint_value[0]), int(footprint_value[1])))
	if pending_build_valid:
		_set_status("建造预览：" + _definition_name(input_modes.building_definition_id) + "，点击“确认建造”完成放置", UiTokens.COLOR_STATE_SUCCESS)
	elif not affordable:
		_set_status("资源不足，无法建造" + _definition_name(input_modes.building_definition_id), UiTokens.COLOR_STATE_DANGER)
	else:
		_set_status(_placement_reason_text(placement_error), UiTokens.COLOR_STATE_DANGER)
	_rebuild_actions()


func _confirm_build() -> void:
	if not pending_build_valid or pending_build_cell.x < 0:
		_set_status("请先选择合法建造位置", UiTokens.COLOR_STATE_WARNING)
		return
	var worker_ids := _selected_unit_ids(true)
	if worker_ids.is_empty() or input_modes.building_definition_id.is_empty():
		return
	var building_id := input_modes.building_definition_id
	var result := _submit_command("BUILD", {
		"unit_ids": worker_ids,
		"building_definition_id": building_id,
		"target_cell": [pending_build_cell.x, pending_build_cell.y],
	})
	if bool(result.get("accepted", false)):
		_add_command_marker(result, pending_build_cell, "BUILD")
		input_modes.cancel()
		_clear_build_preview()
		_rebuild_actions()
	_after_command(result, "建造命令已下达", "audio.building.placed")


func _issue_repair(target_entity_id: int) -> void:
	var worker_ids := _selected_unit_ids(true)
	if worker_ids.is_empty():
		return
	var target := simulation.world.get_entity(target_entity_id)
	var result := _submit_command("REPAIR", {"unit_ids": worker_ids, "target_entity_id": target_entity_id})
	if target != null:
		_add_command_marker(result, target.cell, "REPAIR")
	if bool(result.get("accepted", false)):
		input_modes.cancel()
		_rebuild_actions()
	_after_command(result, "维修命令已下达", "audio.ui.confirm")


func _issue_rally(cell: Vector2i) -> void:
	var building := _single_selected_building()
	if building == null:
		return
	var result := _submit_command("SET_RALLY_POINT", {"building_id": building.entity_id, "target_cell": [cell.x, cell.y]})
	_add_command_marker(result, cell, "RALLY")
	if bool(result.get("accepted", false)):
		input_modes.cancel()
		_rebuild_actions()
	_after_command(result, "集结点已设置", "audio.command.move")


func _train_unit(unit_id: String) -> void:
	var building := _single_selected_building()
	if building == null:
		return
	var result := _submit_command("TRAIN_UNIT", {"building_id": building.entity_id, "unit_id": unit_id})
	_after_command(result, "已加入生产队列", "audio.ui.confirm")


func _cancel_production() -> void:
	var building := _single_selected_building()
	if building == null or building.production_queue.is_empty():
		_set_status("当前建筑没有可取消的生产", UiTokens.COLOR_STATE_WARNING)
		return
	var result := _submit_command("CANCEL_PRODUCTION", {"building_id": building.entity_id, "queue_index": 0})
	_after_command(result, "已取消队首生产并返还资源", "audio.ui.cancel")


func _research(research_id: String) -> void:
	var building := _single_selected_building()
	if building == null:
		return
	var result := _submit_command("RESEARCH_TECH", {"building_id": building.entity_id, "technology_id": research_id})
	_after_command(result, "研究已开始", "audio.research.started")


func _stop_selected() -> void:
	var unit_ids := _selected_unit_ids(false)
	if unit_ids.is_empty():
		return
	var result := _submit_command("STOP", {"unit_ids": unit_ids})
	_after_command(result, "已停止当前指令", "audio.command.stop")


func _add_command_marker(result: Dictionary, cell: Vector2i, kind: String) -> void:
	if bool(result.get("accepted", false)) and battlefield != null:
		battlefield.add_command_marker(cell, kind)


func _after_command(result: Dictionary, success_text: String, success_sound: String = "") -> void:
	if bool(result.get("accepted", false)):
		_set_status(success_text, UiTokens.COLOR_STATE_SUCCESS)
		if not success_sound.is_empty():
			AudioManager.play_event(success_sound, self)
	else:
		_set_status(_reason_text(String(result.get("reason", ""))), UiTokens.COLOR_STATE_DANGER)
		AudioManager.play_event("audio.command.rejected", self)


func _set_selection(entity_ids: Array) -> void:
	if control_group_toggle != null and control_group_toggle.button_pressed:
		_end_control_group_assignment()
	selected_ids.clear()
	for value in entity_ids:
		var entity_id := int(value)
		if simulation.world.get_entity(entity_id) != null and not (entity_id in selected_ids):
			selected_ids.append(entity_id)
	selected_ids.sort()
	if selected_ids.size() > MAX_SELECTION:
		selected_ids = selected_ids.slice(0, MAX_SELECTION)
		_set_status("最多同时选择 %d 个单位；已按稳定编号保留前 %d 个" % [MAX_SELECTION, MAX_SELECTION], UiTokens.COLOR_STATE_WARNING)
	battlefield.set_selection(selected_ids)
	_refresh_selection()
	_rebuild_actions()
	if selection_panel != null:
		UiEffects.pulse_control(selection_panel, 1.012, 0.10)
	if not selected_ids.is_empty():
		var first := simulation.world.get_entity(selected_ids[0])
		if _is_own_entity(first):
			AudioManager.play_event("audio.unit.select", self)


func _toggle_control_group_assignment() -> void:
	if control_group_toggle == null:
		return
	if control_group_toggle.button_pressed:
		input_modes.cancel()
		_clear_build_preview()
		_rebuild_actions()
	if control_group_toggle.button_pressed and _selected_unit_ids(false).is_empty():
		control_group_toggle.set_pressed_no_signal(false)
		_set_status("请先选择己方单位再保存编队", UiTokens.COLOR_STATE_WARNING)
	elif control_group_toggle.button_pressed:
		_set_status("编队保存：点击数字 1–4 保存当前部队", UiTokens.COLOR_STATE_INFO)
	else:
		_set_status("已退出编队保存", UiTokens.COLOR_TEXT_MUTED)
	_refresh_control_group_buttons()


func _handle_control_group(group_index: int) -> void:
	if not control_groups.has(group_index):
		return
	input_modes.cancel()
	_clear_build_preview()
	var valid_ids := _valid_control_group_ids(group_index)
	if control_group_toggle != null and control_group_toggle.button_pressed:
		var unit_ids := _selected_unit_ids(false)
		if unit_ids.is_empty():
			_set_status("请先选择己方单位再保存编队", UiTokens.COLOR_STATE_WARNING)
			return
		control_groups[group_index] = unit_ids.duplicate()
		_end_control_group_assignment()
		_refresh_control_group_buttons()
		_set_status("编队 %d 已保存 %d 个单位" % [group_index, unit_ids.size()], UiTokens.COLOR_STATE_SUCCESS)
		return
	if valid_ids.is_empty():
		_set_status("编队 %d 为空或单位已全部阵亡" % group_index, UiTokens.COLOR_STATE_WARNING)
		_refresh_control_group_buttons()
		_rebuild_actions()
		return
	_set_selection(valid_ids)
	_set_status("已召回编队 %d · %d 个单位" % [group_index, selected_ids.size()], UiTokens.COLOR_STATE_INFO)


func _end_control_group_assignment() -> void:
	if control_group_toggle != null:
		control_group_toggle.set_pressed_no_signal(false)
	_refresh_control_group_buttons()


func _valid_control_group_ids(group_index: int) -> Array[int]:
	var result: Array[int] = []
	var stored: Array = control_groups.get(group_index, [])
	for value in stored:
		var entity_id := int(value)
		var entity := simulation.world.get_entity(entity_id)
		if entity != null and entity.kind == WarfireEntityState.Kind.UNIT and _is_own_entity(entity) and not (entity_id in result):
			result.append(entity_id)
	result.sort()
	if result.size() > MAX_SELECTION:
		result = result.slice(0, MAX_SELECTION)
	control_groups[group_index] = result
	return result


func _refresh_control_group_buttons() -> void:
	if control_group_buttons.is_empty():
		return
	var assigning := control_group_toggle != null and control_group_toggle.button_pressed
	var signature_parts: Array[String] = [
		"assign=%s" % assigning,
		"selected_units=%s" % (not _selected_unit_ids(false).is_empty()),
	]
	var counts: Dictionary = {}
	for group_index in control_group_buttons:
		var valid_ids := _valid_control_group_ids(int(group_index))
		counts[group_index] = valid_ids.size()
		signature_parts.append("%d:%s" % [group_index, ",".join(valid_ids.map(func(value: int) -> String: return str(value)))])
	var signature := "|".join(signature_parts)
	if signature == _control_group_signature:
		return
	_control_group_signature = signature
	if control_group_toggle != null:
		control_group_toggle.text = "取消" if assigning else "编队"
		control_group_toggle.disabled = not assigning and _selected_unit_ids(false).is_empty()
	for group_index in control_group_buttons:
		var button: Button = control_group_buttons[group_index]
		var count := int(counts.get(group_index, 0))
		button.text = str(group_index) if count == 0 else "%d·%d" % [group_index, count]
		button.disabled = count == 0 and not assigning
	_update_selection_panel_compact_state()


func _selected_unit_ids(workers_only: bool) -> Array:
	var result: Array[int] = []
	for entity_id in selected_ids:
		var entity := simulation.world.get_entity(entity_id)
		if entity == null or entity.kind != WarfireEntityState.Kind.UNIT or not _is_own_entity(entity):
			continue
		if workers_only and not entity.has_tag("tag.worker"):
			continue
		result.append(entity_id)
	return result


func _selected_combat_unit_ids() -> Array:
	var result: Array[int] = []
	for entity_id in selected_ids:
		var entity := simulation.world.get_entity(entity_id)
		if entity != null and entity.kind == WarfireEntityState.Kind.UNIT and _is_own_entity(entity) and not entity.has_tag("tag.worker"):
			result.append(entity_id)
	return result


func _is_own_entity(entity: WarfireEntityState) -> bool:
	return entity != null and entity.owner_id == local_player_id


func _submit_command(command_type: String, args: Dictionary) -> Dictionary:
	if is_network_mode:
		if network_client == null:
			return {"accepted": false, "reason": "NETWORK_NOT_READY"}
		return network_client.send_command(command_type, args)
	return simulation.submit_command(local_player_id, command_type, args)


func _selected_has_workers() -> bool:
	return not _selected_unit_ids(true).is_empty()


func _selected_has_usable_units() -> bool:
	return not _selected_unit_ids(false).is_empty()


func _single_selected_building() -> WarfireEntityState:
	if selected_ids.size() != 1:
		return null
	var entity := simulation.world.get_entity(selected_ids[0])
	if entity != null and entity.kind == WarfireEntityState.Kind.BUILDING and _is_own_entity(entity):
		return entity
	return null


func _refresh_all() -> void:
	_refresh_runtime()
	_refresh_selection()
	_rebuild_actions()


func _refresh_runtime() -> void:
	_sync_observations()
	var player := simulation.world.get_player(local_player_id)
	if player != null:
		var food_value := int(player.resources.get("resource.food", 0))
		var wood_value := int(player.resources.get("resource.wood", 0))
		var gold_value := int(player.resources.get("resource.gold", 0))
		var population_value := simulation.get_population_used(local_player_id)
		_update_hud_resource(food_label, "food", food_value, ("食 %d" if _compact_layout else "食物 %d") % food_value)
		_update_hud_resource(wood_label, "wood", wood_value, ("木 %d" if _compact_layout else "木材 %d") % wood_value)
		_update_hud_resource(gold_label, "gold", gold_value, ("金 %d" if _compact_layout else "黄金 %d") % gold_value)
		_update_hud_resource(population_label, "population", population_value, ("人 %d/%d" if _compact_layout else "人口 %d/%d") % [population_value, player.population_cap])
		if not player.research.is_empty():
			age_label.text = ("研究 %dT" % int(player.research.get("remaining_ticks", 0))) if _compact_layout else ("研究 %s %dT" % [_definition_name(str(player.research.get("id", ""))), int(player.research.get("remaining_ticks", 0))])
		else:
			age_label.text = _definition_name(player.age_id)
	var elapsed_text := _format_time(float(simulation.world.tick) / TICKS_PER_SECOND)
	if simulation.world.match_time_limit_ticks > 0:
		var limit_text := _format_time(float(simulation.world.match_time_limit_ticks) / TICKS_PER_SECOND)
		time_label.text = ("%s/%s" if _compact_layout else "%s / %s") % [elapsed_text, limit_text]
	else:
		time_label.text = elapsed_text
	if _minimap_alert_until_tick >= 0 and simulation.world.tick > _minimap_alert_until_tick:
		_minimap_alert_until_tick = -1
		if minimap != null and minimap.has_method("clear_alert_cells"):
			minimap.call("clear_alert_cells")
	battlefield.queue_redraw()
	minimap.queue_redraw()
	_collect_new_events()
	if simulation.world.match_phase == "ENDED" and not _match_end_shown:
		_show_match_end()
	_refresh_selection_text_only()
	_refresh_action_state_if_needed()

func _refresh_action_state_if_needed() -> void:
	var player := simulation.world.get_player(local_player_id)
	if player == null:
		return
	var signature := "%s|%s|%s|%s" % [str(selected_ids), player.age_id, str(player.completed_technology_ids), str(player.research)]
	var next_age := registry.get_next_age_for_civilization(player.civilization_id, player.age_id)
	if not next_age.is_empty():
		for required_building_id in registry.get_required_building_ids_for_civilization_age(player.civilization_id, str(next_age.get("id", ""))):
			signature += "|req_building:%s:%s" % [required_building_id, _has_complete_building(required_building_id)]
	var building := _single_selected_building()
	if building != null and _is_entity_currently_visible(building.entity_id):
		var queue: Array[String] = []
		for item in building.production_queue:
			queue.append(str(item.get("unit_id", "")))
		signature += "|%d|%s" % [building.entity_id, ",".join(queue)]
	if signature == _action_signature:
		return
	_action_signature = signature
	_rebuild_actions()


func _refresh_selection() -> void:
	_refresh_selection_text_only()
	_refresh_control_group_buttons()


func _refresh_selection_text_only() -> void:
	if selection_label == null:
		return
	var visual_entity: WarfireEntityState = _view_entity(selected_ids[0]) if not selected_ids.is_empty() else null
	_update_selection_visual(visual_entity)
	combat_detail_label.text = ""
	if selected_ids.is_empty():
		selection_label.text = "未选择单位 · 点击己方单位或框选"
		_update_selection_panel_compact_state()
		return
	var first := _view_entity(selected_ids[0])
	if first == null:
		selection_label.text = "选择已失效"
		_update_selection_panel_compact_state()
		return
	var name := _entity_name(first)
	var mode_text := _mode_text()
	if first.kind == WarfireEntityState.Kind.UNIT:
		var worker_count := _selected_unit_ids(true).size()
		var combat_count := selected_ids.size() - worker_count
		var detail := "已选 %d 个单位" % selected_ids.size()
		if worker_count > 0 and combat_count > 0:
			detail += "（农民 %d / 军队 %d）" % [worker_count, combat_count]
		elif worker_count > 0:
			detail += "（农民）"
		elif combat_count > 0:
			detail += "（军队）"
		var engaged := 0
		var target_summary := ""
		for entity_id in selected_ids:
			var unit := _view_entity(entity_id)
			if unit == null or unit.kind != WarfireEntityState.Kind.UNIT:
				continue
			var target := _view_entity(unit.target_entity_id)
			if target == null or target.team_id == unit.team_id:
				continue
			engaged += 1
			if target_summary.is_empty():
				target_summary = _target_detail_text(unit.target_entity_id)
		if engaged > 0:
			var target_part := ""
			if not target_summary.is_empty():
				target_part = " · " + target_summary
			detail += "（交战 %d%s）" % [engaged, target_part]
		selection_label.text = "%s  ·  %s%s" % [name, detail, mode_text]
		combat_detail_label.text = _unit_selection_detail(first)
	elif first.kind == WarfireEntityState.Kind.BUILDING:
		var building_visible := _is_entity_currently_visible(first.entity_id)
		var hp_text := "%d/%d" % [first.hp, first.max_hp] if building_visible else "最后已知"
		var queue_text := ""
		if building_visible and not first.production_queue.is_empty():
			var current: Dictionary = first.production_queue[0]
			queue_text = "  ·  队列 %d · %s %d Tick" % [first.production_queue.size(), _definition_name(String(current.get("unit_id", ""))), int(current.get("remaining_ticks", 0))]
		selection_label.text = "%s  ·  生命 %s%s%s" % [name, hp_text, queue_text, mode_text]
		combat_detail_label.text = _building_detail_text(first, building_visible)
	else:
		if first.kind == WarfireEntityState.Kind.RESOURCE:
			var resource_visible := _is_entity_currently_visible(first.entity_id)
			var amount_text := str(first.resource_amount) if resource_visible else "最后已知"
			selection_label.text = "%s  ·  剩余 %s%s" % [name, amount_text, mode_text]
		else:
			selection_label.text = name + mode_text
	_update_selection_panel_compact_state()


func _unit_selection_detail(unit: WarfireEntityState) -> String:
	var definition: Dictionary = registry.units.get(unit.definition_id, {})
	var attributes: Dictionary = definition.get("attributes", {})
	var parts: Array[String] = [
		"%s · 生命 %d/%d · 攻击 %d · 护甲 %d · 视野 %d" % [
			_unit_role_text(definition),
			unit.hp,
			unit.max_hp,
			int(attributes.get("attack", 0)),
			int(attributes.get("armor", 0)),
			int(attributes.get("sight_cells", 0)),
		]
	]
	if selected_ids.size() == 1:
		parts.append("命令 " + _order_text(unit.order))
	var target_text := _target_detail_text(unit.target_entity_id)
	if not target_text.is_empty():
		parts.append(target_text)
	return " · ".join(parts)


func _building_detail_text(building: WarfireEntityState, currently_visible: bool) -> String:
	if not currently_visible:
		return "建筑 · 最后观察记忆"
	var parts: Array[String] = ["建筑", "已完成" if building.complete else "施工中", "队列 %d" % building.production_queue.size()]
	if building.rally_cell.x >= 0 and building.rally_cell.y >= 0:
		parts.append("集结点 %d,%d" % [building.rally_cell.x, building.rally_cell.y])
	return " · ".join(parts)


func _target_detail_text(target_id: int) -> String:
	if target_id <= 0 or simulation == null or simulation.world == null:
		return ""
	var target := _view_entity(target_id)
	if target == null:
		return ""
	if _is_entity_currently_visible(target_id):
		return "目标 %s %d/%d" % [_entity_name(target), target.hp, target.max_hp]
	if _is_entity_remembered(target_id):
		return "目标 %s（最后已知）" % _entity_name(target)
	return "目标不可见"


func _view_entity(entity_id: int) -> WarfireEntityState:
	if simulation == null or simulation.world == null:
		return null
	if team_observation != null:
		return team_observation.get_view_entity(entity_id, simulation.world)
	return simulation.world.get_entity(entity_id)


func _is_entity_currently_visible(entity_id: int) -> bool:
	return team_observation != null and team_observation.is_entity_visible(entity_id)


func _is_entity_remembered(entity_id: int) -> bool:
	return team_observation != null and team_observation.has_remembered_entity(entity_id)


func _order_text(order: Dictionary) -> String:
	match str(order.get("type", "")):
		"":
			return "待命"
		"MOVE":
			return "移动"
		"ATTACK":
			return "攻击"
		"ATTACK_MOVE":
			return "攻击移动"
		"GATHER":
			return "采集"
		"BUILD":
			return "建造"
		"REPAIR":
			return "维修"
		"STOP":
			return "停止"
	return str(order.get("type", "待命"))

func _rebuild_actions() -> void:
	if action_bar == null:
		return
	var previous_scroll := action_scroll.scroll_horizontal if action_scroll != null else 0
	for child in action_bar.get_children():
		action_bar.remove_child(child)
		child.queue_free()
	_add_action("框选", "box_select", null, true)
	_add_action("攻击移动", "attack_move", null, _selected_has_combat_units())
	_add_action("停止", "stop", null, _selected_has_usable_units())
	_add_action("全选军队", "select_army", null, true)
	_add_action("空闲农民", "select_idle_workers", null, true)
	_add_action("空闲部队", "select_idle_army", null, true)
	_add_action("取消", "cancel", null, not input_modes.is_default())
	if input_modes.mode == WarfireInputModeController.Mode.BUILD_PLACEMENT:
		_add_action("确认建造", "confirm_build", null, pending_build_valid)
	if _selected_has_workers():
		_add_action("维修", "repair", null, true)
	var building := _single_selected_building()
	if building != null:
		var definition: Dictionary = registry.buildings.get(building.definition_id, {})
		if bool(definition.get("rally_point_allowed", false)):
			_add_action("集结点", "rally", null, true)
		if not building.production_queue.is_empty():
			_add_action("取消生产", "cancel_production", null, true)
	_add_action("选择农民", "select_workers", null, true)
	_refresh_context_action_button()
	if action_scroll != null:
		action_scroll.set_deferred("scroll_horizontal", previous_scroll)
	_queue_action_scroll_refresh()

func _queue_action_scroll_refresh() -> void:
	if action_more_button != null:
		call_deferred("_refresh_action_scroll_affordance")


func _refresh_action_scroll_affordance() -> void:
	if action_scroll == null or action_bar == null or action_more_button == null:
		return
	var overflow := action_bar.get_combined_minimum_size().x > action_scroll.size.x + 1.0
	action_more_button.visible = overflow
	action_more_button.disabled = not overflow


func _advance_action_scroll() -> void:
	if action_scroll == null:
		return
	var scroll_bar := action_scroll.get_h_scroll_bar()
	var max_scroll := maxi(0, int(scroll_bar.max_value - scroll_bar.page))
	if max_scroll <= 0:
		return
	var step := maxi(120, int(scroll_bar.page * 0.72))
	if action_scroll.scroll_horizontal >= max_scroll - 1:
		action_scroll.scroll_horizontal = 0
	else:
		action_scroll.scroll_horizontal = mini(max_scroll, action_scroll.scroll_horizontal + step)


func _add_action(label: String, action: String, data: Variant, enabled: bool) -> void:
	var button := _text_button(label)
	button.custom_minimum_size = Vector2(104, 58)
	button.add_theme_font_size_override("font_size", 15)
	button.disabled = not enabled
	button.pressed.connect(func() -> void: _handle_action(action, data))
	action_bar.add_child(button)


func _handle_action(action: String, data: Variant) -> void:
	if action != "confirm_build":
		input_modes.cancel()
		_clear_build_preview()
	if action in ["box_select", "attack_move", "cancel", "repair", "rally", "select_army", "select_workers", "select_idle_workers", "select_idle_army"]:
		AudioManager.play_event("audio.ui.click", self)
	match action:
		"box_select":
			input_modes.set_box_select()
			_set_status("框选模式：拖动选择己方部队", UiTokens.COLOR_STATE_INFO)
		"attack_move":
			input_modes.set_attack_move()
			_set_status("攻击移动：点击目标地点", UiTokens.COLOR_STATE_WARNING)
		"stop":
			_stop_selected()
		"select_army":
			_select_all_army()
		"select_workers":
			_select_all_workers()
		"select_idle_workers":
			_select_idle_workers()
		"select_idle_army":
			_select_idle_army()
		"cancel":
			_set_status("已取消当前模式", UiTokens.COLOR_TEXT_MUTED)
		"build":
			input_modes.set_build_placement(String(data))
			_set_status("建造模式：点击地面放置" + _definition_name(String(data)), UiTokens.COLOR_STATE_SUCCESS)
		"confirm_build":
			_confirm_build()
		"repair":
			input_modes.set_repair()
			_set_status("维修模式：点击受损己方建筑", UiTokens.COLOR_STATE_INFO)
		"rally":
			input_modes.set_rally()
			_set_status("集结点模式：点击目标地点", UiTokens.COLOR_STATE_WARNING)
		"train":
			_train_unit(String(data))
		"cancel_production":
			_cancel_production()
		"research":
			_research(String(data))
	_rebuild_actions()
	_refresh_selection_text_only()


func _refresh_context_action_button() -> void:
	if action_context_button == null:
		return
	var icon_id := UiTokens.ICON_UI_MORE
	var label_text := "快捷指令"
	var tooltip := "打开快捷操作卡片"
	var building := _single_selected_building()
	if _selected_has_workers():
		icon_id = UiTokens.ICON_COMMAND_BUILD
		label_text = "建造"
		tooltip = "打开建筑卡片面板"
	elif building != null and _building_drawer_has_actions(building):
		var definition: Dictionary = registry.buildings.get(building.definition_id, {})
		var has_production := _building_has_production(definition)
		var has_research := building.has_tag("tag.technology_research") or building.has_tag("tag.age_research")
		if has_production and has_research:
			icon_id = UiTokens.ICON_COMMAND_TRAIN
			label_text = "生产/科技"
		elif has_production:
			icon_id = UiTokens.ICON_COMMAND_TRAIN
			label_text = "生产"
		elif has_research:
			icon_id = UiTokens.ICON_COMMAND_RESEARCH
			label_text = "科技/时代"
		else:
			icon_id = UiTokens.ICON_COMMAND_BUILD
			label_text = "建筑操作"
		tooltip = "打开建筑操作卡片"
	elif _selected_has_combat_units():
		icon_id = UiTokens.ICON_COMMAND_FORMATION
		label_text = "更多指令"
		tooltip = "打开部队指令卡片"
	_swap_button_icon(action_context_button, icon_id, 20.0)
	UiComponents.set_button_label_text(action_context_button, label_text)
	action_context_button.tooltip_text = tooltip
	action_context_button.visible = true


func _on_context_action_pressed() -> void:
	AudioManager.play_event("audio.ui.click", self)
	if action_drawer == null:
		return
	var payload := _build_context_drawer_payload()
	action_drawer.open_drawer(str(payload.get("title", "指挥面板")), str(payload.get("subtitle", "")), payload.get("items", []))


func _on_action_drawer_item_selected(item: Dictionary) -> void:
	var action := str(item.get("action", ""))
	var data: Variant = item.get("data", null)
	if action == "control_group":
		AudioManager.play_event("audio.ui.click", self)
		_handle_control_group(int(data))
		return
	if action == "focus_home":
		AudioManager.play_event("audio.ui.click", self)
		_focus_home()
		_set_status("镜头已回到主基地", UiTokens.COLOR_STATE_INFO)
		return
	if action == "attack_hint":
		AudioManager.play_event("audio.ui.click", self)
		_set_status("点击敌方单位发起攻击；保持当前选择即可操作", UiTokens.COLOR_STATE_INFO)
		return
	_handle_action(action, data)


func _build_context_drawer_payload() -> Dictionary:
	if _selected_has_workers():
		return {
			"title": "建造",
			"subtitle": "选择建筑卡片进入放置模式；关闭面板不会清空当前选择。",
			"items": _build_worker_drawer_items(),
		}
	var building := _single_selected_building()
	if building != null and _building_drawer_has_actions(building):
		return {
			"title": _definition_name(building.definition_id),
			"subtitle": _building_drawer_subtitle(building),
			"items": _build_building_drawer_items(building),
		}
	if _selected_has_combat_units():
		return {
			"title": "部队指令",
			"subtitle": "常用战斗命令与编队分组；关闭面板保留当前部队选择。",
			"items": _build_combat_drawer_items(),
		}
	return {
		"title": "快捷指令",
		"subtitle": "当前没有可指挥单位，可快速选择单位或切换操作模式。",
		"items": _build_shortcut_drawer_items(),
	}


func _building_drawer_has_actions(building: WarfireEntityState) -> bool:
	if building == null:
		return false
	var definition: Dictionary = registry.buildings.get(building.definition_id, {})
	return _building_has_production(definition) or building.has_tag("tag.technology_research") or building.has_tag("tag.age_research") or bool(definition.get("rally_point_allowed", false)) or not building.production_queue.is_empty()


func _building_has_production(definition: Dictionary) -> bool:
	var profile_id := str(definition.get("production_profile_id", ""))
	if profile_id.is_empty():
		return false
	var profile: Dictionary = registry.production_profiles.get(profile_id, {})
	return not (profile.get("entries", []) as Array).is_empty()


func _build_worker_drawer_items() -> Array:
	var items: Array = []
	var player := simulation.world.get_player(local_player_id)
	if player == null:
		return items
	for building_id in registry.get_unlocked_building_ids_for_age(player.age_id):
		var definition: Dictionary = registry.buildings.get(building_id, {})
		if definition.is_empty() or "tag.main_base" in definition.get("tags", []):
			continue
		var cost: Dictionary = definition.get("cost", {})
		var unlocked := _is_building_unlocked(building_id)
		var affordable := _can_afford_player(local_player_id, cost)
		var reason := ""
		if not unlocked:
			reason = "当前时代未解锁"
		elif not affordable:
			reason = "资源不足"
		var unlock_age_id := _unlocking_age_id(building_id)
		if unlock_age_id.is_empty():
			unlock_age_id = player.age_id
		items.append({
			"section": "建筑",
			"icon": _building_icon_id(definition),
			"title": _definition_name(building_id),
			"meta": _cost_text(cost),
			"detail": "时代：%s · %s" % [_definition_name(unlock_age_id), _building_role_text(definition)],
			"reason": reason,
			"enabled": unlocked and affordable,
			"action": "build",
			"data": building_id,
		})
	items.append({
		"section": "操作",
		"icon": UiTokens.ICON_COMMAND_REPAIR,
		"title": "维修",
		"meta": "",
		"detail": "维修受损的己方建筑，保留当前农民选择",
		"reason": "",
		"enabled": true,
		"action": "repair",
		"data": null,
	})
	return items


func _build_building_drawer_items(building: WarfireEntityState) -> Array:
	var items: Array = []
	if building == null:
		return items
	var player := simulation.world.get_player(local_player_id)
	if player == null:
		return items
	var definition: Dictionary = registry.buildings.get(building.definition_id, {})
	var research_active := not player.research.is_empty()
	if _building_has_production(definition):
		var profile: Dictionary = registry.production_profiles.get(str(definition.get("production_profile_id", "")), {})
		for entry in profile.get("entries", []):
			if not entry is Dictionary:
				continue
			var unit_id := str((entry as Dictionary).get("unit_id", ""))
			var unit_definition: Dictionary = registry.units.get(unit_id, {})
			if unit_definition.is_empty():
				continue
			var cost: Dictionary = unit_definition.get("cost", {})
			var unlocked := _is_unit_unlocked(unit_id)
			var affordable := _can_afford_player(local_player_id, cost)
			var reason := ""
			if not building.complete:
				reason = "建筑尚未完成"
			elif not unlocked:
				reason = "尚未解锁"
			elif not affordable:
				reason = "资源不足"
			items.append({
				"section": "生产",
				"icon": _unit_icon_id(unit_definition),
				"title": _definition_name(unit_id),
				"meta": _cost_text(cost),
				"detail": "角色：%s" % _unit_role_text(unit_definition),
				"reason": reason,
				"enabled": reason.is_empty(),
				"action": "train",
				"data": unit_id,
			})
	if not building.production_queue.is_empty():
		items.append({
			"section": "队列",
			"icon": UiTokens.ICON_UI_CLOSE,
			"title": "取消队首生产",
			"meta": "队列 %d" % building.production_queue.size(),
			"detail": "返还队首单位生产成本",
			"reason": "",
			"enabled": true,
			"action": "cancel_production",
			"data": null,
		})
	if building.has_tag("tag.technology_research"):
		for technology_id in registry.get_technology_ids_for_civilization_age(player.civilization_id, player.age_id):
			var technology: Dictionary = registry.technologies.get(technology_id, {})
			if technology.is_empty() or player.completed_technology_ids.has(technology_id):
				continue
			var missing := _missing_technology_prerequisites(technology_id, player)
			var reason := ""
			if research_active:
				reason = "已有研究或升级进行中"
			elif not missing.is_empty():
				reason = "前置：" + "、".join(missing)
			elif not _can_afford_player(local_player_id, technology.get("cost", {})):
				reason = "资源不足"
			var technology_detail := registry.get_localization(str(technology.get("description_key", "")), "")
			if technology_detail.is_empty():
				technology_detail = "研究后可解锁对应文明能力"
			items.append({
				"section": "科技",
				"icon": UiTokens.ICON_COMMAND_RESEARCH,
				"title": _definition_name(technology_id),
				"meta": _cost_text(technology.get("cost", {})),
				"detail": technology_detail,
				"reason": reason,
				"enabled": reason.is_empty(),
				"action": "research",
				"data": technology_id,
			})
	if building.has_tag("tag.age_research"):
		var next_age := registry.get_next_age_for_civilization(player.civilization_id, player.age_id)
		if not next_age.is_empty():
			var next_age_id := str(next_age.get("id", ""))
			var missing := _missing_age_requirements(next_age_id, player)
			var reason := ""
			if research_active:
				reason = "已有研究或升级进行中"
			elif not missing.is_empty():
				reason = "前置：" + "、".join(missing)
			elif not _can_afford_player(local_player_id, next_age.get("upgrade_cost", {})):
				reason = "资源不足"
			items.append({
				"section": "时代",
				"icon": UiTokens.ICON_STATUS_AGE,
				"title": "升级%s" % _definition_name(next_age_id),
				"meta": _cost_text(next_age.get("upgrade_cost", {})),
				"detail": "解锁下一时代及对应科技、建筑与单位",
				"reason": reason,
				"enabled": reason.is_empty(),
				"action": "research",
				"data": next_age_id,
			})
	if bool(definition.get("rally_point_allowed", false)):
		items.append({
			"section": "建筑",
			"icon": UiTokens.ICON_COMMAND_MOVE,
			"title": "设置集结点",
			"meta": "",
			"detail": "选择地面位置作为新单位的默认集结点",
			"reason": "",
			"enabled": true,
			"action": "rally",
			"data": null,
		})
	return items


func _build_combat_drawer_items() -> Array:
	var items: Array = [
		{
			"section": "常用指令",
			"icon": UiTokens.ICON_COMMAND_ATTACK,
			"title": "攻击目标",
			"meta": "",
			"detail": "关闭面板后直接点击敌方单位发起攻击",
			"reason": "",
			"enabled": true,
			"action": "attack_hint",
			"data": null,
		},
		{
			"section": "常用指令",
			"icon": UiTokens.ICON_COMMAND_ATTACK_MOVE,
			"title": "攻击移动",
			"meta": "",
			"detail": "向目标地点推进并自动交战",
			"reason": "" if _selected_has_combat_units() else "当前未选择战斗部队",
			"enabled": _selected_has_combat_units(),
			"action": "attack_move",
			"data": null,
		},
		{
			"section": "常用指令",
			"icon": UiTokens.ICON_COMMAND_STOP,
			"title": "停止",
			"meta": "",
			"detail": "停止当前移动或攻击指令",
			"reason": "" if _selected_has_usable_units() else "当前未选择可用单位",
			"enabled": _selected_has_usable_units(),
			"action": "stop",
			"data": null,
		},
		{
			"section": "常用指令",
			"icon": UiTokens.ICON_COMMAND_ATTACK,
			"title": "全选军队",
			"meta": "",
			"detail": "选中所有己方战斗单位",
			"reason": "",
			"enabled": true,
			"action": "select_army",
			"data": null,
		},
	]
	for group_index in [1, 2, 3, 4]:
		var group_members: Array = control_groups.get(group_index, [])
		items.append({
			"section": "编队",
			"icon": UiTokens.ICON_COMMAND_FORMATION,
			"title": "编队 %d" % group_index,
			"meta": "成员 %d" % group_members.size(),
			"detail": "保存当前部队或召回已存编队",
			"reason": "",
			"enabled": true,
			"action": "control_group",
			"data": group_index,
		})
	items.append_array(_build_shortcut_drawer_items("快捷"))
	return items


func _build_shortcut_drawer_items(section: String = "快捷操作") -> Array:
	return [
		{
			"section": section,
			"icon": UiTokens.ICON_COMMAND_GATHER,
			"title": "空闲农民",
			"meta": "",
			"detail": "选择当前空闲的己方农民",
			"reason": "",
			"enabled": true,
			"action": "select_idle_workers",
			"data": null,
		},
		{
			"section": section,
			"icon": UiTokens.ICON_COMMAND_FORMATION,
			"title": "空闲部队",
			"meta": "",
			"detail": "选择当前空闲的己方战斗单位",
			"reason": "",
			"enabled": true,
			"action": "select_idle_army",
			"data": null,
		},
		{
			"section": section,
			"icon": UiTokens.ICON_COMMAND_GATHER,
			"title": "选择农民",
			"meta": "",
			"detail": "选中所有己方农民",
			"reason": "",
			"enabled": true,
			"action": "select_workers",
			"data": null,
		},
		{
			"section": section,
			"icon": UiTokens.ICON_UI_BACK,
			"title": "回到基地",
			"meta": "",
			"detail": "将镜头移回己方主基地",
			"reason": "",
			"enabled": true,
			"action": "focus_home",
			"data": null,
		},
		{
			"section": section,
			"icon": UiTokens.ICON_UI_CLOSE,
			"title": "取消当前模式",
			"meta": "",
			"detail": "退出框选、建造、维修或集结点模式",
			"reason": "" if not input_modes.is_default() else "当前没有待取消的模式",
			"enabled": not input_modes.is_default(),
			"action": "cancel",
			"data": null,
		},
	]


func _building_drawer_subtitle(building: WarfireEntityState) -> String:
	var player := simulation.world.get_player(local_player_id)
	var parts: Array[String] = [_definition_name(building.definition_id)]
	parts.append("队列 %d" % building.production_queue.size())
	if not building.production_queue.is_empty():
		var first: Dictionary = building.production_queue[0]
		parts.append("队首 %s 剩余 %d Tick" % [_definition_name(str(first.get("unit_id", ""))), int(first.get("remaining_ticks", 0))])
	if player != null and not player.research.is_empty():
		parts.append(_research_progress_text(player))
	var subtitle := " · ".join(parts)
	subtitle += " · 关闭面板保留当前建筑选择"
	return subtitle


func _missing_technology_prerequisites(technology_id: String, player: WarfirePlayerState) -> Array[String]:
	var missing: Array[String] = []
	var technology: Dictionary = registry.technologies.get(technology_id, {})
	for prerequisite_id in technology.get("prerequisite_ids", []):
		var prerequisite := str(prerequisite_id)
		if not player.completed_technology_ids.has(prerequisite):
			missing.append(_definition_name(prerequisite))
	return missing


func _missing_age_requirements(next_age_id: String, player: WarfirePlayerState) -> Array[String]:
	var missing: Array[String] = []
	for technology_id in registry.get_required_technology_ids_for_civilization_age(player.civilization_id, next_age_id):
		if not player.completed_technology_ids.has(technology_id):
			var label := _definition_name(technology_id)
			if not label in missing:
				missing.append(label)
	for building_id in registry.get_required_building_ids_for_civilization_age(player.civilization_id, next_age_id):
		if not _has_complete_building(building_id):
			var label := _definition_name(building_id)
			if not label in missing:
				missing.append(label)
	return missing


func _research_progress_text(player: WarfirePlayerState) -> String:
	if player == null or player.research.is_empty():
		return ""
	var research_id := str(player.research.get("id", ""))
	var remaining := int(player.research.get("remaining_ticks", 0))
	var total := 0
	var age_definition: Dictionary = registry.ages.get(research_id, {})
	if not age_definition.is_empty():
		total = int(age_definition.get("upgrade_time_ticks", 0))
	else:
		var technology: Dictionary = registry.technologies.get(research_id, {})
		total = int(technology.get("research_time_ticks", 0))
	var percent := 0
	if total > 0:
		percent = clampi(int(round(100.0 * float(total - remaining) / float(total))), 0, 100)
	return "当前研究 %s %d%% · 剩余 %d Tick" % [_definition_name(research_id), percent, remaining]


func _unlocking_age_id(building_id: String) -> String:
	var age_ids: Array = registry.ages.keys()
	age_ids.sort()
	for age_id_value in age_ids:
		var age_id := str(age_id_value)
		var age: Dictionary = registry.ages.get(age_id, {})
		if building_id in age.get("unlock_building_ids", []):
			return age_id
	return ""


func _building_icon_id(definition: Dictionary) -> String:
	var tags: Array = definition.get("tags", [])
	if "tag.main_base" in tags:
		return UiTokens.ICON_STATUS_AGE
	if "tag.production" in tags:
		return UiTokens.ICON_COMMAND_TRAIN
	if "tag.technology_research" in tags:
		return UiTokens.ICON_COMMAND_RESEARCH
	if "tag.age_research" in tags:
		return UiTokens.ICON_STATUS_AGE
	if "tag.defense" in tags:
		return UiTokens.ICON_UI_HEALTH
	return UiTokens.ICON_COMMAND_BUILD


func _building_role_text(definition: Dictionary) -> String:
	var tags: Array = definition.get("tags", [])
	if "tag.main_base" in tags:
		return "核心"
	if "tag.population" in tags:
		return "人口"
	if "tag.defense" in tags:
		return "防御"
	if "tag.military" in tags:
		return "军事"
	if "tag.technology_research" in tags or "tag.age_research" in tags:
		return "科技"
	if "tag.economy" in tags:
		return "经济"
	return "建筑"


func _unit_icon_id(definition: Dictionary) -> String:
	var tags: Array = definition.get("tags", [])
	if "tag.worker" in tags:
		return UiTokens.ICON_COMMAND_GATHER
	if "tag.cavalry" in tags or "tag.siege" in tags:
		return UiTokens.ICON_COMMAND_FORMATION
	return UiTokens.ICON_COMMAND_ATTACK


func _clear_build_preview() -> void:
	pending_build_cell = Vector2i(-1, -1)
	pending_build_valid = false
	if battlefield != null:
		battlefield.clear_build_preview()


func _select_all_army() -> void:
	var ids: Array[int] = []
	for entity_id in simulation.world.entity_ids_sorted(WarfireEntityState.Kind.UNIT):
		var entity := simulation.world.get_entity(entity_id)
		if _is_own_entity(entity) and not entity.has_tag("tag.worker"):
			ids.append(entity_id)
	_set_selection(ids)


func _select_all_workers() -> void:
	var ids: Array[int] = []
	for entity_id in simulation.world.entity_ids_sorted(WarfireEntityState.Kind.UNIT):
		var entity := simulation.world.get_entity(entity_id)
		if _is_own_entity(entity) and entity.has_tag("tag.worker"):
			ids.append(entity_id)
	_set_selection(ids)


func _unit_is_idle(entity: WarfireEntityState) -> bool:
	if entity == null or entity.kind != WarfireEntityState.Kind.UNIT:
		return false
	if entity.target_entity_id != 0:
		return false
	var order_type := str(entity.order.get("type", ""))
	return order_type.is_empty() or order_type in ["IDLE", "STOP"]


func _select_idle_workers() -> void:
	var ids: Array[int] = []
	for entity_id in simulation.world.entity_ids_sorted(WarfireEntityState.Kind.UNIT):
		var entity := simulation.world.get_entity(entity_id)
		if _is_own_entity(entity) and entity.has_tag("tag.worker") and _unit_is_idle(entity):
			ids.append(entity_id)
	if ids.is_empty():
		_set_status("没有空闲农民", UiTokens.COLOR_TEXT_SECONDARY)
		return
	_set_selection(ids)


func _select_idle_army() -> void:
	var ids: Array[int] = []
	for entity_id in simulation.world.entity_ids_sorted(WarfireEntityState.Kind.UNIT):
		var entity := simulation.world.get_entity(entity_id)
		if _is_own_entity(entity) and not entity.has_tag("tag.worker") and _unit_is_idle(entity):
			ids.append(entity_id)
	if ids.is_empty():
		_set_status("没有空闲部队", UiTokens.COLOR_TEXT_SECONDARY)
		return
	_set_selection(ids)

func _focus_home() -> void:
	for entity_id in simulation.world.entity_ids_sorted(WarfireEntityState.Kind.BUILDING):
		var building := simulation.world.get_entity(entity_id)
		if _is_own_entity(building) and building.has_tag("tag.main_base"):
			battlefield.focus_cell(building.cell)
			return


func _collect_new_events() -> void:
	var events := simulation.world.event_log
	if events.size() <= _last_event_index:
		return
	for index in range(_last_event_index, events.size()):
		var event: Dictionary = events[index]
		var event_type := String(event.get("type", ""))
		var event_player_id := int(event.get("player_id", -1))
		if event_type == "COMMAND_REJECTED":
			if event_player_id == local_player_id:
				_set_status("命令失败：" + _reason_text(String(event.get("reason", ""))), UiTokens.COLOR_STATE_DANGER)
				AudioManager.play_event("audio.command.rejected", self)
		elif event_type == "BUILDING_COMPLETED" and event_player_id == local_player_id:
			_set_status("建筑完成：" + _definition_name(String(event.get("definition_id", ""))), UiTokens.COLOR_STATE_SUCCESS)
			AudioManager.play_event("audio.building.completed", self)
			var completed_building := simulation.world.get_entity(int(event.get("entity_id", 0)))
			if completed_building != null and battlefield != null:
				battlefield.add_world_pulse(completed_building.cell, "building_completed", local_team_id)
		elif event_type == "UNIT_TRAINED" and event_player_id == local_player_id:
			_set_status("训练完成：" + _definition_name(String(event.get("unit_id", ""))), UiTokens.COLOR_STATE_SUCCESS)
			AudioManager.play_event("audio.unit.produced", self)
		elif event_type == "AGE_RESEARCHED" and event_player_id == local_player_id:
			_set_status("时代升级完成", UiTokens.COLOR_BRASS_BRIGHT)
			AudioManager.play_event("audio.age.advanced", self)
			var age_base := _qa_main_base(local_player_id)
			if age_base != null and battlefield != null:
				battlefield.add_world_pulse(age_base.cell, "age_researched", local_team_id)
		elif event_type == "TECH_RESEARCHED" and event_player_id == local_player_id:
			_set_status("科技研究完成：" + _definition_name(String(event.get("technology_id", ""))), UiTokens.COLOR_BRASS_BRIGHT)
			AudioManager.play_event("audio.research.completed", self)
			var tech_base := _qa_main_base(local_player_id)
			if tech_base != null and battlefield != null:
				battlefield.add_world_pulse(tech_base.cell, "tech_researched", local_team_id)
		elif event_type == "ENTITY_DIED":
			var dead_definition_id := String(event.get("definition_id", ""))
			AudioManager.play_event("audio.building.destroyed" if registry.buildings.has(dead_definition_id) else "audio.unit.died", self)
			var dead_entity_id := int(event.get("entity_id", 0))
			var death_cell := Vector2i(-1, -1)
			if _pending_death_cells.has(dead_entity_id):
				death_cell = _pending_death_cells[dead_entity_id]
				_pending_death_cells.erase(dead_entity_id)
			if death_cell.x >= 0 and battlefield != null:
				if registry.units.has(dead_definition_id):
					battlefield.add_unit_death_effect(death_cell, dead_definition_id, int(event.get("owner_id", 1)))
				elif registry.buildings.has(dead_definition_id):
					battlefield.add_world_pulse(death_cell, "building_destroyed", int(event.get("owner_id", 1)))
			if int(event.get("owner_id", -1)) == local_player_id:
				_refresh_control_group_buttons()
				_set_status("我方单位或建筑被摧毁", UiTokens.COLOR_STATE_DANGER)
		elif event_type == "DAMAGE_DEALT":
			var from_value: Array = event.get("attacker_cell", [])
			var to_value: Array = event.get("target_cell", [])
			var attacker_id := int(event.get("attacker_id", 0))
			var attacker := simulation.world.get_entity(attacker_id)
			var target_kind := _damage_target_kind(event)
			if int(event.get("target_owner_id", -1)) == local_player_id and to_value.size() == 2 and minimap != null:
				if minimap.has_method("set_alert_cells"):
					minimap.call("set_alert_cells", [Vector2i(int(to_value[0]), int(to_value[1]))])
					_minimap_alert_until_tick = simulation.world.tick + 40
			if from_value.size() == 2 and to_value.size() == 2:
				var team_id := attacker.team_id if attacker != null else 1
				battlefield.add_attack_effect(
					Vector2i(int(from_value[0]), int(from_value[1])),
					Vector2i(int(to_value[0]), int(to_value[1])),
					team_id,
					attacker.definition_id if attacker != null else "",
					_attacker_is_ranged(attacker)
				)
			var damage_target_id := int(event.get("target_id", 0))
			if target_kind == WarfireEntityState.Kind.UNIT and damage_target_id > 0 and battlefield != null:
				battlefield.note_unit_hit(damage_target_id)
			if int(event.get("target_hp", 1)) <= 0 and to_value.size() == 2:
				_pending_death_cells[damage_target_id] = Vector2i(int(to_value[0]), int(to_value[1]))
			if int(event.get("target_owner_id", -1)) == local_player_id:
				AudioManager.play_event("audio.building.damaged" if target_kind == WarfireEntityState.Kind.BUILDING else "audio.unit.hit", self)
			elif attacker != null and attacker.owner_id == local_player_id:
				AudioManager.play_event("audio.unit.attack", self)
			if int(event.get("target_owner_id", -1)) == local_player_id and simulation.world.tick - _last_attack_notice_tick >= 20:
				_last_attack_notice_tick = simulation.world.tick
				if str(event.get("target_definition_id", "")) == "building.core.main_base":
					_set_status("主基地遭到攻击！", UiTokens.COLOR_STATE_DANGER)
				elif target_kind == WarfireEntityState.Kind.BUILDING:
					_set_status("我方建筑遭到攻击！", UiTokens.COLOR_STATE_DANGER)
				else:
					_set_status("我方部队正在交战", UiTokens.COLOR_STATE_WARNING)
		elif event_type == "MATCH_END":
			_set_status("对局结束", UiTokens.COLOR_BRASS_BRIGHT)
	_last_event_index = events.size()


func _damage_target_kind(event: Dictionary) -> int:
	var explicit_kind := int(event.get("target_kind", -1))
	if explicit_kind >= 0:
		return explicit_kind
	if registry != null:
		var target_definition_id := str(event.get("target_definition_id", ""))
		if registry.units.has(target_definition_id):
			return WarfireEntityState.Kind.UNIT
		if registry.buildings.has(target_definition_id):
			return WarfireEntityState.Kind.BUILDING
	return -1


func _attacker_is_ranged(attacker: WarfireEntityState) -> bool:
	if attacker == null or registry == null:
		return false
	if attacker.has_tag("tag.ranged"):
		return true
	var definition: Dictionary = {}
	if registry.units.has(attacker.definition_id):
		definition = registry.units.get(attacker.definition_id, {})
	elif registry.buildings.has(attacker.definition_id):
		definition = registry.buildings.get(attacker.definition_id, {})
	var attack_profile_id := str(definition.get("attack_profile_id", ""))
	var attack_profile: Dictionary = registry.attack_profiles.get(attack_profile_id, {})
	return int(attack_profile.get("range_cells", 0)) > 1


func _show_match_end() -> void:
	_match_end_shown = true
	if not _runtime_match_end_reported and simulation != null and simulation.world != null:
		_runtime_match_end_reported = true
		var reason := str(simulation.world.match_end_reason)
		if reason.is_empty():
			reason = "MATCH_ENDED"
		RuntimeBridge.report_runtime_event("MATCH_ENDED", _runtime_match_id, reason, simulation.world.tick, {
			"winnerTeamId": simulation.world.winner_team_id,
			"localTeamId": local_team_id,
			"mapId": str(simulation.world.map_id),
		})
	game_paused = false
	if pause_overlay != null:
		pause_overlay.visible = false
	if pause_button != null:
		pause_button.disabled = true
	if not is_network_mode and simulation != null and simulation.replay_recorder != null:
		var replay_file := FileAccess.open("user://local_match_replay.json", FileAccess.WRITE)
		if replay_file != null:
			replay_file.store_string(JSON.stringify(simulation.replay_recorder.to_dict(), "", true))
			replay_file.close()
	match_overlay.visible = true
	UiEffects.fade_in(match_overlay, 0.18, 0.0)
	if simulation.world.winner_team_id < 0:
		match_result_label.text = "平局"
		match_result_label.add_theme_color_override("font_color", UiTokens.COLOR_TEXT_PRIMARY)
	elif simulation.world.winner_team_id == local_team_id:
		match_result_label.text = "胜利"
		match_result_label.add_theme_color_override("font_color", UiTokens.COLOR_BRASS_BRIGHT)
	else:
		match_result_label.text = "战败"
		match_result_label.add_theme_color_override("font_color", UiTokens.COLOR_STATE_DANGER)
	var result_event := "audio.match.draw"
	if simulation.world.winner_team_id >= 0:
		result_event = "audio.match.victory" if simulation.world.winner_team_id == local_team_id else "audio.match.defeat"
	AudioManager.play_event(result_event, self, {"bypass_cooldown": true})
	if simulation.world.match_end_reason == "TIME_LIMIT":
		match_summary_label.text = "比赛时限到达，按主基地与军事单位价值判定"
		if simulation.world.winner_team_id < 0:
			match_summary_label.text = "比赛时限到达，双方指标相同"
		var metrics := _last_time_limit_metrics()
		if not metrics.is_empty():
			var teams: Dictionary = metrics.get("teams", {})
			var team_one: Dictionary = teams.get(1, {})
			var team_two: Dictionary = teams.get(2, {})
			match_summary_label.text += "\n主基地 %d:%d  ·  生命 %d%%:%d%%\n军力 %d:%d" % [
				int(team_one.get("surviving_main_bases", 0)),
				int(team_two.get("surviving_main_bases", 0)),
				int(team_one.get("base_hp_ratio_bp", 0)) / 100,
				int(team_two.get("base_hp_ratio_bp", 0)) / 100,
				int(team_one.get("military_value", 0)),
				int(team_two.get("military_value", 0)),
			]
	elif simulation.world.winner_team_id == local_team_id:
		match_summary_label.text = "所有敌方主基地已被摧毁"
	else:
		match_summary_label.text = "我方主基地已被摧毁"
	var seconds := float(simulation.world.tick) / TICKS_PER_SECOND
	match_summary_label.text += "\n作战时长  %02d:%02d" % [int(seconds / 60.0), int(seconds) % 60]
	if match_replay_button != null:
		match_replay_button.disabled = is_network_mode or not FileAccess.file_exists("user://local_match_replay.json")
	if match_restart_button != null:
		match_restart_button.visible = not is_network_mode
		match_restart_button.disabled = is_network_mode
	if is_network_mode and not simulation.world.match_end_reason.is_empty() and simulation.world.match_end_reason != "TIME_LIMIT":
		match_summary_label.text += "\n结束原因：" + _match_end_reason_text(simulation.world.match_end_reason)


func _match_end_reason_text(reason: String) -> String:
	match reason:
		"BASE_DESTROYED":
			return "所有敌方主基地已被摧毁" if simulation.world.winner_team_id == local_team_id else "我方全部主基地已被摧毁"
		"TIME_LIMIT":
			return "比赛时限到达"
		"QA_MATCH_END":
			return "测试流程结束"
		_:
			return reason if not reason.is_empty() else "对局结束"


func _toggle_pause() -> void:
	AudioManager.play_event("audio.ui.cancel" if game_paused else "audio.ui.click", self)
	_set_game_paused(not game_paused)


func _set_game_paused(paused: bool) -> void:
	if is_network_mode or not simulation_started or simulation == null or simulation.world.match_phase != "RUNNING":
		return
	game_paused = paused
	_tick_accumulator = 0.0
	if pause_overlay != null:
		pause_overlay.visible = paused
		if paused:
			UiEffects.fade_in(pause_overlay, 0.14, 0.0)
	if pause_button != null:
		pause_button.text = "继续" if paused else "暂停"
	if paused:
		_set_status("战斗已暂停，确认后继续作战", UiTokens.COLOR_TEXT_PRIMARY)
	else:
		_set_status("继续作战", UiTokens.COLOR_STATE_SUCCESS)


func _show_fatal_error(message: String, reason: String = "ENGINE_ERROR") -> void:
	if not _runtime_error_reported:
		_runtime_error_reported = true
		RuntimeBridge.report_runtime_event("ERROR", _runtime_match_id, reason, 0, {
			"code": reason,
			"messageKey": "runtime.%s" % reason,
		})
	var color := ColorRect.new()
	color.color = UiTokens.COLOR_BG_DEEP
	color.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	add_child(color)
	var center := CenterContainer.new()
	center.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	color.add_child(center)
	var panel := _panel("dialog")
	panel.custom_minimum_size = Vector2(840.0, 320.0)
	center.add_child(panel)
	var margin := _margin_container(UiTokens.SPACE_3XL, UiTokens.SPACE_3XL, UiTokens.SPACE_3XL, UiTokens.SPACE_3XL)
	panel.add_child(margin)
	var box := VBoxContainer.new()
	box.alignment = BoxContainer.ALIGNMENT_CENTER
	box.add_theme_constant_override("separation", UiTokens.SPACE_LG)
	margin.add_child(box)
	var label := UiComponents.make_label(message, "danger", 20)
	label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	label.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	box.add_child(label)
	var back_button := UiComponents.make_button("返回大厅", "primary", 18)
	back_button.custom_minimum_size = Vector2(220.0, 56.0)
	back_button.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	back_button.pressed.connect(_exit_game)
	box.add_child(back_button)

func _set_status(text: String, color: Color) -> void:
	if status_label == null:
		return
	status_label.text = text
	status_label.add_theme_color_override("font_color", color)
	if status_toast_panel != null:
		status_toast_panel.visible = not text.is_empty()
		if not text.is_empty():
			UiEffects.fade_in(status_toast_panel, 0.16, 0.72)


func _mode_text() -> String:
	match input_modes.mode:
		WarfireInputModeController.Mode.BOX_SELECT:
			return "  ·  框选中"
		WarfireInputModeController.Mode.BUILD_PLACEMENT:
			return "  ·  建造 " + _definition_name(input_modes.building_definition_id)
		WarfireInputModeController.Mode.ATTACK_MOVE_TARGET:
			return "  ·  选择攻击移动目标"
		WarfireInputModeController.Mode.RALLY_TARGET:
			return "  ·  选择集结点"
		WarfireInputModeController.Mode.REPAIR_TARGET:
			return "  ·  选择维修目标"
	return ""


func _match_format_text() -> String:
	var map_id := str(simulation.world.map_id) if simulation != null and simulation.world != null else ""
	return "4V4" if map_id == "map.warfire_grand_frontier" else "1V1"


func _is_unit_unlocked(unit_id: String) -> bool:
	if simulation == null:
		return false
	var player := simulation.world.get_player(local_player_id)
	return unit_id in registry.get_unlocked_unit_ids_for_age(player.age_id)


func _is_building_unlocked(building_id: String) -> bool:
	if simulation == null:
		return false
	var player := simulation.world.get_player(local_player_id)
	return building_id in registry.get_unlocked_building_ids_for_age(player.age_id)


func _has_complete_building(definition_id: String) -> bool:
	if simulation == null or simulation.world == null:
		return false
	for entity_id in simulation.world.entity_ids_sorted(WarfireEntityState.Kind.BUILDING):
		var building := simulation.world.get_entity(entity_id)
		if building != null and building.owner_id == local_player_id and building.definition_id == definition_id and building.complete:
			return true
	return false


func _can_afford_player(player_id: int, cost: Dictionary) -> bool:
	var player := simulation.world.get_player(player_id)
	if player == null:
		return false
	for resource_id in cost:
		if int(player.resources.get(resource_id, 0)) < int(cost[resource_id]):
			return false
	return true


func _selected_has_combat_units() -> bool:
	for entity_id in selected_ids:
		var entity := simulation.world.get_entity(entity_id)
		if entity != null and entity.kind == WarfireEntityState.Kind.UNIT and _is_own_entity(entity) and not entity.has_tag("tag.worker"):
			return true
	return false


func _entity_name(entity: WarfireEntityState) -> String:
	return _definition_name(entity.definition_id)


func _definition_name(definition_id: String) -> String:
	var definition: Dictionary = registry.units.get(definition_id, {})
	if definition.is_empty():
		definition = registry.buildings.get(definition_id, {})
	if definition.is_empty():
		definition = registry.resources.get(definition_id, {})
	if definition.is_empty():
		definition = registry.technologies.get(definition_id, {})
	if definition.is_empty():
		definition = registry.ages.get(definition_id, {})
	var key := String(definition.get("name_key", ""))
	return registry.get_localization(key, definition_id)


func _unit_role_text(definition: Dictionary) -> String:
	var tags: Array = definition.get("tags", [])
	if "tag.worker" in tags:
		return "经济"
	if "tag.anti_cavalry" in tags:
		return "反骑"
	if "tag.siege" in tags:
		return "攻城"
	if "tag.cavalry" in tags:
		return "机动"
	if "tag.ranged" in tags:
		return "远程"
	if "tag.melee" in tags:
		return "近战"
	return "通用"


func _cost_text(cost: Dictionary) -> String:
	var parts: Array[String] = []
	for resource_id in cost:
		var short_name := "食" if resource_id == "resource.food" else "木" if resource_id == "resource.wood" else "金"
		parts.append("%s%d" % [short_name, int(cost[resource_id])])
	return " ".join(parts)


func _placement_reason_text(reason: String) -> String:
	match reason:
		"BUILDING_OUT_OF_BOUNDS":
			return "超出地图边界，请重新选择位置"
		"BUILDING_TERRAIN_BLOCKED":
			return "地形或静态阻挡不允许建造"
		"BUILDING_CELL_OCCUPIED":
			return "位置已被单位、建筑或资源占用"
		"BUILDING_LOCKED":
			return "该建筑尚未解锁"
		"BUILDING_NOT_BUILDABLE":
			return "该建筑不能通过建造命令放置"
		"UNKNOWN_BUILDING":
			return "建筑定义无效"
		_:
			return "此处无法放置建筑，请重新选择位置"


func _reason_text(reason: String) -> String:
	match reason:
		"NO_OWNED_UNITS", "WORKER_REQUIRED":
			return "需要选择己方农民"
		"INSUFFICIENT_RESOURCES":
			return "资源不足"
		"POPULATION_CAP":
			return "人口已满，请建造住房"
		"PATH_UNREACHABLE":
			return "目标不可达"
		"INVALID_PLACEMENT", "BUILDING_OUT_OF_BOUNDS", "BUILDING_TERRAIN_BLOCKED", "BUILDING_CELL_OCCUPIED", "BUILDING_LOCKED", "BUILDING_NOT_BUILDABLE", "UNKNOWN_BUILDING":
			return _placement_reason_text(reason)
		"QUEUE_FULL":
			return "生产队列已满"
		"BUILDING_NOT_COMPLETE":
			return "建筑尚未完成"
		"RESEARCH_IN_PROGRESS":
			return "当前已有研究或时代升级进行中"
		"RESEARCH_ALREADY_COMPLETED":
			return "该科技已经完成"
		"RESEARCH_WRONG_AGE":
			return "当前时代无法研究该科技"
		"RESEARCH_NOT_IN_TREE":
			return "当前时代无法研究该科技"
		"RESEARCH_WRONG_BUILDING":
			return "该建筑不能执行此研究"
		"RALLY_NOT_SUPPORTED":
			return "该建筑不支持设置集结点"
		"RESEARCH_PREREQUISITE_MISSING":
			return "前置科技尚未完成"
		"AGE_ORDER_INVALID":
			return "必须按时代顺序升级"
		"UNIT_LOCKED":
			return "该单位尚未解锁"
		"UNIT_NOT_TRAINABLE":
			return "该建筑不能训练此单位"
		"TARGET_NOT_ENEMY", "TARGET_NOT_FOUND":
			return "目标无效"
		"TARGET_NOT_VISIBLE":
			return "目标不在当前视野内"
		"UNKNOWN_BUILDING", "UNKNOWN_UNIT", "UNKNOWN_RESEARCH":
			return "内容定义无效"
		_:
			return reason if not reason.is_empty() else "操作无效"


func _format_time(seconds: float) -> String:
	var total := int(seconds)
	return "%02d:%02d" % [int(total / 60), total % 60]


func _hud_label(parent: Container, text: String, color: Color = UiTokens.COLOR_TEXT_PRIMARY, font_size: int = 18) -> Label:
	var label := UiComponents.make_label(text, "body", font_size)
	label.add_theme_color_override("font_color", color)
	parent.add_child(label)
	return label


func _text_button(text: String, variant: String = "secondary", font_size: int = 16) -> Button:
	return UiComponents.make_button(text, variant, font_size)


func _panel(variant: String = "hud") -> PanelContainer:
	return UiComponents.make_plain_panel(variant)


func _margin_container(left: int, top: int, right: int, bottom: int) -> MarginContainer:
	return UiComponents.make_margin(left, top, right, bottom)


func _on_runtime_app_event(event_type: String) -> void:
	print("Warfire runtime app event: %s" % event_type)
	match event_type:
		"APP_PAUSED":
			AudioManager.set_backgrounded(true)
			if not is_network_mode:
				_set_game_paused(true)
		"APP_RESUMED":
			AudioManager.set_backgrounded(false)
			if is_network_mode and network_client != null:
				network_client.check_connection_after_resume()
		"OPEN_REPLAY":
			if not is_network_mode and FileAccess.file_exists("user://local_match_replay.json"):
				get_tree().change_scene_to_file("res://scenes/game/Replay.tscn")
		"MATCH_RESULT_ACK":
			print("Warfire match result acknowledged")


func _exit_game() -> void:
	AudioManager.play_event("audio.ui.cancel", self)
	_return_to_lobby()


func _return_to_lobby() -> int:
	if _returning_to_lobby:
		return OK
	_returning_to_lobby = true
	simulation_started = false
	game_paused = false
	_tick_accumulator = 0.0
	if pause_overlay != null:
		pause_overlay.visible = false
	if pause_button != null:
		pause_button.disabled = true
	_hide_network_status()
	_shutdown_network_client()
	WarfireBattleSessionConfig.clear_user_session()
	_stop_scene_audio()
	get_tree().paused = false
	var error := get_tree().change_scene_to_file(LOBBY_SCENE)
	if error != OK:
		_returning_to_lobby = false
		print("WARFIRE_RETURN_TO_LOBBY_FAILED error=%d" % error)
		_set_status("返回大厅失败，请重试", UiTokens.COLOR_STATE_DANGER)
	return error


func _stop_scene_audio() -> void:
	AudioManager.stop_players(self)
	AudioManager.stop_loop_event("audio.ambient.battle")
	AudioManager.set_backgrounded(false)


func _stop_audio_in_subtree(node: Node) -> void:
	if node is AudioStreamPlayer:
		(node as AudioStreamPlayer).stop()
	elif node is AudioStreamPlayer2D:
		(node as AudioStreamPlayer2D).stop()
	elif node is AudioStreamPlayer3D:
		(node as AudioStreamPlayer3D).stop()
	for child in node.get_children():
		_stop_audio_in_subtree(child)


func _capture_debug_frame() -> void:
	await get_tree().create_timer(3.0).timeout
	await RenderingServer.frame_post_draw
	var image := get_viewport().get_texture().get_image()
	var path := "user://battle_qa.png"
	var error := image.save_png(path)
	print("WARFIRE_QA_CAPTURE path=%s global=%s error=%d size=%s fps=%.1f tick=%d entities=%d" % [
		path,
		ProjectSettings.globalize_path(path),
		error,
		str(image.get_size()),
		Engine.get_frames_per_second(),
		simulation.world.tick,
		simulation.world.entities.size(),
	])


func _qa_capture(path: String, label: String, failures: Array) -> void:
	await RenderingServer.frame_post_draw
	var image := get_viewport().get_texture().get_image()
	var error := image.save_png(path)
	if error != OK:
		failures.append("%s_SCREENSHOT_%d" % [label, error])


func _open_replay_qa() -> void:
	await get_tree().process_frame
	get_tree().change_scene_to_file("res://scenes/game/Replay.tscn")


func _run_local_qa() -> void:
	await get_tree().process_frame
	var failures: Array[String] = []
	var captures := {
		"ready": "user://local_qa_ready.png",
		"pause": "user://local_qa_pause.png",
		"group_prompt": "user://local_qa_group_prompt.png",
		"group_saved": "user://local_qa_group_saved.png",
		"group_recalled": "user://local_qa_group_recalled.png",
		"group_empty": "user://local_qa_group_empty.png",
		"build_invalid": "user://local_qa_build_invalid.png",
		"research_error": "user://local_qa_research_error.png",
		"rally_error": "user://local_qa_rally_error.png",
		"action_overflow": "user://local_qa_action_overflow.png",
		"command_marker": "user://local_qa.png",
	}
	_set_ai_difficulty("easy")
	if ai == null or ai.decision_interval != 60 or ai.min_attack_units != 8:
		failures.append("AI_DIFFICULTY")
	await _qa_capture(captures["ready"], "READY", failures)
	_start_battle()
	if ready_overlay.visible:
		failures.append("READY_OVERLAY")
	var paused_tick := simulation.world.tick
	_set_game_paused(true)
	await get_tree().create_timer(0.5).timeout
	if simulation.world.tick != paused_tick:
		failures.append("PAUSE_TICK")
	if not pause_overlay.visible:
		failures.append("PAUSE_OVERLAY")
	await _qa_capture(captures["pause"], "PAUSE", failures)
	_set_game_paused(false)
	var qa_group_units := _selected_unit_ids(true)
	if qa_group_units.is_empty():
		failures.append("CONTROL_GROUP_SELECTION")
	else:
		control_group_toggle.set_pressed_no_signal(true)
		_toggle_control_group_assignment()
		if "点击数字 1–4" not in status_label.text:
			failures.append("CONTROL_GROUP_PROMPT")
		await _qa_capture(captures["group_prompt"], "GROUP_PROMPT", failures)
		_handle_control_group(1)
		if control_groups.get(1, []) != qa_group_units:
			failures.append("CONTROL_GROUP_SAVE")
		if "已保存" not in status_label.text:
			failures.append("CONTROL_GROUP_SAVED_STATUS")
		await _qa_capture(captures["group_saved"], "GROUP_SAVED", failures)
		_set_selection([])
		_handle_control_group(1)
		if selected_ids != qa_group_units:
			failures.append("CONTROL_GROUP_RECALL")
		if "已召回编队" not in status_label.text:
			failures.append("CONTROL_GROUP_RECALLED_STATUS")
		await _qa_capture(captures["group_recalled"], "GROUP_RECALLED", failures)
		var group_anchor := simulation.world.get_entity(qa_group_units[0])
		if group_anchor == null:
			failures.append("CONTROL_GROUP_EMPTY_SETUP")
		else:
			_set_selection([qa_group_units[0]])
			_handle_action("build", "building.core.house")
			_on_ground_tapped(group_anchor.cell)
			if "占用" not in status_label.text:
				failures.append("BUILD_INVALID_STATUS")
			await _qa_capture(captures["build_invalid"], "BUILD_INVALID", failures)
			_handle_action("cancel", null)
			var doomed_id := simulation.spawn_unit(1, "unit.core.swordsman", group_anchor.cell + Vector2i(2, 0))
			_set_selection([doomed_id])
			control_group_toggle.set_pressed_no_signal(true)
			_toggle_control_group_assignment()
			_handle_control_group(4)
			simulation.world.remove_entity(doomed_id)
			_set_selection([])
			_handle_control_group(4)
			if "为空或单位已全部阵亡" not in status_label.text:
				failures.append("CONTROL_GROUP_EMPTY_STATUS")
			await _qa_capture(captures["group_empty"], "GROUP_EMPTY", failures)
			control_groups[4] = []
			_refresh_control_group_buttons()
	var base := _local_qa_main_base()
	if base == null:
		failures.append("MAIN_BASE")
	else:
		var qa_player := simulation.world.get_player(local_player_id)
		qa_player.research = {"kind": "technology", "id": "manual.pending", "building_id": base.entity_id, "remaining_ticks": 5}
		_set_selection([base.entity_id])
		var qa_technology_ids := registry.get_technology_ids_for_civilization_age(qa_player.civilization_id, qa_player.age_id)
		if qa_technology_ids.is_empty():
			failures.append("RESEARCH_ERROR_SETUP")
		else:
			_research(qa_technology_ids[0])
		simulation.step(1)
		_refresh_runtime()
		if "已有研究或时代升级" not in status_label.text:
			failures.append("RESEARCH_ERROR_STATUS")
		await _qa_capture(captures["research_error"], "RESEARCH_ERROR", failures)
		qa_player.research.clear()
		_refresh_runtime()
		var rally_test_cell := simulation._find_free_building_anchor(base.cell, "building.core.barracks", 10, local_player_id)
		if rally_test_cell == WarfireSimulationRunner.INVALID_CELL:
			failures.append("RALLY_ERROR_SETUP")
		else:
			var incomplete_rally_building := simulation.spawn_building(local_player_id, "building.core.barracks", rally_test_cell, false)
			_set_selection([incomplete_rally_building])
			_handle_action("rally", null)
			_on_ground_tapped(base.cell + Vector2i(4, 4))
			simulation.step(1)
			_refresh_runtime()
			if "建筑尚未完成" not in status_label.text:
				failures.append("RALLY_ERROR_STATUS")
			await _qa_capture(captures["rally_error"], "RALLY_ERROR", failures)
			simulation.world.remove_entity(incomplete_rally_building)
		var barracks_cell := simulation._find_free_building_anchor(base.cell, "building.core.barracks", 8, 1)
		if barracks_cell == WarfireSimulationRunner.INVALID_CELL:
			failures.append("ACTION_OVERFLOW_SETUP")
		else:
			var qa_barracks_id := simulation.spawn_building(1, "building.core.barracks", barracks_cell, true)
			var rally_cell := base.cell + Vector2i(5, 4)
			simulation.submit_command(1, "SET_RALLY_POINT", {
				"building_id": qa_barracks_id,
				"target_cell": [rally_cell.x, rally_cell.y],
			})
			_set_selection([qa_barracks_id])
			_refresh_runtime()
			await _qa_capture(captures["action_overflow"], "ACTION_OVERFLOW", failures)
			simulation.world.remove_entity(qa_barracks_id)
		_set_selection([base.entity_id])
		_train_unit("unit.core.villager")
		simulation.step(1)
		_refresh_runtime()
		if base.production_queue.is_empty():
			failures.append("PRODUCTION_QUEUE")
		_cancel_production()
		simulation.step(1)
		_refresh_runtime()
		if not base.production_queue.is_empty():
			failures.append("PRODUCTION_CANCEL")
	var qa_resource_id := 0
	for entity_id in simulation.world.entity_ids_sorted(WarfireEntityState.Kind.RESOURCE):
		qa_resource_id = entity_id
		break
	if qa_group_units.is_empty() or qa_resource_id == 0:
		failures.append("COMMAND_MARKER_SETUP")
	else:
		_set_selection([qa_group_units[0]])
		var gather_result := _issue_gather(qa_resource_id)
		if not bool(gather_result.get("accepted", false)):
			failures.append("COMMAND_MARKER_COMMAND")
		elif battlefield.command_markers.is_empty() or String(battlefield.command_markers[-1].get("kind", "")) != "GATHER":
			failures.append("COMMAND_MARKER")
	await _qa_capture(captures["command_marker"], "COMMAND_MARKER", failures)
	failures.append_array(_write_qa_replay_fixture())
	var result_path := "user://local_qa_result.json"
	var result_file := FileAccess.open(result_path, FileAccess.WRITE)
	if result_file == null:
		failures.append("RESULT_FILE")
	else:
		result_file.store_string(JSON.stringify({
			"ok": failures.is_empty(),
			"failures": failures,
			"tick": simulation.world.tick,
			"ai_difficulty": ai_difficulty,
			"paused": game_paused,
			"captures": captures,
		}, "", true))
		result_file.close()
	if failures.is_empty():
		print("WARFIRE_LOCAL_QA_PASSED checks=16 captures=11 result=%s" % ProjectSettings.globalize_path(result_path))
		_qa_exit(0)
	else:
		print("WARFIRE_LOCAL_QA_FAILED failures=%s" % ",".join(failures))
		_qa_exit(1)


func _run_age4_ui_qa() -> void:
	await get_tree().process_frame
	var flag_path := ProjectSettings.globalize_path("user://warfire_age4_ui_qa.flag")
	if FileAccess.file_exists(flag_path):
		DirAccess.remove_absolute(flag_path)
	var failures: Array[String] = []
	var captures: Array[String] = []
	var checks := 0
	_start_battle()
	if ai != null:
		ai.next_decision_tick = simulation.world.tick + 1000000
		ai.next_attack_tick = simulation.world.tick + 1000000
	var player := simulation.world.get_player(local_player_id)
	var base := _local_qa_main_base()
	var worker_id := 0
	for entity_id in simulation.world.entity_ids_sorted(WarfireEntityState.Kind.UNIT):
		var entity := simulation.world.get_entity(entity_id)
		if entity != null and _is_own_entity(entity) and entity.has_tag("tag.worker"):
			worker_id = entity_id
			break
	var age3_id := _qa_age_id_by_tier(3)
	var age4_id := _qa_age_id_by_tier(4)
	if player == null or base == null or worker_id <= 0 or age3_id.is_empty() or age4_id.is_empty():
		failures.append("AGE4_UI_SETUP")
	else:
		for resource_id in player.resources.keys():
			player.resources[resource_id] = 9000
		player.age_id = age3_id
		player.completed_technology_ids.clear()
		var age4_required_techs := registry.get_required_technology_ids_for_civilization_age(player.civilization_id, age4_id)
		for technology_id in age4_required_techs:
			_qa_collect_technology_prerequisites(technology_id, player.completed_technology_ids)
		_set_selection([base.entity_id])
		_refresh_runtime()
		await get_tree().process_frame
		await get_tree().process_frame
		var labels := _qa_action_labels()
		checks += 1
		if not _qa_labels_contain_all(labels, [_definition_name(age4_required_techs[0]) if not age4_required_techs.is_empty() else "__missing_age4_tech__", "升级" + _definition_name(age4_id)]):
			failures.append("AGE3_RESEARCH_ACTIONS")
		await _qa_scroll_actions_to_end()
		await _qa_capture("user://age4_ui_age3_research.png", "AGE4_UI_AGE3_RESEARCH", failures)
		captures.append("age4_ui_age3_research.png")

		player.age_id = age4_id
		player.completed_technology_ids.clear()
		var age4_technologies := registry.get_technology_ids_for_civilization_age(player.civilization_id, age4_id)
		for technology_id in age4_technologies:
			_qa_collect_technology_prerequisites(technology_id, player.completed_technology_ids)
		_set_selection([base.entity_id])
		_refresh_runtime()
		await get_tree().process_frame
		await get_tree().process_frame
		labels = _qa_action_labels()
		checks += 1
		if age4_technologies.is_empty() or not _qa_labels_contain_all(labels, [_definition_name(age4_technologies[0])]):
			failures.append("AGE4_RESEARCH_ACTIONS")
		await _qa_scroll_actions_to_end()
		await _qa_capture("user://age4_ui_age4_research.png", "AGE4_UI_AGE4_RESEARCH", failures)
		captures.append("age4_ui_age4_research.png")

		var age3_definition: Dictionary = registry.ages.get(age3_id, {})
		var age4_definition: Dictionary = registry.ages.get(age4_id, {})
		var previous_pair := _qa_find_production_pair(age3_definition.get("unlock_building_ids", []), age3_definition.get("unlock_unit_ids", []))
		var current_pair := _qa_find_production_pair(age4_definition.get("unlock_building_ids", []), age4_definition.get("unlock_unit_ids", []))
		if previous_pair.is_empty() or current_pair.is_empty():
			failures.append("AGE4_UI_PRODUCTION_PAIR")
		else:
			var stable_building_id := str(previous_pair.get("building_id", ""))
			var heavy_unit_id := str(previous_pair.get("unit_id", ""))
			var siege_building_id := str(current_pair.get("building_id", ""))
			var siege_unit_id := str(current_pair.get("unit_id", ""))
			_set_selection([worker_id])
			_refresh_runtime()
			await get_tree().process_frame
			await get_tree().process_frame
			labels = _qa_action_labels()
			checks += 1
			if not _qa_labels_contain_all(labels, [_definition_name(stable_building_id), _definition_name(siege_building_id)]):
				failures.append("AGE4_BUILD_MENU_ACTIONS")
			await _qa_scroll_actions_to_end()
			await _qa_capture("user://age4_ui_build_menu.png", "AGE4_UI_BUILD_MENU", failures)
			captures.append("age4_ui_build_menu.png")

			var stable_cell := simulation._find_free_building_anchor(base.cell, stable_building_id, 12, local_player_id)
			var siege_cell := simulation._find_free_building_anchor(base.cell, siege_building_id, 12, local_player_id)
			if stable_cell == WarfireSimulationRunner.INVALID_CELL or siege_cell == WarfireSimulationRunner.INVALID_CELL:
				failures.append("AGE4_UI_BUILDING_PLACEMENT")
			else:
				var stable_entity_id := simulation.spawn_building(local_player_id, stable_building_id, stable_cell, true)
				var siege_entity_id := simulation.spawn_building(local_player_id, siege_building_id, siege_cell, true)
				simulation.refresh_visibility()
				_set_selection([stable_entity_id])
				_refresh_runtime()
				await get_tree().process_frame
				await get_tree().process_frame
				labels = _qa_action_labels()
				checks += 1
				if not _qa_labels_contain_all(labels, [_definition_name(heavy_unit_id)]):
					failures.append("AGE4_STABLE_PRODUCTION_ACTIONS")
				await _qa_scroll_actions_to_end()
				await _qa_capture("user://age4_ui_stable_production.png", "AGE4_UI_STABLE_PRODUCTION", failures)
				captures.append("age4_ui_stable_production.png")
				_set_selection([siege_entity_id])
				_refresh_runtime()
				await get_tree().process_frame
				await get_tree().process_frame
				labels = _qa_action_labels()
				checks += 1
				if not _qa_labels_contain_all(labels, [_definition_name(siege_unit_id)]):
					failures.append("AGE4_SIEGE_PRODUCTION_ACTIONS")
				await _qa_scroll_actions_to_end()
				await _qa_capture("user://age4_ui_siege_production.png", "AGE4_UI_SIEGE_PRODUCTION", failures)
				captures.append("age4_ui_siege_production.png")
	var result_path := "user://age4_ui_qa_result.json"
	var result_file := FileAccess.open(result_path, FileAccess.WRITE)
	if result_file == null:
		failures.append("RESULT_FILE")
	else:
		result_file.store_string(JSON.stringify({
			"ok": failures.is_empty(),
			"checks": checks,
			"failures": failures,
			"captures": captures,
		}, "", true))
		result_file.close()
	if failures.is_empty():
		print("WARFIRE_AGE4_UI_QA ok=true checks=%d captures=%d" % [checks, captures.size()])
		_qa_exit(0)
	else:
		print("WARFIRE_AGE4_UI_QA ok=false failures=%s" % ",".join(failures))
		_qa_exit(1)


func _qa_age_id_by_tier(tier: int) -> String:
	for age_id in registry.ages.keys():
		var age: Dictionary = registry.ages[age_id]
		if int(age.get("tier", 0)) == tier:
			return str(age_id)
	return ""


func _qa_collect_technology_prerequisites(technology_id: String, output: Array[String]) -> void:
	var technology: Dictionary = registry.technologies.get(technology_id, {})
	for prerequisite_value in technology.get("prerequisite_ids", []):
		var prerequisite_id := str(prerequisite_value)
		if not output.has(prerequisite_id):
			output.append(prerequisite_id)
		_qa_collect_technology_prerequisites(prerequisite_id, output)


func _qa_find_production_pair(building_ids: Array, unit_ids: Array) -> Dictionary:
	var unit_set: Dictionary = {}
	for unit_value in unit_ids:
		unit_set[str(unit_value)] = true
	for building_value in building_ids:
		var building_id := str(building_value)
		var definition: Dictionary = registry.buildings.get(building_id, {})
		var production_profile_id := str(definition.get("production_profile_id", ""))
		if production_profile_id.is_empty():
			continue
		var production_profile: Dictionary = registry.production_profiles.get(production_profile_id, {})
		for entry in production_profile.get("entries", []):
			var unit_id := str(entry.get("unit_id", ""))
			if unit_set.has(unit_id):
				return {"building_id": building_id, "unit_id": unit_id}
	return {}


func _qa_action_labels() -> Array[String]:
	var labels: Array[String] = []
	if action_bar == null:
		return labels
	for child in action_bar.get_children():
		if child is Button:
			labels.append((child as Button).text)
	return labels


func _qa_labels_contain_all(labels: Array[String], required: Array) -> bool:
	for value in required:
		var needle := str(value)
		if needle.is_empty():
			return false
		var found := false
		for label in labels:
			if needle in label:
				found = true
				break
		if not found:
			return false
	return true


func _qa_scroll_actions_to_end() -> void:
	await get_tree().process_frame
	await get_tree().process_frame
	if action_scroll == null:
		return
	var scroll_bar := action_scroll.get_h_scroll_bar()
	var max_scroll := maxi(0, int(scroll_bar.max_value - scroll_bar.page))
	action_scroll.scroll_horizontal = max_scroll
	await get_tree().process_frame


func _run_p1_combat_ui_qa() -> void:
	await get_tree().process_frame
	var flag_path := ProjectSettings.globalize_path("user://warfire_p1_combat_ui_qa.flag")
	if FileAccess.file_exists(flag_path):
		DirAccess.remove_absolute(flag_path)
	var failures: Array[String] = []
	var captures: Array[String] = []
	var checks := 0
	_start_battle()
	if ai != null:
		ai.next_decision_tick = simulation.world.tick + 1000000
		ai.next_attack_tick = simulation.world.tick + 1000000
	var player := simulation.world.get_player(local_player_id)
	var base := _local_qa_main_base()
	var worker_definition_id := ""
	for entity_id in simulation.world.entity_ids_sorted(WarfireEntityState.Kind.UNIT):
		var entity := simulation.world.get_entity(entity_id)
		if entity != null and _is_own_entity(entity) and entity.has_tag("tag.worker"):
			worker_definition_id = entity.definition_id
			break
	var lowest_age_id := _qa_lowest_age_id()
	var attacker_unit_id := ""
	if not lowest_age_id.is_empty():
		for unit_id in registry.get_unlocked_unit_ids_for_age(lowest_age_id):
			var unit_definition: Dictionary = registry.units.get(unit_id, {})
			if "tag.unit" in unit_definition.get("tags", []) and "tag.worker" not in unit_definition.get("tags", []):
				attacker_unit_id = str(unit_id)
				break
	var repair_building_id := ""
	if not lowest_age_id.is_empty():
		for building_id in registry.get_unlocked_building_ids_for_age(lowest_age_id):
			var building_definition: Dictionary = registry.buildings.get(building_id, {})
			if "tag.main_base" in building_definition.get("tags", []):
				continue
			if "tag.military" in building_definition.get("tags", []):
				continue
			repair_building_id = str(building_id)
			break
	if player == null or base == null or worker_definition_id.is_empty() or attacker_unit_id.is_empty() or repair_building_id.is_empty():
		failures.append("P1_UI_SETUP")
	else:
		for resource_id in player.resources.keys():
			player.resources[resource_id] = 5000
		var zoom_before := battlefield.zoom
		var zoom_anchor_before := battlefield._screen_to_local(battlefield.size * 0.5)
		var pinch_center := battlefield.size * 0.5
		var left := pinch_center - Vector2(80, 0)
		var right := pinch_center + Vector2(80, 0)
		battlefield._handle_screen_touch(_qa_touch_event(left, true, 0))
		battlefield._handle_screen_touch(_qa_touch_event(right, true, 1))
		for _index in range(4):
			left -= Vector2(20, 0)
			right += Vector2(20, 0)
			battlefield._handle_screen_drag(_qa_drag_event(left, Vector2(-20, 0), 0))
			battlefield._handle_screen_drag(_qa_drag_event(right, Vector2(20, 0), 1))
		battlefield._handle_screen_touch(_qa_touch_event(left, false, 0))
		battlefield._handle_screen_touch(_qa_touch_event(right, false, 1))
		var zoom_after := battlefield.zoom
		var zoom_anchor_after := battlefield._screen_to_local(pinch_center)
		var zoom_anchor_drift := zoom_anchor_before.distance_to(zoom_anchor_after)
		checks += 1
		if zoom_after <= zoom_before or zoom_anchor_drift >= 0.75:
			failures.append("P1_UI_PINCH_ZOOM")
		await _qa_capture("user://p1_ui_zoom.png", "P1_UI_ZOOM", failures)
		captures.append("p1_ui_zoom.png")

		var attacker_cell := simulation._find_free_cell_around(base.cell, 5, local_player_id)
		var attacker_id := simulation.spawn_unit(local_player_id, attacker_unit_id, attacker_cell) if attacker_cell != WarfireSimulationRunner.INVALID_CELL else 0
		var enemy_cell := simulation._find_free_cell_around(attacker_cell, 3, 2) if attacker_id > 0 else WarfireSimulationRunner.INVALID_CELL
		var enemy_id := simulation.spawn_unit(2, attacker_unit_id, enemy_cell) if enemy_cell != WarfireSimulationRunner.INVALID_CELL else 0
		simulation.refresh_visibility()
		_sync_observations()
		if attacker_id <= 0 or enemy_id <= 0:
			failures.append("P1_UI_ATTACK_SETUP")
		else:
			battlefield.focus_cell(attacker_cell)
			_set_selection([attacker_id])
			_refresh_runtime()
			await get_tree().process_frame
			var enemy_before := simulation.world.get_entity(enemy_id)
			var attack_hp_before := enemy_before.hp if enemy_before != null else 0
			_on_entity_tapped(enemy_id, Vector2.ZERO)
			simulation.step(1)
			_refresh_runtime()
			var attacker := simulation.world.get_entity(attacker_id)
			checks += 1
			if attacker == null or str(attacker.order.get("type", "")) != "ATTACK" or int(attacker.target_entity_id) != enemy_id:
				failures.append("P1_UI_ATTACK_ORDER")
			if battlefield.command_markers.is_empty() or str(battlefield.command_markers[-1].get("kind", "")) != "ATTACK":
				failures.append("P1_UI_ATTACK_MARKER")
			await _qa_capture("user://p1_ui_attack_order.png", "P1_UI_ATTACK_ORDER", failures)
			captures.append("p1_ui_attack_order.png")
			simulation.step(20)
			_refresh_runtime()
			var enemy_after := simulation.world.get_entity(enemy_id)
			var attack_hp_after := enemy_after.hp if enemy_after != null else 0
			checks += 1
			if enemy_after == null or attack_hp_after >= attack_hp_before:
				failures.append("P1_UI_ATTACK_DAMAGE")
			await _qa_capture("user://p1_ui_attack_hit.png", "P1_UI_ATTACK_HIT", failures)
			captures.append("p1_ui_attack_hit.png")
			print("WARFIRE_P1_UI_ATTACK attacker=%d enemy=%d hp=%d->%d" % [attacker_id, enemy_id, attack_hp_before, attack_hp_after])

		var building_cell := simulation._find_free_building_anchor(base.cell, repair_building_id, 10, local_player_id)
		var damaged_id := simulation.spawn_building(local_player_id, repair_building_id, building_cell, true) if building_cell != WarfireSimulationRunner.INVALID_CELL else 0
		if damaged_id <= 0:
			failures.append("P1_UI_REPAIR_SETUP")
		else:
			var damaged := simulation.world.get_entity(damaged_id)
			var repair_hp_before := maxi(1, int(damaged.max_hp / 3))
			damaged.hp = repair_hp_before
			var repair_worker_cell := simulation._find_free_cell_around(building_cell, 2, local_player_id)
			var repair_worker_id := simulation.spawn_unit(local_player_id, worker_definition_id, repair_worker_cell) if repair_worker_cell != WarfireSimulationRunner.INVALID_CELL else 0
			simulation.refresh_visibility()
			_sync_observations()
			if repair_worker_id <= 0:
				failures.append("P1_UI_REPAIR_WORKER")
			else:
				battlefield.focus_cell(building_cell)
				_set_selection([damaged_id])
				_refresh_runtime()
				await get_tree().process_frame
				await _qa_capture("user://p1_ui_repair_before.png", "P1_UI_REPAIR_BEFORE", failures)
				captures.append("p1_ui_repair_before.png")
				_set_selection([repair_worker_id])
				_handle_action("repair", null)
				_on_entity_tapped(damaged_id, Vector2.ZERO)
				simulation.step(20)
				_refresh_runtime()
				var repaired := simulation.world.get_entity(damaged_id)
				var repair_hp_after := repaired.hp if repaired != null else 0
				checks += 1
				if repaired == null or repair_hp_after <= repair_hp_before:
					failures.append("P1_UI_REPAIR_HP")
				_set_selection([damaged_id])
				_refresh_runtime()
				await get_tree().process_frame
				await _qa_capture("user://p1_ui_repair_after.png", "P1_UI_REPAIR_AFTER", failures)
				captures.append("p1_ui_repair_after.png")
				print("WARFIRE_P1_UI_REPAIR building=%d hp=%d->%d" % [damaged_id, repair_hp_before, repair_hp_after])
				print("WARFIRE_P1_UI_ZOOM before=%.4f after=%.4f anchor_drift=%.4f" % [zoom_before, zoom_after, zoom_anchor_drift])
	var result_path := "user://p1_ui_qa_result.json"
	var result_file := FileAccess.open(result_path, FileAccess.WRITE)
	if result_file == null:
		failures.append("RESULT_FILE")
	else:
		result_file.store_string(JSON.stringify({
			"ok": failures.is_empty(),
			"checks": checks,
			"failures": failures,
			"captures": captures,
			"input_path": "in_engine_two_touch_events",
		}, "", true))
		result_file.close()
	if failures.is_empty():
		print("WARFIRE_P1_COMBAT_UI_QA ok=true checks=%d captures=%d" % [checks, captures.size()])
		_qa_exit(0)
	else:
		print("WARFIRE_P1_COMBAT_UI_QA ok=false failures=%s" % ",".join(failures))
		_qa_exit(1)


func _qa_lowest_age_id() -> String:
	var lowest_tier := 999
	var lowest_id := ""
	for age_id in registry.ages.keys():
		var tier := int(registry.ages[age_id].get("tier", 0))
		if tier > 0 and tier < lowest_tier:
			lowest_tier = tier
			lowest_id = str(age_id)
	return lowest_id


func _qa_touch_event(position: Vector2, pressed: bool, index: int) -> InputEventScreenTouch:
	var event := InputEventScreenTouch.new()
	event.position = position
	event.pressed = pressed
	event.index = index
	return event


func _qa_drag_event(position: Vector2, relative: Vector2, index: int) -> InputEventScreenDrag:
	var event := InputEventScreenDrag.new()
	event.position = position
	event.relative = relative
	event.index = index
	return event


func _write_qa_replay_fixture() -> Array[String]:
	var errors: Array[String] = []
	var replay_runner := WarfireSimulationRunner.new()
	var specs := [
		{"player_id": 1, "team_id": 1, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team1.slot1", "team_slot": 1},
		{"player_id": 2, "team_id": 2, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team2.slot1", "team_slot": 1},
	]
	errors = replay_runner.start_match(registry, "map.warfire_crossroads", specs, 424242)
	if not errors.is_empty():
		return errors
	var replay_ai := WarfireSimpleAIController.new(replay_runner, 2, 1)
	for _tick in range(120):
		replay_ai.update()
		replay_runner.step(1)
	replay_runner.replay_recorder.record_checkpoint(replay_runner.world, "qa_fixture_end")
	var replay_file := FileAccess.open("user://local_match_replay.json", FileAccess.WRITE)
	if replay_file == null:
		errors.append("qa replay fixture file could not be opened")
		return errors
	replay_file.store_string(JSON.stringify(replay_runner.replay_recorder.to_dict(), "", true))
	replay_file.close()
	return errors


func _local_qa_main_base() -> WarfireEntityState:
	return _qa_main_base(local_player_id)


func _qa_main_base(player_id: int) -> WarfireEntityState:
	if simulation == null or simulation.world == null:
		return null
	for entity_id in simulation.world.entity_ids_sorted(WarfireEntityState.Kind.BUILDING):
		var entity := simulation.world.get_entity(entity_id)
		if entity.owner_id == player_id and entity.has_tag("tag.main_base"):
			return entity
	return null


func _run_time_limit_qa() -> void:
	await get_tree().process_frame
	_start_battle()
	var team_one_base := _qa_main_base(1)
	var team_two_base := _qa_main_base(2)
	var failures: Array[String] = []
	if team_one_base == null or team_two_base == null:
		failures.append("MAIN_BASE")
	else:
		team_one_base.hp = team_one_base.max_hp
		team_two_base.hp = 1
		simulation.world.match_time_limit_ticks = simulation.world.tick + 1
		simulation.step(1)
		_refresh_runtime()
		if not match_overlay.visible:
			failures.append("MATCH_OVERLAY")
		if match_result_label.text != "胜利":
			failures.append("TIME_LIMIT_WINNER")
		if "主基地 1:1" not in match_summary_label.text or "生命 100%:0%" not in match_summary_label.text:
			failures.append("TIME_LIMIT_METRICS")
	await RenderingServer.frame_post_draw
	var image := get_viewport().get_texture().get_image()
	var screenshot_path := "user://time_limit_qa.png"
	var screenshot_error := image.save_png(screenshot_path)
	if screenshot_error != OK:
		failures.append("SCREENSHOT_%d" % screenshot_error)
	var result_path := "user://time_limit_qa_result.json"
	var result_file := FileAccess.open(result_path, FileAccess.WRITE)
	if result_file == null:
		failures.append("RESULT_FILE")
	else:
		result_file.store_string(JSON.stringify({
			"ok": failures.is_empty(),
			"failures": failures,
			"winner_team_id": simulation.world.winner_team_id,
			"reason": simulation.world.match_end_reason,
			"summary": match_summary_label.text,
		}, "", true))
		result_file.close()
	if failures.is_empty():
		print("WARFIRE_TIME_LIMIT_QA_PASSED screenshot=%s result=%s" % [ProjectSettings.globalize_path(screenshot_path), ProjectSettings.globalize_path(result_path)])
		_qa_exit(0)
	else:
		print("WARFIRE_TIME_LIMIT_QA_FAILED failures=%s" % ",".join(failures))
		_qa_exit(1)


func _run_visibility_qa() -> void:
	_start_battle()
	await get_tree().create_timer(2.0).timeout
	var own_base := _qa_main_base(local_player_id)
	var enemy_base := _qa_main_base(2)
	if own_base == null or enemy_base == null:
		print("WARFIRE_VISIBILITY_QA_FAILED missing main base")
		_qa_exit(1)
		return
	_sync_observations()
	battlefield.focus_cell(own_base.cell)
	await RenderingServer.frame_post_draw
	await RenderingServer.frame_post_draw
	get_viewport().get_texture().get_image().save_png("user://visibility_qa_unknown.png")
	var scout_id := simulation.spawn_unit(local_player_id, "unit.core.swordsman", enemy_base.cell + Vector2i(2, 0))
	simulation.refresh_visibility()
	_sync_observations()
	battlefield.focus_cell(enemy_base.cell)
	await RenderingServer.frame_post_draw
	await RenderingServer.frame_post_draw
	get_viewport().get_texture().get_image().save_png("user://visibility_qa_current.png")
	var scout := simulation.world.get_entity(scout_id)
	if scout != null:
		scout.cell = own_base.cell + Vector2i(2, 0)
		scout.pos_q = scout.cell * WarfireEntityState.Q_PER_CELL
	simulation.refresh_visibility()
	_sync_observations()
	battlefield.focus_cell(enemy_base.cell)
	await RenderingServer.frame_post_draw
	await RenderingServer.frame_post_draw
	get_viewport().get_texture().get_image().save_png("user://visibility_qa_explored.png")
	var observation = simulation.get_player_observation(local_player_id)
	var result := {
		"ok": observation != null and not observation.is_entity_visible(enemy_base.entity_id) and observation.has_remembered_entity(enemy_base.entity_id),
		"own_base": [own_base.cell.x, own_base.cell.y],
		"enemy_base": [enemy_base.cell.x, enemy_base.cell.y],
		"scout_id": scout_id,
	}
	var result_file := FileAccess.open("user://visibility_qa_result.json", FileAccess.WRITE)
	if result_file != null:
		result_file.store_string(JSON.stringify(result, "", true))
		result_file.close()
	print("WARFIRE_VISIBILITY_QA %s" % JSON.stringify(result))
	_qa_exit(0 if bool(result.get("ok", false)) else 1)


func _qa_exit(code: int) -> void:
	if OS.has_feature("ios") and OS.is_debug_build():
		OS.kill(OS.get_process_id())
	else:
		get_tree().quit(code)


func _run_zoom_qa() -> void:
	_start_battle()
	await get_tree().create_timer(2.0).timeout
	var min_zoom := battlefield.min_zoom
	var max_zoom := battlefield.max_zoom
	var bounds := battlefield._map_local_bounds()
	battlefield.zoom = min_zoom
	battlefield.camera_center = bounds.get_center()
	battlefield._clamp_camera()
	battlefield.camera_changed.emit(battlefield.camera_center)
	battlefield.queue_redraw()
	await RenderingServer.frame_post_draw
	await RenderingServer.frame_post_draw
	get_viewport().get_texture().get_image().save_png("user://zoom_qa_min.png")
	battlefield.zoom = max_zoom
	battlefield.camera_center = bounds.get_center()
	battlefield._clamp_camera()
	battlefield.camera_changed.emit(battlefield.camera_center)
	battlefield.queue_redraw()
	await RenderingServer.frame_post_draw
	await RenderingServer.frame_post_draw
	get_viewport().get_texture().get_image().save_png("user://zoom_qa_max.png")
	var corners := battlefield._map_corner_points()
	for index in range(corners.size()):
		battlefield.camera_center = corners[index]
		battlefield._clamp_camera()
		battlefield.camera_changed.emit(battlefield.camera_center)
		battlefield.queue_redraw()
		await RenderingServer.frame_post_draw
		await RenderingServer.frame_post_draw
		get_viewport().get_texture().get_image().save_png("user://zoom_qa_corner_%d.png" % index)
	var aabb_corners := [
		bounds.position,
		Vector2(bounds.end.x, bounds.position.y),
		Vector2(bounds.position.x, bounds.end.y),
		bounds.end,
	]
	var aabb_clamped: Array[Vector2] = []
	for index in range(aabb_corners.size()):
		battlefield.camera_center = aabb_corners[index]
		battlefield._clamp_camera()
		aabb_clamped.append(battlefield.camera_center)
		battlefield.camera_changed.emit(battlefield.camera_center)
		battlefield.queue_redraw()
		await RenderingServer.frame_post_draw
		await RenderingServer.frame_post_draw
		get_viewport().get_texture().get_image().save_png("user://zoom_qa_aabb_corner_%d.png" % index)
	battlefield.zoom = max_zoom
	battlefield.camera_center = Vector2(bounds.position.x + 220.0, bounds.get_center().y)
	battlefield._clamp_camera()
	battlefield.camera_changed.emit(battlefield.camera_center)
	battlefield.queue_redraw()
	await RenderingServer.frame_post_draw
	await RenderingServer.frame_post_draw
	get_viewport().get_texture().get_image().save_png("user://zoom_qa_pan_left.png")
	var result := {
		"ok": true,
		"min_zoom": min_zoom,
		"max_zoom": max_zoom,
		"viewport": [size.x, size.y],
		"map_bounds": {"position": [bounds.position.x, bounds.position.y], "end": [bounds.end.x, bounds.end.y]},
		"corner_centers": corners.map(func(corner: Vector2) -> Array: return [corner.x, corner.y]),
		"aabb_clamped_centers": aabb_clamped.map(func(center: Vector2) -> Array: return [center.x, center.y]),
	}
	var result_file := FileAccess.open("user://zoom_qa_result.json", FileAccess.WRITE)
	if result_file != null:
		result_file.store_string(JSON.stringify(result, "", true))
		result_file.close()
	print("WARFIRE_ZOOM_QA min=%.4f max=%.4f viewport=%s" % [min_zoom, max_zoom, str(size)])
	_qa_exit(0)


func _run_render_qa() -> void:
	_start_battle()
	await get_tree().create_timer(3.0).timeout
	var fps_samples: Array[float] = []
	var start_tick := simulation.world.tick
	var start_us := Time.get_ticks_usec()
	for _index in range(5):
		await get_tree().create_timer(1.0).timeout
		fps_samples.append(Engine.get_frames_per_second())
	var elapsed_s := float(Time.get_ticks_usec() - start_us) / 1_000_000.0
	var tick_delta := simulation.world.tick - start_tick
	var tick_rate := float(tick_delta) / maxf(0.001, elapsed_s)
	var fps_min := 999.0
	var fps_sum := 0.0
	for sample in fps_samples:
		fps_sum += sample
		fps_min = minf(fps_min, sample)
	var fps_avg := fps_sum / maxf(1.0, float(fps_samples.size()))
	var passed := fps_min >= 30.0 and tick_rate >= 18.0
	var result := {
		"ok": passed,
		"fps_samples": fps_samples,
		"fps_min": fps_min,
		"fps_avg": fps_avg,
		"tick_rate": tick_rate,
		"tick": simulation.world.tick,
		"entities": simulation.world.entities.size(),
		"simulation_version": WarfireWorldState.SIMULATION_VERSION,
		"map_id": simulation.world.map_id,
	}
	var result_file := FileAccess.open("user://render_qa_result.json", FileAccess.WRITE)
	if result_file != null:
		result_file.store_string(JSON.stringify(result, "", true))
		result_file.close()
	print("WARFIRE_RENDER_QA %s" % JSON.stringify(result, "", false))
	_qa_exit(0 if passed else 1)


func _run_ai_perf_qa() -> void:
	var marker_path := ProjectSettings.globalize_path("user://warfire_ai_perf_qa.flag")
	if FileAccess.file_exists(marker_path):
		DirAccess.remove_absolute(marker_path)
	var perf_runner := WarfireSimulationRunner.new()
	var specs := [
		{"player_id": 1, "team_id": 1, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team1.slot1", "team_slot": 1},
		{"player_id": 2, "team_id": 2, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team2.slot1", "team_slot": 1},
	]
	var errors := perf_runner.start_match(registry, "map.warfire_crossroads", specs, 20261213)
	var samples_us: Array[int] = []
	var warmup_first_tick_us := 0
	var max_sample_tick := 0
	var max_sample_us := 0
	var max_sample_event_count := 0
	var max_sample_entity_count := 0
	if errors.is_empty():
		var ai_one := WarfireSimpleAIController.new(perf_runner, 1, 2)
		var ai_two := WarfireSimpleAIController.new(perf_runner, 2, 1)
		for warmup_index in range(AI_PERF_WARMUP_TICKS):
			ai_one.update()
			ai_two.update()
			var started_us := Time.get_ticks_usec()
			perf_runner.step(1)
			if warmup_index == 0:
				warmup_first_tick_us = Time.get_ticks_usec() - started_us
		for _tick in range(3000 - AI_PERF_WARMUP_TICKS):
			var started_us := Time.get_ticks_usec()
			ai_one.update()
			ai_two.update()
			perf_runner.step(1)
			var elapsed_us := Time.get_ticks_usec() - started_us
			samples_us.append(elapsed_us)
			if elapsed_us > max_sample_us:
				max_sample_us = elapsed_us
				max_sample_tick = perf_runner.world.tick
				max_sample_event_count = perf_runner.world.event_log.size()
				max_sample_entity_count = perf_runner.world.entities.size()
			if perf_runner.world.match_phase == "ENDED":
				break
	var tick_count := maxi(1, perf_runner.world.tick if perf_runner.world != null else 0)
	var path_stats := perf_runner.path_service.get_statistics() if perf_runner.path_service != null else {}
	var searches_per_tick := float(path_stats.get("total_searches", 0)) / float(tick_count)
	var p95_ms := float(_perf_percentile_us(samples_us, 0.95)) / 1000.0
	var p99_ms := float(_perf_percentile_us(samples_us, 0.99)) / 1000.0
	var max_ms := float(_perf_percentile_us(samples_us, 1.0)) / 1000.0
	var passed := errors.is_empty() and perf_runner.world != null and perf_runner.world.match_phase == "ENDED" \
		and searches_per_tick < 2.0 and p95_ms < 40.0 and p99_ms < 50.0 and max_ms < 100.0
	var result := {
		"ok": passed,
		"errors": errors,
		"tick": tick_count,
		"phase": str(perf_runner.world.match_phase) if perf_runner.world != null else "",
		"path_stats": path_stats,
		"searches_per_tick": searches_per_tick,
		"p95_ms": p95_ms,
		"p99_ms": p99_ms,
		"max_ms": max_ms,
		"max_tick": max_sample_tick,
		"max_tick_event_count": max_sample_event_count,
		"max_tick_entity_count": max_sample_entity_count,
		"warmup_ticks": AI_PERF_WARMUP_TICKS,
		"warmup_first_tick_ms": float(warmup_first_tick_us) / 1000.0,
	}
	var result_file := FileAccess.open("user://ai_perf_qa_result.json", FileAccess.WRITE)
	if result_file != null:
		result_file.store_string(JSON.stringify(result, "", true))
		result_file.close()
	print("WARFIRE_AI_PERF_QA %s" % JSON.stringify(result, "", false))
	_qa_exit(0 if passed else 1)


func _perf_percentile_us(samples: Array[int], percentile: float) -> int:
	if samples.is_empty():
		return 0
	var sorted := samples.duplicate()
	sorted.sort()
	var index := int(ceil(float(sorted.size()) * percentile)) - 1
	return int(sorted[clampi(index, 0, sorted.size() - 1)])


func _last_time_limit_metrics() -> Dictionary:
	if simulation == null or simulation.world == null:
		return {}
	for index in range(simulation.world.event_log.size() - 1, -1, -1):
		var event: Dictionary = simulation.world.event_log[index]
		if str(event.get("type", "")) == "TIME_LIMIT_EVALUATED":
			return event
	return {}
