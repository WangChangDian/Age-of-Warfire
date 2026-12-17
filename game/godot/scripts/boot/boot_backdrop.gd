class_name WarfireBootBackdrop
extends Control

# Original procedural 2:1 pseudo-isometric camp/beacon backdrop.
# This is art rendering, so its muted earth/fire palette is kept local to the
# backdrop instead of being reused as widget state tokens.
const SKY_BASE := Color(0.030, 0.044, 0.034, 1.0)
const SKY_WARM := Color(0.84, 0.56, 0.22, 0.055)
const MOUNTAIN_FAR := Color(0.075, 0.098, 0.078, 1.0)
const MOUNTAIN_NEAR := Color(0.095, 0.120, 0.090, 1.0)
const GROUND_BASE := Color(0.085, 0.100, 0.074, 1.0)
const GROUND_DARK := Color(0.050, 0.062, 0.044, 1.0)
const GRID_LINE := Color(0.42, 0.38, 0.23, 0.085)
const MIST_BAND := Color(0.56, 0.58, 0.47, 0.055)
const WOOD_DARK := Color(0.050, 0.045, 0.035, 0.92)
const WOOD_LIGHT := Color(0.20, 0.16, 0.10, 0.88)
const CANVAS_DARK := Color(0.14, 0.15, 0.12, 0.82)
const CANVAS_LIT := Color(0.30, 0.27, 0.19, 0.70)
const FLAG_STEEL := Color(0.26, 0.33, 0.32, 0.72)
const FLAG_EMBER := Color(0.42, 0.22, 0.15, 0.76)
const FIRE_CORE := Color(0.94, 0.69, 0.30, 0.66)
const FIRE_EDGE := Color(0.82, 0.39, 0.18, 0.40)
const EMBER_COLOR := Color(0.95, 0.66, 0.28, 0.45)

var motion_enabled: bool = true
var _elapsed: float = 0.0
var _redraw_timer: float = 0.0


func _ready() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	if DisplayServer.get_name() == "headless":
		set_process(false)


func _process(delta: float) -> void:
	if not motion_enabled:
		return
	_elapsed += delta
	_redraw_timer += delta
	if _redraw_timer >= 0.05:
		_redraw_timer = 0.0
		queue_redraw()


func _draw() -> void:
	var width := size.x
	var height := size.y
	if width <= 0.0 or height <= 0.0:
		return
	var unit := clampf(minf(width / 1280.0, height / 720.0), 0.65, 1.35)
	_draw_sky_and_ground(width, height)
	_draw_mountains(width, height)
	_draw_ground_grid(width, height)
	_draw_mist(width, height)
	_draw_camp(width, height, unit)
	_draw_fire_glow(Vector2(width * 0.51, height * 0.405), height * 0.16, unit)
	_draw_tower(width, height, unit)
	_draw_tents(width, height, unit)


func _draw_sky_and_ground(width: float, height: float) -> void:
	draw_rect(Rect2(Vector2.ZERO, Vector2(width, height)), SKY_BASE)
	var light_center := Vector2(width * 0.10, height * 0.02)
	draw_circle(light_center, height * 0.65, Color(SKY_WARM.r, SKY_WARM.g, SKY_WARM.b, 0.035))
	draw_circle(light_center, height * 0.42, Color(SKY_WARM.r, SKY_WARM.g, SKY_WARM.b, 0.045))
	var horizon := height * 0.44
	draw_colored_polygon(PackedVector2Array([
		Vector2(0.0, horizon),
		Vector2(width * 0.28, height * 0.415),
		Vector2(width * 0.55, horizon * 0.94),
		Vector2(width * 0.80, height * 0.425),
		Vector2(width, horizon),
		Vector2(width, height),
		Vector2(0.0, height),
	]), GROUND_BASE)
	draw_colored_polygon(PackedVector2Array([
		Vector2(0.0, height * 0.68),
		Vector2(width * 0.38, height * 0.61),
		Vector2(width * 0.70, height * 0.72),
		Vector2(width, height * 0.63),
		Vector2(width, height),
		Vector2(0.0, height),
	]), GROUND_DARK)


func _draw_mountains(width: float, height: float) -> void:
	draw_colored_polygon(PackedVector2Array([
		Vector2(0.0, height * 0.45),
		Vector2(width * 0.08, height * 0.34),
		Vector2(width * 0.16, height * 0.38),
		Vector2(width * 0.25, height * 0.29),
		Vector2(width * 0.34, height * 0.37),
		Vector2(width * 0.45, height * 0.32),
		Vector2(width * 0.56, height * 0.40),
		Vector2(width * 0.68, height * 0.31),
		Vector2(width * 0.79, height * 0.38),
		Vector2(width * 0.90, height * 0.33),
		Vector2(width, height * 0.43),
		Vector2(width, height * 0.48),
		Vector2(0.0, height * 0.48),
	]), MOUNTAIN_FAR)
	draw_colored_polygon(PackedVector2Array([
		Vector2(0.0, height * 0.46),
		Vector2(width * 0.11, height * 0.40),
		Vector2(width * 0.22, height * 0.44),
		Vector2(width * 0.34, height * 0.38),
		Vector2(width * 0.47, height * 0.45),
		Vector2(width * 0.59, height * 0.40),
		Vector2(width * 0.73, height * 0.46),
		Vector2(width * 0.86, height * 0.41),
		Vector2(width, height * 0.45),
		Vector2(width, height * 0.50),
		Vector2(0.0, height * 0.50),
	]), MOUNTAIN_NEAR)


func _draw_ground_grid(width: float, height: float) -> void:
	var spacing := maxf(72.0, width / 15.0)
	var stride := height * 0.34
	for index in range(-4, 22):
		var x := float(index) * spacing + fmod(width, spacing)
		draw_line(Vector2(x, height * 0.44), Vector2(x - stride, height), GRID_LINE, 1.0, true)
		draw_line(Vector2(x, height * 0.44), Vector2(x + stride, height), GRID_LINE, 1.0, true)


func _draw_mist(width: float, height: float) -> void:
	var drift := sin(_elapsed * 0.18) * width * 0.018
	draw_colored_polygon(PackedVector2Array([
		Vector2(-width * 0.05 + drift, height * 0.40),
		Vector2(width * 0.36 + drift, height * 0.37),
		Vector2(width * 0.72 + drift, height * 0.40),
		Vector2(width * 1.05 + drift, height * 0.38),
		Vector2(width * 1.05 + drift, height * 0.43),
		Vector2(width * 0.62 + drift, height * 0.42),
		Vector2(width * 0.20 + drift, height * 0.44),
		Vector2(-width * 0.05 + drift, height * 0.43),
	]), MIST_BAND)
	var slow_drift := cos(_elapsed * 0.13) * width * 0.012
	draw_colored_polygon(PackedVector2Array([
		Vector2(-width * 0.04 - slow_drift, height * 0.47),
		Vector2(width * 0.42 - slow_drift, height * 0.455),
		Vector2(width * 0.82 - slow_drift, height * 0.48),
		Vector2(width * 1.04 - slow_drift, height * 0.465),
		Vector2(width * 1.04 - slow_drift, height * 0.495),
		Vector2(width * 0.55 - slow_drift, height * 0.495),
		Vector2(-width * 0.04 - slow_drift, height * 0.50),
	]), Color(MIST_BAND.r, MIST_BAND.g, MIST_BAND.b, MIST_BAND.a * 0.75))


func _draw_camp(width: float, height: float, unit: float) -> void:
	var camp_x := width * 0.51
	var ground_y := height * 0.72
	# Camp palisade and supply crates provide a grounded mid-ground silhouette.
	for index in range(-2, 3):
		var post_x := camp_x + float(index) * 18.0 * unit
		draw_line(Vector2(post_x, ground_y), Vector2(post_x, ground_y - 54.0 * unit), WOOD_DARK, 3.0 * unit, true)
		draw_line(Vector2(post_x - 5.0 * unit, ground_y - 45.0 * unit), Vector2(post_x + 5.0 * unit, ground_y - 45.0 * unit), WOOD_LIGHT, 2.0 * unit, true)
	draw_rect(Rect2(camp_x + 34.0 * unit, ground_y - 25.0 * unit, 28.0 * unit, 25.0 * unit), WOOD_DARK)
	draw_line(Vector2(camp_x + 34.0 * unit, ground_y - 16.0 * unit), Vector2(camp_x + 62.0 * unit, ground_y - 16.0 * unit), WOOD_LIGHT, 2.0 * unit, true)
	draw_line(Vector2(camp_x + 48.0 * unit, ground_y - 25.0 * unit), Vector2(camp_x + 48.0 * unit, ground_y), WOOD_LIGHT, 2.0 * unit, true)


func _draw_fire_glow(center: Vector2, radius: float, _unit: float) -> void:
	for step in range(5):
		var scale_factor := 0.96 - float(step) * 0.17
		var alpha := 0.024 + float(step) * 0.013
		draw_circle(center, radius * scale_factor, Color(FIRE_EDGE.r, FIRE_EDGE.g, FIRE_EDGE.b, alpha))
	draw_circle(center, radius * 0.20, Color(FIRE_CORE.r, FIRE_CORE.g, FIRE_CORE.b, 0.10))
	var flicker := sin(_elapsed * 5.2) * 2.0
	draw_colored_polygon(PackedVector2Array([
		center + Vector2(-5.0, 8.0),
		center + Vector2(-2.0, -8.0 - flicker),
		center + Vector2(2.0, -13.0 + flicker * 0.4),
		center + Vector2(5.0, -3.0),
		center + Vector2(4.0, 9.0),
	]), FIRE_EDGE)
	draw_colored_polygon(PackedVector2Array([
		center + Vector2(-2.5, 7.0),
		center + Vector2(0.0, -7.0 + flicker * 0.7),
		center + Vector2(3.0, 7.0),
	]), FIRE_CORE)
	for index in range(5):
		var phase := float(index) * 1.37
		var rise := fmod(_elapsed * (11.0 + float(index) * 2.1) + phase * 10.0, 34.0)
		var ember_x := center.x + sin(_elapsed * 1.8 + phase) * 11.0
		var ember_y := center.y - 10.0 - rise
		var alpha := clampf(1.0 - rise / 34.0, 0.0, 1.0) * EMBER_COLOR.a
		draw_circle(Vector2(ember_x, ember_y), 1.6, Color(EMBER_COLOR.r, EMBER_COLOR.g, EMBER_COLOR.b, alpha))


func _draw_tower(width: float, height: float, unit: float) -> void:
	var tower_x := width * 0.51
	var ground_y := height * 0.68
	var top_y := height * 0.43
	var half_base := 25.0 * unit
	var half_top := 15.0 * unit
	draw_colored_polygon(PackedVector2Array([
		Vector2(tower_x - half_base, ground_y),
		Vector2(tower_x + half_base, ground_y),
		Vector2(tower_x + half_top, top_y),
		Vector2(tower_x - half_top, top_y),
	]), Color(WOOD_DARK.r, WOOD_DARK.g, WOOD_DARK.b, 0.72))
	draw_line(Vector2(tower_x - half_base, ground_y), Vector2(tower_x - half_top, top_y), WOOD_LIGHT, 3.0 * unit, true)
	draw_line(Vector2(tower_x + half_base, ground_y), Vector2(tower_x + half_top, top_y), WOOD_DARK, 3.0 * unit, true)
	for brace in range(3):
		var t0 := float(brace) / 3.0
		var t1 := float(brace + 1) / 3.0
		var y0 := lerpf(ground_y, top_y, t0)
		var y1 := lerpf(ground_y, top_y, t1)
		var w0 := lerpf(half_base, half_top, t0)
		var w1 := lerpf(half_base, half_top, t1)
		draw_line(Vector2(tower_x - w0, y0), Vector2(tower_x + w1, y1), WOOD_LIGHT, 1.8 * unit, true)
		draw_line(Vector2(tower_x + w0, y0), Vector2(tower_x - w1, y1), WOOD_DARK, 1.4 * unit, true)
	var platform_y := top_y - 2.0 * unit
	draw_rect(Rect2(tower_x - 24.0 * unit, platform_y - 5.0 * unit, 48.0 * unit, 8.0 * unit), WOOD_DARK)
	draw_line(Vector2(tower_x - 24.0 * unit, platform_y - 4.0 * unit), Vector2(tower_x - 28.0 * unit, platform_y - 17.0 * unit), WOOD_LIGHT, 2.2 * unit, true)
	draw_line(Vector2(tower_x + 24.0 * unit, platform_y - 4.0 * unit), Vector2(tower_x + 28.0 * unit, platform_y - 17.0 * unit), WOOD_LIGHT, 2.2 * unit, true)
	draw_colored_polygon(PackedVector2Array([
		Vector2(tower_x - 24.0 * unit, platform_y - 16.0 * unit),
		Vector2(tower_x, platform_y - 36.0 * unit),
		Vector2(tower_x + 24.0 * unit, platform_y - 16.0 * unit),
	]), WOOD_DARK)
	_draw_flag(Vector2(tower_x + 19.0 * unit, platform_y - 13.0 * unit), 44.0 * unit, 18.0 * unit, FLAG_EMBER, 0.7)
	_draw_brief_glow(Vector2(tower_x, platform_y - 20.0 * unit))


func _draw_tents(width: float, height: float, unit: float) -> void:
	var positions := [
		Vector2(width * 0.40, height * 0.69),
		Vector2(width * 0.44, height * 0.73),
		Vector2(width * 0.59, height * 0.70),
	]
	for index in range(positions.size()):
		var pos: Vector2 = positions[index]
		var tent_width := (58.0 if index != 1 else 48.0) * unit
		var tent_height := (36.0 if index != 1 else 30.0) * unit
		draw_colored_polygon(PackedVector2Array([
			pos + Vector2(-tent_width * 0.5, 0.0),
			pos + Vector2(0.0, -tent_height),
			pos + Vector2(tent_width * 0.5, 0.0),
		]), CANVAS_DARK)
		draw_colored_polygon(PackedVector2Array([
			pos + Vector2(-tent_width * 0.5, 0.0),
			pos + Vector2(0.0, -tent_height),
			pos + Vector2(-tent_width * 0.08, -tent_height * 0.60),
			pos + Vector2(-tent_width * 0.25, 0.0),
		]), CANVAS_LIT)
		draw_line(pos + Vector2(0.0, -tent_height), pos + Vector2(0.0, 0.0), WOOD_DARK, 1.4 * unit, true)
		draw_line(pos + Vector2(-tent_width * 0.5, 0.0), pos + Vector2(tent_width * 0.5, 0.0), WOOD_DARK, 1.8 * unit, true)
		if index == 0:
			_draw_flag(pos + Vector2(0.0, -tent_height), 28.0 * unit, 12.0 * unit, FLAG_STEEL, 0.2)


static func flag_polygon(top: Vector2, flag_width: float, wave: float) -> PackedVector2Array:
	var tip := top + Vector2(flag_width, 2.0 + wave)
	var lower := top + Vector2(flag_width, 12.0 + wave)
	var mid := top + Vector2(flag_width * 0.55, 7.0 - wave * 0.5)
	return PackedVector2Array([top, tip, lower, mid])


func _draw_flag(base: Vector2, pole_height: float, flag_width: float, color: Color, phase: float) -> void:
	var top := base - Vector2(0.0, pole_height)
	draw_line(base, top, WOOD_LIGHT, 2.0, true)
	var wave := sin(_elapsed * 2.1 + phase) * 3.0
	draw_colored_polygon(flag_polygon(top, flag_width, wave), color)


func _draw_brief_glow(center: Vector2) -> void:
	draw_circle(center, 11.0, Color(FIRE_EDGE.r, FIRE_EDGE.g, FIRE_EDGE.b, 0.12))
	draw_circle(center, 5.0, Color(FIRE_CORE.r, FIRE_CORE.g, FIRE_CORE.b, 0.22))
