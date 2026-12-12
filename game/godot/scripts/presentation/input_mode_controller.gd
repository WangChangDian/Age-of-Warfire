class_name WarfireInputModeController
extends RefCounted

enum Mode {
	DEFAULT,
	BOX_SELECT,
	BUILD_PLACEMENT,
	ATTACK_MOVE_TARGET,
	RALLY_TARGET,
	REPAIR_TARGET,
}

var mode: Mode = Mode.DEFAULT
var building_definition_id: String = ""


func set_default() -> void:
	mode = Mode.DEFAULT
	building_definition_id = ""


func set_box_select() -> void:
	mode = Mode.BOX_SELECT
	building_definition_id = ""


func set_build_placement(building_id: String) -> void:
	mode = Mode.BUILD_PLACEMENT
	building_definition_id = building_id


func set_attack_move() -> void:
	mode = Mode.ATTACK_MOVE_TARGET
	building_definition_id = ""


func set_rally() -> void:
	mode = Mode.RALLY_TARGET
	building_definition_id = ""


func set_repair() -> void:
	mode = Mode.REPAIR_TARGET
	building_definition_id = ""


func cancel() -> void:
	set_default()


func is_default() -> bool:
	return mode == Mode.DEFAULT
