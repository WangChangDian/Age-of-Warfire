extends Control

const APP_VERSION := "0.1.0"


func _ready() -> void:
	$Center/Subtitle.text = "BOOT SCENE  ·  v%s" % APP_VERSION
	print("Warfire boot scene ready: v%s" % APP_VERSION)
