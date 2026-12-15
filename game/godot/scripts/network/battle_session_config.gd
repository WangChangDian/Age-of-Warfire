class_name WarfireBattleSessionConfig
extends RefCounted

const USER_SESSION_PATH := "user://network_session.json"
const LOCAL_FILE_PATHS := [
	USER_SESSION_PATH,
	"res://network_session.local.json",
]
const CATALOG_HASH_PATTERN := "^sha256:[0-9a-f]{64}$"


static func load_remote() -> Dictionary:
	var ticket := OS.get_environment("WARFIRE_JOIN_TICKET")
	if not ticket.is_empty():
		return _validate({
			"match_id": OS.get_environment("WARFIRE_MATCH_ID"),
			"map_id": OS.get_environment("WARFIRE_MAP_ID"),
			"server_host": OS.get_environment("WARFIRE_SERVER_HOST"),
			"server_port": int(OS.get_environment("WARFIRE_SERVER_PORT")),
			"join_ticket": ticket,
		})
	for path in LOCAL_FILE_PATHS:
		if not FileAccess.file_exists(path):
			continue
		var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(path))
		if not parsed is Dictionary:
			return {"enabled": false, "error": "NETWORK_SESSION_JSON_INVALID", "path": path}
		var result := _validate(parsed)
		result["path"] = path
		return result
	return {"enabled": false, "error": "", "path": ""}


static func save_user_session(config: Dictionary) -> Dictionary:
	var normalized := _validate(config)
	if not bool(normalized.get("enabled", false)):
		return {
			"ok": false,
			"error": str(normalized.get("error", "NETWORK_SESSION_FIELDS_MISSING")),
		}
	var payload := {
		"match_id": str(normalized.get("match_id", "")),
		"map_id": str(normalized.get("map_id", "")),
		"server_host": str(normalized.get("server_host", "")),
		"server_port": int(normalized.get("server_port", 0)),
		"join_ticket": str(normalized.get("join_ticket", "")),
	}
	for optional_key in ["room_id", "protocol_version", "content_catalog_hash"]:
		if config.has(optional_key) and str(config.get(optional_key, "")) != "":
			payload[optional_key] = config.get(optional_key)
	var file := FileAccess.open(USER_SESSION_PATH, FileAccess.WRITE)
	if file == null:
		return {"ok": false, "error": "NETWORK_SESSION_WRITE_FAILED"}
	file.store_string(JSON.stringify(payload, "", true))
	file.close()
	return {"ok": true, "error": ""}


static func clear_user_session() -> Dictionary:
	if not FileAccess.file_exists(USER_SESSION_PATH):
		return {"ok": true, "error": ""}
	var error := DirAccess.remove_absolute(ProjectSettings.globalize_path(USER_SESSION_PATH))
	if error == OK:
		return {"ok": true, "error": ""}
	var file := FileAccess.open(USER_SESSION_PATH, FileAccess.WRITE)
	if file != null:
		file.store_string("")
		file.close()
		return {"ok": true, "error": ""}
	return {"ok": false, "error": "NETWORK_SESSION_CLEAR_FAILED"}


static func _validate(config: Dictionary) -> Dictionary:
	var match_id := str(config.get("match_id", ""))
	var server_host := str(config.get("server_host", "")).strip_edges()
	var server_port := int(config.get("server_port", 0))
	var join_ticket := str(config.get("join_ticket", ""))
	var map_id := str(config.get("map_id", "map.warfire_crossroads"))
	if match_id.is_empty() or server_host.is_empty() or join_ticket.is_empty() or map_id.is_empty():
		return {"enabled": false, "error": "NETWORK_SESSION_FIELDS_MISSING"}
	if server_port < 1 or server_port > 65535:
		return {"enabled": false, "error": "NETWORK_SESSION_PORT_INVALID"}
	var result := {
		"enabled": true,
		"error": "",
		"match_id": match_id,
		"map_id": map_id,
		"server_host": server_host,
		"server_port": server_port,
		"join_ticket": join_ticket,
	}
	if config.has("room_id"):
		var room_id := str(config.get("room_id", ""))
		if not room_id.is_empty() and not _is_uuid(room_id):
			return {"enabled": false, "error": "NETWORK_SESSION_ROOM_INVALID"}
		result["room_id"] = room_id
	if config.has("protocol_version"):
		var protocol_version := int(config.get("protocol_version", 0))
		if protocol_version < 1:
			return {"enabled": false, "error": "NETWORK_SESSION_PROTOCOL_INVALID"}
		result["protocol_version"] = protocol_version
	if config.has("content_catalog_hash"):
		var catalog_hash := str(config.get("content_catalog_hash", ""))
		if not _matches(catalog_hash, CATALOG_HASH_PATTERN):
			return {"enabled": false, "error": "NETWORK_SESSION_CATALOG_INVALID"}
		result["content_catalog_hash"] = catalog_hash
	return result


static func _is_uuid(value: String) -> bool:
	if value.length() != 36:
		return false
	return _matches(value, "^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


static func _matches(value: String, pattern: String) -> bool:
	var regex := RegEx.new()
	if regex.compile(pattern) != OK:
		return false
	return regex.search(value) != null
