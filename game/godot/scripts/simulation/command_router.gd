class_name WarfireCommandRouter
extends RefCounted

var simulation: WarfireSimulationRunner


func _init(runner: WarfireSimulationRunner) -> void:
	simulation = runner


func submit(player_id: int, command_type: String, payload: Dictionary = {}) -> Dictionary:
	return simulation.submit_command(player_id, command_type, payload)
