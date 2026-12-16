class_name WarfireAudioManager
extends RefCounted

const SETTINGS_PATH := "user://audio_settings.json"
const MASTER_BUS := "Master"
const MUSIC_BUS := "Music"
const SFX_BUS := "SFX"
const AMBIENT_BUS := "Ambient"
const MANAGED_BUSES := [MUSIC_BUS, SFX_BUS, AMBIENT_BUS]
const VOLUME_KEYS := ["master", "music", "sfx", "ambient"]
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

static var _backgrounded: bool = false
static var _saved_background_mutes: Dictionary = {}


static func default_settings() -> Dictionary:
	return {"master": 1.0, "music": 0.8, "sfx": 0.9, "ambient": 0.7, "muted": false}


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
	var settings := default_settings()
	if not FileAccess.file_exists(path):
		return settings
	var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(path))
	if not parsed is Dictionary:
		return settings
	var data: Dictionary = parsed
	for key in VOLUME_KEYS:
		settings[key] = _clamp_volume(data.get(key, settings[key]), float(settings[key]))
	settings["muted"] = bool(data.get("muted", false))
	return settings


static func save_settings(settings: Dictionary, path: String = SETTINGS_PATH) -> Dictionary:
	var data: Dictionary = {}
	if FileAccess.file_exists(path):
		var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(path))
		if parsed is Dictionary:
			data = parsed
	for key in VOLUME_KEYS:
		data[key] = _clamp_volume(settings.get(key, data.get(key, default_settings()[key])), float(default_settings()[key]))
	data["muted"] = bool(settings.get("muted", data.get("muted", false)))
	var file := FileAccess.open(path, FileAccess.WRITE)
	if file == null:
		return {"ok": false, "error": "AUDIO_SETTINGS_WRITE_FAILED"}
	file.store_string(JSON.stringify(data, "", true))
	file.close()
	return {"ok": true, "error": "", "settings": load_settings(path)}


static func apply_settings(settings: Dictionary = {}) -> void:
	ensure_buses()
	var active := load_settings() if settings.is_empty() else settings
	for bus_value in [MASTER_BUS, MUSIC_BUS, SFX_BUS, AMBIENT_BUS]:
		var bus_name: String = str(bus_value)
		var index: int = AudioServer.get_bus_index(bus_name)
		if index == -1:
			continue
		var key: String = bus_name.to_lower()
		var default_volume: float = float(default_settings().get(key, 1.0))
		var volume: float = _clamp_volume(active.get(key, default_volume), default_volume)
		AudioServer.set_bus_volume_db(index, linear_to_db(maxf(volume, 0.0001)))
		AudioServer.set_bus_mute(index, volume <= 0.0001)
	var master_index := AudioServer.get_bus_index(MASTER_BUS)
	if master_index != -1 and bool(active.get("muted", false)):
		AudioServer.set_bus_mute(master_index, true)


static func set_master_muted(muted: bool) -> void:
	ensure_buses()
	var index := AudioServer.get_bus_index(MASTER_BUS)
	if index != -1:
		AudioServer.set_bus_mute(index, muted)


static func set_backgrounded(backgrounded: bool) -> void:
	ensure_buses()
	if backgrounded:
		if _backgrounded:
			return
		_saved_background_mutes.clear()
		for bus_value in [MUSIC_BUS, AMBIENT_BUS]:
			var bus_name: String = str(bus_value)
			var index: int = AudioServer.get_bus_index(bus_name)
			if index != -1:
				_saved_background_mutes[bus_name] = AudioServer.is_bus_mute(index)
				AudioServer.set_bus_mute(index, true)
		_backgrounded = true
		return
	if not _backgrounded:
		return
	for bus_key in _saved_background_mutes:
		var bus_name := str(bus_key)
		var index: int = AudioServer.get_bus_index(bus_name)
		if index != -1:
			AudioServer.set_bus_mute(index, bool(_saved_background_mutes[bus_name]))
	_saved_background_mutes.clear()
	_backgrounded = false


static func is_backgrounded() -> bool:
	return _backgrounded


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
	ids.sort()
	return ids


static func _clamp_volume(value: Variant, fallback: float = 1.0) -> float:
	if not (value is float or value is int):
		return clampf(fallback, 0.0, 1.0)
	return clampf(float(value), 0.0, 1.0)
