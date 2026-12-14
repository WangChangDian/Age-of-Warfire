extends Control

const APP_VERSION := "0.1.0"
const RuntimeBridge = preload("res://scripts/native/godot_runtime_bridge.gd")

var touch_count := 0
var exit_requested := false
var _resident_host := false
var _battle_requested := false


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	$Center/Subtitle.text = "BOOT SCENE  ·  v%s" % APP_VERSION
	_resident_host = RuntimeBridge.is_ios_file_bridge_available()
	var show_exit := bool(ProjectSettings.get_setting("warfire/debug_exit_button", true)) and not _resident_host
	$Center/ExitButton.visible = show_exit
	if show_exit:
		$Center/ExitButton.pressed.connect(_on_exit_pressed)
	if _resident_host:
		_set_idle_tree(true)
	else:
		call_deferred("_enter_battle")
	print("Warfire boot scene ready: v%s resident=%s" % [APP_VERSION, str(_resident_host)])


func _process(_delta: float) -> void:
	if not _resident_host or _battle_requested:
		return
	var command := RuntimeBridge.poll_ios_command()
	if command.is_empty():
		return
	var type := str(command.get("type", ""))
	var reason := str(command.get("reason", ""))
	match type:
		"START_MATCH":
			_enter_battle()
		"STOP_MATCH":
			_set_idle_tree(true)
			RuntimeBridge.ack_ios_control("MATCH_STOPPED", reason, 0)
		"PAUSE_MATCH":
			_set_idle_tree(true)
			RuntimeBridge.ack_ios_control("PAUSED", reason, 0)
		"RESUME_MATCH":
			_set_idle_tree(false)
			RuntimeBridge.ack_ios_control("RESUMED", reason, 0)


func _enter_battle() -> void:
	if _battle_requested:
		return
	_battle_requested = true
	_set_idle_tree(false)
	var error := get_tree().change_scene_to_file("res://scenes/game/Battle.tscn")
	if error == OK:
		return
	_battle_requested = false
	_set_idle_tree(true)
	RuntimeBridge.ack_ios_control("STOP_FAILED", "SCENE_LOAD_FAILED", 0)
	RuntimeBridge.report_runtime_event("ERROR", "", "SCENE_LOAD_FAILED", 0, {
		"code": "SCENE_LOAD_FAILED",
		"scene": "res://scenes/game/Battle.tscn",
	})


func _set_idle_tree(idle: bool) -> void:
	get_tree().paused = idle
	AudioServer.set_bus_mute(0, idle)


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
	if RuntimeBridge.request_close("USER_EXIT"):
		return
	if OS.get_name() == "iOS":
		# Debug-only fallback when no native host bridge is installed.
		var kill_result := OS.kill(OS.get_process_id())
		print("Warfire iOS exit kill result: %s" % kill_result)
		return
	get_tree().quit()
