extends SceneTree

const MAP_ID := "map.warfire_grand_frontier"
var failures: Array[String] = []
var checks: int = 0


func _initialize() -> void:
	var registry := WarfireContentRegistry.new()
	var errors := registry.load_pack("res://data/content_packs/core.base/manifest.json")
	_check(errors.is_empty(), "content pack loads")
	var specs: Array = []
	for team_id in range(1, 3):
		for team_slot in range(1, 5):
			var simulation_id := (team_id - 1) * 4 + team_slot
			specs.append({
				"player_id": simulation_id,
				"team_id": team_id,
				"civilization_id": "civ.warfire",
				"spawn_id": "spawn.warfire.team%d.slot%d" % [team_id, team_slot],
				"team_slot": team_slot,
			})
	var runner := WarfireSimulationRunner.new()
	errors = runner.start_match(registry, MAP_ID, specs, 20261214)
	_check(errors.is_empty(), "8-player match starts")
	_check(runner.world.players.size() == 8, "eight players registered")
	_check(runner.world.entity_ids_sorted(WarfireEntityState.Kind.BUILDING).size() == 8, "eight main bases spawn")
	_check(runner.world.entity_ids_sorted(WarfireEntityState.Kind.RESOURCE).size() == 40, "forty resource nodes spawn")
	_check(runner.map_state.size_cells == Vector2i(64, 64), "64x64 logical map")
	var base_one := _find_base(runner, 1)
	var base_five := _find_base(runner, 5)
	_check(base_one != null and base_five != null, "both teams have a main base")
	if base_one != null and base_five != null:
		var start := base_one.cell + Vector2i(-1, 1)
		var target := base_five.cell + Vector2i(-1, 1)
		var path := runner.path_service.find_path(runner.world, start, target)
		_check(not path.is_empty(), "team bases are path-connected")
	for player_id in range(1, 9):
		_check(runner.world.get_player(player_id) != null, "player %d exists" % player_id)
		_check(_find_base(runner, player_id) != null, "player %d base exists" % player_id)
	_finish()


func _find_base(runner: WarfireSimulationRunner, player_id: int) -> WarfireEntityState:
	for entity_id in runner.world.entity_ids_sorted(WarfireEntityState.Kind.BUILDING):
		var entity := runner.world.get_entity(entity_id)
		if entity.owner_id == player_id and entity.has_tag("tag.main_base"):
			return entity
	return null


func _check(condition: bool, message: String) -> void:
	checks += 1
	if not condition:
		failures.append(message)


func _finish() -> void:
	if failures.is_empty():
		print("GRAND FRONTIER TESTS PASSED: %d checks" % checks)
		quit(0)
	else:
		print("GRAND FRONTIER TESTS FAILED: %d/%d checks failed" % [failures.size(), checks])
		for failure in failures:
			print(" - ", failure)
		quit(1)
