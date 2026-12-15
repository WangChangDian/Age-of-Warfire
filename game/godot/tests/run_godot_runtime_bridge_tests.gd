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

	var old_event_file := OS.get_environment("WARFIRE_IOS_EVENT_FILE")
	var old_control_file := OS.get_environment("WARFIRE_IOS_CONTROL_FILE")
	var old_command_file := OS.get_environment("WARFIRE_IOS_COMMAND_FILE")
	OS.set_environment("WARFIRE_IOS_EVENT_FILE", ProjectSettings.globalize_path("user://ios_runtime_events_test.jsonl"))
	OS.set_environment("WARFIRE_IOS_CONTROL_FILE", ProjectSettings.globalize_path("user://ios_runtime_control_test.jsonl"))
	OS.set_environment("WARFIRE_IOS_COMMAND_FILE", ProjectSettings.globalize_path("user://ios_runtime_commands_test.jsonl"))
	_check(RuntimeBridge.is_ios_file_bridge_available(), "file bridge enabled by explicit test paths")
	_check(RuntimeBridge.report_runtime_event("LAUNCHED", "match.test", "FIRST_FRAME", 7, {"ok": true}), "file bridge writes runtime event")
	_check(RuntimeBridge.ack_ios_control("PAUSED", "TEST_PAUSE", 7), "file bridge writes control acknowledgement")
	var event_file := FileAccess.open("user://ios_runtime_events_test.jsonl", FileAccess.READ)
	var event_line := event_file.get_line() if event_file != null else ""
	var event_parsed: Variant = JSON.parse_string(event_line) if not event_line.is_empty() else null
	_check(event_parsed is Dictionary and str(event_parsed.get("type", "")) == "LAUNCHED", "event file preserves LAUNCHED")
	var control_file := FileAccess.open("user://ios_runtime_control_test.jsonl", FileAccess.READ)
	var control_line := control_file.get_line() if control_file != null else ""
	var control_parsed: Variant = JSON.parse_string(control_line) if not control_line.is_empty() else null
	_check(control_parsed is Dictionary and str(control_parsed.get("type", "")) == "PAUSED", "control file preserves acknowledgement")
	var command_file := FileAccess.open("user://ios_runtime_commands_test.jsonl", FileAccess.WRITE)
	command_file.store_line(JSON.stringify({"type": "OLD_COMMAND", "reason": "IGNORED"}))
	command_file.close()
	RuntimeBridge.reset_ios_command_cursor()
	command_file = FileAccess.open("user://ios_runtime_commands_test.jsonl", FileAccess.READ_WRITE)
	command_file.seek_end()
	command_file.store_line(JSON.stringify({"type": "START_MATCH", "reason": "LAUNCH"}))
	command_file.store_line(JSON.stringify({"type": "STOP_MATCH", "reason": "USER_EXIT"}))
	command_file.close()
	var start_command := RuntimeBridge.poll_ios_command()
	var stop_command := RuntimeBridge.poll_ios_command()
	_check(str(start_command.get("type", "")) == "START_MATCH", "command cursor skips pre-reset data")
	_check(str(stop_command.get("type", "")) == "STOP_MATCH", "command cursor advances deterministically")
	_check(RuntimeBridge.poll_ios_command().is_empty(), "command cursor drains file")
	if old_event_file.is_empty():
		OS.unset_environment("WARFIRE_IOS_EVENT_FILE")
	else:
		OS.set_environment("WARFIRE_IOS_EVENT_FILE", old_event_file)
	if old_control_file.is_empty():
		OS.unset_environment("WARFIRE_IOS_CONTROL_FILE")
	else:
		OS.set_environment("WARFIRE_IOS_CONTROL_FILE", old_control_file)
	if old_command_file.is_empty():
		OS.unset_environment("WARFIRE_IOS_COMMAND_FILE")
	else:
		OS.set_environment("WARFIRE_IOS_COMMAND_FILE", old_command_file)
	for path in ["user://ios_runtime_events_test.jsonl", "user://ios_runtime_control_test.jsonl", "user://ios_runtime_commands_test.jsonl"]:
		DirAccess.remove_absolute(ProjectSettings.globalize_path(path))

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
		"contentCatalogHash": "sha256:c516d5d1b548e675be80c33cc5963cfcce64c7e97879b591fef22865c9bd1913",
		"serverHost": "",
		"serverPort": 0,
		"mode": mode,
	}


func _check(condition: bool, label: String) -> void:
	if not condition:
		failures.append(label)
