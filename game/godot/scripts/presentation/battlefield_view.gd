class_name WarfireBattlefieldView
extends Control

signal entity_tapped(entity_id: int, screen_position: Vector2)
signal ground_tapped(cell: Vector2i)
signal box_selected(entity_ids: Array)
signal camera_changed(center: Vector2)

const DRAG_THRESHOLD := 24.0
const UNIT_HIT_RADIUS := 30.0
const TOUCH_MOUSE_GUARD_USEC := 250000
const TERRAIN_RENDER_SCALE := 1.5
const TERRAIN_MAX_TEXTURE_DIM := 4096.0
const TERRAIN_TOP_PADDING := 48.0
const BASE_MAX_ZOOM := 2.4
const CAMERA_FRAME_MARGIN := 12.0
const PAN_INERTIA_MIN_SPEED := 35.0
const PAN_INERTIA_MAX_SPEED := 1800.0
const PAN_INERTIA_DECAY := 6.0
const PAN_INERTIA_VELOCITY_SMOOTHING := 0.35
const ART_WATER_REGION_CELLS := 4
const TERRAIN_THEME_VARIANTS := 2
const UNIT_ANIMATION_REDRAW_USEC := 100000
const MAX_ENTITY_LABELS := 24

const ArtCatalogScript = preload("res://scripts/presentation/art_catalog.gd")
const AudioManager = preload("res://scripts/audio/audio_manager.gd")

var simulation: WarfireSimulationRunner
var team_observation
var human_player_id: int = 1
var human_team_id: int = 1
var input_modes: WarfireInputModeController
var projection := WarfireMapProjection.new()
var terrain_only: bool = false
var _terrain_texture: ImageTexture
var _terrain_scale: float = 1.0
var _terrain_bounds := Rect2()
var _terrain_building: bool = false
var _terrain_failed: bool = false
var _terrain_build_usec: int = 0
var art_catalog
var art_quality_override: String = ""
var selection: Array[int] = []
var build_preview_cell: Vector2i = Vector2i(-1, -1)
var build_preview_valid: bool = false
var build_preview_footprint: Vector2i = Vector2i.ONE
var attack_effects: Array[Dictionary] = []
var command_markers: Array[Dictionary] = []
var unit_death_effects: Array[Dictionary] = []
var pulse_effects: Array[Dictionary] = []
var _unit_hit_until_usec: Dictionary = {}
var unit_animation_time_override_ms: int = -1
var _next_unit_animation_redraw_usec: int = 0
var _visible_animated_unit_count: int = 0
var _entity_label_candidates: Array[Dictionary] = []
var _last_drawn_label_rects: Array[Rect2] = []
var _last_label_candidate_count: int = 0

var camera_center: Vector2 = Vector2.ZERO
var camera_frame_bottom_inset: float = 0.0
var zoom: float = 1.3
var min_zoom: float = 0.45
var max_zoom: float = 1.8

var _touches: Dictionary = {}
var _press_position: Vector2 = Vector2.ZERO
var _last_pointer: Vector2 = Vector2.ZERO
var _drag_active: bool = false
var _drag_max_distance: float = 0.0
var _touch_guard_until_us: int = 0
var _pinch_active: bool = false
var _pinch_distance: float = 0.0
var _pinch_midpoint: Vector2 = Vector2.ZERO
var _suppress_tap_until_release: bool = false
var _selection_rect: Rect2 = Rect2()
var _mouse_pointer_down: bool = false
var _probe_enabled: bool = false
var _probe_last_us: int = 0
var _probe_draw_us: int = 0
var _probe_map_us: int = 0
var _probe_entities_us: int = 0
var _probe_draws: int = 0
var _probe_tiles: int = 0
var _pan_velocity: Vector2 = Vector2.ZERO
var _pan_last_usec: int = 0
var _pan_inertia_active: bool = false


func _ready() -> void:
	mouse_filter = Control.MOUSE_FILTER_STOP
	clip_contents = true
	focus_mode = Control.FOCUS_ALL
	texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR
	_probe_enabled = OS.is_debug_build() and (
		OS.get_environment("WARFIRE_RUNTIME_PROBE") == "1"
		or FileAccess.file_exists("user://warfire_runtime_probe.flag")
	)
	_probe_last_us = Time.get_ticks_usec()
	resized.connect(_update_zoom_limits)
	_update_zoom_limits.call_deferred()


func configure(runner: WarfireSimulationRunner, player_id: int, modes: WarfireInputModeController) -> void:
	simulation = runner
	input_modes = modes
	_terrain_texture = null
	_terrain_bounds = Rect2()
	_terrain_building = false
	_terrain_failed = false
	_terrain_build_usec = 0
	_ensure_art_catalog()
	_update_zoom_limits()
	set_human_player(player_id, 1)
	_ensure_terrain_texture()


func _ensure_art_catalog() -> void:
	if art_catalog == null:
		art_catalog = ArtCatalogScript.new()
	if art_catalog != null and art_catalog.has_method("ensure_loaded"):
		art_catalog.ensure_loaded()


func _effective_art_quality() -> String:
	if art_quality_override in ["low", "medium", "high"]:
		return art_quality_override
	var quality := AudioManager.quality_tier()
	return quality if quality in ["low", "medium", "high"] else "high"


func _vfx_motion_enabled() -> bool:
	return not AudioManager.is_reduced_motion_enabled()


func get_art_metrics() -> Dictionary:
	var cells := 0
	if simulation != null and simulation.map_state != null:
		cells = simulation.map_state.size_cells.x * simulation.map_state.size_cells.y
	var catalog_ready: bool = false
	if art_catalog != null and art_catalog.has_method("is_ready"):
		catalog_ready = bool(art_catalog.is_ready())
	return {
		"quality": _effective_art_quality(),
		"catalog_ready": catalog_ready,
		"catalog_load_usec": int(art_catalog.load_time_usec()) if catalog_ready else 0,
		"atlas_frames": int(art_catalog.frame_count()) if catalog_ready else 0,
		"atlas_dimensions": art_catalog.atlas_dimensions() if catalog_ready else Vector2i.ZERO,
		"atlas_uncompressed_bytes_estimate": int(art_catalog.atlas_uncompressed_bytes_estimate()) if catalog_ready else 0,
		"terrain_build_usec": _terrain_build_usec,
		"terrain_texture_ready": _terrain_texture != null,
		"map_cells": cells,
		"terrain_theme_variant": _terrain_theme_variant(),
		"unit_animation_redraw_interval_usec": UNIT_ANIMATION_REDRAW_USEC,
		"visible_animated_units": _visible_animated_unit_count,
		"vfx_art_assets_enabled": _effective_art_quality() != "low",
		"vfx_motion_enabled": _vfx_motion_enabled(),
		"max_entity_labels": MAX_ENTITY_LABELS,
		"label_rendering_mode": "deterministic_no_overlap",
	}


func set_human_player(player_id: int, team_id: int) -> void:
	human_player_id = player_id
	human_team_id = team_id
	_refresh_team_observation()
	if simulation == null or simulation.world == null:
		return
	var base := _find_main_base(human_player_id)
	if base != null:
		camera_center = projection.cell_to_local(Vector2(base.cell))
	_clamp_camera()
	queue_redraw()


func set_selection(entity_ids: Array) -> void:
	selection.clear()
	for value in entity_ids:
		selection.append(int(value))
	selection.sort()
	queue_redraw()


func set_build_preview(cell: Vector2i, valid: bool, footprint: Vector2i) -> void:
	build_preview_cell = cell
	build_preview_valid = valid
	build_preview_footprint = footprint
	queue_redraw()


func clear_build_preview() -> void:
	build_preview_cell = Vector2i(-1, -1)
	build_preview_valid = false
	build_preview_footprint = Vector2i.ONE
	queue_redraw()


func add_attack_effect(attacker_cell: Vector2i, target_cell: Vector2i, team_id: int, attacker_definition_id: String = "", ranged: bool = false) -> void:
	attack_effects.append({
		"from": attacker_cell,
		"to": target_cell,
		"team_id": team_id,
		"definition_id": attacker_definition_id,
		"ranged": ranged,
		"life": 0.22,
		"max_life": 0.22,
	})
	if attack_effects.size() > 32:
		attack_effects.pop_front()
	queue_redraw()


func note_unit_hit(entity_id: int) -> void:
	if entity_id <= 0:
		return
	_unit_hit_until_usec[entity_id] = Time.get_ticks_usec() + 170000


func add_unit_death_effect(cell: Vector2i, definition_id: String, team_id: int) -> void:
	var asset_id := ""
	var frame_entries: Array[Dictionary] = []
	if art_catalog != null and art_catalog.has_method("is_ready") and bool(art_catalog.is_ready()) and simulation != null:
		var definition: Dictionary = simulation.registry.units.get(definition_id, {})
		var quality := _effective_art_quality()
		var sequence: Array[Dictionary] = art_catalog.unit_sequence_for_definition(definition, "death", quality)
		for frame_item in sequence:
			var frame_asset := str(frame_item.get("asset_id", ""))
			if frame_asset.is_empty():
				continue
			frame_entries.append({
				"asset_id": frame_asset,
				"duration_ms": maxi(1, int(frame_item.get("duration_ms", 160))),
			})
		if frame_entries.is_empty():
			asset_id = str(art_catalog.unit_asset_for_definition(definition, "death", quality))
			if not asset_id.is_empty():
				frame_entries.append({"asset_id": asset_id, "duration_ms": 1})
		else:
			asset_id = str(frame_entries[0].get("asset_id", ""))
	unit_death_effects.append({
		"cell": cell,
		"definition_id": definition_id,
		"team_id": team_id,
		"asset_id": asset_id,
		"frame_entries": frame_entries,
		"life": 0.55,
		"max_life": 0.55,
	})
	if unit_death_effects.size() > 24:
		unit_death_effects.pop_front()
	queue_redraw()


func add_world_pulse(cell: Vector2i, kind: String, team_id: int = 1) -> void:
	pulse_effects.append({
		"cell": cell,
		"kind": kind,
		"team_id": team_id,
		"life": 0.75,
		"max_life": 0.75,
	})
	if pulse_effects.size() > 16:
		pulse_effects.pop_front()
	queue_redraw()


func add_command_marker(cell: Vector2i, kind: String) -> void:
	command_markers.append({
		"cell": cell,
		"kind": kind,
		"life": 0.8,
		"max_life": 0.8,
	})
	queue_redraw()


func set_camera_frame_bottom_inset(value: float) -> void:
	camera_frame_bottom_inset = maxf(0.0, value)
	_update_zoom_limits()


func focus_cell(cell: Vector2i) -> void:
	camera_center = projection.cell_to_local(Vector2(cell))
	_clamp_camera()
	camera_changed.emit(camera_center)
	queue_redraw()


func get_camera_cell_center() -> Vector2:
	return projection.local_to_cell(camera_center)


func get_camera_view_rect() -> Rect2:
	if zoom <= 0.0:
		return Rect2()
	var visible_size := size / zoom
	return Rect2(camera_center - visible_size * 0.5, visible_size)


func _gui_input(event: InputEvent) -> void:
	if event is InputEventScreenTouch:
		_handle_screen_touch(event)
	elif event is InputEventScreenDrag:
		_handle_screen_drag(event)
	elif event is InputEventMouseButton:
		_handle_mouse_button(event)
	elif event is InputEventMouseMotion:
		_handle_mouse_motion(event)


func set_team_observation(value) -> void:
	team_observation = value
	queue_redraw()


func _refresh_team_observation() -> void:
	if simulation == null:
		team_observation = null
		return
	team_observation = simulation.get_team_observation(human_team_id)


func _process(delta: float) -> void:
	var animation_due := false
	if _visible_animated_unit_count > 0 and _effective_art_quality() != "low" and _vfx_motion_enabled():
		var now_usec := Time.get_ticks_usec()
		if now_usec >= _next_unit_animation_redraw_usec:
			_next_unit_animation_redraw_usec = now_usec + UNIT_ANIMATION_REDRAW_USEC
			animation_due = true
	if not _pan_inertia_active and attack_effects.is_empty() and command_markers.is_empty() and unit_death_effects.is_empty() and pulse_effects.is_empty() and not animation_due:
		return
	if _pan_inertia_active:
		var before := camera_center
		camera_center += _pan_velocity * delta
		_clamp_camera()
		if camera_center.distance_squared_to(before) < 0.0001:
			_pan_velocity = Vector2.ZERO
			_pan_inertia_active = false
		else:
			_pan_velocity *= exp(-PAN_INERTIA_DECAY * delta)
			if _pan_velocity.length() < PAN_INERTIA_MIN_SPEED:
				_pan_velocity = Vector2.ZERO
				_pan_inertia_active = false
			camera_changed.emit(camera_center)
	for index in range(attack_effects.size() - 1, -1, -1):
		attack_effects[index]["life"] = float(attack_effects[index].get("life", 0.0)) - delta
		if float(attack_effects[index]["life"]) <= 0.0:
			attack_effects.remove_at(index)
	for index in range(command_markers.size() - 1, -1, -1):
		command_markers[index]["life"] = float(command_markers[index].get("life", 0.0)) - delta
		if float(command_markers[index]["life"]) <= 0.0:
			command_markers.remove_at(index)
	for index in range(unit_death_effects.size() - 1, -1, -1):
		unit_death_effects[index]["life"] = float(unit_death_effects[index].get("life", 0.0)) - delta
		if float(unit_death_effects[index]["life"]) <= 0.0:
			unit_death_effects.remove_at(index)
	for index in range(pulse_effects.size() - 1, -1, -1):
		pulse_effects[index]["life"] = float(pulse_effects[index].get("life", 0.0)) - delta
		if float(pulse_effects[index]["life"]) <= 0.0:
			pulse_effects.remove_at(index)
	queue_redraw()


func _handle_screen_touch(event: InputEventScreenTouch) -> void:
	_last_pointer = event.position
	if event.pressed:
		_touch_guard_until_us = Time.get_ticks_usec() + TOUCH_MOUSE_GUARD_USEC
		_pan_inertia_active = false
		_pan_velocity = Vector2.ZERO
		_pan_last_usec = Time.get_ticks_usec()
		_touches[event.index] = event.position
		if _touches.size() == 1:
			_press_position = event.position
			_drag_active = false
			_drag_max_distance = 0.0
			_pinch_active = false
			_selection_rect = Rect2(event.position, Vector2.ZERO)
			queue_redraw()
		elif _touches.size() >= 2:
			_pinch_active = true
			_suppress_tap_until_release = true
			_drag_active = false
			_selection_rect = Rect2()
			_seed_pinch()
			queue_redraw()
		return
	_touch_guard_until_us = Time.get_ticks_usec() + TOUCH_MOUSE_GUARD_USEC
	var was_pinch := _pinch_active
	_touches.erase(event.index)
	if _suppress_tap_until_release:
		if _touches.is_empty():
			_suppress_tap_until_release = false
			_pinch_active = false
			_pinch_distance = 0.0
			_pinch_midpoint = Vector2.ZERO
		return
	if was_pinch:
		if _touches.size() < 2:
			_pinch_active = false
			_pinch_distance = 0.0
			_pinch_midpoint = Vector2.ZERO
		return
	var release_distance := event.position.distance_to(_press_position)
	var was_drag := _drag_active or _drag_max_distance >= DRAG_THRESHOLD or release_distance >= DRAG_THRESHOLD
	if was_drag:
		if input_modes != null and input_modes.mode == WarfireInputModeController.Mode.BOX_SELECT:
			_emit_box_selection(_selection_rect)
		else:
			_start_pan_inertia()
		_drag_active = false
		_drag_max_distance = 0.0
		_selection_rect = Rect2()
		queue_redraw()
		return
	_handle_tap(event.position)


func _handle_screen_drag(event: InputEventScreenDrag) -> void:
	_touch_guard_until_us = Time.get_ticks_usec() + TOUCH_MOUSE_GUARD_USEC
	_last_pointer = event.position
	_touches[event.index] = event.position
	if _touches.size() >= 2:
		var points: Array = _touches.values()
		if points.size() < 2:
			return
		var midpoint: Vector2 = (points[0] + points[1]) * 0.5
		var distance: float = points[0].distance_to(points[1])
		if not _pinch_active:
			_pinch_active = true
			_press_position = midpoint
			_seed_pinch()
			return
		var old_distance := _pinch_distance
		var old_midpoint := _pinch_midpoint
		if old_distance <= 1.0:
			_seed_pinch()
			return
		if distance > 1.0:
			var local_before := _screen_to_local(old_midpoint)
			var new_zoom := clampf(zoom * (distance / old_distance), min_zoom, max_zoom)
			zoom = new_zoom
			# The anchor already includes midpoint translation. Do not subtract
			# the midpoint delta a second time, or the map slides twice as far.
			camera_center = local_before - (midpoint - size * 0.5) / zoom
			# Pinch anchor is authoritative. Clamping here would move the
			# world point under the midpoint and make the map feel offset.
			# Boundary recovery belongs to one-finger pan/focus, not an
			# active two-finger zoom.
		_pinch_distance = distance
		_pinch_midpoint = midpoint
		camera_changed.emit(camera_center)
		queue_redraw()
		return
	if _touches.size() != 1:
		return
	_drag_max_distance = maxf(_drag_max_distance, event.position.distance_to(_press_position))
	if _drag_max_distance >= DRAG_THRESHOLD:
		_drag_active = true
	if not _drag_active:
		return
	if input_modes != null and input_modes.mode == WarfireInputModeController.Mode.BOX_SELECT:
		_selection_rect = _rect_from_points(_press_position, event.position)
	else:
		var now_usec := Time.get_ticks_usec()
		var delta_seconds := maxf(float(now_usec - _pan_last_usec) / 1000000.0, 0.001)
		var delta_local := -event.relative / zoom
		var instant_velocity := (delta_local / delta_seconds).limit_length(PAN_INERTIA_MAX_SPEED)
		camera_center += delta_local
		_pan_velocity = _pan_velocity.lerp(instant_velocity, PAN_INERTIA_VELOCITY_SMOOTHING)
		_pan_last_usec = now_usec
		_clamp_camera()
		camera_changed.emit(camera_center)
	queue_redraw()


func _seed_pinch() -> void:
	var points: Array = _touches.values()
	if points.size() < 2:
		_pinch_distance = 0.0
		_pinch_midpoint = Vector2.ZERO
		return
	_pinch_distance = points[0].distance_to(points[1])
	_pinch_midpoint = (points[0] + points[1]) * 0.5


func _start_pan_inertia() -> void:
	if input_modes == null or input_modes.mode != WarfireInputModeController.Mode.DEFAULT:
		_pan_velocity = Vector2.ZERO
		_pan_inertia_active = false
		return
	if _pan_velocity.length() < PAN_INERTIA_MIN_SPEED:
		_pan_velocity = Vector2.ZERO
		_pan_inertia_active = false
		return
	_pan_velocity = _pan_velocity.limit_length(PAN_INERTIA_MAX_SPEED)
	_pan_inertia_active = true


func _handle_mouse_button(event: InputEventMouseButton) -> void:
	if event.button_index != MOUSE_BUTTON_LEFT:
		return
	if Time.get_ticks_usec() < _touch_guard_until_us:
		return
	_last_pointer = event.position
	if event.pressed:
		_mouse_pointer_down = true
		_press_position = event.position
		_drag_active = false
		_drag_max_distance = 0.0
		_selection_rect = Rect2(event.position, Vector2.ZERO)
	else:
		if not _mouse_pointer_down:
			return
		_mouse_pointer_down = false
		var release_distance := event.position.distance_to(_press_position)
		var was_drag := _drag_active or _drag_max_distance >= DRAG_THRESHOLD or release_distance >= DRAG_THRESHOLD
		if was_drag:
			if input_modes != null and input_modes.mode == WarfireInputModeController.Mode.BOX_SELECT:
				_emit_box_selection(_selection_rect)
			_drag_active = false
			_drag_max_distance = 0.0
			_selection_rect = Rect2()
			queue_redraw()
		else:
			_handle_tap(event.position)


func _handle_mouse_motion(event: InputEventMouseMotion) -> void:
	_last_pointer = event.position
	if not _mouse_pointer_down:
		return
	_drag_max_distance = maxf(_drag_max_distance, event.position.distance_to(_press_position))
	if _drag_max_distance >= DRAG_THRESHOLD:
		_drag_active = true
	if not _drag_active:
		return
	if input_modes != null and input_modes.mode == WarfireInputModeController.Mode.BOX_SELECT:
		_selection_rect = _rect_from_points(_press_position, event.position)
	else:
		camera_center -= event.relative / zoom
		_clamp_camera()
		camera_changed.emit(camera_center)
	queue_redraw()


func _handle_tap(screen_position: Vector2) -> void:
	var entity_id := _hit_test(screen_position)
	if entity_id != 0:
		entity_tapped.emit(entity_id, screen_position)
	else:
		ground_tapped.emit(_screen_to_cell(screen_position))


func _emit_box_selection(rect: Rect2) -> void:
	var normalized := rect.abs()
	var selected: Array[int] = []
	for entity_id in simulation.world.entity_ids_sorted(WarfireEntityState.Kind.UNIT):
		var unit := simulation.world.get_entity(entity_id)
		if unit.owner_id != human_player_id:
			continue
		if normalized.has_point(_screen_for_entity(unit)):
			selected.append(unit.entity_id)
	box_selected.emit(selected)


func _hit_test(screen_position: Vector2) -> int:
	if simulation == null:
		return 0
	var best_id := 0
	var best_distance := INF
	var best_priority := 99
	var interactive_ids: Array[int] = []
	if team_observation != null:
		interactive_ids = team_observation.get_interactive_entity_ids_sorted()
	else:
		interactive_ids = simulation.world.entity_ids_sorted()
	for entity_id in interactive_ids:
		var entity := simulation.world.get_entity(entity_id)
		if entity == null:
			continue
		var entity_position := _screen_for_entity(entity)
		var distance := entity_position.distance_to(screen_position)
		var priority := 5
		var radius := UNIT_HIT_RADIUS * zoom
		if entity.kind == WarfireEntityState.Kind.BUILDING:
			priority = 3
			radius = (72.0 if entity.has_tag("tag.main_base") else 54.0) * zoom
		elif entity.kind == WarfireEntityState.Kind.RESOURCE:
			priority = 2
			radius = 28.0 * zoom
		else:
			priority = 1
		if distance <= radius and (priority < best_priority or (priority == best_priority and distance < best_distance)):
			best_id = entity.entity_id
			best_distance = distance
			best_priority = priority
	return best_id


func _screen_for_entity(entity: WarfireEntityState) -> Vector2:
	if entity.kind == WarfireEntityState.Kind.UNIT:
		return _screen_for_world(Vector2(entity.pos_q) / WarfireEntityState.Q_PER_CELL)
	return _screen_for_cell(entity.cell)


func _screen_for_cell(cell: Vector2i) -> Vector2:
	return _screen_for_world(Vector2(cell))


func _screen_for_world(world_cell: Vector2) -> Vector2:
	return size * 0.5 + (projection.cell_to_local(world_cell) - camera_center) * zoom


func _screen_to_local(screen_position: Vector2) -> Vector2:
	return (screen_position - size * 0.5) / zoom + camera_center


func _screen_to_cell(screen_position: Vector2) -> Vector2i:
	var world := projection.local_to_cell(_screen_to_local(screen_position))
	return Vector2i(roundi(world.x), roundi(world.y))


func _map_local_bounds() -> Rect2:
	var map_size := simulation.map_state.size_cells
	var cw := projection.cell_width
	var ch := projection.cell_height
	var min_local := Vector2(-map_size.y * cw * 0.5, -ch * 0.5)
	var max_local := Vector2(map_size.x * cw * 0.5, (map_size.x + map_size.y - 1) * ch * 0.5)
	return Rect2(min_local, max_local - min_local)


func _map_corner_points() -> Array[Vector2]:
	var map_size := simulation.map_state.size_cells
	var cw := projection.cell_width
	var ch := projection.cell_height
	return [
		Vector2(0, -ch * 0.5),
		Vector2(map_size.x * cw * 0.5, (map_size.x - 1) * ch * 0.5),
		Vector2(-map_size.y * cw * 0.5, (map_size.y - 1) * ch * 0.5),
		Vector2((map_size.x - map_size.y) * cw * 0.5, (map_size.x + map_size.y - 1) * ch * 0.5),
	]


func _camera_frame_rect() -> Rect2:
	var margin := minf(CAMERA_FRAME_MARGIN, minf(size.x, size.y) * 0.25)
	var height := maxf(1.0, size.y - camera_frame_bottom_inset - margin * 2.0)
	return Rect2(Vector2(margin, margin), Vector2(maxf(1.0, size.x - margin * 2.0), height))


func _camera_center_limits() -> Array[Vector2]:
	var bounds := _map_local_bounds()
	var frame := _camera_frame_rect()
	var screen_center := size * 0.5
	var safe_zoom := maxf(zoom, 0.0001)
	# Limits that keep the whole map inside the playable frame. When the map
	# is larger than the frame, use the complementary cover limits instead.
	var inside_min := bounds.end - (frame.end - screen_center) / safe_zoom
	var inside_max := bounds.position + (screen_center - frame.position) / safe_zoom
	var cover_min := bounds.position + (screen_center - frame.position) / safe_zoom
	var cover_max := bounds.end - (frame.end - screen_center) / safe_zoom
	var map_on_screen := bounds.size * safe_zoom
	var lower := Vector2.ZERO
	var upper := Vector2.ZERO
	if map_on_screen.x <= frame.size.x:
		lower.x = inside_min.x
		upper.x = inside_max.x
	else:
		lower.x = cover_min.x
		upper.x = cover_max.x
	if map_on_screen.y <= frame.size.y:
		lower.y = inside_min.y
		upper.y = inside_max.y
	else:
		lower.y = cover_min.y
		upper.y = cover_max.y
	# At minimum zoom the map is framed between the HUD clearance lines. As
	# zoom grows, progressively permit the camera center to reach the map AABB
	# corners, allowing corners to be centered with map-external background.
	var blend := smoothstep(0.0, 1.0, clampf(inverse_lerp(min_zoom, max_zoom, safe_zoom), 0.0, 1.0))
	var min_center := lower.lerp(bounds.position, blend)
	var max_center := upper.lerp(bounds.end, blend)
	min_center.x = maxf(min_center.x, bounds.position.x)
	min_center.y = maxf(min_center.y, bounds.position.y)
	max_center.x = minf(max_center.x, bounds.end.x)
	max_center.y = minf(max_center.y, bounds.end.y)
	if min_center.x > max_center.x:
		var center_x := (min_center.x + max_center.x) * 0.5
		min_center.x = center_x
		max_center.x = center_x
	if min_center.y > max_center.y:
		var center_y := (min_center.y + max_center.y) * 0.5
		min_center.y = center_y
		max_center.y = center_y
	return [min_center, max_center]


func _update_zoom_limits() -> void:
	if simulation == null or simulation.map_state == null or size.x <= 1.0 or size.y <= 1.0:
		return
	var bounds := _map_local_bounds()
	var frame := _camera_frame_rect()
	# Fit the whole map into the playable frame at minimum zoom. This keeps
	# the HUD clearance outside the map instead of letting the map drift into
	# a corner and leaving a mostly-black viewport.
	var fit := minf(frame.size.x / maxf(1.0, bounds.size.x), frame.size.y / maxf(1.0, bounds.size.y))
	min_zoom = maxf(0.05, fit)
	max_zoom = maxf(BASE_MAX_ZOOM, min_zoom * 1.5)
	zoom = clampf(zoom, min_zoom, max_zoom)
	_clamp_camera()
	queue_redraw()


func _map_shape_polygon() -> PackedVector2Array:
	var corners := _map_corner_points()
	return PackedVector2Array([corners[0], corners[1], corners[3], corners[2]])


func _clamp_to_map_shape(point: Vector2) -> Vector2:
	var polygon := _map_shape_polygon()
	if Geometry2D.is_point_in_polygon(point, polygon):
		return point
	var closest := polygon[0]
	var closest_distance := INF
	for index in range(polygon.size()):
		var candidate := Geometry2D.get_closest_point_to_segment(point, polygon[index], polygon[(index + 1) % polygon.size()])
		var distance := point.distance_squared_to(candidate)
		if distance < closest_distance:
			closest_distance = distance
			closest = candidate
	return closest


func _clamp_camera() -> void:
	if simulation == null or simulation.map_state == null:
		return
	var limits := _camera_center_limits()
	var bounded := Vector2(
		clampf(camera_center.x, limits[0].x, limits[1].x),
		clampf(camera_center.y, limits[0].y, limits[1].y)
	)
	# AABB corners can lie outside the diamond map. Clamp the camera center to
	# the actual map polygon so at least the center of the viewport remains on
	# map content instead of allowing a fully black screen.
	camera_center = _clamp_to_map_shape(bounded)


func _rect_from_points(a: Vector2, b: Vector2) -> Rect2:
	return Rect2(minf(a.x, b.x), minf(a.y, b.y), absf(a.x - b.x), absf(a.y - b.y))


func _draw() -> void:
	_visible_animated_unit_count = 0
	if terrain_only:
		_draw_map_tiles()
		return
	var draw_started_us := Time.get_ticks_usec() if _probe_enabled else 0
	draw_rect(Rect2(Vector2.ZERO, size), Color(0.045, 0.052, 0.045))
	if simulation == null or simulation.map_state == null:
		return
	var map_started_us := Time.get_ticks_usec() if _probe_enabled else 0
	if _terrain_texture == null:
		_ensure_terrain_texture()
		_draw_map_tiles()
	else:
		_draw_terrain_texture()
	_draw_fog_overlay()
	var map_us := Time.get_ticks_usec() - map_started_us if _probe_enabled else 0
	var entities_started_us := Time.get_ticks_usec() if _probe_enabled else 0
	_entity_label_candidates.clear()
	_draw_entities()
	_draw_unit_death_effects()
	var entities_us := Time.get_ticks_usec() - entities_started_us if _probe_enabled else 0
	_draw_command_markers()
	_draw_attack_effects()
	_draw_pulse_effects()
	_draw_selection_markers()
	_draw_entity_labels()
	_draw_input_overlay()
	_flush_draw_probe(draw_started_us, map_us, entities_us)


func _ensure_terrain_texture() -> void:
	if terrain_only or _terrain_building or _terrain_failed or _terrain_texture != null:
		return
	if simulation == null or simulation.map_state == null or not is_inside_tree():
		return
	if DisplayServer.get_name() == "headless":
		return
	_build_terrain_texture()


func _build_terrain_texture() -> void:
	_terrain_building = true
	_terrain_build_usec = 0
	var build_started_usec := Time.get_ticks_usec()
	var local_bounds := _map_local_bounds()
	var render_scale := TERRAIN_RENDER_SCALE
	var pixel_size := local_bounds.size * render_scale
	var max_dim := maxf(pixel_size.x, pixel_size.y)
	if max_dim > TERRAIN_MAX_TEXTURE_DIM:
		render_scale *= TERRAIN_MAX_TEXTURE_DIM / max_dim
		pixel_size = local_bounds.size * render_scale
	var viewport_size := Vector2i(ceili(pixel_size.x), ceili(pixel_size.y))
	var viewport := SubViewport.new()
	viewport.size = viewport_size
	viewport.transparent_bg = true
	viewport.disable_3d = true
	viewport.render_target_update_mode = SubViewport.UPDATE_ONCE
	add_child(viewport)
	var layer := WarfireBattlefieldView.new()
	layer.terrain_only = true
	layer.simulation = simulation
	layer.projection = projection
	layer.art_catalog = art_catalog
	layer.art_quality_override = art_quality_override
	layer.camera_center = local_bounds.get_center()
	layer.zoom = render_scale
	layer.size = Vector2(viewport_size)
	layer.position = Vector2.ZERO
	viewport.add_child(layer)
	await RenderingServer.frame_post_draw
	await RenderingServer.frame_post_draw
	var viewport_texture := viewport.get_texture()
	var image: Image = viewport_texture.get_image() if viewport_texture != null else null
	if image != null and not image.is_empty():
		_terrain_texture = ImageTexture.create_from_image(image)
		_terrain_scale = render_scale
		_terrain_bounds = local_bounds
		queue_redraw()
	else:
		_terrain_failed = true
	_terrain_build_usec = Time.get_ticks_usec() - build_started_usec
	viewport.queue_free()
	_terrain_building = false


func _draw_terrain_texture() -> void:
	if _terrain_texture == null:
		return
	var texture_size := _terrain_texture.get_size()
	var screen_origin := size * 0.5 + (_terrain_bounds.position - camera_center) * zoom
	var draw_size := texture_size * (zoom / _terrain_scale)
	draw_texture_rect(_terrain_texture, Rect2(screen_origin, draw_size), false)


func _flush_draw_probe(draw_started_us: int, map_us: int, entities_us: int) -> void:
	if not _probe_enabled:
		return
	var now_us := Time.get_ticks_usec()
	_probe_draws += 1
	_probe_draw_us += now_us - draw_started_us
	_probe_map_us += map_us
	_probe_entities_us += entities_us
	if now_us - _probe_last_us < 1_000_000:
		return
	print("WARFIRE_DRAW_PROBE draws=%d tiles=%.1f draw_ms=%.2f map_ms=%.2f entities_ms=%.2f" % [
		_probe_draws,
		float(_probe_tiles) / maxf(1.0, float(_probe_draws)),
		float(_probe_draw_us) / 1000.0 / maxf(1.0, float(_probe_draws)),
		float(_probe_map_us) / 1000.0 / maxf(1.0, float(_probe_draws)),
		float(_probe_entities_us) / 1000.0 / maxf(1.0, float(_probe_draws)),
	])
	_probe_last_us = now_us
	_probe_draws = 0
	_probe_draw_us = 0
	_probe_map_us = 0
	_probe_entities_us = 0
	_probe_tiles = 0


func _draw_fog_overlay() -> void:
	if team_observation == null or simulation == null or simulation.map_state == null:
		return
	var map_size := simulation.map_state.size_cells
	var corners := [
		_screen_to_cell(Vector2.ZERO),
		_screen_to_cell(Vector2(size.x, 0)),
		_screen_to_cell(Vector2(0, size.y)),
		_screen_to_cell(Vector2(size.x, size.y)),
	]
	var min_x := map_size.x
	var max_x := -1
	var min_y := map_size.y
	var max_y := -1
	for corner in corners:
		min_x = mini(min_x, corner.x)
		max_x = maxi(max_x, corner.x)
		min_y = mini(min_y, corner.y)
		max_y = maxi(max_y, corner.y)
	for y in range(maxi(0, min_y - 2), mini(map_size.y - 1, max_y + 2) + 1):
		var x := maxi(0, min_x - 2)
		var row_end := mini(map_size.x - 1, max_x + 2)
		while x <= row_end:
			var state: int = team_observation.get_cell_state(Vector2i(x, y))
			var start_x := x
			x += 1
			while x <= row_end and team_observation.get_cell_state(Vector2i(x, y)) == state:
				x += 1
			if int(state) == 2:
				continue
			var color := Color(0.01, 0.01, 0.01, 0.92) if int(state) == 0 else Color(0.03, 0.04, 0.03, 0.58)
			draw_colored_polygon(_fog_run_polygon(start_x, x - 1, y), color)


func _fog_run_polygon(start_x: int, end_x: int, y: int) -> PackedVector2Array:
	var left := float(start_x) - 0.5
	var right := float(end_x) + 0.5
	var top := float(y) - 0.5
	var bottom := float(y) + 0.5
	return PackedVector2Array([
		_screen_for_world(Vector2(left, top)),
		_screen_for_world(Vector2(right, top)),
		_screen_for_world(Vector2(right, bottom)),
		_screen_for_world(Vector2(left, bottom)),
	])


func _draw_map_tiles() -> void:
	var map_size := simulation.map_state.size_cells
	var corners := [
		_screen_to_cell(Vector2.ZERO),
		_screen_to_cell(Vector2(size.x, 0)),
		_screen_to_cell(Vector2(0, size.y)),
		_screen_to_cell(Vector2(size.x, size.y)),
	]
	var min_x := map_size.x
	var max_x := -1
	var min_y := map_size.y
	var max_y := -1
	for corner in corners:
		min_x = mini(min_x, corner.x)
		max_x = maxi(max_x, corner.x)
		min_y = mini(min_y, corner.y)
		max_y = maxi(max_y, corner.y)
	min_x = maxi(0, min_x - 3)
	min_y = maxi(0, min_y - 3)
	max_x = mini(map_size.x - 1, max_x + 3)
	max_y = mini(map_size.y - 1, max_y + 3)
	for y in range(min_y, max_y + 1):
		for x in range(min_x, max_x + 1):
			if _probe_enabled:
				_probe_tiles += 1
			var cell := Vector2i(x, y)
			var center := _screen_for_cell(cell)
			if not _draw_art_tile(cell, center):
				var polygon := projection.tile_polygon(center, zoom)
				var color := _tile_color(cell)
				draw_colored_polygon(polygon, color)
				draw_polyline(PackedVector2Array([polygon[0], polygon[1], polygon[2], polygon[3], polygon[0]]), Color(0.09, 0.11, 0.08, 0.10), 1.0)
				_draw_tile_decor(cell, center, color)


func _draw_art_tile(cell: Vector2i, center: Vector2) -> bool:
	if art_catalog == null or not art_catalog.has_method("is_ready") or not bool(art_catalog.is_ready()):
		return false
	var quality := _effective_art_quality()
	var seed_value := int(simulation.map_state.definition.get("decoration_seed", 0))
	var theme_variant := _terrain_theme_variant()
	var role := _terrain_art_role(cell)
	var variant := posmod(cell.x * 17 + cell.y * 31 + seed_value, 3)
	var asset_id: String = art_catalog.terrain_asset_id(role, variant, quality, theme_variant)
	if asset_id.is_empty() or not bool(art_catalog.has_frame(asset_id)):
		return false
	if not bool(art_catalog.draw_frame(self, asset_id, center, zoom * 1.015, quality)):
		return false
	var shore_id: String = art_catalog.terrain_asset_id("shore", 0, quality, theme_variant)
	if role == "grass" and _adjacent_to_water_art(cell) and not shore_id.is_empty():
		art_catalog.draw_frame(self, shore_id, center, zoom, quality, {"modulate": Color(1.0, 1.0, 1.0, 0.78)})
	if role == "water" and _adjacent_to_walkable_art(cell) and not shore_id.is_empty():
		art_catalog.draw_frame(self, shore_id, center, zoom, quality, {"modulate": Color(0.95, 0.90, 0.76, 0.84)})
	if quality != "low":
		var hash_value := posmod(cell.x * 13 + cell.y * 7 + seed_value, 23)
		if role == "rock" and posmod(cell.x * 11 + cell.y * 5, 4) == 0:
			var rock_id: String = art_catalog.terrain_prop_id("rock", theme_variant)
			if not rock_id.is_empty() and bool(art_catalog.has_frame(rock_id)):
				art_catalog.draw_frame(self, rock_id, center + Vector2(0.0, 4.0 * zoom), zoom, quality, {"display_scale": 0.52})
		elif role == "grass" and hash_value == 0:
			var tuft_id: String = art_catalog.terrain_prop_id("tuft", theme_variant)
			if not tuft_id.is_empty() and bool(art_catalog.has_frame(tuft_id)):
				art_catalog.draw_frame(self, tuft_id, center + Vector2(4.0, 2.0) * zoom, zoom, quality, {"display_scale": 0.44})
		elif role == "grass" and hash_value == 11:
			var flower_id: String = art_catalog.terrain_prop_id("flowers", theme_variant)
			if not flower_id.is_empty() and bool(art_catalog.has_frame(flower_id)):
				art_catalog.draw_frame(self, flower_id, center + Vector2(-3.0, 2.0) * zoom, zoom, quality, {"display_scale": 0.42})
		elif role == "road" and hash_value in [4, 18]:
			var pebble_id: String = art_catalog.terrain_prop_id("pebbles", theme_variant)
			if not pebble_id.is_empty() and bool(art_catalog.has_frame(pebble_id)):
				art_catalog.draw_frame(self, pebble_id, center + Vector2(2.0, 1.0) * zoom, zoom, quality, {"display_scale": 0.34})
	return true


func _terrain_theme_variant() -> int:
	if simulation == null or simulation.map_state == null:
		return 0
	var seed_value := int(simulation.map_state.definition.get("decoration_seed", 0))
	return posmod(seed_value, TERRAIN_THEME_VARIANTS)


func _terrain_art_role(cell: Vector2i) -> String:
	if not simulation.map_state.is_static_walkable(cell):
		return "water" if _is_water_art_cell(cell) else "rock"
	var cost := simulation.map_state.get_move_cost(cell)
	if cost == 2:
		var seed_value := int(simulation.map_state.definition.get("decoration_seed", 0))
		return "road" if posmod(cell.x * 3 + cell.y * 5 + seed_value, 4) == 0 else "transition"
	if cost >= 3:
		return "road"
	return "grass"


func _is_water_art_cell(cell: Vector2i) -> bool:
	if not simulation.map_state.is_inside(cell) or simulation.map_state.is_static_walkable(cell):
		return false
	var region := Vector2i(cell.x / ART_WATER_REGION_CELLS, cell.y / ART_WATER_REGION_CELLS)
	var seed_value := int(simulation.map_state.definition.get("decoration_seed", 0))
	return posmod(region.x * 73 + region.y * 151 + seed_value * 19, 7) == 1


func _adjacent_to_water_art(cell: Vector2i) -> bool:
	for direction in [Vector2i(1, 0), Vector2i(-1, 0), Vector2i(0, 1), Vector2i(0, -1)]:
		if _is_water_art_cell(cell + direction):
			return true
	return false


func _adjacent_to_walkable_art(cell: Vector2i) -> bool:
	for direction in [Vector2i(1, 0), Vector2i(-1, 0), Vector2i(0, 1), Vector2i(0, -1)]:
		var neighbor: Vector2i = cell + direction
		if simulation.map_state.is_inside(neighbor) and simulation.map_state.is_static_walkable(neighbor):
			return true
	return false


func _tile_color(cell: Vector2i) -> Color:
	var cost := simulation.map_state.get_move_cost(cell)
	var blocked := not simulation.map_state.is_static_walkable(cell)
	if blocked:
		return Color(0.21, 0.23, 0.20)
	if cost >= 3:
		return Color(0.20, 0.24, 0.18)
	if cost == 2:
		return Color(0.20, 0.31, 0.19)
	var variation := float((cell.x * 17 + cell.y * 31) % 7) * 0.004
	return Color(0.30 + variation, 0.38 + variation, 0.24 + variation * 0.5)


func _draw_tile_decor(cell: Vector2i, center: Vector2, color: Color) -> void:
	var cost := simulation.map_state.get_move_cost(cell)
	if not simulation.map_state.is_static_walkable(cell):
		draw_colored_polygon(_diamond(center + Vector2(0, -4) * zoom, 10 * zoom, 6 * zoom), Color(0.36, 0.35, 0.31))
		draw_colored_polygon(_diamond(center + Vector2(0, -12) * zoom, 7 * zoom, 5 * zoom), Color(0.44, 0.43, 0.38))
	elif cost == 2 and (cell.x + cell.y * 3) % 4 == 0:
		_draw_tree(center, 0.72)
	elif (cell.x * 13 + cell.y * 7) % 19 == 0:
		draw_circle(center + Vector2(5, -2) * zoom, 2.0 * zoom, Color(0.48, 0.43, 0.28, 0.65))


func _draw_entities() -> void:
	var entities: Array[WarfireEntityState] = []
	var render_ids: Array[int] = []
	if team_observation != null:
		render_ids = team_observation.get_render_entity_ids_sorted()
	else:
		render_ids = simulation.world.entity_ids_sorted()
	for entity_id in render_ids:
		var entity = team_observation.get_view_entity(entity_id, simulation.world) if team_observation != null else simulation.world.get_entity(entity_id)
		if entity != null:
			entities.append(entity)
	entities.sort_custom(func(a: WarfireEntityState, b: WarfireEntityState) -> bool:
		var ay := a.cell.y + a.cell.x
		var by := b.cell.y + b.cell.x
		if ay != by:
			return ay < by
		return a.entity_id < b.entity_id
	)
	for entity in entities:
		if entity.kind == WarfireEntityState.Kind.RESOURCE:
			_draw_resource(entity)
		elif entity.kind == WarfireEntityState.Kind.BUILDING:
			_draw_building(entity)
		else:
			_draw_unit(entity)


func _draw_resource(entity: WarfireEntityState) -> void:
	var screen := _screen_for_cell(entity.cell)
	if not _is_screen_visible(screen, 80.0):
		return
	if art_catalog != null and art_catalog.has_method("is_ready") and bool(art_catalog.is_ready()):
		var resource_definition: Dictionary = simulation.registry.resources.get(entity.definition_id, {})
		var quality := _effective_art_quality()
		var asset_id: String = art_catalog.resource_asset_for_definition(resource_definition, entity.resource_amount <= 0, quality)
		if not asset_id.is_empty():
			var ground_point := screen + Vector2(0.0, 4.0 * zoom)
			if bool(art_catalog.draw_frame(self, asset_id, ground_point, zoom, quality)):
				if _resource_is_being_gathered(entity):
					if bool(art_catalog.has_frame("resource.gather.spark")):
						art_catalog.draw_frame(self, "resource.gather.spark", screen + Vector2(0.0, -22.0 * zoom), zoom, quality, {"display_scale": 0.42, "modulate": Color(1.0, 1.0, 1.0, 0.72)})
					if quality != "low" and bool(art_catalog.has_frame("vfx.gather_pulse")):
						var gather_alpha := 0.72 if _vfx_motion_enabled() else 0.42
						art_catalog.draw_frame(self, "vfx.gather_pulse", screen + Vector2(0.0, -18.0 * zoom), zoom, quality, {"display_scale": 0.38, "modulate": Color(1.0, 1.0, 1.0, gather_alpha)})
				return
	if entity.definition_id == "resource.wood":
		_draw_tree(screen, 1.0)
	elif entity.definition_id == "resource.gold":
		draw_colored_polygon(_diamond(screen + Vector2(0, -6) * zoom, 14 * zoom, 9 * zoom), Color(0.45, 0.42, 0.35))
		draw_circle(screen + Vector2(-4, -8) * zoom, 3.0 * zoom, Color(0.95, 0.73, 0.22))
		draw_circle(screen + Vector2(5, -5) * zoom, 2.4 * zoom, Color(1.0, 0.84, 0.35))
	else:
		draw_circle(screen + Vector2(-6, -6) * zoom, 7.0 * zoom, Color(0.28, 0.48, 0.20))
		draw_circle(screen + Vector2(5, -5) * zoom, 6.0 * zoom, Color(0.35, 0.56, 0.22))
		draw_circle(screen + Vector2(-15, -7) * zoom, 2.0 * zoom, Color(0.76, 0.20, 0.14))
		draw_circle(screen + Vector2(10, -10) * zoom, 1.8 * zoom, Color(0.85, 0.25, 0.16))
	if entity.resource_amount <= 0:
		draw_arc(screen + Vector2(0, -6) * zoom, 18 * zoom, 0, TAU, 24, Color(0.4, 0.4, 0.4, 0.6), 2.0)


func _resource_is_being_gathered(resource_entity: WarfireEntityState) -> bool:
	if resource_entity == null or simulation == null or simulation.world == null:
		return false
	for entity_id in simulation.world.entity_ids_sorted(WarfireEntityState.Kind.UNIT):
		var unit := simulation.world.get_entity(entity_id)
		if unit == null or unit.owner_id != human_player_id or unit.target_entity_id != resource_entity.entity_id:
			continue
		if str(unit.order.get("type", "")) == "GATHER" or unit.gather_resource_id == resource_entity.definition_id:
			return true
	return false


func _draw_building(entity: WarfireEntityState) -> void:
	var definition: Dictionary = simulation.registry.buildings.get(entity.definition_id, {})
	var footprint: Array = definition.get("footprint_cells", [1, 1])
	var center_cell := Vector2(entity.cell) + Vector2(float(footprint[0]) - 1.0, float(footprint[1]) - 1.0) * 0.5
	var screen := _screen_for_world(center_cell)
	if not _is_screen_visible(screen, 180.0 * zoom):
		return
	var owner_color := Color(0.24, 0.52, 0.82) if entity.team_id == human_team_id else Color(0.78, 0.25, 0.22)
	var base_color := owner_color.darkened(0.36)
	var top_color := owner_color.lightened(0.18)
	var width := (float(footprint[0]) + float(footprint[1])) * projection.cell_width * 0.34 * zoom
	var height := maxf(24.0, 16.0 * float(footprint[0]) * zoom)
	if _draw_building_art(entity, definition, footprint, screen, owner_color):
		return
	draw_set_transform(screen, 0.0, Vector2.ONE)
	_draw_ellipse(Vector2(0, 5), width * 1.15, width * 0.35, Color(0, 0, 0, 0.28))
	var top_center := Vector2(0, -height)
	var left_wall := PackedVector2Array([
		Vector2(-width * 0.5, 0),
		Vector2(0, width * 0.24),
		Vector2(0, width * 0.24 - height),
		Vector2(-width * 0.5, -height),
	])
	var right_wall := PackedVector2Array([
		Vector2(0, width * 0.24),
		Vector2(width * 0.5, 0),
		Vector2(width * 0.5, -height),
		Vector2(0, width * 0.24 - height),
	])
	draw_colored_polygon(left_wall, base_color)
	draw_colored_polygon(right_wall, base_color.darkened(0.18))
	draw_colored_polygon(_diamond(top_center, width, width * 0.48), top_color)
	draw_polyline(PackedVector2Array([left_wall[0], left_wall[1], left_wall[2], left_wall[3], left_wall[0]]), Color(0.04, 0.05, 0.04, 0.75), 1.5)
	draw_polyline(PackedVector2Array([right_wall[0], right_wall[1], right_wall[2], right_wall[3], right_wall[0]]), Color(0.04, 0.05, 0.04, 0.75), 1.5)
	if entity.has_tag("tag.main_base"):
		for offset in [-0.28, 0.0, 0.28]:
			var merlon := top_center + Vector2(width * offset, -width * 0.08)
			draw_rect(Rect2(merlon - Vector2(5, 10) * zoom, Vector2(10, 14) * zoom), top_color.lightened(0.12))
		var pole_base := top_center + Vector2(width * 0.18, -width * 0.12)
		var pole_top := pole_base + Vector2(0, -28 * zoom)
		draw_line(pole_base, pole_top, Color(0.20, 0.16, 0.11), 2.0)
		draw_colored_polygon(PackedVector2Array([
			pole_top,
			pole_top + Vector2(18, 6) * zoom,
			pole_top + Vector2(0, 13) * zoom,
		]), owner_color.lightened(0.20))
	elif entity.has_tag("tag.defense"):
		for offset in [-0.18, 0.18]:
			draw_circle(top_center + Vector2(width * offset, -width * 0.07), 3.0 * zoom, Color(0.08, 0.09, 0.08, 0.9))
	if not entity.complete:
		var progress := float(entity.construction_progress_ticks) / maxf(1.0, float(entity.construction_time_ticks))
		_draw_progress_bar(Vector2(-width * 0.5, 12), width, progress, Color(0.95, 0.65, 0.22))
	elif entity.hp < entity.max_hp:
		_draw_progress_bar(Vector2(-width * 0.5, 12), width, float(entity.hp) / float(entity.max_hp), Color(0.36, 0.86, 0.36))
	var label := _building_short_label(entity)
	if not label.is_empty() and zoom >= 0.75:
		var font_size := int(round(15.0 * zoom))
		_queue_entity_label(entity, label, screen + Vector2(0.0, -height - 10.0 * zoom), font_size, true)
	draw_set_transform(Vector2.ZERO, 0.0, Vector2.ONE)


func _draw_building_art(entity: WarfireEntityState, definition: Dictionary, footprint: Array, screen: Vector2, owner_color: Color) -> bool:
	if art_catalog == null or not art_catalog.has_method("is_ready") or not bool(art_catalog.is_ready()):
		return false
	var quality := _effective_art_quality()
	var state := _building_art_state(entity)
	var asset_id: String = art_catalog.building_asset_for_definition(definition, state, quality)
	if asset_id.is_empty():
		return false
	var tint := Color(0.92, 0.98, 1.0, 1.0) if entity.team_id == human_team_id else Color(1.0, 0.91, 0.87, 1.0)
	if not bool(art_catalog.draw_frame(self, asset_id, screen + Vector2(0.0, 4.0 * zoom), zoom, quality, {"modulate": tint})):
		return false
	var width := (float(footprint[0]) + float(footprint[1])) * projection.cell_width * 0.34 * zoom
	var footprint_max := maxf(float(footprint[0]), float(footprint[1]))
	var visual_height := maxf(34.0, 22.0 * footprint_max * zoom)
	var badge_center := screen + Vector2(width * 0.52, -visual_height * 0.86)
	draw_colored_polygon(_diamond(badge_center, 18.0 * zoom, 20.0 * zoom), owner_color)
	draw_polyline(PackedVector2Array([
		badge_center + Vector2(0, -10.0 * zoom),
		badge_center + Vector2(9.0 * zoom, 0),
		badge_center + Vector2(0, 10.0 * zoom),
		badge_center + Vector2(-9.0 * zoom, 0),
		badge_center + Vector2(0, -10.0 * zoom),
	]), Color(0.04, 0.05, 0.04, 0.85), 1.6)
	draw_circle(badge_center, 2.8 * zoom, owner_color.lightened(0.35))
	if not entity.complete:
		var progress := float(entity.construction_progress_ticks) / maxf(1.0, float(entity.construction_time_ticks))
		_draw_progress_bar(screen + Vector2(-width * 0.5, 8.0 * zoom), width, progress, Color(0.95, 0.65, 0.22))
	elif entity.hp < entity.max_hp:
		_draw_progress_bar(screen + Vector2(-width * 0.5, 8.0 * zoom), width, float(entity.hp) / float(entity.max_hp), Color(0.36, 0.86, 0.36))
	if not entity.complete and quality != "low" and art_catalog.has_method("has_frame") and bool(art_catalog.has_frame("vfx.build_hammer")):
		var hammer_alpha := 0.66 if _vfx_motion_enabled() else 0.38
		art_catalog.draw_frame(self, "vfx.build_hammer", screen + Vector2(-width * 0.32, -visual_height * 0.62), zoom, quality, {
			"display_scale": 0.34,
			"modulate": Color(1.0, 1.0, 1.0, hammer_alpha),
		})
	var label := _building_short_label(entity)
	if not label.is_empty() and zoom >= 0.75:
		var font_size := int(round(15.0 * zoom))
		_queue_entity_label(entity, label, screen + Vector2(0.0, -visual_height - 11.0 * zoom), font_size, true)
	return true


func _building_art_state(entity: WarfireEntityState) -> String:
	if entity == null:
		return "normal"
	if not entity.complete:
		return "constructing"
	if entity.hp * 100 < entity.max_hp * 55:
		return "damaged"
	return "normal"


func _draw_unit(entity: WarfireEntityState) -> void:
	var screen := _screen_for_world(Vector2(entity.pos_q) / WarfireEntityState.Q_PER_CELL)
	if not _is_screen_visible(screen, 80.0):
		return
	var team_color := Color(0.25, 0.55, 0.95) if entity.team_id == human_team_id else Color(0.90, 0.30, 0.24)
	var is_selected := entity.entity_id in selection
	if is_selected:
		draw_arc(screen + Vector2(0, 4) * zoom, 23.0 * zoom, 0.0, TAU, 28, Color(0.98, 0.82, 0.31), 3.0)
	if _draw_unit_art(entity, screen, team_color):
		_draw_unit_overlays(entity, screen, team_color)
		return
	_draw_ellipse(screen + Vector2(0, 5) * zoom, 14.0 * zoom, 6.0 * zoom, Color(0, 0, 0, 0.25))
	var body_color := Color(0.64, 0.54, 0.38)
	if entity.has_tag("tag.cavalry"):
		body_color = Color(0.53, 0.34, 0.20)
		draw_rect(Rect2(screen + Vector2(-15, -11) * zoom, Vector2(30, 17) * zoom), body_color, true)
		draw_circle(screen + Vector2(13, -15) * zoom, 6.0 * zoom, body_color.lightened(0.12))
	elif entity.has_tag("tag.ranged"):
		body_color = Color(0.31, 0.45, 0.31)
	elif entity.has_tag("tag.melee"):
		body_color = Color(0.45, 0.43, 0.46)
	elif entity.has_tag("tag.worker"):
		body_color = Color(0.60, 0.45, 0.27)
	draw_circle(screen + Vector2(0, -7) * zoom, 12.0 * zoom, body_color)
	draw_circle(screen + Vector2(0, -12) * zoom, 5.5 * zoom, team_color)
	if entity.has_tag("tag.ranged"):
		draw_arc(screen + Vector2(8, -6) * zoom, 9.0 * zoom, -1.2, 1.2, 12, Color(0.85, 0.72, 0.42), 2.0)
	elif entity.has_tag("tag.cavalry"):
		draw_line(screen + Vector2(18, -8) * zoom, screen + Vector2(29, -25) * zoom, Color(0.86, 0.79, 0.55), 2.0)
	elif entity.has_tag("tag.worker"):
		draw_line(screen + Vector2(7, -6) * zoom, screen + Vector2(16, -20) * zoom, Color(0.75, 0.70, 0.55), 2.0)
	elif entity.has_tag("tag.melee"):
		draw_line(screen + Vector2(8, -6) * zoom, screen + Vector2(18, -24) * zoom, Color(0.86, 0.86, 0.78), 2.0)
	_draw_unit_overlays(entity, screen, team_color)


func _draw_unit_art(entity: WarfireEntityState, screen: Vector2, team_color: Color) -> bool:
	if art_catalog == null or not art_catalog.has_method("is_ready") or not bool(art_catalog.is_ready()):
		return false
	var definition: Dictionary = simulation.registry.units.get(entity.definition_id, {})
	var quality := _effective_art_quality()
	var state := _unit_animation_state(entity, quality)
	var frames: Array = _unit_sequence_frames(definition, state, quality)
	if frames.is_empty():
		return false
	var asset_id := _select_unit_sequence_asset(frames, entity.entity_id)
	if asset_id.is_empty():
		return false
	if frames.size() > 1 and quality != "low" and _vfx_motion_enabled():
		_visible_animated_unit_count += 1
	var tint := Color(0.93, 0.98, 1.0, 1.0) if entity.team_id == human_team_id else Color(1.0, 0.92, 0.88, 1.0)
	if not bool(art_catalog.draw_frame(self, asset_id, screen + Vector2(0.0, 4.0 * zoom), zoom, quality, {"modulate": tint})):
		return false
	_draw_unit_team_marker(screen, team_color, quality)
	return true


func _unit_sequence_frames(definition: Dictionary, state: String, quality: String) -> Array:
	if art_catalog != null and art_catalog.has_method("unit_sequence_for_definition"):
		var frames: Array = art_catalog.unit_sequence_for_definition(definition, state, quality)
		if not frames.is_empty():
			return frames
	if art_catalog == null or not art_catalog.has_method("unit_asset_for_definition"):
		return []
	var single_id := str(art_catalog.unit_asset_for_definition(definition, state, quality))
	if single_id.is_empty():
		return []
	return [{"asset_id": single_id, "duration_ms": 0}]


func _select_unit_sequence_asset(frames: Array, entity_id: int) -> String:
	if frames.is_empty():
		return ""
	if frames.size() == 1 or not _vfx_motion_enabled():
		return str((frames[0] as Dictionary).get("asset_id", ""))
	var total_ms := 0
	for frame_value in frames:
		total_ms += maxi(1, int((frame_value as Dictionary).get("duration_ms", 160)))
	if total_ms <= 0:
		return str((frames[0] as Dictionary).get("asset_id", ""))
	var elapsed_ms := unit_animation_time_override_ms if unit_animation_time_override_ms >= 0 else Time.get_ticks_msec()
	var offset_ms := posmod(entity_id * 47, total_ms)
	var cursor := posmod(elapsed_ms + offset_ms, total_ms)
	for frame_value in frames:
		var frame: Dictionary = frame_value
		var duration_ms := maxi(1, int(frame.get("duration_ms", 160)))
		if cursor < duration_ms:
			return str(frame.get("asset_id", ""))
		cursor -= duration_ms
	return str((frames[0] as Dictionary).get("asset_id", ""))


func _unit_animation_state(entity: WarfireEntityState, quality: String) -> String:
	var state := "idle"
	if entity != null:
		var order_type := str(entity.order.get("type", ""))
		if order_type == "ATTACK" or (order_type == "ATTACK_MOVE" and entity.target_entity_id != 0):
			state = "attack"
		elif order_type == "GATHER" or entity.gather_carry > 0:
			state = "gather"
		elif order_type in ["MOVE", "BUILD", "REPAIR", "ATTACK_MOVE"] or not entity.path.is_empty():
			state = "move"
		if int(_unit_hit_until_usec.get(entity.entity_id, 0)) > Time.get_ticks_usec():
			state = "hit"
	if quality == "low" and state in ["attack", "hit", "gather"]:
		state = "idle"
	return state


func _draw_unit_team_marker(screen: Vector2, team_color: Color, quality: String) -> void:
	draw_arc(screen + Vector2(0.0, 5.0 * zoom), 11.0 * zoom, 0.15, PI - 0.15, 16, Color(team_color.r, team_color.g, team_color.b, 0.9), maxf(1.2, 1.8 * zoom))
	if quality == "low":
		return
	var flag_base := screen + Vector2(14.0, -21.0) * zoom
	draw_line(flag_base, flag_base + Vector2(0.0, -12.0) * zoom, Color(0.16, 0.12, 0.08), maxf(1.0, 1.5 * zoom))
	draw_colored_polygon(PackedVector2Array([
		flag_base + Vector2(0.0, -12.0) * zoom,
		flag_base + Vector2(10.0, -8.0) * zoom,
		flag_base + Vector2(0.0, -3.0) * zoom,
	]), team_color)


func _draw_unit_overlays(entity: WarfireEntityState, screen: Vector2, _team_color: Color) -> void:
	if entity.hp < entity.max_hp:
		_draw_progress_bar(screen + Vector2(-18, -36) * zoom, 36.0 * zoom, float(entity.hp) / float(entity.max_hp), Color(0.34, 0.84, 0.34))
	if entity.gather_carry > 0:
		var carry_color := Color(0.95, 0.73, 0.24) if entity.gather_resource_id == "resource.gold" else Color(0.55, 0.82, 0.36) if entity.gather_resource_id == "resource.wood" else Color(0.90, 0.45, 0.30)
		draw_circle(screen + Vector2(13, -24) * zoom, 4.0 * zoom, carry_color)
		draw_arc(screen + Vector2(13, -24) * zoom, 4.5 * zoom, 0, TAU, 12, Color(0.95, 0.90, 0.72, 0.9), 1.2)
	if zoom >= 0.9 and ((entity.entity_id in selection and selection.size() <= 1) or zoom >= 1.55):
		var role_label := _unit_short_label(entity)
		var font_size := int(round(14.0 * zoom))
		_queue_entity_label(entity, role_label, screen + Vector2(0.0, -42.0 * zoom), font_size, true)


func _queue_entity_label(entity: WarfireEntityState, text: String, preferred_baseline: Vector2, font_size: int, centered: bool) -> void:
	if entity == null or text.is_empty():
		return
	var priority := 40
	if entity.entity_id in selection:
		priority = 90
	elif entity.kind == WarfireEntityState.Kind.BUILDING:
		priority = 75 if entity.has_tag("tag.main_base") else 60
	_entity_label_candidates.append({
		"text": text,
		"preferred": preferred_baseline,
		"font_size": maxi(10, font_size),
		"centered": centered,
		"priority": priority,
		"entity_id": entity.entity_id,
	})


func _draw_entity_labels() -> void:
	_last_drawn_label_rects.clear()
	_last_label_candidate_count = _entity_label_candidates.size()
	if _entity_label_candidates.is_empty():
		return
	var placed_labels := layout_entity_labels(_entity_label_candidates, get_theme_default_font(), size)
	for placed in placed_labels:
		var text := str(placed.get("text", ""))
		var position: Vector2 = placed.get("position", Vector2.ZERO)
		var font_size := int(placed.get("font_size", 12))
		var font := get_theme_default_font()
		draw_string_outline(font, position, text, HORIZONTAL_ALIGNMENT_LEFT, -1, font_size, 4, Color(0.03, 0.03, 0.02, 0.95), 0, 0, 0, 1.0)
		draw_string(font, position, text, HORIZONTAL_ALIGNMENT_LEFT, -1, font_size, Color(0.98, 0.94, 0.80))
		var placed_rect: Rect2 = placed.get("rect", Rect2())
		_last_drawn_label_rects.append(placed_rect)


func layout_entity_labels(candidates: Array[Dictionary], font: Font, viewport_size: Vector2) -> Array[Dictionary]:
	var placed_labels: Array[Dictionary] = []
	if candidates.is_empty() or font == null:
		return placed_labels
	var sorted_candidates: Array[Dictionary] = candidates.duplicate()
	sorted_candidates.sort_custom(func(a: Dictionary, b: Dictionary) -> bool:
		var ap := int(a.get("priority", 0))
		var bp := int(b.get("priority", 0))
		if ap != bp:
			return ap > bp
		return int(a.get("entity_id", 0)) < int(b.get("entity_id", 0))
	)
	var occupied: Array[Rect2] = []
	for candidate in sorted_candidates:
		if placed_labels.size() >= MAX_ENTITY_LABELS:
			break
		var text := str(candidate.get("text", ""))
		if text.is_empty():
			continue
		var font_size := maxi(10, int(candidate.get("font_size", 12)))
		var text_size := font.get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, font_size)
		var preferred: Vector2 = candidate.get("preferred", Vector2.ZERO)
		var centered := bool(candidate.get("centered", true))
		var base_position := preferred - Vector2(text_size.x * 0.5 if centered else 0.0, 0.0)
		var priority := int(candidate.get("priority", 0))
		var step := text_size.y + 3.0
		var vertical_offsets: Array[float] = [0.0, -step, step]
		if priority >= 80:
			# Selected/high-priority labels try several stacked slots as well.
			# Never force an overlapping fallback: excess labels are hidden so the
			# first selected label remains readable in dense clusters.
			vertical_offsets = [0.0, -step, step, -step * 2.0, step * 2.0, -step * 3.0, step * 3.0]
		var placed := false
		var placed_position := base_position
		var placed_rect := Rect2()
		for offset_y in vertical_offsets:
			var candidate_position := base_position + Vector2(0.0, offset_y)
			var candidate_rect := Rect2(
				candidate_position.x - 3.0,
				candidate_position.y - text_size.y - 2.0,
				text_size.x + 6.0,
				text_size.y + 6.0
			)
			if candidate_rect.position.x < 4.0 or candidate_rect.end.x > viewport_size.x - 4.0 or candidate_rect.position.y < 4.0 or candidate_rect.end.y > viewport_size.y - 4.0:
				continue
			if _label_rect_overlaps_any(candidate_rect, occupied):
				continue
			placed_position = candidate_position
			placed_rect = candidate_rect
			placed = true
			break
		if not placed:
			continue
		occupied.append(placed_rect)
		placed_labels.append({
			"text": text,
			"position": placed_position,
			"font_size": font_size,
			"rect": placed_rect,
			"entity_id": int(candidate.get("entity_id", 0)),
			"priority": priority,
		})
	return placed_labels


func _label_rect_overlaps_any(candidate: Rect2, occupied: Array[Rect2]) -> bool:
	for rect in occupied:
		if candidate.intersects(rect):
			return true
	return false


func get_label_metrics() -> Dictionary:
	return {
		"candidates": _last_label_candidate_count,
		"drawn": _last_drawn_label_rects.size(),
		"max_labels": MAX_ENTITY_LABELS,
	}

func _unit_short_label(entity: WarfireEntityState) -> String:
	if entity.has_tag("tag.worker"):
		return "农"
	if entity.has_tag("tag.cavalry"):
		return "骑"
	if entity.has_tag("tag.anti_cavalry"):
		return "枪"
	if entity.has_tag("tag.ranged"):
		return "弓"
	if entity.has_tag("tag.melee"):
		return "剑"
	return "兵"


func _building_short_label(entity: WarfireEntityState) -> String:
	if entity.has_tag("tag.main_base"):
		return "基地"
	if entity.definition_id == "building.core.barracks":
		return "兵营"
	if entity.definition_id == "building.core.house":
		return "住房"
	if entity.definition_id == "building.core.tower":
		return "箭塔"
	if entity.definition_id == "building.core.stable":
		return "马厩"
	if entity.definition_id == "building.core.siege_workshop":
		return "工坊"
	return ""


func _draw_selection_markers() -> void:
	for entity_id in selection:
		var entity := simulation.world.get_entity(entity_id)
		if entity == null:
			continue
		if entity.kind == WarfireEntityState.Kind.UNIT:
			var target := simulation.world.get_entity(entity.target_entity_id)
			if target != null and target.team_id != human_team_id:
				var unit_screen := _screen_for_world(Vector2(entity.pos_q) / WarfireEntityState.Q_PER_CELL)
				var target_screen := _screen_for_entity(target)
				var attack_color := Color(1.0, 0.36, 0.28, 0.62)
				draw_line(unit_screen + Vector2(0, 4) * zoom, target_screen + Vector2(0, 4) * zoom, attack_color, maxf(1.0, 1.8 * zoom))
				draw_arc(target_screen + Vector2(0, 4) * zoom, 24.0 * zoom, 0.0, TAU, 24, attack_color, maxf(1.0, 2.0 * zoom))
			continue
		if entity.kind != WarfireEntityState.Kind.BUILDING:
			continue
		var screen := _screen_for_cell(entity.cell)
		draw_arc(screen + Vector2(0, 10) * zoom, 38.0 * zoom, 0.0, TAU, 28, Color(0.98, 0.82, 0.31, 0.8), 2.0)
		if entity.rally_cell.x >= 0:
			var rally_screen := _screen_for_cell(entity.rally_cell) + Vector2(0, 8) * zoom
			var line_color := Color(0.98, 0.78, 0.32, 0.55)
			draw_line(screen + Vector2(0, 8) * zoom, rally_screen, line_color, 2.0)
			draw_circle(rally_screen, 5.0 * zoom, Color(0.08, 0.08, 0.06, 0.9))
			draw_arc(rally_screen, 7.0 * zoom, 0.0, TAU, 18, line_color, 1.5)
			draw_line(rally_screen + Vector2(0, 6) * zoom, rally_screen + Vector2(0, -13) * zoom, Color(0.98, 0.84, 0.42), 2.0)
			draw_colored_polygon(PackedVector2Array([
				rally_screen + Vector2(0, -13) * zoom,
				rally_screen + Vector2(13, -9) * zoom,
				rally_screen + Vector2(0, -5) * zoom,
			]), Color(0.98, 0.70, 0.24, 0.95))


func _command_vfx_id(kind: String) -> String:
	match kind:
		"MOVE":
			return "vfx.command_move"
		"ATTACK":
			return "vfx.command_attack"
		"ATTACK_MOVE":
			return "vfx.attack_move"
		"REPAIR":
			return "vfx.repair_spark"
	return ""


func _draw_command_markers() -> void:
	var motion_enabled := _vfx_motion_enabled()
	var quality := _effective_art_quality()
	for marker in command_markers:
		var cell: Vector2i = marker.get("cell", Vector2i.ZERO)
		var kind := String(marker.get("kind", "MOVE"))
		var ratio := clampf(float(marker.get("life", 0.0)) / float(marker.get("max_life", 0.8)), 0.0, 1.0)
		var center := _screen_for_cell(cell) + Vector2(0, 8) * zoom
		var radius := (13.0 + ((1.0 - ratio) * 9.0 if motion_enabled else 0.0)) * zoom
		var color := _command_marker_color(kind)
		color.a = ratio * 0.92
		draw_arc(center, radius, 0.0, TAU, 28, color, maxf(1.0, 2.2 * zoom))
		if motion_enabled and quality != "low":
			var vfx_id := _command_vfx_id(kind)
			if not vfx_id.is_empty() and art_catalog != null and art_catalog.has_method("has_frame") and bool(art_catalog.has_frame(vfx_id)):
				if art_catalog.draw_frame(self, vfx_id, center, zoom, quality, {"modulate": Color(1.0, 1.0, 1.0, clampf(ratio * 1.15, 0.0, 1.0))}):
					continue
		match kind:
			"ATTACK", "ATTACK_MOVE":
				draw_line(center - Vector2(9, 0) * zoom, center + Vector2(9, 0) * zoom, color, 2.0)
				draw_line(center - Vector2(0, 9) * zoom, center + Vector2(0, 9) * zoom, color, 2.0)
			"GATHER":
				var diamond := PackedVector2Array([
					center + Vector2(0, -7) * zoom,
					center + Vector2(7, 0) * zoom,
					center + Vector2(0, 7) * zoom,
					center + Vector2(-7, 0) * zoom,
				])
				draw_colored_polygon(diamond, color)
			"REPAIR":
				draw_line(center - Vector2(8, 0) * zoom, center + Vector2(8, 0) * zoom, color, 2.5)
				draw_line(center - Vector2(0, 8) * zoom, center + Vector2(0, 8) * zoom, color, 2.5)
			"RALLY":
				draw_line(center + Vector2(-5, 9) * zoom, center + Vector2(-5, -10) * zoom, color, 2.0)
				draw_colored_polygon(PackedVector2Array([
					center + Vector2(-5, -10) * zoom,
					center + Vector2(9, -6) * zoom,
					center + Vector2(-5, -2) * zoom,
				]), color)
			"BUILD":
				draw_rect(Rect2(center - Vector2(7, 7) * zoom, Vector2(14, 14) * zoom), color, false, 2.0)
			_:
				draw_circle(center, 4.0 * zoom, color)


func _command_marker_color(kind: String) -> Color:
	match kind:
		"ATTACK", "ATTACK_MOVE":
			return Color(1.0, 0.48, 0.32)
		"GATHER":
			return Color(0.62, 0.92, 0.42)
		"REPAIR":
			return Color(0.42, 0.82, 1.0)
		"RALLY":
			return Color(0.98, 0.78, 0.32)
		"BUILD":
			return Color(0.74, 0.92, 0.54)
		_:
			return Color(0.72, 0.88, 1.0)


func _draw_attack_effects() -> void:
	var quality := _effective_art_quality()
	var motion_enabled := _vfx_motion_enabled()
	for effect in attack_effects:
		var from_cell: Vector2i = effect.get("from", Vector2i.ZERO)
		var to_cell: Vector2i = effect.get("to", Vector2i.ZERO)
		var ratio := clampf(float(effect.get("life", 0.0)) / float(effect.get("max_life", 1.0)), 0.0, 1.0)
		var color := Color(0.48, 0.78, 1.0, ratio) if int(effect.get("team_id", 1)) == 1 else Color(1.0, 0.48, 0.36, ratio)
		var from_screen := _screen_for_cell(from_cell) + Vector2(0, -22) * zoom
		var to_screen := _screen_for_cell(to_cell) + Vector2(0, -8) * zoom
		if not motion_enabled:
			draw_line(from_screen, to_screen, Color(color.r, color.g, color.b, ratio * 0.45), maxf(1.0, 1.3 * zoom))
			draw_circle(to_screen, 3.2 * zoom, Color(color.r, color.g, color.b, ratio * 0.7))
			continue
		if bool(effect.get("ranged", false)):
			var direction := (to_screen - from_screen).normalized()
			if direction.length_squared() < 0.001:
				direction = Vector2.RIGHT
			var perpendicular := Vector2(-direction.y, direction.x)
			var progress := clampf(1.0 - ratio, 0.0, 1.0)
			var projectile_screen := from_screen.lerp(to_screen, progress)
			draw_line(from_screen, projectile_screen, Color(color.r, color.g, color.b, ratio * 0.38), maxf(1.0, 1.6 * zoom))
			var projectile_drawn := false
			if quality != "low" and art_catalog != null and art_catalog.has_method("has_frame") and bool(art_catalog.has_frame("vfx.arrow_flight")):
				projectile_drawn = bool(art_catalog.draw_frame(self, "vfx.arrow_flight", projectile_screen, zoom, quality, {
					"modulate": Color(1.0, 1.0, 1.0, clampf(ratio * 1.6, 0.0, 1.0)),
					"rotation": direction.angle(),
				}))
			if not projectile_drawn:
				draw_line(from_screen, to_screen, color, maxf(1.0, 2.0 * zoom * ratio))
			if quality != "low":
				if not projectile_drawn:
					draw_colored_polygon(PackedVector2Array([
						to_screen + direction * 6.0 * zoom,
						to_screen - direction * 8.0 * zoom + perpendicular * 4.0 * zoom,
						to_screen - direction * 8.0 * zoom - perpendicular * 4.0 * zoom,
					]), color)
				if art_catalog != null and art_catalog.has_method("has_frame") and bool(art_catalog.has_frame("vfx.arrow_hit")):
					var hit_alpha := clampf(progress * 1.8, 0.0, 1.0) * clampf(ratio * 1.6, 0.0, 1.0)
					if hit_alpha > 0.02:
						art_catalog.draw_frame(self, "vfx.arrow_hit", to_screen, zoom, quality, {
							"modulate": Color(1.0, 1.0, 1.0, hit_alpha),
						})
			draw_circle(to_screen, 3.2 * zoom * ratio, Color(color.r, color.g, color.b, ratio * 0.65))
		else:
			var hit_drawn := false
			if quality != "low" and art_catalog != null and art_catalog.has_method("has_frame") and bool(art_catalog.has_frame("vfx.melee_hit")):
				hit_drawn = bool(art_catalog.draw_frame(self, "vfx.melee_hit", to_screen + Vector2(0.0, -4.0 * zoom), zoom, quality, {"modulate": Color(1.0, 1.0, 1.0, ratio)}))
			if not hit_drawn:
				draw_line(from_screen, to_screen, Color(color.r, color.g, color.b, ratio * 0.55), maxf(1.0, 1.4 * zoom))
				draw_circle(to_screen, 4.0 * zoom * ratio, Color(color.r, color.g, color.b, ratio * 0.7))


func _draw_unit_death_effects() -> void:
	if unit_death_effects.is_empty():
		return
	var quality := _effective_art_quality()
	var motion_enabled := _vfx_motion_enabled()
	for effect in unit_death_effects:
		var cell: Vector2i = effect.get("cell", Vector2i.ZERO)
		var ratio := clampf(float(effect.get("life", 0.0)) / float(effect.get("max_life", 0.55)), 0.0, 1.0)
		var screen := _screen_for_cell(cell) + Vector2(0, 4.0 * zoom)
		if not _is_screen_visible(screen, 70.0):
			continue
		if not motion_enabled:
			draw_circle(screen + Vector2(0, -6) * zoom, 5.0 * zoom, Color(0.12, 0.12, 0.10, ratio * 0.35))
			continue
		var asset_id := str(effect.get("asset_id", ""))
		var frame_entries: Array = effect.get("frame_entries", [])
		if frame_entries.size() > 1 and quality != "low":
			var total_ms := 0
			for raw_entry in frame_entries:
				if raw_entry is Dictionary:
					total_ms += maxi(1, int((raw_entry as Dictionary).get("duration_ms", 160)))
			var cursor := int(clampf(1.0 - ratio, 0.0, 0.9999) * float(maxi(1, total_ms)))
			for raw_entry in frame_entries:
				if not raw_entry is Dictionary:
					continue
				var entry := raw_entry as Dictionary
				var frame_duration := maxi(1, int(entry.get("duration_ms", 160)))
				if cursor < frame_duration:
					asset_id = str(entry.get("asset_id", asset_id))
					break
				cursor -= frame_duration
		var drawn := false
		if quality != "low" and art_catalog != null and art_catalog.has_method("is_ready") and bool(art_catalog.is_ready()):
			if art_catalog.has_method("has_frame") and bool(art_catalog.has_frame("vfx.unit_died")):
				art_catalog.draw_frame(self, "vfx.unit_died", screen + Vector2(0.0, -6.0 * zoom), zoom, quality, {
					"modulate": Color(1.0, 1.0, 1.0, clampf(ratio * 0.86, 0.0, 0.86)),
				})
			if not asset_id.is_empty():
				var team_tint := Color(0.93, 0.98, 1.0, 1.0) if int(effect.get("team_id", 1)) == human_team_id else Color(1.0, 0.92, 0.88, 1.0)
				team_tint.a = ratio * 0.88
				drawn = bool(art_catalog.draw_frame(self, asset_id, screen, zoom, quality, {"modulate": team_tint}))
		if not drawn:
			draw_circle(screen + Vector2(0, -8) * zoom, 8.0 * zoom * (1.1 - ratio * 0.35), Color(0.12, 0.12, 0.10, ratio * 0.35))


func _pulse_vfx_id(kind: String) -> String:
	match kind:
		"building_destroyed":
			return "vfx.building_destroyed"
		"building_completed":
			return "vfx.building_completed"
		"age_researched":
			return "vfx.age_researched"
		"tech_researched":
			return "vfx.tech_researched"
	return ""


func _draw_pulse_effects() -> void:
	if pulse_effects.is_empty():
		return
	var quality := _effective_art_quality()
	var motion_enabled := _vfx_motion_enabled()
	for effect in pulse_effects:
		var cell: Vector2i = effect.get("cell", Vector2i.ZERO)
		var ratio := clampf(float(effect.get("life", 0.0)) / float(effect.get("max_life", 0.75)), 0.0, 1.0)
		var progress := 1.0 - ratio
		var center := _screen_for_cell(cell) + Vector2(0, 4.0 * zoom)
		if not _is_screen_visible(center, 90.0):
			continue
		var kind := str(effect.get("kind", ""))
		var color := Color(0.95, 0.78, 0.34, ratio * 0.9)
		if kind == "building_completed":
			color = Color(0.58, 0.88, 0.52, ratio * 0.9)
		elif kind == "tech_researched":
			color = Color(0.50, 0.78, 0.95, ratio * 0.9)
		elif kind == "building_destroyed":
			color = Color(0.95, 0.42, 0.30, ratio * 0.9)
		if not motion_enabled:
			draw_arc(center, 16.0 * zoom, 0.0, TAU, 24, Color(color.r, color.g, color.b, ratio * 0.65), maxf(1.2, 1.8 * zoom))
			continue
		var pulse_vfx_id := _pulse_vfx_id(kind)
		if quality != "low" and not pulse_vfx_id.is_empty() and art_catalog != null and art_catalog.has_method("has_frame") and bool(art_catalog.has_frame(pulse_vfx_id)):
			art_catalog.draw_frame(self, pulse_vfx_id, center + Vector2(0.0, -5.0 * zoom), zoom, quality, {
				"modulate": Color(1.0, 1.0, 1.0, ratio),
			})
		var radius := (18.0 + progress * (26.0 if quality != "low" else 14.0)) * zoom
		draw_arc(center, radius, 0.0, TAU, 28, color, maxf(1.2, 2.2 * zoom))
		if quality != "low":
			draw_arc(center, radius * 0.62, 0.0, TAU, 20, Color(color.r, color.g, color.b, ratio * 0.45), maxf(1.0, 1.4 * zoom))
			for angle in [-PI * 0.5, PI * 0.25, PI * 0.75]:
				var direction := Vector2(cos(angle), sin(angle))
				draw_line(center + direction * radius * 0.35, center + direction * radius * 0.62, color, maxf(1.0, 1.5 * zoom))


func _draw_input_overlay() -> void:
	if input_modes == null:
		return
	if input_modes.mode == WarfireInputModeController.Mode.BOX_SELECT and _drag_active:
		draw_rect(_selection_rect, Color(0.26, 0.62, 0.95, 0.16), true)
		draw_rect(_selection_rect, Color(0.42, 0.78, 1.0, 0.85), false, 2.0)
	elif input_modes.mode == WarfireInputModeController.Mode.BUILD_PLACEMENT:
		if build_preview_cell.x < 0:
			return
		var fill := Color(0.35, 0.95, 0.45, 0.25) if build_preview_valid else Color(0.95, 0.28, 0.22, 0.28)
		var outline := Color(0.45, 1.0, 0.55, 0.95) if build_preview_valid else Color(1.0, 0.40, 0.32, 0.95)
		for y in range(build_preview_footprint.y):
			for x in range(build_preview_footprint.x):
				var preview_cell := build_preview_cell + Vector2i(x, y)
				var ghost_center := _screen_for_cell(preview_cell)
				var polygon := projection.tile_polygon(ghost_center, zoom)
				draw_colored_polygon(polygon, fill)
				draw_polyline(PackedVector2Array([polygon[0], polygon[1], polygon[2], polygon[3], polygon[0]]), outline, 1.5)


func _draw_tree(center: Vector2, scale: float) -> void:
	var z := zoom * scale
	draw_rect(Rect2(center + Vector2(-2, -10) * z, Vector2(4, 15) * z), Color(0.34, 0.22, 0.13))
	draw_circle(center + Vector2(0, -16) * z, 10.0 * z, Color(0.14, 0.34, 0.16))
	draw_circle(center + Vector2(-7, -12) * z, 7.0 * z, Color(0.18, 0.42, 0.18))
	draw_circle(center + Vector2(7, -13) * z, 8.0 * z, Color(0.20, 0.46, 0.19))


func _draw_progress_bar(position: Vector2, width: float, ratio: float, color: Color) -> void:
	var clamped := clampf(ratio, 0.0, 1.0)
	draw_rect(Rect2(position, Vector2(width, 4.0)), Color(0.05, 0.05, 0.05, 0.8), true)
	draw_rect(Rect2(position, Vector2(width * clamped, 4.0)), color, true)


func _draw_ellipse(center: Vector2, radius_x: float, radius_y: float, color: Color) -> void:
	var points := PackedVector2Array()
	for index in range(20):
		var angle := TAU * float(index) / 20.0
		points.append(center + Vector2(cos(angle) * radius_x, sin(angle) * radius_y))
	draw_colored_polygon(points, color)


func _diamond(center: Vector2, width: float, height: float) -> PackedVector2Array:
	return PackedVector2Array([
		center + Vector2(0, -height * 0.5),
		center + Vector2(width * 0.5, 0),
		center + Vector2(0, height * 0.5),
		center + Vector2(-width * 0.5, 0),
	])


func _is_screen_visible(position: Vector2, margin: float) -> bool:
	return position.x >= -margin and position.y >= -margin and position.x <= size.x + margin and position.y <= size.y + margin


func _find_main_base(player_id: int) -> WarfireEntityState:
	if simulation == null:
		return null
	for entity_id in simulation.world.entity_ids_sorted(WarfireEntityState.Kind.BUILDING):
		var entity := simulation.world.get_entity(entity_id)
		if entity.owner_id == player_id and entity.has_tag("tag.main_base"):
			return entity
	return null
