extends SceneTree

const AudioManager = preload("res://scripts/audio/audio_manager.gd")
const REPLAY_PATH := "user://replay_ui_sprint_test.json"
const REGISTRY_MANIFEST := "res://data/content_packs/core.base/manifest.json"

var checks: int = 0
var failures: Array[String] = []
var _previous_replay_path := ""
var _audio_settings_abs := ""
var _had_previous_audio_settings := false
var _previous_audio_settings := ""


func _initialize() -> void:
	call_deferred("_run")


func _run() -> void:
	_previous_replay_path = OS.get_environment("WARFIRE_REPLAY_PATH")
	var registry := WarfireContentRegistry.new()
	var errors := registry.load_pack(REGISTRY_MANIFEST)
	_check(errors.is_empty(), "content pack loads")
	var source := WarfireSimulationRunner.new()
	var specs := [
		{"player_id": 1, "team_id": 1, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team1.slot1", "team_slot": 1},
		{"player_id": 2, "team_id": 2, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team2.slot1", "team_slot": 1},
	]
	errors = source.start_match(registry, "map.warfire_crossroads", specs, 20261217)
	_check(errors.is_empty(), "source match starts")
	var worker_id := 0
	for entity_id in source.world.entity_ids_sorted(WarfireEntityState.Kind.UNIT):
		var entity := source.world.get_entity(entity_id)
		if entity.owner_id == 1 and entity.has_tag("tag.worker"):
			worker_id = entity_id
			break
	_check(worker_id > 0, "source worker exists")
	if worker_id > 0:
		var move_result := source.submit_command(1, "MOVE", {"unit_ids": [worker_id], "target_cell": [18, 18]})
		_check(bool(move_result.get("accepted", false)), "source move is accepted")
	source.step(80)
	source.replay_recorder.record_checkpoint(source.world, "after_move")
	source.step(80)
	var file := FileAccess.open(REPLAY_PATH, FileAccess.WRITE)
	_check(file != null, "replay fixture writes")
	if file != null:
		file.store_string(JSON.stringify(source.replay_recorder.to_dict(), "", true))
		file.close()
	_backup_audio_settings()
	var muted_settings := AudioManager.default_settings()
	muted_settings["master"] = 0.4
	muted_settings["muted"] = true
	AudioManager.save_settings(muted_settings)
	AudioManager.apply_settings(muted_settings)
	OS.set_environment("WARFIRE_REPLAY_PATH", REPLAY_PATH)
	OS.set_environment("WARFIRE_REPLAY_QA", "")
	change_scene_to_file("res://scenes/game/Replay.tscn")
	for _frame in range(6):
		await process_frame
	var replay := current_scene as WarfireReplayController
	_check(replay != null, "replay scene instantiates")
	if replay != null:
		_check(AudioServer.is_bus_mute(0), "replay startup preserves saved user mute")
		_check(absf(AudioServer.get_bus_volume_db(0) - linear_to_db(0.4)) < 0.1, "replay startup applies saved audio volume")
		_check(replay.top_panel != null and replay.bottom_panel != null and replay.minimap_panel != null, "replay uses unified top, bottom and minimap cards")
		_check(replay.timeline_ruler != null and replay.seek_slider != null, "replay exposes checkpoint ruler and seek slider")
		_check(replay.checkpoint_strip != null and replay.checkpoint_strip.get_child_count() > 0, "replay labels key checkpoints")
		_check(replay.play_button.text == "播放" and replay.speed_button.text == "1×", "replay controls start from defaults")
		replay._cycle_speed()
		_check(replay.speed_button.text == "2×", "replay speed cycles to 2x")
		replay._cycle_speed()
		_check(replay.speed_button.text == "4×", "replay speed cycles to 4x")
		replay._cycle_speed()
		_check(replay.speed_button.text == "1×", "replay speed wraps back to 1x")
		replay._toggle_play()
		_check(replay._playing and replay.play_button.text == "暂停", "replay play toggles to pause label")
		replay._playing = false
		replay._update_play_button()
		var midpoint := int(replay.playback.max_tick / 2)
		var seek_errors := replay.playback.seek_to_tick(midpoint)
		replay._sync_simulation()
		replay._refresh()
		_check(seek_errors.is_empty() and replay.simulation.world.tick == midpoint, "replay seek updates authoritative simulation")
		_check(replay.tick_label.text.contains(str(midpoint)) and replay.time_label.text.contains(":"), "replay HUD reflects seeked tick and time")
		var end_errors := replay.playback.seek_to_tick(replay.playback.max_tick)
		replay._sync_simulation()
		replay._refresh()
		replay._toggle_play()
		_check(end_errors.is_empty() and replay.simulation.world.tick == 0, "play at replay end restarts from tick zero")
		replay._playing = false
	OS.set_environment("WARFIRE_REPLAY_PATH", _previous_replay_path)
	OS.set_environment("WARFIRE_REPLAY_QA", "")
	if FileAccess.file_exists(REPLAY_PATH):
		DirAccess.remove_absolute(ProjectSettings.globalize_path(REPLAY_PATH))
	_restore_audio_settings()
	AudioManager.shutdown_runtime_for_tests()
	_finish()


func _backup_audio_settings() -> void:
	_audio_settings_abs = ProjectSettings.globalize_path(AudioManager.SETTINGS_PATH)
	_had_previous_audio_settings = FileAccess.file_exists(AudioManager.SETTINGS_PATH)
	if _had_previous_audio_settings:
		_previous_audio_settings = FileAccess.get_file_as_string(AudioManager.SETTINGS_PATH)


func _restore_audio_settings() -> void:
	if _had_previous_audio_settings:
		var file := FileAccess.open(AudioManager.SETTINGS_PATH, FileAccess.WRITE)
		if file != null:
			file.store_string(_previous_audio_settings)
			file.close()
	elif not _audio_settings_abs.is_empty():
		DirAccess.remove_absolute(_audio_settings_abs)
	AudioManager.apply_settings()


func _check(condition: bool, message: String) -> void:
	checks += 1
	if not condition:
		failures.append(message)


func _finish() -> void:
	if failures.is_empty():
		print("REPLAY UI TESTS PASSED: %d checks" % checks)
		quit(0)
	else:
		for failure in failures:
			print("REPLAY UI TEST FAILED: %s" % failure)
		print("REPLAY UI TESTS FAILED: %d/%d checks failed" % [failures.size(), checks])
		quit(1)
