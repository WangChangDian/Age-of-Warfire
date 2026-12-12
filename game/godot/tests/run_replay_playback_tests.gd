extends SceneTree

var failures: Array[String] = []
var checks: int = 0


func _initialize() -> void:
	var registry := WarfireContentRegistry.new()
	var errors := registry.load_pack("res://data/content_packs/core.base/manifest.json")
	_check(errors.is_empty(), "content pack loads")
	var source := WarfireSimulationRunner.new()
	var specs := [
		{"player_id": 1, "team_id": 1, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team1.slot1", "team_slot": 1},
		{"player_id": 2, "team_id": 2, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team2.slot1", "team_slot": 1},
	]
	errors = source.start_match(registry, "map.warfire_crossroads", specs, 424242)
	_check(errors.is_empty(), "source match starts")
	var worker_id := 0
	for entity_id in source.world.entity_ids_sorted(WarfireEntityState.Kind.UNIT):
		var entity := source.world.get_entity(entity_id)
		if entity.owner_id == 1 and entity.has_tag("tag.worker"):
			worker_id = entity_id
			break
	_check(worker_id > 0, "source worker exists")
	var result := source.submit_command(1, "MOVE", {"unit_ids": [worker_id], "target_cell": [18, 18]})
	_check(bool(result.get("accepted", false)), "source command accepted")
	source.step(80)
	source.replay_recorder.record_checkpoint(source.world, "after_move")
	var replay_data := source.replay_recorder.to_dict()
	var playback := WarfireReplayPlayback.new()
	errors = playback.load_from_dict(replay_data, registry)
	_check(errors.is_empty(), "replay loads")
	var checkpoint: Dictionary = playback.get_checkpoints().back()
	var checkpoint_tick := int(checkpoint.get("tick", 0))
	errors = playback.seek_to_tick(checkpoint_tick)
	_check(errors.is_empty(), "replay seek succeeds")
	_check(playback.state_hash() == checkpoint.get("state_hash", ""), "replay seek matches checkpoint hash")
	errors = playback.seek_to_tick(0)
	_check(errors.is_empty() and playback.get_world().tick == 0, "replay can seek back to start")
	_finish()


func _check(condition: bool, message: String) -> void:
	checks += 1
	if not condition:
		failures.append(message)


func _finish() -> void:
	if failures.is_empty():
		print("REPLAY PLAYBACK TESTS PASSED: %d checks" % checks)
		quit(0)
	else:
		print("REPLAY PLAYBACK TESTS FAILED: %d/%d checks failed" % [failures.size(), checks])
		for failure in failures:
			print(" - ", failure)
		quit(1)
