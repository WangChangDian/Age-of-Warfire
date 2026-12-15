class_name WarfireNetworkRosterClient
extends Node

const DEFAULT_PORT := 17777

var registry: WarfireContentRegistry
var network_peer: ENetMultiplayerPeer
var sequence: int = 1
var elapsed_seconds: float = 0.0
var finished: bool = false
var auth_ok: bool = false
var valid_ack: bool = false
var forged_rejected: bool = false
var deferred_ack: bool = false
var deferred_rejected: bool = false
var deferred_command_sent: bool = false
var unexpected_private_event: bool = false
var ping_ok: bool = false
var snapshots: Array[Dictionary] = []
var checks: int = 0
var failures: Array[String] = []

var server_host: String = "127.0.0.1"
var server_port: int = DEFAULT_PORT
var match_id: String = "match.dev.local"
var join_ticket: String = ""
var expected_ticket_player_id: String = ""
var expected_player_id: int = 1
var expected_team_id: int = 1
var forged_unit_id: int = 2
var max_wait_seconds: float = 12.0
var trace_enabled: bool = false


func _ready() -> void:
	server_host = _env_string("WARFIRE_SERVER_HOST", server_host)
	server_port = _env_int("WARFIRE_SERVER_PORT", DEFAULT_PORT)
	match_id = _env_string("WARFIRE_MATCH_ID", match_id)
	join_ticket = _env_string("WARFIRE_JOIN_TICKET", "")
	expected_ticket_player_id = _env_string("WARFIRE_EXPECTED_TICKET_PLAYER_ID", "")
	expected_player_id = _env_int("WARFIRE_EXPECTED_PLAYER_ID", expected_player_id)
	expected_team_id = _env_int("WARFIRE_EXPECTED_TEAM_ID", expected_team_id)
	forged_unit_id = _env_int("WARFIRE_FORGED_UNIT_ID", forged_unit_id)
	max_wait_seconds = float(_env_string("WARFIRE_CLIENT_TIMEOUT_SECONDS", str(max_wait_seconds)))
	trace_enabled = OS.is_debug_build() and OS.get_environment("WARFIRE_CLIENT_TRACE") == "1"
	if trace_enabled:
		print("ROSTER CLIENT CONFIG expected_player=%d expected_team=%d expected_ticket=%s" % [expected_player_id, expected_team_id, expected_ticket_player_id])
	_check(not join_ticket.is_empty(), "join ticket is provided")
	_check(not expected_ticket_player_id.is_empty(), "expected ticket player is provided")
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
	if elapsed_seconds > max_wait_seconds:
		_fail("roster client timed out")


func _on_connected_to_server() -> void:
	_send(WarfireGameProtocol.HELLO, {
		"join_ticket": join_ticket,
		"content_catalog_hash": registry.catalog_hash,
	})


func _on_connection_failed() -> void:
	_fail("connection failed")


func _on_server_disconnected() -> void:
	if not finished:
		_fail("server disconnected before roster test completion")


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
			if trace_enabled:
				print("ROSTER CLIENT AUTH payload=" + JSON.stringify(payload))
			auth_ok = bool(payload.get("accepted", false))
			_check(auth_ok, "server authenticates roster client")
			if not auth_ok:
				_fail("server rejected join ticket: %s" % payload.get("reason", "UNKNOWN"))
				return
			_check(int(payload.get("player_id", 0)) == expected_player_id, "auth simulation player matches roster")
			_check(int(payload.get("team_id", 0)) == expected_team_id, "auth team matches roster")
			_check(str(payload.get("ticket_player_id", "")) == expected_ticket_player_id, "auth ticket player matches roster")
			_send(WarfireGameProtocol.MATCH_READY, {})
		WarfireGameProtocol.RESYNC_RESPONSE, WarfireGameProtocol.FULL_SNAPSHOT:
			_handle_snapshot(message.get("payload", {}))
		WarfireGameProtocol.COMMAND_ACK:
			var payload: Dictionary = message.get("payload", {})
			var command_id := str(payload.get("command_id", ""))
			if command_id == "roster-valid":
				valid_ack = bool(payload.get("accepted", false))
			elif command_id == "roster-forged":
				forged_rejected = not bool(payload.get("accepted", false))
			elif command_id == _deferred_command_id():
				deferred_ack = bool(payload.get("accepted", false))
			_try_finish()
		WarfireGameProtocol.GAME_EVENT:
			var event: Dictionary = message.get("payload", {})
			var event_command_id := str(event.get("command_id", ""))
			if str(event.get("event_type", "")) == "COMMAND_REJECTED":
				if event_command_id == _deferred_command_id() and str(event.get("reason", "")) == "BUILDING_CELL_OCCUPIED":
					deferred_rejected = true
				elif event_command_id.begins_with("roster-deferred-"):
					unexpected_private_event = true
			_try_finish()
		WarfireGameProtocol.PONG:
			ping_ok = true
			_try_finish()
		WarfireGameProtocol.SERVER_ERROR:
			_fail("server error: %s" % message.get("payload", {}).get("code", ""))


func _handle_snapshot(payload: Dictionary) -> void:
	snapshots.append(payload)
	if snapshots.size() != 1:
		_try_finish()
		return
	var view: Dictionary = payload.get("view", {})
	_check(int(view.get("viewer_player_id", 0)) == expected_player_id, "snapshot is filtered for expected player")
	_check(str(payload.get("server_state_hash", "")).begins_with("sha256:"), "snapshot has authoritative state hash")
	var worker_id := _first_own_worker_id(view)
	_check(worker_id > 0, "snapshot includes expected player's worker")
	var base_cell := _first_own_main_base_cell(view)
	_check(base_cell != Vector2i(-1, -1), "snapshot includes expected player's main base")
	if worker_id > 0:
		_send(WarfireGameProtocol.COMMAND, {
			"command_id": "roster-valid",
			"command_type": "MOVE",
			"args": {"unit_ids": [worker_id], "target_cell": [24, 24]},
		})
	if worker_id > 0 and base_cell != Vector2i(-1, -1):
		deferred_command_sent = true
		_send(WarfireGameProtocol.COMMAND, {
			"command_id": _deferred_command_id(),
			"command_type": "BUILD",
			"args": {
				"unit_ids": [worker_id],
				"building_definition_id": "building.core.house",
				"target_cell": [base_cell.x, base_cell.y],
			},
		})
	_send(WarfireGameProtocol.COMMAND, {
		"command_id": "roster-forged",
		"command_type": "MOVE",
		"args": {"unit_ids": [forged_unit_id], "target_cell": [24, 24], "player_id": 0},
	})
	_send(WarfireGameProtocol.PING, {"client_time_ms": 4242})


func _try_finish() -> void:
	if not (valid_ack and forged_rejected and deferred_command_sent and deferred_ack and deferred_rejected and ping_ok and snapshots.size() >= 2):
		return
	_finish()


func _deferred_command_id() -> String:
	return "roster-deferred-%d" % expected_player_id


func _first_own_worker_id(view: Dictionary) -> int:
	for entity in view.get("entities", []):
		if int(entity.get("owner_id", -1)) == expected_player_id and "tag.worker" in entity.get("tags", []):
			return int(entity.get("entity_id", 0))
	return 0


func _first_own_main_base_cell(view: Dictionary) -> Vector2i:
	for entity in view.get("entities", []):
		if int(entity.get("owner_id", -1)) != expected_player_id or "tag.main_base" not in entity.get("tags", []):
			continue
		var cell: Array = entity.get("cell", [])
		if cell.size() == 2:
			return Vector2i(int(cell[0]), int(cell[1]))
	return Vector2i(-1, -1)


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
	_check(auth_ok, "roster client authenticated")
	_check(valid_ack, "own unit command is acknowledged")
	_check(forged_rejected, "foreign unit command is rejected")
	_check(deferred_ack, "application-rejected command is acknowledged as queued")
	_check(deferred_rejected, "application rejection is delivered through a filtered GAME_EVENT")
	_check(not unexpected_private_event, "no foreign private rejection event is delivered")
	_check(ping_ok, "PING receives PONG")
	_check(snapshots.size() >= 2, "roster client receives advancing snapshots")
	if failures.is_empty():
		print("ROSTER CLIENT PASSED: player=%d team=%d checks=%d snapshots=%d deferred_rejection=true" % [expected_player_id, expected_team_id, checks, snapshots.size()])
		if network_peer != null:
			network_peer.close()
		get_tree().quit(0)
	else:
		print("ROSTER CLIENT FAILED: player=%d team=%d failures=%d checks=%d" % [expected_player_id, expected_team_id, failures.size(), checks])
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
