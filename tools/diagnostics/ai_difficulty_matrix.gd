extends SceneTree

const WARMUP_TICKS := 20
const CURVE_INTERVAL_TICKS := 500
const DEFAULT_MAP := "map.warfire_crossroads"
const DEFAULT_DIFFICULTIES := "ai.easy,ai.normal,ai.hard"
const DEFAULT_SEEDS := "20261213"


func _initialize() -> void:
	var registry := WarfireContentRegistry.new()
	var errors := registry.load_pack("res://data/content_packs/core.base/manifest.json")
	if not errors.is_empty():
		print("AI DIFFICULTY MATRIX FAILED: content errors %s" % str(errors))
		quit(1)
		return
	var map_id := OS.get_environment("WARFIRE_MATRIX_MAP")
	if map_id.is_empty():
		map_id = DEFAULT_MAP
	var difficulties_value := OS.get_environment("WARFIRE_MATRIX_DIFFICULTIES")
	if difficulties_value.is_empty():
		difficulties_value = DEFAULT_DIFFICULTIES
	var seeds_value := OS.get_environment("WARFIRE_MATRIX_SEEDS")
	if seeds_value.is_empty():
		seeds_value = DEFAULT_SEEDS
	var seeds: Array[int] = []
	for seed_text in seeds_value.split(",", false):
		var normalized := seed_text.strip_edges()
		if not normalized.is_empty():
			seeds.append(int(normalized))
	if seeds.is_empty():
		print("AI DIFFICULTY MATRIX FAILED: no seeds")
		quit(1)
		return
	print("AI DIFFICULTY MATRIX START map=%s content_version=%s catalog_hash=%s simulation_version=%s seeds=%s difficulties=%s" % [
		map_id,
		str(registry.manifest.get("content_version", "")),
		registry.catalog_hash,
		WarfireWorldState.SIMULATION_VERSION,
		str(seeds),
		difficulties_value,
	])
	var total := 0
	var completed := 0
	var technical_failures := 0
	var normal_gate_passed := 0
	var normal_gate_total := 0
	for seed in seeds:
		for difficulty_text in difficulties_value.split(",", false):
			var difficulty_id := difficulty_text.strip_edges()
			if difficulty_id.is_empty():
				continue
			total += 1
			var outcome := _run_match(registry, map_id, seed, difficulty_id)
			if bool(outcome.get("ok", false)):
				completed += 1
			else:
				technical_failures += 1
			if difficulty_id == "ai.normal":
				normal_gate_total += 1
				if bool(outcome.get("p1d_normal_gate", false)):
					normal_gate_passed += 1
	print("AI DIFFICULTY MATRIX SUMMARY total=%d completed=%d technical_failures=%d normal_gate_passed=%d normal_gate_total=%d" % [
		total,
		completed,
		technical_failures,
		normal_gate_passed,
		normal_gate_total,
	])
	print("AI DIFFICULTY MATRIX COMPLETE")
	quit(0 if technical_failures == 0 else 1)


func _run_match(registry: WarfireContentRegistry, map_id: String, seed: int, difficulty_id: String) -> Dictionary:
	var output := {"ok": false, "p1d_normal_gate": false}
	var profile: Dictionary = registry.ai_profiles.get(difficulty_id, {})
	if profile.is_empty():
		print("MATRIX TECHNICAL_FAILURE difficulty=%s seed=%d reason=PROFILE_MISSING" % [difficulty_id, seed])
		return output
	var runner := WarfireSimulationRunner.new()
	var specs := [
		{"player_id": 1, "team_id": 1, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team1.slot1", "team_slot": 1},
		{"player_id": 2, "team_id": 2, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team2.slot1", "team_slot": 1},
	]
	var errors := runner.start_match(registry, map_id, specs, seed)
	if not errors.is_empty():
		print("MATRIX TECHNICAL_FAILURE difficulty=%s seed=%d reason=START_ERROR errors=%s" % [difficulty_id, seed, str(errors)])
		return output
	var ai_one := WarfireSimpleAIController.new(runner, 1, 2)
	var ai_two := WarfireSimpleAIController.new(runner, 2, 1)
	ai_one.apply_profile(profile)
	ai_two.apply_profile(profile)
	print("MATRIX MATCH difficulty=%s seed=%d map=%s content_version=%s catalog_hash=%s simulation_version=%s time_limit=%d profile_first_attack_tick=%d" % [
		difficulty_id,
		seed,
		map_id,
		str(registry.manifest.get("content_version", "")),
		registry.catalog_hash,
		WarfireWorldState.SIMULATION_VERSION,
		runner.world.match_time_limit_ticks,
		int(profile.get("first_attack_tick", -1)),
	])
	var tick_samples_us: Array[int] = []
	var deposited := {1: {}, 2: {}}
	var trained := {1: {}, 2: {}}
	var completed_buildings := {1: {}, 2: {}}
	var ages_reached := {1: [], 2: []}
	var research_rejections := {1: 0, 2: 0}
	var current_research_ticks := {1: 0, 2: 0}
	var max_research_ticks := {1: 0, 2: 0}
	var max_allowed_research_ticks := _max_research_duration(registry) + 200
	var seen_event_count := 0
	var last_curve_tick := -1
	var max_ticks := maxi(4000, runner.world.match_time_limit_ticks + 100)
	while runner.world.tick < max_ticks and runner.world.match_phase != "ENDED":
		var started_us := Time.get_ticks_usec()
		ai_one.update()
		ai_two.update()
		runner.step(1)
		var elapsed_us := Time.get_ticks_usec() - started_us
		if runner.world.tick > WARMUP_TICKS:
			tick_samples_us.append(elapsed_us)
		for player_id in [1, 2]:
			var player := runner.world.get_player(player_id)
			if player == null:
				continue
			if player.research.is_empty():
				current_research_ticks[player_id] = 0
			else:
				current_research_ticks[player_id] = int(current_research_ticks[player_id]) + 1
				max_research_ticks[player_id] = maxi(int(max_research_ticks[player_id]), int(current_research_ticks[player_id]))
		while seen_event_count < runner.world.event_log.size():
			var event: Dictionary = runner.world.event_log[seen_event_count]
			seen_event_count += 1
			var event_type := str(event.get("type", ""))
			var player_id := int(event.get("player_id", -1))
			if player_id not in [1, 2]:
				continue
			match event_type:
				"RESOURCE_DEPOSITED":
					var resource_id := str(event.get("resource_id", ""))
					deposited[player_id][resource_id] = int(deposited[player_id].get(resource_id, 0)) + int(event.get("amount", 0))
				"UNIT_TRAINED":
					var unit_id := str(event.get("unit_id", ""))
					trained[player_id][unit_id] = int(trained[player_id].get(unit_id, 0)) + 1
				"BUILDING_COMPLETED":
					var building_id := str(event.get("definition_id", ""))
					completed_buildings[player_id][building_id] = int(completed_buildings[player_id].get(building_id, 0)) + 1
				"AGE_RESEARCHED":
					var age_id := str(event.get("age_id", ""))
					if age_id not in ages_reached[player_id]:
						ages_reached[player_id].append(age_id)
				"COMMAND_REJECTED":
					if str(event.get("command_type", "")) == "RESEARCH_TECH":
						research_rejections[player_id] = int(research_rejections[player_id]) + 1
		if runner.world.tick % CURVE_INTERVAL_TICKS == 0 and runner.world.match_phase != "ENDED":
			last_curve_tick = runner.world.tick
			_print_curve(runner, difficulty_id, seed, deposited, trained)
	if runner.world.tick != last_curve_tick:
		_print_curve(runner, difficulty_id, seed, deposited, trained)
	var ended := runner.world.match_phase == "ENDED"
	var final_tick := runner.world.tick
	var path_stats := runner.path_service.get_statistics()
	var tick_count := maxi(1, final_tick)
	var searches_per_tick := float(path_stats.get("total_searches", 0)) / float(tick_count)
	var deferred_count := int(path_stats.get("deferred", 0))
	var deferred_per_tick := float(deferred_count) / float(tick_count)
	var total_queries := maxi(1, int(path_stats.get("total_searches", 0)) + int(path_stats.get("cache_hits", 0)))
	var deferred_ratio := float(deferred_count) / float(total_queries)
	var p95_ms := float(_percentile_us(tick_samples_us, 0.95)) / 1000.0
	var p99_ms := float(_percentile_us(tick_samples_us, 0.99)) / 1000.0
	var max_ms := float(_percentile_us(tick_samples_us, 1.0)) / 1000.0
	var perf_gate := ended and searches_per_tick < 2.0 and deferred_per_tick < 0.1 and deferred_ratio < 0.05 and p95_ms < 40.0 and p99_ms < 50.0 and max_ms < 100.0
	var deadlock_one := int(max_research_ticks[1]) > max_allowed_research_ticks
	var deadlock_two := int(max_research_ticks[2]) > max_allowed_research_ticks
	var research_deadlock := deadlock_one or deadlock_two
	var first_attack := _first_attack_ticks(runner)
	var p1 := runner.world.get_player(1)
	var p2 := runner.world.get_player(2)
	var max_age_tier := _max_age_tier(registry)
	var both_max_age := p1 != null and p2 != null and _age_tier(registry, p1.age_id) == max_age_tier and _age_tier(registry, p2.age_id) == max_age_tier
	var within_time_limit := runner.world.match_time_limit_ticks > 0 and final_tick <= runner.world.match_time_limit_ticks
	var normal_gate := difficulty_id == "ai.normal" and both_max_age and within_time_limit and not research_deadlock and perf_gate
	print("MATRIX RESULT difficulty=%s seed=%d map=%s tick=%d phase=%s reason=%s winner=%d p1_age=%s p2_age=%s both_max_age=%s first_attack_p1=%d first_attack_p2=%d first_attack=%d profile_first_attack_tick=%d deadlock_p1=%s deadlock_p2=%s research_deadlock=%s max_research_ticks_p1=%d max_research_ticks_p2=%d research_rejections_p1=%d research_rejections_p2=%d searches_per_tick=%.3f deferred=%d deferred_per_tick=%.4f deferred_ratio=%.4f p95_ms=%.3f p99_ms=%.3f max_ms=%.3f perf_gate=%s p1d_normal_gate=%s final_hash=%s" % [
		difficulty_id,
		seed,
		map_id,
		final_tick,
		str(runner.world.match_phase),
		str(runner.world.match_end_reason),
		runner.world.winner_team_id,
		str(p1.age_id) if p1 != null else "missing",
		str(p2.age_id) if p2 != null else "missing",
		str(both_max_age),
		int(first_attack[1]),
		int(first_attack[2]),
		mini(int(first_attack[1]) if int(first_attack[1]) >= 0 else 999999, int(first_attack[2]) if int(first_attack[2]) >= 0 else 999999),
		int(profile.get("first_attack_tick", -1)),
		str(deadlock_one),
		str(deadlock_two),
		str(research_deadlock),
		int(max_research_ticks[1]),
		int(max_research_ticks[2]),
		int(research_rejections[1]),
		int(research_rejections[2]),
		searches_per_tick,
		deferred_count,
		deferred_per_tick,
		deferred_ratio,
		p95_ms,
		p99_ms,
		max_ms,
		str(perf_gate),
		str(normal_gate) if difficulty_id == "ai.normal" else "N/A",
		WarfireSnapshotSerializer.state_hash(runner.world),
	])
	for player_id in [1, 2]:
		_print_final(runner, difficulty_id, seed, player_id, ages_reached[player_id], deposited[player_id], trained[player_id], completed_buildings[player_id], max_research_ticks[player_id], max_allowed_research_ticks)
	output["ok"] = ended
	output["p1d_normal_gate"] = normal_gate
	return output


func _print_curve(runner: WarfireSimulationRunner, difficulty_id: String, seed: int, deposited: Dictionary, trained: Dictionary) -> void:
	for player_id in [1, 2]:
		var player := runner.world.get_player(player_id)
		if player == null:
			continue
		var army_count := _army_count(runner, player_id)
		var research_text := "none" if player.research.is_empty() else str(player.research)
		print("MATRIX CURVE difficulty=%s seed=%d tick=%d player=%d age=%s resources=%s gathered=%s trained=%s army=%d population=%d/%d research=%s" % [
			difficulty_id,
			seed,
			runner.world.tick,
			player_id,
			player.age_id,
			_format_map(player.resources),
			_format_map(deposited[player_id]),
			_format_map(trained[player_id]),
			army_count,
			runner.get_population_used(player_id),
			player.population_cap,
			research_text,
		])


func _print_final(runner: WarfireSimulationRunner, difficulty_id: String, seed: int, player_id: int, ages_reached: Array, deposited: Dictionary, trained: Dictionary, completed_buildings: Dictionary, max_research_ticks: int, max_allowed_research_ticks: int) -> void:
	var player := runner.world.get_player(player_id)
	if player == null:
		return
	var technology_ids := player.completed_technology_ids.duplicate()
	technology_ids.sort()
	var research_text := "none" if player.research.is_empty() else str(player.research)
	var buildings := _final_entity_counts(runner, player_id, WarfireEntityState.Kind.BUILDING)
	var units := _final_entity_counts(runner, player_id, WarfireEntityState.Kind.UNIT)
	print("MATRIX FINAL difficulty=%s seed=%d player=%d age=%s research=%s techs=%s ages_reached=%s buildings=%s completed_buildings=%s units=%s trained=%s resources=%s gathered=%s army=%d max_research_ticks=%d allowed_research_ticks=%d research_deadlock=%s" % [
		difficulty_id,
		seed,
		player_id,
		player.age_id,
		research_text,
		str(technology_ids),
		str(ages_reached),
		_format_map(buildings),
		_format_map(completed_buildings),
		_format_map(units),
		_format_map(trained),
		_format_map(player.resources),
		_format_map(deposited),
		_army_count(runner, player_id),
		max_research_ticks,
		max_allowed_research_ticks,
		str(max_research_ticks > max_allowed_research_ticks),
	])


func _first_attack_ticks(runner: WarfireSimulationRunner) -> Dictionary:
	var result := {1: -1, 2: -1}
	for record_value in runner.replay_recorder.commands:
		if not record_value is Dictionary:
			continue
		var record: Dictionary = record_value
		var command_value: Variant = record.get("command", {})
		if not command_value is Dictionary:
			continue
		var command: Dictionary = command_value
		var command_type := str(command.get("type", ""))
		if command_type != "ATTACK" and command_type != "ATTACK_MOVE":
			continue
		var player_id := int(command.get("player_id", 0))
		if not result.has(player_id):
			continue
		var tick := int(record.get("tick", 0))
		if int(result[player_id]) < 0 or tick < int(result[player_id]):
			result[player_id] = tick
	return result


func _final_entity_counts(runner: WarfireSimulationRunner, player_id: int, kind: WarfireEntityState.Kind) -> Dictionary:
	var counts: Dictionary = {}
	for entity_id in runner.world.entity_ids_sorted(kind):
		var entity := runner.world.get_entity(entity_id)
		if entity == null or entity.owner_id != player_id:
			continue
		var key := entity.definition_id
		if kind == WarfireEntityState.Kind.BUILDING and not entity.complete:
			key += "(building)"
		counts[key] = int(counts.get(key, 0)) + 1
	return counts


func _army_count(runner: WarfireSimulationRunner, player_id: int) -> int:
	var count := 0
	for entity_id in runner.world.entity_ids_sorted(WarfireEntityState.Kind.UNIT):
		var entity := runner.world.get_entity(entity_id)
		if entity != null and entity.owner_id == player_id and not entity.has_tag("tag.worker"):
			count += 1
	return count


func _format_map(value: Dictionary) -> String:
	var keys := value.keys()
	keys.sort_custom(func(a: Variant, b: Variant) -> bool: return str(a) < str(b))
	var parts := PackedStringArray()
	for key in keys:
		parts.append("%s:%s" % [str(key), str(value[key])])
	return "{" + ",".join(parts) + "}"


func _percentile_us(samples: Array[int], percentile: float) -> int:
	if samples.is_empty():
		return 0
	var sorted := samples.duplicate()
	sorted.sort()
	var index := int(ceil(float(sorted.size()) * percentile)) - 1
	return int(sorted[clampi(index, 0, sorted.size() - 1)])


func _max_research_duration(registry: WarfireContentRegistry) -> int:
	var longest := 0
	for age in registry.ages.values():
		longest = maxi(longest, int(age.get("upgrade_time_ticks", 0)))
	for technology in registry.technologies.values():
		longest = maxi(longest, int(technology.get("research_time_ticks", 0)))
	return longest


func _max_age_tier(registry: WarfireContentRegistry) -> int:
	var max_tier := 0
	for age in registry.ages.values():
		max_tier = maxi(max_tier, int(age.get("tier", 0)))
	return max_tier


func _age_tier(registry: WarfireContentRegistry, age_id: String) -> int:
	var age: Dictionary = registry.ages.get(age_id, {})
	return int(age.get("tier", 0))
