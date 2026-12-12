extends SceneTree


func _initialize() -> void:
	var registry := WarfireContentRegistry.new()
	var errors := registry.load_pack("res://data/content_packs/core.base/manifest.json")
	if not errors.is_empty():
		print("AI SMOKE FAILED: content errors ", errors)
		quit(1)
		return
	var runner := WarfireSimulationRunner.new()
	var specs := [
		{"player_id": 1, "team_id": 1, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team1.slot1", "team_slot": 1},
		{"player_id": 2, "team_id": 2, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team2.slot1", "team_slot": 1},
	]
	errors = runner.start_match(registry, "map.warfire_crossroads", specs, 20261213)
	if not errors.is_empty():
		print("AI SMOKE FAILED: start errors ", errors)
		quit(1)
		return
	var ai_one := WarfireSimpleAIController.new(runner, 1, 2)
	var ai_two := WarfireSimpleAIController.new(runner, 2, 1)
	for _tick in range(3000):
		ai_one.update()
		ai_two.update()
		runner.step(1)
		if runner.world.tick % 100 == 0:
			print("AI TICK %d units=%d buildings=%d phase=%s" % [
				runner.world.tick,
				runner.world.entity_ids_sorted(WarfireEntityState.Kind.UNIT).size(),
				runner.world.entity_ids_sorted(WarfireEntityState.Kind.BUILDING).size(),
				runner.world.match_phase,
			])
		if runner.world.match_phase == "ENDED":
			break
	print("AI SMOKE RESULT tick=%d phase=%s winner=%d units=%d buildings=%d resources=%d" % [
		runner.world.tick,
		runner.world.match_phase,
		runner.world.winner_team_id,
		runner.world.entity_ids_sorted(WarfireEntityState.Kind.UNIT).size(),
		runner.world.entity_ids_sorted(WarfireEntityState.Kind.BUILDING).size(),
		runner.world.entity_ids_sorted(WarfireEntityState.Kind.RESOURCE).size(),
	])
	print("AI SMOKE HASH ", WarfireSnapshotSerializer.state_hash(runner.world))
	_print_army_debug(runner, 1)
	_print_army_debug(runner, 2)
	quit(0 if runner.world.match_phase == "ENDED" else 2)


func _print_army_debug(runner: WarfireSimulationRunner, player_id: int) -> void:
	var orders: Dictionary = {}
	var army_count := 0
	var min_cell := Vector2i(999, 999)
	var max_cell := Vector2i(-999, -999)
	for entity_id in runner.world.entity_ids_sorted(WarfireEntityState.Kind.UNIT):
		var unit := runner.world.get_entity(entity_id)
		if unit.owner_id != player_id or unit.has_tag("tag.worker"):
			continue
		army_count += 1
		var order_type := str(unit.order.get("type", "IDLE"))
		orders[order_type] = int(orders.get(order_type, 0)) + 1
		min_cell.x = mini(min_cell.x, unit.cell.x)
		min_cell.y = mini(min_cell.y, unit.cell.y)
		max_cell.x = maxi(max_cell.x, unit.cell.x)
		max_cell.y = maxi(max_cell.y, unit.cell.y)
	var base: WarfireEntityState = null
	for entity_id in runner.world.entity_ids_sorted(WarfireEntityState.Kind.BUILDING):
		var building := runner.world.get_entity(entity_id)
		if building.owner_id == player_id and building.has_tag("tag.main_base"):
			base = building
			break
	print("AI ARMY player=%d count=%d orders=%s min=%s max=%s base_hp=%d" % [
		player_id, army_count, str(orders), str(min_cell), str(max_cell), base.hp if base != null else -1
	])
