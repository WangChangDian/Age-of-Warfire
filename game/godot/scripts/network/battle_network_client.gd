class_name WarfireBattleNetworkClient
extends Node

signal state_changed(state: String, message: String)
signal authenticated(player_id: int, team_id: int)
signal snapshot_applied(world: WarfireWorldState)
signal command_result(command_id: String, accepted: bool, reason: String)
signal game_event(event: Dictionary)
signal match_ended(winner_team_id: int, reason: String)
signal connection_failed(reason: String)

const PING_INTERVAL_SECONDS := 2.0
const AUTH_TIMEOUT_SECONDS := 10.0

var registry: WarfireContentRegistry
var network_peer: ENetMultiplayerPeer
var match_id: String = ""
var expected_map_id: String = ""
var server_host: String = ""
var server_port: int = 0
var join_ticket: String = ""
var sequence: int = 1
var state: String = "IDLE"
var local_player_id: int = 0
var local_team_id: int = 0
var elapsed_since_auth_request: float = 0.0
var ping_elapsed: float = 0.0
var pending_commands: Dictionary = {}


func configure(config: Dictionary, content_registry: WarfireContentRegistry) -> Dictionary:
	match_id = str(config.get("match_id", ""))
	expected_map_id = str(config.get("map_id", "map.warfire_crossroads"))
	server_host = str(config.get("server_host", ""))
	server_port = int(config.get("server_port", 0))
	join_ticket = str(config.get("join_ticket", ""))
	registry = content_registry
	if match_id.is_empty() or server_host.is_empty() or join_ticket.is_empty() or registry == null:
		return {"ok": false, "error": "NETWORK_CONFIG_INVALID"}
	if server_port < 1 or server_port > 65535:
		return {"ok": false, "error": "NETWORK_PORT_INVALID"}
	return {"ok": true, "error": ""}


func start() -> Dictionary:
	if state != "IDLE":
		return {"ok": false, "error": "NETWORK_CLIENT_ALREADY_STARTED"}
	network_peer = ENetMultiplayerPeer.new()
	var error := network_peer.create_client(server_host, server_port, 4)
	if error != OK:
		_fail("ENET_CONNECT_CREATE_FAILED")
		return {"ok": false, "error": "ENET_CONNECT_CREATE_FAILED"}
	multiplayer.multiplayer_peer = network_peer
	multiplayer.connected_to_server.connect(_on_connected_to_server)
	multiplayer.connection_failed.connect(_on_connection_failed)
	multiplayer.server_disconnected.connect(_on_server_disconnected)
	_set_state("CONNECTING", "正在连接战场服务器…")
	return {"ok": true, "error": ""}


func _process(delta: float) -> void:
	if state in ["IDLE", "FAILED", "DISCONNECTED", "ENDED"]:
		return
	if state in ["CONNECTING", "AUTHENTICATING"]:
		elapsed_since_auth_request += delta
		if elapsed_since_auth_request > AUTH_TIMEOUT_SECONDS:
			_fail("NETWORK_AUTH_TIMEOUT")
			return
	if state == "LIVE":
		ping_elapsed += delta
		if ping_elapsed >= PING_INTERVAL_SECONDS:
			ping_elapsed = 0.0
			_send(WarfireGameProtocol.PING, {"client_time_ms": Time.get_ticks_msec()})


func _on_connected_to_server() -> void:
	_set_state("AUTHENTICATING", "正在验证联机票据…")
	_send(WarfireGameProtocol.HELLO, {
		"join_ticket": join_ticket,
		"content_catalog_hash": registry.catalog_hash,
	})


func send_match_ready() -> void:
	if state == "LIVE" or state == "AUTHENTICATED":
		_send(WarfireGameProtocol.MATCH_READY, {})


func send_command(command_type: String, args: Dictionary) -> Dictionary:
	if state != "LIVE":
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
	var message: Dictionary = decoded.get("message", {})
	match str(message.get("message_type", "")):
		WarfireGameProtocol.AUTH_RESULT:
			_handle_auth(message.get("payload", {}))
		WarfireGameProtocol.RESYNC_RESPONSE, WarfireGameProtocol.FULL_SNAPSHOT:
			_handle_snapshot(message.get("payload", {}))
		WarfireGameProtocol.COMMAND_ACK, WarfireGameProtocol.COMMAND_REJECTED:
			_handle_command_result(message.get("payload", {}))
		WarfireGameProtocol.GAME_EVENT:
			var event: Variant = message.get("payload", {})
			if event is Dictionary:
				game_event.emit(event)
		WarfireGameProtocol.MATCH_END:
			state = "ENDED"
			var end_payload: Dictionary = message.get("payload", {})
			var winner_team_id := int(end_payload.get("winner_team_id", -1))
			_set_state("ENDED", "对局结束")
			match_ended.emit(winner_team_id, str(end_payload.get("reason", "")))
		WarfireGameProtocol.SERVER_ERROR:
			var code := str(message.get("payload", {}).get("code", "SERVER_ERROR"))
			_set_state(state, "服务器错误：" + code)
			connection_failed.emit(code)


func _handle_auth(payload: Dictionary) -> void:
	if not bool(payload.get("accepted", false)):
		_fail("JOIN_REJECTED_%s" % payload.get("reason", "UNKNOWN"))
		return
	local_player_id = int(payload.get("player_id", 0))
	local_team_id = int(payload.get("team_id", 0))
	if local_player_id <= 0 or local_team_id < 1 or local_team_id > 2:
		_fail("AUTH_IDENTITY_INVALID")
		return
	state = "AUTHENTICATED"
	elapsed_since_auth_request = 0.0
	_set_state("AUTHENTICATED", "身份验证完成，等待战场快照…")
	authenticated.emit(local_player_id, local_team_id)


func _handle_snapshot(payload: Dictionary) -> void:
	var snapshot_value: Variant = payload.get("view", {})
	if not snapshot_value is Dictionary:
		_fail("SNAPSHOT_VIEW_INVALID")
		return
	var snapshot: Dictionary = snapshot_value
	var result := WarfireRemoteSnapshotApplier.from_snapshot(snapshot, registry.catalog_hash, expected_map_id)
	if not bool(result.get("ok", false)):
		_fail("SNAPSHOT_REJECTED_%s" % result.get("error", "UNKNOWN"))
		return
	var world: WarfireWorldState = result.get("world") as WarfireWorldState
	if world.map_id != expected_map_id:
		_fail("SNAPSHOT_MAP_CHANGED")
		return
	if state != "LIVE":
		state = "LIVE"
		_set_state("LIVE", "已连接权威战场")
	snapshot_applied.emit(world)


func _handle_command_result(payload: Dictionary) -> void:
	var command_id := str(payload.get("command_id", ""))
	if command_id.is_empty() or not pending_commands.has(command_id):
		return
	pending_commands.erase(command_id)
	var accepted := bool(payload.get("accepted", false))
	command_result.emit(command_id, accepted, str(payload.get("reason", "")))


func _send(message_type: String, payload: Dictionary) -> Dictionary:
	var message := WarfireGameProtocol.make_message(message_type, sequence, payload, match_id)
	sequence += 1
	var encoded := WarfireGameProtocol.encode(message)
	if not bool(encoded.get("ok", false)):
		return {"ok": false, "error": encoded.get("error", "MESSAGE_ENCODE_FAILED")}
	rpc_id(1, "client_message", encoded.get("bytes", PackedByteArray()))
	return {"ok": true, "error": ""}


func _on_connection_failed() -> void:
	_fail("ENET_CONNECTION_FAILED")


func _on_server_disconnected() -> void:
	if state not in ["FAILED", "ENDED"]:
		_fail("SERVER_DISCONNECTED")


func _fail(reason: String) -> void:
	print("WARFIRE_NETWORK_CLIENT_FAILED reason=%s" % reason)
	state = "FAILED"
	_set_state("FAILED", reason)
	connection_failed.emit(reason)
	if network_peer != null:
		network_peer.close()


func _set_state(next_state: String, message: String) -> void:
	state = next_state
	state_changed.emit(state, message)


func shutdown() -> void:
	if network_peer != null:
		network_peer.close()
		network_peer = null
	multiplayer.multiplayer_peer = null
