class_name WarfireHeadlessGameServer
extends Node

const DEFAULT_PORT := 17777
const MAX_CLIENTS := 8
const NETWORK_CHANNELS := 4
const PLAYER_ID := 1
const RECONNECT_GRACE_TICKS := WarfireWorldState.TICK_RATE * 90
const MAX_COMMANDS_PER_TICK := 8

var registry: WarfireContentRegistry
var simulation: WarfireSimulationRunner
var ai: WarfireSimpleAIController
var network_peer: ENetMultiplayerPeer

var match_id: String = "match.dev.local"
var join_ticket_secret: String = ""
var join_ticket_verifier: WarfireJoinTicketVerifier
var server_port: int = DEFAULT_PORT
var server_duration_seconds: float = 0.0
var running: bool = false
var elapsed_seconds: float = 0.0
var tick_accumulator: float = 0.0
var server_sequence: int = 1

var peer_to_player: Dictionary = {}
var peer_ticket_claims: Dictionary = {}
var player_to_peer: Dictionary = {}
var peer_sequence: Dictionary = {}
var peer_command_budget: Dictionary = {}
var disconnected_at_tick: Dictionary = {}
var match_end_sent: bool = false
var snapshots_sent: int = 0


func _ready() -> void:
	match_id = _env_string("WARFIRE_MATCH_ID", match_id)
	join_ticket_secret = _env_string("WARFIRE_JOIN_TICKET_SECRET", "")
	server_port = _env_int("WARFIRE_SERVER_PORT", DEFAULT_PORT)
	server_duration_seconds = _env_float("WARFIRE_SERVER_DURATION_SECONDS", 0.0)
	if join_ticket_secret.length() < WarfireJoinTicketVerifier.MIN_SECRET_LENGTH:
		_fatal("WARFIRE_JOIN_TICKET_SECRET must contain at least 24 characters")
		return
	join_ticket_verifier = WarfireJoinTicketVerifier.new(join_ticket_secret)
	registry = WarfireContentRegistry.new()
	var errors := registry.load_pack("res://data/content_packs/core.base/manifest.json")
	if not errors.is_empty():
		_fatal("content pack failed: %s" % str(errors))
		return
	simulation = WarfireSimulationRunner.new()
	var specs := [
		{"player_id": 1, "team_id": 1, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team1.slot1", "team_slot": 1},
		{"player_id": 2, "team_id": 2, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team2.slot1", "team_slot": 1},
	]
	errors = simulation.start_match(registry, "map.warfire_crossroads", specs, _env_int("WARFIRE_RNG_SEED", 20261213))
	if not errors.is_empty():
		_fatal("match failed to start: %s" % str(errors))
		return
	ai = WarfireSimpleAIController.new(simulation, 2, 1)
	network_peer = ENetMultiplayerPeer.new()
	var error := network_peer.create_server(server_port, MAX_CLIENTS, NETWORK_CHANNELS)
	if error != OK:
		_fatal("ENet server failed: %d" % error)
		return
	multiplayer.multiplayer_peer = network_peer
	multiplayer.peer_connected.connect(_on_peer_connected)
	multiplayer.peer_disconnected.connect(_on_peer_disconnected)
	running = true
	print("WARFIRE_SERVER_READY port=%d match=%s protocol=%d simulation=%s" % [server_port, match_id, WarfireGameProtocol.PROTOCOL_VERSION, WarfireWorldState.SIMULATION_VERSION])


func _process(delta: float) -> void:
	if not running:
		return
	elapsed_seconds += delta
	if server_duration_seconds > 0.0 and elapsed_seconds >= server_duration_seconds:
		_shutdown("DURATION_ELAPSED")
		return
	tick_accumulator += delta
	var steps := 0
	while tick_accumulator >= 1.0 / float(WarfireWorldState.TICK_RATE) and steps < 5:
		tick_accumulator -= 1.0 / float(WarfireWorldState.TICK_RATE)
		steps += 1
		peer_command_budget.clear()
		ai.update()
		simulation.step(1)
		if simulation.world.tick % 2 == 0:
			_broadcast_snapshots()
		if simulation.world.match_phase == "ENDED" and not match_end_sent:
			match_end_sent = true
			_broadcast_match_end()


@rpc("any_peer", "call_remote", "reliable", 1)
func client_message(packet: PackedByteArray) -> void:
	var sender_id := multiplayer.get_remote_sender_id()
	var decoded := WarfireGameProtocol.decode(packet)
	if not bool(decoded.get("ok", false)):
		_send_error(sender_id, str(decoded.get("error", "PACKET_INVALID")))
		return
	var message: Dictionary = decoded.get("message", {})
	if str(message.get("match_id", "")) != match_id:
		_send_error(sender_id, "MATCH_ID_MISMATCH")
		return
	var sequence := int(message.get("sequence", 0))
	var last_sequence := int(peer_sequence.get(sender_id, 0))
	if sequence <= last_sequence:
		_send_error(sender_id, "SEQUENCE_REPLAY")
		return
	peer_sequence[sender_id] = sequence
	var message_type := str(message.get("message_type", ""))
	if message_type in WarfireGameProtocol.CLIENT_MESSAGE_TYPES:
		match message_type:
			WarfireGameProtocol.HELLO:
				_handle_hello(sender_id, message.get("payload", {}))
			WarfireGameProtocol.COMMAND:
				_handle_command(sender_id, message.get("payload", {}))
			WarfireGameProtocol.PING:
				_send_to_peer(sender_id, WarfireGameProtocol.PONG, message.get("payload", {}))
			WarfireGameProtocol.RESYNC_REQUEST:
				_handle_resync(sender_id)
	else:
		_send_error(sender_id, "CLIENT_MESSAGE_TYPE_INVALID")


@rpc("authority", "call_remote", "reliable", 2)
func server_message(_packet: PackedByteArray) -> void:
	pass


func _handle_hello(peer_id: int, payload: Dictionary) -> void:
	var verification := join_ticket_verifier.verify(
		str(payload.get("join_ticket", "")),
		match_id,
		registry.catalog_hash,
		int(Time.get_unix_time_from_system()))
	if not bool(verification.get("ok", false)):
		_send_to_peer(peer_id, WarfireGameProtocol.AUTH_RESULT, {"accepted": false, "reason": "JOIN_TICKET_%s" % verification.get("error", "INVALID")})
		return
	var claims: Dictionary = verification.get("claims", {})
	if str(claims.get("role", "")) != "PLAYER":
		_send_to_peer(peer_id, WarfireGameProtocol.AUTH_RESULT, {"accepted": false, "reason": "ROLE_NOT_SUPPORTED"})
		return
	if int(claims.get("team_id", 0)) != 1:
		_send_to_peer(peer_id, WarfireGameProtocol.AUTH_RESULT, {"accepted": false, "reason": "TEAM_NOT_ASSIGNED"})
		return
	var player_id := PLAYER_ID
	var existing_peer := int(player_to_peer.get(player_id, 0))
	if existing_peer != 0 and existing_peer != peer_id and not _within_reconnect_window(player_id):
		_send_to_peer(peer_id, WarfireGameProtocol.AUTH_RESULT, {"accepted": false, "reason": "PLAYER_ALREADY_CONNECTED"})
		return
	if existing_peer != 0 and existing_peer != peer_id:
		peer_to_player.erase(existing_peer)
		player_to_peer.erase(player_id)
	peer_to_player[peer_id] = player_id
	peer_ticket_claims[peer_id] = claims
	player_to_peer[player_id] = peer_id
	disconnected_at_tick.erase(player_id)
	_send_to_peer(peer_id, WarfireGameProtocol.AUTH_RESULT, {
		"accepted": true,
		"player_id": player_id,
		"ticket_player_id": claims.get("player_id", ""),
		"team_id": claims.get("team_id", 1),
		"role": claims.get("role", "PLAYER"),
		"protocol_version": WarfireGameProtocol.PROTOCOL_VERSION,
		"simulation_version": WarfireWorldState.SIMULATION_VERSION,
		"tick_rate": WarfireWorldState.TICK_RATE,
		"content_catalog_hash": registry.catalog_hash,
		"match_id": match_id,
	})
	_send_snapshot(peer_id, WarfireGameProtocol.RESYNC_RESPONSE)
	print("WARFIRE_SERVER_AUTH peer=%d player=%d" % [peer_id, player_id])


func _handle_command(peer_id: int, payload: Dictionary) -> void:
	var player_id := int(peer_to_player.get(peer_id, 0))
	if player_id == 0:
		_send_to_peer(peer_id, WarfireGameProtocol.COMMAND_REJECTED, {"reason": "NOT_AUTHENTICATED"})
		return
	var budget := int(peer_command_budget.get(peer_id, 0))
	if budget >= MAX_COMMANDS_PER_TICK:
		_send_to_peer(peer_id, WarfireGameProtocol.COMMAND_REJECTED, {"command_id": payload.get("command_id", ""), "reason": "RATE_LIMITED"})
		return
	peer_command_budget[peer_id] = budget + 1
	var command_validation := WarfireGameProtocol.validate_command(payload)
	var command_id := str(payload.get("command_id", ""))
	if not bool(command_validation.get("ok", false)):
		_send_to_peer(peer_id, WarfireGameProtocol.COMMAND_REJECTED, {"command_id": command_id, "reason": command_validation.get("error", "COMMAND_INVALID")})
		return
	var args: Dictionary = payload.get("args", {}).duplicate(true)
	args.erase("player_id")
	args.erase("owner_id")
	var result := simulation.submit_command(player_id, str(payload.get("command_type", "")), args)
	_send_to_peer(peer_id, WarfireGameProtocol.COMMAND_ACK, {
		"command_id": command_id,
		"accepted": bool(result.get("accepted", false)),
		"reason": str(result.get("reason", "")),
		"server_tick": simulation.world.tick,
	})


func _handle_resync(peer_id: int) -> void:
	if not peer_to_player.has(peer_id):
		_send_error(peer_id, "NOT_AUTHENTICATED")
		return
	_send_snapshot(peer_id, WarfireGameProtocol.RESYNC_RESPONSE)


func _broadcast_snapshots() -> void:
	for peer_id in peer_to_player.keys():
		_send_snapshot(int(peer_id), WarfireGameProtocol.FULL_SNAPSHOT)


func _send_snapshot(peer_id: int, message_type: String) -> void:
	var player_id := int(peer_to_player.get(peer_id, 0))
	if player_id == 0:
		return
	var view := WarfireSnapshotFilter.for_player(simulation.world, registry, player_id)
	var payload := {
		"tick": simulation.world.tick,
		"server_state_hash": WarfireSnapshotSerializer.state_hash(simulation.world),
		"view": view,
	}
	_send_to_peer(peer_id, message_type, payload)
	snapshots_sent += 1


func _broadcast_match_end() -> void:
	var payload := {
		"winner_team_id": simulation.world.winner_team_id,
		"tick": simulation.world.tick,
		"state_hash": WarfireSnapshotSerializer.state_hash(simulation.world),
	}
	for peer_id in peer_to_player.keys():
		_send_to_peer(int(peer_id), WarfireGameProtocol.MATCH_END, payload)
	var replay_path := "user://network_match_replay.json"
	var file := FileAccess.open(replay_path, FileAccess.WRITE)
	if file != null:
		file.store_string(JSON.stringify(simulation.replay_recorder.to_dict(), "", true))
		file.close()
	print("WARFIRE_SERVER_MATCH_END winner=%d tick=%d replay=%s" % [simulation.world.winner_team_id, simulation.world.tick, ProjectSettings.globalize_path(replay_path)])


func _send_to_peer(peer_id: int, message_type: String, payload: Dictionary) -> void:
	var message := WarfireGameProtocol.make_message(message_type, server_sequence, payload, match_id)
	server_sequence += 1
	var encoded := WarfireGameProtocol.encode(message)
	if not bool(encoded.get("ok", false)):
		push_error("server encode failed: %s" % encoded.get("error", ""))
		return
	rpc_id(peer_id, "server_message", encoded.get("bytes", PackedByteArray()))


func _send_error(peer_id: int, code: String) -> void:
	_send_to_peer(peer_id, WarfireGameProtocol.SERVER_ERROR, {"code": code})


func _on_peer_connected(peer_id: int) -> void:
	print("WARFIRE_SERVER_PEER_CONNECTED peer=%d" % peer_id)


func _on_peer_disconnected(peer_id: int) -> void:
	var player_id := int(peer_to_player.get(peer_id, 0))
	peer_to_player.erase(peer_id)
	peer_ticket_claims.erase(peer_id)
	peer_sequence.erase(peer_id)
	peer_command_budget.erase(peer_id)
	if player_id != 0:
		player_to_peer.erase(player_id)
		disconnected_at_tick[player_id] = simulation.world.tick
		print("WARFIRE_SERVER_PEER_DISCONNECTED peer=%d player=%d tick=%d" % [peer_id, player_id, simulation.world.tick])


func _within_reconnect_window(player_id: int) -> bool:
	if player_to_peer.has(player_id):
		return false
	if not disconnected_at_tick.has(player_id):
		return false
	return simulation.world.tick - int(disconnected_at_tick[player_id]) <= RECONNECT_GRACE_TICKS


func _shutdown(reason: String) -> void:
	if not running:
		return
	running = false
	print("WARFIRE_SERVER_SHUTDOWN reason=%s tick=%d snapshots=%d" % [reason, simulation.world.tick, snapshots_sent])
	if network_peer != null:
		network_peer.close()
	get_tree().quit(0)


func _fatal(message: String) -> void:
	running = false
	push_error("WARFIRE_SERVER_FATAL: %s" % message)
	get_tree().quit(1)


func _env_string(key: String, fallback: String) -> String:
	var value := OS.get_environment(key)
	return value if not value.is_empty() else fallback


func _env_int(key: String, fallback: int) -> int:
	var value := OS.get_environment(key)
	return int(value) if not value.is_empty() else fallback


func _env_float(key: String, fallback: float) -> float:
	var value := OS.get_environment(key)
	return float(value) if not value.is_empty() else fallback
