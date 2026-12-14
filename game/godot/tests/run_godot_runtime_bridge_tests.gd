extends SceneTree

const RuntimeBridge = preload("res://scripts/native/godot_runtime_bridge.gd")

var failures: Array[String] = []


func _init() -> void:
	var registry := WarfireContentRegistry.new()
	var errors := registry.load_pack("res://data/content_packs/core.base/manifest.json")
	_check(errors.is_empty(), "content pack loads")
	var local := _config("LOCAL")
	var local_result := RuntimeBridge.validate_launch_config(JSON.stringify(local), "LOCAL", "", registry)
	_check(bool(local_result.get("ok", false)), "valid local config accepted")
	_check(str(local_result.get("map_id", "")) == "map.warfire_crossroads", "local map id preserved")

	var online := _config("ONLINE")
	online["matchId"] = "match.p0a"
	online["serverHost"] = "127.0.0.1"
	online["serverPort"] = 8910
	var missing_ticket := RuntimeBridge.validate_launch_config(JSON.stringify(online), "ONLINE", "", registry)
	_check(str(missing_ticket.get("error", "")) == "TICKET_MISSING", "online ticket required")
	var online_result := RuntimeBridge.validate_launch_config(JSON.stringify(online), "ONLINE", "ticket", registry)
	_check(bool(online_result.get("ok", false)), "valid online config accepted")

	var bad_hash := _config("LOCAL")
	bad_hash["contentCatalogHash"] = "sha256:bad"
	var hash_result := RuntimeBridge.validate_launch_config(JSON.stringify(bad_hash), "LOCAL", "", registry)
	_check(str(hash_result.get("error", "")) == "CONTENT_MISMATCH", "catalog hash mismatch rejected")

	var bad_schema := _config("LOCAL")
	bad_schema["schemaVersion"] = 2
	bad_schema["matchId"] = "local.p0a"
	var schema_result := RuntimeBridge.validate_launch_config(JSON.stringify(bad_schema), "LOCAL", "", registry)
	_check(str(schema_result.get("error", "")) == "CONFIG_INVALID", "unknown schema rejected")
	_check(str(schema_result.get("match_id", "")) == "local.p0a", "invalid schema keeps match id for correlation")

	var bad_map := _config("LOCAL")
	bad_map["mapId"] = "map.unknown"
	var map_result := RuntimeBridge.validate_launch_config(JSON.stringify(bad_map), "LOCAL", "", registry)
	_check(str(map_result.get("error", "")) == "CONFIG_INVALID", "unknown map rejected")

	if failures.is_empty():
		print("GODOT RUNTIME BRIDGE TESTS PASSED")
		quit(0)
	else:
		print("GODOT RUNTIME BRIDGE TESTS FAILED: %s" % ", ".join(failures))
		quit(1)


func _config(mode: String) -> Dictionary:
	return {
		"schemaVersion": 1,
		"matchId": "",
		"mapId": "map.warfire_crossroads",
		"contentCatalogHash": "sha256:0ba3248b5f54ce7976cf0eb8bec89c1d98b31a829e1e77156cdb1c6698bcc8fe",
		"serverHost": "",
		"serverPort": 0,
		"mode": mode,
	}


func _check(condition: bool, label: String) -> void:
	if not condition:
		failures.append(label)
