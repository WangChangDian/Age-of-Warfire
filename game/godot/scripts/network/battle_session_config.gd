class_name WarfireBattleSessionConfig
extends RefCounted

const LOCAL_FILE_PATHS := [
	"user://network_session.json",
	"res://network_session.local.json",
]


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


static func _validate(config: Dictionary) -> Dictionary:
	var match_id := str(config.get("match_id", ""))
	var server_host := str(config.get("server_host", ""))
	var server_port := int(config.get("server_port", 0))
	var join_ticket := str(config.get("join_ticket", ""))
	var map_id := str(config.get("map_id", "map.warfire_crossroads"))
	if match_id.is_empty() or server_host.is_empty() or join_ticket.is_empty():
		return {"enabled": false, "error": "NETWORK_SESSION_FIELDS_MISSING"}
	if server_port < 1 or server_port > 65535:
		return {"enabled": false, "error": "NETWORK_SESSION_PORT_INVALID"}
	return {
		"enabled": true,
		"error": "",
		"match_id": match_id,
		"map_id": map_id,
		"server_host": server_host,
		"server_port": server_port,
		"join_ticket": join_ticket,
	}
