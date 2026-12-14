extends SceneTree

var checks: int = 0
var failures: Array[String] = []


func _initialize() -> void:
	var registry := WarfireContentRegistry.new()
	var errors := registry.load_pack("res://data/content_packs/core.base/manifest.json")
	_check(errors.is_empty(), "content pack loads")
	var profile: Dictionary = registry.balance_profiles.get("balance.4v4.prototype", {})
	var one_v_one_profile: Dictionary = registry.balance_profiles.get("balance.1v1.prototype", {})
	var expected_team_limit := int(one_v_one_profile.get("match_time_limit_ticks", -1))
	var expected_large_team_limit := int(profile.get("match_time_limit_ticks", -1))
	_check(expected_team_limit == 12000, "1v1 balance profile supplies the P1-D time limit")
	_check(expected_large_team_limit == 18000, "4v4 balance profile supplies the P1-D time limit")
	_check(int(profile.get("military_unit_values", {}).get("unit.core.swordsman", -1)) == 100, "balance profile supplies military value")

	var hp_runner := _new_match(registry)
	_check(hp_runner.world.match_time_limit_ticks == expected_large_team_limit, "match loads time limit from balance profile")
	hp_runner.world.match_time_limit_ticks = 1
	var hp_teams := _team_players(hp_runner)
	_set_base_hp(hp_runner, hp_teams[1][0], 0.75)
	_set_base_hp(hp_runner, hp_teams[1][1], 0.75)
	_set_base_hp(hp_runner, hp_teams[2][0], 0.25)
	_set_base_hp(hp_runner, hp_teams[2][1], 0.25)
	hp_runner.step(1)
	_check(hp_runner.world.match_phase == "ENDED", "time limit ends the match")
	_check(hp_runner.world.winner_team_id == 1, "base health ratio breaks equal base count")
	_check(hp_runner.world.match_end_reason == "TIME_LIMIT", "time limit reason is recorded")

	var base_runner := _new_match(registry)
	base_runner.world.match_time_limit_ticks = 1
	var base_teams := _team_players(base_runner)
	_remove_main_base(base_runner, base_teams[1][0])
	base_runner.step(1)
	_check(base_runner.world.winner_team_id == 2, "surviving main base count breaks tie first")

	var military_runner := _new_match(registry)
	military_runner.world.match_time_limit_ticks = 1
	var military_teams := _team_players(military_runner)
	var team_one_sword := military_runner.spawn_unit(military_teams[1][0], "unit.core.swordsman", _free_cell(military_runner))
	var team_two_sword := military_runner.spawn_unit(military_teams[2][0], "unit.core.swordsman", _free_cell(military_runner))
	military_runner.spawn_unit(military_teams[2][1], "unit.core.swordsman", _free_cell(military_runner))
	_check(team_one_sword > 0 and team_two_sword > 0, "military units spawn for tie-break")
	military_runner.step(1)
	_check(military_runner.world.winner_team_id == 2, "military unit value breaks base tie")

	var draw_runner := _new_match(registry)
	draw_runner.world.match_time_limit_ticks = 1
	draw_runner.step(1)
	_check(draw_runner.world.match_phase == "ENDED", "equal metrics end in draw")
	_check(draw_runner.world.winner_team_id == -1, "equal metrics produce draw winner")
	_check(draw_runner.world.match_end_reason == "TIME_LIMIT", "draw records time limit reason")
	_check(_has_event(draw_runner, "TIME_LIMIT_EVALUATED"), "time limit metrics are recorded")
	var view := WarfireSnapshotFilter.for_player(draw_runner.world, registry, 1)
	_check(int(view.get("match_time_limit_ticks", 0)) == 1, "snapshot carries time limit")
	_check(str(view.get("match_end_reason", "")) == "TIME_LIMIT", "snapshot carries match end reason")
	var applied := WarfireRemoteSnapshotApplier.from_snapshot(view, registry.catalog_hash, draw_runner.world.map_id)
	_check(bool(applied.get("ok", false)), "time-limit snapshot applies")
	var applied_world: WarfireWorldState = applied.get("world")
	_check(applied_world != null and applied_world.match_time_limit_ticks == 1, "snapshot applier restores time limit")
	_check(applied_world != null and applied_world.match_end_reason == "TIME_LIMIT", "snapshot applier restores end reason")
	_finish()


func _new_match(registry: WarfireContentRegistry) -> WarfireSimulationRunner:
	var runner := WarfireSimulationRunner.new()
	var specs := [
		{"player_id": 1, "team_id": 1, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team1.slot1", "team_slot": 1},
		{"player_id": 2, "team_id": 1, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team1.slot2", "team_slot": 2},
		{"player_id": 3, "team_id": 2, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team2.slot1", "team_slot": 1},
		{"player_id": 4, "team_id": 2, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team2.slot2", "team_slot": 2},
	]
	var errors := runner.start_match(registry, "map.warfire_grand_frontier", specs, 20261213)
	_check(errors.is_empty(), "time-limit match starts")
	return runner


func _team_players(runner: WarfireSimulationRunner) -> Dictionary:
	var result := {1: [], 2: []}
	for player_id in runner.world.player_ids_sorted():
		var player := runner.world.get_player(player_id)
		if result.has(player.team_id):
			result[player.team_id].append(player_id)
	return result


func _set_base_hp(runner: WarfireSimulationRunner, player_id: int, ratio: float) -> void:
	var base := _main_base(runner, player_id)
	if base != null:
		base.hp = maxi(1, int(round(float(base.max_hp) * ratio)))


func _remove_main_base(runner: WarfireSimulationRunner, player_id: int) -> void:
	var base := _main_base(runner, player_id)
	if base != null:
		runner.world.remove_entity(base.entity_id)
	runner.world.get_player(player_id).base_destroyed = true


func _main_base(runner: WarfireSimulationRunner, player_id: int) -> WarfireEntityState:
	for entity_id in runner.world.entity_ids_sorted(WarfireEntityState.Kind.BUILDING):
		var entity := runner.world.get_entity(entity_id)
		if entity.owner_id == player_id and entity.has_tag("tag.main_base"):
			return entity
	return null


func _free_cell(runner: WarfireSimulationRunner) -> Vector2i:
	for y in range(runner.map_state.size_cells.y):
		for x in range(runner.map_state.size_cells.x):
			var cell := Vector2i(x, y)
			if runner.map_state.is_static_walkable(cell) and runner.world.get_entity(0) == null:
				return cell
	return Vector2i.ZERO


func _has_event(runner: WarfireSimulationRunner, event_type: String) -> bool:
	for event in runner.world.event_log:
		if str(event.get("type", "")) == event_type:
			return true
	return false


func _check(condition: bool, message: String) -> void:
	checks += 1
	if not condition:
		failures.append(message)


func _finish() -> void:
	if failures.is_empty():
		print("TIME LIMIT TESTS PASSED: %d checks" % checks)
		quit(0)
	else:
		print("TIME LIMIT TESTS FAILED: %d/%d checks failed" % [failures.size(), checks])
		for failure in failures:
			print(" - ", failure)
		quit(1)
