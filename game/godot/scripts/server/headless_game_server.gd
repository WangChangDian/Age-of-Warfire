class_name WarfireHeadlessGameServer
extends Node

const DEFAULT_PORT := 17777
const MAX_PLAYERS := 8
const MAX_SPECTATORS := 8
const MAX_CLIENTS := MAX_PLAYERS + MAX_SPECTATORS
const NETWORK_CHANNELS := 4
const DEFAULT_LEGACY_PLAYER_ID := "9f24ef15-26f4-4eb5-833f-0c65e40d5908"
const RECONNECT_GRACE_TICKS := WarfireWorldState.TICK_RATE * 90
const MAX_COMMANDS_PER_TICK := 8
const DEFAULT_SPECTATOR_DELAY_SECONDS := 60.0
const DEFAULT_SPECTATOR_SNAPSHOT_INTERVAL_TICKS := 15

var registry: WarfireContentRegistry
var simulation: WarfireSimulationRunner
var ai_controllers: Array[WarfireSimpleAIController] = []
var network_peer: ENetMultiplayerPeer

var match_id: String = "match.dev.local"
var map_id: String = "map.warfire_crossroads"
var result_callback_url: String = ""
var result_callback_token: String = ""
var match_rng_seed: int = 20261213
var roster_by_ticket_player_id: Dictionary = {}
var match_config: Dictionary = {}
var required_human_count: int = 0
var match_started: bool = false
var join_ticket_secret: String = ""
var join_ticket_verifier: WarfireJoinTicketVerifier
var server_bind_ip: String = "0.0.0.0"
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
var ready_players: Dictionary = {}
var match_end_sent: bool = false
var snapshots_sent: int = 0
var spectator_delay_seconds: float = DEFAULT_SPECTATOR_DELAY_SECONDS
var spectator_delay_ticks: int = WarfireWorldState.TICK_RATE * int(DEFAULT_SPECTATOR_DELAY_SECONDS)
var spectator_snapshot_interval_ticks: int = DEFAULT_SPECTATOR_SNAPSHOT_INTERVAL_TICKS
var spectator_peers: Dictionary = {}
var spectator_last_sent_tick: Dictionary = {}
var spectator_match_end_sent: Dictionary = {}
var spectator_snapshot_history: Array[Dictionary] = []
var pending_client_commands: Dictionary = {}
var last_forwarded_event_index: int = 0
var last_processed_command_log_index: int = 0


func _ready() -> void:
	join_ticket_secret = _env_string("WARFIRE_JOIN_TICKET_SECRET", "")
	server_bind_ip = _env_string("WARFIRE_SERVER_BIND_IP", server_bind_ip)
	server_port = _env_int("WARFIRE_SERVER_PORT", DEFAULT_PORT)
	server_duration_seconds = _env_float("WARFIRE_SERVER_DURATION_SECONDS", 0.0)
	spectator_delay_seconds = maxf(0.0, _env_float("WARFIRE_SPECTATOR_DELAY_SECONDS", DEFAULT_SPECTATOR_DELAY_SECONDS))
	spectator_delay_ticks = int(round(spectator_delay_seconds * float(WarfireWorldState.TICK_RATE)))
	spectator_snapshot_interval_ticks = maxi(1, _env_int("WARFIRE_SPECTATOR_SNAPSHOT_INTERVAL_TICKS", DEFAULT_SPECTATOR_SNAPSHOT_INTERVAL_TICKS))
	if join_ticket_secret.length() < WarfireJoinTicketVerifier.MIN_SECRET_LENGTH:
		_fatal("WARFIRE_JOIN_TICKET_SECRET must contain at least 24 characters")
		return
	join_ticket_verifier = WarfireJoinTicketVerifier.new(join_ticket_secret)
	registry = WarfireContentRegistry.new()
	var errors := registry.load_pack("res://data/content_packs/core.base/manifest.json")
	if not errors.is_empty():
		_fatal("content pack failed: %s" % str(errors))
		return
	errors = _load_match_config()
	if not errors.is_empty():
		_fatal("match config failed: %s" % str(errors))
		return
	simulation = WarfireSimulationRunner.new()
	var specs: Array = match_config.get("player_specs", [])
	errors = simulation.start_match(registry, map_id, specs, match_rng_seed)
	if not errors.is_empty():
		_fatal("match failed to start: %s" % str(errors))
		return
	last_forwarded_event_index = simulation.world.event_log.size()
	last_processed_command_log_index = simulation.world.command_log.size()
	for ai_entry in match_config.get("ai_entries", []):
		ai_controllers.append(WarfireSimpleAIController.new(
			simulation,
			int(ai_entry.get("simulation_player_id", 0)),
			int(ai_entry.get("team_id", 0))))
	network_peer = ENetMultiplayerPeer.new()
	network_peer.set_bind_ip(server_bind_ip)
	var error := network_peer.create_server(server_port, MAX_CLIENTS, NETWORK_CHANNELS)
	if error != OK:
		_fatal("ENet server failed: %d" % error)
		return
	multiplayer.multiplayer_peer = network_peer
	multiplayer.peer_connected.connect(_on_peer_connected)
	multiplayer.peer_disconnected.connect(_on_peer_disconnected)
	running = true
	print("WARFIRE_SERVER_READY bind=%s port=%d match=%s map=%s players=%d humans=%d spectators=%d spectator_delay=%.1f protocol=%d simulation=%s" % [server_bind_ip, server_port, match_id, map_id, specs.size(), required_human_count, MAX_SPECTATORS, spectator_delay_seconds, WarfireGameProtocol.PROTOCOL_VERSION, WarfireWorldState.SIMULATION_VERSION])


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
		if not match_started:
			if not _all_humans_connected():
				continue
			match_started = true
			print("WARFIRE_SERVER_MATCH_START tick=%d connected_humans=%d" % [simulation.world.tick, player_to_peer.size()])
		for ai_controller in ai_controllers:
			ai_controller.update()
		simulation.step(1)
		_forward_command_results()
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
			WarfireGameProtocol.MATCH_READY:
				_handle_match_ready(sender_id)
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
	var role := str(claims.get("role", ""))
	if role == "SPECTATOR":
		_authenticate_spectator(peer_id, claims)
		return
	if role != "PLAYER":
		_send_to_peer(peer_id, WarfireGameProtocol.AUTH_RESULT, {"accepted": false, "reason": "ROLE_NOT_SUPPORTED"})
		return
	var ticket_player_id := str(claims.get("player_id", ""))
	var roster_entry: Dictionary = roster_by_ticket_player_id.get(ticket_player_id, {})
	if roster_entry.is_empty():
		_send_to_peer(peer_id, WarfireGameProtocol.AUTH_RESULT, {"accepted": false, "reason": "PLAYER_NOT_IN_MATCH"})
		return
	if int(claims.get("team_id", 0)) != int(roster_entry.get("team_id", 0)):
		_send_to_peer(peer_id, WarfireGameProtocol.AUTH_RESULT, {"accepted": false, "reason": "TEAM_CLAIM_MISMATCH"})
		return
	var player_id := int(roster_entry.get("simulation_player_id", 0))
	var existing_peer := int(player_to_peer.get(player_id, 0))
	if existing_peer == 0 and disconnected_at_tick.has(player_id) and not _within_reconnect_window(player_id):
		_send_to_peer(peer_id, WarfireGameProtocol.AUTH_RESULT, {"accepted": false, "reason": "RECONNECT_WINDOW_EXPIRED"})
		return
	if existing_peer != 0 and existing_peer != peer_id and not _within_reconnect_window(player_id):
		_send_to_peer(peer_id, WarfireGameProtocol.AUTH_RESULT, {"accepted": false, "reason": "PLAYER_ALREADY_CONNECTED"})
		return
	if existing_peer != 0 and existing_peer != peer_id:
		peer_to_player.erase(existing_peer)
		player_to_peer.erase(player_id)
	peer_to_player[peer_id] = player_id
	peer_ticket_claims[peer_id] = claims
	player_to_peer[player_id] = peer_id
	spectator_peers.erase(peer_id)
	spectator_last_sent_tick.erase(peer_id)
	spectator_match_end_sent.erase(peer_id)
	disconnected_at_tick.erase(player_id)
	_send_to_peer(peer_id, WarfireGameProtocol.AUTH_RESULT, {
		"accepted": true,
		"player_id": player_id,
		"ticket_player_id": ticket_player_id,
		"team_id": int(roster_entry.get("team_id", 0)),
		"role": claims.get("role", "PLAYER"),
		"protocol_version": WarfireGameProtocol.PROTOCOL_VERSION,
		"simulation_version": WarfireWorldState.SIMULATION_VERSION,
		"tick_rate": WarfireWorldState.TICK_RATE,
		"content_catalog_hash": registry.catalog_hash,
		"match_id": match_id,
	})
	_send_snapshot(peer_id, WarfireGameProtocol.RESYNC_RESPONSE)
	print("WARFIRE_SERVER_AUTH peer=%d player=%d team=%d ticket_player=%s" % [peer_id, player_id, int(roster_entry.get("team_id", 0)), ticket_player_id])


func _authenticate_spectator(peer_id: int, claims: Dictionary) -> void:
	if peer_to_player.has(peer_id):
		_send_to_peer(peer_id, WarfireGameProtocol.AUTH_RESULT, {"accepted": false, "reason": "ROLE_CONFLICT"})
		return
	if not spectator_peers.has(peer_id) and spectator_peers.size() >= MAX_SPECTATORS:
		_send_to_peer(peer_id, WarfireGameProtocol.AUTH_RESULT, {"accepted": false, "reason": "SPECTATOR_CAPACITY_REACHED"})
		return
	var ticket_player_id := str(claims.get("player_id", ""))
	spectator_peers[peer_id] = ticket_player_id
	peer_ticket_claims[peer_id] = claims
	spectator_last_sent_tick.erase(peer_id)
	spectator_match_end_sent.erase(peer_id)
	_send_to_peer(peer_id, WarfireGameProtocol.AUTH_RESULT, {
		"accepted": true,
		"player_id": 0,
		"ticket_player_id": ticket_player_id,
		"team_id": 0,
		"role": "SPECTATOR",
		"spectator_delay_seconds": spectator_delay_seconds,
		"spectator_delay_ticks": spectator_delay_ticks,
		"protocol_version": WarfireGameProtocol.PROTOCOL_VERSION,
		"simulation_version": WarfireWorldState.SIMULATION_VERSION,
		"tick_rate": WarfireWorldState.TICK_RATE,
		"content_catalog_hash": registry.catalog_hash,
		"match_id": match_id,
	})
	_send_snapshot(peer_id, WarfireGameProtocol.RESYNC_RESPONSE)
	print("WARFIRE_SERVER_SPECTATOR_AUTH peer=%d ticket_player=%s delay=%.1f active=%d" % [peer_id, ticket_player_id, spectator_delay_seconds, spectator_peers.size()])


func _load_match_config() -> Array[String]:
	var errors: Array[String] = []
	var config: Dictionary = _legacy_match_config()
	var config_path := _env_string("WARFIRE_MATCH_CONFIG", "")
	if not config_path.is_empty():
		if not FileAccess.file_exists(config_path):
			errors.append("WARFIRE_MATCH_CONFIG does not exist: %s" % config_path)
			return errors
		var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(config_path))
		if not parsed is Dictionary:
			errors.append("WARFIRE_MATCH_CONFIG must contain a JSON object")
			return errors
		config = parsed
	config["match_id"] = str(config.get("match_id", _env_string("WARFIRE_MATCH_ID", match_id)))
	config["map_id"] = str(config.get("map_id", "map.warfire_crossroads"))
	config["rng_seed"] = int(config.get("rng_seed", _env_int("WARFIRE_RNG_SEED", 20261213)))
	config["content_catalog_hash"] = str(config.get("content_catalog_hash", registry.catalog_hash))
	if str(config.get("content_catalog_hash", "")) != registry.catalog_hash:
		errors.append("content catalog hash mismatch: config=%s loaded=%s" % [config.get("content_catalog_hash", ""), registry.catalog_hash])
	var players_value: Variant = config.get("players", [])
	if not players_value is Array or players_value.is_empty():
		errors.append("players must be a non-empty array")
		return errors
	var players: Array = players_value
	if players.size() > MAX_PLAYERS:
		errors.append("players exceeds MAX_PLAYERS")
		return errors
	match_id = str(config.get("match_id", ""))
	map_id = str(config.get("map_id", ""))
	match_rng_seed = int(config.get("rng_seed", 1))
	if match_id.is_empty() or map_id.is_empty():
		errors.append("match_id and map_id are required")
		return errors
	roster_by_ticket_player_id.clear()
	var player_specs: Array = []
	var ai_entries: Array = []
	var simulation_ids: Dictionary = {}
	var team_slots: Dictionary = {}
	required_human_count = 0
	for index in range(players.size()):
		var entry_value: Variant = players[index]
		if not entry_value is Dictionary:
			errors.append("players[%d] must be an object" % index)
			continue
		var entry: Dictionary = entry_value
		var simulation_player_id := int(entry.get("simulation_player_id", 0))
		var team_id := int(entry.get("team_id", 0))
		var team_slot := int(entry.get("team_slot", 0))
		var controller := str(entry.get("controller", "HUMAN"))
		var civilization_id := str(entry.get("civilization_id", "civ.warfire"))
		var spawn_id := str(entry.get("spawn_id", "spawn.warfire.team%d.slot%d" % [team_id, team_slot]))
		if simulation_player_id <= 0 or simulation_ids.has(simulation_player_id):
			errors.append("players[%d] has invalid or duplicate simulation_player_id" % index)
			continue
		if team_id < 1 or team_id > 2 or team_slot < 1 or team_slot > 4:
			errors.append("players[%d] has invalid team assignment" % index)
			continue
		var team_slot_key := "%d:%d" % [team_id, team_slot]
		if team_slots.has(team_slot_key):
			errors.append("players[%d] duplicates team slot %s" % [index, team_slot_key])
			continue
		if controller != "HUMAN" and controller != "AI":
			errors.append("players[%d] controller must be HUMAN or AI" % index)
			continue
		simulation_ids[simulation_player_id] = true
		team_slots[team_slot_key] = true
		var spec := {
			"player_id": simulation_player_id,
			"team_id": team_id,
			"civilization_id": civilization_id,
			"spawn_id": spawn_id,
			"team_slot": team_slot,
		}
		player_specs.append(spec)
		if controller == "HUMAN":
			var ticket_player_id := str(entry.get("player_id", ""))
			if ticket_player_id.is_empty() or roster_by_ticket_player_id.has(ticket_player_id):
				errors.append("players[%d] has empty or duplicate ticket player_id" % index)
				continue
			roster_by_ticket_player_id[ticket_player_id] = {
				"simulation_player_id": simulation_player_id,
				"team_id": team_id,
				"team_slot": team_slot,
			}
			required_human_count += 1
		else:
			ai_entries.append({
				"simulation_player_id": simulation_player_id,
				"team_id": team_id,
			})
	if required_human_count == 0:
		errors.append("at least one HUMAN player is required")
	if errors.is_empty():
		match_config = config
		match_config["player_specs"] = player_specs
		match_config["ai_entries"] = ai_entries
	return errors


func _legacy_match_config() -> Dictionary:
	return {
		"match_id": _env_string("WARFIRE_MATCH_ID", match_id),
		"map_id": _env_string("WARFIRE_MAP_ID", map_id),
		"rng_seed": _env_int("WARFIRE_RNG_SEED", 20261213),
		"content_catalog_hash": registry.catalog_hash,
		"players": [
			{
				"player_id": _env_string("WARFIRE_MATCH_PLAYER_ID", DEFAULT_LEGACY_PLAYER_ID),
				"simulation_player_id": 1,
				"team_id": 1,
				"team_slot": 1,
				"civilization_id": "civ.warfire",
				"controller": "HUMAN",
			},
			{
				"player_id": "",
				"simulation_player_id": 2,
				"team_id": 2,
				"team_slot": 1,
				"civilization_id": "civ.warfire",
				"controller": "AI",
			},
		],
	}


func _forward_command_results() -> void:
	var events := simulation.world.event_log
	if last_forwarded_event_index > events.size():
		last_forwarded_event_index = 0
	for event_index in range(last_forwarded_event_index, events.size()):
		var event: Dictionary = events[event_index]
		if str(event.get("type", "")) != "COMMAND_REJECTED":
			continue
		var sequence := int(event.get("sequence", 0))
		var mapping: Dictionary = pending_client_commands.get(sequence, {})
		if mapping.is_empty():
			continue
		var event_player_id := int(event.get("player_id", -1))
		if event_player_id != int(mapping.get("player_id", -1)):
			continue
		var peer_id := int(mapping.get("peer_id", 0))
		if peer_id <= 0 or not player_to_peer.has(event_player_id) or int(player_to_peer[event_player_id]) != peer_id:
			continue
		_send_to_peer(peer_id, WarfireGameProtocol.GAME_EVENT, {
			"event_type": "COMMAND_REJECTED",
			"command_id": str(mapping.get("command_id", "")),
			"command_type": str(event.get("command_type", "")),
			"reason": str(event.get("reason", "")),
			"tick": simulation.world.tick,
		})
	last_forwarded_event_index = events.size()

	var command_log := simulation.world.command_log
	if last_processed_command_log_index > command_log.size():
		last_processed_command_log_index = 0
	for command_index in range(last_processed_command_log_index, command_log.size()):
		var command: Dictionary = command_log[command_index]
		pending_client_commands.erase(int(command.get("sequence", 0)))
	last_processed_command_log_index = command_log.size()


func _all_humans_connected() -> bool:
	return required_human_count > 0 \
		and player_to_peer.size() >= required_human_count \
		and ready_players.size() >= required_human_count


func _handle_match_ready(peer_id: int) -> void:
	if spectator_peers.has(peer_id):
		_send_error(peer_id, "SPECTATOR_READ_ONLY")
		return
	var player_id := int(peer_to_player.get(peer_id, 0))
	if player_id == 0:
		_send_error(peer_id, "NOT_AUTHENTICATED")
		return
	ready_players[player_id] = true
	print("WARFIRE_SERVER_PLAYER_READY peer=%d player=%d ready=%d/%d" % [peer_id, player_id, ready_players.size(), required_human_count])


func _handle_command(peer_id: int, payload: Dictionary) -> void:
	if spectator_peers.has(peer_id):
		_send_to_peer(peer_id, WarfireGameProtocol.COMMAND_REJECTED, {
			"command_id": payload.get("command_id", ""),
			"reason": "SPECTATOR_READ_ONLY",
		})
		return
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
	if bool(result.get("accepted", false)):
		var sequence := int(result.get("sequence", 0))
		if sequence > 0:
			pending_client_commands[sequence] = {
				"peer_id": peer_id,
				"player_id": player_id,
				"command_id": command_id,
			}
	_send_to_peer(peer_id, WarfireGameProtocol.COMMAND_ACK, {
		"command_id": command_id,
		"accepted": bool(result.get("accepted", false)),
		"reason": str(result.get("reason", "")),
		"server_tick": simulation.world.tick,
	})


func _handle_resync(peer_id: int) -> void:
	if not peer_to_player.has(peer_id) and not spectator_peers.has(peer_id):
		_send_error(peer_id, "NOT_AUTHENTICATED")
		return
	_send_snapshot(peer_id, WarfireGameProtocol.RESYNC_RESPONSE)


func _broadcast_snapshots() -> void:
	_capture_spectator_snapshot()
	for peer_id in peer_to_player.keys():
		_send_snapshot(int(peer_id), WarfireGameProtocol.FULL_SNAPSHOT)
	for peer_id in spectator_peers.keys():
		_send_snapshot(int(peer_id), WarfireGameProtocol.FULL_SNAPSHOT)


func _send_snapshot(peer_id: int, message_type: String) -> void:
	if spectator_peers.has(peer_id):
		_send_spectator_snapshot(peer_id, message_type)
		return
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


func _capture_spectator_snapshot(force: bool = false) -> void:
	var current_tick := simulation.world.tick
	if not force and current_tick % spectator_snapshot_interval_ticks != 0:
		return
	if not spectator_snapshot_history.is_empty() and int(spectator_snapshot_history[-1].get("tick", -1)) == current_tick:
		return
	spectator_snapshot_history.append({
		"tick": current_tick,
		"server_state_hash": WarfireSnapshotSerializer.state_hash(simulation.world),
		"view": WarfireSnapshotFilter.for_spectator(simulation.world),
	})
	var oldest_retained_tick := current_tick - spectator_delay_ticks - spectator_snapshot_interval_ticks * 2
	while not spectator_snapshot_history.is_empty() and int(spectator_snapshot_history[0].get("tick", 0)) < oldest_retained_tick:
		spectator_snapshot_history.pop_front()


func _latest_delayed_spectator_snapshot() -> Dictionary:
	var cutoff_tick := simulation.world.tick - spectator_delay_ticks
	for index in range(spectator_snapshot_history.size() - 1, -1, -1):
		var snapshot: Dictionary = spectator_snapshot_history[index]
		if int(snapshot.get("tick", 0)) <= cutoff_tick:
			return snapshot
	return {}


func _send_spectator_snapshot(peer_id: int, message_type: String) -> void:
	var snapshot := _latest_delayed_spectator_snapshot()
	if snapshot.is_empty():
		return
	var snapshot_tick := int(snapshot.get("tick", 0))
	if message_type == WarfireGameProtocol.FULL_SNAPSHOT and int(spectator_last_sent_tick.get(peer_id, -1)) == snapshot_tick:
		return
	var view: Dictionary = snapshot.get("view", {})
	_send_to_peer(peer_id, message_type, {
		"tick": snapshot_tick,
		"server_tick": simulation.world.tick,
		"delay_ticks": spectator_delay_ticks,
		"server_state_hash": snapshot.get("server_state_hash", ""),
		"view": view,
	})
	spectator_last_sent_tick[peer_id] = snapshot_tick
	snapshots_sent += 1
	if str(view.get("match_phase", "")) == "ENDED" and not bool(spectator_match_end_sent.get(peer_id, false)):
		spectator_match_end_sent[peer_id] = true
		_send_to_peer(peer_id, WarfireGameProtocol.MATCH_END, {
			"winner_team_id": int(view.get("winner_team_id", -1)),
			"tick": snapshot_tick,
			"state_hash": snapshot.get("server_state_hash", ""),
			"reason": view.get("match_end_reason", ""),
		})


func _broadcast_match_end() -> void:
	_capture_spectator_snapshot(true)
	var payload := {
		"winner_team_id": simulation.world.winner_team_id,
		"tick": simulation.world.tick,
		"state_hash": WarfireSnapshotSerializer.state_hash(simulation.world),
		"reason": simulation.world.match_end_reason,
	}
	for peer_id in peer_to_player.keys():
		_send_to_peer(int(peer_id), WarfireGameProtocol.MATCH_END, payload)
	var replay_path := "user://network_match_replay.json"
	var replay_json := JSON.stringify(simulation.replay_recorder.to_dict(), "", true)
	var replay_bytes := replay_json.to_utf8_buffer()
	var replay_hash := HashingContext.new()
	replay_hash.start(HashingContext.HASH_SHA256)
	replay_hash.update(replay_bytes)
	var replay_sha256 := replay_hash.finish().hex_encode()
	var file := FileAccess.open(replay_path, FileAccess.WRITE)
	if file != null:
		file.store_string(replay_json)
		file.close()
	print("WARFIRE_SERVER_MATCH_END winner=%d tick=%d replay=%s sha256=%s size=%d" % [simulation.world.winner_team_id, simulation.world.tick, ProjectSettings.globalize_path(replay_path), replay_sha256, replay_bytes.size()])
	var callback_winner: Variant = null if simulation.world.winner_team_id < 0 else simulation.world.winner_team_id
	_send_result_callback({
		"winner_team_id": callback_winner,
		"tick": simulation.world.tick,
		"state_hash": WarfireSnapshotSerializer.state_hash(simulation.world),
		"reason": simulation.world.match_end_reason,
		"replay_path": replay_path,
		"replay_sha256": replay_sha256,
		"replay_size_bytes": replay_bytes.size(),
		"replay_duration_ms": int(round(float(simulation.world.tick) * 1000.0 / float(WarfireWorldState.TICK_RATE))),
		"replay_format_version": 1,
	})


func _send_result_callback(payload: Dictionary) -> void:
	if result_callback_url.is_empty():
		return
	if result_callback_token.length() < 24:
		push_error("result callback token is not configured")
		return
	var request := HTTPRequest.new()
	add_child(request)
	request.request_completed.connect(_on_result_callback_completed.bind(request))
	var headers := PackedStringArray([
		"Content-Type: application/json",
		"X-Warfire-Internal-Token: " + result_callback_token,
	])
	var error := request.request(
		result_callback_url,
		headers,
		HTTPClient.METHOD_POST,
		JSON.stringify(payload))
	if error != OK:
		push_error("result callback request failed: %d" % error)
		request.queue_free()
	else:
		print("WARFIRE_SERVER_RESULT_CALLBACK_SENT match=%s winner=%d tick=%d" % [match_id, int(payload.get("winner_team_id", -1)), int(payload.get("tick", 0))])


func _on_result_callback_completed(_result: int, response_code: int, _headers: PackedStringArray, body: PackedByteArray, request: HTTPRequest) -> void:
	print("WARFIRE_SERVER_RESULT_CALLBACK_RESULT code=%d body=%s" % [response_code, body.get_string_from_utf8()])
	request.queue_free()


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
	var spectator_ticket_id := str(spectator_peers.get(peer_id, ""))
	peer_to_player.erase(peer_id)
	spectator_peers.erase(peer_id)
	spectator_last_sent_tick.erase(peer_id)
	spectator_match_end_sent.erase(peer_id)
	peer_ticket_claims.erase(peer_id)
	peer_sequence.erase(peer_id)
	peer_command_budget.erase(peer_id)
	if player_id != 0:
		player_to_peer.erase(player_id)
		disconnected_at_tick[player_id] = simulation.world.tick
		print("WARFIRE_SERVER_PEER_DISCONNECTED peer=%d player=%d tick=%d" % [peer_id, player_id, simulation.world.tick])
	elif not spectator_ticket_id.is_empty():
		print("WARFIRE_SERVER_SPECTATOR_DISCONNECTED peer=%d ticket_player=%s tick=%d active=%d" % [peer_id, spectator_ticket_id, simulation.world.tick, spectator_peers.size()])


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
