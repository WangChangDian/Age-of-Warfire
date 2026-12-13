class_name WarfireGodotRuntimeBridge
extends RefCounted

const BRIDGE_SINGLETON := "WarfireRuntimeBridge"
const CONTRACT_VERSION := 1
const MAX_CONFIG_BYTES := 16384


static func is_available() -> bool:
	return _bridge() != null


static func read_launch_context(registry: WarfireContentRegistry) -> Dictionary:
	var bridge := _bridge()
	if bridge == null:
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
		return false
	print("WARFIRE_RUNTIME_EVENT_SEND type=%s reason=%s tick=%d" % [type, reason, tick])
	var payload_json := JSON.stringify(payload)
	if payload_json.to_utf8_buffer().size() > 4096:
		payload_json = "{}"
	bridge.reportRuntimeEvent(type, match_id, reason, tick, payload_json)
	return true


static func request_close(reason: String) -> bool:
	var bridge := _bridge()
	if bridge == null:
		return false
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


static func _bridge() -> Object:
	if not Engine.has_singleton(BRIDGE_SINGLETON):
		return null
	return Engine.get_singleton(BRIDGE_SINGLETON)
