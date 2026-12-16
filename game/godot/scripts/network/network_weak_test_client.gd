class_name WarfireNetworkWeakTestClient
extends Node

const DEFAULT_PORT := 17777
const INITIAL_COMMAND_ID := "weak-initial-command"
const RECONNECT_COMMAND_ID := "weak-post-reconnect-command"
const TICKET_PLAYER_ID := "9f24ef15-26f4-4eb5-833f-0c65e40d5908"
const RECONNECT_QUIET_SECONDS := 1.0

var registry: WarfireContentRegistry
var network_peer: ENetMultiplayerPeer
var sequence: int = 1
var elapsed_seconds: float = 0.0
var finished: bool = false
var reconnect_started: bool = false
var reconnect_intentional: bool = false
var reconnect_delay: float = -1.0
var reconnect_connection_requested: bool = false

var server_host: String = "127.0.0.1"
var server_port: int = DEFAULT_PORT
var match_id: String = "match.weak.smoke"
var join_ticket: String = ""
var reconnect_join_ticket: String = ""

var initial_auth_ok: bool = false
var initial_snapshot_ok: bool = false
var initial_tick_advanced: bool = false
var initial_ping_ok: bool = false
var reconnect_auth_ok: bool = false
var reconnect_snapshot_ok: bool = false
var reconnect_ping_ok: bool = false
var reconnect_ticket_used: bool = false
var snapshots_seen: int = 0
var first_snapshot_tick: int = -1
var last_snapshot_tick: int = -1
var ack_counts: Dictionary = {}
var ack_accepted: Dictionary = {}
var quiet_remaining: float = -1.0
var checks: int = 0
var failures: Array[String] = []


func _ready() -> void:
	server_host = _env_string("WARFIRE_SERVER_HOST", server_host)
	server_port = _env_int("WARFIRE_SERVER_PORT", DEFAULT_PORT)
	match_id = _env_string("WARFIRE_MATCH_ID", match_id)
	join_ticket = _env_string("WARFIRE_JOIN_TICKET", "")
	reconnect_join_ticket = _env_string("WARFIRE_JOIN_TICKET_RECONNECT", "")
	_check(not join_ticket.is_empty(), "initial join ticket is provided")
	_check(not reconnect_join_ticket.is_empty(), "fresh reconnect join ticket is provided")
	_check(join_ticket != reconnect_join_ticket, "reconnect uses a distinct fresh ticket")
	registry = WarfireContentRegistry.new()
	var errors := registry.load_pack("res://data/content_packs/core.base/manifest.json")
	_check(errors.is_empty(), "test client content pack loads")
	if _failed():
		_finish()
		return
	multiplayer.connected_to_server.connect(_on_connected_to_server)
	multiplayer.connection_failed.connect(_on_connection_failed)
	multiplayer.server_disconnected.connect(_on_server_disconnected)
	_connect_peer()


func _process(delta: float) -> void:
	if finished:
		return
	elapsed_seconds += delta
	if elapsed_seconds > 24.0:
		_fail("weak network client timed out")
		return
	if reconnect_delay > 0.0:
		reconnect_delay -= delta
		if reconnect_delay <= 0.0:
			_connect_peer()
	if quiet_remaining >= 0.0:
		quiet_remaining -= delta
		if quiet_remaining <= 0.0:
			_finish()


func _connect_peer() -> void:
	reconnect_intentional = false
	reconnect_connection_requested = true
	network_peer = ENetMultiplayerPeer.new()
	var error := network_peer.create_client(server_host, server_port, 4)
	if error != OK:
		_fail("ENet client failed: %d" % error)
		return
	multiplayer.multiplayer_peer = network_peer


func _on_connected_to_server() -> void:
	reconnect_connection_requested = false
	var ticket := reconnect_join_ticket if reconnect_started else join_ticket
	reconnect_ticket_used = reconnect_ticket_used or reconnect_started
	_send(WarfireGameProtocol.HELLO, {
		"join_ticket": ticket,
		"content_catalog_hash": registry.catalog_hash,
	})


func _on_connection_failed() -> void:
	reconnect_connection_requested = false
	_fail("ENet connection failed")


func _on_server_disconnected() -> void:
	if finished or reconnect_intentional or reconnect_connection_requested:
		return
	_fail("server disconnected before weak network test completion")


@rpc("any_peer", "call_remote", "reliable", 1)
func client_message(_packet: PackedByteArray) -> void:
	pass


@rpc("authority", "call_remote", "reliable", 2)
func server_message(packet: PackedByteArray) -> void:
	if finished:
		return
	var decoded := WarfireGameProtocol.decode(packet)
	if not bool(decoded.get("ok", false)):
		_fail("server packet decode failed: %s" % str(decoded.get("error", "")))
		return
	var message: Dictionary = decoded.get("message", {})
	if str(message.get("match_id", "")) != match_id:
		_fail("server message match id mismatch")
		return
	match str(message.get("message_type", "")):
		WarfireGameProtocol.AUTH_RESULT:
			_handle_auth(message.get("payload", {}))
		WarfireGameProtocol.RESYNC_RESPONSE, WarfireGameProtocol.FULL_SNAPSHOT:
			_handle_snapshot(message.get("payload", {}), str(message.get("message_type", "")))
		WarfireGameProtocol.COMMAND_ACK:
			_handle_command_ack(message.get("payload", {}))
		WarfireGameProtocol.PONG:
			if reconnect_started:
				reconnect_ping_ok = true
			else:
				initial_ping_ok = true
			_try_advance()
		WarfireGameProtocol.SERVER_ERROR:
			_fail("server error: %s" % str(message.get("payload", {}).get("code", "")))


func _handle_auth(payload: Dictionary) -> void:
	var accepted := bool(payload.get("accepted", false))
	if not accepted:
		_fail("server rejected %s join ticket: %s" % [
			"reconnect" if reconnect_started else "initial",
			str(payload.get("reason", "UNKNOWN")),
		])
		return
	_check(int(payload.get("player_id", 0)) == 1, "auth binds simulation player 1")
	_check(int(payload.get("team_id", 0)) == 1, "auth binds team 1")
	_check(str(payload.get("ticket_player_id", "")) == TICKET_PLAYER_ID, "auth preserves ticket player id")
	if reconnect_started:
		reconnect_auth_ok = true
		_send(WarfireGameProtocol.PING, {"phase": "reconnect"})
	else:
		initial_auth_ok = true
		_send(WarfireGameProtocol.MATCH_READY, {})


func _handle_snapshot(payload: Dictionary, message_type: String) -> void:
	snapshots_seen += 1
	var tick := int(payload.get("tick", -1))
	if first_snapshot_tick < 0:
		first_snapshot_tick = tick
	last_snapshot_tick = tick
	var view: Dictionary = payload.get("view", {})
	_check(int(view.get("viewer_player_id", 0)) == 1, "%s snapshot is filtered for player 1" % ("reconnect" if reconnect_started else "initial"))
	_check(str(payload.get("server_state_hash", "")).begins_with("sha256:"), "%s snapshot includes authoritative state hash" % ("reconnect" if reconnect_started else "initial"))
	var worker_id := _first_own_worker_id(view)
	if reconnect_started:
		if message_type == WarfireGameProtocol.RESYNC_RESPONSE:
			reconnect_snapshot_ok = true
			if worker_id > 0:
				_send_command(RECONNECT_COMMAND_ID, worker_id)
			else:
				_fail("reconnect snapshot has no own worker")
	else:
		initial_snapshot_ok = true
		if worker_id > 0:
			_send_command(INITIAL_COMMAND_ID, worker_id)
		else:
			_fail("initial snapshot has no own worker")
		_send(WarfireGameProtocol.PING, {"phase": "initial"})
	_try_advance()


func _handle_command_ack(payload: Dictionary) -> void:
	var command_id := str(payload.get("command_id", ""))
	if command_id.is_empty():
		_fail("command ACK missing command_id")
		return
	ack_counts[command_id] = int(ack_counts.get(command_id, 0)) + 1
	ack_accepted[command_id] = bool(payload.get("accepted", false))
	_check(bool(payload.get("accepted", false)), "command %s accepted" % command_id)
	if int(ack_counts[command_id]) > 1:
		_fail("duplicate COMMAND_ACK for %s" % command_id)
		return
	_try_advance()


func _try_advance() -> void:
	if finished:
		return
	if reconnect_started:
		var reconnect_ready := reconnect_auth_ok \
			and reconnect_snapshot_ok \
			and reconnect_ping_ok \
			and _ack_count(RECONNECT_COMMAND_ID) == 1
		if reconnect_ready and quiet_remaining < 0.0:
			quiet_remaining = RECONNECT_QUIET_SECONDS
		return
	initial_tick_advanced = first_snapshot_tick >= 0 and last_snapshot_tick > first_snapshot_tick
	var initial_ready := initial_auth_ok \
		and initial_snapshot_ok \
		and initial_tick_advanced \
		and initial_ping_ok \
		and snapshots_seen >= 2 \
		and _ack_count(INITIAL_COMMAND_ID) == 1
	if not initial_ready:
		return
	reconnect_started = true
	reconnect_intentional = true
	reconnect_delay = 0.5
	sequence = 1
	if network_peer != null:
		network_peer.close()
	multiplayer.multiplayer_peer = null


func _send_command(command_id: String, worker_id: int) -> void:
	_send(WarfireGameProtocol.COMMAND, {
		"command_id": command_id,
		"command_type": "MOVE",
		"args": {"unit_ids": [worker_id], "target_cell": [24, 24]},
	})


func _first_own_worker_id(view: Dictionary) -> int:
	for entity in view.get("entities", []):
		if int(entity.get("owner_id", -1)) == 1 and "tag.worker" in entity.get("tags", []):
			return int(entity.get("entity_id", 0))
	return 0


func _send(message_type: String, payload: Dictionary) -> void:
	var message := WarfireGameProtocol.make_message(message_type, sequence, payload, match_id)
	sequence += 1
	var encoded := WarfireGameProtocol.encode(message)
	if not bool(encoded.get("ok", false)):
		_fail("client encode failed: %s" % str(encoded.get("error", "")))
		return
	rpc_id(1, "client_message", encoded.get("bytes", PackedByteArray()))


func _ack_count(command_id: String) -> int:
	return int(ack_counts.get(command_id, 0))


func _check(condition: bool, message: String) -> void:
	checks += 1
	if not condition:
		failures.append(message)


func _fail(message: String) -> void:
	if finished:
		return
	failures.append(message)
	_finish()


func _failed() -> bool:
	return not failures.is_empty()


func _finish() -> void:
	if finished:
		return
	finished = true
	_check(initial_auth_ok, "initial authentication succeeds")
	_check(initial_snapshot_ok, "initial RESYNC snapshot is valid")
	_check(initial_tick_advanced, "authoritative snapshots advance before reconnect")
	_check(initial_ping_ok, "initial PING succeeds")
	_check(reconnect_auth_ok, "fresh reconnect ticket authenticates")
	_check(reconnect_snapshot_ok, "reconnect RESYNC snapshot is valid")
	_check(reconnect_ping_ok, "reconnect PING succeeds")
	_check(reconnect_ticket_used, "reconnect HELLO used the fresh ticket")
	_check(_ack_count(INITIAL_COMMAND_ID) == 1, "initial command has exactly one ACK")
	_check(_ack_count(RECONNECT_COMMAND_ID) == 1, "post-reconnect command has exactly one ACK")
	_check(bool(ack_accepted.get(INITIAL_COMMAND_ID, false)), "initial command ACK is accepted")
	_check(bool(ack_accepted.get(RECONNECT_COMMAND_ID, false)), "post-reconnect command ACK is accepted")
	_check(int(ack_counts.size()) == 2, "no unexpected command ACK ids")
	if network_peer != null:
		network_peer.close()
	if failures.is_empty():
		print("WEAK NETWORK CLIENT PASSED: checks=%d snapshots=%d acks=%d reconnect_ticket=true" % [
			checks,
			snapshots_seen,
			_ack_count(INITIAL_COMMAND_ID) + _ack_count(RECONNECT_COMMAND_ID),
		])
		get_tree().quit(0)
	else:
		print("WEAK NETWORK CLIENT FAILED: %d/%d checks failed" % [failures.size(), checks])
		for failure in failures:
			print(" - ", failure)
		get_tree().quit(1)


func _env_string(key: String, fallback: String) -> String:
	var value := OS.get_environment(key)
	return value if not value.is_empty() else fallback


func _env_int(key: String, fallback: int) -> int:
	var value := OS.get_environment(key)
	return int(value) if not value.is_empty() else fallback
