extends SceneTree

var checks: int = 0
var failures: Array[String] = []


func _initialize() -> void:
	var registry := WarfireContentRegistry.new()
	var errors := registry.load_pack("res://data/content_packs/core.base/manifest.json")
	_check(errors.is_empty(), "content pack loads")
	var runner := WarfireSimulationRunner.new()
	var specs := [
		{"player_id": 1, "team_id": 1, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team1.slot1", "team_slot": 1},
		{"player_id": 2, "team_id": 2, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team2.slot1", "team_slot": 1},
	]
	errors = runner.start_match(registry, "map.warfire_crossroads", specs, 20261215)
	_check(errors.is_empty(), "match starts")
	if runner.world == null:
		_finish()
		return

	var base_one := _find_base(runner, 1)
	var base_two := _find_base(runner, 2)
	_check(base_one != null and base_two != null, "both bases exist")
	if base_one == null or base_two == null:
		_finish()
		return

	var start := _find_open_cell(runner, Vector2i(20, 20))
	var goal := _find_open_cell(runner, Vector2i(24, 24))
	_check(start != WarfireSimulationRunner.INVALID_CELL, "direct path start is open")
	_check(goal != WarfireSimulationRunner.INVALID_CELL, "direct path goal is open")
	if start == WarfireSimulationRunner.INVALID_CELL or goal == WarfireSimulationRunner.INVALID_CELL:
		_finish()
		return

	var direct_path := runner.path_service.find_path(runner.world, start, goal)
	_check(not direct_path.is_empty(), "direct path exists")
	_check(direct_path[direct_path.size() - 1] == goal, "direct path reaches goal")

	runner.world.mark_navigation_dirty()
	runner.path_service.reset_statistics()
	runner.path_service.begin_tick(1, 4)
	var first_cached := runner.path_service.find_path(runner.world, start, goal)
	var second_cached := runner.path_service.find_path(runner.world, start, goal)
	runner.path_service.end_tick()
	var cache_stats := runner.path_service.get_statistics()
	_check(first_cached == second_cached, "cached path is stable")
	_check(int(cache_stats.get("total_searches", 0)) == 1, "second identical query is cached")
	_check(int(cache_stats.get("cache_hits", 0)) >= 1, "cache hit is counted")

	runner.path_service.reset_statistics()
	runner.path_service.begin_tick(2, 4)
	var adjacent_path := runner.path_service.find_path_to_adjacent(runner.world, start, goal)
	runner.path_service.end_tick()
	_check(not adjacent_path.is_empty(), "adjacent path exists")
	_check(_distance(adjacent_path[adjacent_path.size() - 1], goal) == 1, "adjacent path ends beside target")
	_check(int(runner.path_service.get_statistics().get("total_searches", 0)) == 1, "adjacent query uses one A-star")

	runner.path_service.reset_statistics()
	runner.path_service.begin_tick(3, 4)
	var building_path := runner._path_to_building(start, base_two)
	runner.path_service.end_tick()
	_check(not building_path.is_empty(), "building path exists")
	_check(_is_adjacent_to_footprint(runner, building_path[building_path.size() - 1], base_two), "building path ends at footprint edge")
	_check(int(runner.path_service.get_statistics().get("total_searches", 0)) == 1, "building query uses one multi-target A-star")

	var adjacent_goals := _adjacent_open_cells(runner, base_two)
	_check(adjacent_goals.size() >= 2, "building has multiple open adjacent cells")
	if adjacent_goals.size() >= 2:
		var crowded_goal: Vector2i = adjacent_goals[0]
		for _index in range(4):
			runner.spawn_unit(1, "unit.core.villager", crowded_goal)
		var builder_id := runner.spawn_unit(1, "unit.core.villager", start)
		var builder := runner.world.get_entity(builder_id)
		runner.path_service.reset_statistics()
		runner.path_service.begin_tick(31, 4)
		var crowded_path := runner._path_to_building(start, base_two, builder)
		runner.path_service.end_tick()
		_check(not crowded_path.is_empty(), "crowded building approach still has a path")
		_check(crowded_path[crowded_path.size() - 1] != crowded_goal, "building approach avoids a crowded adjacent cell")
		_check(_is_adjacent_to_footprint(runner, crowded_path[crowded_path.size() - 1], base_two), "crowded approach still ends at footprint edge")

	runner.path_service.reset_statistics()
	runner.path_service.begin_tick(4, 4)
	var searches_before_revision := int(runner.path_service.get_statistics().get("total_searches", 0))
	runner.path_service.find_path(runner.world, start, goal)
	runner.world.mark_navigation_dirty()
	runner.path_service.find_path(runner.world, start, goal)
	runner.path_service.end_tick()
	_check(int(runner.path_service.get_statistics().get("total_searches", 0)) == searches_before_revision + 1, "navigation revision invalidates cache")

	runner.path_service.reset_statistics()
	runner.path_service.begin_tick(5, 2)
	var open_goals := _find_unique_open_goals(runner, start, 3)
	_check(open_goals.size() >= 3, "three unique path goals exist")
	if open_goals.size() >= 3:
		runner.path_service.find_path(runner.world, start, open_goals[0])
		runner.path_service.find_path(runner.world, start, open_goals[1])
		var deferred := runner.path_service.find_path(runner.world, start, open_goals[2])
		runner.path_service.end_tick()
		var budget_stats := runner.path_service.get_statistics()
		_check(deferred.is_empty(), "budget-deferred path is empty")
		_check(runner.path_service.last_query_status == WarfirePathService.STATUS_DEFERRED, "budget reports deferred status")
		_check(int(budget_stats.get("total_searches", 0)) == 2, "per-tick budget caps actual A-star searches")
		_check(int(budget_stats.get("deferred", 0)) == 1, "deferred query is counted")

	var grand_runner := WarfireSimulationRunner.new()
	errors = grand_runner.start_match(registry, "map.warfire_grand_frontier", specs, 20261217)
	_check(errors.is_empty(), "grand frontier starts")
	if errors.is_empty():
		var grand_start := _find_open_cell(grand_runner, Vector2i(2, 2))
		var grand_goal := _find_open_cell(grand_runner, Vector2i(62, 62))
		_check(grand_start != WarfireSimulationRunner.INVALID_CELL, "64x64 long path start is open")
		_check(grand_goal != WarfireSimulationRunner.INVALID_CELL, "64x64 long path goal is open")
		if grand_start != WarfireSimulationRunner.INVALID_CELL and grand_goal != WarfireSimulationRunner.INVALID_CELL:
			grand_runner.path_service.reset_statistics()
			grand_runner.path_service.begin_tick(1)
			var grand_path := grand_runner.path_service.find_path(grand_runner.world, grand_start, grand_goal)
			grand_runner.path_service.end_tick()
			var grand_stats := grand_runner.path_service.get_statistics()
			_check(not grand_path.is_empty(), "64x64 long path completes under default budget")
			_check(grand_path[grand_path.size() - 1] == grand_goal, "64x64 long path reaches goal")
			_check(int(grand_stats.get("deferred", 0)) == 0, "64x64 long path is not deferred")
			_check(int(grand_stats.get("total_goal_searches", 0)) >= 1, "64x64 long path counts AStarGrid2D searches")

	var move_runner := WarfireSimulationRunner.new()
	errors = move_runner.start_match(registry, "map.warfire_crossroads", specs, 20261216)
	_check(errors.is_empty(), "budget retry match starts")
	if errors.is_empty():
		var move_origin := _find_open_cell(move_runner, Vector2i(20, 20))
		var move_goal := _find_open_cell(move_runner, Vector2i(27, 20))
		var move_ids: Array[int] = []
		for _index in range(6):
			move_ids.append(move_runner.spawn_unit(1, "unit.core.villager", move_origin))
		var move_result := move_runner.submit_command(1, "MOVE", {"unit_ids": move_ids, "target_cell": [move_goal.x, move_goal.y]})
		_check(bool(move_result.get("accepted", false)), "six-unit move is accepted")
		move_runner.step(1)
		move_runner.step(1)
		var units_with_path := 0
		for unit_id in move_ids:
			var unit := move_runner.world.get_entity(unit_id)
			if unit != null and (not unit.path.is_empty() or unit.cell == move_goal):
				units_with_path += 1
		_check(units_with_path == move_ids.size(), "budget-deferred unit paths retry on later ticks")
	_finish()


func _find_base(runner: WarfireSimulationRunner, player_id: int) -> WarfireEntityState:
	for entity_id in runner.world.entity_ids_sorted(WarfireEntityState.Kind.BUILDING):
		var entity := runner.world.get_entity(entity_id)
		if entity.owner_id == player_id and entity.has_tag("tag.main_base"):
			return entity
	return null


func _find_open_cell(runner: WarfireSimulationRunner, preferred: Vector2i) -> Vector2i:
	for radius in range(0, 12):
		for y in range(preferred.y - radius, preferred.y + radius + 1):
			for x in range(preferred.x - radius, preferred.x + radius + 1):
				var cell := Vector2i(x, y)
				if absi(x - preferred.x) != radius and absi(y - preferred.y) != radius:
					continue
				if runner.map_state.is_static_walkable(cell) and not _has_world_blocker(runner, cell):
					return cell
	return WarfireSimulationRunner.INVALID_CELL


func _find_unique_open_goals(runner: WarfireSimulationRunner, start: Vector2i, count: int) -> Array[Vector2i]:
	var goals: Array[Vector2i] = []
	var offset := 3
	while goals.size() < count and offset < runner.map_state.size_cells.x:
		var cell := _find_open_cell(runner, start + Vector2i(offset, 0))
		if cell != WarfireSimulationRunner.INVALID_CELL and cell != start and not goals.has(cell):
			goals.append(cell)
		offset += 3
	return goals


func _has_world_blocker(runner: WarfireSimulationRunner, cell: Vector2i) -> bool:
	for entity_id in runner.world.entity_ids_sorted():
		var entity := runner.world.get_entity(entity_id)
		if entity == null:
			continue
		if entity.kind == WarfireEntityState.Kind.RESOURCE and entity.resource_amount > 0 and entity.cell == cell:
			return true
		if entity.kind == WarfireEntityState.Kind.BUILDING:
			var definition: Dictionary = runner.registry.buildings.get(entity.definition_id, {})
			var footprint: Array = definition.get("footprint_cells", [1, 1])
			for footprint_cell in runner.map_state.footprint_cells(entity.cell, Vector2i(int(footprint[0]), int(footprint[1]))):
				if footprint_cell == cell:
					return true
	return false


func _adjacent_open_cells(runner: WarfireSimulationRunner, building: WarfireEntityState) -> Array[Vector2i]:
	var result: Array[Vector2i] = []
	var seen: Dictionary = {}
	var definition: Dictionary = runner.registry.buildings.get(building.definition_id, {})
	var footprint: Array = definition.get("footprint_cells", [1, 1])
	for footprint_cell in runner.map_state.footprint_cells(building.cell, Vector2i(int(footprint[0]), int(footprint[1]))):
		for offset in [Vector2i(1, 0), Vector2i(-1, 0), Vector2i(0, 1), Vector2i(0, -1)]:
			var candidate: Vector2i = footprint_cell + offset
			if seen.has(candidate) or not runner.map_state.is_static_walkable(candidate) or _has_world_blocker(runner, candidate):
				continue
			seen[candidate] = true
			result.append(candidate)
	result.sort_custom(func(a: Vector2i, b: Vector2i) -> bool:
		if a.y != b.y:
			return a.y < b.y
		return a.x < b.x
	)
	return result


func _is_adjacent_to_footprint(runner: WarfireSimulationRunner, cell: Vector2i, building: WarfireEntityState) -> bool:
	var definition: Dictionary = runner.registry.buildings.get(building.definition_id, {})
	var footprint: Array = definition.get("footprint_cells", [1, 1])
	for footprint_cell in runner.map_state.footprint_cells(building.cell, Vector2i(int(footprint[0]), int(footprint[1]))):
		if _distance(cell, footprint_cell) == 1:
			return true
	return false


func _distance(a: Vector2i, b: Vector2i) -> int:
	return absi(a.x - b.x) + absi(a.y - b.y)


func _check(condition: bool, message: String) -> void:
	checks += 1
	if not condition:
		failures.append(message)


func _finish() -> void:
	if failures.is_empty():
		print("PATHFINDING TESTS PASSED: %d checks" % checks)
		quit(0)
	else:
		print("PATHFINDING TESTS FAILED: %d/%d checks failed" % [failures.size(), checks])
		for failure in failures:
			print(" - ", failure)
		quit(1)
