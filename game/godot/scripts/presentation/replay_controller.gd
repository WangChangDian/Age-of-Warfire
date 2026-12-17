class_name WarfireReplayController
extends Control

const TICKS_PER_SECOND := 20.0
const SPEEDS := [1.0, 2.0, 4.0]
const DEFAULT_REPLAY_PATH := "user://local_match_replay.json"
const ACCUMULATOR_EPSILON := 0.000001
const SafeArea = preload("res://scripts/presentation/safe_area.gd")
const UiTokens = preload("res://scripts/ui/ui_tokens.gd")
const UiTheme = preload("res://scripts/ui/ui_theme.gd")
const UiComponents = preload("res://scripts/ui/ui_components.gd")
const TimelineScript = preload("res://scripts/ui/replay_timeline.gd")
const AudioManager = preload("res://scripts/audio/audio_manager.gd")

var registry: WarfireContentRegistry
var playback: WarfireReplayPlayback
var simulation: WarfireSimulationRunner
var input_modes := WarfireInputModeController.new()
var battlefield: WarfireBattlefieldView
var minimap: WarfireMinimapView
var play_button: Button
var speed_button: Button
var time_label: Label
var tick_label: Label
var status_label: Label
var seek_slider: HSlider
var top_panel: PanelContainer
var bottom_panel: PanelContainer
var minimap_panel: PanelContainer
var timeline_ruler: Control
var checkpoint_strip: HBoxContainer
var camera_hint_label: Label
var theme_font: Font
var _playing := false
var _speed_index := 0
var _seeking := false
var _accumulator := 0.0
var _safe_area_reported := false


func _ready() -> void:
	AudioManager.set_backgrounded(false)
	AudioManager.apply_settings()
	_build_theme()
	registry = WarfireContentRegistry.new()
	var errors := registry.load_pack("res://data/content_packs/core.base/manifest.json")
	if not errors.is_empty():
		_show_fatal("内容加载失败\n" + "\n".join(errors))
		return
	var path := DEFAULT_REPLAY_PATH
	if OS.is_debug_build():
		var override_path := OS.get_environment("WARFIRE_REPLAY_PATH")
		if not override_path.is_empty():
			path = override_path
	playback = WarfireReplayPlayback.new()
	errors = playback.load_file(path, registry)
	if not errors.is_empty():
		_show_fatal("回放加载失败\n" + "\n".join(errors))
		return
	simulation = playback.runner
	_build_layout()
	playback.seek_to_tick(0)
	_sync_simulation()
	_refresh()
	_set_status("回放已加载，点击播放或拖动进度", UiTokens.COLOR_TEXT_PRIMARY)
	if OS.is_debug_build() and OS.get_environment("WARFIRE_REPLAY_QA") == "1":
		call_deferred("_run_replay_qa")


func _process(delta: float) -> void:
	if not _playing or playback == null:
		return
	var step := _step_playback_clock(
		simulation.world.tick,
		playback.max_tick,
		_accumulator,
		delta,
		SPEEDS[_speed_index]
	)
	_accumulator = float(step.get("accumulator", 0.0))
	var target := int(step.get("target", simulation.world.tick))
	if target > simulation.world.tick:
		var errors := playback.advance_to_tick(target)
		if not errors.is_empty():
			_set_status("回放中断：" + errors[0], UiTokens.COLOR_STATE_DANGER)
			_playing = false
			_update_play_button()
			return
		_refresh()
	if simulation.world.tick >= playback.max_tick:
		_accumulator = 0.0
		_playing = false
		_update_play_button()


static func _step_playback_clock(
	current_tick: int,
	max_tick: int,
	accumulator: float,
	delta: float,
	speed_multiplier: float
) -> Dictionary:
	var updated_accumulator := accumulator + delta * TICKS_PER_SECOND * speed_multiplier
	var requested_ticks := int(floor(updated_accumulator + ACCUMULATOR_EPSILON))
	var target := mini(max_tick, current_tick + requested_ticks)
	var consumed_ticks := maxi(0, target - current_tick)
	updated_accumulator -= float(consumed_ticks)
	if target >= max_tick:
		updated_accumulator = 0.0
	return {"target": target, "accumulator": updated_accumulator}


func _build_theme() -> void:
	theme_font = UiTheme.load_ui_font()
	self.theme = UiTheme.build_theme()

func _build_layout() -> void:
	var background := ColorRect.new()
	background.color = UiTokens.COLOR_BG_DEEP
	background.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	add_child(background)

	battlefield = WarfireBattlefieldView.new()
	battlefield.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	add_child(battlefield)
	battlefield.configure(simulation, 1, input_modes)

	var top := UiComponents.make_plain_panel("hud")
	top_panel = top
	top.anchor_right = 1.0
	top.offset_left = 12.0
	top.offset_top = 10.0
	top.offset_right = -252.0
	top.offset_bottom = 64.0
	add_child(top)
	var top_margin := UiComponents.make_margin(UiTokens.SPACE_MD, UiTokens.SPACE_SM, UiTokens.SPACE_MD, UiTokens.SPACE_SM)
	top.add_child(top_margin)
	var top_bar := HBoxContainer.new()
	top_bar.add_theme_constant_override("separation", UiTokens.SPACE_MD)
	top_margin.add_child(top_bar)
	top_bar.add_child(UiComponents.make_icon(UiTokens.ICON_UI_REPLAY, 20.0, UiTokens.COLOR_BRASS_BRIGHT))
	top_bar.add_child(UiComponents.make_label("战斗回放", "label", 18))
	time_label = _hud_label(top_bar, "00:00", UiTokens.COLOR_FACTION_ALLY, 18)
	tick_label = _hud_label(top_bar, "Tick 0", UiTokens.COLOR_TEXT_SECONDARY, 16)
	var spacer := Control.new()
	spacer.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	top_bar.add_child(spacer)
	var exit_button := UiComponents.make_icon_text_button(UiTokens.ICON_UI_BACK, "返回战场", "ghost", 16, 128.0)
	exit_button.pressed.connect(_exit_replay)
	top_bar.add_child(exit_button)

	status_label = UiComponents.make_label("", "body", 17)
	status_label.anchor_left = 0.5
	status_label.anchor_right = 0.5
	status_label.offset_left = -420.0
	status_label.offset_right = 420.0
	status_label.offset_top = 70.0
	status_label.offset_bottom = 106.0
	status_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	status_label.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	status_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	status_label.add_theme_color_override("font_outline_color", UiTokens.COLOR_BG_DEEP)
	status_label.add_theme_constant_override("outline_size", 4)
	add_child(status_label)

	var bottom := UiComponents.make_plain_panel("hud")
	bottom_panel = bottom
	bottom.anchor_top = 1.0
	bottom.anchor_right = 1.0
	bottom.anchor_bottom = 1.0
	bottom.offset_left = 12.0
	bottom.offset_right = -12.0
	bottom.offset_top = -170.0
	bottom.offset_bottom = -12.0
	add_child(bottom)
	var bottom_margin := UiComponents.make_margin(UiTokens.SPACE_MD, UiTokens.SPACE_SM, UiTokens.SPACE_MD, UiTokens.SPACE_SM)
	bottom.add_child(bottom_margin)
	var bottom_box := VBoxContainer.new()
	bottom_box.add_theme_constant_override("separation", UiTokens.SPACE_XS)
	bottom_margin.add_child(bottom_box)
	var controls_row := HBoxContainer.new()
	controls_row.add_theme_constant_override("separation", UiTokens.SPACE_SM)
	bottom_box.add_child(controls_row)
	play_button = UiComponents.make_button("播放", "primary", 17)
	play_button.custom_minimum_size = Vector2(96.0, 48.0)
	play_button.pressed.connect(_toggle_play)
	controls_row.add_child(play_button)
	speed_button = UiComponents.make_button("1×", "secondary", 17)
	speed_button.custom_minimum_size = Vector2(74.0, 48.0)
	speed_button.pressed.connect(_cycle_speed)
	controls_row.add_child(speed_button)
	camera_hint_label = UiComponents.make_label("刻度标记关键检查点 · 倍速 1×/2×/4×", "caption", 14)
	camera_hint_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	camera_hint_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	controls_row.add_child(camera_hint_label)
	timeline_ruler = TimelineScript.new()
	timeline_ruler.name = "TimelineRuler"
	timeline_ruler.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	timeline_ruler.custom_minimum_size = Vector2(0.0, 14.0)
	bottom_box.add_child(timeline_ruler)
	seek_slider = HSlider.new()
	seek_slider.min_value = 0
	seek_slider.max_value = maxi(1, playback.max_tick)
	seek_slider.step = 1
	seek_slider.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	UiTheme.apply_slider_style(seek_slider)
	seek_slider.value_changed.connect(_on_seek_changed)
	seek_slider.drag_started.connect(func() -> void: _seeking = true)
	seek_slider.drag_ended.connect(_on_seek_ended)
	bottom_box.add_child(seek_slider)
	var checkpoint_scroll := ScrollContainer.new()
	checkpoint_scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_AUTO
	checkpoint_scroll.vertical_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	checkpoint_scroll.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	checkpoint_scroll.custom_minimum_size = Vector2(0.0, 36.0)
	bottom_box.add_child(checkpoint_scroll)
	checkpoint_strip = HBoxContainer.new()
	checkpoint_strip.add_theme_constant_override("separation", UiTokens.SPACE_XS)
	checkpoint_scroll.add_child(checkpoint_strip)

	minimap_panel = UiComponents.make_plain_panel("hud")
	minimap_panel.anchor_left = 1.0
	minimap_panel.anchor_right = 1.0
	minimap_panel.offset_left = -232.0
	minimap_panel.offset_top = 10.0
	minimap_panel.offset_right = -12.0
	minimap_panel.offset_bottom = 170.0
	add_child(minimap_panel)
	var minimap_margin := UiComponents.make_margin(UiTokens.SPACE_SM, UiTokens.SPACE_SM, UiTokens.SPACE_SM, UiTokens.SPACE_SM)
	minimap_panel.add_child(minimap_margin)
	var minimap_box := VBoxContainer.new()
	minimap_box.add_theme_constant_override("separation", UiTokens.SPACE_XS)
	minimap_margin.add_child(minimap_box)
	var minimap_header := HBoxContainer.new()
	minimap_header.add_theme_constant_override("separation", UiTokens.SPACE_XS)
	minimap_box.add_child(minimap_header)
	minimap_header.add_child(UiComponents.make_icon(UiTokens.ICON_UI_MATCHES, 18.0, UiTokens.COLOR_BRASS_BRIGHT))
	minimap_header.add_child(UiComponents.make_label("战场概览", "caption", 14))
	minimap = WarfireMinimapView.new()
	minimap.custom_minimum_size = Vector2(196.0, 108.0)
	minimap.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	minimap_box.add_child(minimap)
	minimap.configure(simulation, 1)
	resized.connect(_apply_safe_area_layout)
	_apply_safe_area_layout()
	_refresh_timeline()
	AudioManager.play_loop_event("audio.ambient.battle", self)

func _apply_safe_area_layout() -> void:
	var insets := SafeArea.display_insets(size) if OS.has_feature("mobile") else {"left": 0.0, "top": 0.0, "right": 0.0, "bottom": 0.0}
	var left := float(insets.get("left", 0.0))
	var top := float(insets.get("top", 0.0))
	var right := float(insets.get("right", 0.0))
	var bottom := float(insets.get("bottom", 0.0))
	if OS.has_feature("mobile") and not _safe_area_reported:
		_safe_area_reported = true
		print("WARFIRE_SAFE_AREA scene=Replay viewport=%s window=%s safe=%s insets=%s" % [size, DisplayServer.window_get_size(), DisplayServer.get_display_safe_area(), insets])
	if top_panel != null:
		top_panel.offset_left = 12.0 + left
		top_panel.offset_top = 10.0 + top
		top_panel.offset_right = -252.0 - right
		top_panel.offset_bottom = 64.0 + top
	if bottom_panel != null:
		bottom_panel.offset_left = 12.0 + left
		bottom_panel.offset_right = -12.0 - right
		bottom_panel.offset_top = -170.0 - bottom
		bottom_panel.offset_bottom = -12.0 - bottom
	if minimap_panel != null:
		minimap_panel.offset_left = -232.0 - right
		minimap_panel.offset_top = 10.0 + top
		minimap_panel.offset_right = -12.0 - right
		minimap_panel.offset_bottom = 170.0 + top
	if status_label != null:
		status_label.offset_top = 70.0 + top
		status_label.offset_bottom = 106.0 + top

func _toggle_play() -> void:
	if playback == null or simulation == null:
		return
	if simulation.world.tick >= playback.max_tick:
		var errors := playback.seek_to_tick(0)
		if not errors.is_empty():
			_set_status("回放 Seek 失败：" + errors[0], UiTokens.COLOR_STATE_DANGER)
			return
		_sync_simulation()
		_refresh()
	_playing = not _playing
	_accumulator = 0.0
	_update_play_button()
	AudioManager.play_event("audio.ui.confirm" if _playing else "audio.ui.cancel", self)

func _cycle_speed() -> void:
	_speed_index = (_speed_index + 1) % SPEEDS.size()
	speed_button.text = "%d×" % int(SPEEDS[_speed_index])
	AudioManager.play_event("audio.ui.click", self)


func _on_seek_changed(value: float) -> void:
	if not _seeking or playback == null:
		return
	var target := int(value)
	var errors := playback.seek_to_tick(target)
	if errors.is_empty():
		_sync_simulation()
		_refresh()
	else:
		_set_status("回放 Seek 失败：" + errors[0], UiTokens.COLOR_STATE_DANGER)


func _on_seek_ended(_value_changed: bool) -> void:
	_seeking = false
	var errors := playback.seek_to_tick(int(seek_slider.value))
	if errors.is_empty():
		_sync_simulation()
		_refresh()
		AudioManager.play_event("audio.ui.toast", self)


func _refresh() -> void:
	if simulation == null or simulation.world == null:
		return
	var seconds := float(simulation.world.tick) / TICKS_PER_SECOND
	time_label.text = "%02d:%02d" % [int(seconds / 60), int(seconds) % 60]
	tick_label.text = "Tick %d / %d" % [simulation.world.tick, playback.max_tick]
	seek_slider.max_value = maxi(1, playback.max_tick)
	seek_slider.value = simulation.world.tick
	battlefield.queue_redraw()
	minimap.queue_redraw()

func _refresh_timeline() -> void:
	if playback == null:
		return
	var checkpoints: Array = playback.get_checkpoints()
	if timeline_ruler != null:
		timeline_ruler.call("configure", playback.max_tick, checkpoints)
	if checkpoint_strip == null or checkpoint_strip.get_child_count() > 0:
		return
	var shown_categories: Dictionary = {}
	var shown := 0
	for entry in checkpoints:
		if not entry is Dictionary or shown >= 6:
			break
		var label := str(entry.get("label", ""))
		var category := _checkpoint_category(label)
		if shown_categories.has(category):
			continue
		shown_categories[category] = true
		var badge := UiComponents.make_badge(_checkpoint_short_label(category), "neutral")
		badge.tooltip_text = "Tick %d · %s" % [int(entry.get("tick", 0)), label]
		checkpoint_strip.add_child(badge)
		shown += 1


func _checkpoint_category(label: String) -> String:
	if label == "match_start":
		return "start"
	if label.begins_with("age_researched:"):
		return "age"
	if label.begins_with("building_completed:"):
		return "building"
	if label == "main_base_destroyed":
		return "base"
	if label == "match_end":
		return "end"
	return "other"


func _checkpoint_short_label(category: String) -> String:
	match category:
		"start":
			return "开始"
		"age":
			return "升时代"
		"building":
			return "建筑完成"
		"base":
			return "主基地"
		"end":
			return "结束"
		_:
			return "检查点"

func _sync_simulation() -> void:
	if playback == null or playback.runner == null:
		return
	simulation = playback.runner
	if battlefield != null:
		battlefield.simulation = simulation
		battlefield.set_human_player(1, 1)
	if minimap != null:
		minimap.simulation = simulation
		minimap.set_human_player(1, 1)


func _update_play_button() -> void:
	if play_button == null:
		return
	play_button.text = "暂停" if _playing else "播放"


func _set_status(text: String, color: Color) -> void:
	status_label.text = text
	status_label.add_theme_color_override("font_color", color)
	status_label.add_theme_font_size_override("font_size", 17)

func _run_replay_qa() -> void:
	await get_tree().process_frame
	var failures: Array[String] = []
	var max_tick := int(playback.max_tick) if playback != null else 0
	if playback == null or simulation == null:
		failures.append("REPLAY_LOAD")
	if max_tick < 5:
		failures.append("REPLAY_TOO_SHORT")
	await _qa_capture("user://replay_qa_start.png", "REPLAY_START", failures)
	if playback != null and simulation != null:
		_toggle_play()
		await get_tree().create_timer(0.35).timeout
		if simulation.world.tick <= 0:
			failures.append("REPLAY_PLAY")
		_playing = false
		_update_play_button()
		_cycle_speed()
		_cycle_speed()
		if speed_button.text != "4×":
			failures.append("REPLAY_SPEED")
		var midpoint := maxi(0, int(max_tick / 2))
		var errors := playback.seek_to_tick(midpoint)
		if not errors.is_empty():
			failures.append("REPLAY_SEEK")
		else:
			_sync_simulation()
			_refresh()
			if simulation.world.tick != midpoint:
				failures.append("REPLAY_SEEK_TICK")
	await _qa_capture("user://replay_qa_mid.png", "REPLAY_MID", failures)
	var result_path := "user://replay_qa_result.json"
	var result_file := FileAccess.open(result_path, FileAccess.WRITE)
	if result_file == null:
		failures.append("REPLAY_RESULT_FILE")
	else:
		result_file.store_string(JSON.stringify({
			"ok": failures.is_empty(),
			"failures": failures,
			"max_tick": max_tick,
			"tick": simulation.world.tick,
			"speed": speed_button.text,
			"captures": {
				"start": "user://replay_qa_start.png",
				"mid": "user://replay_qa_mid.png",
			},
		}, "", true))
		result_file.close()
	if failures.is_empty():
		print("WARFIRE_REPLAY_QA_PASSED max_tick=%d tick=%d speed=%s" % [max_tick, simulation.world.tick, speed_button.text])
		_qa_exit(0)
	else:
		print("WARFIRE_REPLAY_QA_FAILED failures=%s" % ",".join(failures))
		_qa_exit(1)


func _qa_capture(path: String, label: String, failures: Array) -> void:
	await RenderingServer.frame_post_draw
	var image := get_viewport().get_texture().get_image()
	var error := image.save_png(path)
	if error != OK:
		failures.append("%s_SCREENSHOT_%d" % [label, error])


func _qa_exit(code: int) -> void:
	if OS.has_feature("ios") and OS.is_debug_build():
		OS.kill(OS.get_process_id())
	else:
		get_tree().quit(code)


func _exit_replay() -> void:
	AudioManager.play_event("audio.ui.cancel", self)
	AudioManager.stop_players(self)
	AudioManager.stop_loop_event("audio.ambient.battle")
	AudioManager.set_backgrounded(false)
	get_tree().change_scene_to_file("res://scenes/game/Battle.tscn")


func _exit_tree() -> void:
	AudioManager.stop_loop_event("audio.ambient.battle")


func _notification(what: int) -> void:
	if what == NOTIFICATION_APPLICATION_PAUSED:
		AudioManager.set_backgrounded(true)
	elif what == NOTIFICATION_APPLICATION_RESUMED:
		AudioManager.set_backgrounded(false)


func _show_fatal(text: String) -> void:
	var backdrop := ColorRect.new()
	backdrop.color = UiTokens.COLOR_BG_DEEP
	backdrop.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	add_child(backdrop)
	var center := CenterContainer.new()
	center.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	backdrop.add_child(center)
	var panel := UiComponents.make_plain_panel("dialog")
	panel.custom_minimum_size = Vector2(680.0, 260.0)
	center.add_child(panel)
	var margin := UiComponents.make_margin(UiTokens.SPACE_3XL, UiTokens.SPACE_XXL, UiTokens.SPACE_3XL, UiTokens.SPACE_XXL)
	panel.add_child(margin)
	var label := UiComponents.make_label(text, "danger", 20)
	label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	margin.add_child(label)

func _hud_label(parent: Container, text: String, color: Color = UiTokens.COLOR_TEXT_PRIMARY, font_size: int = 18) -> Label:
	var label := UiComponents.make_label(text, "body", font_size)
	label.add_theme_color_override("font_color", color)
	parent.add_child(label)
	return label
