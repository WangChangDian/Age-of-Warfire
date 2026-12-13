class_name WarfireNetworkSpectatorClient
extends Node

const DEFAULT_PORT := 17777

var registry: WarfireContentRegistry
var network_peer: ENetMultiplayerPeer
var sequence: int = 1
var elapsed_seconds: float = 0.0
var finished: bool = false
var auth_ok: bool = false
var identity_ok: bool = false
var delay_ok: bool = false
var ready_rejected: bool = false
var command_rejected: bool = false
var private_command_event_received: bool = false
var ping_ok: bool = false
var first_snapshot_ok: bool = false
var snapshot_ticks: Dictionary = {}
var checks: int = 0
var failures: Array[String] = []

var server_host: String = "127.0.0.1"
var server_port: int = DEFAULT_PORT
var match_id: String = "match.dev.local"
var join_ticket: String = ""
var expected_ticket_player_id: String = ""
var expected_delay_seconds: float = 2.0
var max_wait_seconds: float = 8.0


func _ready() -> void:
	server_host = _env_string("WARFIRE_SERVER_HOST", server_host)
	server_port = _env_int("WARFIRE_SERVER_PORT", DEFAULT_PORT)
	match_id = _env_string("WARFIRE_MATCH_ID", match_id)
	join_ticket = _env_string("WARFIRE_JOIN_TICKET", "")
	expected_ticket_player_id = _env_string("WARFIRE_EXPECTED_TICKET_PLAYER_ID", "")
	expected_delay_seconds = float(_env_string("WARFIRE_EXPECTED_SPECTATOR_DELAY_SECONDS", str(expected_delay_seconds)))
	max_wait_seconds = float(_env_string("WARFIRE_CLIENT_TIMEOUT_SECONDS", str(max_wait_seconds)))
	_check(not join_ticket.is_empty(), "spectator join ticket is provided")
	_check(not expected_ticket_player_id.is_empty(), "expected spectator ticket player is provided")
	registry = WarfireContentRegistry.new()
	var errors := registry.load_pack("res://data/content_packs/core.base/manifest.json")
	_check(errors.is_empty(), "spectator content pack loads")
	network_peer = ENetMultiplayerPeer.new()
	var error := network_peer.create_client(server_host, server_port, 4)
	if error != OK:
		_fail("spectator ENet client failed: %d" % error)
		return
	multiplayer.multiplayer_peer = network_peer
	multiplayer.connected_to_server.connect(_on_connected_to_server)
	multiplayer.connection_failed.connect(_on_connection_failed)
	multiplayer.server_disconnected.connect(_on_server_disconnected)


func _process(delta: float) -> void:
	if finished:
		return
	elapsed_seconds += delta
	if elapsed_seconds > max_wait_seconds:
		_fail("spectator client timed out")


func _on_connected_to_server() -> void:
	_send(WarfireGameProtocol.HELLO, {
		"join_ticket": join_ticket,
		"content_catalog_hash": registry.catalog_hash,
	})


func _on_connection_failed() -> void:
	_fail("spectator connection failed")


func _on_server_disconnected() -> void:
	if not finished:
		_fail("server disconnected before spectator test completion")


@rpc("any_peer", "call_remote", "reliable", 1)
func client_message(_packet: PackedByteArray) -> void:
	pass


@rpc("authority", "call_remote", "reliable", 2)
func server_message(packet: PackedByteArray) -> void:
	var decoded := WarfireGameProtocol.decode(packet)
	if not bool(decoded.get("ok", false)):
		_fail("spectator server packet decode failed: %s" % decoded.get("error", ""))
		return
	var message: Dictionary = decoded.get("message", {})
	match str(message.get("message_type", "")):
		WarfireGameProtocol.AUTH_RESULT:
			_handle_auth(message.get("payload", {}))
		WarfireGameProtocol.RESYNC_RESPONSE, WarfireGameProtocol.FULL_SNAPSHOT:
			_handle_snapshot(message.get("payload", {}))
		WarfireGameProtocol.COMMAND_REJECTED:
			_handle_command_rejected(message.get("payload", {}))
		WarfireGameProtocol.GAME_EVENT:
			var event: Dictionary = message.get("payload", {})
			if str(event.get("event_type", "")) == "COMMAND_REJECTED":
				private_command_event_received = true
			_try_finish()
		WarfireGameProtocol.PONG:
			ping_ok = true
			_try_finish()
		WarfireGameProtocol.MATCH_END:
			_try_finish()
		WarfireGameProtocol.SERVER_ERROR:
			_handle_server_error(message.get("payload", {}))


func _handle_auth(payload: Dictionary) -> void:
	auth_ok = bool(payload.get("accepted", false))
	_check(auth_ok, "server authenticates spectator")
	if not auth_ok:
		_fail("server rejected spectator ticket: %s" % payload.get("reason", "UNKNOWN"))
		return
	var role := str(payload.get("role", ""))
	var ticket_player_id := str(payload.get("ticket_player_id", ""))
	var delay_seconds := float(payload.get("spectator_delay_seconds", -1.0))
	identity_ok = role == "SPECTATOR" \
		and int(payload.get("player_id", -1)) == 0 \
		and int(payload.get("team_id", -1)) == 0 \
		and ticket_player_id == expected_ticket_player_id
	delay_ok = absf(delay_seconds - expected_delay_seconds) < 0.01 \
		and int(payload.get("spectator_delay_ticks", -1)) >= 0
	_check(identity_ok, "spectator identity has no player or team control claim")
	_check(delay_ok, "server reports configured spectator delay")
	_send(WarfireGameProtocol.MATCH_READY, {})
	_send(WarfireGameProtocol.PING, {"client_time_ms": 9001})


func _handle_snapshot(payload: Dictionary) -> void:
	var snapshot_tick := int(payload.get("tick", 0))
	if snapshot_ticks.has(snapshot_tick):
		return
	snapshot_ticks[snapshot_tick] = true
	var view: Dictionary = payload.get("view", {})
	var server_tick := int(payload.get("server_tick", 0))
	var delay_ticks := int(payload.get("delay_ticks", -1))
	if not first_snapshot_ok:
		first_snapshot_ok = _validate_first_snapshot(payload, view, server_tick, delay_ticks)
		_send(WarfireGameProtocol.COMMAND, {
			"command_id": "spectator-read-only",
			"command_type": "MOVE",
			"args": {"unit_ids": [1], "target_cell": [24, 24]},
		})
	else:
		_check(server_tick - snapshot_tick >= delay_ticks, "every spectator snapshot remains delayed")
	_try_finish()


func _validate_first_snapshot(payload: Dictionary, view: Dictionary, server_tick: int, delay_ticks: int) -> bool:
	var viewer_ok := str(view.get("viewer_role", "")) == "SPECTATOR" \
		and int(view.get("viewer_player_id", -1)) == 0
	var team_ids: Dictionary = {}
	var player_views: Dictionary = {}
	for player in view.get("players", []):
		var player_id := int(player.get("player_id", 0))
		player_views[player_id] = player
		team_ids[int(player.get("team_id", 0))] = true
	var entity_team_ids: Dictionary = {}
	for entity in view.get("entities", []):
		var team_id := int(entity.get("team_id", -1))
		if team_id > 0:
			entity_team_ids[team_id] = true
	var full_roster_ok := player_views.size() >= 2 \
		and team_ids.has(1) and team_ids.has(2) \
		and entity_team_ids.has(1) and entity_team_ids.has(2)
	var team_one_view: Dictionary = player_views.get(1, {})
	var team_two_view: Dictionary = player_views.get(2, {})
	var resources_ok := team_one_view.has("resources") and team_two_view.has("resources")
	var hash_ok := str(payload.get("server_state_hash", "")).begins_with("sha256:")
	var delay_ok := delay_ticks >= 0 and server_tick - int(payload.get("tick", 0)) >= delay_ticks
	_check(viewer_ok, "spectator snapshot identifies delayed full view")
	_check(full_roster_ok, "spectator snapshot includes both teams")
	_check(resources_ok, "spectator snapshot includes both teams' resources")
	_check(hash_ok, "spectator snapshot includes authoritative state hash")
	_check(delay_ok, "first spectator snapshot respects delay")
	return viewer_ok and full_roster_ok and resources_ok and hash_ok and delay_ok


func _handle_command_rejected(payload: Dictionary) -> void:
	if str(payload.get("command_id", "")) == "spectator-read-only" \
		and str(payload.get("reason", "")) == "SPECTATOR_READ_ONLY":
		command_rejected = true
	_try_finish()


func _handle_server_error(payload: Dictionary) -> void:
	if str(payload.get("code", "")) == "SPECTATOR_READ_ONLY":
		ready_rejected = true
		_try_finish()
		return
	_fail("spectator server error: %s" % payload.get("code", ""))


func _try_finish() -> void:
	if not (auth_ok and identity_ok and delay_ok and ready_rejected and command_rejected and ping_ok and first_snapshot_ok and snapshot_ticks.size() >= 2):
		return
	_finish()


func _send(message_type: String, payload: Dictionary) -> void:
	var message := WarfireGameProtocol.make_message(message_type, sequence, payload, match_id)
	sequence += 1
	var encoded := WarfireGameProtocol.encode(message)
	if not bool(encoded.get("ok", false)):
		_fail("spectator client encode failed: %s" % encoded.get("error", ""))
		return
	rpc_id(1, "client_message", encoded.get("bytes", PackedByteArray()))


func _check(condition: bool, message: String) -> void:
	checks += 1
	if not condition:
		failures.append(message)


func _fail(message: String) -> void:
	if finished:
		return
	failures.append(message)
	_finish()


func _finish() -> void:
	if finished:
		return
	finished = true
	_check(auth_ok, "spectator authenticated")
	_check(identity_ok, "spectator has read-only identity")
	_check(delay_ok, "spectator delay is configured")
	_check(ready_rejected, "spectator cannot mark match ready")
	_check(command_rejected, "spectator commands are rejected")
	_check(not private_command_event_received, "spectator does not receive private player command rejection events")
	_check(ping_ok, "spectator PING receives PONG")
	_check(first_snapshot_ok, "spectator receives delayed full snapshot")
	_check(snapshot_ticks.size() >= 2, "spectator receives advancing delayed snapshots")
	if failures.is_empty():
		print("SPECTATOR CLIENT PASSED: checks=%d snapshots=%d" % [checks, snapshot_ticks.size()])
		if network_peer != null:
			network_peer.close()
		get_tree().quit(0)
	else:
		print("SPECTATOR CLIENT FAILED: failures=%d checks=%d" % [failures.size(), checks])
		for failure in failures:
			print(" - ", failure)
		if network_peer != null:
			network_peer.close()
		get_tree().quit(1)


func _env_string(key: String, fallback: String) -> String:
	var value := OS.get_environment(key)
	return value if not value.is_empty() else fallback


func _env_int(key: String, fallback: int) -> int:
	var value := OS.get_environment(key)
	return int(value) if not value.is_empty() else fallback
