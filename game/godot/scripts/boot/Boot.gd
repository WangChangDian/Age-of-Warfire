extends Control

const APP_VERSION := "0.1.0"

var touch_count := 0


func _ready() -> void:
	$Center/Subtitle.text = "BOOT SCENE  ·  v%s" % APP_VERSION
	print("Warfire boot scene ready: v%s" % APP_VERSION)


func _input(event: InputEvent) -> void:
	if event is InputEventScreenTouch and event.pressed:
		touch_count += 1
		$Center/Subtitle.text = "TOUCH OK  ·  %d" % touch_count
		print("Warfire touch received: %s" % event.position)
