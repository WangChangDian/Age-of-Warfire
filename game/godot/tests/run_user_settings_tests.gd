extends SceneTree

const Settings = preload("res://scripts/presentation/user_settings.gd")

var checks: int = 0
var failures: Array[String] = []
var previous_text := ""
var had_previous := false


func _initialize() -> void:
	var global_path := ProjectSettings.globalize_path(Settings.SETTINGS_PATH)
	had_previous = FileAccess.file_exists(Settings.SETTINGS_PATH)
	if had_previous:
		previous_text = FileAccess.get_file_as_string(Settings.SETTINGS_PATH)
	Settings.ai_difficulty = "normal"
	Settings.save_ai_difficulty("hard")
	Settings.ai_difficulty = "normal"
	Settings.load_settings()
	_check(Settings.ai_difficulty == "hard", "saved difficulty loads")
	Settings.save_ai_difficulty("invalid")
	_check(Settings.ai_difficulty == "hard", "invalid difficulty is ignored")
	var file := FileAccess.open(Settings.SETTINGS_PATH, FileAccess.WRITE)
	if file != null:
		file.store_string(JSON.stringify({"ai_difficulty": "easy", "unknown_setting": 42}, "", true))
		file.close()
	Settings.load_settings()
	_check(Settings.ai_difficulty == "easy", "valid persisted difficulty loads")
	Settings.save_ai_difficulty("normal")
	var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(Settings.SETTINGS_PATH))
	_check(parsed is Dictionary and int(parsed.get("unknown_setting", 0)) == 42, "unknown settings are preserved")
	_check(FileAccess.file_exists(Settings.SETTINGS_PATH), "settings file is created")
	if had_previous:
		var restore := FileAccess.open(Settings.SETTINGS_PATH, FileAccess.WRITE)
		restore.store_string(previous_text)
		restore.close()
	else:
		DirAccess.remove_absolute(global_path)
	_finish()


func _check(condition: bool, message: String) -> void:
	checks += 1
	if not condition:
		failures.append(message)


func _finish() -> void:
	if failures.is_empty():
		print("USER SETTINGS TESTS PASSED: %d checks" % checks)
		quit(0)
	else:
		print("USER SETTINGS TESTS FAILED: %d/%d checks failed" % [failures.size(), checks])
		for failure in failures:
			print(" - ", failure)
		quit(1)
