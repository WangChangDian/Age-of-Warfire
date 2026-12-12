extends SceneTree

var checks: int = 0
var failures: Array[String] = []


func _initialize() -> void:
	var registry := WarfireContentRegistry.new()
	var errors := registry.load_pack("res://data/content_packs/core.base/manifest.json")
	_check(errors.is_empty(), "content pack loads")
	var simulation := _new_match(registry)
	var base := _find_main_base(simulation, 1)
	_check(base != null, "debug base exists")
	if base == null:
		_finish()
		return
	var target := simulation._find_free_cell_around(base.cell, 10, 1)
	_check(target != WarfireSimulationRunner.INVALID_CELL, "formation target is walkable")
	var units := _spawn_group(simulation, base.cell, 4)
	_check(units.size() == 4, "formation group spawns four units")
	var reversed_ids: Array[int] = []
	for index in range(units.size() - 1, -1, -1):
		reversed_ids.append(units[index].entity_id)
	var submitted := simulation.submit_command(1, "MOVE", {"unit_ids": reversed_ids, "target_cell": [target.x, target.y]})
	_check(bool(submitted.get("accepted", false)), "formation move command accepted")
	simulation.step(1)
	var first_targets: Dictionary = {}
	var unique_targets: Dictionary = {}
	for unit in units:
		var order: Dictionary = unit.order
		var assigned: Array = order.get("target_cell", [])
		_check(assigned.size() == 2, "formation unit has assigned target")
		if assigned.size() == 2:
			var cell := Vector2i(int(assigned[0]), int(assigned[1]))
			first_targets[unit.entity_id] = cell
			unique_targets[cell] = true
	_check(unique_targets.size() == units.size(), "formation assigns distinct slots")
	_check(_has_event(simulation, "FORMATION_ASSIGNED"), "formation assignment is recorded")

	var replay := _new_match(registry)
	var replay_base := _find_main_base(replay, 1)
	var replay_target := replay._find_free_cell_around(replay_base.cell, 10, 1)
	var replay_units := _spawn_group(replay, replay_base.cell, 4)
	var replay_ids: Array[int] = []
	for unit in replay_units:
		replay_ids.append(unit.entity_id)
	replay.submit_command(1, "MOVE", {"unit_ids": replay_ids, "target_cell": [replay_target.x, replay_target.y]})
	replay.step(1)
	var replay_targets: Dictionary = {}
	for unit in replay_units:
		var order: Dictionary = unit.order
		var assigned: Array = order.get("target_cell", [])
		if assigned.size() == 2:
			replay_targets[unit.entity_id] = Vector2i(int(assigned[0]), int(assigned[1]))
	_check(first_targets == replay_targets, "formation slots are deterministic by stable entity id")

	var single := _new_match(registry)
	var single_base := _find_main_base(single, 1)
	var single_target := single._find_free_cell_around(single_base.cell, 8, 1)
	var single_units := _spawn_group(single, single_base.cell, 1)
	single.submit_command(1, "MOVE", {"unit_ids": [single_units[0].entity_id], "target_cell": [single_target.x, single_target.y]})
	single.step(1)
	var single_order: Dictionary = single_units[0].order
	var single_assigned: Array = single_order.get("target_cell", [])
	_check(single_assigned == [single_target.x, single_target.y], "single unit keeps exact requested target")
	_finish()


func _new_match(registry: WarfireContentRegistry) -> WarfireSimulationRunner:
	var simulation := WarfireSimulationRunner.new()
	var specs := [
		{"player_id": 1, "team_id": 1, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team1.slot1", "team_slot": 1},
		{"player_id": 2, "team_id": 2, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team2.slot1", "team_slot": 1},
	]
	var errors := simulation.start_match(registry, "map.warfire_crossroads", specs, 20261213)
	_check(errors.is_empty(), "formation match starts")
	return simulation


func _spawn_group(simulation: WarfireSimulationRunner, base_cell: Vector2i, count: int) -> Array[WarfireEntityState]:
	var units: Array[WarfireEntityState] = []
	for index in range(count):
		var cell := simulation._find_free_cell_around(base_cell, 4 + index, 1)
		if cell == WarfireSimulationRunner.INVALID_CELL:
			continue
		var entity_id := simulation.spawn_unit(1, "unit.core.swordsman", cell)
		var unit := simulation.world.get_entity(entity_id)
		if unit != null:
			units.append(unit)
	return units


func _find_main_base(simulation: WarfireSimulationRunner, player_id: int) -> WarfireEntityState:
	for entity_id in simulation.world.entity_ids_sorted(WarfireEntityState.Kind.BUILDING):
		var entity := simulation.world.get_entity(entity_id)
		if entity.owner_id == player_id and entity.has_tag("tag.main_base"):
			return entity
	return null


func _has_event(simulation: WarfireSimulationRunner, event_type: String) -> bool:
	for event in simulation.world.event_log:
		if str(event.get("type", "")) == event_type:
			return true
	return false


func _check(condition: bool, message: String) -> void:
	checks += 1
	if not condition:
		failures.append(message)


func _finish() -> void:
	if failures.is_empty():
		print("FORMATION TESTS PASSED: %d checks" % checks)
		quit(0)
	else:
		print("FORMATION TESTS FAILED: %d/%d checks failed" % [failures.size(), checks])
		for failure in failures:
			print(" - ", failure)
		quit(1)
