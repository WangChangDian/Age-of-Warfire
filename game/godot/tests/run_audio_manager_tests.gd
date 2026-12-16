extends SceneTree

const AudioManager = preload("res://scripts/audio/audio_manager.gd")
const Tokens = preload("res://scripts/ui/ui_tokens.gd")
const TEST_PATH := "user://audio_settings_ui_sprint_test.json"

var checks: int = 0
var failures: Array[String] = []


func _initialize() -> void:
	call_deferred("_run")


func _run() -> void:
	AudioManager.ensure_buses()
	var first_count := AudioServer.bus_count
	AudioManager.ensure_buses()
	_check(AudioServer.bus_count == first_count, "audio bus setup is idempotent")
	for bus_name in ["Music", "SFX", "Ambient"]:
		var index := AudioServer.get_bus_index(bus_name)
		_check(index != -1, "required audio bus exists: %s" % bus_name)
		_check(index != -1 and AudioServer.get_bus_send(index) == "Master", "audio bus routes to Master: %s" % bus_name)

	var event_ids := AudioManager.event_ids()
	_check(event_ids.size() == 27, "audio event id table is complete")
	for required in ["audio.ui.confirm", "audio.command.rejected", "audio.building.completed", "audio.age.advanced", "audio.match.victory"]:
		_check(required in event_ids, "required audio event exists: %s" % required)
	var audio_manifest: Variant = JSON.parse_string(FileAccess.get_file_as_string("res://assets/audio/AUDIO_MANIFEST.json"))
	_check(audio_manifest is Dictionary and (audio_manifest.get("event_ids", []) as Array).size() == event_ids.size(), "audio manifest matches runtime event ids")
	_check(audio_manifest is Dictionary and (audio_manifest.get("assets", []) as Array).is_empty(), "audio manifest does not claim missing assets")
	var icon_manifest: Variant = JSON.parse_string(FileAccess.get_file_as_string("res://assets/icons/ui_icon_manifest.json"))
	_check(icon_manifest is Dictionary, "UI icon manifest loads")
	if icon_manifest is Dictionary:
		var manifest_icons: Array = icon_manifest.get("icons", [])
		_check(manifest_icons.size() == Tokens.ICON_IDS.size(), "UI icon manifest covers every registered icon")
		for icon_id in Tokens.ICON_IDS:
			_check(icon_id in manifest_icons, "UI icon manifest contains: %s" % icon_id)
		_check(str(icon_manifest.get("source_type", "")) == "original_inline_vector", "UI icons declare original inline source")

	if FileAccess.file_exists(TEST_PATH):
		DirAccess.remove_absolute(ProjectSettings.globalize_path(TEST_PATH))
	var defaults := AudioManager.load_settings(TEST_PATH)
	_check(is_equal_approx(float(defaults.get("master", 0.0)), 1.0) and not bool(defaults.get("muted", true)), "audio defaults are valid")
	var write_ok := AudioManager.save_settings({"master": 0.5, "music": 2.0, "sfx": -1.0, "ambient": 0.25, "muted": false}, TEST_PATH)
	_check(bool(write_ok.get("ok", false)), "audio settings save succeeds")
	var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(TEST_PATH))
	_check(parsed is Dictionary, "audio settings file is JSON")
	if parsed is Dictionary:
		parsed["unknown_field"] = 42
		var file := FileAccess.open(TEST_PATH, FileAccess.WRITE)
		file.store_string(JSON.stringify(parsed, "", true))
		file.close()
	var loaded := AudioManager.load_settings(TEST_PATH)
	_check(is_equal_approx(float(loaded.get("master", -1.0)), 0.5), "audio master volume loads")
	_check(is_equal_approx(float(loaded.get("music", -1.0)), 1.0) and is_equal_approx(float(loaded.get("sfx", -1.0)), 0.0), "audio volumes clamp to 0..1")
	var saved_again := AudioManager.save_settings(loaded, TEST_PATH)
	_check(bool(saved_again.get("ok", false)), "audio settings resave succeeds")
	var reparsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(TEST_PATH))
	_check(reparsed is Dictionary and int(reparsed.get("unknown_field", 0)) == 42, "audio settings preserve unknown fields")

	var test_settings := {"master": 0.5, "music": 0.25, "sfx": 0.0, "ambient": 0.75, "muted": false}
	AudioManager.apply_settings(test_settings)
	var music_index := AudioServer.get_bus_index("Music")
	var sfx_index := AudioServer.get_bus_index("SFX")
	var ambient_index := AudioServer.get_bus_index("Ambient")
	var master_index := AudioServer.get_bus_index("Master")
	_check(absf(AudioServer.get_bus_volume_db(music_index) - linear_to_db(0.25)) < 0.1, "music volume applies to bus")
	_check(AudioServer.is_bus_mute(sfx_index), "zero SFX volume mutes SFX bus")
	_check(not AudioServer.is_bus_mute(master_index), "unmuted audio settings keep Master audible")
	AudioManager.set_master_muted(true)
	_check(AudioServer.is_bus_mute(master_index), "master mute helper works")
	AudioManager.set_master_muted(false)
	AudioManager.apply_settings(test_settings)
	AudioManager.set_backgrounded(true)
	_check(AudioServer.is_bus_mute(music_index) and AudioServer.is_bus_mute(ambient_index), "backgrounding pauses music and ambient buses")
	_check(AudioServer.is_bus_mute(sfx_index), "backgrounding does not unmute an explicitly muted SFX bus")
	AudioManager.set_backgrounded(false)
	_check(not AudioServer.is_bus_mute(music_index) and not AudioServer.is_bus_mute(ambient_index), "resuming restores saved bus mute state")
	_check(not AudioManager.is_backgrounded(), "audio manager clears background state")

	AudioServer.set_bus_mute(master_index, false)
	for index in [master_index, music_index, sfx_index, ambient_index]:
		if index != -1:
			AudioServer.set_bus_volume_db(index, 0.0)
			AudioServer.set_bus_mute(index, false)
	if FileAccess.file_exists(TEST_PATH):
		DirAccess.remove_absolute(ProjectSettings.globalize_path(TEST_PATH))
	_finish()


func _check(condition: bool, message: String) -> void:
	checks += 1
	if not condition:
		failures.append(message)


func _finish() -> void:
	if failures.is_empty():
		print("AUDIO MANAGER TESTS PASSED: %d checks" % checks)
		quit(0)
	else:
		for failure in failures:
			print("AUDIO MANAGER TEST FAILED: %s" % failure)
		print("AUDIO MANAGER TESTS FAILED: %d/%d checks failed" % [failures.size(), checks])
		quit(1)
