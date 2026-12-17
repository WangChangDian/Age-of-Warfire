extends SceneTree

const AudioManager = preload("res://scripts/audio/audio_manager.gd")
const Tokens = preload("res://scripts/ui/ui_tokens.gd")
const TEST_PATH := "user://audio_settings_ui_sprint_test.json"

var checks: int = 0
var failures: Array[String] = []


func _initialize() -> void:
	call_deferred("_run")


func _run() -> void:
	AudioManager.ensure_buses()
	var first_count := AudioServer.bus_count
	AudioManager.ensure_buses()
	_check(AudioServer.bus_count == first_count, "audio bus setup is idempotent")
	for bus_name in ["Music", "SFX", "Ambient"]:
		var index := AudioServer.get_bus_index(bus_name)
		_check(index != -1, "required audio bus exists: %s" % bus_name)
		_check(index != -1 and AudioServer.get_bus_send(index) == "Master", "audio bus routes to Master: %s" % bus_name)

	var event_ids := AudioManager.event_ids()
	_check(event_ids.size() == 29, "audio event id table includes 27 SFX plus 2 loops")
	for required in ["audio.ui.confirm", "audio.command.rejected", "audio.building.completed", "audio.age.advanced", "audio.match.victory", "audio.music.lobby", "audio.ambient.battle"]:
		_check(required in event_ids, "required audio event exists: %s" % required)
	_verify_manifest(event_ids)
	_verify_settings()
	_verify_playback()
	await _run_output_capture_tests()
	await _run_playback_tests()
	await _run_pool_recovery_tests()
	_verify_ios_audio_policy()
	_verify_diagnostics_file()

	var icon_manifest: Variant = JSON.parse_string(FileAccess.get_file_as_string("res://assets/icons/ui_icon_manifest.json"))
	_check(icon_manifest is Dictionary, "UI icon manifest loads")
	if icon_manifest is Dictionary:
		var manifest_icons: Array = icon_manifest.get("icons", [])
		_check(manifest_icons.size() == Tokens.ICON_IDS.size(), "UI icon manifest covers every registered icon")
		for icon_id in Tokens.ICON_IDS:
			_check(icon_id in manifest_icons, "UI icon manifest contains: %s" % icon_id)
		_check(str(icon_manifest.get("source_type", "")) == "original_inline_vector", "UI icons declare original inline source")

	AudioManager.reset_playback_state_for_tests()
	AudioManager.apply_settings(AudioManager.default_settings())
	AudioManager.shutdown_runtime_for_tests()
	if FileAccess.file_exists(TEST_PATH):
		DirAccess.remove_absolute(ProjectSettings.globalize_path(TEST_PATH))
	_finish()


func _verify_manifest(event_ids: Array[String]) -> void:
	var audio_manifest: Variant = JSON.parse_string(FileAccess.get_file_as_string(AudioManager.MANIFEST_PATH))
	_check(audio_manifest is Dictionary, "audio manifest loads")
	if not audio_manifest is Dictionary:
		return
	var data := audio_manifest as Dictionary
	_check(str(data.get("mix_profile", "")) == "warfire_audio_mix_v3", "audio manifest declares calibrated mix profile")
	var mix_targets: Dictionary = data.get("mix_targets", {})
	_check(is_equal_approx(float(mix_targets.get("ceiling_dbfs", 0.0)), -1.0), "mix profile records -1 dBFS ceiling")
	_check(is_equal_approx(float(mix_targets.get("loop_min_duration_seconds", 0.0)), 32.0), "mix profile requires 32-second seamless loops")
	_check(int(mix_targets.get("loop_seam_max_sample_delta", 0)) == 128, "mix profile records calibrated loop seam tolerance")
	var manifest_events: Array = data.get("event_ids", [])
	_check(manifest_events.size() == event_ids.size(), "audio manifest matches runtime event ids")
	var event_map: Dictionary = data.get("event_map", {})
	_check(event_map.size() == event_ids.size(), "audio manifest maps every stable event id")
	for event_id in event_ids:
		_check(event_map.has(event_id), "event id has a manifest mapping: %s" % event_id)
	var assets: Array = data.get("assets", [])
	_check(not assets.is_empty() and assets.size() == 28, "audio manifest lists original playable assets")
	var licenses: Variant = JSON.parse_string(FileAccess.get_file_as_string("res://assets/audio/AUDIO_LICENSES.json"))
	_check(licenses is Dictionary, "audio license manifest loads")
	var licensed_assets: Dictionary = {}
	var license_map: Dictionary = {}
	if licenses is Dictionary:
		for entry in (licenses as Dictionary).get("assets", []):
			if entry is Dictionary:
				licensed_assets[str(entry.get("audio_asset_id", ""))] = entry
		for license in (licenses as Dictionary).get("licenses", []):
			if license is Dictionary:
				license_map[str(license.get("license_id", ""))] = license
	var seen_assets: Dictionary = {}
	for raw_asset in assets:
		if not raw_asset is Dictionary:
			continue
		var asset := raw_asset as Dictionary
		var asset_id := str(asset.get("audio_asset_id", ""))
		seen_assets[asset_id] = true
		_check(not asset_id.is_empty(), "asset declares stable id")
		_check(str(asset.get("source_type", "")) == "project_original_procedural_synthesis", "asset declares project-original source: %s" % asset_id)
		_check(str(asset.get("license_id", "")) == "project_original_procedural_synthesis", "asset declares original license id: %s" % asset_id)
		_check(license_map.has(str(asset.get("license_id", ""))), "asset license is declared in license manifest: %s" % asset_id)
		_check(licensed_assets.has(asset_id), "asset is listed in license manifest: %s" % asset_id)
		_check(int(asset.get("channels", 0)) == 1 and int(asset.get("sample_rate_hz", 0)) == 22050, "asset records mono sample rate: %s" % asset_id)
		_check(float(asset.get("duration_seconds", 0.0)) > 0.0, "asset records positive duration: %s" % asset_id)
		var peak_dbfs := float(asset.get("peak_dbfs", 0.0))
		var rms_dbfs := float(asset.get("rms_dbfs", 0.0))
		_check(peak_dbfs <= -1.0 and rms_dbfs <= -8.0, "asset records safe loudness: %s" % asset_id)
		_check(absf(float(asset.get("peak_headroom_to_minus_one_db", 0.0)) - (-1.0 - peak_dbfs)) <= 0.011, "asset records calibrated headroom: %s" % asset_id)
		if bool(asset.get("loop", false)):
			_check(float(asset.get("duration_seconds", 0.0)) >= 32.0, "loop duration is at least 32 seconds: %s" % asset_id)
			_check(peak_dbfs <= -12.0 and rms_dbfs <= -16.0, "loop stays inside calibrated loudness envelope: %s" % asset_id)
			var seam_delta := int(asset.get("loop_seam_sample_delta", -1))
			_check(seam_delta >= 0 and seam_delta <= int(mix_targets.get("loop_seam_max_sample_delta", 0)), "loop records a calibrated seam delta: %s" % asset_id)
		else:
			_check(peak_dbfs >= -10.0 and peak_dbfs <= -4.0, "one-shot peak sits inside calibrated SFX window: %s" % asset_id)
		var event_links: Array = asset.get("event_ids", [])
		for linked_event in event_links:
			_check(str(event_map.get(str(linked_event), "")) == asset_id, "event links back to its asset: %s" % linked_event)
		var file_path := str(asset.get("file", ""))
		var absolute := ProjectSettings.globalize_path(file_path)
		_check(FileAccess.file_exists(absolute), "audio asset file exists: %s" % file_path)
		var imported_stream: AudioStream = AudioManager._load_stream(file_path, bool(asset.get("loop", false)))
		_check(imported_stream != null and imported_stream is AudioStreamWAV, "imported audio resource loads: %s" % asset_id)
		if imported_stream is AudioStreamWAV:
			var imported_wav := imported_stream as AudioStreamWAV
			_check(absf(imported_wav.get_length() - float(asset.get("duration_seconds", 0.0))) <= 0.05, "imported audio length matches manifest: %s" % asset_id)
			_check(imported_wav.mix_rate == 22050 and not imported_wav.stereo, "imported audio keeps mono 22050 Hz format: %s" % asset_id)
			_check(imported_wav.format >= 0 and imported_wav.format <= 3, "imported audio has a valid decoded stream format: %s" % asset_id)
			_check(imported_wav.data.size() > 0, "imported audio carries decoded sample data: %s" % asset_id)
			if bool(asset.get("loop", false)):
				_check(imported_wav.loop_mode == AudioStreamWAV.LOOP_FORWARD and imported_wav.loop_begin == 0 and imported_wav.loop_end >= 705600, "imported loop stream sets full-range forward loop: %s" % asset_id)
		if FileAccess.file_exists(absolute):
			var bytes := FileAccess.get_file_as_bytes(absolute)
			_check(bytes.size() > 44, "audio asset has WAV payload: %s" % asset_id)
			if bytes.size() >= 12:
				_check(bytes[0] == 82 and bytes[1] == 73 and bytes[2] == 70 and bytes[3] == 70, "audio asset has RIFF header: %s" % asset_id)
				_check(bytes[8] == 87 and bytes[9] == 65 and bytes[10] == 86 and bytes[11] == 69, "audio asset has WAVE header: %s" % asset_id)
			var digest := FileAccess.get_sha256(absolute)
			_check(digest == str(asset.get("sha256", "")), "audio asset hash matches manifest: %s" % asset_id)
			if bool(asset.get("loop", false)) and bytes.size() >= 48:
				var first_sample := bytes.decode_s16(44)
				var last_sample := bytes.decode_s16(bytes.size() - 2)
				var actual_seam_delta := absi(first_sample - last_sample)
				_check(actual_seam_delta <= int(mix_targets.get("loop_seam_max_sample_delta", 0)), "loop boundary stays continuous at seam: %s" % asset_id)
				_check(actual_seam_delta == int(asset.get("loop_seam_sample_delta", -1)), "loop seam delta matches manifest: %s" % asset_id)
	_check(seen_assets.size() == assets.size(), "audio asset ids are unique")
	var variation_groups: Dictionary = data.get("variation_groups", {})
	_check(variation_groups.size() == 9, "nine high-frequency events expose deterministic variation groups")
	for expanded_group in ["command_attack", "unit_produced", "building_placed"]:
		_check(variation_groups.has(expanded_group), "expanded runtime variation group exists: %s" % expanded_group)
	for variation_asset_id in variation_groups:
		_check(seen_assets.has(str(variation_asset_id)), "variation group references an existing asset: %s" % str(variation_asset_id))
		var steps: Array = variation_groups[variation_asset_id] as Array
		_check(steps.size() >= 2 and steps.size() <= 3, "variation group carries two or three deterministic steps: %s" % str(variation_asset_id))
		for raw_step in steps:
			_check(raw_step is Dictionary, "variation step is a typed mapping: %s" % str(variation_asset_id))
			if raw_step is Dictionary:
				var step := raw_step as Dictionary
				var pitch := float(step.get("pitch_scale", 0.0))
				var gain := float(step.get("gain_db", 99.0))
				_check(pitch >= 0.90 and pitch <= 1.10, "variation pitch stays subtle: %s" % str(variation_asset_id))
				_check(gain >= -2.0 and gain <= 0.5, "variation gain stays subtle: %s" % str(variation_asset_id))
		var primary_asset: Dictionary = {}
		for candidate in assets:
			if candidate is Dictionary and str((candidate as Dictionary).get("audio_asset_id", "")) == str(variation_asset_id):
				primary_asset = candidate as Dictionary
				break
		_check((primary_asset.get("variation_steps", []) as Array).size() == steps.size(), "asset mirrors its manifest variation steps: %s" % str(variation_asset_id))
	_check(event_map.get("audio.ui.match_found", "") == "ui_ready", "reused match-found event maps to ready chime")
	_check(event_map.get("audio.music.lobby", "") == "lobby_music", "lobby loop mapping is explicit")
	_check(event_map.get("audio.ambient.battle", "") == "battle_ambient", "battle loop mapping is explicit")
	var diagnostics := AudioManager.diagnostics_snapshot()
	_check(diagnostics.has("driver") and diagnostics.has("buses") and diagnostics.has("active") and diagnostics.has("loop_players"), "audio diagnostics snapshot exposes safe runtime state")
	_check((diagnostics.get("buses", {}) as Dictionary).size() == 4, "audio diagnostics snapshot covers all four buses")


func _verify_settings() -> void:
	if FileAccess.file_exists(TEST_PATH):
		DirAccess.remove_absolute(ProjectSettings.globalize_path(TEST_PATH))
	var defaults := AudioManager.load_settings(TEST_PATH)
	_check(is_equal_approx(float(defaults.get("master", 0.0)), 1.0) and not bool(defaults.get("muted", true)), "audio defaults are valid")
	_check(not bool(defaults.get("reduce_motion", true)) and str(defaults.get("quality", "")) == "high", "motion and quality defaults are valid")
	var write_ok := AudioManager.save_settings({
		"master": 0.5,
		"music": 2.0,
		"sfx": -1.0,
		"ambient": 0.25,
		"muted": false,
		"reduce_motion": true,
		"quality": "low",
	}, TEST_PATH)
	_check(bool(write_ok.get("ok", false)), "audio settings save succeeds")
	var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(TEST_PATH))
	_check(parsed is Dictionary, "audio settings file is JSON")
	if parsed is Dictionary:
		var parsed_dict := parsed as Dictionary
		parsed_dict["unknown_field"] = 42
		parsed_dict["quality"] = "invalid"
		var file := FileAccess.open(TEST_PATH, FileAccess.WRITE)
		file.store_string(JSON.stringify(parsed_dict, "", true))
		file.close()
	var loaded := AudioManager.load_settings(TEST_PATH)
	_check(is_equal_approx(float(loaded.get("master", -1.0)), 0.5), "audio master volume loads")
	_check(is_equal_approx(float(loaded.get("music", -1.0)), 1.0) and is_equal_approx(float(loaded.get("sfx", -1.0)), 0.0), "audio volumes clamp to 0..1")
	_check(bool(loaded.get("reduce_motion", false)), "reduce motion preference loads")
	_check(str(loaded.get("quality", "")) == "high", "invalid quality tier falls back safely")
	var saved_again := AudioManager.save_settings(loaded, TEST_PATH)
	_check(bool(saved_again.get("ok", false)), "audio settings resave succeeds")
	var reparsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(TEST_PATH))
	_check(reparsed is Dictionary and int((reparsed as Dictionary).get("unknown_field", 0)) == 42, "audio settings preserve unknown fields")

	var test_settings := {"master": 0.5, "music": 0.25, "sfx": 0.0, "ambient": 0.75, "muted": false, "reduce_motion": false, "quality": "medium"}
	AudioManager.apply_settings(test_settings)
	var music_index := AudioServer.get_bus_index("Music")
	var sfx_index := AudioServer.get_bus_index("SFX")
	var ambient_index := AudioServer.get_bus_index("Ambient")
	var master_index := AudioServer.get_bus_index("Master")
	_check(absf(AudioServer.get_bus_volume_db(music_index) - linear_to_db(0.25)) < 0.1, "music volume applies to bus")
	_check(AudioServer.is_bus_mute(sfx_index), "zero SFX volume mutes SFX bus")
	_check(not AudioServer.is_bus_mute(master_index), "unmuted audio settings keep Master audible")
	_check(AudioManager.quality_tier() == "medium", "active quality tier is readable")
	AudioManager.set_master_muted(true)
	_check(AudioServer.is_bus_mute(master_index), "master mute helper works")
	AudioManager.set_master_muted(false)
	AudioManager.apply_settings(test_settings)
	AudioManager.set_backgrounded(true)
	_check(AudioServer.is_bus_mute(music_index) and AudioServer.is_bus_mute(ambient_index), "backgrounding pauses music and ambient buses")
	_check(AudioServer.is_bus_mute(sfx_index), "backgrounding does not unmute an explicitly muted SFX bus")
	_check(not AudioServer.is_bus_mute(master_index), "backgrounding does not mute an unmuted Master")
	AudioManager.apply_settings(test_settings)
	_check(AudioServer.is_bus_mute(music_index) and AudioServer.is_bus_mute(ambient_index), "settings apply during background keeps loops paused")
	AudioManager.set_backgrounded(false)
	_check(not AudioServer.is_bus_mute(music_index) and not AudioServer.is_bus_mute(ambient_index), "resuming restores saved bus mute state")
	_check(not AudioManager.is_backgrounded(), "audio manager clears background state")
	var muted_settings := test_settings.duplicate(true)
	muted_settings["music"] = 0.8
	muted_settings["ambient"] = 0.7
	muted_settings["muted"] = true
	AudioManager.apply_settings(muted_settings)
	AudioManager.set_backgrounded(true)
	AudioManager.set_backgrounded(false)
	_check(AudioServer.is_bus_mute(master_index), "resume never clears persisted master mute")
	AudioManager.apply_settings(test_settings)


func _verify_playback() -> void:
	AudioManager.reset_playback_state_for_tests()
	var result := AudioManager.play_event("audio.ui.click", root)
	_check(bool(result.get("ok", false)), "play_event plays a mapped UI click")
	_check(str(result.get("bus", "")) == "SFX" and not bool(result.get("loop", true)), "play_event routes one-shot to SFX bus")
	var pool := root.get_node_or_null(AudioManager.POOL_NODE_NAME)
	_check(pool != null, "play_event creates the shared audio player pool")
	if pool != null:
		_check(pool.get_child_count() == AudioManager.SFX_POOL_SIZE + AudioManager.LOOP_POOL_SIZE, "audio pool keeps bounded shared players")
	var cooldown := AudioManager.play_event("audio.ui.click", root)
	_check(not bool(cooldown.get("ok", true)) and str(cooldown.get("reason", "")) == "COOLDOWN", "play_event enforces per-event cooldown")
	var accepted_count := 0
	var limit_seen := false
	for _index in range(6):
		var burst := AudioManager.play_event("audio.ui.click", root, {"bypass_cooldown": true})
		if bool(burst.get("ok", false)):
			accepted_count += 1
		elif str(burst.get("reason", "")) == "CONCURRENCY_LIMIT":
			limit_seen = true
	_check(limit_seen, "play_event enforces max concurrency")
	_check(accepted_count <= 4, "one-shot burst stays within pool concurrency budget")
	var unknown := AudioManager.play_event("audio.does.not.exist", root)
	_check(not bool(unknown.get("ok", true)) and str(unknown.get("reason", "")) == "EVENT_UNKNOWN", "unknown event is a safe no-op")
	_check(AudioManager._load_stream("res://assets/audio/__missing__.wav", false) == null, "missing audio resource returns null without crashing")
	AudioManager._event_map["audio.test.missing"] = "missing_asset"
	var missing := AudioManager.play_event("audio.test.missing", root)
	_check(not bool(missing.get("ok", true)) and str(missing.get("reason", "")) == "ASSET_MISSING", "missing mapped asset is a safe no-op")
	AudioManager.reset_playback_state_for_tests()
	var variation_sequence: Array[float] = []
	var variation_asset_ids: Array[String] = []
	for _index in range(3):
		var varied := AudioManager.play_event("audio.unit.attack", root, {"bypass_cooldown": true})
		if bool(varied.get("ok", false)):
			variation_sequence.append(float(varied.get("pitch_scale", 0.0)))
			variation_asset_ids.append(str(varied.get("asset_id", "")))
	_check(variation_sequence.size() == 3 and is_equal_approx(variation_sequence[0], 0.94) and is_equal_approx(variation_sequence[1], 1.0) and is_equal_approx(variation_sequence[2], 1.05), "high-frequency SFX rotates deterministically through runtime pitch variations")
	_check(variation_asset_ids == ["unit_attack", "unit_attack", "unit_attack"], "runtime variations reuse the original authored audio asset")
	AudioManager.reset_playback_state_for_tests()
	var expanded_variation := AudioManager.play_event("audio.command.attack", root, {"bypass_cooldown": true})
	_check(bool(expanded_variation.get("ok", false)) and is_equal_approx(float(expanded_variation.get("pitch_scale", 0.0)), 0.96), "expanded variation group applies deterministically without changing simulation")
	AudioManager.reset_playback_state_for_tests()
	var loop := AudioManager.play_loop_event("audio.music.lobby", root)
	_check(bool(loop.get("ok", false)) and bool(loop.get("loop", false)), "loop event starts through the shared pool")
	_check(str(loop.get("bus", "")) == "Music", "lobby music routes to Music bus")
	var duplicate_loop := AudioManager.play_loop_event("audio.music.lobby", root)
	_check(not bool(duplicate_loop.get("ok", true)) and str(duplicate_loop.get("reason", "")) == "CONCURRENCY_LIMIT", "duplicate loop event does not stack")
	_check(AudioManager.is_loop_playing("audio.music.lobby"), "loop playback query reports active lobby music")
	AudioManager.stop_loop_event("audio.music.lobby")
	_check(not AudioManager.is_loop_playing("audio.music.lobby"), "loop stop query clears lobby music")
	var ambient := AudioManager.play_loop_event("audio.ambient.battle", root)
	_check(bool(ambient.get("ok", false)) and AudioManager.is_loop_playing("audio.ambient.battle"), "battle ambient loop starts independently")
	AudioManager.stop_loop_event("audio.ambient.battle")
	_check(not AudioManager.is_loop_playing("audio.ambient.battle"), "battle ambient loop stops cleanly")


func _run_playback_tests() -> void:
	await process_frame
	AudioManager.stop_all_loops()
	await process_frame


func _run_pool_recovery_tests() -> void:
	AudioManager.reset_playback_state_for_tests()
	AudioManager.apply_settings(AudioManager.default_settings())
	var context := Node.new()
	context.name = "AudioPoolTestContext"
	root.add_child(context)
	await process_frame
	var orphan := Node.new()
	orphan.name = AudioManager.POOL_NODE_NAME
	AudioManager._pool_root = orphan
	var result := AudioManager.play_event("audio.ui.click", context, {"bypass_cooldown": true})
	_check(bool(result.get("ok", false)), "play_event recovers from an orphaned static audio pool")
	_check(AudioManager._pool_root != orphan and is_instance_valid(AudioManager._pool_root), "orphaned audio pool is replaced")
	_check(AudioManager._pool_root != null and AudioManager._pool_root.is_inside_tree(), "recreated audio pool enters the scene tree")
	_check(AudioManager._pool_root != null and AudioManager._pool_root.get_parent() == context, "audio pool attaches to its live call context when root setup is unavailable")
	var player_index := int(result.get("player_index", -1))
	_check(player_index >= 0 and player_index < AudioManager._sfx_players.size(), "recovered pool reports a valid player index")
	if player_index >= 0 and player_index < AudioManager._sfx_players.size():
		var player := AudioManager._sfx_players[player_index] as AudioStreamPlayer
		_check(player != null and player.is_inside_tree() and player.playing, "recovered pool player starts playback")
	if is_instance_valid(orphan):
		orphan.free()
	AudioManager.shutdown_runtime_for_tests()
	context.queue_free()
	await process_frame


func _run_output_capture_tests() -> void:
	AudioManager.reset_playback_state_for_tests()
	AudioManager.apply_settings(AudioManager.default_settings())
	var bus_name := "AudioCaptureProbe"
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
		_check(stream != null, "capture probe stream loads: %s" % str(probe[3]))
		if stream == null:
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
		_check(non_zero > 0 and peak > 0.01, "decoded audio output contains nonzero samples: %s" % str(probe[3]))
		if bool(probe[1]):
			_check(player.playing, "loop stream stays playing during capture")
		player.stop()
		player.queue_free()
		await process_frame
	AudioServer.remove_bus_effect(bus_index, 0)
	AudioServer.remove_bus(bus_index)
	AudioManager.reset_playback_state_for_tests()


func _verify_ios_audio_policy() -> void:
	_check(int(ProjectSettings.get_setting("audio/general/ios/session_category", -1)) == 3, "iOS audio session uses Playback category rather than Ambient silent-switch behavior")
	_check(not bool(ProjectSettings.get_setting("audio/general/ios/mix_with_others", true)), "iOS game audio does not mix/crossfade with other apps")


func _verify_diagnostics_file() -> void:
	var previous_diag := OS.get_environment(AudioManager.DIAG_ENV)
	var diag_abs := ProjectSettings.globalize_path(AudioManager.DIAG_FILE_PATH)
	OS.set_environment(AudioManager.DIAG_ENV, "1")
	AudioManager.reset_playback_state_for_tests()
	if FileAccess.file_exists(AudioManager.DIAG_FILE_PATH):
		DirAccess.remove_absolute(diag_abs)
	AudioManager.log_diagnostics("test_diag_reason", {"probe": true})
	_check(FileAccess.file_exists(AudioManager.DIAG_FILE_PATH), "explicit diagnostics flag writes safe JSONL file for iOS device retrieval")
	if FileAccess.file_exists(AudioManager.DIAG_FILE_PATH):
		var raw := FileAccess.get_file_as_string(AudioManager.DIAG_FILE_PATH).strip_edges()
		var lines := raw.split("\n", false)
		_check(lines.size() == 1 and str(lines[0]).begins_with("WARFIRE_AUDIO_DIAG "), "diagnostic file contains the expected prefixed line")
		if lines.size() == 1:
			var parsed: Variant = JSON.parse_string(str(lines[0]).trim_prefix("WARFIRE_AUDIO_DIAG "))
			_check(parsed is Dictionary, "diagnostic file line is valid JSON")
			if parsed is Dictionary:
				var payload := parsed as Dictionary
				_check(str(payload.get("reason", "")) == "test_diag_reason" and bool(payload.get("probe", false)), "diagnostic file preserves reason and custom fields")
				_check(int(payload.get("ios_session_category", -1)) == 3, "diagnostic snapshot records the Playback iOS session category")
	OS.set_environment(AudioManager.DIAG_ENV, previous_diag)
	AudioManager.reset_playback_state_for_tests()
	if FileAccess.file_exists(AudioManager.DIAG_FILE_PATH):
		DirAccess.remove_absolute(diag_abs)


func _finish() -> void:
	if failures.is_empty():
		print("AUDIO MANAGER TESTS PASSED: %d checks" % checks)
		quit(0)
	else:
		for failure in failures:
			print("AUDIO MANAGER TEST FAILED: %s" % failure)
		print("AUDIO MANAGER TESTS FAILED: %d/%d checks failed" % [failures.size(), checks])
		quit(1)


func _check(condition: bool, message: String) -> void:
	checks += 1
	if not condition:
		failures.append(message)
