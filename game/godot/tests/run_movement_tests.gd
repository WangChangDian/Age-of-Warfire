extends SceneTree

var checks: int = 0
var failures: Array[String] = []


func _initialize() -> void:
	var registry := WarfireContentRegistry.new()
	var errors := registry.load_pack("res://data/content_packs/core.base/manifest.json")
	_check(errors.is_empty(), "content pack loads")
	var simulation := WarfireSimulationRunner.new()
	var specs := [
		{"player_id": 1, "team_id": 1, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team1.slot1", "team_slot": 1},
		{"player_id": 2, "team_id": 2, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team2.slot1", "team_slot": 1},
	]
	errors = simulation.start_match(registry, "map.warfire_crossroads", specs, 20261213)
	_check(errors.is_empty(), "movement match starts")
	var base := _find_main_base(simulation, 1)
	var cells := _find_open_pair(simulation, base.cell)
	_check(cells.size() == 2, "open movement pair exists")
	if cells.size() != 2:
		_finish()
		return
	var origin: Vector2i = cells[0]
	var target: Vector2i = cells[1]
	var units: Array[WarfireEntityState] = []
	for index in range(5):
		var unit_id := simulation.spawn_unit(1, "unit.core.villager", origin)
		var unit := simulation.world.get_entity(unit_id)
		if unit != null:
			unit.path = [target]
			unit.path_index = 0
			unit.move_progress_q = 0
			unit.order = {"type": "MOVE", "target_cell": [target.x, target.y]}
			units.append(unit)
	_check(units.size() == 5, "five shared-cell units spawn")
	simulation.step(8)
	var counts := simulation._unit_occupancy_counts()
	_check(int(counts.get(target, 0)) <= 4, "shared cell respects capacity four")
	_check(int(counts.get(target, 0)) == 4, "four units enter the shared cell")
	_check(int(counts.get(origin, 0)) <= 1, "full cell does not accumulate a fifth unit")
	_check(_has_event(simulation, "UNIT_LOCAL_AVOIDANCE"), "blocked unit records local avoidance")
	var overlapping := false
	for cell in counts:
		if int(counts[cell]) > 4:
			overlapping = true
	_check(not overlapping, "no cell exceeds movement capacity")
	var total_units := 0
	for cell in counts:
		total_units += int(counts[cell])
	_check(total_units >= 11, "movement does not remove existing units")
	_finish()


func _find_main_base(simulation: WarfireSimulationRunner, player_id: int) -> WarfireEntityState:
	for entity_id in simulation.world.entity_ids_sorted(WarfireEntityState.Kind.BUILDING):
		var entity := simulation.world.get_entity(entity_id)
		if entity.owner_id == player_id and entity.has_tag("tag.main_base"):
			return entity
	return null


func _find_open_pair(simulation: WarfireSimulationRunner, anchor: Vector2i) -> Array[Vector2i]:
	var result: Array[Vector2i] = []
	for radius in range(4, 14):
		for dy in range(-radius, radius + 1):
			for dx in range(-radius, radius + 1):
				if absi(dx) != radius and absi(dy) != radius:
					continue
				var origin := anchor + Vector2i(dx, dy)
				var target := origin + Vector2i(1, 0)
				if simulation.map_state.is_static_walkable(origin) \
					and simulation.map_state.is_static_walkable(target) \
					and _cell_has_no_blocker(simulation, origin) \
					and _cell_has_no_blocker(simulation, target):
					result.append(origin)
					result.append(target)
					return result
	return result


func _cell_has_no_blocker(simulation: WarfireSimulationRunner, cell: Vector2i) -> bool:
	for entity_id in simulation.world.entity_ids_sorted():
		var entity := simulation.world.get_entity(entity_id)
		if entity == null or entity.kind == WarfireEntityState.Kind.UNIT:
			continue
		if entity.cell == cell:
			return false
	return true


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
		print("MOVEMENT TESTS PASSED: %d checks" % checks)
		quit(0)
	else:
		print("MOVEMENT TESTS FAILED: %d/%d checks failed" % [failures.size(), checks])
		for failure in failures:
			print(" - ", failure)
		quit(1)
