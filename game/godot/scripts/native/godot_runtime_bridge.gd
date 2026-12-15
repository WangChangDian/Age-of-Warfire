# Legacy native-host compatibility bridge (ADR-0013).
# The product client is the standalone Godot app (Boot + Battle + Replay); this
# file remains only for archived native-smoke and launch-config test fixtures.
class_name WarfireGodotRuntimeBridge
extends RefCounted

const BRIDGE_SINGLETON := "WarfireRuntimeBridge"
const CONTRACT_VERSION := 1
const MAX_CONFIG_BYTES := 16384

static var _ios_command_offset: int = 0


static func is_available() -> bool:
	return _bridge() != null


static func read_launch_context(registry: WarfireContentRegistry) -> Dictionary:
	var bridge := _bridge()
	if bridge == null:
		if _ios_file_bridge_available():
			return _read_ios_file_launch_context(registry)
		print("WARFIRE_RUNTIME_BRIDGE available=false")
		return {
			"native": false,
			"configured": false,
			"error": "",
			"mode": "LOCAL",
			"map_id": "",
			"network_config": {},
			"match_id": "",
		}
	var mode := str(bridge.getLaunchMode())
	var config_json := str(bridge.getLaunchConfigJson())
	var ticket := str(bridge.consumeTicket())
	print("WARFIRE_RUNTIME_BRIDGE available=true mode=%s config_bytes=%d ticket_present=%s" % [
		mode,
		config_json.to_utf8_buffer().size(),
		str(not ticket.is_empty()),
	])
	# A native smoke host may load the plugin without a launch request. Treat an
	# empty LOCAL request as "no native launch" so the scene can fall back to the
	# normal local/remote session config instead of showing CONFIG_INVALID.
	if config_json.is_empty() and ticket.is_empty() and mode == "LOCAL":
		print("WARFIRE_RUNTIME_BRIDGE configured=false")
		return {
			"native": true,
			"configured": false,
			"error": "",
			"mode": mode,
			"map_id": "",
			"network_config": {},
			"match_id": "",
		}
	var validation := validate_launch_config(config_json, mode, ticket, registry)
	if not bool(validation.get("ok", false)):
		var reason := str(validation.get("error", "CONFIG_INVALID"))
		var match_id := str(validation.get("match_id", ""))
		report_runtime_event("ERROR", match_id, reason, 0, {
			"code": reason,
			"messageKey": "runtime.%s" % reason,
		})
		return {
			"native": true,
			"configured": false,
			"error": reason,
			"mode": mode,
			"map_id": "",
			"network_config": {},
			"match_id": match_id,
		}
	var result := {
		"native": true,
		"configured": true,
		"error": "",
		"mode": mode,
		"map_id": str(validation.get("map_id", "")),
		"match_id": str(validation.get("match_id", "")),
		"network_config": {},
	}
	if mode == "ONLINE":
		result["network_config"] = {
			"enabled": true,
			"error": "",
			"match_id": str(validation.get("match_id", "")),
			"map_id": str(validation.get("map_id", "")),
			"server_host": str(validation.get("server_host", "")),
			"server_port": int(validation.get("server_port", 0)),
			"join_ticket": ticket,
		}
	else:
		result["network_config"] = {
			"enabled": false,
			"error": "",
			"path": "",
		}
	return result


static func validate_launch_config(
	config_json: String,
	mode: String,
	ticket: String,
	registry: WarfireContentRegistry
) -> Dictionary:
	if mode != "LOCAL" and mode != "ONLINE":
		return {"ok": false, "error": "CONFIG_INVALID"}
	if config_json.is_empty() or config_json.to_utf8_buffer().size() > MAX_CONFIG_BYTES:
		return {"ok": false, "error": "CONFIG_INVALID"}
	var parsed: Variant = JSON.parse_string(config_json)
	if not parsed is Dictionary:
		return {"ok": false, "error": "CONFIG_INVALID"}
	var config: Dictionary = parsed
	var match_id := str(config.get("matchId", "")).strip_edges()
	if int(config.get("schemaVersion", -1)) != 1:
		return {"ok": false, "error": "CONFIG_INVALID", "match_id": match_id}
	var map_id := str(config.get("mapId", "")).strip_edges()
	var content_catalog_hash := str(config.get("contentCatalogHash", "")).strip_edges()
	var server_host := str(config.get("serverHost", "")).strip_edges()
	var server_port := int(config.get("serverPort", 0))
	var base := {
		"ok": false,
		"match_id": match_id,
		"map_id": map_id,
		"content_catalog_hash": content_catalog_hash,
		"server_host": server_host,
		"server_port": server_port,
	}
	if map_id.is_empty() or not registry.maps.has(map_id):
		var map_error := base.duplicate()
		map_error["error"] = "CONFIG_INVALID"
		return map_error
	if content_catalog_hash.is_empty() or content_catalog_hash != registry.catalog_hash:
		var hash_error := base.duplicate()
		hash_error["error"] = "CONTENT_MISMATCH"
		return hash_error
	if mode == "ONLINE":
		if match_id.is_empty() or server_host.is_empty() or server_port < 1 or server_port > 65535:
			var online_error := base.duplicate()
			online_error["error"] = "CONFIG_INVALID"
			return online_error
		if ticket.is_empty():
			var ticket_error := base.duplicate()
			ticket_error["error"] = "TICKET_MISSING"
			return ticket_error
	var valid := base.duplicate()
	valid["ok"] = true
	valid["error"] = ""
	return valid


static func report_runtime_event(type: String, match_id: String, reason: String, tick: int, payload: Dictionary) -> bool:
	var bridge := _bridge()
	if bridge == null:
		return _append_ios_file_event(type, match_id, reason, tick, payload)
	print("WARFIRE_RUNTIME_EVENT_SEND type=%s reason=%s tick=%d" % [type, reason, tick])
	var payload_json := JSON.stringify(payload)
	if payload_json.to_utf8_buffer().size() > 4096:
		payload_json = "{}"
	bridge.reportRuntimeEvent(type, match_id, reason, tick, payload_json)
	return true


static func request_close(reason: String) -> bool:
	var bridge := _bridge()
	if bridge == null:
		return _append_ios_file_control("CLOSE_REQUEST", reason)
	var accepted := bool(bridge.closeRuntime(reason))
	var state := str(bridge.getRuntimeState())
	print("WARFIRE_RUNTIME_CLOSE accepted=%s reason=%s state=%s" % [str(accepted), reason, state])
	return accepted


static func request_pause() -> bool:
	var bridge := _bridge()
	return bridge != null and bool(bridge.pauseRuntimeRequest())


static func request_resume() -> bool:
	var bridge := _bridge()
	return bridge != null and bool(bridge.resumeRuntimeRequest())


static func connect_app_event(owner: Object, method: StringName) -> bool:
	var bridge := _bridge()
	if bridge == null:
		return false
	var callback := Callable(owner, method)
	if bridge.is_connected("app_event", callback):
		return true
	var connected := bridge.connect("app_event", callback) == OK
	print("WARFIRE_RUNTIME_APP_EVENT_CONNECTED connected=%s" % str(connected))
	return connected


static func disconnect_app_event(owner: Object, method: StringName) -> void:
	var bridge := _bridge()
	if bridge == null:
		return
	var callback := Callable(owner, method)
	if bridge.is_connected("app_event", callback):
		bridge.disconnect("app_event", callback)


static func get_runtime_info() -> Dictionary:
	var bridge := _bridge()
	if bridge == null:
		return {}
	var parsed: Variant = JSON.parse_string(str(bridge.getRuntimeInfoJson()))
	return parsed if parsed is Dictionary else {}


static func is_ios_file_bridge_available() -> bool:
	return _ios_file_bridge_available()


static func ios_file_bridge_enabled(is_debug_build: bool, event_file: String) -> bool:
	return is_debug_build and not event_file.is_empty()


static func reset_ios_command_cursor() -> void:
	if not _ios_file_bridge_available():
		_ios_command_offset = 0
		return
	var path := OS.get_environment("WARFIRE_IOS_COMMAND_FILE")
	if path.is_empty() or not FileAccess.file_exists(path):
		_ios_command_offset = 0
		return
	var file := FileAccess.open(path, FileAccess.READ)
	_ios_command_offset = file.get_length() if file != null else 0


static func poll_ios_command() -> Dictionary:
	if not _ios_file_bridge_available():
		return {}
	var path := OS.get_environment("WARFIRE_IOS_COMMAND_FILE")
	if path.is_empty() or not FileAccess.file_exists(path):
		return {}
	var file := FileAccess.open(path, FileAccess.READ)
	if file == null:
		return {}
	if _ios_command_offset > file.get_length():
		_ios_command_offset = 0
	file.seek(_ios_command_offset)
	while file.get_position() < file.get_length():
		var line := file.get_line()
		_ios_command_offset = file.get_position()
		var trimmed := line.strip_edges()
		if trimmed.is_empty():
			continue
		var parsed: Variant = JSON.parse_string(trimmed)
		if parsed is Dictionary:
			return parsed
	return {}


static func ack_ios_control(type: String, reason: String, tick: int = 0) -> bool:
	if not _ios_file_bridge_available():
		return false
	var path := OS.get_environment("WARFIRE_IOS_CONTROL_FILE")
	if path.is_empty():
		return false
	var file := FileAccess.open(path, FileAccess.READ_WRITE)
	if file == null:
		file = FileAccess.open(path, FileAccess.WRITE)
	if file == null:
		return false
	file.seek_end()
	file.store_line(JSON.stringify({"type": type, "reason": reason, "tick": tick}))
	file.close()
	return true


static func _ios_file_bridge_available() -> bool:
	return ios_file_bridge_enabled(
		OS.is_debug_build(),
		OS.get_environment("WARFIRE_IOS_EVENT_FILE")
	)


static func _read_ios_file_launch_context(registry: WarfireContentRegistry) -> Dictionary:
	var config_json := OS.get_environment("WARFIRE_IOS_LAUNCH_CONFIG")
	var mode := OS.get_environment("WARFIRE_IOS_LAUNCH_MODE")
	var ticket := OS.get_environment("WARFIRE_IOS_LAUNCH_TICKET")
	var launch_path := OS.get_environment("WARFIRE_IOS_LAUNCH_FILE")
	if not launch_path.is_empty() and FileAccess.file_exists(launch_path):
		var launch_file := FileAccess.open(launch_path, FileAccess.READ)
		var launch_parsed: Variant = JSON.parse_string(launch_file.get_as_text()) if launch_file != null else null
		if launch_parsed is Dictionary:
			config_json = str(launch_parsed.get("configJson", config_json))
			mode = str(launch_parsed.get("mode", mode))
			ticket = str(launch_parsed.get("ticket", ticket))
	var validation := validate_launch_config(config_json, mode, ticket, registry)
	if not bool(validation.get("ok", false)):
		var reason := str(validation.get("error", "CONFIG_INVALID"))
		var match_id := str(validation.get("match_id", ""))
		report_runtime_event("ERROR", match_id, reason, 0, {"code": reason})
		return {
			"native": true,
			"configured": false,
			"error": reason,
			"mode": mode,
			"map_id": "",
			"network_config": {},
			"match_id": match_id,
		}
	print("WARFIRE_RUNTIME_BRIDGE available=true mode=%s source=ios_file" % mode)
	var result := {
		"native": true,
		"configured": true,
		"error": "",
		"mode": mode,
		"map_id": str(validation.get("map_id", "")),
		"match_id": str(validation.get("match_id", "")),
		"network_config": {},
	}
	if mode == "ONLINE":
		result["network_config"] = {
			"enabled": true,
			"error": "",
			"match_id": str(validation.get("match_id", "")),
			"map_id": str(validation.get("map_id", "")),
			"server_host": str(validation.get("server_host", "")),
			"server_port": int(validation.get("server_port", 0)),
			"join_ticket": ticket,
		}
	else:
		result["network_config"] = {"enabled": false, "error": "", "path": ""}
	return result


static func _append_ios_file_event(type: String, match_id: String, reason: String, tick: int, payload: Dictionary) -> bool:
	if not _ios_file_bridge_available():
		return false
	var path := OS.get_environment("WARFIRE_IOS_EVENT_FILE")
	var file := FileAccess.open(path, FileAccess.READ_WRITE)
	if file == null:
		file = FileAccess.open(path, FileAccess.WRITE)
	if file == null:
		return false
	file.seek_end()
	var event := {
		"eventId": str(Time.get_ticks_usec()),
		"type": type,
		"matchId": match_id,
		"reason": reason,
		"tick": tick,
		"payloadJson": JSON.stringify(payload),
	}
	file.store_line(JSON.stringify(event))
	file.close()
	return true


static func _append_ios_file_control(type: String, reason: String) -> bool:
	if not _ios_file_bridge_available():
		return false
	var path := OS.get_environment("WARFIRE_IOS_CONTROL_FILE")
	if path.is_empty():
		return false
	var file := FileAccess.open(path, FileAccess.READ_WRITE)
	if file == null:
		file = FileAccess.open(path, FileAccess.WRITE)
	if file == null:
		return false
	file.seek_end()
	file.store_line(JSON.stringify({"type": type, "reason": reason}))
	file.close()
	return true


static func _bridge() -> Object:
	if not Engine.has_singleton(BRIDGE_SINGLETON):
		return null
	return Engine.get_singleton(BRIDGE_SINGLETON)
