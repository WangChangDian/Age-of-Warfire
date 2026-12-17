class_name WarfireAudioManager
extends RefCounted

const SETTINGS_PATH := "user://audio_settings.json"
const MANIFEST_PATH := "res://assets/audio/AUDIO_MANIFEST.json"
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
		return _play_result(false, "EVENT_UNKNOWN", event_id)
	var asset: Dictionary = _asset_defs.get(primary_asset_id, {})
	if asset.is_empty():
		return _play_result(false, "ASSET_MISSING", event_id, primary_asset_id)
	var is_loop := bool(asset.get("loop", false))
	var bus := str(asset.get("bus", MUSIC_BUS if is_loop else SFX_BUS))
	if not bus in [MUSIC_BUS, SFX_BUS, AMBIENT_BUS]:
		bus = SFX_BUS
	var tree := _tree_from_context(context)
	if tree == null:
		return _play_result(false, "NO_SCENE_TREE", event_id, primary_asset_id, bus, is_loop)
	var now_usec := Time.get_ticks_usec()
	var cooldown_usec := int(float(options.get("cooldown_override", asset.get("cooldown_seconds", DEFAULT_SFX_COOLDOWN_SECONDS))) * 1_000_000.0)
	if not bool(options.get("bypass_cooldown", false)) and cooldown_usec > 0:
		var last_usec := int(_last_play_usec.get(event_id, -cooldown_usec - 1))
		if now_usec - last_usec < cooldown_usec:
			return _play_result(false, "COOLDOWN", event_id, primary_asset_id, bus, is_loop)
	_ensure_pool(tree)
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
		return _play_result(false, "POOL_UNAVAILABLE", event_id, primary_asset_id, bus, is_loop)
	var stream := _load_stream(str(asset.get("file", "")), is_loop)
	if stream == null:
		return _play_result(false, "ASSET_MISSING", event_id, primary_asset_id, bus, is_loop)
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
	return result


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


static func _ensure_pool(tree: SceneTree) -> void:
	if _pool_root != null and is_instance_valid(_pool_root):
		return
	var root := tree.root
	var existing := root.get_node_or_null(POOL_NODE_NAME)
	if existing == null:
		existing = Node.new()
		existing.name = POOL_NODE_NAME
		root.add_child(existing)
	_pool_root = existing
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


static func _load_stream(file_path: String, looped: bool) -> AudioStream:
	if file_path.is_empty():
		return null
	var base: AudioStream = null
	if _stream_cache.has(file_path):
		base = _stream_cache[file_path] as AudioStream
	else:
		var absolute := ProjectSettings.globalize_path(file_path)
		if not OS.has_feature("template") and FileAccess.file_exists(absolute):
			var raw_stream := AudioStreamWAV.load_from_file(absolute)
			if raw_stream is AudioStream:
				base = raw_stream as AudioStream
		if base == null and ResourceLoader.exists(file_path):
			var loaded := load(file_path)
			if loaded is AudioStream:
				base = loaded as AudioStream
		if base != null:
			_stream_cache[file_path] = base
	if base == null:
		return null
	if not looped:
		return base
	var loop_stream := base.duplicate() as AudioStream
	if loop_stream is AudioStreamWAV:
		var wav := loop_stream as AudioStreamWAV
		wav.loop_mode = AudioStreamWAV.LOOP_FORWARD
		wav.loop_begin = 0
		wav.loop_end = maxi(1, int(round(wav.get_length() * float(wav.mix_rate))))
	return loop_stream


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
