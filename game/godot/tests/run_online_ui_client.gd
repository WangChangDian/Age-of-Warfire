extends SceneTree

const BOOT_SCENE := "res://scenes/boot/Boot.tscn"
const BATTLE_SCENE := "res://scenes/game/Battle.tscn"
const BACKEND_SESSION_DEFAULT := "user://backend_session.json"

var _role: String = ""
var _sync_dir: String = ""
var _capture_dir: String = ""
var _backend_session_path: String = ""
var _failed: bool = false
var _failures: Array[String] = []
var _last_command_result: Dictionary = {}
var _last_command_id: String = ""


func _initialize() -> void:
	call_deferred("_run")


func _run() -> void:
	_role = OS.get_environment("WARFIRE_ONLINE_UI_ROLE").strip_edges().to_lower()
	_sync_dir = OS.get_environment("WARFIRE_LAN_SYNC_DIR").strip_edges()
	_capture_dir = OS.get_environment("WARFIRE_LAN_CAPTURE_DIR").strip_edges()
	if _role not in ["owner", "member"]:
		_fail("invalid role")
	elif _sync_dir.is_empty():
		_fail("missing sync dir")
	if not _failed:
		if _role == "owner":
			_remove_user_file(WarfireBattleSessionConfig.USER_SESSION_PATH)
			_remove_user_file(BACKEND_SESSION_DEFAULT)
			_remove_user_file("user://lan_owner_backend_session.json")
			_remove_user_file("user://lan_member_backend_session.json")
			_write_marker("owner_cleaned", "1")
		elif not await _wait_for_marker("owner_cleaned", 15.0):
			_fail("member did not observe owner cleanup")
	if not _failed:
		_backend_session_path = "user://lan_%s_backend_session.json" % _role
		_remove_user_file(_backend_session_path)
		await _run_role_flow()
	if _failed:
		print("WARFIRE_ONLINE_UI_CLIENT_FAILED role=%s reason=%s" % [_role, _failures[-1] if not _failures.is_empty() else "unknown"])
		quit(1)
		return
	print("WARFIRE_ONLINE_UI_CLIENT_PASSED role=%s" % _role)
	quit(0)


func _run_role_flow() -> void:
	var change_error := change_scene_to_file(BOOT_SCENE)
	if change_error != OK:
		_fail("boot scene change failed")
		return
	if not await _wait_until(func() -> bool: return current_scene is WarfireBoot, 15.0, "boot scene ready"):
		return
	var boot := current_scene as WarfireBoot
	if boot == null:
		_fail("boot scene is missing")
		return
	var client := WarfireBackendClient.new()
	client.name = "LanUiBackendClient"
	client.session_path = _backend_session_path
	boot.add_child(client)
	if not client.is_configured():
		_fail("backend base URL is not configured")
		return
	boot.attach_backend_client(client)
	boot.online_mode_button.emit_signal("pressed")
	if not await _wait_until(func() -> bool:
		return boot.online_lobby_overlay._ui_built \
			and boot.online_lobby_overlay.visible \
			and client.session.has_session() \
			and boot.online_lobby_overlay.feedback_label != null \
			and boot.online_lobby_overlay.feedback_label.text == ""
	, 25.0, "online lobby ready"):
		return
	var panel := boot.online_lobby_overlay
	if not await _wait_until(func() -> bool: return panel.refresh_rooms_button != null and not panel.refresh_rooms_button.disabled, 10.0, "room browser ready"):
		return

	if _role == "owner":
		await _drive_owner_lobby(panel)
	else:
		await _drive_member_lobby(panel)
	if _failed or not _wait_until_done():
		return

	if not await _wait_until(func() -> bool: return current_scene is WarfireBattleController, 20.0, "battle scene handoff"):
		return
	var battle := current_scene as WarfireBattleController
	if battle == null or not battle.is_network_mode:
		_fail("battle did not start in network mode")
		return
	WarfireBattleSessionConfig.clear_user_session()
	_write_marker("owner_battle_loaded" if _role == "owner" else "member_battle_loaded", "1")
	if battle.network_client == null:
		_fail("network client missing in Battle")
		return
	battle.network_client.command_result.connect(_on_command_result)
	if not await _wait_until(func() -> bool:
		return battle.network_client != null \
			and battle.network_client.state == WarfireBattleNetworkClient.STATE_LIVE \
			and battle.network_snapshot_received
	, 20.0, "battle network live"):
		return
	if not battle.simulation_started:
		battle._start_battle()
	if not await _wait_until(func() -> bool:
		return battle.simulation.world.tick >= 2 \
			and battle.network_client != null \
			and battle.network_client.state == WarfireBattleNetworkClient.STATE_LIVE
	, 20.0, "battle ticks advancing"):
		return
	await _capture_viewport("%s-battle-live.png" % _role)
	if not await _issue_and_wait_command(battle, "first"):
		return
	print("WARFIRE_LAN_CLIENT_COMMAND role=%s phase=first tick=%d accepted=true" % [_role, battle.simulation.world.tick])

	if _role == "owner":
		await _drive_owner_reconnect(battle)
	else:
		if not await _wait_for_marker("owner_reconnected", 60.0):
			_fail("member did not observe owner reconnect")
			return
		if not await _issue_and_wait_command(battle, "post_reconnect_member"):
			return
		print("WARFIRE_LAN_CLIENT_COMMAND role=member phase=post_reconnect tick=%d accepted=true" % battle.simulation.world.tick)
	if _failed:
		return

	var tick_at_exit := battle.simulation.world.tick
	var reconnect_successes := battle.network_client.reconnect_successes if battle.network_client != null else 0
	battle._exit_game()
	if not await _wait_until(func() -> bool: return current_scene is WarfireBoot, 15.0, "return to lobby"):
		return
	if not await _wait_until(func() -> bool:
		return root.get_node_or_null("NetworkRuntime") == null \
			and root.multiplayer.multiplayer_peer == null \
			and not FileAccess.file_exists(WarfireBattleSessionConfig.USER_SESSION_PATH)
	, 8.0, "network cleanup"):
		return
	if _role == "owner":
		_remove_user_file(BACKEND_SESSION_DEFAULT)
	_remove_user_file(_backend_session_path)
	print("WARFIRE_LAN_CLIENT_COMPLETE role=%s tick=%d reconnect_successes=%d" % [_role, tick_at_exit, reconnect_successes])


func _drive_owner_lobby(panel: WarfireOnlineLobbyPanel) -> void:
	if not await _wait_until(func() -> bool: return not panel.create_room_button.disabled and panel.map_buttons.size() == 2, 10.0, "create room controls ready"):
		return
	await _capture_viewport("owner-create-browser.png")
	panel.create_room_button.emit_signal("pressed")
	if not await _wait_until(func() -> bool: return panel.current_view == "room" and not panel.current_room.is_empty(), 15.0, "room created"):
		return
	var room_id := str(panel.current_room.get("id", ""))
	if room_id.is_empty():
		_fail("created room id missing")
		return
	_write_marker("owner_room_created", room_id)
	await _capture_viewport("owner-room.png")
	print("WARFIRE_LAN_CLIENT_ROOM role=owner code=%s" % str(panel.current_room.get("roomCode", "")))
	if not await _wait_until(func() -> bool: return panel.ready_button.visible and not panel.ready_button.disabled, 10.0, "owner ready button"):
		return
	panel.ready_button.emit_signal("pressed")
	if not await _wait_until(func() -> bool: return _local_member_ready(panel), 10.0, "owner ready acknowledged"):
		return
	_copy_user_file("user://lan_owner_backend_session.json", BACKEND_SESSION_DEFAULT)
	print("WARFIRE_LAN_CLIENT_READY role=owner waiting_for_member=true")
	if not await _wait_until(func() -> bool: return panel.start_button.visible and not panel.start_button.disabled, 60.0, "owner start enabled"):
		return
	panel.start_button.emit_signal("pressed")


func _drive_member_lobby(panel: WarfireOnlineLobbyPanel) -> void:
	if not await _wait_for_marker("owner_room_created", 60.0):
		_fail("member did not observe owner room marker")
		return
	var room_id := _read_marker("owner_room_created")
	var deadline := Time.get_ticks_msec() + 45000
	while not panel.join_buttons.has(room_id) and Time.get_ticks_msec() < deadline and not _failed:
		if panel.current_view == "browser" and panel._busy_operation == "":
			await panel._on_refresh_rooms_pressed()
		await _wait_frames(4)
	if not panel.join_buttons.has(room_id):
		_fail("owner room did not appear in room list")
		return
	panel.join_buttons[room_id].emit_signal("pressed")
	if not await _wait_until(func() -> bool: return panel.current_view == "room" and not panel.current_room.is_empty(), 15.0, "member joined room"):
		return
	await _capture_viewport("member-room.png")
	print("WARFIRE_LAN_CLIENT_ROOM role=member code=%s" % str(panel.current_room.get("roomCode", "")))
	if not await _wait_until(func() -> bool: return panel.ready_button.visible and not panel.ready_button.disabled, 10.0, "member ready button"):
		return
	panel.ready_button.emit_signal("pressed")
	if not await _wait_until(func() -> bool: return _local_member_ready(panel), 10.0, "member ready acknowledged"):
		return
	panel._app_in_background = true
	panel._stop_poll_timer()
	print("WARFIRE_LAN_CLIENT_READY role=member waiting_for_owner_battle=true")
	if not await _wait_for_marker("owner_battle_loaded", 60.0):
		_fail("member did not observe owner Battle load")
		return
	panel._app_in_background = false
	await panel._on_poll_timer_timeout()


func _drive_owner_reconnect(battle: WarfireBattleController) -> void:
	var network_client := battle.network_client
	if network_client == null:
		_fail("owner reconnect client missing")
		return
	var tick_before := battle.simulation.world.tick
	print("WARFIRE_LAN_CLIENT_RECONNECT_START role=owner tick=%d" % tick_before)
	network_client._close_network_peer()
	network_client._on_server_disconnected()
	if network_client.state != WarfireBattleNetworkClient.STATE_RECONNECTING:
		_fail("owner disconnect did not enter RECONNECTING")
		return
	if not await _wait_until(func() -> bool:
		return battle.network_client != null \
			and battle.network_client.state == WarfireBattleNetworkClient.STATE_LIVE \
			and battle.network_client.reconnect_successes >= 1
	, 45.0, "owner auto reconnect"):
		return
	if not await _wait_until(func() -> bool:
		return battle.simulation.world.tick >= tick_before \
			and battle.network_client.state == WarfireBattleNetworkClient.STATE_LIVE
	, 20.0, "resynced tick after reconnect"):
		return
	if not await _issue_and_wait_command(battle, "post_reconnect_owner"):
		return
	await _capture_viewport("owner-battle-reconnected.png")
	_write_marker("owner_reconnected", "1")
	print("WARFIRE_LAN_CLIENT_RECONNECTED role=owner attempts=%d tick=%d" % [
		battle.network_client.reconnect_attempts,
		battle.simulation.world.tick,
	])


func _issue_and_wait_command(battle: WarfireBattleController, phase: String) -> bool:
	var resource_id := 0
	for entity_id in battle.simulation.world.entity_ids_sorted(WarfireEntityState.Kind.RESOURCE):
		resource_id = entity_id
		break
	if resource_id <= 0:
		_fail("no visible resource for %s command" % phase)
		return false
	_last_command_result = {}
	battle._select_initial_workers()
	var issued: Dictionary = battle._issue_gather(resource_id)
	if not bool(issued.get("accepted", false)):
		_fail("command issue failed during %s: %s" % [phase, str(issued.get("reason", "unknown"))])
		return false
	_last_command_id = str(issued.get("command_id", ""))
	if not await _wait_until(func() -> bool:
		return not _last_command_result.is_empty() and str(_last_command_result.get("command_id", "")) == _last_command_id
	, 12.0, "%s command result" % phase):
		return false
	if not bool(_last_command_result.get("accepted", false)):
		_fail("command rejected during %s: %s" % [phase, str(_last_command_result.get("reason", "unknown"))])
		return false
	return true


func _on_command_result(command_id: String, accepted: bool, reason: String) -> void:
	_last_command_result = {"command_id": command_id, "accepted": accepted, "reason": reason}


func _local_member_ready(panel: WarfireOnlineLobbyPanel) -> bool:
	var member := panel._find_local_member()
	return not member.is_empty() and bool(member.get("ready", false))


func _capture_viewport(file_name: String) -> void:
	if _capture_dir.is_empty() or DisplayServer.get_name() == "headless":
		return
	await RenderingServer.frame_post_draw
	await RenderingServer.frame_post_draw
	var image := root.get_texture().get_image()
	if image == null:
		_fail("viewport screenshot unavailable")
		return
	var error := image.save_png(_capture_dir.path_join(file_name))
	if error != OK:
		_fail("viewport screenshot save failed")


func _marker_path(name: String) -> String:
	return _sync_dir.path_join(name)


func _write_marker(name: String, value: String) -> void:
	var file := FileAccess.open(_marker_path(name), FileAccess.WRITE)
	if file != null:
		file.store_string(value)
		file.close()


func _read_marker(name: String) -> String:
	var path := _marker_path(name)
	if not FileAccess.file_exists(path):
		return ""
	return FileAccess.get_file_as_string(path).strip_edges()


func _marker_exists(name: String) -> bool:
	return FileAccess.file_exists(_marker_path(name))


func _wait_for_marker(name: String, timeout_seconds: float) -> bool:
	return await _wait_until(func() -> bool: return _marker_exists(name), timeout_seconds, "marker %s" % name)


func _copy_user_file(source_path: String, target_path: String) -> void:
	if not FileAccess.file_exists(source_path):
		_fail("missing source session file")
		return
	var data := FileAccess.get_file_as_bytes(source_path)
	var file := FileAccess.open(target_path, FileAccess.WRITE)
	if file == null:
		_fail("could not write target session file")
		return
	file.store_buffer(data)
	file.close()


func _remove_user_file(path: String) -> void:
	if FileAccess.file_exists(path):
		DirAccess.remove_absolute(ProjectSettings.globalize_path(path))


func _wait_frames(count: int) -> void:
	for _index in range(count):
		await process_frame


func _wait_until(predicate: Callable, timeout_seconds: float, description: String) -> bool:
	var deadline := Time.get_ticks_msec() + int(timeout_seconds * 1000.0)
	while Time.get_ticks_msec() < deadline:
		if _failed:
			return false
		if bool(predicate.call()):
			return true
		await process_frame
	_fail("timeout waiting for %s" % description)
	return false


func _wait_until_done() -> bool:
	return not _failed


func _fail(message: String) -> void:
	if _failed:
		return
	_failed = true
	_failures.append(message)
	print("WARFIRE_ONLINE_UI_FAILURE role=%s message=%s" % [_role, message])
