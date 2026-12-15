class_name WarfireBackendSession
extends RefCounted

const SESSION_PATH := "user://backend_session.json"
const MAX_NICKNAME_LENGTH := 32
const MAX_TOKEN_LENGTH := 8192

var player_id: String = ""
var nickname: String = ""
var access_token: String = ""


func save(
	player_id_value: String,
	nickname_value: String,
	access_token_value: String,
	path: String = SESSION_PATH
) -> Dictionary:
	if not is_uuid(player_id_value):
		return _failure("BACKEND_SESSION_FIELDS_INVALID", "本地联机登录数据无效")
	if not is_nickname(nickname_value, 1):
		return _failure("BACKEND_SESSION_FIELDS_INVALID", "本地联机登录数据无效")
	if access_token_value.is_empty() or access_token_value.length() > MAX_TOKEN_LENGTH:
		return _failure("BACKEND_SESSION_FIELDS_INVALID", "本地联机登录数据无效")
	var file := FileAccess.open(path, FileAccess.WRITE)
	if file == null:
		return _failure("BACKEND_SESSION_WRITE_FAILED", "无法保存联机登录状态")
	file.store_string(JSON.stringify({
		"playerId": player_id_value,
		"nickname": nickname_value,
		"accessToken": access_token_value,
	}, "", true))
	file.close()
	player_id = player_id_value
	nickname = nickname_value
	access_token = access_token_value
	return _success()


func restore(path: String = SESSION_PATH) -> Dictionary:
	_clear_memory()
	if path.is_empty() or not FileAccess.file_exists(path):
		return {"ok": true, "restored": false, "error": "", "message": ""}
	var text := FileAccess.get_file_as_string(path)
	var parser := JSON.new()
	if parser.parse(text) != OK or not parser.data is Dictionary:
		return _restore_failure()
	var data: Dictionary = parser.data
	var raw_player: Variant = data.get("playerId")
	var raw_nickname: Variant = data.get("nickname")
	var raw_token: Variant = data.get("accessToken")
	if not raw_player is String or not raw_nickname is String or not raw_token is String:
		return _restore_failure()
	if not is_uuid(str(raw_player)) or not is_nickname(str(raw_nickname), 1):
		return _restore_failure()
	var token := str(raw_token)
	if token.is_empty() or token.length() > MAX_TOKEN_LENGTH:
		return _restore_failure()
	player_id = str(raw_player)
	nickname = str(raw_nickname)
	access_token = token
	return {"ok": true, "restored": true, "error": "", "message": ""}


func clear(path: String = SESSION_PATH) -> Dictionary:
	_clear_memory()
	if path.is_empty() or not FileAccess.file_exists(path):
		return _success()
	var error := DirAccess.remove_absolute(ProjectSettings.globalize_path(path))
	if error == OK:
		return _success()
	var file := FileAccess.open(path, FileAccess.WRITE)
	if file != null:
		file.store_string("")
		file.close()
		return _success()
	return _failure("BACKEND_SESSION_CLEAR_FAILED", "无法清理联机登录状态")


func reset(path: String = SESSION_PATH) -> Dictionary:
	return clear(path)


func has_session() -> bool:
	return not player_id.is_empty() and not access_token.is_empty()


static func is_uuid(value: String) -> bool:
	if value.length() != 36:
		return false
	var regex := RegEx.new()
	if regex.compile("^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$") != OK:
		return false
	return regex.search(value) != null


static func is_nickname(value: String, min_length: int = 1) -> bool:
	var length := value.length()
	return length >= min_length and length <= MAX_NICKNAME_LENGTH and not value.strip_edges().is_empty()


func _clear_memory() -> void:
	player_id = ""
	nickname = ""
	access_token = ""


func _success() -> Dictionary:
	return {"ok": true, "error": "", "message": ""}


func _failure(error_code: String, message: String) -> Dictionary:
	return {"ok": false, "error": error_code, "message": message}


func _restore_failure() -> Dictionary:
	_clear_memory()
	return {
		"ok": false,
		"restored": false,
		"error": "BACKEND_SESSION_INVALID",
		"message": "本地联机登录数据无效，请重新进入联机",
	}
