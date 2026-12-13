extends SceneTree

class RoutingServer extends WarfireHeadlessGameServer:
	var sent_events: Array[Dictionary] = []

	func _send_to_peer(peer_id: int, message_type: String, payload: Dictionary) -> void:
		sent_events.append({
			"peer_id": peer_id,
			"message_type": message_type,
			"payload": payload.duplicate(true),
		})


var failures: Array[String] = []
var checks: int = 0


func _initialize() -> void:
	_run()


func _run() -> void:
	var server := RoutingServer.new()
	server.simulation = WarfireSimulationRunner.new()
	server.simulation.world = WarfireWorldState.new()
	server.simulation.replay_recorder = WarfireReplayRecorder.new()
	server.player_to_peer = {1: 200}
	server.pending_client_commands = {
		11: {"player_id": 1, "command_id": "cmd-reconnected"},
	}
	server.simulation.world.event_log = [{
		"type": "COMMAND_REJECTED",
		"player_id": 1,
		"command_type": "BUILD",
		"reason": "BUILDING_CELL_OCCUPIED",
		"sequence": 11,
	}]
	server.simulation.world.command_log = [{"sequence": 11}]
	server.spectator_peers = {900: "spectator-one", 901: "spectator-two"}
	server._forward_command_results()
	_check(server.sent_events.size() == 1, "one private command rejection event is sent")
	if server.sent_events.size() == 1:
		var sent: Dictionary = server.sent_events[0]
		_check(int(sent.get("peer_id", 0)) == 200, "event uses the player's current reconnect peer")
		_check(str(sent.get("message_type", "")) == WarfireGameProtocol.GAME_EVENT, "event uses GAME_EVENT message type")
		var payload: Dictionary = sent.get("payload", {})
		_check(str(payload.get("command_id", "")) == "cmd-reconnected", "event preserves client command id across reconnect")
		_check(str(payload.get("reason", "")) == "BUILDING_CELL_OCCUPIED", "event preserves application rejection reason")
		_check(not server.spectator_peers.has(int(sent.get("peer_id", 0))), "player event peer is not a spectator")
	_check(server.pending_client_commands.is_empty(), "processed command mapping is cleared")
	server.queue_free()
	_finish()


func _check(condition: bool, message: String) -> void:
	checks += 1
	if not condition:
		failures.append(message)


func _finish() -> void:
	if failures.is_empty():
		print("COMMAND EVENT ROUTING TESTS PASSED: %d checks" % checks)
		quit(0)
	else:
		print("COMMAND EVENT ROUTING TESTS FAILED: %d/%d checks failed" % [failures.size(), checks])
		for failure in failures:
			print(" - ", failure)
		quit(1)
