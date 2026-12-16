extends SceneTree

const MATCH_ID := "match.client.reconnect.test"
const ROOM_ID := "55555555-5555-4555-8555-000000000001"
const SERVER_HOST := "127.0.0.1"
const SERVER_PORT := 17777
const INITIAL_TICKET := "SECRET-INITIAL-TICKET-DO-NOT-LOG"
const RECONNECT_TICKET_ONE := "SECRET-RECONNECT-TICKET-ONE-DO-NOT-LOG"
const RECONNECT_TICKET_TWO := "SECRET-RECONNECT-TICKET-TWO-DO-NOT-LOG"

var checks: int = 0
var failures: Array[String] = []
var registry: WarfireContentRegistry
var base_view: Dictionary = {}
var state_hash: String = ""
var _message_sequence: int = 1


class TestNetworkClient extends WarfireBattleNetworkClient:
	var establish_calls: Array = []
	var close_calls: int = 0
	var sent_messages: Array = []
	var state_events: Array = []
	var command_results: Array = []
	var snapshots: Array = []
	var match_ends: Array = []
	var failures_reported: Array = []

	func _establish_connection() -> Dictionary:
		establish_calls.append(join_ticket)
		return {"ok": true, "error": ""}

	func _close_network_peer() -> void:
		close_calls += 1

	func _dispatch_encoded(packet: PackedByteArray) -> void:
		var decoded := WarfireGameProtocol.decode(packet)
		if bool(decoded.get("ok", false)):
			sent_messages.append(decoded.get("message", {}))

	func record_state(next_state: String, message: String) -> void:
		state_events.append({"state": next_state, "message": message})

	func record_command_result(command_id: String, accepted: bool, reason: String) -> void:
		command_results.append({"command_id": command_id, "accepted": accepted, "reason": reason})

	func record_snapshot(world: WarfireWorldState) -> void:
		snapshots.append(world.tick)

	func record_match_end(winner_team_id: int, reason: String) -> void:
		match_ends.append({"winner": winner_team_id, "reason": reason})

	func record_failure(reason: String) -> void:
		failures_reported.append(reason)


class TicketProvider extends RefCounted:
	var responses: Array = []
	var calls: Array = []

	func provide_ticket(room_id: String) -> Dictionary:
		calls.append(room_id)
		if responses.is_empty():
			return {"ok": false, "error": "ROOM_NOT_IN_MATCH", "recoverable": false}
		var value: Variant = responses.pop_front()
		if value is Dictionary:
			return (value as Dictionary).duplicate(true)
		return {"ok": false, "error": "TEST_PROVIDER_INVALID", "recoverable": false}


func _initialize() -> void:
	call_deferred("_run")


func _run() -> void:
	registry = WarfireContentRegistry.new()
	var errors := registry.load_pack("res://data/content_packs/core.base/manifest.json")
	_check(errors.is_empty(), "content pack loads")
	var runner := WarfireSimulationRunner.new()
	var specs := [
		{"player_id": 1, "team_id": 1, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team1.slot1", "team_slot": 1},
		{"player_id": 2, "team_id": 2, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team2.slot1", "team_slot": 1},
	]
	errors = runner.start_match(registry, "map.warfire_crossroads", specs, 20261216)
	_check(errors.is_empty(), "simulation starts for snapshot fixtures")
	base_view = WarfireSnapshotFilter.for_player(runner.world, registry, 1)
	state_hash = WarfireSnapshotSerializer.state_hash(runner.world)

	await _test_initial_flow_and_shutdown()
	await _test_duplicate_command_ack_is_ignored()
	await _test_shutdown_after_tree_detach_is_safe()
	await _test_reconnect_success_with_fresh_ticket()
	await _test_reconnect_player_already_connected_retry()
	await _test_reconnect_rejects_reused_ticket()
	await _test_reconnect_provider_nonrecoverable_error()
	await _test_reconnect_attempts_are_bounded()
	await _test_shutdown_cancels_pending_reconnect()
	await _test_reconnect_identity_change_fails_closed()
	await _test_auth_and_snapshot_validation()
	await _test_match_end_and_no_provider_disconnect()
	await _test_resume_activity_timeout()
	if failures.is_empty():
		print("BATTLE NETWORK CLIENT TESTS PASSED: %d checks" % checks)
		quit(0)
	else:
		print("BATTLE NETWORK CLIENT TESTS FAILED: %d/%d checks failed" % [failures.size(), checks])
		for failure in failures:
			print(" - ", failure)
		quit(1)


func _test_initial_flow_and_shutdown() -> void:
	var client := _create_client(null, false)
	var started: Dictionary = client.start()
	_check(bool(started.get("ok", false)), "initial client start succeeds")
	_check(client.state == WarfireBattleNetworkClient.STATE_CONNECTING, "initial state is CONNECTING")
	_check(client.establish_calls.size() == 1 and str(client.establish_calls[0]) == INITIAL_TICKET, "initial connection uses configured ticket")
	client._on_connected_to_server()
	var hello := _last_sent(client, WarfireGameProtocol.HELLO)
	_check(str(hello.get("payload", {}).get("join_ticket", "")) == INITIAL_TICKET, "first HELLO carries initial ticket")
	_feed_auth(client, true)
	_check(client.state == WarfireBattleNetworkClient.STATE_AUTHENTICATED, "accepted AUTH_RESULT enters AUTHENTICATED")
	_feed_snapshot(client, WarfireGameProtocol.RESYNC_RESPONSE, 10)
	_check(client.state == WarfireBattleNetworkClient.STATE_LIVE, "first valid snapshot enters LIVE")
	_check(client.last_snapshot_tick == 10 and client.snapshots == [10], "first snapshot tick is preserved")
	var command_result: Dictionary = client.send_command("GATHER", {"unit_ids": [1], "target_entity_id": 1})
	_check(bool(command_result.get("accepted", false)) and client.pending_commands.size() == 1, "LIVE client tracks pending command")
	var command_id := str(command_result.get("command_id", ""))
	_feed_server(client, WarfireGameProtocol.COMMAND_ACK, {"command_id": command_id, "accepted": true})
	_check(client.pending_commands.is_empty(), "command ACK clears pending command")
	_check(client.command_results.size() == 1 and bool(client.command_results[0].get("accepted", false)), "command ACK emits accepted result")
	client.request_resync()
	_check(not _last_sent(client, WarfireGameProtocol.RESYNC_REQUEST).is_empty(), "LIVE client can request RESYNC_RESPONSE")
	_feed_server(client, WarfireGameProtocol.PONG, {"client_time_ms": 123})
	_check(client.state == WarfireBattleNetworkClient.STATE_LIVE, "PONG keeps connection LIVE")
	client.shutdown()
	_check(client.state == WarfireBattleNetworkClient.STATE_STOPPED and client.local_player_id == 0, "shutdown enters terminal STOPPED and clears identity")
	client.shutdown()
	_check(client.state == WarfireBattleNetworkClient.STATE_STOPPED, "shutdown is idempotent")
	await _dispose_client(client)


func _test_duplicate_command_ack_is_ignored() -> void:
	var client := _create_client(null, false)
	await _bring_live(client, 10)
	var pending: Dictionary = client.send_command("MOVE", {"unit_ids": [1], "target_cell": [12, 12]})
	_check(bool(pending.get("accepted", false)), "duplicate ACK test command is pending")
	var command_id := str(pending.get("command_id", ""))
	_feed_server(client, WarfireGameProtocol.COMMAND_ACK, {"command_id": command_id, "accepted": true})
	_check(client.command_results.size() == 1, "first command ACK emits one result")
	_feed_server(client, WarfireGameProtocol.COMMAND_ACK, {"command_id": command_id, "accepted": true})
	_feed_server(client, WarfireGameProtocol.COMMAND_ACK, {"command_id": command_id, "accepted": false, "reason": "DUPLICATE"})
	_check(client.command_results.size() == 1, "duplicate command ACKs are ignored")
	_check(bool(client.command_results[0].get("accepted", false)) and str(client.command_results[0].get("reason", "")) == "", "first command ACK result is preserved")
	_check(client.state == WarfireBattleNetworkClient.STATE_LIVE, "duplicate command ACK does not change LIVE state")
	await _dispose_client(client)


func _test_shutdown_after_tree_detach_is_safe() -> void:
	var client := WarfireBattleNetworkClient.new()
	root.add_child(client)
	client._bind_multiplayer_signals()
	_check(client._multiplayer_signals_bound, "base client binds multiplayer signals while in tree")
	root.remove_child(client)
	client.shutdown()
	_check(client.state == WarfireBattleNetworkClient.STATE_STOPPED, "shutdown after tree detach enters STOPPED")
	_check(client.network_peer == null, "shutdown after tree detach leaves no network peer")
	_check(not client._multiplayer_signals_bound, "shutdown after tree detach clears signal binding state")
	if is_instance_valid(client) and not client.is_queued_for_deletion():
		client.free()


func _test_reconnect_success_with_fresh_ticket() -> void:
	var provider := TicketProvider.new()
	provider.responses.append(_ticket_response(RECONNECT_TICKET_ONE))
	var client := _create_client(provider, true)
	await _bring_live(client, 10)
	var pending: Dictionary = client.send_command("MOVE", {"unit_ids": [1], "target_cell": [12, 12]})
	_check(bool(pending.get("accepted", false)), "pending command exists before disconnect")
	client._on_server_disconnected()
	var reached_retry := await _wait_until(func() -> bool:
		return client.establish_calls.size() == 2 and provider.calls.size() == 1
	)
	_check(reached_retry, "disconnect starts reconnect and establishes a new attempt")
	_check(client.state == WarfireBattleNetworkClient.STATE_RECONNECTING, "reconnect state is explicit")
	_check(str(client.establish_calls[-1]) == RECONNECT_TICKET_ONE, "reconnect attempt uses freshly issued ticket")
	_check(provider.calls == [ROOM_ID], "ticket provider receives room id")
	_check(client.pending_commands.is_empty(), "disconnect clears pending commands instead of replaying them")
	_check(client.command_results.size() >= 1 and str(client.command_results[-1].get("reason", "")) == "RECONNECTED_UNKNOWN", "unconfirmed command is marked unknown result")
	_check(client.close_calls >= 1, "disconnect closes old peer before reconnecting")
	client._on_connected_to_server()
	var second_hello := _last_sent(client, WarfireGameProtocol.HELLO)
	_check(str(second_hello.get("payload", {}).get("join_ticket", "")) == RECONNECT_TICKET_ONE, "second HELLO uses fresh ticket")
	_check(_count_sent(client, WarfireGameProtocol.HELLO) == 2, "reconnect sends exactly one new HELLO")
	_feed_auth(client, true)
	_check(client.state == WarfireBattleNetworkClient.STATE_RECONNECTING, "reconnect waits for RESYNC_RESPONSE after auth")
	_feed_snapshot(client, WarfireGameProtocol.RESYNC_RESPONSE, 30)
	await _wait_frames(3)
	_check(client.state == WarfireBattleNetworkClient.STATE_LIVE, "RESYNC_RESPONSE restores LIVE")
	_check(client.reconnect_successes == 1, "successful reconnect increments counter")
	_check(client.reconnect_loop_active == false, "successful reconnect stops retry loop")
	_check(client.last_snapshot_tick == 30 and client.snapshots[-1] == 30, "resync restores authoritative tick")
	var after_reconnect: Dictionary = client.send_command("STOP", {"unit_ids": [1]})
	_check(bool(after_reconnect.get("accepted", false)), "commands work again after reconnect")
	await _dispose_client(client)


func _test_reconnect_player_already_connected_retry() -> void:
	var provider := TicketProvider.new()
	provider.responses.append(_ticket_response(RECONNECT_TICKET_ONE))
	provider.responses.append(_ticket_response(RECONNECT_TICKET_TWO))
	var client := _create_client(provider, true)
	await _bring_live(client, 10)
	client._on_server_disconnected()
	_check(await _wait_until(func() -> bool: return client.establish_calls.size() == 2), "first reconnect attempt starts")
	client._on_connected_to_server()
	_feed_auth(client, false, {"reason": "PLAYER_ALREADY_CONNECTED"})
	var retried := await _wait_until(func() -> bool: return client.establish_calls.size() == 3)
	_check(retried, "PLAYER_ALREADY_CONNECTED is retried with another fresh ticket")
	_check(client.state == WarfireBattleNetworkClient.STATE_RECONNECTING, "recoverable rejection keeps reconnect state")
	_check(provider.calls.size() == 2, "each recoverable rejection fetches a new ticket")
	_check(str(client.establish_calls[-1]) == RECONNECT_TICKET_TWO, "second reconnect uses newest ticket")
	client._on_connected_to_server()
	_feed_auth(client, true)
	_feed_snapshot(client, WarfireGameProtocol.RESYNC_RESPONSE, 20)
	await _wait_frames(2)
	_check(client.state == WarfireBattleNetworkClient.STATE_LIVE and client.reconnect_successes == 1, "retry eventually restores LIVE")
	await _dispose_client(client)


func _test_reconnect_rejects_reused_ticket() -> void:
	var provider := TicketProvider.new()
	provider.responses.append(_ticket_response(INITIAL_TICKET))
	var client := _create_client(provider, true)
	await _bring_live(client, 10)
	client._on_server_disconnected()
	_check(await _wait_until(func() -> bool: return client.state == WarfireBattleNetworkClient.STATE_FAILED), "reused ticket fails closed")
	_check(str(client.failures_reported[-1]) == "NETWORK_TICKET_REUSED", "reused ticket emits stable failure")
	_check(client.establish_calls.size() == 1, "reused ticket is never sent in a second connection attempt")
	await _dispose_client(client)


func _test_reconnect_provider_nonrecoverable_error() -> void:
	var provider := TicketProvider.new()
	provider.responses.append({"ok": false, "error": "ROOM_NOT_IN_MATCH", "recoverable": false})
	var client := _create_client(provider, true)
	await _bring_live(client, 10)
	client._on_server_disconnected()
	_check(await _wait_until(func() -> bool: return client.state == WarfireBattleNetworkClient.STATE_FAILED), "nonrecoverable ticket refresh fails")
	_check(str(client.failures_reported[-1]) == "ROOM_NOT_IN_MATCH", "ticket refresh error reason is preserved")
	_check(provider.calls.size() == 1 and client.establish_calls.size() == 1, "nonrecoverable ticket error makes no second connection")
	await _dispose_client(client)


func _test_reconnect_attempts_are_bounded() -> void:
	var provider := TicketProvider.new()
	provider.responses.append({"ok": false, "error": "REQUEST_TIMEOUT", "recoverable": true})
	provider.responses.append({"ok": false, "error": "NETWORK_UNREACHABLE", "recoverable": true})
	provider.responses.append(_ticket_response(RECONNECT_TICKET_ONE))
	var client := _create_client(provider, true)
	client.max_reconnect_attempts = 2
	client.reconnect_backoff_seconds = [0.0, 0.0]
	await _bring_live(client, 10)
	client._on_server_disconnected()
	_check(await _wait_until(func() -> bool: return client.state == WarfireBattleNetworkClient.STATE_FAILED), "reconnect attempt limit fails closed")
	_check(str(client.failures_reported[-1]) == "NETWORK_RECONNECT_EXHAUSTED", "attempt limit reports exhausted")
	_check(provider.calls.size() == 2 and client.establish_calls.size() == 1, "attempt limit makes exactly two ticket refresh attempts")
	await _dispose_client(client)


func _test_shutdown_cancels_pending_reconnect() -> void:
	var provider := TicketProvider.new()
	provider.responses.append({"ok": false, "error": "REQUEST_TIMEOUT", "recoverable": true})
	provider.responses.append(_ticket_response(RECONNECT_TICKET_ONE))
	var client := _create_client(provider, true)
	client.max_reconnect_attempts = 3
	client.reconnect_backoff_seconds = [0.0, 0.05, 0.05]
	await _bring_live(client, 10)
	client._on_server_disconnected()
	_check(await _wait_until(func() -> bool: return provider.calls.size() == 1), "first reconnect ticket fetch starts")
	client.shutdown()
	var calls_at_stop := provider.calls.size()
	await create_timer(0.1).timeout
	_check(client.state == WarfireBattleNetworkClient.STATE_STOPPED, "shutdown stops active reconnect")
	_check(provider.calls.size() == calls_at_stop, "shutdown prevents future ticket refresh attempts")
	_check(client.snapshots.size() == 1, "shutdown does not apply a late snapshot")
	await _dispose_client(client)


func _test_reconnect_identity_change_fails_closed() -> void:
	var provider := TicketProvider.new()
	provider.responses.append(_ticket_response(RECONNECT_TICKET_ONE))
	provider.responses.append(_ticket_response(RECONNECT_TICKET_TWO))
	var client := _create_client(provider, true)
	await _bring_live(client, 10)
	client._on_server_disconnected()
	_check(await _wait_until(func() -> bool: return client.establish_calls.size() == 2), "reconnect attempt starts for identity test")
	client._on_connected_to_server()
	_feed_auth(client, true, {"player_id": 2, "team_id": 2})
	await _wait_frames(3)
	_check(client.state == WarfireBattleNetworkClient.STATE_FAILED, "changed reconnect identity fails closed")
	_check(str(client.failures_reported[-1]) == "RECONNECT_IDENTITY_CHANGED", "identity change reports stable reason")
	_check(provider.calls.size() == 1, "identity change does not keep retrying")
	await _dispose_client(client)


func _test_auth_and_snapshot_validation() -> void:
	var auth_client := _create_client(null, false)
	auth_client.start()
	auth_client._on_connected_to_server()
	_feed_auth(auth_client, true, {"simulation_version": "0.0.0"})
	_check(auth_client.state == WarfireBattleNetworkClient.STATE_FAILED and str(auth_client.failures_reported[-1]) == "AUTH_SIMULATION_MISMATCH", "AUTH simulation mismatch fails closed")
	await _dispose_client(auth_client)

	var catalog_client := _create_client(null, false)
	catalog_client.start()
	catalog_client._on_connected_to_server()
	_feed_auth(catalog_client, true, {"content_catalog_hash": "sha256:" + "0".repeat(64)})
	_check(catalog_client.state == WarfireBattleNetworkClient.STATE_FAILED and str(catalog_client.failures_reported[-1]) == "AUTH_CATALOG_MISMATCH", "AUTH catalog mismatch fails closed")
	await _dispose_client(catalog_client)

	var viewer_client := _create_client(null, false)
	viewer_client.start()
	viewer_client._on_connected_to_server()
	_feed_auth(viewer_client, true)
	_feed_snapshot(viewer_client, WarfireGameProtocol.RESYNC_RESPONSE, 10, {"viewer_player_id": 2})
	_check(viewer_client.state == WarfireBattleNetworkClient.STATE_FAILED and str(viewer_client.failures_reported[-1]) == "SNAPSHOT_VIEWER_INVALID", "snapshot viewer mismatch fails closed")
	await _dispose_client(viewer_client)

	var tick_client := _create_client(null, false)
	tick_client.start()
	tick_client._on_connected_to_server()
	_feed_auth(tick_client, true)
	_feed_snapshot(tick_client, WarfireGameProtocol.RESYNC_RESPONSE, 10, {}, 11)
	_check(tick_client.state == WarfireBattleNetworkClient.STATE_FAILED and str(tick_client.failures_reported[-1]) == "SNAPSHOT_TICK_MISMATCH", "snapshot wrapper/view tick mismatch fails closed")
	await _dispose_client(tick_client)

	var hash_client := _create_client(null, false)
	hash_client.start()
	hash_client._on_connected_to_server()
	_feed_auth(hash_client, true)
	_feed_snapshot(hash_client, WarfireGameProtocol.RESYNC_RESPONSE, 10, {}, -1, "sha256:bad")
	_check(hash_client.state == WarfireBattleNetworkClient.STATE_FAILED and str(hash_client.failures_reported[-1]) == "SNAPSHOT_STATE_HASH_INVALID", "snapshot invalid state hash fails closed")
	await _dispose_client(hash_client)

	var regress_client := _create_client(null, false)
	await _bring_live(regress_client, 20)
	_feed_snapshot(regress_client, WarfireGameProtocol.FULL_SNAPSHOT, 10)
	_check(regress_client.state == WarfireBattleNetworkClient.STATE_FAILED and str(regress_client.failures_reported[-1]) == "SNAPSHOT_TICK_REGRESSED", "non-monotonic snapshot tick fails closed")
	await _dispose_client(regress_client)

	var match_client := _create_client(null, false)
	match_client.start()
	match_client._on_connected_to_server()
	var wrong_envelope := WarfireGameProtocol.make_message(WarfireGameProtocol.PONG, 1, {}, "other.match")
	match_client._process_decoded_server_message(wrong_envelope)
	_check(match_client.state == WarfireBattleNetworkClient.STATE_FAILED and str(match_client.failures_reported[-1]) == "SERVER_MATCH_ID_MISMATCH", "server envelope match id mismatch fails closed")
	await _dispose_client(match_client)


func _test_match_end_and_no_provider_disconnect() -> void:
	var provider := TicketProvider.new()
	var client := _create_client(provider, true)
	await _bring_live(client, 10)
	_feed_server(client, WarfireGameProtocol.MATCH_END, {
		"winner_team_id": 1,
		"reason": "BASE_DESTROYED",
		"tick": 20,
		"state_hash": state_hash,
	})
	_check(client.state == WarfireBattleNetworkClient.STATE_ENDED, "MATCH_END enters terminal ENDED state")
	_check(client.match_ends.size() == 1 and int(client.match_ends[0].get("winner", -1)) == 1, "MATCH_END emits winner and reason")
	_check(str(client.match_ends[0].get("reason", "")) == "BASE_DESTROYED", "MATCH_END preserves reason")
	client._on_server_disconnected()
	_check(client.state == WarfireBattleNetworkClient.STATE_ENDED and provider.calls.is_empty(), "MATCH_END never triggers reconnect")
	await _dispose_client(client)

	var no_provider := _create_client(null, false)
	await _bring_live(no_provider, 10)
	no_provider._on_server_disconnected()
	_check(no_provider.state == WarfireBattleNetworkClient.STATE_FAILED and str(no_provider.failures_reported[-1]) == "SERVER_DISCONNECTED", "disconnect without reconnect ticket capability fails closed")
	await _dispose_client(no_provider)


func _test_resume_activity_timeout() -> void:
	var provider := TicketProvider.new()
	provider.responses.append(_ticket_response(RECONNECT_TICKET_ONE))
	var client := _create_client(provider, true)
	await _bring_live(client, 10)
	client._last_server_activity_msec = Time.get_ticks_msec() - 20000
	client.check_connection_after_resume()
	_check(await _wait_until(func() -> bool: return client.establish_calls.size() == 2), "resume detects stale server activity and reconnects")
	_check(client.state == WarfireBattleNetworkClient.STATE_RECONNECTING, "stale resume reconnect enters explicit state")
	await _dispose_client(client)


func _create_client(provider: Variant, with_room: bool) -> TestNetworkClient:
	var client := TestNetworkClient.new()
	client.max_reconnect_attempts = 3
	client.reconnect_backoff_seconds = [0.0, 0.0, 0.0]
	var config := _network_config(INITIAL_TICKET)
	if not with_room:
		config.erase("room_id")
	var provider_callable := Callable()
	if provider is TicketProvider:
		provider_callable = Callable(provider, "provide_ticket")
	var configured := client.configure(config, registry, provider_callable)
	_check(bool(configured.get("ok", false)), "test client configures")
	root.add_child(client)
	client.set_process(false)
	client.state_changed.connect(client.record_state)
	client.command_result.connect(client.record_command_result)
	client.snapshot_applied.connect(client.record_snapshot)
	client.match_ended.connect(client.record_match_end)
	client.connection_failed.connect(client.record_failure)
	return client


func _network_config(ticket: String) -> Dictionary:
	return {
		"match_id": MATCH_ID,
		"map_id": "map.warfire_crossroads",
		"server_host": SERVER_HOST,
		"server_port": SERVER_PORT,
		"join_ticket": ticket,
		"room_id": ROOM_ID,
		"protocol_version": WarfireGameProtocol.PROTOCOL_VERSION,
		"content_catalog_hash": registry.catalog_hash,
	}


func _ticket_response(ticket: String) -> Dictionary:
	return {
		"ok": true,
		"match_id": MATCH_ID,
		"server_host": SERVER_HOST,
		"server_port": SERVER_PORT,
		"protocol_version": WarfireGameProtocol.PROTOCOL_VERSION,
		"content_catalog_hash": registry.catalog_hash,
		"join_ticket": ticket,
	}


func _bring_live(client: TestNetworkClient, tick: int) -> void:
	client.start()
	client._on_connected_to_server()
	_feed_auth(client, true)
	_feed_snapshot(client, WarfireGameProtocol.RESYNC_RESPONSE, tick)
	_check(client.state == WarfireBattleNetworkClient.STATE_LIVE, "test client reaches LIVE at tick %d" % tick)


func _feed_auth(client: TestNetworkClient, accepted: bool, overrides: Dictionary = {}) -> void:
	var payload := {
		"accepted": accepted,
		"player_id": 1,
		"ticket_player_id": "11111111-1111-4111-8111-111111111111",
		"team_id": 1,
		"role": "PLAYER",
		"protocol_version": WarfireGameProtocol.PROTOCOL_VERSION,
		"simulation_version": WarfireWorldState.SIMULATION_VERSION,
		"tick_rate": WarfireWorldState.TICK_RATE,
		"content_catalog_hash": registry.catalog_hash,
		"match_id": MATCH_ID,
	}
	if not accepted:
		payload["accepted"] = false
		payload["reason"] = "TEST_REJECTED"
	for key in overrides:
		payload[key] = overrides[key]
	_feed_server(client, WarfireGameProtocol.AUTH_RESULT, payload)


func _feed_snapshot(
	client: TestNetworkClient,
	message_type: String,
	tick: int,
	view_overrides: Dictionary = {},
	payload_tick: int = -1,
	state_hash_override: String = ""
) -> void:
	var view := base_view.duplicate(true)
	view["tick"] = tick
	for key in view_overrides:
		view[key] = view_overrides[key]
	var payload := {
		"tick": tick if payload_tick < 0 else payload_tick,
		"server_state_hash": state_hash_override if not state_hash_override.is_empty() else state_hash,
		"view": view,
	}
	_feed_server(client, message_type, payload)


func _feed_server(client: TestNetworkClient, message_type: String, payload: Dictionary) -> void:
	var message := WarfireGameProtocol.make_message(message_type, _message_sequence, payload, MATCH_ID)
	_message_sequence += 1
	client._process_decoded_server_message(message)


func _last_sent(client: TestNetworkClient, message_type: String) -> Dictionary:
	for index in range(client.sent_messages.size() - 1, -1, -1):
		var message: Dictionary = client.sent_messages[index]
		if str(message.get("message_type", "")) == message_type:
			return message
	return {}


func _count_sent(client: TestNetworkClient, message_type: String) -> int:
	var count := 0
	for message in client.sent_messages:
		if str(message.get("message_type", "")) == message_type:
			count += 1
	return count


func _messages_contain_secret(messages: Array, secret: String) -> bool:
	return JSON.stringify(messages).contains(secret)


func _wait_until(predicate: Callable, max_frames: int = 60) -> bool:
	for _index in range(max_frames):
		if bool(predicate.call()):
			return true
		await process_frame
	return false


func _wait_frames(count: int) -> void:
	for _index in range(count):
		await process_frame


func _dispose_client(client: TestNetworkClient) -> void:
	if is_instance_valid(client):
		client.shutdown()
		await process_frame
		client.queue_free()
		await process_frame


func _check(condition: bool, message: String) -> void:
	checks += 1
	if not condition:
		failures.append(message)
