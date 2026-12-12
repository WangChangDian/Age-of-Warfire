class_name WarfireReplayRecorder
extends RefCounted

var header: Dictionary = {}
var commands: Array[Dictionary] = []
var checkpoints: Array[Dictionary] = []


func start(header_data: Dictionary, world: WarfireWorldState) -> void:
	header = header_data.duplicate(true)
	commands.clear()
	checkpoints.clear()
	record_checkpoint(world, "match_start")


func record_command(command: Dictionary) -> void:
	commands.append(command.duplicate(true))


func record_checkpoint(world: WarfireWorldState, label: String = "") -> void:
	checkpoints.append({
		"tick": world.tick,
		"label": label,
		"state_hash": WarfireSnapshotSerializer.state_hash(world),
	})


func to_dict() -> Dictionary:
	return {
		"header": header.duplicate(true),
		"commands": commands.duplicate(true),
		"checkpoints": checkpoints.duplicate(true),
	}
