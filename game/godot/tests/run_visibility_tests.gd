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
	_check(registry.ai_profiles.size() == 3, "AI difficulty profiles load")
	var runner := WarfireSimulationRunner.new()
	var specs := [
		{"player_id": 1, "team_id": 1, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team1.slot1", "team_slot": 1},
		{"player_id": 2, "team_id": 2, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team2.slot1", "team_slot": 1},
	]
	errors = runner.start_match(registry, "map.warfire_crossroads", specs, 20261214)
	_check(errors.is_empty(), "visibility match starts")
	if not errors.is_empty():
		_finish()
		return

	var team_one = runner.get_team_observation(1)
	_check(team_one != null, "team observation exists")
	var own_base := _find_building(runner, 1, "tag.main_base")
	var enemy_base := _find_building(runner, 2, "tag.main_base")
	_check(own_base != null and enemy_base != null, "both bases exist")
	if team_one == null or own_base == null or enemy_base == null:
		_finish()
		return
	_check(team_one.is_entity_visible(own_base.entity_id), "own base is always visible")
	_check(team_one.is_cell_visible(own_base.cell), "own base cell is currently visible")
	_check(not team_one.is_entity_visible(enemy_base.entity_id), "enemy base starts outside current vision")
	_check(team_one.get_explored_cell_count() > 0, "initial explored cells are recorded")

	var worker := _find_unit(runner, 1, "tag.worker")
	var attacker := runner.spawn_unit(1, "unit.core.swordsman", worker.cell + Vector2i(1, 0))
	runner.refresh_visibility()
	_check(attacker > 0, "attacker spawns for visibility checks")
	var hidden_attack := runner.submit_command(1, "ATTACK", {"unit_ids": [attacker], "target_entity_id": enemy_base.entity_id})
	_check(not bool(hidden_attack.get("accepted", false)), "hidden enemy attack is rejected")
	_check(str(hidden_attack.get("reason", "")) == "TARGET_NOT_VISIBLE", "hidden enemy attack reports TARGET_NOT_VISIBLE")
	var snapshot_with_observation := WarfireSnapshotFilter.for_player(runner.world, registry, 1, team_one)
	var hidden_in_snapshot := false
	for entity in snapshot_with_observation.get("entities", []):
		if int(entity.get("entity_id", 0)) == enemy_base.entity_id:
			hidden_in_snapshot = true
	_check(not hidden_in_snapshot, "observation-backed snapshot hides unseen enemy base")

	# A teammate's vision is shared even though the unit belongs to another player.
	var teammate := WarfirePlayerState.new()
	teammate.player_id = 3
	teammate.team_id = 1
	runner.world.add_player(teammate)
	var teammate_vision_id := runner.spawn_unit(3, "unit.core.swordsman", enemy_base.cell + Vector2i(3, 0))
	runner.refresh_visibility()
	_check(team_one.is_entity_visible(enemy_base.entity_id), "teammate vision shares current visibility")
	runner.world.remove_entity(teammate_vision_id)
	runner.refresh_visibility()

	# Move the attacker into sight range and verify current visibility and authorization.
	var attacker_entity := runner.world.get_entity(attacker)
	attacker_entity.cell = enemy_base.cell + Vector2i(2, 0)
	attacker_entity.pos_q = attacker_entity.cell * WarfireEntityState.Q_PER_CELL
	runner.refresh_visibility()
	_check(team_one.is_entity_visible(enemy_base.entity_id), "enemy base becomes visible in sight")
	var visible_attack := runner.submit_command(1, "ATTACK", {"unit_ids": [attacker], "target_entity_id": enemy_base.entity_id})
	_check(bool(visible_attack.get("accepted", false)), "visible enemy attack is accepted")
	var ai := WarfireSimpleAIController.new(runner, 1, 2)
	ai.observation = team_one
	ai._refresh_enemy_memory()
	_check(ai.last_known_enemy_cell == enemy_base.cell, "AI stores the last observed enemy structure cell")

	# Leave the area: the base remains as last-known memory, but is no longer
	# current-visible or a valid attack target.
	attacker_entity.cell = own_base.cell + Vector2i(2, 0)
	attacker_entity.pos_q = attacker_entity.cell * WarfireEntityState.Q_PER_CELL
	runner.refresh_visibility()
	_check(not team_one.is_entity_visible(enemy_base.entity_id), "enemy base leaves current vision")
	_check(team_one.has_remembered_entity(enemy_base.entity_id), "enemy base memory is retained")
	_check(team_one.get_view_entity(enemy_base.entity_id, runner.world) != null, "remembered base has a render snapshot")
	var remembered_attack := runner.submit_command(1, "ATTACK", {"unit_ids": [attacker], "target_entity_id": enemy_base.entity_id})
	_check(not bool(remembered_attack.get("accepted", false)), "remembered but not visible target cannot be attacked")
	_check(str(remembered_attack.get("reason", "")) == "TARGET_NOT_VISIBLE", "remembered target reports TARGET_NOT_VISIBLE")

	var visible_before = team_one.get_visible_cell_count()
	var explored_before = team_one.get_explored_cell_count()
	runner.refresh_visibility()
	_check(team_one.get_visible_cell_count() == visible_before, "visibility update is deterministic")
	_check(team_one.get_explored_cell_count() == explored_before, "explored memory is idempotent")

	_check(team_one.is_entity_visible(attacker), "own unit remains visible after moving")
	_run_synthetic_size_checks(registry)
	_finish()


func _run_synthetic_size_checks(registry: WarfireContentRegistry) -> void:
	for size in [16, 24, 32, 48, 64, 96]:
		var map_state := WarfireMapState.new()
		map_state.map_id = "synthetic.visibility.%d" % size
		map_state.size_cells = Vector2i(size, size)
		var world := WarfireWorldState.new()
		var player := WarfirePlayerState.new()
		player.player_id = 1
		player.team_id = 1
		world.add_player(player)
		var unit := WarfireEntityState.new()
		unit.definition_id = "unit.core.swordsman"
		unit.kind = WarfireEntityState.Kind.UNIT
		unit.owner_id = 1
		unit.team_id = 1
		unit.cell = Vector2i(size / 2, size / 2)
		unit.pos_q = unit.cell * WarfireEntityState.Q_PER_CELL
		unit.hp = 100
		unit.max_hp = 100
		unit.tags = ["tag.unit", "tag.infantry", "tag.melee"]
		world.spawn_entity(unit)
		var service := WarfireVisibilityService.new()
		service.configure(registry, map_state)
		var started_us := Time.get_ticks_usec()
		service.update(world)
		var update_us := Time.get_ticks_usec() - started_us
		var observation = service.get_observation(1)
		var label := "synthetic %dx%d" % [size, size]
		_check(observation != null and observation.map_size == Vector2i(size, size), "%s observation size" % label)
		if observation == null:
			continue
		var visible_before: int = observation.get_visible_cell_count()
		var explored_before: int = observation.get_explored_cell_count()
		_check(visible_before > 0, "%s has visible cells" % label)
		_check(explored_before >= visible_before, "%s explored memory covers visible cells" % label)
		_check(update_us < 100000, "%s update stays under 100ms" % label)
		service.update(world)
		_check(observation.get_visible_cell_count() == visible_before, "%s visible update is deterministic" % label)
		_check(observation.get_explored_cell_count() == explored_before, "%s explored update is deterministic" % label)


func _find_building(runner: WarfireSimulationRunner, owner_id: int, tag: String) -> WarfireEntityState:
	for entity_id in runner.world.entity_ids_sorted(WarfireEntityState.Kind.BUILDING):
		var entity := runner.world.get_entity(entity_id)
		if entity.owner_id == owner_id and entity.has_tag(tag):
			return entity
	return null


func _find_unit(runner: WarfireSimulationRunner, owner_id: int, tag: String) -> WarfireEntityState:
	for entity_id in runner.world.entity_ids_sorted(WarfireEntityState.Kind.UNIT):
		var entity := runner.world.get_entity(entity_id)
		if entity.owner_id == owner_id and entity.has_tag(tag):
			return entity
	return null


func _check(condition: bool, label: String, must_fail: bool = false) -> void:
	checks += 1
	if condition == must_fail:
		failures.append(label)


func _finish() -> void:
	if failures.is_empty():
		print("VISIBILITY TESTS PASSED: %d checks" % checks)
		quit(0)
	else:
		print("VISIBILITY TESTS FAILED: %d/%d checks failed" % [failures.size(), checks])
		for failure in failures:
			print(" - " + failure)
		quit(1)
