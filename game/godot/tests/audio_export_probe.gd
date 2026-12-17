extends SceneTree

const AudioManager = preload("res://scripts/audio/audio_manager.gd")

var checks: int = 0
var failures: Array[String] = []


func _initialize() -> void:
	call_deferred("_run")


func _run() -> void:
	AudioManager.ensure_buses()
	var manifest_raw: Variant = JSON.parse_string(FileAccess.get_file_as_string(AudioManager.MANIFEST_PATH))
	_check(manifest_raw is Dictionary, "exported audio manifest loads")
	if not manifest_raw is Dictionary:
		_finish()
		return
	var manifest := manifest_raw as Dictionary
	_check(str(manifest.get("mix_profile", "")) == "warfire_audio_mix_v3", "exported pack carries calibrated mix profile v3")
	var mix_targets: Dictionary = manifest.get("mix_targets", {})
	_check(is_equal_approx(float(mix_targets.get("loop_min_duration_seconds", 0.0)), 32.0), "exported pack requires 32-second loops")
	_check(int(mix_targets.get("loop_seam_max_sample_delta", 0)) == 128, "exported pack records seam tolerance")
	var assets: Array = manifest.get("assets", [])
	var event_map: Dictionary = manifest.get("event_map", {})
	_check(assets.size() == 28, "exported pack contains 28 audio assets")
	_check(event_map.size() == 29, "exported pack maps 29 stable audio events")
	_check(AudioManager.event_ids().size() == 29, "runtime audio event table matches exported contract")
	for raw_asset in assets:
		if not raw_asset is Dictionary:
			_check(false, "audio manifest asset entry is typed")
			continue
		var asset := raw_asset as Dictionary
		var asset_id := str(asset.get("audio_asset_id", ""))
		var file_path := str(asset.get("file", ""))
		var is_loop := bool(asset.get("loop", false))
		var expected_duration := float(asset.get("duration_seconds", 0.0))
		_check(ResourceLoader.exists(file_path), "exported resource exists: %s" % asset_id)
		var resource: Variant = load(file_path) if ResourceLoader.exists(file_path) else null
		_check(resource is AudioStreamWAV, "exported resource loads as AudioStreamWAV: %s" % asset_id)
		var stream: AudioStream = AudioManager._load_stream(file_path, is_loop)
		_check(stream != null and stream is AudioStreamWAV, "runtime stream loader returns exported audio: %s" % asset_id)
		if stream is AudioStreamWAV:
			var wav := stream as AudioStreamWAV
			_check(absf(wav.get_length() - expected_duration) <= 0.05, "exported stream length matches manifest: %s" % asset_id)
			_check(wav.mix_rate == 22050 and not wav.stereo, "exported stream keeps mono 22050 Hz: %s" % asset_id)
			_check(wav.format >= 0 and wav.format <= 3, "exported stream has a valid decoded format: %s" % asset_id)
			_check(wav.data.size() > 0, "exported stream carries decoded sample bytes: %s" % asset_id)
			if is_loop:
				_check(wav.loop_mode == AudioStreamWAV.LOOP_FORWARD, "exported loop enables forward mode: %s" % asset_id)
				_check(wav.loop_begin == 0 and wav.loop_end >= 705600, "exported loop covers the full 32-second stream: %s" % asset_id)
				_check(float(asset.get("duration_seconds", 0.0)) >= 32.0, "exported loop duration is at least 32 seconds: %s" % asset_id)
				_check(int(asset.get("loop_seam_sample_delta", -1)) >= 0 and int(asset.get("loop_seam_sample_delta", -1)) <= int(mix_targets.get("loop_seam_max_sample_delta", 0)), "exported loop records calibrated seam delta: %s" % asset_id)
	var mapped_events := AudioManager.event_map()
	_check(mapped_events.size() == 29, "runtime manifest loader maps all exported events")
	for event_id in event_map:
		var mapped_asset := str(mapped_events.get(str(event_id), ""))
		_check(not mapped_asset.is_empty(), "runtime event has a mapped asset: %s" % str(event_id))
	AudioManager.apply_settings(AudioManager.default_settings())
	var context := Node.new()
	context.name = "AudioExportProbeContext"
	root.add_child(context)
	await process_frame
	var orphan := Node.new()
	orphan.name = AudioManager.POOL_NODE_NAME
	AudioManager._pool_root = orphan
	var click_result := AudioManager.play_event("audio.ui.click", context, {"bypass_cooldown": true})
	_check(bool(click_result.get("ok", false)) and str(click_result.get("bus", "")) == "SFX", "exported UI event recovers an orphaned pool and reaches SFX")
	_check(AudioManager._pool_root != orphan and AudioManager._pool_root.is_inside_tree(), "exported audio pool is attached to the live scene context")
	var recovered_index := int(click_result.get("player_index", -1))
	_check(recovered_index >= 0 and recovered_index < AudioManager._sfx_players.size(), "recovered exported pool reports a player index")
	if recovered_index >= 0 and recovered_index < AudioManager._sfx_players.size():
		var recovered_player := AudioManager._sfx_players[recovered_index] as AudioStreamPlayer
		_check(recovered_player != null and recovered_player.is_inside_tree() and recovered_player.playing, "recovered exported pool starts playback")
	if is_instance_valid(orphan):
		orphan.free()
	await process_frame
	_check(AudioManager._pool_root != null and AudioManager._pool_root.is_inside_tree() and AudioManager._pool_root.get_parent() == root, "exported audio pool reparents to root after scene setup")
	var loop_result := AudioManager.play_loop_event("audio.music.lobby", root)
	_check(bool(loop_result.get("ok", false)) and AudioManager.is_loop_playing("audio.music.lobby"), "exported lobby loop reaches the Music player pool")
	await _verify_decoded_output_capture()
	AudioManager.stop_all_loops()
	AudioManager.reset_playback_state_for_tests()
	AudioManager.shutdown_runtime_for_tests()
	context.queue_free()
	await process_frame
	_finish()


func _verify_decoded_output_capture() -> void:
	var bus_name := "AudioExportProbeBus"
	var bus_index := AudioServer.get_bus_index(bus_name)
	if bus_index == -1:
		AudioServer.add_bus()
		bus_index = AudioServer.bus_count - 1
		AudioServer.set_bus_name(bus_index, bus_name)
		AudioServer.set_bus_send(bus_index, "Master")
	AudioServer.set_bus_mute(bus_index, false)
	AudioServer.set_bus_volume_db(bus_index, 0.0)
	var capture := AudioEffectCapture.new()
	capture.buffer_length = 1.0
	AudioServer.add_bus_effect(bus_index, capture)
	var probes := [
		["res://assets/audio/ui_click.wav", false, 0.25, "click"],
		["res://assets/audio/lobby_music.wav", true, 0.25, "loop"],
	]
	for probe in probes:
		var stream: AudioStream = AudioManager._load_stream(str(probe[0]), bool(probe[1]))
		if stream == null:
			_check(false, "capture probe stream available: %s" % str(probe[3]))
			continue
		var player := AudioStreamPlayer.new()
		player.bus = bus_name
		player.stream = stream
		root.add_child(player)
		player.play()
		await create_timer(float(probe[2]), true, false, true).timeout
		var frames := capture.get_buffer(capture.get_frames_available())
		var peak := 0.0
		var non_zero := 0
		for frame in frames:
			var value := maxf(absf(frame.x), absf(frame.y))
			peak = maxf(peak, value)
			if value > 0.0001:
				non_zero += 1
		_check(non_zero > 0 and peak > 0.01, "exported decoded audio produces nonzero output: %s" % str(probe[3]))
		if bool(probe[1]):
			_check(player.playing, "exported loop remains active during capture")
		player.stop()
		player.queue_free()
		await process_frame
	AudioServer.remove_bus_effect(bus_index, 0)
	AudioServer.remove_bus(bus_index)


func _check(condition: bool, message: String) -> void:
	checks += 1
	if not condition:
		failures.append(message)


func _finish() -> void:
	if failures.is_empty():
		print("AUDIO_EXPORT_PROBE_PASSED checks=%d assets=28 events=29" % checks)
		quit(0)
	else:
		for failure in failures:
			print("AUDIO_EXPORT_PROBE_FAILED: %s" % failure)
		print("AUDIO_EXPORT_PROBE_FAILED count=%d checks=%d" % [failures.size(), checks])
		quit(1)
