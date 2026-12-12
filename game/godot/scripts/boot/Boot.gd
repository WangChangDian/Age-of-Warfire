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
	if event is InputEventScreenTouch and event.pressed:
		# Fallback for platforms where the Button's GUI input is consumed by the host view.
		if $Center/ExitButton.visible and $Center/ExitButton.get_global_rect().has_point(event.position):
			_on_exit_pressed()
			return
		touch_count += 1
		$Center/Subtitle.text = "TOUCH OK  ·  %d" % touch_count
		print("Warfire touch received: %s" % event.position)


func _on_exit_pressed() -> void:
	# P0 debug-only exit. Release builds set warfire/debug_exit_button=false.
	if exit_requested:
		return
	exit_requested = true
	print("Warfire exit requested")
	get_tree().quit()
