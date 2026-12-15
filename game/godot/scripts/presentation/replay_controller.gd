class_name WarfireReplayController
extends Control

const TICKS_PER_SECOND := 20.0
const SPEEDS := [1.0, 2.0, 4.0]
const DEFAULT_REPLAY_PATH := "user://local_match_replay.json"
const ACCUMULATOR_EPSILON := 0.000001
const SafeArea = preload("res://scripts/presentation/safe_area.gd")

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
var theme_font: Font
var _playing := false
var _speed_index := 0
var _seeking := false
var _accumulator := 0.0
var _safe_area_reported := false


func _ready() -> void:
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
	_set_status("回放已加载，点击播放或拖动进度", Color(0.90, 0.82, 0.58))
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
			_set_status("回放中断：" + errors[0], Color(1.0, 0.45, 0.34))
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
	theme_font = load("res://assets/fonts/WarfireUI-Regular.ttf") as Font
	if theme_font == null:
		theme_font = ThemeDB.fallback_font
	var theme := Theme.new()
	theme.default_font = theme_font
	theme.default_font_size = 18
	self.theme = theme


func _build_layout() -> void:
	var background := ColorRect.new()
	background.color = Color(0.04, 0.045, 0.04)
	background.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	add_child(background)

	battlefield = WarfireBattlefieldView.new()
	battlefield.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	add_child(battlefield)
	battlefield.configure(simulation, 1, input_modes)

	var top := _panel(Color(0.055, 0.065, 0.055, 0.95), Color(0.46, 0.38, 0.22, 0.9))
	top_panel = top
	top.anchor_right = 1.0
	top.offset_left = 12
	top.offset_top = 10
	top.offset_right = -252
	top.offset_bottom = 62
	add_child(top)
	var top_margin := _margin(12, 8, 12, 8)
	top.add_child(top_margin)
	var top_bar := HBoxContainer.new()
	top_bar.add_theme_constant_override("separation", 18)
	top_margin.add_child(top_bar)
	_hud_label(top_bar, "战斗回放", Color(0.98, 0.82, 0.38))
	time_label = _hud_label(top_bar, "00:00", Color(0.80, 0.86, 0.95))
	tick_label = _hud_label(top_bar, "Tick 0", Color(0.74, 0.74, 0.68))
	var spacer := Control.new()
	spacer.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	top_bar.add_child(spacer)
	var exit := _button("返回战场")
	exit.custom_minimum_size = Vector2(112, 40)
	exit.pressed.connect(_exit_replay)
	top_bar.add_child(exit)

	status_label = Label.new()
	status_label.anchor_left = 0.5
	status_label.anchor_right = 0.5
	status_label.offset_left = -420
	status_label.offset_right = 420
	status_label.offset_top = 68
	status_label.offset_bottom = 104
	status_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	status_label.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	add_child(status_label)

	var bottom := _panel(Color(0.045, 0.052, 0.045, 0.98), Color(0.56, 0.46, 0.25, 0.9))
	bottom_panel = bottom
	bottom.anchor_top = 1.0
	bottom.anchor_right = 1.0
	bottom.anchor_bottom = 1.0
	bottom.offset_left = 12
	bottom.offset_right = -12
	bottom.offset_top = -86
	bottom.offset_bottom = -12
	add_child(bottom)
	var bottom_margin := _margin(10, 8, 10, 8)
	bottom.add_child(bottom_margin)
	var bottom_bar := HBoxContainer.new()
	bottom_bar.add_theme_constant_override("separation", 10)
	bottom_margin.add_child(bottom_bar)
	play_button = _button("播放")
	play_button.custom_minimum_size = Vector2(92, 48)
	play_button.pressed.connect(_toggle_play)
	bottom_bar.add_child(play_button)
	speed_button = _button("1×")
	speed_button.custom_minimum_size = Vector2(66, 48)
	speed_button.pressed.connect(_cycle_speed)
	bottom_bar.add_child(speed_button)
	seek_slider = HSlider.new()
	seek_slider.min_value = 0
	seek_slider.max_value = maxi(1, playback.max_tick)
	seek_slider.step = 1
	seek_slider.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	seek_slider.value_changed.connect(_on_seek_changed)
	seek_slider.drag_started.connect(func() -> void: _seeking = true)
	seek_slider.drag_ended.connect(_on_seek_ended)
	bottom_bar.add_child(seek_slider)

	minimap = WarfireMinimapView.new()
	minimap.custom_minimum_size = Vector2(200, 118)
	minimap.set_anchors_and_offsets_preset(Control.PRESET_TOP_RIGHT)
	minimap.offset_left = -224
	minimap.offset_top = 74
	minimap.offset_right = -14
	minimap.offset_bottom = 192
	add_child(minimap)
	minimap.configure(simulation, 1)
	resized.connect(_apply_safe_area_layout)
	_apply_safe_area_layout()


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
		top_panel.offset_bottom = 62.0 + top
	if bottom_panel != null:
		bottom_panel.offset_left = 12.0 + left
		bottom_panel.offset_right = -12.0 - right
		bottom_panel.offset_top = -86.0 - bottom
		bottom_panel.offset_bottom = -12.0 - bottom
	if minimap != null:
		minimap.offset_left = -224.0 - right
		minimap.offset_top = 74.0 + top
		minimap.offset_right = -14.0 - right
		minimap.offset_bottom = 192.0 + top
	if status_label != null:
		status_label.offset_top = 68.0 + top
		status_label.offset_bottom = 104.0 + top


func _toggle_play() -> void:
	if playback == null or simulation == null:
		return
	if simulation.world.tick >= playback.max_tick:
		playback.seek_to_tick(0)
	_playing = not _playing
	_accumulator = 0.0
	_update_play_button()


func _cycle_speed() -> void:
	_speed_index = (_speed_index + 1) % SPEEDS.size()
	speed_button.text = "%d×" % int(SPEEDS[_speed_index])


func _on_seek_changed(value: float) -> void:
	if not _seeking or playback == null:
		return
	var target := int(value)
	var errors := playback.seek_to_tick(target)
	if errors.is_empty():
		_sync_simulation()
		_refresh()
	else:
		_set_status("回放 Seek 失败：" + errors[0], Color(1.0, 0.45, 0.34))


func _on_seek_ended(_value_changed: bool) -> void:
	_seeking = false
	var errors := playback.seek_to_tick(int(seek_slider.value))
	if errors.is_empty():
		_sync_simulation()
		_refresh()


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
	status_label.add_theme_font_size_override("font_size", 18)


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
	get_tree().change_scene_to_file("res://scenes/game/Battle.tscn")


func _show_fatal(text: String) -> void:
	var color := ColorRect.new()
	color.color = Color(0.08, 0.04, 0.04)
	color.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	add_child(color)
	var label := Label.new()
	label.text = text
	label.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	label.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	label.add_theme_color_override("font_color", Color(1.0, 0.66, 0.54))
	color.add_child(label)


func _panel(bg: Color, border: Color) -> PanelContainer:
	var panel := PanelContainer.new()
	var style := StyleBoxFlat.new()
	style.bg_color = bg
	style.border_color = border
	style.set_border_width_all(1)
	style.set_corner_radius_all(12)
	panel.add_theme_stylebox_override("panel", style)
	return panel


func _button(text: String) -> Button:
	var button := Button.new()
	button.text = text
	button.focus_mode = Control.FOCUS_NONE
	var normal := StyleBoxFlat.new()
	normal.bg_color = Color(0.13, 0.15, 0.12)
	normal.border_color = Color(0.53, 0.45, 0.28)
	normal.set_border_width_all(1)
	normal.set_corner_radius_all(10)
	normal.content_margin_left = 12
	normal.content_margin_right = 12
	normal.content_margin_top = 8
	normal.content_margin_bottom = 8
	var hover := normal.duplicate() as StyleBoxFlat
	hover.bg_color = Color(0.19, 0.21, 0.15)
	hover.border_color = Color(0.88, 0.70, 0.33)
	button.add_theme_stylebox_override("normal", normal)
	button.add_theme_stylebox_override("hover", hover)
	button.add_theme_stylebox_override("pressed", hover)
	button.add_theme_color_override("font_color", Color(0.92, 0.89, 0.78))
	button.add_theme_color_override("font_hover_color", Color(1.0, 0.91, 0.60))
	return button


func _hud_label(parent: Container, text: String, color: Color) -> Label:
	var label := Label.new()
	label.text = text
	label.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	label.add_theme_color_override("font_color", color)
	label.add_theme_font_size_override("font_size", 18)
	parent.add_child(label)
	return label


func _margin(left: int, top: int, right: int, bottom: int) -> MarginContainer:
	var margin := MarginContainer.new()
	margin.add_theme_constant_override("margin_left", left)
	margin.add_theme_constant_override("margin_top", top)
	margin.add_theme_constant_override("margin_right", right)
	margin.add_theme_constant_override("margin_bottom", bottom)
	return margin
