class_name WarfireMapProjection
extends RefCounted

var cell_width: float = 32.0
var cell_height: float = 16.0


func _init(world_cell_width: float = 128.0, world_cell_height: float = 64.0, render_scale: float = 0.25) -> void:
	cell_width = world_cell_width * render_scale
	cell_height = world_cell_height * render_scale


func cell_to_local(cell: Vector2) -> Vector2:
	return Vector2((cell.x - cell.y) * cell_width * 0.5, (cell.x + cell.y) * cell_height * 0.5)


func local_to_cell(local: Vector2) -> Vector2:
	var projected_x := local.x / (cell_width * 0.5)
	var projected_y := local.y / (cell_height * 0.5)
	return Vector2((projected_x + projected_y) * 0.5, (projected_y - projected_x) * 0.5)


func tile_polygon(center: Vector2, scale: float = 1.0) -> PackedVector2Array:
	var half_w := cell_width * 0.5 * scale
	var half_h := cell_height * 0.5 * scale
	return PackedVector2Array([
		center + Vector2(0, -half_h),
		center + Vector2(half_w, 0),
		center + Vector2(0, half_h),
		center + Vector2(-half_w, 0),
	])
