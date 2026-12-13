class_name WarfireUserSettings
extends RefCounted

const SETTINGS_PATH := "user://settings.json"
const VALID_AI_DIFFICULTIES := ["easy", "normal", "hard"]

static var ai_difficulty: String = "normal"


static func load_settings() -> void:
	ai_difficulty = "normal"
	if not FileAccess.file_exists(SETTINGS_PATH):
		return
	var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(SETTINGS_PATH))
	if not parsed is Dictionary:
		return
	var value := str(parsed.get("ai_difficulty", "normal"))
	if value in VALID_AI_DIFFICULTIES:
		ai_difficulty = value


static func save_ai_difficulty(value: String) -> void:
	if not value in VALID_AI_DIFFICULTIES:
		return
	ai_difficulty = value
	var data: Dictionary = {}
	if FileAccess.file_exists(SETTINGS_PATH):
		var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(SETTINGS_PATH))
		if parsed is Dictionary:
			data = parsed
	data["ai_difficulty"] = value
	var file := FileAccess.open(SETTINGS_PATH, FileAccess.WRITE)
	if file == null:
		return
	file.store_string(JSON.stringify(data, "", true))
	file.close()
