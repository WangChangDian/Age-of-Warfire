extends SceneTree

var failures: Array[String] = []
var checks: int = 0


func _initialize() -> void:
	var registry := WarfireContentRegistry.new()
	var errors := registry.load_pack("res://data/content_packs/core.base/manifest.json")
	_check(errors.is_empty(), "content pack loads")
	if not errors.is_empty():
		_finish()
		return

	var runner := _new_runner(registry, "map.warfire_crossroads")
	_check(runner != null, "crossroads match starts")
	if runner != null:
		_test_auto_acquire(runner)
		_test_attack_order_long_range(runner)
		_test_attack_move_acquire(runner)

	var grand := _new_runner(registry, "map.warfire_grand_frontier")
	_check(grand != null, "grand frontier match starts")
	if grand != null:
		_test_grand_frontier_attack(grand)
	_finish()


func _new_runner(registry: WarfireContentRegistry, map_id: String) -> WarfireSimulationRunner:
	var runner := WarfireSimulationRunner.new()
	var specs := [
		{"player_id": 1, "team_id": 1, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team1.slot1", "team_slot": 1},
		{"player_id": 2, "team_id": 2, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team2.slot1", "team_slot": 1},
	]
	var errors := runner.start_match(registry, map_id, specs, 20261221)
	_check(errors.is_empty(), "start_match %s: %s" % [map_id, errors])
	return runner if errors.is_empty() else null


func _test_auto_acquire(runner: WarfireSimulationRunner) -> void:
	var first_cell := _find_open_cell(runner, Vector2i(20, 20))
	var second_cell := _find_open_cell(runner, first_cell + Vector2i(4, 0))
	var attacker_id := runner.spawn_unit(1, "unit.core.swordsman", first_cell)
	var target_id := runner.spawn_unit(2, "unit.core.swordsman", second_cell)
	runner.refresh_visibility()
	var target := runner.world.get_entity(target_id)
	var target_hp := target.hp
	runner.step(160)
	_check(_damage_between(runner, attacker_id, target_id), "idle unit auto-acquires and damages nearby enemy")
	_check(target.hp < target_hp or runner.world.get_entity(target_id) == null, "auto-acquire target actually loses HP")


func _test_attack_order_long_range(runner: WarfireSimulationRunner) -> void:
	var attacker_cell := _find_open_cell(runner, Vector2i(10, 10))
	var target_cell := _find_open_cell(runner, attacker_cell + Vector2i(14, 0))
	var attacker_id := runner.spawn_unit(1, "unit.core.swordsman", attacker_cell)
	var target_id := runner.spawn_unit(2, "unit.core.swordsman", target_cell)
	# A distant ATTACK is legal only when a teammate has current vision of the target.
	runner.spawn_unit(1, "unit.core.villager", _find_open_cell(runner, target_cell + Vector2i(2, 0)))
	runner.refresh_visibility()
	var target := runner.world.get_entity(target_id)
	var target_hp := target.hp
	var result := runner.submit_command(1, "ATTACK", {
		"unit_ids": [attacker_id],
		"target_entity_id": target_id,
	})
	_check(bool(result.get("accepted", false)), "long-range ATTACK is accepted")
	runner.step(1)
	var attacker := runner.world.get_entity(attacker_id)
	_check(attacker != null and not attacker.path.is_empty(), "long-range ATTACK assigns a path")
	runner.step(240)
	_check(attacker != null and attacker.cell != attacker_cell, "long-range ATTACK unit moves toward target")
	_check(_damage_between(runner, attacker_id, target_id) or target.hp < target_hp, "long-range ATTACK reaches and damages target")


func _test_attack_move_acquire(runner: WarfireSimulationRunner) -> void:
	var attacker_cell := _find_open_cell(runner, Vector2i(30, 20))
	var target_cell := _find_open_cell(runner, attacker_cell + Vector2i(6, 0))
	var attacker_id := runner.spawn_unit(1, "unit.core.swordsman", attacker_cell)
	var target_id := runner.spawn_unit(2, "unit.core.swordsman", target_cell)
	runner.refresh_visibility()
	var result := runner.submit_command(1, "ATTACK_MOVE", {
		"unit_ids": [attacker_id],
		"target_cell": [attacker_cell.x + 2, attacker_cell.y],
	})
	_check(bool(result.get("accepted", false)), "ATTACK_MOVE is accepted")
	runner.step(240)
	_check(_damage_between(runner, attacker_id, target_id), "ATTACK_MOVE acquires and damages nearby enemy")


func _test_grand_frontier_attack(runner: WarfireSimulationRunner) -> void:
	var base_one := _find_base(runner, 1)
	var base_two := _find_base(runner, 2)
	_check(base_one != null and base_two != null, "grand frontier bases exist")
	if base_one == null or base_two == null:
		return
	var attacker_cell := _find_open_cell(runner, base_one.cell + Vector2i(2, 0))
	var target_cell := _find_open_cell(runner, base_two.cell + Vector2i(2, 0))
	var attacker_id := runner.spawn_unit(1, "unit.core.swordsman", attacker_cell)
	var target_id := runner.spawn_unit(2, "unit.core.swordsman", target_cell)
	runner.spawn_unit(1, "unit.core.villager", _find_open_cell(runner, target_cell + Vector2i(2, 0)))
	runner.refresh_visibility()
	var result := runner.submit_command(1, "ATTACK", {
		"unit_ids": [attacker_id],
		"target_entity_id": target_id,
	})
	_check(bool(result.get("accepted", false)), "grand frontier long ATTACK is accepted")
	runner.step(1)
	var attacker := runner.world.get_entity(attacker_id)
	_check(attacker != null and not attacker.path.is_empty(), "grand frontier long ATTACK assigns a path")
	runner.step(120)
	_check(attacker != null and attacker.cell != attacker_cell, "grand frontier long ATTACK unit makes progress")


func _damage_between(runner: WarfireSimulationRunner, first_id: int, second_id: int) -> bool:
	for event in runner.world.event_log:
		if str(event.get("type", "")) != "DAMAGE_DEALT":
			continue
		var attacker_id := int(event.get("attacker_id", 0))
		var target_id := int(event.get("target_id", 0))
		if (attacker_id == first_id and target_id == second_id) or (attacker_id == second_id and target_id == first_id):
			return true
	return false


func _find_base(runner: WarfireSimulationRunner, player_id: int) -> WarfireEntityState:
	for entity_id in runner.world.entity_ids_sorted(WarfireEntityState.Kind.BUILDING):
		var entity := runner.world.get_entity(entity_id)
		if entity.owner_id == player_id and entity.has_tag("tag.main_base"):
			return entity
	return null


func _find_open_cell(runner: WarfireSimulationRunner, preferred: Vector2i) -> Vector2i:
	var size := runner.map_state.size_cells
	var clamped := Vector2i(
		clampi(preferred.x, 0, size.x - 1),
		clampi(preferred.y, 0, size.y - 1)
	)
	for radius in range(0, 16):
		for y in range(clamped.y - radius, clamped.y + radius + 1):
			for x in range(clamped.x - radius, clamped.x + radius + 1):
				if absi(x - clamped.x) != radius and absi(y - clamped.y) != radius:
					continue
				var cell := Vector2i(x, y)
				if not runner.map_state.is_static_walkable(cell):
					continue
				if _has_world_blocker(runner, cell):
					continue
				return cell
	return clamped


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


func _check(condition: bool, message: String) -> void:
	checks += 1
	if not condition:
		failures.append(message)


func _finish() -> void:
	if failures.is_empty():
		print("COMBAT TARGETING TESTS PASSED: %d checks" % checks)
		quit(0)
	else:
		print("COMBAT TARGETING TESTS FAILED: %d/%d checks failed" % [failures.size(), checks])
		for failure in failures:
			print(" - ", failure)
		quit(1)
