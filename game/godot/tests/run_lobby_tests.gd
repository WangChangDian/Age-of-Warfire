extends SceneTree

const UiTokens = preload("res://scripts/ui/ui_tokens.gd")
const AudioManager = preload("res://scripts/audio/audio_manager.gd")

const BOOT_SCENE := "res://scenes/boot/Boot.tscn"

var checks: int = 0
var failures: Array[String] = []
var _settings_abs := ""
var _had_previous_settings := false
var _previous_settings := ""
var _audio_settings_abs := ""
var _had_previous_audio_settings := false
var _previous_audio_settings := ""
var _had_network_session := false
var _previous_network_session := ""


func _initialize() -> void:
	call_deferred("_run")


func _run() -> void:
	_backup_settings()
	_backup_audio_settings()
	_backup_network_session()
	var settings_file := FileAccess.open(WarfireUserSettings.SETTINGS_PATH, FileAccess.WRITE)
	if settings_file != null:
		settings_file.store_string(JSON.stringify({"ai_difficulty": "easy"}, "", true))
		settings_file.close()

	var change_error := change_scene_to_file(BOOT_SCENE)
	for wave in [-3.0, 0.0, 2.5]:
		var flag_poly := WarfireBootBackdrop.flag_polygon(Vector2(100.0, 100.0), 44.0, wave)
		_check(Geometry2D.triangulate_polygon(flag_poly).size() > 0, "boot backdrop flag polygon triangulates at wave %.1f" % wave)

	_check(change_error == OK, "lobby scene loads")
	await process_frame
	await process_frame
	await process_frame

	var boot := current_scene as WarfireBoot
	_check(boot != null, "lobby is the active scene")
	if boot == null:
		_finish()
		return

	for _frame in range(5):
		await process_frame
	_check(current_scene == boot, "lobby does not auto-enter battle")
	_check(boot.title_label.text == WarfireBoot.TITLE_TEXT, "lobby shows Chinese title")
	_check(boot.english_title_label.text == WarfireBoot.ENGLISH_TITLE_TEXT, "lobby shows English title")
	_check("标准发展战" in boot.subtitle_label.text, "lobby shows subtitle")
	_check(WarfireBoot.APP_VERSION in boot.top_version_label.text, "top bar shows current version")
	_check(boot.version_label.text == WarfireBoot.VERSION_TAG_TEXT, "hero shows build stage without repeating version")
	_check(WarfireBoot.APP_VERSION not in boot.version_label.text, "hero does not duplicate version text")
	_check(boot.mode_label.text == WarfireBoot.HERO_TAGLINE_TEXT, "hero shows a distinct feature tagline")
	_check(boot.mode_label.text != boot.mode_hint_label.text, "hero and mode hint do not duplicate each other")
	_check(boot.enter_button.text == WarfireBoot.ENTER_BATTLE_TEXT, "lobby has enter-game button")
	_check(boot.exit_app_button.text == WarfireBoot.EXIT_APP_TEXT, "lobby has exit-app button")
	_check(boot.difficulty_buttons.size() == 3, "lobby exposes three AI difficulties")
	_check(boot.difficulty_row.get_child_count() == 3, "lobby renders exactly one button per AI difficulty")
	_check(boot.difficulty_heading_label.text == WarfireBoot.DIFFICULTY_HEADING_TEXT, "lobby difficulty heading is exact")
	_check(boot.ai_difficulty == "easy", "lobby loads persisted difficulty")
	_check("发展较慢" in boot.difficulty_note_label.text, "difficulty description follows persisted setting")
	_check(boot.get_node_or_null("Backdrop") != null and boot._backdrop != null, "lobby exposes procedural backdrop")
	_check(boot.get_node("Background").visible == false, "legacy flat background is replaced by backdrop")
	_check(boot.profile_entry_button != null and boot.profile_entry_label != null and not boot.profile_entry_label.text.is_empty(), "lobby exposes profile identity entry")
	_check(boot.profile_entry_button.custom_minimum_size.y >= UiTokens.TOUCH_MIN_SIZE, "profile entry meets touch target")
	_check(boot.settings_button != null and boot.settings_button.custom_minimum_size.y >= UiTokens.TOUCH_MIN_SIZE, "lobby exposes settings entry")
	_check(boot.mode_hint_label.text == WarfireBoot.MODE_TEXT, "lobby explains the default single-player mode")
	_check(WarfireBoot.is_compact_viewport(Vector2(960, 540)), "small landscape viewport selects compact layout")
	_check(not WarfireBoot.is_compact_viewport(Vector2(1280, 720)), "reference landscape viewport stays standard layout")
	var easy_card: Button = boot.difficulty_buttons["easy"]
	var easy_description := easy_card.get("description_label") as Label
	var easy_bars: Array = easy_card.get("difficulty_bars")
	_check(easy_description != null and easy_description.text == str(WarfireBoot.DIFFICULTY_OPTIONS[0][2]), "difficulty cards show their descriptions")
	_check(int(easy_card.get("difficulty_level")) == 1 and easy_bars.size() == 3, "difficulty cards expose difficulty bars")
	_check(easy_card.custom_minimum_size.y >= UiTokens.TOUCH_MIN_SIZE, "difficulty cards meet touch target")
	_check(not paused, "lobby keeps the scene tree running")
	_check(not AudioServer.is_bus_mute(0), "lobby keeps audio unmuted")

	boot.difficulty_buttons["hard"].emit_signal("pressed")
	_check(boot.ai_difficulty == "hard", "difficulty button updates selection")
	_check((boot.difficulty_buttons["hard"] as Button).button_pressed, "selected difficulty card is visually pressed")
	_check(not (boot.difficulty_buttons["normal"] as Button).button_pressed, "non-selected difficulty card is released")
	_check(WarfireUserSettings.ai_difficulty == "hard", "difficulty button updates user settings")
	var saved: Variant = JSON.parse_string(FileAccess.get_file_as_string(WarfireUserSettings.SETTINGS_PATH))
	_check(saved is Dictionary and str(saved.get("ai_difficulty", "")) == "hard", "difficulty writes settings.json")
	_check("扩军" in boot.difficulty_note_label.text, "difficulty description updates immediately")
	boot.difficulty_buttons["normal"].emit_signal("pressed")
	_check((boot.difficulty_buttons["normal"] as Button).button_pressed, "normal difficulty restores selected card")

	_check(WarfireBoot.should_show_exit_button("Android", true), "Android shows lobby exit button")
	_check(WarfireBoot.should_show_exit_button("Windows", false), "desktop shows lobby exit button")
	_check(WarfireBoot.should_show_exit_button("iOS", true, true), "iOS debug QA shows lobby exit button")
	_check(not WarfireBoot.should_show_exit_button("iOS", false, true), "iOS release hides lobby exit button")
	_check(WarfireBoot.exit_action_for("Android", true) == "quit", "Android lobby exit quits the app")
	_check(WarfireBoot.exit_action_for("iOS", true) == "kill", "iOS debug QA exit uses debug kill path")
	_check(WarfireBoot.exit_action_for("iOS", false) == "disabled", "iOS release exit is disabled")
	_check(not boot.exit_confirm_overlay.visible, "exit confirmation starts hidden")
	_check(boot.exit_confirm_overlay.mouse_filter == Control.MOUSE_FILTER_STOP, "exit confirmation blocks lobby input")
	_check(boot.exit_confirm_title_label.text == WarfireBoot.EXIT_CONFIRM_TITLE_TEXT, "exit confirmation title is exact")
	_check(boot.exit_confirm_message_label.text == WarfireBoot.EXIT_CONFIRM_MESSAGE_TEXT, "exit confirmation message is exact")
	_check(boot.cancel_exit_button.text == WarfireBoot.EXIT_CONFIRM_CANCEL_TEXT, "exit confirmation exposes cancel")
	_check(boot.confirm_exit_button.text == WarfireBoot.EXIT_CONFIRM_CONFIRM_TEXT, "exit confirmation exposes confirm")
	_check(boot.exit_app_button.pressed.is_connected(Callable(boot, "_on_exit_app_pressed")), "exit App button opens confirmation handler")
	_check(boot.cancel_exit_button.pressed.is_connected(Callable(boot, "_on_cancel_exit_pressed")), "cancel button is wired to confirmation cancel")
	_check(boot.confirm_exit_button.pressed.is_connected(Callable(boot, "_on_confirm_exit_pressed")), "confirm button is wired to exit handler")

	boot.exit_app_button.emit_signal("pressed")
	_check(boot.exit_confirm_overlay.visible, "exit App opens confirmation instead of quitting immediately")
	_check(boot._exit_confirmation_open, "confirmation state is open")
	_check(not boot._exit_requested, "opening confirmation does not request exit")
	_check(boot.enter_button.disabled and boot.exit_app_button.disabled, "confirmation disables lobby controls")
	for difficulty_button in boot.difficulty_buttons.values():
		_check((difficulty_button as Button).disabled, "confirmation disables difficulty buttons")
	boot.exit_app_button.emit_signal("pressed")
	_check(boot.exit_confirm_overlay.visible, "repeated exit tap does not bypass confirmation")
	boot.enter_button.emit_signal("pressed")
	await process_frame
	_check(current_scene == boot, "enter handler cannot bypass open confirmation")

	boot.cancel_exit_button.emit_signal("pressed")
	_check(not boot.exit_confirm_overlay.visible, "cancel hides exit confirmation")
	_check(not boot._exit_confirmation_open, "cancel clears confirmation state")
	_check(not boot.enter_button.disabled and not boot.exit_app_button.disabled, "cancel re-enables lobby buttons")
	_check(current_scene == boot, "cancel stays in lobby")

	boot.exit_app_button.emit_signal("pressed")
	var cancel_event := InputEventAction.new()
	cancel_event.action = "ui_cancel"
	cancel_event.pressed = true
	boot._unhandled_input(cancel_event)
	_check(not boot.exit_confirm_overlay.visible, "ui_cancel cancels exit confirmation")

	boot.exit_app_button.emit_signal("pressed")
	boot._notification(Node.NOTIFICATION_WM_GO_BACK_REQUEST)
	_check(not boot.exit_confirm_overlay.visible, "Android Back notification cancels exit confirmation")

	_check(not boot.settings_overlay.visible and not boot._settings_open, "settings panel starts hidden")
	_check(boot.settings_sliders.size() == 4, "settings panel defines four audio bus sliders")
	_check(boot.settings_mute_toggle != null and boot.settings_reduce_motion_toggle != null, "settings panel defines mute and reduce-motion toggles")
	_check(boot.settings_quality_buttons.size() == 3, "settings panel defines three quality tiers")
	boot.settings_button.emit_signal("pressed")
	_check(boot.settings_overlay.visible and boot._settings_open, "settings entry opens the real settings panel")
	_check(boot.settings_title_label.text == WarfireBoot.SETTINGS_TITLE_TEXT, "settings title is clear")
	_check(boot.settings_message_label.text == WarfireBoot.SETTINGS_SUBTITLE_TEXT, "settings subtitle explains immediate autosave")
	_check(boot.settings_audio_status_label != null and "正常" in boot.settings_audio_status_label.text, "settings panel exposes current audio output status")
	_check(boot.settings_back_button.text == WarfireBoot.SETTINGS_BACK_TEXT, "settings panel has return action")
	_check(boot.enter_button.disabled and boot.settings_button.disabled and boot.profile_entry_button.disabled, "settings blocks lobby and utility controls")
	_check(boot.settings_overlay.mouse_filter == Control.MOUSE_FILTER_STOP, "settings overlay blocks underlying input")
	for key in ["master", "music", "sfx", "ambient"]:
		var slider := boot.settings_sliders.get(key, null) as HSlider
		_check(slider != null and is_equal_approx(slider.min_value, 0.0) and is_equal_approx(slider.max_value, 1.0), "volume slider uses 0..1 range: %s" % key)
		_check(slider != null and is_equal_approx(slider.step, 0.05), "volume slider uses 5%% steps: %s" % key)
	_check(boot.settings_quality_buttons.has("low") and boot.settings_quality_buttons.has("medium") and boot.settings_quality_buttons.has("high"), "quality buttons expose Low/Medium/High tiers")
	var master_slider := boot.settings_sliders["master"] as HSlider
	var persisted_master_before := float(AudioManager.load_settings().get("master", 0.0))
	master_slider.set_value_no_signal(0.4)
	master_slider.emit_signal("value_changed", 0.4)
	_check((boot.settings_value_labels["master"] as Label).text == "40%", "master slider updates percentage label")
	_check(absf(AudioServer.get_bus_volume_db(0) - linear_to_db(0.4)) < 0.1, "master slider previews immediately on Master bus")
	_check(is_equal_approx(float(AudioManager.load_settings().get("master", 0.0)), persisted_master_before), "master slider drag preview does not write disk")
	master_slider.emit_signal("drag_ended", true)
	_check(is_equal_approx(float(AudioManager.load_settings().get("master", 0.0)), 0.4), "master slider persists when drag ends")
	boot.settings_mute_toggle.set_pressed_no_signal(true)
	boot.settings_mute_toggle.emit_signal("toggled", true)
	_check(bool(AudioManager.load_settings().get("muted", false)), "mute toggle persists")
	_check(AudioServer.is_bus_mute(0), "mute toggle applies immediately")
	_check("已静音" in boot.settings_audio_status_label.text, "settings audio status makes mute state explicit")
	boot.settings_reduce_motion_toggle.set_pressed_no_signal(true)
	boot.settings_reduce_motion_toggle.emit_signal("toggled", true)
	_check(bool(AudioManager.load_settings().get("reduce_motion", false)), "reduce-motion toggle persists")
	_check(boot._backdrop != null and not bool(boot._backdrop.get("motion_enabled")), "reduce-motion disables backdrop motion")
	var low_quality_button := boot.settings_quality_buttons["low"] as Button
	low_quality_button.emit_signal("pressed")
	_check(str(AudioManager.load_settings().get("quality", "")) == "low", "quality selection persists")
	_check(low_quality_button.button_pressed, "quality selection updates toggle state")
	boot.settings_button.emit_signal("pressed")
	_check(boot._settings_open and boot.settings_overlay.visible, "repeated settings tap does not bypass open panel")
	boot.settings_back_button.emit_signal("pressed")
	_check(not boot.settings_overlay.visible and not boot._settings_open, "settings return button closes panel")
	_check(not boot.enter_button.disabled and not boot.settings_button.disabled and not boot.profile_entry_button.disabled, "closing settings restores lobby controls")
	_check(bool(AudioManager.load_settings().get("muted", false)), "closing settings keeps saved mute state")
	boot.settings_button.emit_signal("pressed")
	_check(is_equal_approx((boot.settings_sliders["master"] as HSlider).value, 0.4), "reopening settings loads saved master volume")
	_check(boot.settings_mute_toggle.button_pressed, "reopening settings loads saved mute state")
	var music_slider := boot.settings_sliders["music"] as HSlider
	music_slider.set_value_no_signal(0.65)
	music_slider.emit_signal("value_changed", 0.65)
	_check(not is_equal_approx(float(AudioManager.load_settings().get("music", 0.0)), 0.65), "slider preview stays unsaved until drag end or close")
	var settings_cancel_event := InputEventAction.new()
	settings_cancel_event.action = "ui_cancel"
	settings_cancel_event.pressed = true
	boot._unhandled_input(settings_cancel_event)
	_check(not boot._settings_open and not boot.settings_overlay.visible, "ui_cancel closes settings panel")
	_check(is_equal_approx(float(AudioManager.load_settings().get("music", 0.0)), 0.65), "ui_cancel close persists pending slider value")
	boot.settings_button.emit_signal("pressed")
	var sfx_slider := boot.settings_sliders["sfx"] as HSlider
	sfx_slider.set_value_no_signal(0.7)
	sfx_slider.emit_signal("value_changed", 0.7)
	boot._notification(Node.NOTIFICATION_WM_GO_BACK_REQUEST)
	_check(not boot._settings_open and not boot.settings_overlay.visible, "Android Back closes settings panel")
	_check(is_equal_approx(float(AudioManager.load_settings().get("sfx", 0.0)), 0.7), "Android Back close persists pending slider value")
	boot.settings_button.emit_signal("pressed")
	boot.settings_mute_toggle.set_pressed_no_signal(false)
	boot.settings_mute_toggle.emit_signal("toggled", false)
	_check(not bool(AudioManager.load_settings().get("muted", true)), "mute toggle can unmute and persist")
	_check(not AudioServer.is_bus_mute(0), "unmuting restores Master output")
	_check("正常" in boot.settings_audio_status_label.text, "settings audio status clears mute indication")
	boot.settings_back_button.emit_signal("pressed")

	boot.exit_app_button.visible = false
	boot._on_exit_app_pressed()
	_check(not boot.exit_confirm_overlay.visible, "hidden iOS release exit button does not open confirmation")
	boot.exit_app_button.visible = true
	boot._set_lobby_input_disabled(false)

	var residual_session := FileAccess.open(WarfireBattleSessionConfig.USER_SESSION_PATH, FileAccess.WRITE)
	if residual_session != null:
		residual_session.store_string(JSON.stringify({
			"match_id": "stale-match",
			"map_id": "map.warfire_crossroads",
			"server_host": "127.0.0.1",
			"server_port": 17777,
			"join_ticket": "stale-ticket",
		}, "", true))
		residual_session.close()
	boot.difficulty_buttons["hard"].emit_signal("pressed")
	_check(WarfireUserSettings.ai_difficulty == "hard", "hard difficulty persists before entering Battle")
	boot.enter_button.emit_signal("pressed")
	await process_frame
	await process_frame
	await process_frame
	var battle := current_scene as WarfireBattleController
	_check(battle != null, "enter button opens Battle")
	if battle == null:
		_finish()
		return
	_check(not battle.is_network_mode, "single entry ignores residual saved network session")
	_check(not FileAccess.file_exists(WarfireBattleSessionConfig.USER_SESSION_PATH), "single entry clears residual saved network session")
	_check(battle.ready_overlay.visible, "Battle starts in its ready overlay")
	_check(absf(AudioServer.get_bus_volume_db(0) - linear_to_db(0.4)) < 0.1, "Battle reapplies lobby audio volume")
	_check(not AudioServer.is_bus_mute(0), "Battle preserves unmuted lobby preference")
	_check(AudioManager.quality_tier() == "low", "Battle reads persisted quality tier")
	_check(battle.ai_difficulty == "hard", "Battle reads the lobby-persisted hard difficulty")
	_check(battle.ai.decision_interval == 30, "Battle applies the lobby-selected AI profile")
	_check(battle.ready_subtitle_label.text.contains("强硬"), "ready overlay shows read-only lobby difficulty")
	var ready_difficulty_choices := 0
	for ready_button in battle.ready_overlay.find_children("*", "Button", true, false):
		var button_text := (ready_button as Button).text.strip_edges()
		if button_text in ["轻松", "标准", "强硬"]:
			ready_difficulty_choices += 1
	_check(ready_difficulty_choices == 0, "ready overlay has no duplicate AI difficulty selectors")
	_check(battle.top_exit_button.pressed.is_connected(Callable(battle, "_exit_game")), "top exit returns to lobby")
	_check(battle.ready_exit_button.pressed.is_connected(Callable(battle, "_exit_game")), "ready exit returns to lobby")
	_check(battle.pause_exit_button.pressed.is_connected(Callable(battle, "_exit_game")), "pause exit returns to lobby")
	_check(battle.match_exit_button.pressed.is_connected(Callable(battle, "_exit_game")), "match exit returns to lobby")

	battle._handle_back_request()
	await process_frame
	await process_frame
	await process_frame
	boot = current_scene as WarfireBoot
	_check(boot != null, "Back from ready overlay returns to Godot lobby")
	_check(not paused and not AudioServer.is_bus_mute(0), "returned lobby is unpaused and audible")
	if boot == null:
		_finish()
		return

	boot.enter_button.emit_signal("pressed")
	await process_frame
	await process_frame
	await process_frame
	battle = current_scene as WarfireBattleController
	_check(battle != null, "second enter opens a fresh Battle")
	if battle == null:
		_finish()
		return
	battle._start_battle()
	_check(battle.simulation_started, "second Battle starts")
	battle._set_game_paused(true)
	_check(battle.game_paused and battle.pause_overlay.visible, "Battle can be paused before exit")

	var audio := AudioStreamPlayer.new()
	audio.stream = AudioStreamGenerator.new()
	battle.add_child(audio)
	audio.play()
	_check(audio.playing, "test audio starts in Battle")
	battle._stop_scene_audio()
	_check(not audio.playing, "Battle audio cleanup stops scene audio")
	audio.play()
	paused = true
	var muted_settings := AudioManager.load_settings()
	muted_settings["muted"] = true
	AudioManager.save_settings(muted_settings)
	AudioManager.apply_settings(muted_settings)
	_check(AudioServer.is_bus_mute(0), "saved user mute applies before leaving Battle")
	var battle_ref: WeakRef = weakref(battle)
	battle._exit_game()
	await process_frame
	await process_frame
	await process_frame
	_check(current_scene is WarfireBoot, "in-match exit switches to Godot lobby")
	_check(not paused, "in-match exit restores scene tree")
	_check(AudioServer.is_bus_mute(0), "in-match exit preserves persisted user mute")
	_check(bool(AudioManager.load_settings().get("muted", false)), "lobby reload keeps saved mute preference")
	_check(battle_ref.get_ref() == null, "in-match exit disposes the old Battle scene")

	_restore_settings()
	_restore_audio_settings()
	_restore_network_session()
	_finish()


func _backup_settings() -> void:
	_settings_abs = ProjectSettings.globalize_path(WarfireUserSettings.SETTINGS_PATH)
	_had_previous_settings = FileAccess.file_exists(WarfireUserSettings.SETTINGS_PATH)
	if _had_previous_settings:
		_previous_settings = FileAccess.get_file_as_string(WarfireUserSettings.SETTINGS_PATH)


func _backup_audio_settings() -> void:
	_audio_settings_abs = ProjectSettings.globalize_path(AudioManager.SETTINGS_PATH)
	_had_previous_audio_settings = FileAccess.file_exists(AudioManager.SETTINGS_PATH)
	if _had_previous_audio_settings:
		_previous_audio_settings = FileAccess.get_file_as_string(AudioManager.SETTINGS_PATH)
	AudioManager.save_settings(AudioManager.default_settings())
	AudioManager.apply_settings(AudioManager.default_settings())


func _restore_audio_settings() -> void:
	if _had_previous_audio_settings:
		var file := FileAccess.open(AudioManager.SETTINGS_PATH, FileAccess.WRITE)
		if file != null:
			file.store_string(_previous_audio_settings)
			file.close()
	elif not _audio_settings_abs.is_empty():
		DirAccess.remove_absolute(_audio_settings_abs)
	AudioManager.apply_settings()
	AudioManager.set_backgrounded(false)


func _backup_network_session() -> void:
	_had_network_session = FileAccess.file_exists(WarfireBattleSessionConfig.USER_SESSION_PATH)
	if _had_network_session:
		_previous_network_session = FileAccess.get_file_as_string(WarfireBattleSessionConfig.USER_SESSION_PATH)
	WarfireBattleSessionConfig.clear_user_session()


func _restore_network_session() -> void:
	WarfireBattleSessionConfig.clear_user_session()
	if _had_network_session:
		var file := FileAccess.open(WarfireBattleSessionConfig.USER_SESSION_PATH, FileAccess.WRITE)
		if file != null:
			file.store_string(_previous_network_session)
			file.close()


func _restore_settings() -> void:
	if _had_previous_settings:
		var file := FileAccess.open(WarfireUserSettings.SETTINGS_PATH, FileAccess.WRITE)
		if file != null:
			file.store_string(_previous_settings)
			file.close()
	elif not _settings_abs.is_empty():
		DirAccess.remove_absolute(_settings_abs)
	WarfireUserSettings.load_settings()


func _check(condition: bool, message: String) -> void:
	checks += 1
	if not condition:
		failures.append(message)


func _finish() -> void:
	paused = false
	AudioManager.apply_settings(AudioManager.default_settings())
	if failures.is_empty():
		print("LOBBY TESTS PASSED: %d checks" % checks)
		quit(0)
	else:
		print("LOBBY TESTS FAILED: %d/%d checks failed" % [failures.size(), checks])
		for failure in failures:
			print(" - ", failure)
		quit(1)
