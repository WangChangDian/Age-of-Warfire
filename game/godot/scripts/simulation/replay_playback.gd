class_name WarfireReplayPlayback
extends RefCounted

var registry: WarfireContentRegistry
var replay: Dictionary = {}
var runner: WarfireSimulationRunner
var commands_by_tick: Dictionary = {}
var max_tick: int = 0


func load_from_dict(source: Dictionary, content_registry: WarfireContentRegistry) -> Array[String]:
	var errors: Array[String] = []
	registry = content_registry
	replay = source.duplicate(true)
	if registry == null:
		errors.append("replay registry is required")
		return errors
	var header: Dictionary = replay.get("header", {})
	if header.is_empty():
		errors.append("replay header is missing")
		return errors
	if str(header.get("simulation_version", "")) != WarfireWorldState.SIMULATION_VERSION:
		errors.append("replay simulation version mismatch: re-record required")
	if str(header.get("catalog_hash", "")) != registry.catalog_hash:
		errors.append("replay content catalog mismatch: re-record required")
	var header_content_version := str(header.get("content_version", ""))
	if not header_content_version.is_empty() and header_content_version != str(registry.manifest.get("content_version", "")):
		errors.append("replay content version mismatch: re-record required")
	var players: Array = header.get("players", [])
	if players.is_empty():
		errors.append("replay player roster is missing")
	if not errors.is_empty():
		return errors
	runner = WarfireSimulationRunner.new()
	errors = runner.start_match(
		registry,
		str(header.get("map_id", "")),
		players,
		int(header.get("rng_seed", 1)))
	if not errors.is_empty():
		return errors
	commands_by_tick.clear()
	max_tick = 0
	for value in replay.get("commands", []):
		if value is Dictionary:
			var tick := int(value.get("tick", 0))
			if tick < 1:
				continue
			if not commands_by_tick.has(tick):
				commands_by_tick[tick] = []
			commands_by_tick[tick].append(value.get("command", {}))
			max_tick = maxi(max_tick, tick)
	for value in replay.get("checkpoints", []):
		if value is Dictionary:
			max_tick = maxi(max_tick, int(value.get("tick", 0)))
	return errors


func load_file(path: String, content_registry: WarfireContentRegistry) -> Array[String]:
	if not FileAccess.file_exists(path):
		return ["replay file not found: " + path]
	var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(path))
	if not parsed is Dictionary:
		return ["replay file is not valid JSON object"]
	return load_from_dict(parsed, content_registry)


func seek_to_tick(target_tick: int) -> Array[String]:
	if runner == null or replay.is_empty():
		return ["replay is not loaded"]
	var target := clampi(target_tick, 0, max_tick)
	var errors: Array[String] = []
	# Replay must always reconstruct from the locked starting state. A future
	# keyframe cache can optimize this without changing authority semantics.
	var header: Dictionary = replay.get("header", {})
	runner = WarfireSimulationRunner.new()
	errors = runner.start_match(
		registry,
		str(header.get("map_id", "")),
		header.get("players", []),
		int(header.get("rng_seed", 1)))
	if not errors.is_empty():
		return errors
	for tick in range(1, target + 1):
		for record in commands_by_tick.get(tick, []):
			if not record is Dictionary:
				continue
			var command: Dictionary = record
			var result := runner.submit_command(
				int(command.get("player_id", 0)),
				str(command.get("type", "")),
				command.get("payload", {}))
			if not bool(result.get("accepted", false)):
				errors.append("replay command rejected at tick %d: %s" % [tick, result.get("reason", "UNKNOWN")])
		runner.step(1)
		if runner.world.match_phase == "ENDED" and tick < target:
			errors.append("replay ended before seek target")
			break
	return errors


func advance_to_tick(target_tick: int) -> Array[String]:
	if runner == null or replay.is_empty():
		return ["replay is not loaded"]
	var target := clampi(target_tick, 0, max_tick)
	if target < runner.world.tick:
		return seek_to_tick(target)
	var errors: Array[String] = []
	while runner.world.tick < target:
		var next_tick := runner.world.tick + 1
		for record in commands_by_tick.get(next_tick, []):
			if not record is Dictionary:
				continue
			var command: Dictionary = record
			var result := runner.submit_command(
				int(command.get("player_id", 0)),
				str(command.get("type", "")),
				command.get("payload", {}))
			if not bool(result.get("accepted", false)):
				errors.append("replay command rejected at tick %d: %s" % [next_tick, result.get("reason", "UNKNOWN")])
		runner.step(1)
		if runner.world.match_phase == "ENDED" and runner.world.tick < target:
			errors.append("replay ended before requested tick")
			break
	return errors


func get_world() -> WarfireWorldState:
	return runner.world if runner != null else null


func get_checkpoints() -> Array[Dictionary]:
	var result: Array[Dictionary] = []
	for value in replay.get("checkpoints", []):
		if value is Dictionary:
			result.append(value.duplicate(true))
	result.sort_custom(func(a: Dictionary, b: Dictionary) -> bool: return int(a.get("tick", 0)) < int(b.get("tick", 0)))
	return result


func state_hash() -> String:
	return WarfireSnapshotSerializer.state_hash(runner.world) if runner != null and runner.world != null else ""
