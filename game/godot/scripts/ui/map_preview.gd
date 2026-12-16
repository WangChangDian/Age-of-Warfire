class_name WarfireMapPreview
extends Control

const Tokens = preload("res://scripts/ui/ui_tokens.gd")
const ThemeBuilder = preload("res://scripts/ui/ui_theme.gd")

const TERRAIN_BASE := Color(0.140, 0.170, 0.115, 1.0)
const TERRAIN_ALT := Color(0.185, 0.205, 0.135, 1.0)
const TERRAIN_FOREST := Color(0.090, 0.145, 0.095, 1.0)
const TERRAIN_WATER := Color(0.090, 0.165, 0.195, 0.90)
const TERRAIN_PATH := Color(0.345, 0.285, 0.175, 0.88)
const RESOURCE_GOLD := Color(0.80, 0.63, 0.30, 0.88)

var map_id: String = ""


func _init() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	focus_mode = Control.FOCUS_NONE
	clip_contents = true
	custom_minimum_size = Vector2(72.0, 52.0)


func configure(map_id_value: String, min_size: Vector2 = Vector2(72.0, 52.0)) -> WarfireMapPreview:
	map_id = map_id_value
	custom_minimum_size = Vector2(maxf(40.0, min_size.x), maxf(32.0, min_size.y))
	size = custom_minimum_size
	queue_redraw()
	return self


func _draw() -> void:
	if size.x <= 0.0 or size.y <= 0.0:
		return
	var frame := ThemeBuilder.make_stylebox(Tokens.COLOR_SURFACE_PRESSED, Tokens.COLOR_BORDER_SUBTLE, Tokens.BORDER_THIN, Tokens.RADIUS_SMALL, 0, 0)
	draw_style_box(frame, Rect2(Vector2.ZERO, size))
	var inner := Rect2(Vector2(3.0, 3.0), size - Vector2(6.0, 6.0))
	if map_id.contains("grand_frontier"):
		_draw_frontier(inner)
	elif map_id.contains("crossroads"):
		_draw_crossroads(inner)
	else:
		_draw_generic(inner)


func _draw_crossroads(rect: Rect2) -> void:
	draw_rect(rect, TERRAIN_BASE)
	var center := rect.position + rect.size * 0.5
	var half_w := rect.size.x * 0.5
	var half_h := rect.size.y * 0.5
	draw_line(rect.position + Vector2(0.0, half_h), rect.position + Vector2(rect.size.x, half_h), TERRAIN_PATH, maxf(5.0, rect.size.y * 0.14), true)
	draw_line(rect.position + Vector2(half_w, 0.0), rect.position + Vector2(half_w, rect.size.y), TERRAIN_PATH, maxf(5.0, rect.size.x * 0.12), true)
	draw_circle(center, minf(half_w, half_h) * 0.24, TERRAIN_ALT)
	draw_circle(center + Vector2(-half_w * 0.55, -half_h * 0.35), maxf(2.0, rect.size.y * 0.08), TERRAIN_FOREST)
	draw_circle(center + Vector2(half_w * 0.55, half_h * 0.38), maxf(2.0, rect.size.y * 0.08), TERRAIN_FOREST)
	draw_circle(center + Vector2(-half_w * 0.18, half_h * 0.62), maxf(2.0, rect.size.y * 0.065), RESOURCE_GOLD)
	draw_circle(center + Vector2(half_w * 0.18, -half_h * 0.62), maxf(2.0, rect.size.y * 0.065), RESOURCE_GOLD)
	draw_circle(rect.position + Vector2(rect.size.x * 0.18, rect.size.y * 0.18), maxf(2.4, rect.size.y * 0.085), Tokens.COLOR_FACTION_ALLY)
	draw_circle(rect.position + Vector2(rect.size.x * 0.82, rect.size.y * 0.82), maxf(2.4, rect.size.y * 0.085), Tokens.COLOR_FACTION_ENEMY)


func _draw_frontier(rect: Rect2) -> void:
	draw_rect(rect, TERRAIN_BASE)
	var mid_y := rect.position.y + rect.size.y * 0.5
	draw_rect(Rect2(rect.position.x, rect.position.y + rect.size.y * 0.30, rect.size.x, rect.size.y * 0.24), TERRAIN_ALT)
	draw_line(Vector2(rect.position.x, mid_y), Vector2(rect.position.x + rect.size.x, mid_y), TERRAIN_PATH, maxf(4.0, rect.size.y * 0.12), true)
	draw_line(Vector2(rect.position.x + rect.size.x * 0.5, rect.position.y), Vector2(rect.position.x + rect.size.x * 0.5, rect.position.y + rect.size.y), TERRAIN_WATER, maxf(3.0, rect.size.x * 0.05), true)
	for index in range(4):
		var y := rect.position.y + rect.size.y * (0.22 + float(index) * 0.17)
		draw_circle(Vector2(rect.position.x + rect.size.x * 0.18, y), maxf(2.0, rect.size.y * 0.052), Tokens.COLOR_FACTION_ALLY)
		draw_circle(Vector2(rect.position.x + rect.size.x * 0.82, y), maxf(2.0, rect.size.y * 0.052), Tokens.COLOR_FACTION_ENEMY)
	var patch_size := maxf(3.0, rect.size.y * 0.10)
	draw_circle(rect.position + Vector2(rect.size.x * 0.38, rect.size.y * 0.18), patch_size, TERRAIN_FOREST)
	draw_circle(rect.position + Vector2(rect.size.x * 0.62, rect.size.y * 0.82), patch_size, TERRAIN_FOREST)
	draw_circle(rect.position + Vector2(rect.size.x * 0.34, rect.size.y * 0.74), patch_size * 0.8, RESOURCE_GOLD)
	draw_circle(rect.position + Vector2(rect.size.x * 0.66, rect.size.y * 0.26), patch_size * 0.8, RESOURCE_GOLD)


func _draw_generic(rect: Rect2) -> void:
	draw_rect(rect, TERRAIN_BASE)
	for index in range(4):
		var y := rect.position.y + rect.size.y * (0.20 + float(index) * 0.20)
		draw_line(Vector2(rect.position.x, y), Vector2(rect.position.x + rect.size.x, y), TERRAIN_PATH, 1.0, true)
