extends SceneTree

var failures: Array[String] = []
var checks: int = 0


func _initialize() -> void:
	var registry := WarfireContentRegistry.new()
	var load_errors := registry.load_pack("res://data/content_packs/core.base/manifest.json")
	_check(load_errors.is_empty(), "content pack loads: %s" % [load_errors])
	if not load_errors.is_empty():
		_finish()
		return

	var runner := _new_runner(registry)
	_check(runner != null, "match starts")
	if runner != null:
		_run_match_tests(runner)
	_run_determinism_test(registry)
	_finish()


func _new_runner(registry: WarfireContentRegistry) -> WarfireSimulationRunner:
	var runner := WarfireSimulationRunner.new()
	var specs := [
		{"player_id": 1, "team_id": 1, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team1.slot1", "team_slot": 1},
		{"player_id": 2, "team_id": 2, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team2.slot1", "team_slot": 1},
	]
	var errors := runner.start_match(registry, "map.warfire_crossroads", specs, 424242)
	_check(errors.is_empty(), "start_match errors: %s" % [errors])
	return runner if errors.is_empty() else null


func _run_match_tests(runner: WarfireSimulationRunner) -> void:
	_check(runner.world.players.size() == 2, "two players")
	_check(runner.world.entity_ids_sorted(WarfireEntityState.Kind.BUILDING).size() == 2, "two main bases")
	_check(runner.world.entity_ids_sorted(WarfireEntityState.Kind.UNIT).size() == 6, "six initial workers")
	_check(runner.world.entity_ids_sorted(WarfireEntityState.Kind.RESOURCE).size() == 10, "ten map resource nodes")

	var player_one := runner.world.get_player(1)
	var base_one := _find_building(runner, 1, "tag.main_base")
	var workers := _find_units(runner, 1, "tag.worker")
	_check(base_one != null, "player one base exists")
	_check(workers.size() >= 3, "player one workers exist")
	if base_one == null or workers.is_empty():
		return

	var path := runner.path_service.find_path(runner.world, base_one.cell, Vector2i(24, 24))
	_check(not path.is_empty(), "base-to-centre path is reachable")
	var enemy_base_for_path := _find_building(runner, 2, "tag.main_base")
	if enemy_base_for_path != null:
		var attack_path := runner.path_service.find_path_to_adjacent(runner.world, base_one.cell, enemy_base_for_path.cell)
		_check(not attack_path.is_empty(), "base-to-enemy-base attack path is reachable")

	runner._apply_build(1, {
		"unit_ids": [],
		"building_definition_id": "building.core.house",
		"target_cell": [base_one.cell.x + 4, base_one.cell.y + 4],
	})
	_check(_last_rejection_reason(runner, "BUILD") == "WORKER_REQUIRED", "build without a worker reports WORKER_REQUIRED")

	var food_before := int(player_one.resources.get("resource.food", 0))
	var food_node := _find_resource(runner, "resource.food", workers[0].cell)
	if food_node != null:
		var result := runner.submit_command(1, "GATHER", {"unit_ids": [workers[0].entity_id], "target_entity_id": food_node.entity_id})
		_check(bool(result.get("accepted", false)), "gather command accepted")
		runner.step(500)
		_check(int(player_one.resources.get("resource.food", 0)) > food_before, "gather loop deposits food")
	else:
		_check(false, "food resource node exists")

	var base_production := base_one.production_queue.size()
	var units_before := runner.world.entity_ids_sorted(WarfireEntityState.Kind.UNIT).size()
	var train_result := runner.submit_command(1, "TRAIN_UNIT", {"building_id": base_one.entity_id, "unit_id": "unit.core.villager"})
	_check(bool(train_result.get("accepted", false)), "train worker command accepted")
	runner.step(220)
	_check(runner.world.entity_ids_sorted(WarfireEntityState.Kind.UNIT).size() == units_before + 1, "worker production completes")
	_check(base_one.production_queue.size() == base_production, "production queue drains")
	player_one.resources["resource.food"] = 1000
	var cancel_food_before := int(player_one.resources.get("resource.food", 0))
	var queue_for_cancel := runner.submit_command(1, "TRAIN_UNIT", {"building_id": base_one.entity_id, "unit_id": "unit.core.villager"})
	_check(bool(queue_for_cancel.get("accepted", false)), "production can be queued for cancellation")
	runner.step(1)
	var cancel_result := runner.submit_command(1, "CANCEL_PRODUCTION", {"building_id": base_one.entity_id, "queue_index": 0})
	_check(bool(cancel_result.get("accepted", false)), "production cancellation accepted")
	runner.step(1)
	_check(base_one.production_queue.is_empty(), "production cancellation clears queue")
	_check(int(player_one.resources.get("resource.food", 0)) == cancel_food_before, "production cancellation refunds resources")

	var worker_for_build := workers[min(1, workers.size() - 1)]
	var house_cell := runner._find_free_building_anchor(base_one.cell, "building.core.house", 6, 1)
	_check(house_cell != WarfireSimulationRunner.INVALID_CELL, "house placement found")
	if house_cell != WarfireSimulationRunner.INVALID_CELL:
		var pop_before := player_one.population_cap
		var build_result := runner.submit_command(1, "BUILD", {
			"unit_ids": [worker_for_build.entity_id],
			"building_definition_id": "building.core.house",
			"target_cell": [house_cell.x, house_cell.y],
		})
		_check(bool(build_result.get("accepted", false)), "build house command accepted")
		runner.step(220)
		_check(player_one.population_cap == pop_before + 5, "completed house increases population cap")
		var house := _find_building(runner, 1, "tag.population", "building.core.house")
		if house != null:
			house.hp = 100
			var wood_before := int(player_one.resources.get("resource.wood", 0))
			var repair_result := runner.submit_command(1, "REPAIR", {
				"unit_ids": [worker_for_build.entity_id],
				"target_entity_id": house.entity_id,
			})
			_check(bool(repair_result.get("accepted", false)), "repair command accepted")
			runner.step(20)
			_check(house.hp > 100, "worker repairs damaged building")
			_check(int(player_one.resources.get("resource.wood", 0)) < wood_before, "repair consumes wood")

	var tech_result := runner.submit_command(1, "RESEARCH_TECH", {"building_id": base_one.entity_id, "technology_id": "tech.core.improved_tools"})
	_check(bool(tech_result.get("accepted", false)), "technology research accepted")
	runner.step(380)
	_check(player_one.completed_technology_ids.has("tech.core.improved_tools"), "technology completes")

	var age_requirement_cell := runner._find_free_building_anchor(base_one.cell, "building.core.barracks", 10, 1)
	_check(age_requirement_cell != WarfireSimulationRunner.INVALID_CELL, "age requirement barracks placement found")
	var age_requirement_barracks := 0
	if age_requirement_cell != WarfireSimulationRunner.INVALID_CELL:
		age_requirement_barracks = runner.spawn_building(1, "building.core.barracks", age_requirement_cell, true)
		_check(age_requirement_barracks != 0, "age requirement barracks spawns complete")
	player_one.resources["resource.food"] = 1000
	player_one.resources["resource.gold"] = 1000
	var age_result := runner.submit_command(1, "RESEARCH_TECH", {"building_id": base_one.entity_id, "technology_id": "age.2"})
	_check(bool(age_result.get("accepted", false)), "age upgrade accepted")
	runner.step(620)
	_check(player_one.age_id == "age.2", "age two research completes")
	if age_requirement_barracks != 0:
		runner.world.remove_entity(age_requirement_barracks)
	var spearman_result := runner.submit_command(1, "TRAIN_UNIT", {"building_id": base_one.entity_id, "unit_id": "unit.core.spearman"})
	runner.step(1)
	_check(base_one.production_queue.is_empty(), "base cannot train barracks-only units")

	player_one.resources["resource.wood"] = 1000
	var barracks_cell := runner._find_free_building_anchor(base_one.cell, "building.core.barracks", 8, 1)
	if barracks_cell != WarfireSimulationRunner.INVALID_CELL:
		runner.submit_command(1, "BUILD", {
			"unit_ids": [workers[0].entity_id],
			"building_definition_id": "building.core.barracks",
			"target_cell": [barracks_cell.x, barracks_cell.y],
		})
		runner.step(260)
		var barracks := _find_building(runner, 1, "tag.production", "building.core.barracks")
		_check(barracks != null, "barracks completes")
		if barracks != null:
			var train_spear := runner.submit_command(1, "TRAIN_UNIT", {"building_id": barracks.entity_id, "unit_id": "unit.core.spearman"})
			_check(bool(train_spear.get("accepted", false)), "barracks queues spearman at age two")
			var rally_result := runner.submit_command(1, "SET_RALLY_POINT", {"building_id": barracks.entity_id, "target_cell": [20, 20]})
			_check(bool(rally_result.get("accepted", false)), "rally point command accepted")
			runner.step(260)
			var trained_spearman := _find_unit_definition(runner, 1, "unit.core.spearman")
			_check(trained_spearman != null, "barracks trains spearman")
			if trained_spearman != null:
				_check(trained_spearman.cell != Vector2i(20, 20) or not trained_spearman.path.is_empty(), "trained unit receives rally movement")

	var tower_cell := runner._find_free_building_anchor(base_one.cell, "building.core.tower", 8, 1)
	if tower_cell != WarfireSimulationRunner.INVALID_CELL:
		runner.submit_command(1, "BUILD", {
			"unit_ids": [workers[0].entity_id],
			"building_definition_id": "building.core.tower",
			"target_cell": [tower_cell.x, tower_cell.y],
		})
		runner.step(240)
		var tower := _find_building(runner, 1, "tag.defense", "building.core.tower")
		_check(tower != null, "defensive tower completes")
		if tower != null:
			var dummy_id := runner.spawn_unit(2, "unit.core.swordsman", tower.cell + Vector2i(4, 0))
			var dummy := runner.world.get_entity(dummy_id)
			runner.step(40)
			_check(dummy == null or dummy.hp < dummy.max_hp, "tower automatically attacks nearby enemies")
			var tower_rally_result := runner.submit_command(1, "SET_RALLY_POINT", {"building_id": tower.entity_id, "target_cell": [20, 20]})
			_check(bool(tower_rally_result.get("accepted", false)), "unsupported rally command reaches authoritative application")
			runner.step(1)
			_check(_last_rejection_reason(runner, "SET_RALLY_POINT") == "RALLY_NOT_SUPPORTED", "tower rejects unsupported rally point")
			_check(tower.rally_cell == WarfireSimulationRunner.INVALID_CELL, "unsupported rally point leaves building state unchanged")

	var incomplete_rally_cell := runner._find_free_building_anchor(base_one.cell, "building.core.barracks", 12, 1)
	if incomplete_rally_cell != WarfireSimulationRunner.INVALID_CELL:
		var incomplete_id := runner.spawn_building(1, "building.core.barracks", incomplete_rally_cell, false)
		var incomplete := runner.world.get_entity(incomplete_id)
		var incomplete_result := runner.submit_command(1, "SET_RALLY_POINT", {"building_id": incomplete_id, "target_cell": [20, 20]})
		_check(bool(incomplete_result.get("accepted", false)), "incomplete rally command reaches authoritative application")
		runner.step(1)
		_check(_last_rejection_reason(runner, "SET_RALLY_POINT") == "BUILDING_NOT_COMPLETE", "incomplete building rejects rally point")
		_check(incomplete.rally_cell == WarfireSimulationRunner.INVALID_CELL, "incomplete building rally point stays unchanged")
		runner.world.remove_entity(incomplete_id)

	var enemy_base := _find_building(runner, 2, "tag.main_base")
	if enemy_base != null:
		enemy_base.hp = 8
		var attacker_cell := enemy_base.cell + Vector2i(3, 0)
		var attacker_id := runner.spawn_unit(1, "unit.core.swordsman", attacker_cell)
		runner.refresh_visibility()
		var attack_result := runner.submit_command(1, "ATTACK", {"unit_ids": [attacker_id], "target_entity_id": enemy_base.entity_id})
		_check(bool(attack_result.get("accepted", false)), "attack command accepted")
		runner.step(20)
		_check(runner.world.match_phase == "ENDED", "main base destruction ends match")
		_check(runner.world.winner_team_id == 1, "team one wins")


func _run_determinism_test(registry: WarfireContentRegistry) -> void:
	var first := _new_runner(registry)
	var second := _new_runner(registry)
	if first == null or second == null:
		return
	var first_workers := _find_units(first, 1, "tag.worker")
	var second_workers := _find_units(second, 1, "tag.worker")
	if first_workers.is_empty() or second_workers.is_empty():
		_check(false, "determinism fixtures have workers")
		return
	var first_base := _find_building(first, 1, "tag.main_base")
	var second_base := _find_building(second, 1, "tag.main_base")
	if first_base == null or second_base == null:
		_check(false, "determinism fixtures have main bases")
		return
	var first_food := _find_resource(first, "resource.food", first_workers[0].cell)
	var second_food := _find_resource(second, "resource.food", second_workers[0].cell)
	if first_food != null and second_food != null:
		first.submit_command(1, "GATHER", {"unit_ids": [first_workers[0].entity_id], "target_entity_id": first_food.entity_id})
		second.submit_command(1, "GATHER", {"unit_ids": [second_workers[0].entity_id], "target_entity_id": second_food.entity_id})
	_step_and_compare(first, second, 80, "gather_checkpoint")
	first.submit_command(1, "TRAIN_UNIT", {"building_id": first_base.entity_id, "unit_id": "unit.core.villager"})
	second.submit_command(1, "TRAIN_UNIT", {"building_id": second_base.entity_id, "unit_id": "unit.core.villager"})
	_step_and_compare(first, second, 60, "production_checkpoint")
	first.submit_command(1, "MOVE", {"unit_ids": [first_workers[0].entity_id], "target_cell": [24, 24]})
	second.submit_command(1, "MOVE", {"unit_ids": [second_workers[0].entity_id], "target_cell": [24, 24]})
	_step_and_compare(first, second, 100, "movement_checkpoint")
	_check(first.replay_recorder.checkpoints.size() == second.replay_recorder.checkpoints.size(), "replay checkpoint counts match")
	for index in range(mini(first.replay_recorder.checkpoints.size(), second.replay_recorder.checkpoints.size())):
		_check(first.replay_recorder.checkpoints[index] == second.replay_recorder.checkpoints[index], "replay checkpoint %d matches" % index)
	_validate_replay_roundtrip(registry, first)


func _step_and_compare(first: WarfireSimulationRunner, second: WarfireSimulationRunner, ticks: int, label: String) -> void:
	first.step(ticks)
	second.step(ticks)
	first.replay_recorder.record_checkpoint(first.world, label)
	second.replay_recorder.record_checkpoint(second.world, label)
	_check(WarfireSnapshotSerializer.state_hash(first.world) == WarfireSnapshotSerializer.state_hash(second.world), "%s authoritative hash matches" % label)


func _validate_replay_roundtrip(registry: WarfireContentRegistry, source: WarfireSimulationRunner) -> void:
	var replay := _new_runner(registry)
	if replay == null:
		return
	var commands_by_tick: Dictionary = {}
	for record in source.replay_recorder.commands:
		var tick := int(record.get("tick", 0))
		if not commands_by_tick.has(tick):
			commands_by_tick[tick] = []
		commands_by_tick[tick].append(record.get("command", {}))
	var checkpoints_by_tick: Dictionary = {}
	for checkpoint in source.replay_recorder.checkpoints:
		var checkpoint_tick := int(checkpoint.get("tick", 0))
		if not checkpoints_by_tick.has(checkpoint_tick):
			checkpoints_by_tick[checkpoint_tick] = []
		checkpoints_by_tick[checkpoint_tick].append(checkpoint)
	if checkpoints_by_tick.has(0):
		for checkpoint in checkpoints_by_tick[0]:
			_check_replay_checkpoint(replay, checkpoint)
	var timeline: Dictionary = {}
	for tick in commands_by_tick.keys():
		timeline[int(tick)] = true
	for tick in checkpoints_by_tick.keys():
		timeline[int(tick)] = true
	var ticks: Array = timeline.keys()
	ticks.sort()
	for tick in ticks:
		var target_tick := int(tick)
		if target_tick <= 0:
			continue
		if commands_by_tick.has(target_tick):
			var step_ticks := target_tick - 1 - replay.world.tick
			if step_ticks > 0:
				replay.step(step_ticks)
			for command in commands_by_tick[target_tick]:
				replay.submit_command(int(command.get("player_id", 0)), str(command.get("type", "")), command.get("payload", {}))
			replay.step(1)
		elif target_tick > replay.world.tick:
			replay.step(target_tick - replay.world.tick)
		if checkpoints_by_tick.has(target_tick):
			for checkpoint in checkpoints_by_tick[target_tick]:
				_check_replay_checkpoint(replay, checkpoint)


func _check_replay_checkpoint(replay: WarfireSimulationRunner, checkpoint: Dictionary) -> void:
	var checkpoint_tick := int(checkpoint.get("tick", 0))
	if checkpoint_tick != replay.world.tick:
		_check(false, "replay reached checkpoint tick %d (actual %d)" % [checkpoint_tick, replay.world.tick])
		return
	var actual_hash := WarfireSnapshotSerializer.state_hash(replay.world)
	var expected_hash := str(checkpoint.get("state_hash", ""))
	if actual_hash != expected_hash:
		print("REPLAY HASH MISMATCH tick=%d actual_tick=%d expected=%s actual=%s" % [checkpoint_tick, replay.world.tick, expected_hash, actual_hash])
	_check(actual_hash == expected_hash, "recorded command replay matches checkpoint at tick %d" % checkpoint_tick)


func _last_rejection_reason(runner: WarfireSimulationRunner, command_type: String) -> String:
	for index in range(runner.world.event_log.size() - 1, -1, -1):
		var event: Dictionary = runner.world.event_log[index]
		if str(event.get("type", "")) == "COMMAND_REJECTED" and str(event.get("command_type", "")) == command_type:
			return str(event.get("reason", ""))
	return ""


func _find_units(runner: WarfireSimulationRunner, player_id: int, tag: String) -> Array[WarfireEntityState]:
	var result: Array[WarfireEntityState] = []
	for entity_id in runner.world.entity_ids_sorted(WarfireEntityState.Kind.UNIT):
		var entity := runner.world.get_entity(entity_id)
		if entity.owner_id == player_id and entity.has_tag(tag):
			result.append(entity)
	return result


func _find_building(runner: WarfireSimulationRunner, player_id: int, tag: String, definition_id: String = "") -> WarfireEntityState:
	for entity_id in runner.world.entity_ids_sorted(WarfireEntityState.Kind.BUILDING):
		var entity := runner.world.get_entity(entity_id)
		if entity.owner_id == player_id and entity.has_tag(tag) and (definition_id.is_empty() or entity.definition_id == definition_id):
			return entity
	return null


func _find_resource(runner: WarfireSimulationRunner, resource_id: String, near: Vector2i) -> WarfireEntityState:
	var result: WarfireEntityState = null
	var best_distance := 1 << 30
	for entity_id in runner.world.entity_ids_sorted(WarfireEntityState.Kind.RESOURCE):
		var entity := runner.world.get_entity(entity_id)
		if entity.definition_id != resource_id:
			continue
		var distance := absi(entity.cell.x - near.x) + absi(entity.cell.y - near.y)
		if distance < best_distance:
			best_distance = distance
			result = entity
	return result


func _find_unit_definition(runner: WarfireSimulationRunner, player_id: int, definition_id: String) -> WarfireEntityState:
	for entity_id in runner.world.entity_ids_sorted(WarfireEntityState.Kind.UNIT):
		var entity := runner.world.get_entity(entity_id)
		if entity.owner_id == player_id and entity.definition_id == definition_id:
			return entity
	return null


func _check(condition: bool, message: String) -> void:
	checks += 1
	if not condition:
		failures.append(message)


func _finish() -> void:
	if failures.is_empty():
		print("SIMULATION TESTS PASSED: %d checks" % checks)
		quit(0)
	else:
		print("SIMULATION TESTS FAILED: %d/%d checks failed" % [failures.size(), checks])
		for failure in failures:
			print(" - ", failure)
		quit(1)
