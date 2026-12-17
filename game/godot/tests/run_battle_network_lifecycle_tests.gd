extends SceneTree

const BATTLE_SCENE := "res://scenes/game/Battle.tscn"
const MATCH_ID := "77777777-7777-4777-8777-000000000001"
const ROOM_ID := "55555555-5555-4555-8555-000000000009"
const PLAYER_ID := "11111111-1111-4111-8111-111111111111"
const SERVER_HOST := "127.0.0.1"
const SERVER_PORT := 17999
const INITIAL_TICKET := "SECRET-LIFECYCLE-INITIAL-TICKET-DO-NOT-LOG"
const REFRESHED_TICKET := "SECRET-LIFECYCLE-REFRESHED-TICKET-DO-NOT-LOG"
const TEST_TOKEN := "SECRET-LIFECYCLE-TOKEN-DO-NOT-LOG"
const TEST_SESSION_PATH := "user://battle_lifecycle_backend_session.json"

var checks: int = 0
var failures: Array[String] = []
var catalog_hash: String = ""
var _had_network_session := false
var _previous_network_session := ""
var _saved_env: Dictionary = {}


class FakeTransport extends WarfireBackendTransport:
	var responses: Array = []
	var requests: Array = []

	func execute(request: Dictionary) -> Dictionary:
		requests.append(request.duplicate(true))
		if responses.is_empty():
			return {"ok": false, "http_status": 0, "body": "", "error_code": "FAKE_EMPTY", "message": "fake empty"}
		var response: Variant = responses.pop_front()
		if response is Dictionary:
			return (response as Dictionary).duplicate(true)
		return {"ok": false, "http_status": 0, "body": "", "error_code": "FAKE_INVALID", "message": "fake invalid"}

	func cancel() -> void:
		pass


func _initialize() -> void:
	call_deferred("_run")


func _run() -> void:
	_backup_files_and_environment()
	var registry := WarfireContentRegistry.new()
	var errors := registry.load_pack("res://data/content_packs/core.base/manifest.json")
	_check(errors.is_empty(), "content pack loads")
	catalog_hash = registry.catalog_hash
	_clear_network_env()
	await _test_network_battle_ui_and_match_cleanup()
	await _test_active_network_exit_and_reconnect_ticket_mapping()
	await _test_controller_shutdown_outside_tree_is_safe()
	_restore_files_and_environment()
	if failures.is_empty():
		print("BATTLE NETWORK LIFECYCLE TESTS PASSED: %d checks" % checks)
		quit(0)
	else:
		print("BATTLE NETWORK LIFECYCLE TESTS FAILED: %d/%d checks failed" % [failures.size(), checks])
		for failure in failures:
			print(" - ", failure)
		quit(1)


func _test_controller_shutdown_outside_tree_is_safe() -> void:
	var battle := WarfireBattleController.new()
	var client := WarfireBattleNetworkClient.new()
	battle.network_client = client
	_check(not battle.is_inside_tree(), "controller cleanup fixture is outside tree")
	battle._shutdown_network_client()
	_check(client.state == WarfireBattleNetworkClient.STATE_STOPPED, "controller cleanup outside tree stops network client")
	_check(battle.network_client == null, "controller cleanup outside tree clears network client reference")
	battle.free()
	if is_instance_valid(client) and not client.is_queued_for_deletion():
		client.free()
	await process_frame
	_check(not is_instance_valid(client), "controller cleanup outside tree releases queued client")


func _test_network_battle_ui_and_match_cleanup() -> void:
	_write_network_session()
	var change_error := change_scene_to_file(BATTLE_SCENE)
	_check(change_error == OK, "network battle scene loads")
	await _wait_frames(4)
	var battle := current_scene as WarfireBattleController
	if battle == null:
		_check(false, "network battle controller becomes active scene")
		return
	_check(battle.is_network_mode, "valid handoff session starts Battle in network mode")
	var network_ready_difficulty_controls := 0
	for ready_button in battle.ready_overlay.find_children("*", "Button", true, false):
		if (ready_button as Button).text.strip_edges() in ["轻松", "标准", "强硬"]:
			network_ready_difficulty_controls += 1
	_check(network_ready_difficulty_controls == 0, "network ready overlay has no local AI difficulty buttons")
	_check(battle.ready_subtitle_label != null and not battle.ready_subtitle_label.text.contains("AI"), "network ready subtitle stays multiplayer-specific")
	_check(not FileAccess.file_exists(WarfireBattleSessionConfig.USER_SESSION_PATH), "Battle consumes one-shot network session handoff on load")
	_check(battle.network_client != null, "network runtime client is created")
	if battle.network_client != null:
		battle.network_client.shutdown()
	_check(not battle.match_restart_button.visible and battle.match_restart_button.disabled, "network match disables local rematch")
	_check(battle.match_exit_button.text == "返回大厅", "network result exit returns to lobby")
	_check(battle.network_status_overlay != null and battle.network_status_overlay.mouse_filter == Control.MOUSE_FILTER_STOP, "network status overlay blocks input")
	_check(not battle.network_status_overlay.visible, "network status overlay starts hidden")
	_check(battle.ready_network_status_label != null, "network ready overlay exposes a dynamic state label")
	battle._on_network_state_changed(WarfireBattleNetworkClient.STATE_CONNECTING, "正在连接战场服务器…")
	_check(battle.ready_network_status_label.text == "正在连接战场服务器…", "ready overlay shows CONNECTING state")
	battle._on_network_state_changed(WarfireBattleNetworkClient.STATE_AUTHENTICATING, "正在验证联机票据…")
	_check(battle.ready_network_status_label.text == "正在验证联机票据…", "ready overlay shows AUTHENTICATING state")
	battle._on_network_state_changed(WarfireBattleNetworkClient.STATE_AUTHENTICATED, "身份验证完成")
	_check(battle.ready_network_status_label.text == "身份验证完成，等待首个权威快照…", "ready overlay shows AUTHENTICATED waiting-for-snapshot state")
	battle._on_network_state_changed(WarfireBattleNetworkClient.STATE_LIVE, "已连接权威战场")
	_check(battle.ready_network_status_label.text == "正在同步权威快照…", "ready overlay shows waiting-for-first-snapshot state")
	battle._on_network_state_changed(WarfireBattleNetworkClient.STATE_RECONNECTING, "正在进行第 1/3 次联机重连…")
	_check(battle.network_status_overlay.visible, "RECONNECTING shows blocking status overlay")
	_check(battle.network_status_title_label.text == "联机重连中", "reconnect overlay title is explicit")
	_check(battle.ready_network_status_label.text == "连接中断，正在重连…", "ready overlay shows reconnect state")
	battle._on_network_state_changed(WarfireBattleNetworkClient.STATE_LIVE, "已恢复联机连接")
	_check(not battle.network_status_overlay.visible, "LIVE snapshot state hides reconnect overlay")
	battle._on_network_connection_failed("NETWORK_RECONNECT_EXHAUSTED")
	_check(battle.network_status_overlay.visible, "terminal reconnect failure shows returnable overlay")
	_check(battle.ready_network_status_label.text == "联机连接失败，请返回大厅", "ready overlay shows terminal failure state")
	_check(battle.network_status_title_label.text == "联机连接失败", "terminal overlay title is explicit")
	_check(battle.network_status_message_label.text.contains("多次重连失败"), "terminal overlay explains reconnect exhaustion")
	var expired_message := battle._network_failure_message("RECONNECT_WINDOW_EXPIRED")
	_check(expired_message.contains("无法重新加入") and not expired_message.contains("已释放"), "reconnect window expiry does not claim seat release")
	battle._hide_network_status()

	battle._match_end_shown = false
	battle.simulation.world.match_phase = "ENDED"
	battle.simulation.world.winner_team_id = 1
	battle.simulation.world.match_end_reason = "BASE_DESTROYED"
	battle._show_match_end()
	_check(battle.match_result_label.text == "胜利", "network MATCH_END renders victory")
	_check(battle.match_summary_label.text.contains("结束原因"), "network victory includes end reason")
	_check(not battle.match_restart_button.visible, "network victory hides local rematch")

	battle._match_end_shown = false
	battle.simulation.world.winner_team_id = 2
	battle._show_match_end()
	_check(battle.match_result_label.text == "战败", "network MATCH_END renders defeat")
	_check(battle.match_summary_label.text.contains("结束原因"), "network defeat includes end reason")

	battle._match_end_shown = false
	battle.simulation.world.winner_team_id = -1
	battle.simulation.world.match_end_reason = "TIME_LIMIT"
	battle._show_match_end()
	_check(battle.match_result_label.text == "平局", "network MATCH_END renders draw")
	_check(battle.match_summary_label.text.contains("双方指标相同"), "network time-limit draw explains result")

	_write_network_session()
	battle._network_match_cleaned_up = false
	battle._on_network_match_ended(-1, "TIME_LIMIT")
	await _wait_frames(2)
	_check(not FileAccess.file_exists(WarfireBattleSessionConfig.USER_SESSION_PATH), "network match end clears session handoff file")
	_check(root.get_node_or_null("NetworkRuntime") == null, "network match end releases NetworkRuntime")
	_check(root.multiplayer.multiplayer_peer == null, "network match end releases multiplayer peer")

	battle._exit_game()
	await _wait_frames(4)
	_check(current_scene is WarfireBoot, "exit from network result returns to Godot lobby")


func _test_active_network_exit_and_reconnect_ticket_mapping() -> void:
	_write_network_session()
	var change_error := change_scene_to_file(BATTLE_SCENE)
	_check(change_error == OK, "second network battle scene loads")
	await _wait_frames(4)
	var battle := current_scene as WarfireBattleController
	if battle == null:
		_check(false, "second network battle controller becomes active scene")
		return
	_check(root.get_node_or_null("NetworkRuntime") != null, "active network battle owns NetworkRuntime before exit")
	_check(battle.reconnect_backend_client != null, "room handoff creates reconnect control-plane client")

	var transport := FakeTransport.new()
	var client := WarfireBackendClient.new()
	client.name = "LifecycleFakeBackendClient"
	client.session_path = TEST_SESSION_PATH
	var configured := client.configure({"configured": true, "base_url": "http://127.0.0.1:8080"}, transport)
	_check(bool(configured.get("ok", false)), "fake reconnect control client configures")
	var saved_session := client.session.save(PLAYER_ID, "LifecycleTester", TEST_TOKEN, TEST_SESSION_PATH)
	_check(bool(saved_session.get("ok", false)), "fake reconnect backend session saves")
	if battle.reconnect_backend_client != null and is_instance_valid(battle.reconnect_backend_client):
		if battle.reconnect_backend_client.is_inside_tree():
			battle.reconnect_backend_client.queue_free()
		else:
			battle.reconnect_backend_client.free()
	battle.add_child(client)
	battle.reconnect_backend_client = client

	transport.responses.append(_ok_response(200, _join_ticket_payload(REFRESHED_TICKET)))
	var refreshed: Dictionary = await battle._fetch_reconnect_ticket(ROOM_ID)
	_check(bool(refreshed.get("ok", false)), "controller fetches fresh join ticket for reconnect")
	_check(str(refreshed.get("join_ticket", "")) == REFRESHED_TICKET, "controller maps join ticket response for network client")
	_check(str(refreshed.get("match_id", "")) == MATCH_ID and int(refreshed.get("server_port", 0)) == SERVER_PORT, "controller preserves match and endpoint in reconnect payload")
	var refreshed_log := "\n".join(client.get_log_entries())
	_check(not refreshed_log.contains(TEST_TOKEN) and not refreshed_log.contains(REFRESHED_TICKET), "reconnect ticket refresh logs no token or ticket")

	transport.responses.append(_ok_response(409, {"error": "ROOM_NOT_IN_MATCH", "message": "ROOM_NOT_IN_MATCH"}))
	var rejected: Dictionary = await battle._fetch_reconnect_ticket(ROOM_ID)
	_check(not bool(rejected.get("ok", true)) and str(rejected.get("error", "")) == "ROOM_NOT_IN_MATCH", "rejected reconnect ticket returns stable backend error")
	_check(not bool(rejected.get("recoverable", true)), "room-not-in-match reconnect error is nonrecoverable")

	transport.responses.append({
		"ok": false,
		"http_status": 0,
		"body": "",
		"error_code": "REQUEST_TIMEOUT",
		"message": "timeout",
	})
	var timeout_result: Dictionary = await battle._fetch_reconnect_ticket(ROOM_ID)
	_check(str(timeout_result.get("error", "")) == "REQUEST_TIMEOUT" and bool(timeout_result.get("recoverable", false)), "timeout ticket refresh is recoverable")

	transport.responses.append(_ok_response(200, _join_ticket_payload(REFRESHED_TICKET, "88888888-8888-4888-8888-000000000008")))
	var wrong_match: Dictionary = await battle._fetch_reconnect_ticket(ROOM_ID)
	_check(str(wrong_match.get("error", "")) == "NETWORK_RECONNECT_MATCH_CHANGED" and not bool(wrong_match.get("recoverable", true)), "changed match id fails reconnect closed")

	_write_network_session()
	battle._exit_game()
	await _wait_frames(5)
	_check(current_scene is WarfireBoot, "active network exit returns to lobby")
	_check(root.get_node_or_null("NetworkRuntime") == null, "active network exit removes root NetworkRuntime")
	_check(root.multiplayer.multiplayer_peer == null, "active network exit clears global multiplayer peer")
	_check(not FileAccess.file_exists(WarfireBattleSessionConfig.USER_SESSION_PATH), "active network exit clears handoff session file")
	_check(WarfireBattleController.debug_qa_enabled(false, true, true) == false, "release QA gate remains fail-closed")
	transport.free()


func _join_ticket_payload(ticket: String, match_id: String = MATCH_ID) -> Dictionary:
	return {
		"roomId": ROOM_ID,
		"matchId": match_id,
		"serverHost": SERVER_HOST,
		"serverPort": SERVER_PORT,
		"protocolVersion": WarfireGameProtocol.PROTOCOL_VERSION,
		"contentCatalogHash": catalog_hash,
		"joinTicket": ticket,
	}


func _write_network_session() -> void:
	var saved := WarfireBattleSessionConfig.save_user_session({
		"match_id": MATCH_ID,
		"map_id": "map.warfire_crossroads",
		"server_host": SERVER_HOST,
		"server_port": SERVER_PORT,
		"join_ticket": INITIAL_TICKET,
		"room_id": ROOM_ID,
		"protocol_version": WarfireGameProtocol.PROTOCOL_VERSION,
		"content_catalog_hash": catalog_hash,
	})
	_check(bool(saved.get("ok", false)), "network session fixture saves")


func _ok_response(status: int, payload: Dictionary) -> Dictionary:
	return {
		"ok": true,
		"http_status": status,
		"body": JSON.stringify(payload),
		"error_code": "",
		"message": "",
	}


func _clear_network_env() -> void:
	for key in ["WARFIRE_JOIN_TICKET", "WARFIRE_JOIN_TICKET_RECONNECT", "WARFIRE_MATCH_ID", "WARFIRE_MAP_ID", "WARFIRE_SERVER_HOST", "WARFIRE_SERVER_PORT"]:
		OS.set_environment(key, "")


func _backup_files_and_environment() -> void:
	var env_keys := ["WARFIRE_JOIN_TICKET", "WARFIRE_JOIN_TICKET_RECONNECT", "WARFIRE_MATCH_ID", "WARFIRE_MAP_ID", "WARFIRE_SERVER_HOST", "WARFIRE_SERVER_PORT"]
	for key in env_keys:
		_saved_env[key] = OS.get_environment(key)
	_had_network_session = FileAccess.file_exists(WarfireBattleSessionConfig.USER_SESSION_PATH)
	if _had_network_session:
		_previous_network_session = FileAccess.get_file_as_string(WarfireBattleSessionConfig.USER_SESSION_PATH)
	WarfireBattleSessionConfig.clear_user_session()
	if FileAccess.file_exists(TEST_SESSION_PATH):
		DirAccess.remove_absolute(ProjectSettings.globalize_path(TEST_SESSION_PATH))


func _restore_files_and_environment() -> void:
	WarfireBattleSessionConfig.clear_user_session()
	if _had_network_session:
		var file := FileAccess.open(WarfireBattleSessionConfig.USER_SESSION_PATH, FileAccess.WRITE)
		if file != null:
			file.store_string(_previous_network_session)
			file.close()
	if FileAccess.file_exists(TEST_SESSION_PATH):
		DirAccess.remove_absolute(ProjectSettings.globalize_path(TEST_SESSION_PATH))
	for key in _saved_env:
		OS.set_environment(str(key), str(_saved_env[key]))


func _wait_frames(count: int) -> void:
	for _index in range(count):
		await process_frame


func _check(condition: bool, message: String) -> void:
	checks += 1
	if not condition:
		failures.append(message)
