extends SceneTree

const FIXED_SEED := 20261213
const OLD_CATALOG_HASH := "sha256:0ba3248b5f54ce7976cf0eb8bec89c1d98b31a829e1e77156cdb1c6698bcc8fe"

var failures: Array[String] = []
var checks: int = 0


func _initialize() -> void:
	var registry := WarfireContentRegistry.new()
	var errors := registry.load_pack("res://data/content_packs/core.base/manifest.json")
	_check(errors.is_empty(), "content pack 0.2.1 loads")
	_check(str(registry.manifest.get("content_version", "")) == "0.2.1", "content version is 0.2.1")
	_check(registry.catalog_hash != OLD_CATALOG_HASH, "catalog hash rotated from 0.2.0")
	if not errors.is_empty():
		_finish()
		return

	var runner := WarfireSimulationRunner.new()
	var specs := [
		{"player_id": 1, "team_id": 1, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team1.slot1", "team_slot": 1},
		{"player_id": 2, "team_id": 2, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team2.slot1", "team_slot": 1},
	]
	errors = runner.start_match(registry, "map.warfire_crossroads", specs, FIXED_SEED)
	_check(errors.is_empty(), "fixed-seed crossroads match starts")
	_check(runner.world.match_time_limit_ticks == 12000, "1v1 time limit remains 12000 ticks")
	if not errors.is_empty():
		_finish()
		return

	var ai_profile: Dictionary = registry.ai_profiles.get("ai.normal", {})
	_check(not ai_profile.is_empty(), "ai.normal profile exists")
	var ai_one := WarfireSimpleAIController.new(runner, 1, 2)
	var ai_two := WarfireSimpleAIController.new(runner, 2, 1)
	ai_one.apply_profile(ai_profile)
	ai_two.apply_profile(ai_profile)
	_check(ai_one.prioritize_age_progression, "standard AI prioritizes age progression")
	_check(ai_one.minimum_defense_units == 6, "standard AI keeps minimum defense units")
	_check(ai_one.next_attack_tick >= 6000, "standard AI delays first attack")

	var ages_reached := {1: [], 2: []}
	var completed_buildings := {1: {}, 2: {}}
	var trained_units := {1: {}, 2: {}}
	var event_types: Dictionary = {}
	var seen_event_count := 0
	var current_research_ticks := {1: 0, 2: 0}
	var max_research_ticks := {1: 0, 2: 0}
	var max_allowed_research_ticks := _max_research_duration(registry) + 200
	var tick = 0
	for _step in range(1, runner.world.match_time_limit_ticks + 1):
		ai_one.update()
		ai_two.update()
		runner.step(1)
		tick = runner.world.tick
		for player_id in [1, 2]:
			var player := runner.world.get_player(player_id)
			if player.research.is_empty():
				current_research_ticks[player_id] = 0
			else:
				current_research_ticks[player_id] = int(current_research_ticks[player_id]) + 1
				max_research_ticks[player_id] = maxi(int(max_research_ticks[player_id]), int(current_research_ticks[player_id]))
		while seen_event_count < runner.world.event_log.size():
			var event: Dictionary = runner.world.event_log[seen_event_count]
			seen_event_count += 1
			var event_type := str(event.get("type", ""))
			event_types[event_type] = true
			var player_id := int(event.get("player_id", -1))
			if player_id not in [1, 2]:
				continue
			match event_type:
				"AGE_RESEARCHED":
					ages_reached[player_id].append(str(event.get("age_id", "")))
				"BUILDING_COMPLETED":
					completed_buildings[player_id][str(event.get("definition_id", ""))] = true
				"UNIT_TRAINED":
					var unit_id := str(event.get("unit_id", ""))
					trained_units[player_id][unit_id] = int(trained_units[player_id].get(unit_id, 0)) + 1
					if unit_id in ["unit.core.heavy_cavalry", "unit.core.siege_ram"]:
						var spawned := runner.world.get_entity(int(event.get("entity_id", 0)))
						_check(
							spawned != null and spawned.definition_id == unit_id and spawned.owner_id == player_id,
							"%s exists in authoritative state after UNIT_TRAINED" % unit_id
						)
		if runner.world.match_phase == "ENDED":
			break

	_check(runner.world.match_phase == "ENDED", "four-age match reaches an authoritative ending")
	_check(tick <= 12000, "four-age match ends within 12000 ticks")
	for player_id in [1, 2]:
		var player := runner.world.get_player(player_id)
		_check(player != null and player.age_id == "age.4", "player %d reaches age.4" % player_id)
		_check(player != null and player.research.is_empty(), "player %d has no stalled research" % player_id)
		for age_id in ["age.2", "age.3", "age.4"]:
			_check(age_id in ages_reached[player_id], "player %d emits AGE_RESEARCHED for %s" % [player_id, age_id])
		for building_id in ["building.core.stable", "building.core.siege_workshop"]:
			_check(bool(completed_buildings[player_id].get(building_id, false)), "player %d completes %s" % [player_id, building_id])
		for unit_id in ["unit.core.heavy_cavalry", "unit.core.siege_ram"]:
			_check(int(trained_units[player_id].get(unit_id, 0)) > 0, "player %d trains %s" % [player_id, unit_id])
		_check(int(max_research_ticks[player_id]) <= max_allowed_research_ticks, "player %d research does not deadlock" % player_id)

	for required_event in ["AGE_RESEARCHED", "TECH_RESEARCHED", "BUILDING_COMPLETED", "UNIT_TRAINED", "MATCH_END"]:
		_check(event_types.has(required_event), "event log contains %s" % required_event)

	var checkpoint_labels: Array[String] = []
	var has_building_completed := false
	var has_main_base_destroyed := false
	for checkpoint in runner.replay_recorder.checkpoints:
		var label := str(checkpoint.get("label", ""))
		checkpoint_labels.append(label)
		if label.begins_with("building_completed:"):
			has_building_completed = true
		if label == "main_base_destroyed":
			has_main_base_destroyed = true
	_check("match_start" in checkpoint_labels, "replay has match_start checkpoint")
	_check("age_researched:age.2" in checkpoint_labels, "replay has age.2 checkpoint")
	_check("age_researched:age.3" in checkpoint_labels, "replay has age.3 checkpoint")
	_check("age_researched:age.4" in checkpoint_labels, "replay has age.4 checkpoint")
	_check(has_building_completed, "replay has building completion checkpoint")
	_check(has_main_base_destroyed, "replay has main base destroyed checkpoint")
	_check("match_end" in checkpoint_labels, "replay has match_end checkpoint")

	var replay_data: Dictionary = runner.replay_recorder.to_dict()
	var playback := WarfireReplayPlayback.new()
	errors = playback.load_from_dict(replay_data, registry)
	_check(errors.is_empty(), "same-seed replay loads with current catalog")
	if errors.is_empty():
		var replay_checkpoint_errors := 0
		for checkpoint in playback.get_checkpoints():
			var target_tick := int(checkpoint.get("tick", 0))
			if target_tick > playback.get_world().tick:
				var step_errors := playback.advance_to_tick(target_tick)
				if not step_errors.is_empty():
					replay_checkpoint_errors += step_errors.size()
					for step_error in step_errors:
						failures.append("replay advance: " + str(step_error))
			_check(
				playback.state_hash() == str(checkpoint.get("state_hash", "")),
				"replay checkpoint hash matches at tick %d (%s)" % [target_tick, str(checkpoint.get("label", ""))]
			)
		_check(replay_checkpoint_errors == 0, "replay advances without command rejection")
		_check(
			playback.state_hash() == WarfireSnapshotSerializer.state_hash(runner.world),
			"same-seed command replay final hash matches live match"
		)

	var old_replay: Dictionary = replay_data.duplicate(true)
	old_replay["header"]["catalog_hash"] = OLD_CATALOG_HASH
	old_replay["header"]["content_version"] = "0.2.0"
	var old_playback := WarfireReplayPlayback.new()
	var old_errors := old_playback.load_from_dict(old_replay, registry)
	_check(not old_errors.is_empty(), "0.2.0 catalog replay is rejected")
	var mentions_rerecord := false
	for old_error in old_errors:
		if "re-record required" in str(old_error):
			mentions_rerecord = true
	_check(mentions_rerecord, "old catalog rejection asks for re-record")

	print("AGE PROGRESSION RESULT tick=%d winner=%d reason=%s ages=%s/%s final_hash=%s" % [
		runner.world.tick,
		runner.world.winner_team_id,
		runner.world.match_end_reason,
		runner.world.get_player(1).age_id,
		runner.world.get_player(2).age_id,
		WarfireSnapshotSerializer.state_hash(runner.world),
	])
	print("AGE PROGRESSION CHECKPOINTS count=%d labels=%s" % [checkpoint_labels.size(), str(checkpoint_labels)])
	_finish()


func _max_research_duration(registry: WarfireContentRegistry) -> int:
	var longest := 0
	for age in registry.ages.values():
		longest = maxi(longest, int(age.get("upgrade_time_ticks", 0)))
	for technology in registry.technologies.values():
		longest = maxi(longest, int(technology.get("research_time_ticks", 0)))
	return longest


func _check(condition: bool, label: String) -> void:
	checks += 1
	if not condition:
		failures.append(label)


func _finish() -> void:
	if failures.is_empty():
		print("AGE PROGRESSION TESTS PASSED: %d checks" % checks)
		quit(0)
	else:
		print("AGE PROGRESSION TESTS FAILED: %d/%d checks failed" % [failures.size(), checks])
		for failure in failures:
			print(" - ", failure)
		quit(1)
