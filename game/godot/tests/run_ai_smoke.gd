extends SceneTree

const WARMUP_TICKS := 20


func _initialize() -> void:
	var registry := WarfireContentRegistry.new()
	var errors := registry.load_pack("res://data/content_packs/core.base/manifest.json")
	if not errors.is_empty():
		print("AI SMOKE FAILED: content errors ", errors)
		quit(1)
		return
	var map_id := OS.get_environment("WARFIRE_AI_MAP")
	if map_id.is_empty():
		map_id = "map.warfire_crossroads"
	var runner := WarfireSimulationRunner.new()
	var specs := [
		{"player_id": 1, "team_id": 1, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team1.slot1", "team_slot": 1},
		{"player_id": 2, "team_id": 2, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team2.slot1", "team_slot": 1},
	]
	errors = runner.start_match(registry, map_id, specs, 20261213)
	if not errors.is_empty():
		print("AI SMOKE FAILED: start errors ", errors)
		quit(1)
		return
	var ai_one := WarfireSimpleAIController.new(runner, 1, 2)
	var ai_two := WarfireSimpleAIController.new(runner, 2, 1)
	var ai_profile: Dictionary = registry.ai_profiles.get("ai.normal", {})
	if ai_profile.is_empty():
		print("AI SMOKE FAILED: ai.normal profile is missing")
		quit(1)
		return
	ai_one.apply_profile(ai_profile)
	ai_two.apply_profile(ai_profile)
	var tick_samples_us: Array[int] = []
	var warmup_first_tick_us := 0
	for warmup_index in range(WARMUP_TICKS):
		var tick_started_us := Time.get_ticks_usec()
		ai_one.update()
		ai_two.update()
		runner.step(1)
		if warmup_index == 0:
			warmup_first_tick_us = Time.get_ticks_usec() - tick_started_us
	var max_ticks := maxi(4000, runner.world.match_time_limit_ticks + 100)
	for _tick in range(max_ticks - WARMUP_TICKS):
		var tick_started_us := Time.get_ticks_usec()
		ai_one.update()
		ai_two.update()
		runner.step(1)
		tick_samples_us.append(Time.get_ticks_usec() - tick_started_us)
		if runner.world.tick % 100 == 0:
			print("AI TICK %d units=%d buildings=%d phase=%s" % [
				runner.world.tick,
				runner.world.entity_ids_sorted(WarfireEntityState.Kind.UNIT).size(),
				runner.world.entity_ids_sorted(WarfireEntityState.Kind.BUILDING).size(),
				runner.world.match_phase,
			])
			print("AI PROGRESS " + _format_progress(runner, 1))
			print("AI PROGRESS " + _format_progress(runner, 2))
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
	var path_stats := runner.path_service.get_statistics()
	var tick_count := maxi(1, runner.world.tick)
	var path_searches_per_tick := float(path_stats.get("total_searches", 0)) / float(tick_count)
	var deferred_count := int(path_stats.get("deferred", 0))
	var deferred_per_tick := float(deferred_count) / float(tick_count)
	var total_queries := maxi(1, int(path_stats.get("total_searches", 0)) + int(path_stats.get("cache_hits", 0)))
	var deferred_ratio := float(deferred_count) / float(total_queries)
	var p95_ms := float(_percentile_us(tick_samples_us, 0.95)) / 1000.0
	var p99_ms := float(_percentile_us(tick_samples_us, 0.99)) / 1000.0
	var max_ms := float(_percentile_us(tick_samples_us, 1.0)) / 1000.0
	print("AI SMOKE MAP %s" % map_id)
	print("AI SMOKE AGE_SUMMARY " + _format_progress(runner, 1))
	print("AI SMOKE AGE_SUMMARY " + _format_progress(runner, 2))
	print("AI SMOKE PATH stats=%s searches_per_tick=%.3f deferred_per_tick=%.3f deferred_ratio=%.4f p95_ms=%.3f p99_ms=%.3f max_ms=%.3f warmup_ticks=%d warmup_first_tick_ms=%.3f" % [
		path_stats,
		path_searches_per_tick,
		deferred_per_tick,
		deferred_ratio,
		p95_ms,
		p99_ms,
		max_ms,
		WARMUP_TICKS,
		float(warmup_first_tick_us) / 1000.0,
	])
	_print_army_debug(runner, 1)
	_print_army_debug(runner, 2)
	var failed := runner.world.match_phase != "ENDED"
	failed = failed or path_searches_per_tick >= 2.0
	failed = failed or deferred_per_tick >= 0.1
	failed = failed or deferred_ratio >= 0.05
	failed = failed or p95_ms >= 40.0
	failed = failed or p99_ms >= 50.0
	failed = failed or max_ms >= 100.0
	quit(0 if not failed else 2)


func _percentile_us(samples: Array[int], percentile: float) -> int:
	if samples.is_empty():
		return 0
	var sorted := samples.duplicate()
	sorted.sort()
	var index := int(ceil(float(sorted.size()) * percentile)) - 1
	return int(sorted[clampi(index, 0, sorted.size() - 1)])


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


func _format_progress(runner: WarfireSimulationRunner, player_id: int) -> String:
	var player := runner.world.get_player(player_id)
	if player == null:
		return "player=%d missing" % player_id
	var building_counts: Dictionary = {}
	for entity_id in runner.world.entity_ids_sorted(WarfireEntityState.Kind.BUILDING):
		var building := runner.world.get_entity(entity_id)
		if building == null or building.owner_id != player_id:
			continue
		var key := building.definition_id + ("" if building.complete else "(building)")
		building_counts[key] = int(building_counts.get(key, 0)) + 1
	var unit_counts: Dictionary = {}
	for entity_id in runner.world.entity_ids_sorted(WarfireEntityState.Kind.UNIT):
		var unit := runner.world.get_entity(entity_id)
		if unit == null or unit.owner_id != player_id:
			continue
		unit_counts[unit.definition_id] = int(unit_counts.get(unit.definition_id, 0)) + 1
	var technology_ids := player.completed_technology_ids.duplicate()
	technology_ids.sort()
	return "player=%d age=%s research=%s techs=%s buildings=%s units=%s" % [
		player_id,
		player.age_id,
		str(player.research),
		str(technology_ids),
		str(building_counts),
		str(unit_counts),
	]
