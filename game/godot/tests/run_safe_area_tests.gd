extends SceneTree

const SafeArea = preload("res://scripts/presentation/safe_area.gd")

var checks: int = 0
var failures: Array[String] = []


func _initialize() -> void:
	var viewport := Vector2(1280.0, 720.0)
	var full := SafeArea.calculate(Rect2i(0, 0, 844, 390), Vector2i(844, 390), viewport)
	_check(float(full.get("left", -1.0)) == 0.0, "full display has no left inset")
	_check(float(full.get("right", -1.0)) == 0.0, "full display has no right inset")
	var notched := SafeArea.calculate(Rect2i(44, 0, 756, 390), Vector2i(844, 390), viewport)
	_check(absf(float(notched.get("left", 0.0)) - 66.729857) < 0.01, "left notch inset scales to viewport")
	_check(absf(float(notched.get("right", 0.0)) - 66.729857) < 0.01, "right inset scales to viewport")
	_check(float(notched.get("top", -1.0)) == 0.0, "landscape notch has no top inset")
	var gesture := SafeArea.calculate(Rect2i(20, 10, 1310, 700), Vector2i(1350, 720), viewport)
	_check(float(gesture.get("bottom", 0.0)) > 0.0, "bottom gesture area is retained")
	var invalid := SafeArea.calculate(Rect2i(), Vector2i.ZERO, viewport)
	_check(float(invalid.get("left", -1.0)) == 0.0, "invalid display size falls back to zero")
	_check(float(invalid.get("right", -1.0)) == 0.0, "empty safe area does not hide the right side")
	_check(float(invalid.get("bottom", -1.0)) == 0.0, "empty safe area does not hide the bottom side")
	_finish()


func _check(condition: bool, message: String) -> void:
	checks += 1
	if not condition:
		failures.append(message)


func _finish() -> void:
	if failures.is_empty():
		print("SAFE AREA TESTS PASSED: %d checks" % checks)
		quit(0)
	else:
		print("SAFE AREA TESTS FAILED: %d/%d checks failed" % [failures.size(), checks])
		for failure in failures:
			print(" - ", failure)
		quit(1)
