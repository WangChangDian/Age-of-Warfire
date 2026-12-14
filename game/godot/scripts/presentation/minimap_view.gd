class_name WarfireMinimapView
extends Control

signal camera_cell_requested(cell: Vector2i)

var simulation: WarfireSimulationRunner
var human_player_id: int = 1
var human_team_id: int = 1
var camera_center: Vector2 = Vector2.ZERO
var camera_view_rect := Rect2()
var projection := WarfireMapProjection.new()
var _scale: float = 1.0
var _offset: Vector2 = Vector2.ZERO


func _ready() -> void:
	mouse_filter = Control.MOUSE_FILTER_STOP
	clip_contents = true


func configure(runner: WarfireSimulationRunner, player_id: int) -> void:
	simulation = runner
	set_human_player(player_id, 1)


func set_human_player(player_id: int, team_id: int) -> void:
	human_player_id = player_id
	human_team_id = team_id
	queue_redraw()


func set_camera(center: Vector2, view_rect: Rect2 = Rect2()) -> void:
	camera_center = center
	camera_view_rect = view_rect
	queue_redraw()


func _gui_input(event: InputEvent) -> void:
	var position := Vector2.ZERO
	var pressed := false
	if event is InputEventScreenTouch and event.pressed:
		position = event.position
		pressed = true
	elif event is InputEventMouseButton and event.button_index == MOUSE_BUTTON_LEFT and event.pressed:
		position = event.position
		pressed = true
	if not pressed:
		return
	var local := (position - _offset) / _scale
	var world_cell := projection.local_to_cell(local)
	camera_cell_requested.emit(Vector2i(roundi(world_cell.x), roundi(world_cell.y)))


func _draw() -> void:
	draw_rect(Rect2(Vector2.ZERO, size), Color(0.035, 0.042, 0.038, 0.95), true)
	draw_rect(Rect2(Vector2.ZERO, size), Color(0.55, 0.46, 0.28, 0.8), false, 2.0)
	if simulation == null or simulation.map_state == null:
		return
	_compute_transform()
	var map_size := simulation.map_state.size_cells
	var map_local_corners := PackedVector2Array([
		projection.cell_to_local(Vector2(-0.5, -0.5)),
		projection.cell_to_local(Vector2(map_size.x - 0.5, -0.5)),
		projection.cell_to_local(Vector2(map_size.x - 0.5, map_size.y - 0.5)),
		projection.cell_to_local(Vector2(-0.5, map_size.y - 0.5)),
	])
	var corners := PackedVector2Array()
	for point in map_local_corners:
		corners.append(point * _scale + _offset)
	draw_colored_polygon(corners, Color(0.20, 0.30, 0.19, 0.9))
	draw_polyline(PackedVector2Array([corners[0], corners[1], corners[2], corners[3], corners[0]]), Color(0.62, 0.67, 0.49, 0.7), 1.0)
	for entity_id in simulation.world.entity_ids_sorted(WarfireEntityState.Kind.RESOURCE):
		var resource := simulation.world.get_entity(entity_id)
		_draw_dot(resource.cell, Color(0.90, 0.72, 0.23, 0.9), 1.8)
	for entity_id in simulation.world.entity_ids_sorted(WarfireEntityState.Kind.BUILDING):
		var building := simulation.world.get_entity(entity_id)
		var color := Color(0.28, 0.58, 0.95) if building.team_id == human_team_id else Color(0.95, 0.32, 0.25)
		_draw_dot(building.cell, color, 4.0)
	for entity_id in simulation.world.entity_ids_sorted(WarfireEntityState.Kind.UNIT):
		var unit := simulation.world.get_entity(entity_id)
		var color := Color(0.50, 0.75, 1.0) if unit.team_id == human_team_id else Color(1.0, 0.55, 0.42)
		_draw_dot(Vector2i(roundi(float(unit.pos_q.x) / WarfireEntityState.Q_PER_CELL), roundi(float(unit.pos_q.y) / WarfireEntityState.Q_PER_CELL)), color, 1.7)
	if camera_view_rect.size.x > 0.0 and camera_view_rect.size.y > 0.0:
		var view_local := PackedVector2Array([
			camera_view_rect.position,
			Vector2(camera_view_rect.end.x, camera_view_rect.position.y),
			camera_view_rect.end,
			Vector2(camera_view_rect.position.x, camera_view_rect.end.y),
		])
		var clipped_views := Geometry2D.intersect_polygons(map_local_corners, view_local)
		for clipped_view in clipped_views:
			var screen_view := PackedVector2Array()
			for point in clipped_view:
				screen_view.append(point * _scale + _offset)
			if screen_view.size() >= 2:
				# draw_polyline does not close the contour; explicitly append
				# the first point so all four viewport edges stay visible.
				screen_view.append(screen_view[0])
				draw_polyline(screen_view, Color(0.96, 0.97, 0.88, 0.92), 1.5)
	var camera_cell := projection.local_to_cell(camera_center)
	var camera_point := projection.cell_to_local(camera_cell) * _scale + _offset
	var marker := PackedVector2Array([
		camera_point + Vector2(0, -7),
		camera_point + Vector2(10, 0),
		camera_point + Vector2(0, 7),
		camera_point + Vector2(-10, 0),
		camera_point + Vector2(0, -7),
	])
	draw_polyline(marker, Color(1.0, 0.86, 0.36, 0.95), 2.0)


func _compute_transform() -> void:
	var map_size := simulation.map_state.size_cells
	var corners := [
		projection.cell_to_local(Vector2(-0.5, -0.5)),
		projection.cell_to_local(Vector2(map_size.x - 0.5, -0.5)),
		projection.cell_to_local(Vector2(map_size.x - 0.5, map_size.y - 0.5)),
		projection.cell_to_local(Vector2(-0.5, map_size.y - 0.5)),
	]
	var min_point: Vector2 = corners[0]
	var max_point: Vector2 = corners[0]
	for point in corners:
		min_point.x = minf(min_point.x, point.x)
		min_point.y = minf(min_point.y, point.y)
		max_point.x = maxf(max_point.x, point.x)
		max_point.y = maxf(max_point.y, point.y)
	var available := size - Vector2(16, 16)
	var span := max_point - min_point
	_scale = minf(available.x / maxf(1.0, span.x), available.y / maxf(1.0, span.y))
	_offset = (size - span * _scale) * 0.5 - min_point * _scale


func _draw_dot(cell: Vector2i, color: Color, radius: float) -> void:
	var point := projection.cell_to_local(Vector2(cell)) * _scale + _offset
	draw_circle(point, radius, color)
