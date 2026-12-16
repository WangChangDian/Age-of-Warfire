class_name WarfireBattleNetworkClient
extends Node

signal state_changed(state: String, message: String)
signal authenticated(player_id: int, team_id: int)
signal snapshot_applied(world: WarfireWorldState)
signal command_result(command_id: String, accepted: bool, reason: String)
signal game_event(event: Dictionary)
signal match_ended(winner_team_id: int, reason: String)
signal connection_failed(reason: String)

const STATE_IDLE := "IDLE"
const STATE_CONNECTING := "CONNECTING"
const STATE_AUTHENTICATING := "AUTHENTICATING"
const STATE_AUTHENTICATED := "AUTHENTICATED"
const STATE_LIVE := "LIVE"
const STATE_RECONNECTING := "RECONNECTING"
const STATE_ENDED := "ENDED"
const STATE_FAILED := "FAILED"
const STATE_STOPPED := "STOPPED"

const PING_INTERVAL_SECONDS := 2.0
const AUTH_TIMEOUT_SECONDS := 10.0
const SNAPSHOT_TIMEOUT_SECONDS := 10.0
const SERVER_ACTIVITY_TIMEOUT_SECONDS := 12.0
const RECONNECT_DEADLINE_SECONDS := 60.0
const MAX_RECONNECT_ATTEMPTS := 6
const DEFAULT_RECONNECT_BACKOFF_SECONDS := [0.0, 0.5, 1.0, 2.0, 4.0, 5.0]
const RECOVERABLE_TICKET_ERRORS := [
	"REQUEST_TIMEOUT",
	"NETWORK_UNREACHABLE",
	"NETWORK_REQUEST_FAILED",
	"NETWORK_REQUEST_BUSY",
	"BACKEND_SERVER_ERROR",
	"BACKEND_HTTP_ERROR",
	"MATCH_SERVER_NOT_READY",
]

class AttemptWaiter extends RefCounted:
	signal finished(result: Dictionary)

	var done: bool = false
	var result: Dictionary = {}

	func complete(value: Dictionary) -> void:
		if done:
			return
		done = true
		result = value
		finished.emit(value)


var registry: WarfireContentRegistry
var network_peer: ENetMultiplayerPeer
var match_id: String = ""
var expected_map_id: String = ""
var server_host: String = ""
var server_port: int = 0
var room_id: String = ""
var join_ticket: String = ""
var sequence: int = 1
var state: String = STATE_IDLE
var local_player_id: int = 0
var local_team_id: int = 0
var elapsed_since_auth_request: float = 0.0
var ping_elapsed: float = 0.0
var pending_commands: Dictionary = {}
var reconnect_enabled: bool = false
var reconnect_attempts: int = 0
var reconnect_successes: int = 0
var max_reconnect_attempts: int = MAX_RECONNECT_ATTEMPTS
var reconnect_deadline_seconds: float = RECONNECT_DEADLINE_SECONDS
var reconnect_backoff_seconds: Array = DEFAULT_RECONNECT_BACKOFF_SECONDS.duplicate()
var reconnect_loop_active: bool = false
var awaiting_auth: bool = false
var awaiting_snapshot: bool = false
var last_snapshot_tick: int = -1
var last_reconnect_reason: String = ""
var _ticket_provider: Callable = Callable()
var _multiplayer_signals_bound: bool = false
var _session_serial: int = 0
var _attempt_active: bool = false
var _attempt_elapsed: float = 0.0
var _attempt_waiter: AttemptWaiter = null
var _reconnect_started_msec: int = 0
var _last_server_activity_msec: int = 0
var _initial_join_ticket: String = ""
var _used_tickets: Dictionary = {}


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS


func configure(
	config: Dictionary,
	content_registry: WarfireContentRegistry,
	ticket_provider: Callable = Callable()
) -> Dictionary:
	match_id = str(config.get("match_id", ""))
	expected_map_id = str(config.get("map_id", "map.warfire_crossroads"))
	server_host = str(config.get("server_host", "")).strip_edges()
	server_port = int(config.get("server_port", 0))
	join_ticket = str(config.get("join_ticket", ""))
	room_id = str(config.get("room_id", ""))
	registry = content_registry
	_ticket_provider = ticket_provider
	if match_id.is_empty() or server_host.is_empty() or join_ticket.is_empty() or registry == null:
		return {"ok": false, "error": "NETWORK_CONFIG_INVALID"}
	if server_port < 1 or server_port > 65535:
		return {"ok": false, "error": "NETWORK_PORT_INVALID"}
	if expected_map_id.is_empty() or not registry.maps.has(expected_map_id):
		return {"ok": false, "error": "NETWORK_MAP_INVALID"}
	if config.has("protocol_version") and int(config.get("protocol_version", 0)) > 0:
		if int(config.get("protocol_version", 0)) != WarfireGameProtocol.PROTOCOL_VERSION:
			return {"ok": false, "error": "NETWORK_PROTOCOL_MISMATCH"}
	if config.has("content_catalog_hash"):
		var configured_hash := str(config.get("content_catalog_hash", ""))
		if not configured_hash.is_empty() and configured_hash != registry.catalog_hash:
			return {"ok": false, "error": "NETWORK_CATALOG_MISMATCH"}
	if not room_id.is_empty() and not WarfireBackendSession.is_uuid(room_id):
		return {"ok": false, "error": "NETWORK_ROOM_ID_INVALID"}
	if not room_id.is_empty() and not _ticket_provider.is_valid():
		room_id = ""
	reconnect_enabled = not room_id.is_empty() and _ticket_provider.is_valid()
	_initial_join_ticket = join_ticket
	return {"ok": true, "error": ""}


func start() -> Dictionary:
	if state != STATE_IDLE:
		return {"ok": false, "error": "NETWORK_CLIENT_ALREADY_STARTED"}
	_used_tickets.clear()
	if not join_ticket.is_empty():
		_used_tickets[join_ticket] = true
	_session_serial += 1
	reconnect_loop_active = false
	_attempt_active = false
	awaiting_auth = false
	awaiting_snapshot = false
	last_snapshot_tick = -1
	reconnect_attempts = 0
	ping_elapsed = 0.0
	elapsed_since_auth_request = 0.0
	var connected := _begin_connection_attempt(false)
	if not bool(connected.get("ok", false)):
		var connect_error := str(connected.get("error", "ENET_CONNECT_CREATE_FAILED"))
		_handle_connection_failure(connect_error, true)
		return {"ok": false, "error": connect_error}
	_set_state(STATE_CONNECTING, "正在连接战场服务器…")
	return {"ok": true, "error": ""}


func _process(delta: float) -> void:
	if state in [STATE_IDLE, STATE_FAILED, STATE_STOPPED, STATE_ENDED]:
		return
	if _attempt_active:
		_attempt_elapsed += delta
		elapsed_since_auth_request = _attempt_elapsed
		if awaiting_auth and _attempt_elapsed > AUTH_TIMEOUT_SECONDS:
			_handle_connection_failure("NETWORK_AUTH_TIMEOUT", true)
			return
		if awaiting_snapshot and _attempt_elapsed > SNAPSHOT_TIMEOUT_SECONDS:
			_handle_connection_failure("NETWORK_SNAPSHOT_TIMEOUT", true)
			return
	if state == STATE_LIVE:
		ping_elapsed += delta
		if ping_elapsed >= PING_INTERVAL_SECONDS:
			ping_elapsed = 0.0
			_send(WarfireGameProtocol.PING, {"client_time_ms": Time.get_ticks_msec()})
		if Time.get_ticks_msec() - _last_server_activity_msec > int(SERVER_ACTIVITY_TIMEOUT_SECONDS * 1000.0):
			_handle_connection_failure("SERVER_ACTIVITY_TIMEOUT", true)


func check_connection_after_resume() -> void:
	if state == STATE_LIVE and Time.get_ticks_msec() - _last_server_activity_msec > int(SERVER_ACTIVITY_TIMEOUT_SECONDS * 1000.0):
		_handle_connection_failure("SERVER_ACTIVITY_TIMEOUT", true)


func request_resync() -> void:
	if state in [STATE_LIVE, STATE_AUTHENTICATED]:
		_send(WarfireGameProtocol.RESYNC_REQUEST, {})


func send_match_ready() -> void:
	if state in [STATE_LIVE, STATE_AUTHENTICATED]:
		_send(WarfireGameProtocol.MATCH_READY, {})


func send_command(command_type: String, args: Dictionary) -> Dictionary:
	if state != STATE_LIVE:
		return {"accepted": false, "reason": "NETWORK_NOT_LIVE"}
	var command_id := "cmd-%d-%d" % [local_player_id, sequence]
	var payload := {
		"command_id": command_id,
		"command_type": command_type,
		"args": args.duplicate(true),
	}
	var validation := WarfireGameProtocol.validate_command(payload)
	if not bool(validation.get("ok", false)):
		return {"accepted": false, "reason": validation.get("error", "COMMAND_INVALID")}
	pending_commands[command_id] = true
	var sent := _send(WarfireGameProtocol.COMMAND, payload)
	if not bool(sent.get("ok", false)):
		pending_commands.erase(command_id)
		return {"accepted": false, "reason": sent.get("error", "COMMAND_SEND_FAILED")}
	return {"accepted": true, "pending": true, "command_id": command_id}


@rpc("any_peer", "call_remote", "reliable", 1)
func client_message(_packet: PackedByteArray) -> void:
	pass


@rpc("authority", "call_remote", "reliable", 2)
func server_message(packet: PackedByteArray) -> void:
	var decoded := WarfireGameProtocol.decode(packet)
	if not bool(decoded.get("ok", false)):
		_fail("SERVER_PACKET_INVALID_%s" % decoded.get("error", ""))
		return
	_process_decoded_server_message(decoded.get("message", {}))


func _process_decoded_server_message(message: Dictionary) -> void:
	if state in [STATE_STOPPED, STATE_FAILED]:
		return
	if str(message.get("match_id", "")) != match_id:
		_fail("SERVER_MATCH_ID_MISMATCH")
		return
	_last_server_activity_msec = Time.get_ticks_msec()
	match str(message.get("message_type", "")):
		WarfireGameProtocol.AUTH_RESULT:
			_handle_auth(message.get("payload", {}))
		WarfireGameProtocol.RESYNC_RESPONSE, WarfireGameProtocol.FULL_SNAPSHOT:
			_handle_snapshot(message.get("payload", {}), str(message.get("message_type", "")))
		WarfireGameProtocol.COMMAND_ACK, WarfireGameProtocol.COMMAND_REJECTED:
			_handle_command_result(message.get("payload", {}))
		WarfireGameProtocol.GAME_EVENT:
			var event: Variant = message.get("payload", {})
			if event is Dictionary:
				game_event.emit(event)
		WarfireGameProtocol.MATCH_END:
			_handle_match_end(message.get("payload", {}))
		WarfireGameProtocol.PONG:
			pass
		WarfireGameProtocol.SERVER_ERROR:
			var code := str(message.get("payload", {}).get("code", "SERVER_ERROR"))
			_handle_connection_failure("SERVER_ERROR_" + code, true)


func _begin_connection_attempt(reconnecting: bool) -> Dictionary:
	_close_network_peer()
	sequence = 1
	_attempt_active = true
	_attempt_elapsed = 0.0
	elapsed_since_auth_request = 0.0
	awaiting_auth = true
	awaiting_snapshot = false
	_last_server_activity_msec = Time.get_ticks_msec()
	if reconnecting:
		_attempt_waiter = AttemptWaiter.new()
	var established := _establish_connection()
	if not bool(established.get("ok", false)):
		_attempt_active = false
		awaiting_auth = false
		return established
	return {"ok": true, "error": ""}


func _establish_connection() -> Dictionary:
	network_peer = ENetMultiplayerPeer.new()
	var error := network_peer.create_client(server_host, server_port, 4)
	if error != OK:
		network_peer = null
		return {"ok": false, "error": "ENET_CONNECT_CREATE_FAILED"}
	var multiplayer_api := get_multiplayer()
	if multiplayer_api == null:
		network_peer.close()
		network_peer = null
		return {"ok": false, "error": "MULTIPLAYER_UNAVAILABLE"}
	multiplayer_api.multiplayer_peer = network_peer
	_bind_multiplayer_signals()
	return {"ok": true, "error": ""}


func _close_network_peer() -> void:
	if network_peer != null:
		network_peer.close()
		network_peer = null
	var multiplayer_api := get_multiplayer()
	if multiplayer_api != null and multiplayer_api.multiplayer_peer != null:
		multiplayer_api.multiplayer_peer = null


func _bind_multiplayer_signals() -> void:
	if _multiplayer_signals_bound:
		return
	var multiplayer_api := get_multiplayer()
	if multiplayer_api == null:
		_multiplayer_signals_bound = false
		return
	_multiplayer_signals_bound = true
	if not multiplayer_api.connected_to_server.is_connected(_on_connected_to_server):
		multiplayer_api.connected_to_server.connect(_on_connected_to_server)
	if not multiplayer_api.connection_failed.is_connected(_on_connection_failed):
		multiplayer_api.connection_failed.connect(_on_connection_failed)
	if not multiplayer_api.server_disconnected.is_connected(_on_server_disconnected):
		multiplayer_api.server_disconnected.connect(_on_server_disconnected)


func _unbind_multiplayer_signals() -> void:
	if not _multiplayer_signals_bound:
		return
	_multiplayer_signals_bound = false
	var multiplayer_api := get_multiplayer()
	if multiplayer_api == null:
		return
	if multiplayer_api.connected_to_server.is_connected(_on_connected_to_server):
		multiplayer_api.connected_to_server.disconnect(_on_connected_to_server)
	if multiplayer_api.connection_failed.is_connected(_on_connection_failed):
		multiplayer_api.connection_failed.disconnect(_on_connection_failed)
	if multiplayer_api.server_disconnected.is_connected(_on_server_disconnected):
		multiplayer_api.server_disconnected.disconnect(_on_server_disconnected)


func _on_connected_to_server() -> void:
	if state in [STATE_FAILED, STATE_STOPPED, STATE_ENDED]:
		return
	awaiting_auth = true
	awaiting_snapshot = false
	_attempt_elapsed = 0.0
	if state != STATE_RECONNECTING:
		_set_state(STATE_AUTHENTICATING, "正在验证联机票据…")
	_send(WarfireGameProtocol.HELLO, {
		"join_ticket": join_ticket,
		"content_catalog_hash": registry.catalog_hash,
	})


func _handle_auth(payload: Dictionary) -> void:
	if not bool(payload.get("accepted", false)):
		var reason := str(payload.get("reason", "UNKNOWN"))
		var code := "JOIN_REJECTED_%s" % reason
		var recoverable := reason == "PLAYER_ALREADY_CONNECTED"
		_handle_connection_failure(code, recoverable)
		return
	var role := str(payload.get("role", ""))
	var player_id := int(payload.get("player_id", 0))
	var team_id := int(payload.get("team_id", 0))
	if role != "PLAYER" or player_id <= 0 or team_id < 1 or team_id > 2:
		_handle_connection_failure("AUTH_IDENTITY_INVALID", false)
		return
	if int(payload.get("protocol_version", -1)) != WarfireGameProtocol.PROTOCOL_VERSION:
		_handle_connection_failure("AUTH_PROTOCOL_MISMATCH", false)
		return
	if str(payload.get("simulation_version", "")) != WarfireWorldState.SIMULATION_VERSION:
		_handle_connection_failure("AUTH_SIMULATION_MISMATCH", false)
		return
	if int(payload.get("tick_rate", -1)) != WarfireWorldState.TICK_RATE:
		_handle_connection_failure("AUTH_TICK_RATE_MISMATCH", false)
		return
	if str(payload.get("content_catalog_hash", "")) != registry.catalog_hash:
		_handle_connection_failure("AUTH_CATALOG_MISMATCH", false)
		return
	if str(payload.get("match_id", "")) != match_id:
		_handle_connection_failure("AUTH_MATCH_MISMATCH", false)
		return
	if local_player_id > 0 and (player_id != local_player_id or team_id != local_team_id):
		_handle_connection_failure("RECONNECT_IDENTITY_CHANGED", false)
		return
	local_player_id = player_id
	local_team_id = team_id
	awaiting_auth = false
	awaiting_snapshot = true
	_attempt_elapsed = 0.0
	authenticated.emit(local_player_id, local_team_id)
	if state == STATE_RECONNECTING:
		_set_state(STATE_RECONNECTING, "身份验证完成，正在恢复权威快照…")
	else:
		_set_state(STATE_AUTHENTICATED, "身份验证完成，等待战场快照…")


func _handle_snapshot(payload: Dictionary, message_type: String) -> void:
	if not (payload.get("view", null) is Dictionary):
		_handle_connection_failure("SNAPSHOT_VIEW_INVALID", false)
		return
	var snapshot: Dictionary = payload.get("view", {})
	var server_hash := str(payload.get("server_state_hash", ""))
	if server_hash.is_empty() or not server_hash.begins_with("sha256:") or server_hash.length() != 71:
		_handle_connection_failure("SNAPSHOT_STATE_HASH_INVALID", false)
		return
	var payload_tick := int(payload.get("tick", -1))
	if payload_tick != int(snapshot.get("tick", -2)):
		_handle_connection_failure("SNAPSHOT_TICK_MISMATCH", false)
		return
	if str(snapshot.get("viewer_role", "")) != "PLAYER" or int(snapshot.get("viewer_player_id", 0)) != local_player_id:
		_handle_connection_failure("SNAPSHOT_VIEWER_INVALID", false)
		return
	if str(snapshot.get("simulation_version", "")) != WarfireWorldState.SIMULATION_VERSION or int(snapshot.get("tick_rate", 0)) != WarfireWorldState.TICK_RATE:
		_handle_connection_failure("SNAPSHOT_VERSION_MISMATCH", false)
		return
	var result := WarfireRemoteSnapshotApplier.from_snapshot(snapshot, registry.catalog_hash, expected_map_id)
	if not bool(result.get("ok", false)):
		_handle_connection_failure("SNAPSHOT_REJECTED_%s" % result.get("error", "UNKNOWN"), false)
		return
	var world: WarfireWorldState = result.get("world") as WarfireWorldState
	if world == null or world.map_id != expected_map_id:
		_handle_connection_failure("SNAPSHOT_MAP_CHANGED", false)
		return
	if last_snapshot_tick >= 0 and world.tick < last_snapshot_tick:
		_handle_connection_failure("SNAPSHOT_TICK_REGRESSED", false)
		return
	last_snapshot_tick = world.tick
	var was_reconnecting := state == STATE_RECONNECTING
	_attempt_active = false
	awaiting_auth = false
	awaiting_snapshot = false
	_attempt_elapsed = 0.0
	_last_server_activity_msec = Time.get_ticks_msec()
	if was_reconnecting:
		reconnect_successes += 1
		_set_state(STATE_LIVE, "已恢复联机连接")
	elif state != STATE_LIVE:
		_set_state(STATE_LIVE, "已连接权威战场")
	snapshot_applied.emit(world)
	_resolve_attempt_waiter({"ok": true, "reason": "", "recoverable": false})


func _handle_command_result(payload: Dictionary) -> void:
	var command_id := str(payload.get("command_id", ""))
	if command_id.is_empty() or not pending_commands.has(command_id):
		return
	pending_commands.erase(command_id)
	var accepted := bool(payload.get("accepted", false))
	command_result.emit(command_id, accepted, str(payload.get("reason", "")))


func _handle_match_end(payload: Dictionary) -> void:
	var winner_team_id := int(payload.get("winner_team_id", -1))
	var reason := str(payload.get("reason", ""))
	var tick := int(payload.get("tick", -1))
	if tick < 0 or (last_snapshot_tick >= 0 and tick < last_snapshot_tick):
		_handle_connection_failure("MATCH_END_TICK_INVALID", false)
		return
	var state_hash := str(payload.get("state_hash", ""))
	if state_hash.is_empty() or not state_hash.begins_with("sha256:") or state_hash.length() != 71:
		_handle_connection_failure("MATCH_END_STATE_HASH_INVALID", false)
		return
	_fail_pending_commands("MATCH_ENDED")
	_cancel_reconnect_loop()
	_attempt_active = false
	awaiting_auth = false
	awaiting_snapshot = false
	state = STATE_ENDED
	_resolve_attempt_waiter({"ok": false, "reason": "MATCH_ENDED", "recoverable": false})
	_close_network_peer()
	_unbind_multiplayer_signals()
	_set_state(STATE_ENDED, "对局结束")
	match_ended.emit(winner_team_id, reason)


func _send(message_type: String, payload: Dictionary) -> Dictionary:
	var message := WarfireGameProtocol.make_message(message_type, sequence, payload, match_id)
	sequence += 1
	var encoded := WarfireGameProtocol.encode(message)
	if not bool(encoded.get("ok", false)):
		return {"ok": false, "error": encoded.get("error", "MESSAGE_ENCODE_FAILED")}
	_dispatch_encoded(encoded.get("bytes", PackedByteArray()))
	return {"ok": true, "error": ""}


func _dispatch_encoded(packet: PackedByteArray) -> void:
	rpc_id(1, "client_message", packet)


func _on_connection_failed() -> void:
	if state not in [STATE_FAILED, STATE_STOPPED, STATE_ENDED]:
		_handle_connection_failure("ENET_CONNECTION_FAILED", true)


func _on_server_disconnected() -> void:
	if state not in [STATE_FAILED, STATE_STOPPED, STATE_ENDED]:
		_handle_connection_failure("SERVER_DISCONNECTED", true)


func _handle_connection_failure(reason: String, recoverable: bool) -> void:
	if state in [STATE_FAILED, STATE_STOPPED, STATE_ENDED]:
		return
	if _attempt_waiter != null or reconnect_loop_active:
		_attempt_active = false
		awaiting_auth = false
		awaiting_snapshot = false
		_close_network_peer()
		if not recoverable:
			_finish_reconnect_failure(reason)
			return
		_resolve_attempt_waiter({"ok": false, "reason": reason, "recoverable": true})
		return
	if recoverable and reconnect_enabled:
		_begin_reconnect(reason)
		return
	_fail(reason)


func _begin_reconnect(reason: String) -> void:
	if state in [STATE_ENDED, STATE_STOPPED, STATE_FAILED] or reconnect_loop_active:
		return
	if not reconnect_enabled or not _ticket_provider.is_valid():
		_fail(reason)
		return
	last_reconnect_reason = reason
	reconnect_loop_active = true
	_session_serial += 1
	var serial := _session_serial
	reconnect_attempts = 0
	_reconnect_started_msec = Time.get_ticks_msec()
	_attempt_active = false
	awaiting_auth = false
	awaiting_snapshot = false
	_close_network_peer()
	_fail_pending_commands("RECONNECTED_UNKNOWN")
	state = STATE_RECONNECTING
	print("WARFIRE_NETWORK_RECONNECT_START reason=%s" % reason)
	_set_state(STATE_RECONNECTING, "联机连接中断，正在重新获取战场票据…")
	_run_reconnect_loop(serial)


func _run_reconnect_loop(serial: int) -> void:
	var last_failure := last_reconnect_reason
	while reconnect_loop_active and serial == _session_serial and state == STATE_RECONNECTING:
		if reconnect_attempts >= max_reconnect_attempts:
			print("WARFIRE_NETWORK_RECONNECT_EXHAUSTED attempts=%d last_failure=%s" % [reconnect_attempts, last_failure])
			_finish_reconnect_failure("NETWORK_RECONNECT_EXHAUSTED")
			return
		if Time.get_ticks_msec() - _reconnect_started_msec > int(reconnect_deadline_seconds * 1000.0):
			_finish_reconnect_failure("NETWORK_RECONNECT_DEADLINE_EXCEEDED")
			return
		var delay := _reconnect_delay_for_attempt(reconnect_attempts)
		if delay > 0.0 and is_inside_tree():
			_set_state(STATE_RECONNECTING, "等待第 %d 次联机重连…" % [reconnect_attempts + 1])
			await get_tree().create_timer(delay).timeout
			if not reconnect_loop_active or serial != _session_serial or state != STATE_RECONNECTING:
				return
		reconnect_attempts += 1
		_set_state(STATE_RECONNECTING, "正在进行第 %d/%d 次联机重连…" % [reconnect_attempts, max_reconnect_attempts])
		var refreshed: Dictionary = await _request_reconnect_ticket(serial)
		if not reconnect_loop_active or serial != _session_serial or state != STATE_RECONNECTING:
			return
		if not bool(refreshed.get("ok", false)):
			last_failure = str(refreshed.get("error", "NETWORK_TICKET_REFRESH_FAILED"))
			if not bool(refreshed.get("recoverable", false)):
				_finish_reconnect_failure(last_failure)
				return
			continue
		var next_ticket := str(refreshed.get("join_ticket", ""))
		if next_ticket.is_empty() or _used_tickets.has(next_ticket):
			_finish_reconnect_failure("NETWORK_TICKET_REUSED")
			return
		var validated := _validate_reconnect_ticket(refreshed)
		if not bool(validated.get("ok", false)):
			_finish_reconnect_failure(str(validated.get("error", "NETWORK_RECONNECT_INVALID")))
			return
		_used_tickets[next_ticket] = true
		join_ticket = next_ticket
		var connected := _begin_connection_attempt(true)
		if not bool(connected.get("ok", false)):
			_resolve_attempt_waiter({
				"ok": false,
				"reason": str(connected.get("error", "ENET_CONNECT_CREATE_FAILED")),
				"recoverable": true,
			})
		var outcome: Dictionary = await _wait_for_reconnect_attempt()
		if serial != _session_serial:
			return
		if bool(outcome.get("ok", false)):
			reconnect_loop_active = false
			print("WARFIRE_NETWORK_RECONNECT_SUCCESS attempts=%d" % reconnect_attempts)
			return
		if not reconnect_loop_active or state != STATE_RECONNECTING:
			return
		last_failure = str(outcome.get("reason", "RECONNECT_ATTEMPT_FAILED"))
		if not bool(outcome.get("recoverable", false)):
			_finish_reconnect_failure(last_failure)
			return
	_fail(last_reconnect_reason if not last_reconnect_reason.is_empty() else "NETWORK_RECONNECT_FAILED")


func _request_reconnect_ticket(serial: int) -> Dictionary:
	if not _ticket_provider.is_valid():
		return {"ok": false, "error": "NETWORK_TICKET_REFRESH_UNAVAILABLE", "recoverable": false}
	var result: Variant = await _ticket_provider.call(room_id)
	if serial != _session_serial or not reconnect_loop_active:
		return {"ok": false, "error": "REQUEST_CANCELLED", "recoverable": false}
	if not result is Dictionary:
		return {"ok": false, "error": "NETWORK_TICKET_REFRESH_INVALID", "recoverable": false}
	var normalized: Dictionary = result
	if not bool(normalized.get("ok", false)):
		var error_code := str(normalized.get("error", "NETWORK_TICKET_REFRESH_FAILED"))
		var recoverable := bool(normalized.get("recoverable", is_recoverable_ticket_error(error_code)))
		return {"ok": false, "error": error_code, "recoverable": recoverable}
	return normalized


func _validate_reconnect_ticket(ticket_data: Dictionary) -> Dictionary:
	if str(ticket_data.get("match_id", "")) != match_id:
		return {"ok": false, "error": "NETWORK_RECONNECT_MATCH_CHANGED"}
	if str(ticket_data.get("server_host", "")) != server_host or int(ticket_data.get("server_port", 0)) != server_port:
		return {"ok": false, "error": "NETWORK_RECONNECT_ENDPOINT_CHANGED"}
	if int(ticket_data.get("protocol_version", 0)) != WarfireGameProtocol.PROTOCOL_VERSION:
		return {"ok": false, "error": "NETWORK_PROTOCOL_MISMATCH"}
	if str(ticket_data.get("content_catalog_hash", "")) != registry.catalog_hash:
		return {"ok": false, "error": "NETWORK_CATALOG_MISMATCH"}
	return {"ok": true, "error": ""}


func _wait_for_reconnect_attempt() -> Dictionary:
	var waiter := _attempt_waiter
	if waiter == null:
		return {"ok": false, "reason": "RECONNECT_WAITER_MISSING", "recoverable": false}
	if waiter.done:
		return waiter.result
	var outcome: Dictionary = await waiter.finished
	return outcome


func _resolve_attempt_waiter(result: Dictionary) -> void:
	if _attempt_waiter != null:
		var waiter := _attempt_waiter
		_attempt_waiter = null
		waiter.complete(result)


func _finish_reconnect_failure(reason: String) -> void:
	_cancel_reconnect_loop()
	_resolve_attempt_waiter({"ok": false, "reason": reason, "recoverable": false})
	_fail(reason)


func _cancel_reconnect_loop() -> void:
	reconnect_loop_active = false
	_session_serial += 1


func _reconnect_delay_for_attempt(attempt_index: int) -> float:
	if reconnect_backoff_seconds.is_empty():
		return 0.0
	var index := mini(attempt_index, reconnect_backoff_seconds.size() - 1)
	return maxf(0.0, float(reconnect_backoff_seconds[index]))


static func is_recoverable_ticket_error(error_code: String) -> bool:
	return error_code in RECOVERABLE_TICKET_ERRORS


func _fail_pending_commands(reason: String) -> void:
	var pending_ids := pending_commands.keys()
	pending_commands.clear()
	for command_id in pending_ids:
		command_result.emit(str(command_id), false, reason)


func _fail(reason: String) -> void:
	if state in [STATE_STOPPED, STATE_ENDED, STATE_FAILED]:
		return
	_cancel_reconnect_loop()
	_attempt_active = false
	awaiting_auth = false
	awaiting_snapshot = false
	state = STATE_FAILED
	_resolve_attempt_waiter({"ok": false, "reason": reason, "recoverable": false})
	_close_network_peer()
	_unbind_multiplayer_signals()
	print("WARFIRE_NETWORK_CLIENT_FAILED reason=%s" % reason)
	_set_state(STATE_FAILED, reason)
	connection_failed.emit(reason)


func _set_state(next_state: String, message: String) -> void:
	state = next_state
	state_changed.emit(state, message)


func shutdown() -> void:
	if state == STATE_STOPPED:
		return
	_cancel_reconnect_loop()
	_attempt_active = false
	awaiting_auth = false
	awaiting_snapshot = false
	state = STATE_STOPPED
	_resolve_attempt_waiter({"ok": false, "reason": "STOPPED", "recoverable": false})
	_close_network_peer()
	_unbind_multiplayer_signals()
	_fail_pending_commands("NETWORK_CLIENT_STOPPED")
	sequence = 1
	local_player_id = 0
	local_team_id = 0
	elapsed_since_auth_request = 0.0
	ping_elapsed = 0.0
	join_ticket = ""
	_initial_join_ticket = ""
	_used_tickets.clear()
	state_changed.emit(STATE_STOPPED, "联机连接已关闭")
