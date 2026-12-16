class_name WarfireUiIcon
extends Control

var icon_id: String = WarfireUiTokens.ICON_UI_WARNING
var tint: Color = WarfireUiTokens.COLOR_TEXT_PRIMARY
var pixel_size: float = 24.0


func _init() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	focus_mode = Control.FOCUS_NONE
	custom_minimum_size = Vector2(24.0, 24.0)


func configure(icon_id_value: String, size_value: float = 24.0, color_value: Color = WarfireUiTokens.COLOR_TEXT_PRIMARY) -> WarfireUiIcon:
	icon_id = WarfireUiTokens.normalize_icon_id(icon_id_value)
	pixel_size = maxf(12.0, size_value)
	tint = color_value
	custom_minimum_size = Vector2(pixel_size, pixel_size)
	size = Vector2(pixel_size, pixel_size)
	queue_redraw()
	return self


func _draw() -> void:
	var side := minf(size.x if size.x > 0.0 else pixel_size, size.y if size.y > 0.0 else pixel_size)
	if side <= 0.0:
		side = pixel_size
	var center := Vector2(size.x if size.x > 0.0 else side, size.y if size.y > 0.0 else side) * 0.5
	var radius := side * 0.5
	var stroke := maxf(1.5, side * 0.11)
	var soft := Color(tint.r, tint.g, tint.b, minf(1.0, tint.a * 0.55))

	match icon_id:
		WarfireUiTokens.ICON_RESOURCE_FOOD:
			draw_line(center + Vector2(0, radius * 0.8), center + Vector2(0, -radius * 0.85), tint, stroke, true)
			draw_line(center + Vector2(-radius * 0.45, radius * 0.2), center + Vector2(-radius * 0.85, -radius * 0.2), tint, stroke, true)
			draw_line(center + Vector2(radius * 0.45, radius * 0.2), center + Vector2(radius * 0.85, -radius * 0.2), tint, stroke, true)
			draw_circle(center + Vector2(-radius * 0.35, -radius * 0.45), radius * 0.18, tint)
			draw_circle(center + Vector2(radius * 0.35, -radius * 0.45), radius * 0.18, tint)
		WarfireUiTokens.ICON_RESOURCE_WOOD:
			draw_line(center + Vector2(-radius * 0.75, -radius * 0.45), center + Vector2(radius * 0.55, radius * 0.45), tint, stroke * 1.4, true)
			draw_line(center + Vector2(-radius * 0.45, -radius * 0.75), center + Vector2(radius * 0.75, radius * 0.15), tint, stroke * 1.4, true)
			draw_circle(center + Vector2(radius * 0.55, radius * 0.45), radius * 0.18, soft)
			draw_circle(center + Vector2(radius * 0.75, radius * 0.15), radius * 0.18, soft)
		WarfireUiTokens.ICON_RESOURCE_GOLD:
			draw_arc(center, radius * 0.72, 0.0, TAU, 24, tint, stroke, true)
			draw_arc(center, radius * 0.38, 0.0, TAU, 18, soft, stroke, true)
			draw_line(center + Vector2(0, -radius * 0.3), center + Vector2(0, radius * 0.3), tint, stroke, true)
		WarfireUiTokens.ICON_STATUS_POPULATION:
			draw_circle(center + Vector2(0, -radius * 0.42), radius * 0.26, tint)
			draw_arc(center + Vector2(0, radius * 0.35), radius * 0.6, PI, TAU, 16, tint, stroke, true)
		WarfireUiTokens.ICON_STATUS_AGE:
			draw_line(center + Vector2(-radius * 0.65, -radius * 0.8), center + Vector2(radius * 0.65, -radius * 0.8), tint, stroke, true)
			draw_line(center + Vector2(-radius * 0.65, radius * 0.8), center + Vector2(radius * 0.65, radius * 0.8), tint, stroke, true)
			draw_line(center + Vector2(-radius * 0.45, -radius * 0.6), center + Vector2(radius * 0.45, radius * 0.6), tint, stroke, true)
			draw_line(center + Vector2(radius * 0.45, -radius * 0.6), center + Vector2(-radius * 0.45, radius * 0.6), tint, stroke, true)
		WarfireUiTokens.ICON_COMMAND_BUILD:
			draw_line(center + Vector2(-radius * 0.65, radius * 0.7), center + Vector2(radius * 0.35, -radius * 0.3), tint, stroke * 1.3, true)
			draw_line(center + Vector2(radius * 0.05, -radius * 0.62), center + Vector2(radius * 0.65, -radius * 0.02), tint, stroke * 1.7, true)
		WarfireUiTokens.ICON_COMMAND_TRAIN:
			draw_line(center + Vector2(0, radius * 0.85), center + Vector2(0, -radius * 0.82), tint, stroke * 1.3, true)
			draw_line(center + Vector2(-radius * 0.45, -radius * 0.25), center + Vector2(radius * 0.45, -radius * 0.25), tint, stroke, true)
			draw_line(center + Vector2(0, -radius * 0.82), center + Vector2(-radius * 0.2, -radius * 0.5), tint, stroke, true)
			draw_line(center + Vector2(0, -radius * 0.82), center + Vector2(radius * 0.2, -radius * 0.5), tint, stroke, true)
		WarfireUiTokens.ICON_COMMAND_RESEARCH:
			draw_line(center + Vector2(-radius * 0.2, -radius * 0.72), center + Vector2(radius * 0.2, -radius * 0.72), tint, stroke, true)
			draw_polyline(PackedVector2Array([center + Vector2(-radius * 0.2, -radius * 0.42), center + Vector2(-radius * 0.2, radius * 0.15), center + Vector2(-radius * 0.68, radius * 0.7), center + Vector2(radius * 0.68, radius * 0.7), center + Vector2(radius * 0.2, radius * 0.15), center + Vector2(radius * 0.2, -radius * 0.42)]), tint, stroke, true)
			draw_line(center + Vector2(-radius * 0.42, radius * 0.35), center + Vector2(radius * 0.42, radius * 0.35), soft, stroke, true)
		WarfireUiTokens.ICON_COMMAND_ATTACK:
			draw_line(center + Vector2(-radius * 0.72, radius * 0.72), center + Vector2(radius * 0.72, -radius * 0.72), tint, stroke * 1.35, true)
			draw_line(center + Vector2(radius * 0.72, radius * 0.72), center + Vector2(-radius * 0.72, -radius * 0.72), soft, stroke * 1.35, true)
		WarfireUiTokens.ICON_COMMAND_ATTACK_MOVE:
			draw_line(center + Vector2(-radius * 0.78, radius * 0.55), center + Vector2(radius * 0.5, radius * 0.55), tint, stroke, true)
			draw_line(center + Vector2(radius * 0.5, radius * 0.55), center + Vector2(radius * 0.15, radius * 0.2), tint, stroke, true)
			draw_line(center + Vector2(radius * 0.5, radius * 0.55), center + Vector2(radius * 0.15, radius * 0.9), tint, stroke, true)
			draw_line(center + Vector2(-radius * 0.55, -radius * 0.65), center + Vector2(radius * 0.55, -radius * 0.65), soft, stroke, true)
		WarfireUiTokens.ICON_COMMAND_STOP:
			draw_rect(Rect2(center - Vector2(radius * 0.62, radius * 0.62), Vector2(radius * 1.24, radius * 1.24)), tint, false, stroke * 1.2)
			draw_rect(Rect2(center - Vector2(radius * 0.3, radius * 0.3), Vector2(radius * 0.6, radius * 0.6)), soft, true)
		WarfireUiTokens.ICON_COMMAND_FORMATION:
			draw_circle(center + Vector2(-radius * 0.52, -radius * 0.3), radius * 0.18, tint)
			draw_circle(center + Vector2(radius * 0.52, -radius * 0.3), radius * 0.18, tint)
			draw_circle(center + Vector2(0, radius * 0.45), radius * 0.18, tint)
			draw_line(center + Vector2(-radius * 0.52, -radius * 0.1), center + Vector2(-radius * 0.16, radius * 0.25), soft, stroke, true)
			draw_line(center + Vector2(radius * 0.52, -radius * 0.1), center + Vector2(radius * 0.16, radius * 0.25), soft, stroke, true)
		WarfireUiTokens.ICON_COMMAND_REPAIR:
			draw_line(center + Vector2(-radius * 0.65, -radius * 0.55), center + Vector2(radius * 0.55, radius * 0.55), tint, stroke * 1.2, true)
			draw_line(center + Vector2(-radius * 0.2, -radius * 0.75), center + Vector2(radius * 0.75, radius * 0.2), tint, stroke * 1.2, true)
			draw_arc(center + Vector2(-radius * 0.62, radius * 0.62), radius * 0.25, 0.0, TAU, 12, soft, stroke, true)
		WarfireUiTokens.ICON_COMMAND_GATHER:
			draw_line(center + Vector2(-radius * 0.55, radius * 0.7), center + Vector2(radius * 0.55, -radius * 0.25), tint, stroke, true)
			draw_arc(center + Vector2(radius * 0.35, -radius * 0.45), radius * 0.3, PI * 0.15, PI * 1.15, 10, tint, stroke, true)
		WarfireUiTokens.ICON_COMMAND_MOVE:
			draw_line(center + Vector2(-radius * 0.7, 0), center + Vector2(radius * 0.6, 0), tint, stroke, true)
			draw_line(center + Vector2(radius * 0.6, 0), center + Vector2(radius * 0.15, -radius * 0.45), tint, stroke, true)
			draw_line(center + Vector2(radius * 0.6, 0), center + Vector2(radius * 0.15, radius * 0.45), tint, stroke, true)
		WarfireUiTokens.ICON_UI_SETTINGS:
			draw_arc(center, radius * 0.42, 0.0, TAU, 20, tint, stroke, true)
			for index in range(4):
				var angle := float(index) * PI * 0.5
				var direction := Vector2(cos(angle), sin(angle))
				draw_line(center + direction * radius * 0.48, center + direction * radius * 0.78, tint, stroke, true)
		WarfireUiTokens.ICON_UI_BACK:
			draw_line(center + Vector2(radius * 0.65, 0), center + Vector2(-radius * 0.65, 0), tint, stroke, true)
			draw_line(center + Vector2(-radius * 0.65, 0), center + Vector2(-radius * 0.15, -radius * 0.48), tint, stroke, true)
			draw_line(center + Vector2(-radius * 0.65, 0), center + Vector2(-radius * 0.15, radius * 0.48), tint, stroke, true)
		WarfireUiTokens.ICON_UI_CLOSE:
			draw_line(center + Vector2(-radius * 0.55, -radius * 0.55), center + Vector2(radius * 0.55, radius * 0.55), tint, stroke * 1.2, true)
			draw_line(center + Vector2(radius * 0.55, -radius * 0.55), center + Vector2(-radius * 0.55, radius * 0.55), tint, stroke * 1.2, true)
		WarfireUiTokens.ICON_UI_WARNING:
			draw_polyline(PackedVector2Array([center + Vector2(0, -radius * 0.8), center + Vector2(radius * 0.82, radius * 0.7), center + Vector2(-radius * 0.82, radius * 0.7), center + Vector2(0, -radius * 0.8)]), tint, stroke, true)
			draw_line(center + Vector2(0, -radius * 0.25), center + Vector2(0, radius * 0.25), tint, stroke, true)
			draw_circle(center + Vector2(0, radius * 0.47), radius * 0.1, tint)
		WarfireUiTokens.ICON_UI_PAUSE:
			draw_rect(Rect2(center + Vector2(-radius * 0.52, -radius * 0.62), Vector2(radius * 0.3, radius * 1.24)), tint, true)
			draw_rect(Rect2(center + Vector2(radius * 0.22, -radius * 0.62), Vector2(radius * 0.3, radius * 1.24)), tint, true)
		WarfireUiTokens.ICON_UI_REPLAY:
			draw_arc(center, radius * 0.62, -PI * 0.35, PI * 1.05, 18, tint, stroke, true)
			draw_line(center + Vector2(radius * 0.25, -radius * 0.8), center + Vector2(radius * 0.72, -radius * 0.35), tint, stroke, true)
			draw_line(center + Vector2(radius * 0.72, -radius * 0.35), center + Vector2(radius * 0.22, -radius * 0.12), tint, stroke, true)
		WarfireUiTokens.ICON_UI_MORE:
			draw_circle(center + Vector2(-radius * 0.52, 0), radius * 0.13, tint)
			draw_circle(center, radius * 0.13, tint)
			draw_circle(center + Vector2(radius * 0.52, 0), radius * 0.13, tint)
		WarfireUiTokens.ICON_UI_PROFILE:
			draw_circle(center + Vector2(0, -radius * 0.4), radius * 0.3, tint)
			draw_arc(center + Vector2(0, radius * 0.42), radius * 0.64, PI, TAU, 16, tint, stroke, true)
		WarfireUiTokens.ICON_UI_MATCHES:
			draw_rect(Rect2(center - Vector2(radius * 0.65, radius * 0.68), Vector2(radius * 1.3, radius * 1.36)), tint, false, stroke)
			draw_line(center + Vector2(-radius * 0.4, -radius * 0.22), center + Vector2(radius * 0.4, -radius * 0.22), soft, stroke, true)
			draw_line(center + Vector2(-radius * 0.4, radius * 0.15), center + Vector2(radius * 0.2, radius * 0.15), soft, stroke, true)
		WarfireUiTokens.ICON_UI_EXIT:
			draw_polyline(PackedVector2Array([center + Vector2(-radius * 0.65, -radius * 0.75), center + Vector2(-radius * 0.65, radius * 0.75), center + Vector2(radius * 0.1, radius * 0.75)]), tint, stroke, true)
			draw_line(center + Vector2(-radius * 0.1, 0), center + Vector2(radius * 0.75, 0), tint, stroke, true)
			draw_line(center + Vector2(radius * 0.75, 0), center + Vector2(radius * 0.35, -radius * 0.38), tint, stroke, true)
			draw_line(center + Vector2(radius * 0.75, 0), center + Vector2(radius * 0.35, radius * 0.38), tint, stroke, true)
		WarfireUiTokens.ICON_UI_HEALTH:
			draw_rect(Rect2(center - Vector2(radius * 0.2, radius * 0.7), Vector2(radius * 0.4, radius * 1.4)), tint, true)
			draw_rect(Rect2(center - Vector2(radius * 0.7, radius * 0.2), Vector2(radius * 1.4, radius * 0.4)), tint, true)
		WarfireUiTokens.ICON_UI_CLOCK:
			draw_arc(center, radius * 0.72, 0.0, TAU, 24, tint, stroke, true)
			draw_line(center, center + Vector2(0, -radius * 0.44), tint, stroke, true)
			draw_line(center, center + Vector2(radius * 0.34, radius * 0.16), tint, stroke, true)
		_:
			draw_polyline(PackedVector2Array([center + Vector2(0, -radius * 0.75), center + Vector2(radius * 0.75, 0), center + Vector2(0, radius * 0.75), center + Vector2(-radius * 0.75, 0), center + Vector2(0, -radius * 0.75)]), tint, stroke, true)
