extends SceneTree

var checks: int = 0
var failures: Array[String] = []


func _initialize() -> void:
	call_deferred("_run")


func _run() -> void:
	var registry := WarfireContentRegistry.new()
	var errors := registry.load_pack("res://data/content_packs/core.base/manifest.json")
	_check(errors.is_empty(), "content pack loads for disconnect policy test")
	var server := WarfireHeadlessGameServer.new()
	server.simulation = WarfireSimulationRunner.new()
	var specs := [
		{"player_id": 1, "team_id": 1, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team1.slot1", "team_slot": 1},
		{"player_id": 2, "team_id": 2, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team2.slot1", "team_slot": 1},
	]
	errors = server.simulation.start_match(registry, "map.warfire_crossroads", specs, 20261217)
	_check(errors.is_empty(), "simulation starts for disconnect policy test")
	_check(WarfireHeadlessGameServer.RECONNECT_GRACE_TICKS == 1800, "ADR-0014 Option C keeps the 1800 Tick reconnect window")
	_check(WarfireWorldState.TICK_RATE == 20, "20 Tick/s keeps 1800 Ticks equal to 90 simulated seconds")
	var base_tick := server.simulation.world.tick
	server.disconnected_at_tick[1] = base_tick
	server.simulation.world.tick = base_tick + 1800
	_check(server._within_reconnect_window(1), "reconnect is accepted at the inclusive 1800 Tick boundary")
	server.simulation.world.tick = base_tick + 1801
	_check(not server._within_reconnect_window(1), "reconnect is rejected after 1800 Ticks")
	server.simulation.world.tick = base_tick
	server.player_to_peer[1] = 77
	_check(not server._within_reconnect_window(1), "an already-connected player does not qualify as disconnected")
	server.player_to_peer.erase(1)
	server.disconnected_at_tick.erase(1)
	_check(not server._within_reconnect_window(1), "unknown disconnect state is rejected closed")

	server.simulation.world.tick = base_tick
	var before_ids := server.simulation.world.entity_ids_sorted()
	var before_owned := _owned_entity_ids(server.simulation.world, 1)
	server.peer_to_player[42] = 1
	server.player_to_peer[1] = 42
	server._on_peer_disconnected(42)
	_check(not server.peer_to_player.has(42) and not server.player_to_peer.has(1), "disconnect clears peer bindings")
	_check(int(server.disconnected_at_tick.get(1, -1)) == base_tick, "disconnect records the simulation Tick")
	_check(server.simulation.world.entity_ids_sorted() == before_ids, "disconnect retains every canonical world entity")
	_check(_owned_entity_ids(server.simulation.world, 1) == before_owned, "disconnect retains the player's units, buildings and main base")
	_check(str(server.simulation.world.match_phase) == "RUNNING", "disconnect does not end the match or mark a player defeated")
	server.simulation.world.tick = base_tick + 1801
	_check(not server._within_reconnect_window(1), "expired reconnect state remains rejected after window")
	_check(server.simulation.world.entity_ids_sorted() == before_ids, "seat and canonical entities remain retained to match end after expiry")
	server.free()
	if failures.is_empty():
		print("DISCONNECT POLICY TESTS PASSED: %d checks" % checks)
		quit(0)
	else:
		print("DISCONNECT POLICY TESTS FAILED: %d/%d checks failed" % [failures.size(), checks])
		for failure in failures:
			print(" - ", failure)
		quit(1)


func _owned_entity_ids(world: WarfireWorldState, player_id: int) -> Array[int]:
	var result: Array[int] = []
	for entity_id in world.entity_ids_sorted():
		var entity := world.get_entity(entity_id)
		if entity != null and entity.owner_id == player_id:
			result.append(entity_id)
	return result


func _check(condition: bool, message: String) -> void:
	checks += 1
	if not condition:
		failures.append(message)
