extends Control

const APP_VERSION := "0.1.0"

var touch_count := 0
var exit_requested := false


func _ready() -> void:
	$Center/Subtitle.text = "BOOT SCENE  ·  v%s" % APP_VERSION
	var show_exit := bool(ProjectSettings.get_setting("warfire/debug_exit_button", true))
	$Center/ExitButton.visible = show_exit
	if show_exit:
		$Center/ExitButton.pressed.connect(_on_exit_pressed)
	print("Warfire boot scene ready: v%s" % APP_VERSION)


func _input(event: InputEvent) -> void:
	var pressed := false
	var position := Vector2.ZERO
	if event is InputEventScreenTouch and event.pressed:
		pressed = true
		position = event.position
	elif event is InputEventMouseButton and event.button_index == MOUSE_BUTTON_LEFT and event.pressed:
		pressed = true
		position = event.position

	if not pressed:
		return

	if $Center/ExitButton.visible:
		var viewport_size := get_viewport_rect().size
		var exit_zone := Rect2(
			viewport_size * Vector2(0.25, 0.48),
			viewport_size * Vector2(0.50, 0.18)
		)
		if exit_zone.has_point(position) or $Center/ExitButton.get_global_rect().has_point(position):
			_on_exit_pressed()
			return

	touch_count += 1
	$Center/Subtitle.text = "TOUCH OK  ·  %d" % touch_count
	print("Warfire touch received: %s" % position)


func _on_exit_pressed() -> void:
	# P0 debug-only exit. Release builds set warfire/debug_exit_button=false.
	if exit_requested:
		return
	exit_requested = true
	print("Warfire exit requested")
	if OS.get_name() == "iOS":
		# iOS does not terminate the app reliably from SceneTree.quit().
		# Debug-only: kill our own process; replace with a native host bridge later.
		var kill_result := OS.kill(OS.get_process_id())
		print("Warfire iOS exit kill result: %s" % kill_result)
		return
	get_tree().quit()
