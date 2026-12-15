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
	var clock_tick := 0
	var clock_accumulator := 0.0
	for _frame in range(60):
		var step := WarfireReplayController._step_playback_clock(
			clock_tick,
			playback.max_tick,
			clock_accumulator,
			1.0 / 120.0,
			1.0
		)
		clock_tick = int(step.get("target", clock_tick))
		clock_accumulator = float(step.get("accumulator", 0.0))
	_check(clock_tick == 10, "replay UI clock advances at 120 fps")
	_check(clock_accumulator < 1.0, "replay UI clock preserves fractional accumulator")
	var fast_tick := 0
	var fast_accumulator := 0.0
	for _frame in range(60):
		var fast_step := WarfireReplayController._step_playback_clock(
			fast_tick,
			playback.max_tick,
			fast_accumulator,
			1.0 / 120.0,
			4.0
		)
		fast_tick = int(fast_step.get("target", fast_tick))
		fast_accumulator = float(fast_step.get("accumulator", 0.0))
	_check(fast_tick == 40, "replay UI clock honors 4x speed at 120 fps")
	var clamped_step := WarfireReplayController._step_playback_clock(
		playback.max_tick - 1,
		playback.max_tick,
		0.9,
		0.1,
		4.0
	)
	_check(int(clamped_step.get("target", -1)) == playback.max_tick, "replay UI clock clamps to max tick")
	_check(float(clamped_step.get("accumulator", 1.0)) == 0.0, "replay UI clock resets accumulator at end")
	var old_replay := replay_data.duplicate(true)
	old_replay["header"]["catalog_hash"] = "sha256:0ba3248b5f54ce7976cf0eb8bec89c1d98b31a829e1e77156cdb1c6698bcc8fe"
	old_replay["header"]["content_version"] = "0.2.0"
	var old_playback := WarfireReplayPlayback.new()
	var old_errors := old_playback.load_from_dict(old_replay, registry)
	_check(not old_errors.is_empty(), "old content catalog replay is rejected")
	var mentions_rerecord := false
	for old_error in old_errors:
		if "re-record required" in old_error:
			mentions_rerecord = true
	_check(mentions_rerecord, "old content catalog rejection asks for re-record")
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
