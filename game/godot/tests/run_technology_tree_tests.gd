extends SceneTree

var failures: Array[String] = []
var checks: int = 0


func _initialize() -> void:
	var registry := WarfireContentRegistry.new()
	var errors := registry.load_pack("res://data/content_packs/core.base/manifest.json")
	_check(errors.is_empty(), "content pack loads: %s" % [errors])
	if not errors.is_empty():
		_finish()
		return

	_check(registry.technology_trees.size() == 1, "one technology tree loads")
	var civilization: Dictionary = registry.civilizations.get("civ.warfire", {})
	var tree := registry.get_civilization_technology_tree("civ.warfire")
	_check(str(civilization.get("technology_tree_id", "")) == "technology_tree.core.warfire", "civilization references the registered tree")
	_check(not tree.is_empty(), "civilization technology tree is available")

	var age_one_node := registry.get_technology_tree_node_for_age(tree, "age.1")
	var age_two_node := registry.get_technology_tree_node_for_age(tree, "age.2")
	_check(not age_one_node.is_empty() and not age_two_node.is_empty(), "tree covers both current ages")
	_check(registry.get_technology_ids_for_civilization_age("civ.warfire", "age.1").has("tech.core.improved_tools"), "age one technology is loaded from the tree")
	_check(registry.get_required_technology_ids_for_civilization_age("civ.warfire", "age.2").has("tech.core.improved_tools"), "age two declares its required technology")
	_check(registry.get_required_building_ids_for_civilization_age("civ.warfire", "age.2").has("building.core.barracks"), "age two declares its required building")
	_check(str(registry.get_next_age_for_civilization("civ.warfire", "age.1").get("id", "")) == "age.2", "tree resolves the next age")
	_check(registry.is_technology_in_civilization_tree("civ.warfire", "tech.core.improved_tools"), "registered technology is in the civilization tree")
	_check(not registry.is_technology_in_civilization_tree("civ.warfire", "tech.core.missing"), "missing technology is not in the civilization tree")

	var age_one_units := registry.get_unlocked_unit_ids_for_age("age.1")
	var age_two_units := registry.get_unlocked_unit_ids_for_age("age.2")
	_check(age_one_units.has("unit.core.swordsman") and not age_one_units.has("unit.core.spearman"), "age one unlocks only age one units")
	_check(age_two_units.has("unit.core.swordsman") and age_two_units.has("unit.core.spearman"), "age two unlocks are cumulative")

	var runner := WarfireSimulationRunner.new()
	var specs := [
		{"player_id": 1, "team_id": 1, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team1.slot1", "team_slot": 1},
		{"player_id": 2, "team_id": 2, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team2.slot1", "team_slot": 1},
	]
	errors = runner.start_match(registry, "map.warfire_crossroads", specs, 20261214)
	_check(errors.is_empty(), "technology tree test match starts: %s" % [errors])
	if errors.is_empty():
		_check_server_rules(runner, registry)
	_finish()


func _check_server_rules(runner: WarfireSimulationRunner, registry: WarfireContentRegistry) -> void:
	var player := runner.world.get_player(1)
	var base := _find_building(runner, 1, "tag.main_base")
	_check(player != null and base != null, "technology test player and base exist")
	if player == null or base == null:
		return
	player.resources = {"resource.food": 10000, "resource.wood": 10000, "resource.gold": 10000}

	registry.technologies["tech.test.outside_tree"] = {
		"id": "tech.test.outside_tree",
		"schema_version": 1,
		"content_version": "0.1.0",
		"name_key": "technology.test.outside_tree.name",
		"description_key": "technology.test.outside_tree.description",
		"cost": {},
		"research_time_ticks": 1,
		"prerequisite_ids": [],
		"effects": [],
		"age_id": "age.1",
	}
	var outside_result := runner.submit_command(1, "RESEARCH_TECH", {"building_id": base.entity_id, "technology_id": "tech.test.outside_tree"})
	runner.step(1)
	_check(bool(outside_result.get("accepted", false)), "outside-tree research enters authoritative validation")
	_check(_last_rejection_reason(runner, "RESEARCH_TECH") == "RESEARCH_NOT_IN_TREE", "authoritative validation rejects outside-tree technology")
	registry.technologies.erase("tech.test.outside_tree")

	player.completed_technology_ids.append("tech.core.improved_tools")
	var missing_building := runner.submit_command(1, "RESEARCH_TECH", {"building_id": base.entity_id, "technology_id": "age.2"})
	runner.step(1)
	_check(bool(missing_building.get("accepted", false)), "age research without barracks enters authoritative validation")
	_check(_last_rejection_reason(runner, "RESEARCH_TECH") == "RESEARCH_PREREQUISITE_MISSING", "age research requires the declared barracks")

	var barracks_cell := runner._find_free_building_anchor(base.cell, "building.core.barracks", 10, 1)
	_check(barracks_cell != WarfireSimulationRunner.INVALID_CELL, "technology test barracks placement found")
	if barracks_cell == WarfireSimulationRunner.INVALID_CELL:
		return
	runner.spawn_building(1, "building.core.barracks", barracks_cell, true)
	var age_result := runner.submit_command(1, "RESEARCH_TECH", {"building_id": base.entity_id, "technology_id": "age.2"})
	runner.step(1)
	_check(bool(age_result.get("accepted", false)), "age research with prerequisites is accepted")
	_check(str(player.research.get("id", "")) == "age.2", "declared prerequisites allow age two research")


func _find_building(runner: WarfireSimulationRunner, player_id: int, tag: String) -> WarfireEntityState:
	for entity_id in runner.world.entity_ids_sorted(WarfireEntityState.Kind.BUILDING):
		var entity := runner.world.get_entity(entity_id)
		if entity.owner_id == player_id and entity.has_tag(tag):
			return entity
	return null


func _last_rejection_reason(runner: WarfireSimulationRunner, command_type: String) -> String:
	for index in range(runner.world.event_log.size() - 1, -1, -1):
		var event: Dictionary = runner.world.event_log[index]
		if str(event.get("type", "")) == "COMMAND_REJECTED" and str(event.get("command_type", "")) == command_type:
			return str(event.get("reason", ""))
	return ""


func _check(condition: bool, label: String) -> void:
	checks += 1
	if not condition:
		failures.append(label)


func _finish() -> void:
	if failures.is_empty():
		print("TECHNOLOGY TREE TESTS PASSED: %d checks" % checks)
		quit(0)
	else:
		print("TECHNOLOGY TREE TESTS FAILED: %d/%d checks failed" % [failures.size(), checks])
		for failure in failures:
			print(" - " + failure)
		quit(1)
