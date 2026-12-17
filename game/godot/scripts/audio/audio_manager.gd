class_name WarfireAudioManager
extends RefCounted

const SETTINGS_PATH := "user://audio_settings.json"
const MANIFEST_PATH := "res://assets/audio/AUDIO_MANIFEST.json"
const DIAG_ENV := "WARFIRE_AUDIO_DIAG"
const DIAG_FLAG_PATH := "user://warfire_audio_diag.flag"
const DIAG_FILE_PATH := "user://warfire_audio_diag.jsonl"
const MASTER_BUS := "Master"
const MUSIC_BUS := "Music"
const SFX_BUS := "SFX"
const AMBIENT_BUS := "Ambient"
const MANAGED_BUSES := [MUSIC_BUS, SFX_BUS, AMBIENT_BUS]
const VOLUME_KEYS := ["master", "music", "sfx", "ambient"]
const QUALITY_TIERS := ["low", "medium", "high"]
const LOOP_BUSES := [MUSIC_BUS, AMBIENT_BUS]
const SFX_POOL_SIZE := 12
const LOOP_POOL_SIZE := 4
const POOL_NODE_NAME := "WarfireAudioPool"
const DEFAULT_SFX_COOLDOWN_SECONDS := 0.05
const DEFAULT_MAX_CONCURRENT := 4
const AUDIO_EVENT_IDS := {
	"ui.click": "audio.ui.click",
	"ui.confirm": "audio.ui.confirm",
	"ui.cancel": "audio.ui.cancel",
	"ui.error": "audio.ui.error",
	"ui.ready": "audio.ui.ready",
	"ui.match_found": "audio.ui.match_found",
	"ui.toast": "audio.ui.toast",
	"command.move": "audio.command.move",
	"command.attack": "audio.command.attack",
	"command.attack_move": "audio.command.attack_move",
	"command.stop": "audio.command.stop",
	"command.rejected": "audio.command.rejected",
	"unit.select": "audio.unit.select",
	"unit.produced": "audio.unit.produced",
	"building.placed": "audio.building.placed",
	"building.completed": "audio.building.completed",
	"building.damaged": "audio.building.damaged",
	"building.destroyed": "audio.building.destroyed",
	"unit.attack": "audio.unit.attack",
	"unit.hit": "audio.unit.hit",
	"unit.died": "audio.unit.died",
	"research.started": "audio.research.started",
	"research.completed": "audio.research.completed",
	"age.advanced": "audio.age.advanced",
	"match.victory": "audio.match.victory",
	"match.defeat": "audio.match.defeat",
	"match.draw": "audio.match.draw",
}
const LOOP_EVENT_IDS := {
	"music.lobby": "audio.music.lobby",
	"ambient.battle": "audio.ambient.battle",
}

static var _backgrounded: bool = false
static var _active_settings: Dictionary = {}
static var _manifest_loaded: bool = false
static var _event_map: Dictionary = {}
static var _asset_defs: Dictionary = {}
static var _variation_steps_by_asset: Dictionary = {}
static var _variation_cursors: Dictionary = {}
static var _stream_cache: Dictionary = {}
static var _last_play_usec: Dictionary = {}
static var _pool_root: Node = null
static var _sfx_players: Array = []
static var _loop_players: Array = []
static var _diag_events_logged: Dictionary = {}
static var _diag_load_failures_logged: Dictionary = {}
static var _diag_last_settings_signature: String = ""
static var _diag_file_started: bool = false


static func default_settings() -> Dictionary:
	return {
		"master": 1.0,
		"music": 0.8,
		"sfx": 0.9,
		"ambient": 0.7,
		"muted": false,
		"reduce_motion": false,
		"quality": "high",
	}


static func ensure_buses() -> void:
	if AudioServer.get_bus_index(MASTER_BUS) == -1:
		AudioServer.add_bus()
		AudioServer.set_bus_name(AudioServer.bus_count - 1, MASTER_BUS)
	for bus_name in MANAGED_BUSES:
		if AudioServer.get_bus_index(bus_name) != -1:
			continue
		AudioServer.add_bus()
		var index := AudioServer.bus_count - 1
		AudioServer.set_bus_name(index, bus_name)
		AudioServer.set_bus_send(index, MASTER_BUS)


static func load_settings(path: String = SETTINGS_PATH) -> Dictionary:
	if not FileAccess.file_exists(path):
		return default_settings()
	var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(path))
	if not parsed is Dictionary:
		return default_settings()
	return _sanitize_settings(parsed as Dictionary)


static func save_settings(settings: Dictionary, path: String = SETTINGS_PATH) -> Dictionary:
	var data: Dictionary = {}
	if FileAccess.file_exists(path):
		var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(path))
		if parsed is Dictionary:
			data = parsed as Dictionary
	var current := default_settings()
	for key in VOLUME_KEYS:
		data[key] = _clamp_volume(settings.get(key, data.get(key, current[key])), float(current[key]))
	data["muted"] = bool(settings.get("muted", data.get("muted", current["muted"])))
	data["reduce_motion"] = bool(settings.get("reduce_motion", data.get("reduce_motion", current["reduce_motion"])))
	var quality := str(settings.get("quality", data.get("quality", current["quality"]))).to_lower()
	data["quality"] = quality if quality in QUALITY_TIERS else str(current["quality"])
	var file := FileAccess.open(path, FileAccess.WRITE)
	if file == null:
		return {"ok": false, "error": "AUDIO_SETTINGS_WRITE_FAILED"}
	file.store_string(JSON.stringify(data, "", true))
	file.close()
	return {"ok": true, "error": "", "settings": load_settings(path)}


static func apply_settings(settings: Dictionary = {}) -> Dictionary:
	ensure_buses()
	var active := load_settings() if settings.is_empty() else _sanitize_settings(settings)
	_active_settings = active.duplicate(true)
	for bus_value in [MASTER_BUS, MUSIC_BUS, SFX_BUS, AMBIENT_BUS]:
		var bus_name := str(bus_value)
		var index := AudioServer.get_bus_index(bus_name)
		if index == -1:
			continue
		var key := bus_name.to_lower()
		var volume := _clamp_volume(active.get(key, default_settings()[key]), float(default_settings()[key]))
		AudioServer.set_bus_volume_db(index, linear_to_db(maxf(volume, 0.0001)))
	_apply_bus_mutes()
	if diagnostics_enabled():
		var signature := JSON.stringify(active)
		if signature != _diag_last_settings_signature:
			_diag_last_settings_signature = signature
			log_diagnostics("settings_applied")
	return active.duplicate(true)


static func active_settings() -> Dictionary:
	if _active_settings.is_empty():
		_active_settings = load_settings()
	return _active_settings.duplicate(true)


static func set_master_muted(muted: bool) -> void:
	ensure_buses()
	var active := active_settings()
	active["muted"] = bool(muted)
	_active_settings = active
	_apply_bus_mutes()


static func set_backgrounded(backgrounded: bool) -> void:
	ensure_buses()
	if _backgrounded == backgrounded:
		return
	_backgrounded = backgrounded
	_apply_bus_mutes()
	if diagnostics_enabled():
		log_diagnostics("background_state_changed")


static func is_backgrounded() -> bool:
	return _backgrounded


static func is_reduced_motion_enabled() -> bool:
	return bool(active_settings().get("reduce_motion", false))


static func quality_tier() -> String:
	return str(active_settings().get("quality", "high"))


static func stop_players(root: Node) -> void:
	if root == null:
		return
	for child in root.get_children():
		if child is AudioStreamPlayer or child is AudioStreamPlayer2D or child is AudioStreamPlayer3D:
			child.call("stop")
		stop_players(child)


static func event_ids() -> Array[String]:
	var ids: Array[String] = []
	for key in AUDIO_EVENT_IDS:
		ids.append(str(AUDIO_EVENT_IDS[key]))
	for key in LOOP_EVENT_IDS:
		ids.append(str(LOOP_EVENT_IDS[key]))
	ids.sort()
	return ids


static func event_map() -> Dictionary:
	_ensure_manifest_loaded()
	return _event_map.duplicate(true)


static func play_event(event_id: String, context: Node = null, options: Dictionary = {}) -> Dictionary:
	_ensure_manifest_loaded()
	var primary_asset_id := str(_event_map.get(event_id, ""))
	if primary_asset_id.is_empty():
		return _fail_play_event("EVENT_UNKNOWN", event_id)
	var asset: Dictionary = _asset_defs.get(primary_asset_id, {})
	if asset.is_empty():
		return _fail_play_event("ASSET_MISSING", event_id, primary_asset_id)
	var is_loop := bool(asset.get("loop", false))
	var bus := str(asset.get("bus", MUSIC_BUS if is_loop else SFX_BUS))
	if not bus in [MUSIC_BUS, SFX_BUS, AMBIENT_BUS]:
		bus = SFX_BUS
	var tree := _tree_from_context(context)
	if tree == null:
		return _fail_play_event("NO_SCENE_TREE", event_id, primary_asset_id, bus, is_loop)
	var now_usec := Time.get_ticks_usec()
	var cooldown_usec := int(float(options.get("cooldown_override", asset.get("cooldown_seconds", DEFAULT_SFX_COOLDOWN_SECONDS))) * 1_000_000.0)
	if not bool(options.get("bypass_cooldown", false)) and cooldown_usec > 0:
		var last_usec := int(_last_play_usec.get(event_id, -cooldown_usec - 1))
		if now_usec - last_usec < cooldown_usec:
			return _play_result(false, "COOLDOWN", event_id, primary_asset_id, bus, is_loop)
	_ensure_pool(tree, context)
	var players: Array = _loop_players if is_loop else _sfx_players
	var max_concurrent := maxi(1, int(asset.get("max_concurrent", DEFAULT_MAX_CONCURRENT)))
	var active_count := 0
	var chosen: AudioStreamPlayer = null
	var oldest: AudioStreamPlayer = null
	var oldest_usec := 9223372036854775807
	for value in players:
		var player := value as AudioStreamPlayer
		if player == null or not is_instance_valid(player):
			continue
		if not player.playing and chosen == null:
			chosen = player
		if player.playing and str(player.get_meta("audio_event_id", "")) == event_id:
			active_count += 1
		var started_usec := int(player.get_meta("audio_started_usec", 0))
		if oldest == null or started_usec < oldest_usec:
			oldest = player
			oldest_usec = started_usec
	if active_count >= max_concurrent:
		return _play_result(false, "CONCURRENCY_LIMIT", event_id, primary_asset_id, bus, is_loop)
	if chosen == null:
		chosen = oldest
	if chosen == null:
		return _fail_play_event("POOL_UNAVAILABLE", event_id, primary_asset_id, bus, is_loop)
	var stream := _load_stream(str(asset.get("file", "")), is_loop)
	if stream == null:
		return _fail_play_event("ASSET_MISSING", event_id, primary_asset_id, bus, is_loop)
	var variation_step := _select_variation_step(event_id, primary_asset_id, is_loop)
	chosen.stop()
	chosen.stream = stream
	chosen.bus = bus
	var variation_gain_db := float(variation_step.get("gain_db", 0.0))
	chosen.volume_db = float(options.get("volume_db", asset.get("default_volume_db", 0.0))) + float(options.get("gain_db", 0.0)) + variation_gain_db
	chosen.pitch_scale = clampf(float(options.get("pitch_scale", 1.0)) * float(variation_step.get("pitch_scale", 1.0)), 0.5, 2.0)
	chosen.set_meta("audio_event_id", event_id)
	chosen.set_meta("audio_asset_id", primary_asset_id)
	chosen.set_meta("audio_started_usec", now_usec)
	chosen.play()
	_last_play_usec[event_id] = now_usec
	var result := _play_result(true, "", event_id, primary_asset_id, bus, is_loop)
	result["player_index"] = players.find(chosen)
	result["duration_seconds"] = float(asset.get("duration_seconds", 0.0))
	result["pitch_scale"] = chosen.pitch_scale
	result["variation_gain_db"] = variation_gain_db
	_log_event_diagnostic_once(event_id, {
		"ok": true,
		"result_reason": "",
		"asset_id": primary_asset_id,
		"bus": bus,
		"is_loop": is_loop,
		"player_index": players.find(chosen),
		"player_playing": chosen.playing,
		"player_in_tree": chosen.is_inside_tree(),
		"player_stream_paused": chosen.stream_paused,
		"pool_root_in_tree": _pool_root != null and is_instance_valid(_pool_root) and _pool_root.is_inside_tree(),
		"tree_paused": tree.paused,
		"player_bus": chosen.bus,
		"player_volume_db": chosen.volume_db,
		"player_pitch_scale": chosen.pitch_scale,
		"stream": _event_stream_summary(stream),
	})
	return result


static func _fail_play_event(reason: String, event_id: String, asset_id: String = "", bus: String = "", is_loop: bool = false) -> Dictionary:
	_log_event_diagnostic_once(event_id, {
		"ok": false,
		"result_reason": reason,
		"asset_id": asset_id,
		"bus": bus,
		"is_loop": is_loop,
	})
	return _play_result(false, reason, event_id, asset_id, bus, is_loop)


static func _select_variation_step(event_id: String, primary_asset_id: String, is_loop: bool) -> Dictionary:
	if is_loop:
		return {"pitch_scale": 1.0, "gain_db": 0.0}
	var raw_steps: Variant = _variation_steps_by_asset.get(primary_asset_id, [])
	if not raw_steps is Array or (raw_steps as Array).is_empty():
		return {"pitch_scale": 1.0, "gain_db": 0.0}
	var steps: Array = raw_steps as Array
	var cursor := int(_variation_cursors.get(event_id, 0))
	_variation_cursors[event_id] = posmod(cursor + 1, steps.size())
	var value: Variant = steps[posmod(cursor, steps.size())]
	return value as Dictionary if value is Dictionary else {"pitch_scale": 1.0, "gain_db": 0.0}


static func is_loop_playing(event_id: String) -> bool:
	for value in _loop_players:
		var player := value as AudioStreamPlayer
		if player != null and is_instance_valid(player) and player.playing and str(player.get_meta("audio_event_id", "")) == event_id:
			return true
	return false


static func play_loop_event(event_id: String, context: Node = null, options: Dictionary = {}) -> Dictionary:
	return play_event(event_id, context, options)


static func stop_loop_event(event_id: String) -> void:
	for value in _loop_players:
		var player := value as AudioStreamPlayer
		if player != null and is_instance_valid(player) and str(player.get_meta("audio_event_id", "")) == event_id:
			player.stop()
	_last_play_usec.erase(event_id)


static func stop_all_loops() -> void:
	for value in _loop_players:
		var player := value as AudioStreamPlayer
		if player != null and is_instance_valid(player):
			player.stop()
	for event_id in LOOP_EVENT_IDS.values():
		_last_play_usec.erase(str(event_id))


static func reset_playback_state_for_tests() -> void:
	for value in _sfx_players + _loop_players:
		var player := value as AudioStreamPlayer
		if player != null and is_instance_valid(player):
			player.stop()
			player.stream = null
	_last_play_usec.clear()
	_stream_cache.clear()
	_manifest_loaded = false
	_event_map.clear()
	_asset_defs.clear()
	_variation_steps_by_asset.clear()
	_variation_cursors.clear()
	_diag_events_logged.clear()
	_diag_load_failures_logged.clear()
	_diag_last_settings_signature = ""
	_diag_file_started = false


static func shutdown_runtime_for_tests() -> void:
	for value in _sfx_players + _loop_players:
		var player := value as AudioStreamPlayer
		if player != null and is_instance_valid(player):
			player.stop()
			player.stream = null
	_sfx_players.clear()
	_loop_players.clear()
	if _pool_root != null and is_instance_valid(_pool_root):
		_pool_root.free()
	_pool_root = null
	_stream_cache.clear()
	_last_play_usec.clear()
	_manifest_loaded = false
	_event_map.clear()
	_asset_defs.clear()
	_variation_steps_by_asset.clear()
	_variation_cursors.clear()
	_diag_events_logged.clear()
	_diag_load_failures_logged.clear()
	_diag_last_settings_signature = ""
	_diag_file_started = false


static func _sanitize_settings(raw: Dictionary) -> Dictionary:
	var defaults := default_settings()
	var settings := defaults.duplicate(true)
	for key in VOLUME_KEYS:
		settings[key] = _clamp_volume(raw.get(key, defaults[key]), float(defaults[key]))
	settings["muted"] = bool(raw.get("muted", false))
	settings["reduce_motion"] = bool(raw.get("reduce_motion", false))
	var quality := str(raw.get("quality", defaults["quality"])).to_lower()
	settings["quality"] = quality if quality in QUALITY_TIERS else str(defaults["quality"])
	return settings


static func _apply_bus_mutes() -> void:
	var active := active_settings()
	for bus_value in [MASTER_BUS, MUSIC_BUS, SFX_BUS, AMBIENT_BUS]:
		var bus_name := str(bus_value)
		var index := AudioServer.get_bus_index(bus_name)
		if index == -1:
			continue
		var volume := _clamp_volume(active.get(bus_name.to_lower(), 1.0), 1.0)
		var should_mute := volume <= 0.0001
		if bus_name == MASTER_BUS:
			should_mute = should_mute or bool(active.get("muted", false))
		if _backgrounded and bus_name in LOOP_BUSES:
			should_mute = true
		AudioServer.set_bus_mute(index, should_mute)


static func _ensure_manifest_loaded() -> void:
	if _manifest_loaded:
		return
	_manifest_loaded = true
	_event_map.clear()
	_asset_defs.clear()
	_variation_steps_by_asset.clear()
	_variation_cursors.clear()
	if not FileAccess.file_exists(MANIFEST_PATH):
		return
	var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(MANIFEST_PATH))
	if not parsed is Dictionary:
		return
	var data := parsed as Dictionary
	var raw_map: Variant = data.get("event_map", {})
	if raw_map is Dictionary:
		_event_map = (raw_map as Dictionary).duplicate(true)
	var raw_assets: Variant = data.get("assets", [])
	if raw_assets is Array:
		for entry in raw_assets:
			if entry is Dictionary:
				var item := entry as Dictionary
				var asset_id := str(item.get("audio_asset_id", ""))
				if not asset_id.is_empty():
					_asset_defs[asset_id] = item.duplicate(true)
	for asset_id in _asset_defs:
		var item: Dictionary = _asset_defs[asset_id] as Dictionary
		var raw_steps: Variant = item.get("variation_steps", [])
		if raw_steps is Array and not (raw_steps as Array).is_empty():
			_variation_steps_by_asset[str(asset_id)] = (raw_steps as Array).duplicate(true)


static func _tree_from_context(context: Node) -> SceneTree:
	if context != null and is_instance_valid(context) and context.is_inside_tree():
		return context.get_tree()
	var main_loop := Engine.get_main_loop()
	return main_loop as SceneTree


static func _ensure_pool(tree: SceneTree, context: Node = null) -> void:
	if _pool_root != null and is_instance_valid(_pool_root) and _pool_root.is_inside_tree():
		return
	if _pool_root != null and is_instance_valid(_pool_root):
		_pool_root.free()
		_pool_root = null
	var parent_node: Node = tree.root
	if context != null and is_instance_valid(context) and context.is_inside_tree() and context != tree.root:
		parent_node = context
	var existing := parent_node.get_node_or_null(POOL_NODE_NAME)
	if existing == null:
		existing = Node.new()
		existing.name = POOL_NODE_NAME
		parent_node.add_child(existing)
	existing.process_mode = Node.PROCESS_MODE_ALWAYS
	_pool_root = existing
	if parent_node != tree.root:
		tree.process_frame.connect(_reparent_pool_to_root, CONNECT_ONE_SHOT)
	_sfx_players.clear()
	_loop_players.clear()
	for index in range(SFX_POOL_SIZE):
		var player := AudioStreamPlayer.new()
		player.name = "SfxPlayer%02d" % (index + 1)
		player.bus = SFX_BUS
		_pool_root.add_child(player)
		_sfx_players.append(player)
	for index in range(LOOP_POOL_SIZE):
		var player := AudioStreamPlayer.new()
		player.name = "LoopPlayer%02d" % (index + 1)
		player.bus = MUSIC_BUS
		_pool_root.add_child(player)
		_loop_players.append(player)


static func _reparent_pool_to_root() -> void:
	if _pool_root == null or not is_instance_valid(_pool_root) or not _pool_root.is_inside_tree():
		return
	var tree := Engine.get_main_loop() as SceneTree
	if tree == null or tree.root == null or not tree.root.is_inside_tree():
		return
	if _pool_root.get_parent() == tree.root:
		return
	_pool_root.reparent(tree.root)


static func _load_stream(file_path: String, looped: bool) -> AudioStream:
	if file_path.is_empty():
		return null
	var base: AudioStream = null
	if _stream_cache.has(file_path):
		base = _stream_cache[file_path] as AudioStream
	else:
		# Editor and exported templates share the imported-resource path first.
		# The raw WAV fallback is editor-only for newly generated assets before import.
		if ResourceLoader.exists(file_path):
			var loaded: Variant = load(file_path)
			if loaded is AudioStream:
				base = loaded as AudioStream
		if base == null and not OS.has_feature("template"):
			var absolute := ProjectSettings.globalize_path(file_path)
			if FileAccess.file_exists(absolute):
				var raw_stream := AudioStreamWAV.load_from_file(absolute)
				if raw_stream is AudioStream:
					base = raw_stream as AudioStream
		if base != null:
			_stream_cache[file_path] = base
		else:
			_log_stream_load_failure_once(file_path, "RESOURCE_AND_RAW_UNAVAILABLE")
	if base == null:
		return null
	if not looped:
		return base
	var loop_stream := base.duplicate() as AudioStream
	if loop_stream == null:
		_log_stream_load_failure_once(file_path, "LOOP_DUPLICATE_FAILED")
		return null
	if loop_stream is AudioStreamWAV:
		var wav := loop_stream as AudioStreamWAV
		wav.loop_mode = AudioStreamWAV.LOOP_FORWARD
		wav.loop_begin = 0
		var rate := maxi(1, wav.mix_rate)
		wav.loop_end = maxi(1, int(round(wav.get_length() * float(rate))))
	return loop_stream


static func diagnostics_enabled() -> bool:
	if OS.get_environment(DIAG_ENV) == "1":
		return true
	return OS.is_debug_build() and FileAccess.file_exists(DIAG_FLAG_PATH)


static func log_diagnostics(reason: String, extra: Dictionary = {}) -> void:
	if not diagnostics_enabled():
		return
	var snapshot := diagnostics_snapshot()
	var bus_summary: Dictionary = {}
	var raw_buses: Dictionary = snapshot.get("buses", {})
	for bus_name in raw_buses:
		var bus_info: Dictionary = raw_buses[bus_name]
		if bool(bus_info.get("exists", false)):
			bus_summary[str(bus_name)] = "db=%.2f mute=%s send=%s" % [float(bus_info.get("volume_db", 0.0)), str(bus_info.get("mute", false)), str(bus_info.get("send", ""))]
	var loop_summary: Array[Dictionary] = []
	for raw_loop in snapshot.get("loop_players", []):
		var loop_info := raw_loop as Dictionary
		var loop_stream: Dictionary = loop_info.get("stream", {})
		loop_summary.append({
			"event_id": str(loop_info.get("event_id", "")),
			"playing": bool(loop_info.get("playing", false)),
			"position": float(loop_info.get("position_seconds", 0.0)),
			"format": str(loop_stream.get("format_name", "")),
		})
	var payload := {
		"reason": reason,
		"os": OS.get_name(),
		"template": bool(snapshot.get("template", false)),
		"debug_build": bool(snapshot.get("debug_build", false)),
		"driver": str(snapshot.get("driver", "")),
		"mix_rate": int(snapshot.get("mix_rate", 0)),
		"output_latency_ms": float(snapshot.get("output_latency_ms", 0.0)),
		"ios_session_category": int(ProjectSettings.get_setting("audio/general/ios/session_category", -1)),
		"ios_mix_with_others": bool(ProjectSettings.get_setting("audio/general/ios/mix_with_others", false)),
		"backgrounded": bool(snapshot.get("backgrounded", false)),
		"manifest_path_exists": bool(snapshot.get("manifest_path_exists", false)),
		"manifest_loaded": bool(snapshot.get("manifest_loaded", false)),
		"event_count": int(snapshot.get("event_count", 0)),
		"asset_count": int(snapshot.get("asset_count", 0)),
		"stream_cache_count": int(snapshot.get("stream_cache_count", 0)),
		"variation_group_count": int(snapshot.get("variation_group_count", 0)),
		"settings_exists": bool(snapshot.get("settings_exists", false)),
		"active": snapshot.get("active", {}),
		"buses": bus_summary,
		"loop_players": loop_summary,
		"sfx_playing": int(snapshot.get("sfx_playing", 0)),
	}
	payload.merge(extra, true)
	var line := "WARFIRE_AUDIO_DIAG " + JSON.stringify(payload)
	print(line)
	var mode := FileAccess.WRITE if not _diag_file_started else FileAccess.READ_WRITE
	var file := FileAccess.open(DIAG_FILE_PATH, mode)
	if file != null:
		_diag_file_started = true
		if mode == FileAccess.READ_WRITE:
			file.seek_end()
		file.store_line(line)
		file.close()


static func run_master_capture_diagnostic(context: Node, duration_seconds: float = 0.35) -> void:
	if not diagnostics_enabled() or context == null or not is_instance_valid(context) or not context.is_inside_tree():
		return
	var tree := context.get_tree()
	if tree == null:
		return
	var master_index := AudioServer.get_bus_index(MASTER_BUS)
	if master_index == -1:
		return
	var capture := AudioEffectCapture.new()
	capture.buffer_length = maxf(0.5, duration_seconds + 0.2)
	AudioServer.add_bus_effect(master_index, capture)
	var effect_count := AudioServer.get_bus_effect_count(master_index)
	if effect_count <= 0:
		log_diagnostics("master_capture_failed", {"error": "NO_EFFECT"})
		return
	var effect_index := effect_count - 1
	await tree.create_timer(duration_seconds, true, false, true).timeout
	if not is_instance_valid(capture):
		return
	var frames := capture.get_buffer(capture.get_frames_available())
	var peak := 0.0
	var non_zero := 0
	for frame in frames:
		var value := maxf(absf(frame.x), absf(frame.y))
		peak = maxf(peak, value)
		if value > 0.0001:
			non_zero += 1
	if effect_index >= 0 and effect_index < AudioServer.get_bus_effect_count(master_index):
		AudioServer.remove_bus_effect(master_index, effect_index)
	log_diagnostics("master_capture", {
		"capture_duration_seconds": duration_seconds,
		"capture_frames": frames.size(),
		"capture_non_zero": non_zero,
		"capture_peak": peak,
	})


static func run_playback_bootstrap_diagnostic(context: Node) -> void:
	if not diagnostics_enabled() or context == null or not is_instance_valid(context) or not context.is_inside_tree():
		return
	var tree := context.get_tree()
	if tree == null:
		return
	var imported_stream := _load_stream("res://assets/audio/ui_click.wav", false)
	var runtime_22050 := _make_diagnostic_pcm_stream(22050, 0.1)
	var runtime_44100 := _make_diagnostic_pcm_stream(44100, 0.1)
	var cases: Array[Dictionary] = []
	var specs := [
		{"label": "imported_root_sfx", "stream": imported_stream, "bus": SFX_BUS, "parent": "root"},
		{"label": "imported_context_sfx", "stream": imported_stream, "bus": SFX_BUS, "parent": "context"},
		{"label": "runtime22050_root_master", "stream": runtime_22050, "bus": MASTER_BUS, "parent": "root"},
		{"label": "runtime44100_root_master", "stream": runtime_44100, "bus": MASTER_BUS, "parent": "root"},
	]
	for raw_spec in specs:
		var spec := raw_spec as Dictionary
		var stream: AudioStream = spec.get("stream") as AudioStream
		if stream == null:
			cases.append({"label": str(spec.get("label", "")), "error": "STREAM_NULL"})
			continue
		var player := AudioStreamPlayer.new()
		player.stream = stream
		player.bus = str(spec.get("bus", MASTER_BUS))
		var parent_node: Node = tree.root if str(spec.get("parent", "root")) == "root" else context
		parent_node.add_child(player)
		var in_tree_before := player.is_inside_tree()
		player.play()
		var playing_immediate := player.playing
		await tree.process_frame
		await tree.process_frame
		cases.append({
			"label": str(spec.get("label", "")),
			"parent": str(spec.get("parent", "root")),
			"in_tree_before": in_tree_before,
			"playing_immediate": playing_immediate,
			"playing_after_frames": player.playing,
			"position": player.get_playback_position(),
			"stream_length": stream.get_length(),
			"format": stream_diagnostics(stream).get("format_name", ""),
			"mix_rate": stream_diagnostics(stream).get("mix_rate", 0),
		})
		player.stop()
		player.queue_free()
		await tree.process_frame
	log_diagnostics("bootstrap_playback", {
		"tree_paused": tree.paused,
		"cases": cases,
	})


static func _make_diagnostic_pcm_stream(rate: int, duration_seconds: float) -> AudioStreamWAV:
	var wav := AudioStreamWAV.new()
	wav.format = AudioStreamWAV.FORMAT_16_BITS
	wav.mix_rate = rate
	wav.stereo = false
	var frames := maxi(1, int(round(float(rate) * duration_seconds)))
	var data := PackedByteArray()
	data.resize(frames * 2)
	for index in range(frames):
		var sample := int(sin(TAU * 440.0 * float(index) / float(rate)) * 6000.0)
		data.encode_s16(index * 2, sample)
	wav.data = data
	return wav


static func diagnostics_snapshot() -> Dictionary:
	var buses: Dictionary = {}
	for bus_value in [MASTER_BUS, MUSIC_BUS, SFX_BUS, AMBIENT_BUS]:
		var bus_name := str(bus_value)
		var index := AudioServer.get_bus_index(bus_name)
		if index == -1:
			buses[bus_name] = {"exists": false}
			continue
		buses[bus_name] = {
			"exists": true,
			"index": index,
			"volume_db": AudioServer.get_bus_volume_db(index),
			"mute": AudioServer.is_bus_mute(index),
			"send": AudioServer.get_bus_send(index),
		}
	var active := active_settings()
	var active_safe: Dictionary = {}
	for key in ["master", "music", "sfx", "ambient", "muted", "reduce_motion", "quality"]:
		active_safe[key] = active.get(key, default_settings().get(key))
	var loop_players: Array[Dictionary] = []
	for value in _loop_players:
		var player := value as AudioStreamPlayer
		if player == null or not is_instance_valid(player):
			continue
		if not player.playing and str(player.get_meta("audio_event_id", "")).is_empty():
			continue
		loop_players.append({
			"event_id": str(player.get_meta("audio_event_id", "")),
			"asset_id": str(player.get_meta("audio_asset_id", "")),
			"playing": player.playing,
			"bus": player.bus,
			"volume_db": player.volume_db,
			"pitch_scale": player.pitch_scale,
			"position_seconds": player.get_playback_position(),
			"stream": stream_diagnostics(player.stream),
		})
	var sfx_playing := 0
	for value in _sfx_players:
		var player := value as AudioStreamPlayer
		if player != null and is_instance_valid(player) and player.playing:
			sfx_playing += 1
	return {
		"driver": AudioServer.get_driver_name(),
		"mix_rate": AudioServer.get_mix_rate(),
		"output_latency_ms": AudioServer.get_output_latency() * 1000.0,
		"template": OS.has_feature("template"),
		"debug_build": OS.is_debug_build(),
		"backgrounded": _backgrounded,
		"manifest_path_exists": FileAccess.file_exists(MANIFEST_PATH),
		"manifest_loaded": _manifest_loaded,
		"event_count": _event_map.size(),
		"asset_count": _asset_defs.size(),
		"stream_cache_count": _stream_cache.size(),
		"variation_group_count": _variation_steps_by_asset.size(),
		"settings_exists": FileAccess.file_exists(SETTINGS_PATH),
		"active": active_safe,
		"buses": buses,
		"loop_players": loop_players,
		"sfx_playing": sfx_playing,
	}


static func stream_diagnostics(stream: AudioStream) -> Dictionary:
	if stream == null:
		return {"loaded": false}
	var info := {
		"loaded": true,
		"class": stream.get_class(),
		"length_seconds": stream.get_length(),
	}
	if stream is AudioStreamWAV:
		var wav := stream as AudioStreamWAV
		info["format"] = wav.format
		info["format_name"] = _wav_format_name(wav.format)
		info["mix_rate"] = wav.mix_rate
		info["stereo"] = wav.stereo
		info["data_bytes"] = wav.data.size()
		info["loop_mode"] = wav.loop_mode
		info["loop_begin"] = wav.loop_begin
		info["loop_end"] = wav.loop_end
	return info


static func _event_stream_summary(stream: AudioStream) -> Dictionary:
	var info := stream_diagnostics(stream)
	return {
		"loaded": bool(info.get("loaded", false)),
		"format": str(info.get("format_name", "")),
		"length_seconds": float(info.get("length_seconds", 0.0)),
		"mix_rate": int(info.get("mix_rate", 0)),
		"data_bytes": int(info.get("data_bytes", 0)),
		"loop_mode": int(info.get("loop_mode", 0)),
	}


static func _wav_format_name(format_value: int) -> String:
	match format_value:
		0:
			return "8bit"
		1:
			return "16bit"
		2:
			return "ima_adpcm"
		3:
			return "qoa"
		_:
			return "unknown"


static func _log_event_diagnostic_once(event_id: String, fields: Dictionary) -> void:
	if not diagnostics_enabled() or _diag_events_logged.has(event_id):
		return
	_diag_events_logged[event_id] = true
	var payload := {"event_id": event_id}
	payload.merge(fields, true)
	log_diagnostics("event", payload)


static func _log_stream_load_failure_once(file_path: String, reason: String) -> void:
	if not diagnostics_enabled() or _diag_load_failures_logged.has(file_path):
		return
	_diag_load_failures_logged[file_path] = true
	log_diagnostics("stream_load_failed", {"file_path": file_path, "failure_reason": reason})


static func _play_result(ok: bool, reason: String, event_id: String, asset_id: String = "", bus: String = "", is_loop: bool = false) -> Dictionary:
	return {
		"ok": ok,
		"reason": reason,
		"event_id": event_id,
		"asset_id": asset_id,
		"bus": bus,
		"loop": is_loop,
	}


static func _clamp_volume(value: Variant, fallback: float = 1.0) -> float:
	if not (value is float or value is int):
		return clampf(fallback, 0.0, 1.0)
	return clampf(float(value), 0.0, 1.0)
