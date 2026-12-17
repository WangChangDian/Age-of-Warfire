class_name WarfireArtCatalog
extends RefCounted

const MANIFEST_PATH := "res://assets/art/ART_MANIFEST.json"
const QUALITY_TIERS := ["low", "medium", "high"]

var _loaded := false
var _atlas: Texture2D
var _frames: Dictionary = {}
var _manifest: Dictionary = {}
var _load_time_usec := 0
var _atlas_sha256 := ""
var _resource_asset_ids: Array[String] = []
var _building_profiles: Dictionary = {}
var _unit_profiles: Dictionary = {}
var _unit_sequences: Dictionary = {}


func ensure_loaded() -> bool:
	if _loaded:
		return _atlas != null and not _frames.is_empty()
	_loaded = true
	var started := Time.get_ticks_usec()
	if not FileAccess.file_exists(MANIFEST_PATH):
		_load_time_usec = Time.get_ticks_usec() - started
		return false
	var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(MANIFEST_PATH))
	if not parsed is Dictionary:
		_load_time_usec = Time.get_ticks_usec() - started
		return false
	_manifest = parsed as Dictionary
	var atlases: Array = _manifest.get("atlases", [])
	if atlases.is_empty() or not atlases[0] is Dictionary:
		_load_time_usec = Time.get_ticks_usec() - started
		return false
	var atlas := atlases[0] as Dictionary
	var atlas_file := str(atlas.get("file", ""))
	_atlas_sha256 = str(atlas.get("sha256", ""))
	if not OS.has_feature("template") and not atlas_file.is_empty():
		var image := Image.new()
		if image.load(ProjectSettings.globalize_path(atlas_file)) == OK:
			_atlas = ImageTexture.create_from_image(image)
	if _atlas == null and not atlas_file.is_empty() and ResourceLoader.exists(atlas_file):
		var resource: Resource = load(atlas_file)
		if resource is Texture2D:
			_atlas = resource as Texture2D
	if _atlas == null:
		_load_time_usec = Time.get_ticks_usec() - started
		return false
	var assets: Array = _manifest.get("assets", [])
	for raw_asset in assets:
		if not raw_asset is Dictionary:
			continue
		var asset := raw_asset as Dictionary
		var asset_id := str(asset.get("asset_id", ""))
		if asset_id.is_empty():
			continue
		var frame: Dictionary = asset.get("frame", {})
		var rect := Rect2(
			float(frame.get("x", 0)),
			float(frame.get("y", 0)),
			float(frame.get("w", 0)),
			float(frame.get("h", 0))
		)
		if rect.size.x <= 0.0 or rect.size.y <= 0.0:
			continue
		var anchor_values: Array = asset.get("render_anchor", [0.5, 0.5])
		var anchor := Vector2(
			float(anchor_values[0]) if anchor_values.size() > 0 else 0.5,
			float(anchor_values[1]) if anchor_values.size() > 1 else 0.5
		)
		var lod_raw: Variant = asset.get("lod", {})
		var lod: Dictionary = lod_raw if lod_raw is Dictionary else {}
		var animation_group_id := str(asset.get("animation_group_id", ""))
		var animation_frame := int(asset.get("animation_frame", 0))
		var frame_duration_ms := int(asset.get("frame_duration_ms", 0))
		_frames[asset_id] = {
			"rect": rect,
			"anchor": anchor,
			"display_scale": float(asset.get("display_scale", 1.0)),
			"kind": str(asset.get("kind", "")),
			"terrain_role": str(asset.get("terrain_role", "")),
			"content_tags": asset.get("content_tags", []),
			"render_state": str(asset.get("render_state", "normal")),
			"depleted_asset_id": str(asset.get("depleted_asset_id", "")),
			"lod": lod.duplicate(true),
			"animation_group_id": animation_group_id,
			"animation_frame": animation_frame,
			"frame_duration_ms": frame_duration_ms,
		}
		if str(asset.get("kind", "")) == "resource" and str(asset.get("render_state", "normal")) == "normal" and not (asset.get("content_tags", []) as Array).is_empty():
			_resource_asset_ids.append(asset_id)
		var visual_profile_id := str(asset.get("visual_profile_id", ""))
		var render_state := str(asset.get("render_state", ""))
		if not visual_profile_id.is_empty():
			if str(asset.get("kind", "")) == "building":
				if not _building_profiles.has(visual_profile_id):
					_building_profiles[visual_profile_id] = {}
				(_building_profiles[visual_profile_id] as Dictionary)[render_state] = asset_id
			elif str(asset.get("kind", "")) == "unit":
				if not _unit_profiles.has(visual_profile_id):
					_unit_profiles[visual_profile_id] = {}
				if animation_group_id.is_empty():
					(_unit_profiles[visual_profile_id] as Dictionary)[render_state] = asset_id
				else:
					if not _unit_sequences.has(visual_profile_id):
						_unit_sequences[visual_profile_id] = {}
					var sequence_states: Dictionary = _unit_sequences[visual_profile_id]
					if not sequence_states.has(render_state):
						sequence_states[render_state] = []
					(sequence_states[render_state] as Array).append({
						"asset_id": asset_id,
						"frame": animation_frame,
						"duration_ms": frame_duration_ms,
					})
					var profile_states_map: Dictionary = _unit_profiles[visual_profile_id]
					if animation_frame == 0 or not profile_states_map.has(render_state):
						profile_states_map[render_state] = asset_id
	for profile_id in _unit_sequences:
		var sequence_states: Dictionary = _unit_sequences[profile_id]
		for state_key in sequence_states:
			var sequence: Array = sequence_states[state_key]
			sequence.sort_custom(func(a: Dictionary, b: Dictionary) -> bool:
				return int(a.get("frame", 0)) < int(b.get("frame", 0))
			)
			if not sequence.is_empty():
				(_unit_profiles[profile_id] as Dictionary)[state_key] = str((sequence[0] as Dictionary).get("asset_id", ""))
	_resource_asset_ids.sort()
	_load_time_usec = Time.get_ticks_usec() - started
	return _atlas != null and not _frames.is_empty()


func is_ready() -> bool:
	return ensure_loaded()


func load_time_usec() -> int:
	ensure_loaded()
	return _load_time_usec


func atlas_sha256() -> String:
	ensure_loaded()
	return _atlas_sha256


func frame_count() -> int:
	ensure_loaded()
	return _frames.size()


func atlas_dimensions() -> Vector2i:
	ensure_loaded()
	if _atlas == null:
		return Vector2i.ZERO
	return Vector2i(_atlas.get_width(), _atlas.get_height())


func atlas_uncompressed_bytes_estimate() -> int:
	var dimensions := atlas_dimensions()
	return dimensions.x * dimensions.y * 4


func has_frame(asset_id: String) -> bool:
	ensure_loaded()
	return _frames.has(asset_id)


func resolve_frame_id(asset_id: String, quality: String = "high") -> String:
	ensure_loaded()
	if not _frames.has(asset_id):
		return ""
	var frame: Dictionary = _frames[asset_id]
	var tier := quality.to_lower()
	if not tier in QUALITY_TIERS:
		tier = "high"
	var lod: Dictionary = frame.get("lod", {})
	var resolved := str(lod.get(tier, asset_id))
	if _frames.has(resolved):
		return resolved
	return asset_id


func frame_rect(asset_id: String, quality: String = "high") -> Rect2:
	var resolved := resolve_frame_id(asset_id, quality)
	if resolved.is_empty():
		return Rect2()
	return (_frames[resolved] as Dictionary).get("rect", Rect2()) as Rect2


func frame_anchor(asset_id: String, quality: String = "high") -> Vector2:
	var resolved := resolve_frame_id(asset_id, quality)
	if resolved.is_empty():
		return Vector2(0.5, 0.5)
	return (_frames[resolved] as Dictionary).get("anchor", Vector2(0.5, 0.5)) as Vector2


func terrain_asset_id(role: String, variant: int = 0, quality: String = "high", theme_variant: int = 0) -> String:
	ensure_loaded()
	var highland := posmod(theme_variant, 2) == 1
	var base_id := ""
	if highland:
		match role:
			"grass":
				var highland_grass := ["terrain.highland.grass.a", "terrain.highland.grass.b", "terrain.highland.grass.c"]
				base_id = highland_grass[posmod(variant, highland_grass.size())]
			"transition":
				base_id = "terrain.highland.transition.dirt"
			"road":
				base_id = "terrain.highland.road"
			"rock":
				base_id = "terrain.highland.rock"
			"water":
				base_id = "terrain.highland.water.shallow"
			"shore":
				base_id = "terrain.highland.shore"
	else:
		match role:
			"grass":
				var meadow_grass := ["terrain.grass.a", "terrain.grass.b", "terrain.grass.c"]
				base_id = meadow_grass[posmod(variant, meadow_grass.size())]
			"transition":
				base_id = "terrain.transition.dirt"
			"road":
				base_id = "terrain.road"
			"rock":
				base_id = "terrain.rock"
			"water":
				base_id = "terrain.water.shallow"
			"shore":
				base_id = "terrain.shore"
	if base_id.is_empty():
		return ""
	return resolve_frame_id(base_id, quality)


func terrain_prop_id(prop: String, theme_variant: int = 0) -> String:
	ensure_loaded()
	var highland := posmod(theme_variant, 2) == 1
	match prop:
		"tuft":
			return "decor.dry_grass" if highland else "decor.grass.tuft"
		"flowers":
			return "decor.shrubs" if highland else "decor.flowers"
		"pebbles":
			return "decor.pebbles"
		"rock":
			return "natural.rock.highland" if highland else "natural.rock"
		"rock_large":
			return "natural.rock.highland.large" if highland else "natural.rock.large"
	return ""


func resource_asset_for_definition(definition: Dictionary, depleted: bool, quality: String = "high") -> String:
	ensure_loaded()
	var tags: Array = definition.get("tags", [])
	if tags.is_empty():
		return ""
	for asset_id in _resource_asset_ids:
		var frame: Dictionary = _frames.get(asset_id, {})
		var required_tags: Array = frame.get("content_tags", [])
		for required in required_tags:
			if str(required) in tags:
				if depleted:
					var depleted_id := str(frame.get("depleted_asset_id", ""))
					if _frames.has(depleted_id):
						return resolve_frame_id(depleted_id, quality)
				return resolve_frame_id(asset_id, quality)
	return ""


func building_asset_for_definition(definition: Dictionary, state: String = "normal", quality: String = "high") -> String:
	ensure_loaded()
	var visual_profile_id := str(definition.get("visual_profile_id", ""))
	var profile: Dictionary = _building_profiles.get(visual_profile_id, {})
	if profile.is_empty():
		return ""
	var asset_id := str(profile.get(state, profile.get("normal", "")))
	if asset_id.is_empty():
		return ""
	return resolve_frame_id(asset_id, quality)


func unit_asset_for_definition(definition: Dictionary, state: String = "idle", quality: String = "high") -> String:
	ensure_loaded()
	var visual_profile_id := str(definition.get("visual_profile_id", ""))
	var profile: Dictionary = _unit_profiles.get(visual_profile_id, {})
	if profile.is_empty():
		return ""
	var requested := state
	if quality.to_lower() == "low" and requested in ["attack", "hit", "gather"]:
		requested = "idle"
	var asset_id := str(profile.get(requested, ""))
	if asset_id.is_empty():
		for fallback_state in ["idle", "move", "gather"]:
			if profile.has(fallback_state):
				asset_id = str(profile[fallback_state])
				break
	if asset_id.is_empty():
		return ""
	return resolve_frame_id(asset_id, quality)


func unit_sequence_ids(visual_profile_id: String, state: String) -> Array[String]:
	ensure_loaded()
	var frames: Array[String] = []
	var profile_sequences: Dictionary = _unit_sequences.get(visual_profile_id, {})
	var sequence: Array = profile_sequences.get(state, [])
	for entry in sequence:
		if entry is Dictionary:
			frames.append(str((entry as Dictionary).get("asset_id", "")))
	return frames


func unit_sequence_for_definition(definition: Dictionary, state: String = "idle", quality: String = "high") -> Array[Dictionary]:
	ensure_loaded()
	var visual_profile_id := str(definition.get("visual_profile_id", ""))
	var tier := quality.to_lower()
	if not tier in QUALITY_TIERS:
		tier = "high"
	if tier == "low":
		var low_id := unit_asset_for_definition(definition, state, tier)
		if low_id.is_empty():
			return []
		return [{"asset_id": low_id, "duration_ms": 0}]
	var profile_sequences: Dictionary = _unit_sequences.get(visual_profile_id, {})
	if profile_sequences.has(state):
		var frames: Array[Dictionary] = []
		for entry in profile_sequences[state]:
			if not entry is Dictionary:
				continue
			var resolved := resolve_frame_id(str((entry as Dictionary).get("asset_id", "")), tier)
			if resolved.is_empty():
				continue
			frames.append({
				"asset_id": resolved,
				"duration_ms": maxi(1, int((entry as Dictionary).get("duration_ms", 160))),
			})
		if not frames.is_empty():
			return frames
	var fallback_id := unit_asset_for_definition(definition, state, tier)
	if fallback_id.is_empty():
		return []
	return [{"asset_id": fallback_id, "duration_ms": 0}]


func profile_states(kind: String, visual_profile_id: String) -> Array[String]:
	ensure_loaded()
	var source: Dictionary = _building_profiles if kind == "building" else _unit_profiles
	var profile: Dictionary = source.get(visual_profile_id, {})
	var states: Array[String] = []
	for state in profile.keys():
		states.append(str(state))
	states.sort()
	return states


func draw_frame(canvas: CanvasItem, asset_id: String, screen_position: Vector2, zoom: float, quality: String = "high", options: Dictionary = {}) -> bool:
	if canvas == null or not ensure_loaded():
		return false
	var resolved := resolve_frame_id(asset_id, quality)
	if resolved.is_empty():
		return false
	var frame: Dictionary = _frames[resolved]
	var rect: Rect2 = frame.get("rect", Rect2())
	var anchor: Vector2 = frame.get("anchor", Vector2(0.5, 0.5))
	var base_scale := float(options.get("display_scale", frame.get("display_scale", 1.0)))
	var scale_factor := base_scale * zoom
	var dest_size := rect.size * scale_factor
	var modulate: Color = options.get("modulate", Color.WHITE)
	var rotation := float(options.get("rotation", 0.0))
	if absf(rotation) > 0.001:
		canvas.draw_set_transform(screen_position, rotation, Vector2.ONE)
		var local_position := -Vector2(rect.size.x * anchor.x, rect.size.y * anchor.y) * scale_factor
		canvas.draw_texture_rect_region(_atlas, Rect2(local_position, dest_size), rect, modulate)
		canvas.draw_set_transform(Vector2.ZERO, 0.0, Vector2.ONE)
	else:
		var dest_position := screen_position - Vector2(rect.size.x * anchor.x, rect.size.y * anchor.y) * scale_factor
		canvas.draw_texture_rect_region(_atlas, Rect2(dest_position, dest_size), rect, modulate)
	return true


func atlas_texture() -> Texture2D:
	ensure_loaded()
	return _atlas
