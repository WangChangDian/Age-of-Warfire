extends SceneTree

var failures: Array[String] = []
var checks: int = 0


func _initialize() -> void:
	var registry := WarfireContentRegistry.new()
	var errors := registry.load_pack("res://data/content_packs/core.base/manifest.json")
	_check(errors.is_empty(), "content pack loads")
	var runner := WarfireSimulationRunner.new()
	var specs := [
		{"player_id": 1, "team_id": 1, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team1.slot1", "team_slot": 1},
		{"player_id": 2, "team_id": 2, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team2.slot1", "team_slot": 1},
	]
	errors = runner.start_match(registry, "map.warfire_crossroads", specs, 98765)
	_check(errors.is_empty(), "match starts")
	var view := WarfireSnapshotFilter.for_player(runner.world, registry, 1)
	var own_ids: Dictionary = {}
	var visible_entity_ids: Dictionary = {}
	for entity in view.get("entities", []):
		visible_entity_ids[int(entity.get("entity_id", 0))] = true
		if int(entity.get("owner_id", -1)) == 1:
			own_ids[int(entity.get("entity_id", 0))] = true
	_check(not own_ids.is_empty(), "filtered snapshot includes own entities")
	var own_entity_count := 0
	for entity_id in runner.world.entity_ids_sorted():
		var entity := runner.world.get_entity(entity_id)
		if entity.owner_id == 1:
			own_entity_count += 1
	_check(own_ids.size() == own_entity_count, "filtered snapshot includes every own entity")
	var enemy_base_visible := false
	for entity_id in runner.world.entity_ids_sorted(WarfireEntityState.Kind.BUILDING):
		var building := runner.world.get_entity(entity_id)
		if building.owner_id == 2 and building.has_tag("tag.main_base") and visible_entity_ids.has(entity_id):
			enemy_base_visible = true
	_check(not enemy_base_visible, "enemy main base is hidden outside vision")
	var enemy_player_view: Dictionary = {}
	for player in view.get("players", []):
		if int(player.get("player_id", 0)) == 2:
			enemy_player_view = player
	_check(not enemy_player_view.has("resources"), "enemy resource state is not leaked")

	var spectator_view := WarfireSnapshotFilter.for_spectator(runner.world)
	_check(str(spectator_view.get("viewer_role", "")) == "SPECTATOR", "spectator view identifies spectator role")
	_check(int(spectator_view.get("viewer_player_id", -1)) == 0, "spectator view has no player identity")
	_check((spectator_view.get("players", []) as Array).size() == 2, "spectator view includes both players")
	var spectator_player_views: Dictionary = {}
	for player in spectator_view.get("players", []):
		spectator_player_views[int(player.get("player_id", 0))] = player
	_check(spectator_player_views.get(1, {}).has("resources"), "spectator view includes team one resources")
	_check(spectator_player_views.get(2, {}).has("resources"), "spectator view includes team two resources")
	_check((spectator_view.get("entities", []) as Array).size() == runner.world.entity_ids_sorted().size(), "spectator view includes every authoritative entity")

	var applied_result := WarfireRemoteSnapshotApplier.from_snapshot(view, registry.catalog_hash, runner.world.map_id)
	_check(bool(applied_result.get("ok", false)), "snapshot applier accepts authoritative view")
	var applied_world: WarfireWorldState = applied_result.get("world") as WarfireWorldState
	_check(applied_world != null and applied_world.tick == view.get("tick", -1), "snapshot applier restores tick")
	_check(applied_world != null and applied_world.get_player(1) != null, "snapshot applier restores viewer player")
	_check(applied_world != null and applied_world.get_entity(1) != null, "snapshot applier restores visible entities")
	var tampered_catalog := view.duplicate(true)
	tampered_catalog["catalog_hash"] = "sha256:bad"
	_check(WarfireRemoteSnapshotApplier.from_snapshot(tampered_catalog, registry.catalog_hash, runner.world.map_id).get("error", "") == "CATALOG_HASH_MISMATCH", "snapshot applier rejects catalog mismatch")

	_finish()


func _check(condition: bool, message: String) -> void:
	checks += 1
	if not condition:
		failures.append(message)


func _finish() -> void:
	if failures.is_empty():
		print("NETWORK SNAPSHOT TESTS PASSED: %d checks" % checks)
		quit(0)
	else:
		print("NETWORK SNAPSHOT TESTS FAILED: %d/%d checks failed" % [failures.size(), checks])
		for failure in failures:
			print(" - ", failure)
		quit(1)
