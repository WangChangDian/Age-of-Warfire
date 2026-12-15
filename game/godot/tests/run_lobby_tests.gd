extends SceneTree

const BOOT_SCENE := "res://scenes/boot/Boot.tscn"

var checks: int = 0
var failures: Array[String] = []
var _settings_abs := ""
var _had_previous_settings := false
var _previous_settings := ""


func _initialize() -> void:
	call_deferred("_run")


func _run() -> void:
	_backup_settings()
	var settings_file := FileAccess.open(WarfireUserSettings.SETTINGS_PATH, FileAccess.WRITE)
	if settings_file != null:
		settings_file.store_string(JSON.stringify({"ai_difficulty": "easy"}, "", true))
		settings_file.close()

	var change_error := change_scene_to_file(BOOT_SCENE)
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
	_check(WarfireBoot.APP_VERSION in boot.version_label.text, "lobby shows version")
	_check(boot.enter_button.text == WarfireBoot.ENTER_BATTLE_TEXT, "lobby has enter-game button")
	_check(boot.exit_app_button.text == WarfireBoot.EXIT_APP_TEXT, "lobby has exit-app button")
	_check(boot.difficulty_buttons.size() == 3, "lobby exposes three AI difficulties")
	_check(boot.difficulty_row.get_child_count() == 3, "lobby renders exactly one button per AI difficulty")
	_check(boot.difficulty_heading_label.text == WarfireBoot.DIFFICULTY_HEADING_TEXT, "lobby difficulty heading is exact")
	_check(boot.ai_difficulty == "easy", "lobby loads persisted difficulty")
	_check("发展较慢" in boot.difficulty_note_label.text, "difficulty description follows persisted setting")
	_check(not paused, "lobby keeps the scene tree running")
	_check(not AudioServer.is_bus_mute(0), "lobby keeps audio unmuted")

	boot.difficulty_buttons["hard"].emit_signal("pressed")
	_check(boot.ai_difficulty == "hard", "difficulty button updates selection")
	_check(WarfireUserSettings.ai_difficulty == "hard", "difficulty button updates user settings")
	var saved: Variant = JSON.parse_string(FileAccess.get_file_as_string(WarfireUserSettings.SETTINGS_PATH))
	_check(saved is Dictionary and str(saved.get("ai_difficulty", "")) == "hard", "difficulty writes settings.json")
	_check("扩军" in boot.difficulty_note_label.text, "difficulty description updates immediately")
	boot.difficulty_buttons["normal"].emit_signal("pressed")

	_check(WarfireBoot.should_show_exit_button("Android", true), "Android shows lobby exit button")
	_check(WarfireBoot.should_show_exit_button("Windows", false), "desktop shows lobby exit button")
	_check(WarfireBoot.should_show_exit_button("iOS", true, true), "iOS debug QA shows lobby exit button")
	_check(not WarfireBoot.should_show_exit_button("iOS", false, true), "iOS release hides lobby exit button")
	_check(WarfireBoot.exit_action_for("Android", true) == "quit", "Android lobby exit quits the app")
	_check(WarfireBoot.exit_action_for("iOS", true) == "kill", "iOS debug QA exit uses debug kill path")
	_check(WarfireBoot.exit_action_for("iOS", false) == "disabled", "iOS release exit is disabled")

	boot.enter_button.emit_signal("pressed")
	await process_frame
	await process_frame
	await process_frame
	var battle := current_scene as WarfireBattleController
	_check(battle != null, "enter button opens Battle")
	if battle == null:
		_finish()
		return
	_check(battle.ready_overlay.visible, "Battle starts in its ready overlay")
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
	AudioServer.set_bus_mute(0, true)
	var battle_ref: WeakRef = weakref(battle)
	battle._exit_game()
	await process_frame
	await process_frame
	await process_frame
	_check(current_scene is WarfireBoot, "in-match exit switches to Godot lobby")
	_check(not paused, "in-match exit restores scene tree")
	_check(not AudioServer.is_bus_mute(0), "in-match exit unmutes the audio bus")
	_check(battle_ref.get_ref() == null, "in-match exit disposes the old Battle scene")

	_restore_settings()
	_finish()


func _backup_settings() -> void:
	_settings_abs = ProjectSettings.globalize_path(WarfireUserSettings.SETTINGS_PATH)
	_had_previous_settings = FileAccess.file_exists(WarfireUserSettings.SETTINGS_PATH)
	if _had_previous_settings:
		_previous_settings = FileAccess.get_file_as_string(WarfireUserSettings.SETTINGS_PATH)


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
	AudioServer.set_bus_mute(0, false)
	if failures.is_empty():
		print("LOBBY TESTS PASSED: %d checks" % checks)
		quit(0)
	else:
		print("LOBBY TESTS FAILED: %d/%d checks failed" % [failures.size(), checks])
		for failure in failures:
			print(" - ", failure)
		quit(1)
