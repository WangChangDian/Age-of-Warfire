class_name WarfireSafeArea
extends RefCounted


static func calculate(safe_area: Rect2i, window_size: Vector2i, viewport_size: Vector2) -> Dictionary:
	if window_size.x <= 0 or window_size.y <= 0 or viewport_size.x <= 0.0 or viewport_size.y <= 0.0 \
		or safe_area.size.x <= 0 or safe_area.size.y <= 0:
		return _empty_insets()
	var scale_x := viewport_size.x / float(window_size.x)
	var scale_y := viewport_size.y / float(window_size.y)
	var safe_end := safe_area.position + safe_area.size
	return {
		"left": clampf(float(safe_area.position.x) * scale_x, 0.0, viewport_size.x),
		"top": clampf(float(safe_area.position.y) * scale_y, 0.0, viewport_size.y),
		"right": clampf(float(window_size.x - safe_end.x) * scale_x, 0.0, viewport_size.x),
		"bottom": clampf(float(window_size.y - safe_end.y) * scale_y, 0.0, viewport_size.y),
	}


static func display_insets(viewport_size: Vector2) -> Dictionary:
	var window_size := DisplayServer.window_get_size()
	if window_size.x <= 0 or window_size.y <= 0:
		return _empty_insets()
	return calculate(DisplayServer.get_display_safe_area(), window_size, viewport_size)


static func _empty_insets() -> Dictionary:
	return {"left": 0.0, "top": 0.0, "right": 0.0, "bottom": 0.0}
