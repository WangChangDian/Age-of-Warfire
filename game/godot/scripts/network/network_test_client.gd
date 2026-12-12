class_name WarfireNetworkTestClient
extends Node

const DEFAULT_PORT := 17777
const ENEMY_WORKER_ID := 6

var registry: WarfireContentRegistry
var network_peer: ENetMultiplayerPeer
var sequence: int = 1
var elapsed_seconds: float = 0.0
var finished: bool = false
var auth_ok: bool = false
var valid_ack: bool = false
var forged_rejected: bool = false
var ping_ok: bool = false
var reconnect_started: bool = false
var reconnect_intentional: bool = false
var reconnect_delay: float = -1.0
var reconnect_snapshot_ok: bool = false
var snapshots: Array[Dictionary] = []
var checks: int = 0
var failures: Array[String] = []

var server_host: String = "127.0.0.1"
var server_port: int = DEFAULT_PORT
var match_id: String = "match.dev.local"
var join_ticket: String = ""
var reconnect_join_ticket: String = ""


func _ready() -> void:
	server_host = _env_string("WARFIRE_SERVER_HOST", server_host)
	server_port = _env_int("WARFIRE_SERVER_PORT", DEFAULT_PORT)
	match_id = _env_string("WARFIRE_MATCH_ID", match_id)
	join_ticket = _env_string("WARFIRE_JOIN_TICKET", "")
	reconnect_join_ticket = _env_string("WARFIRE_JOIN_TICKET_RECONNECT", "")
	_check(not join_ticket.is_empty(), "join ticket is provided")
	_check(not reconnect_join_ticket.is_empty(), "reconnect join ticket is provided")
	registry = WarfireContentRegistry.new()
	var errors := registry.load_pack("res://data/content_packs/core.base/manifest.json")
	_check(errors.is_empty(), "test client content pack loads")
	network_peer = ENetMultiplayerPeer.new()
	var error := network_peer.create_client(server_host, server_port, 4)
	if error != OK:
		_fail("ENet client failed: %d" % error)
		return
	multiplayer.multiplayer_peer = network_peer
	multiplayer.connected_to_server.connect(_on_connected_to_server)
	multiplayer.connection_failed.connect(_on_connection_failed)
	multiplayer.server_disconnected.connect(_on_server_disconnected)


func _process(delta: float) -> void:
	if finished:
		return
	elapsed_seconds += delta
	if reconnect_delay > 0.0:
		reconnect_delay -= delta
		if reconnect_delay <= 0.0:
			_connect_peer()
	if elapsed_seconds > 10.0:
		_fail("network test timed out")


func _on_connected_to_server() -> void:
	_send(WarfireGameProtocol.HELLO, {
		"join_ticket": reconnect_join_ticket if reconnect_started else join_ticket,
		"content_catalog_hash": registry.catalog_hash,
	})


func _on_connection_failed() -> void:
	_fail("connection failed")


func _on_server_disconnected() -> void:
	if not finished and not reconnect_intentional:
		_fail("server disconnected before test completion")


@rpc("any_peer", "call_remote", "reliable", 1)
func client_message(_packet: PackedByteArray) -> void:
	pass


@rpc("authority", "call_remote", "reliable", 2)
func server_message(packet: PackedByteArray) -> void:
	var decoded := WarfireGameProtocol.decode(packet)
	if not bool(decoded.get("ok", false)):
		_fail("server packet decode failed: %s" % decoded.get("error", ""))
		return
	var message: Dictionary = decoded.get("message", {})
	match str(message.get("message_type", "")):
		WarfireGameProtocol.AUTH_RESULT:
			var payload: Dictionary = message.get("payload", {})
			auth_ok = bool(payload.get("accepted", false))
			_check(auth_ok, "server authenticates client")
			if not auth_ok:
				_fail("server rejected join ticket: %s" % payload.get("reason", "UNKNOWN"))
				return
			_send(WarfireGameProtocol.MATCH_READY, {})
		WarfireGameProtocol.RESYNC_RESPONSE, WarfireGameProtocol.FULL_SNAPSHOT:
			_handle_snapshot(message.get("payload", {}), str(message.get("message_type", "")))
		WarfireGameProtocol.COMMAND_ACK:
			var payload: Dictionary = message.get("payload", {})
			var command_id := str(payload.get("command_id", ""))
			if command_id == "valid-move":
				valid_ack = bool(payload.get("accepted", false))
			elif command_id == "forged-move":
				forged_rejected = not bool(payload.get("accepted", false))
			_try_finish()
		WarfireGameProtocol.PONG:
			ping_ok = true
		WarfireGameProtocol.SERVER_ERROR:
			_fail("server error: %s" % message.get("payload", {}).get("code", ""))


func _handle_snapshot(payload: Dictionary, message_type: String) -> void:
	snapshots.append(payload)
	var count := snapshots.size()
	if reconnect_started and message_type == WarfireGameProtocol.RESYNC_RESPONSE:
		var view: Dictionary = payload.get("view", {})
		reconnect_snapshot_ok = int(view.get("viewer_player_id", 0)) == 1 and str(payload.get("server_state_hash", "")).begins_with("sha256:")
		_check(reconnect_snapshot_ok, "reconnect receives authoritative resync snapshot")
		_try_finish()
		return
	if count == 1:
		var view: Dictionary = payload.get("view", {})
		_check(int(view.get("viewer_player_id", 0)) == 1, "snapshot is filtered for player 1")
		_check(str(payload.get("server_state_hash", "")).begins_with("sha256:"), "snapshot contains server state hash")
		var worker_id := _first_own_worker_id(view)
		_check(worker_id > 0, "snapshot includes own worker")
		if worker_id > 0:
			_send(WarfireGameProtocol.COMMAND, {
				"command_id": "valid-move",
				"command_type": "MOVE",
				"args": {"unit_ids": [worker_id], "target_cell": [24, 24]},
			})
		_send(WarfireGameProtocol.COMMAND, {
			"command_id": "forged-move",
			"command_type": "MOVE",
			"args": {"unit_ids": [ENEMY_WORKER_ID], "target_cell": [24, 24], "player_id": 2},
		})
		_send(WarfireGameProtocol.PING, {"client_time_ms": 1234})
	elif int(payload.get("tick", 0)) > int(snapshots[0].get("tick", 0)):
		_try_finish()


func _try_finish() -> void:
	var first_phase_ok := valid_ack and forged_rejected and ping_ok and snapshots.size() >= 2
	if first_phase_ok and not reconnect_started:
		reconnect_started = true
		reconnect_intentional = true
		reconnect_delay = 1.0
		sequence = 1
		network_peer.close()
		multiplayer.multiplayer_peer = null
		return
	if first_phase_ok and reconnect_snapshot_ok:
		_finish()


func _connect_peer() -> void:
	reconnect_intentional = false
	network_peer = ENetMultiplayerPeer.new()
	var error := network_peer.create_client(server_host, server_port, 4)
	if error != OK:
		_fail("reconnect ENet client failed: %d" % error)
		return
	multiplayer.multiplayer_peer = network_peer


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
		_fail("client encode failed: %s" % encoded.get("error", ""))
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
	_check(valid_ack, "valid player command is acknowledged")
	_check(forged_rejected, "forged player command is rejected")
	_check(ping_ok, "PING receives PONG")
	_check(snapshots.size() >= 2, "client receives advancing snapshots")
	_check(reconnect_snapshot_ok, "client reconnects and receives full snapshot")
	if failures.is_empty():
		print("NETWORK CLIENT TESTS PASSED: %d checks snapshots=%d" % [checks, snapshots.size()])
		if network_peer != null:
			network_peer.close()
		get_tree().quit(0)
	else:
		print("NETWORK CLIENT TESTS FAILED: %d/%d checks failed" % [failures.size(), checks])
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
