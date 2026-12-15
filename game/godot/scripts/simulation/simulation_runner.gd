class_name WarfireSimulationRunner
extends RefCounted

const Q_PER_CELL := 1024
const INVALID_CELL := Vector2i(-1, -1)
const FormationPlanner = preload("res://scripts/simulation/formation_planner.gd")
const VisibilityService = preload("res://scripts/simulation/visibility_service.gd")
const TeamObservation = preload("res://scripts/simulation/team_observation.gd")

var registry: WarfireContentRegistry
var world: WarfireWorldState
var map_state: WarfireMapState
var path_service: WarfirePathService
var command_router: WarfireCommandRouter
var replay_recorder: WarfireReplayRecorder
var visibility_service

var _pending_commands: Array[Dictionary] = []
var _next_command_sequence: int = 1
var _movement_stuck_ticks: Dictionary = {}
var _movement_last_detour_cell: Dictionary = {}
var _movement_next_repath_tick: Dictionary = {}
var _pending_checkpoints: Array[String] = []


func start_match(content_registry: WarfireContentRegistry, map_id: String, player_specs: Array, rng_seed: int = 1) -> Array[String]:
	var errors: Array[String] = []
	registry = content_registry
	if registry == null or registry.manifest.is_empty():
		errors.append("content registry is not loaded")
		return errors
	if player_specs.is_empty():
		errors.append("at least one player is required")
		return errors
	world = WarfireWorldState.new()
	world.map_id = map_id
	world.catalog_hash = registry.catalog_hash
	world.rng_seed = rng_seed
	var map_definition: Dictionary = registry.maps.get(map_id, {})
	var balance_profile: Dictionary = registry.balance_profiles.get(str(map_definition.get("balance_profile_id", "")), {})
	world.match_time_limit_ticks = int(balance_profile.get("match_time_limit_ticks", 0))
	map_state = WarfireMapState.new()
	errors.append_array(map_state.load_from(registry, map_id))
	if not errors.is_empty():
		return errors
	path_service = WarfirePathService.new(map_state, registry)
	command_router = WarfireCommandRouter.new(self)
	visibility_service = VisibilityService.new()
	visibility_service.configure(registry, map_state)
	replay_recorder = WarfireReplayRecorder.new()
	_pending_commands.clear()
	_next_command_sequence = 1
	_movement_stuck_ticks.clear()
	_movement_last_detour_cell.clear()
	_movement_next_repath_tick.clear()
	_pending_checkpoints.clear()

	var specs := player_specs.duplicate(true)
	specs.sort_custom(func(a: Dictionary, b: Dictionary) -> bool: return int(a.get("player_id", 0)) < int(b.get("player_id", 0)))
	for spec in specs:
		if not _create_player(spec, errors):
			continue
	if not errors.is_empty():
		return errors

	for spec in specs:
		var player_id := int(spec.get("player_id", 0))
		if _prepare_player_spawn(player_id, spec, errors) == false:
			continue
	_spawn_map_resources()
	_apply_civilization_passives()
	refresh_visibility()
	world.match_phase = "RUNNING"
	world.record_event("MATCH_STARTED", {
		"map_id": map_id,
		"rng_seed": rng_seed,
		"match_time_limit_ticks": world.match_time_limit_ticks,
	})
	replay_recorder.start({
		"simulation_version": WarfireWorldState.SIMULATION_VERSION,
		"tick_rate": WarfireWorldState.TICK_RATE,
		"map_id": map_id,
		"catalog_hash": registry.catalog_hash,
		"content_version": str(registry.manifest.get("content_version", "")),
		"rng_seed": rng_seed,
		"match_time_limit_ticks": world.match_time_limit_ticks,
		"players": specs,
	}, world)
	return errors


func _create_player(spec: Dictionary, errors: Array[String]) -> bool:
	var player_id := int(spec.get("player_id", 0))
	var civilization_id := str(spec.get("civilization_id", "civ.warfire"))
	var civilization: Dictionary = registry.civilizations.get(civilization_id, {})
	if civilization.is_empty():
		errors.append("player %d has unknown civilization %s" % [player_id, civilization_id])
		return false
	var starting_id := str(civilization.get("starting_profile_id", ""))
	var starting: Dictionary = registry.starting_profiles.get(starting_id, {})
	if starting.is_empty():
		errors.append("civilization %s has missing starting profile %s" % [civilization_id, starting_id])
		return false
	var player := WarfirePlayerState.new()
	player.player_id = player_id
	player.team_id = int(spec.get("team_id", 1))
	player.civilization_id = civilization_id
	player.age_id = str(starting.get("initial_age_id", "age.1"))
	player.resources = starting.get("initial_resources", {}).duplicate(true)
	player.population_cap = int(starting.get("initial_population_cap", 0))
	world.add_player(player)
	return true


func _prepare_player_spawn(player_id: int, spec: Dictionary, errors: Array[String]) -> bool:
	var player := world.get_player(player_id)
	var civilization: Dictionary = registry.civilizations.get(player.civilization_id, {})
	var starting: Dictionary = registry.starting_profiles.get(str(civilization.get("starting_profile_id", "")), {})
	var spawn := _find_spawn(str(spec.get("spawn_id", "")), player.team_id, int(spec.get("team_slot", 1)))
	if spawn.is_empty():
		errors.append("player %d has no valid spawn" % player_id)
		return false
	var spawn_cell := _cell_from_value(spawn.get("cell", []))
	var base_definition_id := str(starting.get("main_base_building_id", ""))
	var base := spawn_building(player_id, base_definition_id, spawn_cell, true)
	if base == 0:
		errors.append("player %d failed to spawn main base" % player_id)
		return false
	var base_definition: Dictionary = registry.buildings.get(base_definition_id, {})
	var base_footprint_value: Array = base_definition.get("footprint_cells", [1, 1])
	var base_center := spawn_cell + Vector2i((int(base_footprint_value[0]) - 1) / 2, (int(base_footprint_value[1]) - 1) / 2)
	var worker_count := int(starting.get("initial_worker_count", 0))
	for index in range(worker_count):
		var worker_cell := _find_free_cell_around(base_center, 2 + int(index / 4), player_id)
		if worker_cell == INVALID_CELL or spawn_unit(player_id, "unit.core.villager", worker_cell) == 0:
			errors.append("player %d failed to spawn initial worker %d" % [player_id, index])
			return false
	for unit_id in starting.get("initial_unit_ids", []):
		var unit_cell := _find_free_cell_around(base_center, 5, player_id)
		if unit_cell == INVALID_CELL:
			errors.append("player %d has no free cell for initial unit %s" % [player_id, unit_id])
			return false
		spawn_unit(player_id, str(unit_id), unit_cell)
	for building_id in starting.get("initial_building_ids", []):
		var building_cell := _find_free_building_anchor(spawn_cell, str(building_id), 5, player_id)
		if building_cell == INVALID_CELL:
			errors.append("player %d has no free cell for initial building %s" % [player_id, building_id])
			return false
		spawn_building(player_id, str(building_id), building_cell, true)
	return true


func _find_spawn(spawn_id: String, team_id: int, team_slot: int) -> Dictionary:
	var spawns: Array = map_state.definition.get("player_spawns", [])
	for spawn in spawns:
		if not spawn_id.is_empty() and spawn.get("spawn_id", "") == spawn_id:
			return spawn
	for spawn in spawns:
		if int(spawn.get("team_slot", 0)) == team_slot and _team_id_string(team_id) == str(spawn.get("team_id", "")):
			return spawn
	return {}


func _team_id_string(team_id: int) -> String:
	return "team.one" if team_id == 1 else "team.two" if team_id == 2 else "team.%d" % team_id


func spawn_unit(player_id: int, unit_id: String, cell: Vector2i) -> int:
	var definition: Dictionary = registry.units.get(unit_id, {})
	var player := world.get_player(player_id)
	if definition.is_empty() or player == null or not map_state.is_inside(cell):
		return 0
	var entity := WarfireEntityState.new()
	entity.definition_id = unit_id
	entity.kind = WarfireEntityState.Kind.UNIT
	entity.owner_id = player_id
	entity.team_id = player.team_id
	entity.cell = cell
	entity.pos_q = cell * Q_PER_CELL
	entity.max_hp = int(definition.get("hp", 1))
	entity.hp = entity.max_hp
	entity.tags = _string_array(definition.get("tags", []))
	return world.spawn_entity(entity)


func spawn_building(player_id: int, building_id: String, anchor: Vector2i, complete: bool = true) -> int:
	var definition: Dictionary = registry.buildings.get(building_id, {})
	var player := world.get_player(player_id)
	if definition.is_empty() or player == null or not map_state.is_inside(anchor):
		return 0
	var entity := WarfireEntityState.new()
	entity.definition_id = building_id
	entity.kind = WarfireEntityState.Kind.BUILDING
	entity.owner_id = player_id
	entity.team_id = player.team_id
	entity.cell = anchor
	entity.pos_q = anchor * Q_PER_CELL
	entity.max_hp = int(definition.get("hp", 1))
	entity.hp = entity.max_hp if complete else 1
	entity.complete = complete
	entity.construction_time_ticks = int(definition.get("construction_time_ticks", 1))
	entity.construction_progress_ticks = entity.construction_time_ticks if complete else 0
	entity.tags = _string_array(definition.get("tags", []))
	return world.spawn_entity(entity)


func _spawn_map_resources() -> void:
	var nodes: Array = map_state.definition.get("resource_nodes", [])
	nodes.sort_custom(func(a: Dictionary, b: Dictionary) -> bool:
		return str(a.get("resource_node_id", "")) < str(b.get("resource_node_id", ""))
	)
	for node in nodes:
		var resource_id := str(node.get("resource_type_id", ""))
		var resource_definition: Dictionary = registry.resources.get(resource_id, {})
		if resource_definition.is_empty():
			continue
		var entity := WarfireEntityState.new()
		entity.definition_id = resource_id
		entity.interaction_profile_id = str(node.get("gather_profile_id", ""))
		entity.kind = WarfireEntityState.Kind.RESOURCE
		entity.cell = _cell_from_value(node.get("cell", []))
		entity.pos_q = entity.cell * Q_PER_CELL
		entity.max_hp = 1
		entity.hp = 1
		entity.resource_amount = int(node.get("initial_amount", 0))
		entity.tags = _string_array(resource_definition.get("tags", []))
		world.spawn_entity(entity)


func _apply_civilization_passives() -> void:
	for player_id in world.player_ids_sorted():
		var player := world.get_player(player_id)
		var civilization: Dictionary = registry.civilizations.get(player.civilization_id, {})
		for ability_id in civilization.get("passive_ability_ids", []):
			var ability: Dictionary = registry.abilities.get(str(ability_id), {})
			if ability.is_empty() or ability.get("trigger", "") != "PASSIVE_ACTIVATED":
				continue
			var selector: Dictionary = ability.get("target_selector", {})
			var target_tags := _string_array(selector.get("required_tags", []))
			var effects: Array = ability.get("effects", [])
			for index in range(effects.size()):
				var instance := _make_effect_instance(str(ability_id), index, effects[index], target_tags)
				if not instance.is_empty():
					player.effect_instances.append(instance)


func _make_effect_instance(source_id: String, effect_index: int, effect: Dictionary, target_tags: Array[String]) -> Dictionary:
	var operation := str(effect.get("operation", ""))
	if operation != "ATTRIBUTE_ADD" and operation != "ATTRIBUTE_MULTIPLY":
		return {}
	var value := float(effect.get("value", 0.0))
	return {
		"source_id": source_id,
		"effect_index": effect_index,
		"operation": operation,
		"attribute": str(effect.get("attribute", "")),
		"value_bp": int(round(value * 1000.0)),
		"value_int": int(effect.get("value", 0)),
		"target_tags": target_tags.duplicate(),
		"stacking_policy": str(effect.get("stacking_policy", "UNIQUE_SOURCE")),
	}


func submit_command(player_id: int, command_type: String, payload: Dictionary = {}) -> Dictionary:
	if world == null or world.match_phase != "RUNNING":
		return {"accepted": false, "reason": "MATCH_NOT_RUNNING"}
	if world.get_player(player_id) == null:
		return {"accepted": false, "reason": "PLAYER_NOT_FOUND"}
	var validation := _validate_submission(player_id, command_type, payload)
	if not validation.is_empty():
		world.record_event("COMMAND_REJECTED", {"player_id": player_id, "command_type": command_type, "reason": validation})
		return {"accepted": false, "reason": validation}
	var command := {
		"sequence": _next_command_sequence,
		"player_id": player_id,
		"type": command_type,
		"payload": payload.duplicate(true),
	}
	_next_command_sequence += 1
	_pending_commands.append(command)
	return {"accepted": true, "sequence": command["sequence"]}


func _is_target_visible(player_id: int, entity_id: int) -> bool:
	var observation = get_player_observation(player_id)
	return observation == null or observation.is_entity_visible(entity_id)


func _is_cell_visible(player_id: int, cell: Vector2i) -> bool:
	var observation = get_player_observation(player_id)
	return observation == null or observation.is_cell_visible(cell)


func _validate_submission(player_id: int, command_type: String, payload: Dictionary) -> String:
	match command_type:
		"MOVE", "ATTACK_MOVE", "STOP":
			if _collect_owned_units(player_id, payload.get("unit_ids", [])).is_empty():
				return "NO_OWNED_UNITS"
			if command_type != "STOP" and not _valid_cell_value(payload.get("target_cell", [])):
				return "INVALID_TARGET_CELL"
		"ATTACK", "GATHER", "REPAIR":
			if _collect_owned_units(player_id, payload.get("unit_ids", [])).is_empty():
				return "NO_OWNED_UNITS"
			var target := world.get_entity(int(payload.get("target_entity_id", 0)))
			if target == null:
				return "TARGET_NOT_VISIBLE" if command_type != "REPAIR" else "TARGET_NOT_FOUND"
			if command_type != "REPAIR" and not _is_target_visible(player_id, target.entity_id):
				return "TARGET_NOT_VISIBLE"
			if command_type == "ATTACK" and target.team_id == world.get_player(player_id).team_id:
				return "TARGET_NOT_ENEMY"
			if command_type == "GATHER":
				if target.kind != WarfireEntityState.Kind.RESOURCE:
					return "TARGET_NOT_RESOURCE"
				if not _owned_has_tag(player_id, payload.get("unit_ids", []), "tag.worker"):
					return "WORKER_REQUIRED"
			if command_type == "REPAIR":
				if target.kind != WarfireEntityState.Kind.BUILDING or target.owner_id != player_id:
					return "TARGET_NOT_OWNED_BUILDING"
				if not _owned_has_tag(player_id, payload.get("unit_ids", []), "tag.worker"):
					return "WORKER_REQUIRED"
		"BUILD":
			if _collect_owned_units(player_id, payload.get("unit_ids", [])).is_empty():
				return "NO_OWNED_UNITS"
			if not _owned_has_tag(player_id, payload.get("unit_ids", []), "tag.worker"):
				return "WORKER_REQUIRED"
			if not registry.buildings.has(str(payload.get("building_definition_id", ""))):
				return "UNKNOWN_BUILDING"
			if not _valid_cell_value(payload.get("target_cell", [])):
				return "INVALID_TARGET_CELL"
			if not _is_cell_visible(player_id, _cell_from_value(payload.get("target_cell", []))):
				return "TARGET_NOT_VISIBLE"
		"SET_RALLY_POINT", "TRAIN_UNIT", "CANCEL_PRODUCTION", "RESEARCH_TECH":
			var building := world.get_entity(int(payload.get("building_id", 0)))
			if building == null or building.kind != WarfireEntityState.Kind.BUILDING or building.owner_id != player_id:
				return "INVALID_BUILDING"
			if command_type == "SET_RALLY_POINT" and not _valid_cell_value(payload.get("target_cell", [])):
				return "INVALID_TARGET_CELL"
			if command_type == "TRAIN_UNIT" and not registry.units.has(str(payload.get("unit_id", ""))):
				return "UNKNOWN_UNIT"
			if command_type == "CANCEL_PRODUCTION":
				var queue_index := int(payload.get("queue_index", 0))
				if queue_index < 0 or queue_index >= building.production_queue.size():
					return "PRODUCTION_QUEUE_INDEX_INVALID"
			if command_type == "RESEARCH_TECH":
				var research_id := str(payload.get("technology_id", ""))
				if not registry.technologies.has(research_id) and not registry.ages.has(research_id):
					return "UNKNOWN_RESEARCH"
		_:
			return "UNKNOWN_COMMAND"
	return ""


func step(ticks: int = 1) -> void:
	for _index in range(ticks):
		if world == null or world.match_phase == "ENDED":
			break
		world.tick += 1
		_pending_checkpoints.clear()
		path_service.begin_tick(world.tick)
		_update_pending_move_paths()
		_apply_pending_commands()
		_update_movement()
		_update_gathers()
		_update_repairs()
		_update_construction()
		_update_production()
		_update_research()
		_update_combat()
		_update_victory()
		_update_time_limit_victory()
		path_service.end_tick()
		refresh_visibility()
		_flush_replay_checkpoints()


func refresh_visibility() -> void:
	if world == null or map_state == null or registry == null:
		return
	if visibility_service == null:
		visibility_service = VisibilityService.new()
		visibility_service.configure(registry, map_state)
	visibility_service.update(world)


func get_team_observation(team_id: int):
	if visibility_service == null:
		refresh_visibility()
	return visibility_service.get_observation(team_id)


func get_player_observation(player_id: int):
	if world == null:
		return null
	var player := world.get_player(player_id)
	if player == null:
		return null
	return get_team_observation(player.team_id)


func get_enemy_spawn_cell(player_id: int) -> Vector2i:
	if world == null or map_state == null:
		return INVALID_CELL
	var player := world.get_player(player_id)
	if player == null:
		return INVALID_CELL
	var enemy_team_id := 0
	for other_id in world.player_ids_sorted():
		var other := world.get_player(other_id)
		if other != null and other.team_id != player.team_id:
			enemy_team_id = other.team_id
			break
	if enemy_team_id == 0:
		return INVALID_CELL
	var team_string := "team.one" if enemy_team_id == 1 else "team.two" if enemy_team_id == 2 else "team.%d" % enemy_team_id
	for spawn in map_state.definition.get("player_spawns", []):
		if str(spawn.get("team_id", "")) == team_string:
			return _cell_from_value(spawn.get("cell", []))
	return INVALID_CELL


func _update_pending_move_paths() -> void:
	for entity_id in world.entity_ids_sorted(WarfireEntityState.Kind.UNIT):
		var entity := world.get_entity(entity_id)
		if entity == null or not entity.path.is_empty():
			continue
		var order_type := str(entity.order.get("type", ""))
		if order_type != "MOVE" and order_type != "ATTACK_MOVE":
			continue
		var target := _movement_goal_cell(entity, entity.cell)
		if target == entity.cell:
			if order_type == "MOVE":
				entity.order.clear()
			continue
		if world.tick < int(_movement_next_repath_tick.get(entity.entity_id, 0)):
			continue
		var path := path_service.find_path(world, entity.cell, target)
		if path_service.last_query_status == WarfirePathService.STATUS_DEFERRED:
			continue
		if path.is_empty():
			_movement_next_repath_tick[entity.entity_id] = world.tick + _movement_int_value(entity, "repath_cooldown_ticks", 10)
			continue
		entity.path = path
		entity.path_index = 0
		entity.move_progress_q = 0


func _apply_pending_commands() -> void:
	var commands := _pending_commands.duplicate(true)
	_pending_commands.clear()
	commands.sort_custom(func(a: Dictionary, b: Dictionary) -> bool: return int(a["sequence"]) < int(b["sequence"]))
	for command in commands:
		world.command_log.append(command.duplicate(true))
		replay_recorder.record_command({"tick": world.tick, "command": command.duplicate(true)})
		var event_start := world.event_log.size()
		_apply_command(command)
		for event_index in range(event_start, world.event_log.size()):
			var event: Dictionary = world.event_log[event_index]
			if str(event.get("type", "")) == "COMMAND_REJECTED":
				event["sequence"] = int(command.get("sequence", 0))


func _apply_command(command: Dictionary) -> void:
	var player_id := int(command.get("player_id", 0))
	var payload: Dictionary = command.get("payload", {})
	var command_type := str(command.get("type", ""))
	if command_type in ["ATTACK", "GATHER"] and not _is_target_visible(player_id, int(payload.get("target_entity_id", 0))):
		world.record_event("COMMAND_REJECTED", {
			"player_id": player_id,
			"command_type": command_type,
			"reason": "TARGET_NOT_VISIBLE",
		})
		return
	if command_type == "BUILD" and not _is_cell_visible(player_id, _cell_from_value(payload.get("target_cell", []))):
		world.record_event("COMMAND_REJECTED", {
			"player_id": player_id,
			"command_type": command_type,
			"reason": "TARGET_NOT_VISIBLE",
		})
		return
	match command_type:
		"MOVE":
			_apply_move(player_id, payload, "MOVE")
		"ATTACK_MOVE":
			_apply_move(player_id, payload, "ATTACK_MOVE")
		"ATTACK":
			_apply_attack(player_id, payload)
		"STOP":
			_apply_stop(player_id, payload)
		"GATHER":
			_apply_gather(player_id, payload)
		"BUILD":
			_apply_build(player_id, payload)
		"REPAIR":
			_apply_repair(player_id, payload)
		"SET_RALLY_POINT":
			_apply_rally(player_id, payload)
		"TRAIN_UNIT":
			_apply_train_unit(player_id, payload)
		"CANCEL_PRODUCTION":
			_apply_cancel_production(player_id, payload)
		"RESEARCH_TECH":
			_apply_research(player_id, payload)


func _apply_move(player_id: int, payload: Dictionary, order_type: String) -> void:
	var target_cell := _cell_from_value(payload.get("target_cell", []))
	var units := _collect_owned_units(player_id, payload.get("unit_ids", []))
	if units.is_empty():
		return
	if not map_state.is_inside(target_cell):
		world.record_event("COMMAND_REJECTED", {
			"player_id": player_id,
			"command_type": order_type,
			"reason": "INVALID_TARGET_CELL",
		})
		return
	var formation := FormationPlanner.assign_targets(world, registry, map_state, units, target_cell)
	var targets: Dictionary = formation.get("targets", {})
	for entity in units:
		var assigned_target: Vector2i = targets.get(entity.entity_id, target_cell)
		entity.order = {"type": order_type, "target_cell": [assigned_target.x, assigned_target.y]}
		entity.target_entity_id = 0
		entity.path = path_service.find_path(world, entity.cell, assigned_target)
		entity.path_index = 0
		entity.move_progress_q = 0
		if entity.path.is_empty() and entity.cell != assigned_target and path_service.last_query_status == WarfirePathService.STATUS_UNREACHABLE:
			world.record_event("COMMAND_REJECTED", {"player_id": player_id, "command_type": order_type, "reason": "PATH_UNREACHABLE", "unit_id": entity.entity_id})
	if units.size() > 1:
		world.record_event("FORMATION_ASSIGNED", {
			"player_id": player_id,
			"command_type": order_type,
			"formation_profile_id": formation.get("formation_profile_id", ""),
			"layout": formation.get("layout", ""),
			"requested_target": [target_cell.x, target_cell.y],
		})


func _apply_attack(player_id: int, payload: Dictionary) -> void:
	var target := world.get_entity(int(payload.get("target_entity_id", 0)))
	if target == null:
		return
	for entity in _collect_owned_units(player_id, payload.get("unit_ids", [])):
		entity.order = {"type": "ATTACK", "target_entity_id": target.entity_id}
		entity.target_entity_id = target.entity_id
		entity.path.clear()
		entity.path_index = 0
		entity.move_progress_q = 0
		_ensure_attack_path(entity, target)


func _apply_stop(player_id: int, payload: Dictionary) -> void:
	for entity in _collect_owned_units(player_id, payload.get("unit_ids", [])):
		entity.order.clear()
		entity.target_entity_id = 0
		entity.path.clear()
		entity.path_index = 0
		entity.move_progress_q = 0


func _apply_gather(player_id: int, payload: Dictionary) -> void:
	var target := world.get_entity(int(payload.get("target_entity_id", 0)))
	for entity in _collect_owned_units(player_id, payload.get("unit_ids", [])):
		if not entity.has_tag("tag.worker") or target == null:
			continue
		entity.order = {"type": "GATHER", "resource_entity_id": target.entity_id, "phase": "to_resource"}
		entity.target_entity_id = target.entity_id
		entity.path = path_service.find_path_to_adjacent(world, entity.cell, target.cell)
		entity.path_index = 0
		entity.move_progress_q = 0


func _apply_build(player_id: int, payload: Dictionary) -> void:
	var worker := _first_owned_unit_with_tag(player_id, payload.get("unit_ids", []), "tag.worker")
	var building_id := str(payload.get("building_definition_id", ""))
	var definition: Dictionary = registry.buildings.get(building_id, {})
	var anchor := _cell_from_value(payload.get("target_cell", []))
	if worker == null:
		world.record_event("COMMAND_REJECTED", {"player_id": player_id, "command_type": "BUILD", "reason": "WORKER_REQUIRED"})
		return
	if definition.is_empty():
		world.record_event("COMMAND_REJECTED", {"player_id": player_id, "command_type": "BUILD", "reason": "UNKNOWN_BUILDING"})
		return
	if not _is_building_unlocked(player_id, building_id):
		world.record_event("COMMAND_REJECTED", {"player_id": player_id, "command_type": "BUILD", "reason": "BUILDING_LOCKED"})
		return
	if "tag.main_base" in definition.get("tags", []):
		world.record_event("COMMAND_REJECTED", {"player_id": player_id, "command_type": "BUILD", "reason": "BUILDING_NOT_BUILDABLE"})
		return
	if not _can_afford(player_id, definition.get("cost", {})):
		world.record_event("COMMAND_REJECTED", {"player_id": player_id, "command_type": "BUILD", "reason": "INSUFFICIENT_RESOURCES"})
		return
	var placement_error := _building_placement_error(building_id, anchor, player_id)
	if not placement_error.is_empty():
		world.record_event("COMMAND_REJECTED", {"player_id": player_id, "command_type": "BUILD", "reason": placement_error})
		return
	_spend_resources(player_id, definition.get("cost", {}))
	var building_entity_id := spawn_building(player_id, building_id, anchor, false)
	var building := world.get_entity(building_entity_id)
	worker.order = {"type": "BUILD", "target_entity_id": building_entity_id}
	worker.target_entity_id = building_entity_id
	worker.path = _path_to_building(worker.cell, building, worker)
	worker.path_index = 0
	worker.move_progress_q = 0
	world.record_event("BUILDING_STARTED", {"player_id": player_id, "entity_id": building_entity_id, "definition_id": building_id})


func _apply_repair(player_id: int, payload: Dictionary) -> void:
	var target := world.get_entity(int(payload.get("target_entity_id", 0)))
	for entity in _collect_owned_units(player_id, payload.get("unit_ids", [])):
		if not entity.has_tag("tag.worker") or target == null or target.kind != WarfireEntityState.Kind.BUILDING:
			continue
		entity.order = {"type": "REPAIR", "target_entity_id": target.entity_id}
		entity.target_entity_id = target.entity_id
		entity.path = _path_to_building(entity.cell, target, entity)
		entity.path_index = 0
		entity.move_progress_q = 0


func _apply_rally(player_id: int, payload: Dictionary) -> void:
	var building := world.get_entity(int(payload.get("building_id", 0)))
	if building == null or building.owner_id != player_id:
		world.record_event("COMMAND_REJECTED", {"player_id": player_id, "command_type": "SET_RALLY_POINT", "reason": "INVALID_BUILDING"})
		return
	var definition: Dictionary = registry.buildings.get(building.definition_id, {})
	if definition.is_empty():
		world.record_event("COMMAND_REJECTED", {"player_id": player_id, "command_type": "SET_RALLY_POINT", "reason": "UNKNOWN_BUILDING"})
		return
	if not building.complete:
		world.record_event("COMMAND_REJECTED", {"player_id": player_id, "command_type": "SET_RALLY_POINT", "reason": "BUILDING_NOT_COMPLETE"})
		return
	if not bool(definition.get("rally_point_allowed", false)):
		world.record_event("COMMAND_REJECTED", {"player_id": player_id, "command_type": "SET_RALLY_POINT", "reason": "RALLY_NOT_SUPPORTED"})
		return
	var rally_cell := _cell_from_value(payload.get("target_cell", []))
	if not map_state.is_inside(rally_cell):
		world.record_event("COMMAND_REJECTED", {
			"player_id": player_id,
			"command_type": "SET_RALLY_POINT",
			"reason": "INVALID_TARGET_CELL",
		})
		return
	building.rally_cell = rally_cell


func _apply_train_unit(player_id: int, payload: Dictionary) -> void:
	var building := world.get_entity(int(payload.get("building_id", 0)))
	var unit_id := str(payload.get("unit_id", ""))
	if building == null or not building.complete:
		return
	var definition: Dictionary = registry.buildings.get(building.definition_id, {})
	var production_profile_id := str(definition.get("production_profile_id", ""))
	if production_profile_id.is_empty():
		return
	var profile: Dictionary = registry.production_profiles.get(production_profile_id, {})
	var entry := registry.get_training_entry(production_profile_id, unit_id)
	if entry.is_empty():
		world.record_event("COMMAND_REJECTED", {"player_id": player_id, "command_type": "TRAIN_UNIT", "reason": "UNIT_NOT_TRAINABLE"})
		return
	if not _is_unit_unlocked(player_id, unit_id):
		world.record_event("COMMAND_REJECTED", {"player_id": player_id, "command_type": "TRAIN_UNIT", "reason": "UNIT_LOCKED"})
		return
	if building.production_queue.size() >= int(profile.get("queue_size", 0)):
		world.record_event("COMMAND_REJECTED", {"player_id": player_id, "command_type": "TRAIN_UNIT", "reason": "QUEUE_FULL"})
		return
	var unit_definition: Dictionary = registry.units.get(unit_id, {})
	if not _can_afford(player_id, unit_definition.get("cost", {})):
		world.record_event("COMMAND_REJECTED", {"player_id": player_id, "command_type": "TRAIN_UNIT", "reason": "INSUFFICIENT_RESOURCES"})
		return
	if get_population_used(player_id) + get_reserved_population(player_id) + int(entry.get("population_cost", 0)) > world.get_player(player_id).population_cap:
		world.record_event("COMMAND_REJECTED", {"player_id": player_id, "command_type": "TRAIN_UNIT", "reason": "POPULATION_CAP"})
		return
	_spend_resources(player_id, unit_definition.get("cost", {}))
	building.production_queue.append({
		"unit_id": unit_id,
		"remaining_ticks": int(entry.get("training_time_ticks", 1)),
		"population_cost": int(entry.get("population_cost", 0)),
	})
	world.record_event("UNIT_QUEUED", {"player_id": player_id, "building_id": building.entity_id, "unit_id": unit_id})


func _apply_cancel_production(player_id: int, payload: Dictionary) -> void:
	var building := world.get_entity(int(payload.get("building_id", 0)))
	var queue_index := int(payload.get("queue_index", 0))
	if building == null or building.owner_id != player_id or queue_index < 0 or queue_index >= building.production_queue.size():
		return
	var item: Dictionary = building.production_queue[queue_index]
	var unit_id := str(item.get("unit_id", ""))
	var unit_definition: Dictionary = registry.units.get(unit_id, {})
	if not unit_definition.is_empty():
		_refund_resources(player_id, unit_definition.get("cost", {}))
	building.production_queue.remove_at(queue_index)
	world.record_event("PRODUCTION_CANCELLED", {
		"player_id": player_id,
		"building_id": building.entity_id,
		"unit_id": unit_id,
		"queue_index": queue_index,
	})


func _apply_research(player_id: int, payload: Dictionary) -> void:
	var building := world.get_entity(int(payload.get("building_id", 0)))
	var player := world.get_player(player_id)
	var research_id := str(payload.get("technology_id", ""))
	if building == null or player == null:
		world.record_event("COMMAND_REJECTED", {"player_id": player_id, "command_type": "RESEARCH_TECH", "reason": "INVALID_BUILDING"})
		return
	if not building.complete:
		world.record_event("COMMAND_REJECTED", {"player_id": player_id, "command_type": "RESEARCH_TECH", "reason": "BUILDING_NOT_COMPLETE"})
		return
	if not player.research.is_empty():
		world.record_event("COMMAND_REJECTED", {"player_id": player_id, "command_type": "RESEARCH_TECH", "reason": "RESEARCH_IN_PROGRESS"})
		return
	if registry.ages.has(research_id):
		var age: Dictionary = registry.ages[research_id]
		var next := registry.get_next_age_for_civilization(player.civilization_id, player.age_id)
		if next.is_empty() or str(next.get("id", "")) != research_id:
			world.record_event("COMMAND_REJECTED", {"player_id": player_id, "command_type": "RESEARCH_TECH", "reason": "AGE_ORDER_INVALID"})
			return
		if not building.has_tag("tag.age_research"):
			world.record_event("COMMAND_REJECTED", {"player_id": player_id, "command_type": "RESEARCH_TECH", "reason": "RESEARCH_WRONG_BUILDING"})
			return
		for required_technology_id in registry.get_required_technology_ids_for_civilization_age(player.civilization_id, research_id):
			if not player.completed_technology_ids.has(required_technology_id):
				world.record_event("COMMAND_REJECTED", {"player_id": player_id, "command_type": "RESEARCH_TECH", "reason": "RESEARCH_PREREQUISITE_MISSING"})
				return
		for required_building_id in registry.get_required_building_ids_for_civilization_age(player.civilization_id, research_id):
			if not _player_has_complete_building(player_id, required_building_id):
				world.record_event("COMMAND_REJECTED", {"player_id": player_id, "command_type": "RESEARCH_TECH", "reason": "RESEARCH_PREREQUISITE_MISSING"})
				return
		if not _can_afford(player_id, age.get("upgrade_cost", {})):
			world.record_event("COMMAND_REJECTED", {"player_id": player_id, "command_type": "RESEARCH_TECH", "reason": "INSUFFICIENT_RESOURCES"})
			return
		_spend_resources(player_id, age.get("upgrade_cost", {}))
		player.research = {
			"kind": "age",
			"id": research_id,
			"building_id": building.entity_id,
			"remaining_ticks": int(age.get("upgrade_time_ticks", 1)),
		}
		world.record_event("RESEARCH_STARTED", {"player_id": player_id, "research_id": research_id})
		return
	var tech: Dictionary = registry.technologies.get(research_id, {})
	if tech.is_empty():
		world.record_event("COMMAND_REJECTED", {"player_id": player_id, "command_type": "RESEARCH_TECH", "reason": "UNKNOWN_RESEARCH"})
		return
	if player.completed_technology_ids.has(research_id):
		world.record_event("COMMAND_REJECTED", {"player_id": player_id, "command_type": "RESEARCH_TECH", "reason": "RESEARCH_ALREADY_COMPLETED"})
		return
	if str(tech.get("age_id", "")) != player.age_id:
		world.record_event("COMMAND_REJECTED", {"player_id": player_id, "command_type": "RESEARCH_TECH", "reason": "RESEARCH_WRONG_AGE"})
		return
	if not building.has_tag("tag.technology_research"):
		world.record_event("COMMAND_REJECTED", {"player_id": player_id, "command_type": "RESEARCH_TECH", "reason": "RESEARCH_WRONG_BUILDING"})
		return
	if not registry.is_technology_in_civilization_tree(player.civilization_id, research_id):
		world.record_event("COMMAND_REJECTED", {"player_id": player_id, "command_type": "RESEARCH_TECH", "reason": "RESEARCH_NOT_IN_TREE"})
		return
	for prerequisite in tech.get("prerequisite_ids", []):
		if not player.completed_technology_ids.has(str(prerequisite)):
			world.record_event("COMMAND_REJECTED", {"player_id": player_id, "command_type": "RESEARCH_TECH", "reason": "RESEARCH_PREREQUISITE_MISSING"})
			return
	if not _can_afford(player_id, tech.get("cost", {})):
		world.record_event("COMMAND_REJECTED", {"player_id": player_id, "command_type": "RESEARCH_TECH", "reason": "INSUFFICIENT_RESOURCES"})
		return
	_spend_resources(player_id, tech.get("cost", {}))
	player.research = {
		"kind": "technology",
		"id": research_id,
		"building_id": building.entity_id,
		"remaining_ticks": int(tech.get("research_time_ticks", 1)),
	}
	world.record_event("RESEARCH_STARTED", {"player_id": player_id, "research_id": research_id})


func _update_movement() -> void:
	var occupancy := _unit_occupancy_counts()
	for entity_id in world.entity_ids_sorted(WarfireEntityState.Kind.UNIT):
		var entity := world.get_entity(entity_id)
		if entity == null:
			continue
		if entity.path.is_empty() or entity.path_index >= entity.path.size():
			entity.move_progress_q = 0
			entity.pos_q = entity.cell * Q_PER_CELL
			_movement_stuck_ticks.erase(entity.entity_id)
			_movement_last_detour_cell.erase(entity.entity_id)
			continue
		entity.move_progress_q += _effective_move_speed_q(entity)
		if entity.move_progress_q < Q_PER_CELL:
			var partial_next: Vector2i = entity.path[entity.path_index]
			var partial_direction := partial_next - entity.cell
			entity.pos_q = entity.cell * Q_PER_CELL + partial_direction * mini(entity.move_progress_q, Q_PER_CELL - 1)
			continue
		var next_cell: Vector2i = entity.path[entity.path_index]
		var current_count := int(occupancy.get(entity.cell, 1))
		occupancy[entity.cell] = maxi(0, current_count - 1)
		var destination_count := int(occupancy.get(next_cell, 0))
		var capacity := _movement_cell_capacity(entity)
		if not map_state.is_static_walkable(next_cell) or destination_count >= capacity:
			occupancy[entity.cell] = current_count
			var stuck_ticks := int(_movement_stuck_ticks.get(entity.entity_id, 0)) + 1
			_movement_stuck_ticks[entity.entity_id] = stuck_ticks
			if _try_local_avoidance(entity, next_cell, occupancy):
				_movement_stuck_ticks[entity.entity_id] = 0
				entity.move_progress_q = Q_PER_CELL - 1
				entity.pos_q = entity.cell * Q_PER_CELL
				continue
			if stuck_ticks >= _movement_int_value(entity, "stuck_threshold_ticks", 20) \
				and world.tick >= int(_movement_next_repath_tick.get(entity.entity_id, 0)):
				_repath_blocked_unit(entity)
				_movement_stuck_ticks[entity.entity_id] = 0
				_movement_next_repath_tick[entity.entity_id] = world.tick + _movement_int_value(entity, "repath_cooldown_ticks", 10)
			entity.move_progress_q = Q_PER_CELL - 1
			entity.pos_q = entity.cell * Q_PER_CELL
			continue
		occupancy[next_cell] = destination_count + 1
		entity.cell = next_cell
		entity.path_index += 1
		entity.move_progress_q -= Q_PER_CELL
		if entity.path_index >= entity.path.size():
			entity.path.clear()
			entity.path_index = 0
			entity.move_progress_q = 0
			entity.pos_q = entity.cell * Q_PER_CELL
			if entity.order.get("type", "") == "MOVE":
				entity.order.clear()
		else:
			var next_after: Vector2i = entity.path[entity.path_index]
			var direction := next_after - entity.cell
			entity.pos_q = entity.cell * Q_PER_CELL + direction * mini(entity.move_progress_q, Q_PER_CELL - 1)


func _update_gathers() -> void:
	for entity_id in world.entity_ids_sorted(WarfireEntityState.Kind.UNIT):
		var worker := world.get_entity(entity_id)
		if worker.order.get("type", "") != "GATHER":
			continue
		var resource := world.get_entity(int(worker.order.get("resource_entity_id", 0)))
		if resource == null or (resource.resource_amount <= 0 and worker.order.get("phase", "") == "to_resource"):
			worker.order.clear()
			worker.target_entity_id = 0
			worker.path.clear()
			continue
		var gather_profile: Dictionary = registry.gather_profiles.get(resource.interaction_profile_id, registry.gather_profiles.get("gather.core.basic", {}))
		if gather_profile.is_empty():
			gather_profile = registry.gather_profiles.get("gather.core.basic", {})
		var range_cells := int(gather_profile.get("interaction_range_cells", 1))
		if worker.order.get("phase", "") == "to_resource":
			if _distance_cells(worker.cell, resource.cell) <= range_cells:
				worker.order["phase"] = "gather"
				worker.path.clear()
				worker.path_index = 0
				worker.move_progress_q = 0
			elif worker.path.is_empty():
				worker.path = path_service.find_path_to_adjacent(world, worker.cell, resource.cell)
				worker.path_index = 0
			continue
		if worker.order.get("phase", "") == "gather":
			var capacity := int(gather_profile.get("carry_capacity", 1))
			var rate := _effective_gather_rate(worker, gather_profile)
			var resource_was_available := resource.resource_amount > 0
			var amount := mini(rate, mini(capacity - worker.gather_carry, resource.resource_amount))
			if amount > 0:
				worker.gather_carry += amount
				resource.resource_amount -= amount
				worker.gather_resource_id = resource.definition_id
			if resource_was_available and resource.resource_amount <= 0:
				world.mark_navigation_dirty()
			if worker.gather_carry >= capacity or resource.resource_amount <= 0:
				worker.order["phase"] = "to_dropoff"
				var dropoff := _find_nearest_dropoff(worker.cell, worker.owner_id)
				if dropoff == null:
					worker.order.clear()
					continue
				worker.order["dropoff_entity_id"] = dropoff.entity_id
				worker.path = _path_to_building(worker.cell, dropoff, worker)
				worker.path_index = 0
			continue
		if worker.order.get("phase", "") == "to_dropoff":
			var dropoff := world.get_entity(int(worker.order.get("dropoff_entity_id", 0)))
			if dropoff == null:
				worker.order.clear()
				continue
			if _is_adjacent_to_building(worker.cell, dropoff, range_cells):
				var player := world.get_player(worker.owner_id)
				if player != null and worker.gather_carry > 0:
					player.resources[worker.gather_resource_id] = int(player.resources.get(worker.gather_resource_id, 0)) + worker.gather_carry
					world.record_event("RESOURCE_DEPOSITED", {"player_id": worker.owner_id, "resource_id": worker.gather_resource_id, "amount": worker.gather_carry})
					worker.gather_carry = 0
				if resource.resource_amount > 0:
					worker.order["phase"] = "to_resource"
					worker.path = path_service.find_path_to_adjacent(world, worker.cell, resource.cell)
					worker.path_index = 0
				else:
					worker.order.clear()
					worker.target_entity_id = 0
			elif worker.path.is_empty():
				worker.path = _path_to_building(worker.cell, dropoff, worker)
				worker.path_index = 0


func _update_repairs() -> void:
	for entity_id in world.entity_ids_sorted(WarfireEntityState.Kind.UNIT):
		var worker := world.get_entity(entity_id)
		if worker.order.get("type", "") != "REPAIR":
			continue
		var target := world.get_entity(int(worker.order.get("target_entity_id", 0)))
		if target == null or target.kind != WarfireEntityState.Kind.BUILDING or target.hp >= target.max_hp:
			worker.order.clear()
			continue
		var starting: Dictionary = registry.starting_profiles.get(str(registry.civilizations.get(world.get_player(worker.owner_id).civilization_id, {}).get("starting_profile_id", "")), {})
		var repair_profile: Dictionary = registry.repair_profiles.get(str(starting.get("repair_profile_id", "")), {})
		var range_cells := int(repair_profile.get("interaction_range_cells", 1))
		if _is_adjacent_to_building(worker.cell, target, range_cells):
			var player := world.get_player(worker.owner_id)
			var resource_id := str(repair_profile.get("resource_id", "resource.wood"))
			var cost := int(repair_profile.get("resource_cost_per_tick", 1))
			if player != null and int(player.resources.get(resource_id, 0)) >= cost:
				player.resources[resource_id] = int(player.resources[resource_id]) - cost
				target.hp = mini(target.max_hp, target.hp + int(repair_profile.get("hp_per_tick", 1)))
				if target.hp >= target.max_hp:
					worker.order.clear()
			elif worker.path.is_empty():
				worker.order.clear()
		elif worker.path.is_empty():
			worker.path = _path_to_building(worker.cell, target, worker)
			worker.path_index = 0


func _update_construction() -> void:
	for building_id in world.entity_ids_sorted(WarfireEntityState.Kind.BUILDING):
		var building := world.get_entity(building_id)
		if building.complete:
			continue
		var has_builder := false
		for unit_id in world.entity_ids_sorted(WarfireEntityState.Kind.UNIT):
			var worker := world.get_entity(unit_id)
			if worker.owner_id != building.owner_id or worker.order.get("type", "") != "BUILD":
				continue
			if int(worker.order.get("target_entity_id", 0)) != building.entity_id:
				continue
			if _is_adjacent_to_building(worker.cell, building, 1):
				has_builder = true
				break
			if worker.path.is_empty():
				worker.path = _path_to_building(worker.cell, building, worker)
				worker.path_index = 0
		if has_builder:
			building.construction_progress_ticks += 1
			if building.construction_progress_ticks >= building.construction_time_ticks:
				building.complete = true
				building.hp = building.max_hp
				var definition: Dictionary = registry.buildings.get(building.definition_id, {})
				world.get_player(building.owner_id).population_cap += int(definition.get("population_bonus", 0))
				world.record_event("BUILDING_COMPLETED", {"player_id": building.owner_id, "entity_id": building.entity_id, "definition_id": building.definition_id})
				_queue_replay_checkpoint("building_completed:" + building.definition_id)
				for unit_id in world.entity_ids_sorted(WarfireEntityState.Kind.UNIT):
					var worker := world.get_entity(unit_id)
					if worker.order.get("type", "") == "BUILD" and int(worker.order.get("target_entity_id", 0)) == building.entity_id:
						worker.order.clear()
						worker.target_entity_id = 0


func _update_production() -> void:
	for building_id in world.entity_ids_sorted(WarfireEntityState.Kind.BUILDING):
		var building := world.get_entity(building_id)
		if not building.complete or building.production_queue.is_empty():
			continue
		var item: Dictionary = building.production_queue[0]
		item["remaining_ticks"] = int(item.get("remaining_ticks", 1)) - 1
		if int(item["remaining_ticks"]) > 0:
			building.production_queue[0] = item
			continue
		var unit_id := str(item.get("unit_id", ""))
		var spawn_cell := _find_free_cell_around(building.cell, 2, building.owner_id)
		if spawn_cell == INVALID_CELL:
			continue
		var unit_entity_id := spawn_unit(building.owner_id, unit_id, spawn_cell)
		building.production_queue.pop_front()
		if unit_entity_id != 0:
			var unit := world.get_entity(unit_entity_id)
			if building.rally_cell != INVALID_CELL and building.rally_cell != unit.cell:
				unit.order = {"type": "MOVE", "target_cell": [building.rally_cell.x, building.rally_cell.y]}
				unit.path = path_service.find_path(world, unit.cell, building.rally_cell)
			world.record_event("UNIT_TRAINED", {"player_id": building.owner_id, "building_id": building.entity_id, "unit_id": unit_id, "entity_id": unit_entity_id})


func _update_research() -> void:
	for player_id in world.player_ids_sorted():
		var player := world.get_player(player_id)
		if player.research.is_empty():
			continue
		player.research["remaining_ticks"] = int(player.research.get("remaining_ticks", 1)) - 1
		if int(player.research["remaining_ticks"]) > 0:
			continue
		var research_id := str(player.research.get("id", ""))
		if player.research.get("kind", "") == "age":
			player.age_id = research_id
			world.record_event("AGE_RESEARCHED", {"player_id": player_id, "age_id": research_id})
			_queue_replay_checkpoint("age_researched:" + research_id)
		else:
			player.completed_technology_ids.append(research_id)
			var tech: Dictionary = registry.technologies.get(research_id, {})
			var effects: Array = tech.get("effects", [])
			for index in range(effects.size()):
				var instance := _make_effect_instance(research_id, index, effects[index], [])
				if not instance.is_empty():
					player.effect_instances.append(instance)
			world.record_event("TECH_RESEARCHED", {"player_id": player_id, "technology_id": research_id})
			_queue_replay_checkpoint("tech_researched:" + research_id)
		player.research.clear()


func _update_combat() -> void:
	for entity_id in world.entity_ids_sorted():
		var entity := world.get_entity(entity_id)
		if entity.attack_cooldown_ticks > 0:
			entity.attack_cooldown_ticks = maxi(0, entity.attack_cooldown_ticks - 1)
	for entity_id in world.entity_ids_sorted():
		var attacker := world.get_entity(entity_id)
		if attacker == null or owner_of(attacker) == null or not attacker.complete:
			continue
		if attacker.kind != WarfireEntityState.Kind.UNIT and attacker.kind != WarfireEntityState.Kind.BUILDING:
			continue
		var attack_profile := _attack_profile_for(attacker)
		if attack_profile.is_empty() or int(attack_profile.get("base_damage", 0)) <= 0:
			continue
		var manual_target := world.get_entity(attacker.target_entity_id)
		if manual_target != null and manual_target.team_id == attacker.team_id:
			manual_target = null
		if attacker.order.get("type", "") == "ATTACK":
			if manual_target == null:
				attacker.order.clear()
				attacker.target_entity_id = 0
				continue
			_process_attack_order(attacker, manual_target, attack_profile, false)
			continue
		if attacker.order.get("type", "") == "ATTACK_MOVE":
			var acquired := _acquire_target(attacker, int(attack_profile.get("acquisition_range_cells", 0)))
			if acquired != null:
				_process_attack_order(attacker, acquired, attack_profile, true)
			elif attacker.path.is_empty():
				var target_cell := _cell_from_value(attacker.order.get("target_cell", []))
				if attacker.cell != target_cell:
					attacker.path = path_service.find_path(world, attacker.cell, target_cell)
			continue
		if attacker.order.is_empty():
			var acquired := _acquire_target(attacker, int(attack_profile.get("acquisition_range_cells", 0)))
			if acquired != null:
				_process_attack_order(attacker, acquired, attack_profile, true)


func _process_attack_order(attacker: WarfireEntityState, target: WarfireEntityState, attack_profile: Dictionary, allow_path: bool) -> void:
	var range_cells := int(attack_profile.get("range_cells", 1))
	var distance := _distance_to_entity(attacker.cell, target)
	if distance > range_cells:
		if attacker.path.is_empty() and (allow_path or attacker.order.get("type", "") == "ATTACK"):
			_ensure_attack_path(attacker, target)
		return
	attacker.path.clear()
	attacker.path_index = 0
	attacker.move_progress_q = 0
	if attacker.attack_cooldown_ticks <= 0:
		var damage := _calculate_damage(attacker, target, attack_profile)
		target.hp -= damage
		attacker.attack_cooldown_ticks = int(attack_profile.get("cooldown_ticks", 1))
		world.record_event("DAMAGE_DEALT", {
			"attacker_id": attacker.entity_id,
			"target_id": target.entity_id,
			"target_owner_id": target.owner_id,
			"target_definition_id": target.definition_id,
			"damage": damage,
			"target_hp": target.hp,
			"attacker_cell": [attacker.cell.x, attacker.cell.y],
			"target_cell": [target.cell.x, target.cell.y],
			"attacker_kind": int(attacker.kind),
			"target_kind": int(target.kind),
		})
		if target.hp <= 0:
			_kill_entity(target, attacker)
			if attacker.order.get("type", "") == "ATTACK" or attacker.order.get("type", "") == "ATTACK_MOVE":
				attacker.target_entity_id = 0
				if attacker.order.get("type", "") == "ATTACK":
					attacker.order.clear()


func _calculate_damage(attacker: WarfireEntityState, target: WarfireEntityState, attack_profile: Dictionary) -> int:
	var base_damage := int(attack_profile.get("base_damage", 0))
	var attack_value := 0
	var armor_value := 0
	if attacker.kind == WarfireEntityState.Kind.UNIT:
		var attacker_definition: Dictionary = registry.units.get(attacker.definition_id, {})
		attack_value = _apply_attribute_effects(attacker, "attack", int(attacker_definition.get("attributes", {}).get("attack", 0)))
	if target.kind == WarfireEntityState.Kind.UNIT:
		var target_definition: Dictionary = registry.units.get(target.definition_id, {})
		armor_value = _apply_attribute_effects(target, "armor", int(target_definition.get("attributes", {}).get("armor", 0)))
	var bonus := 0
	for bonus_entry in attack_profile.get("bonus_damage_vs_tags", []):
		if target.has_tag(str(bonus_entry.get("tag", ""))):
			bonus += int(bonus_entry.get("damage", 0))
	return maxi(1, base_damage + attack_value + bonus - armor_value)


func _kill_entity(entity: WarfireEntityState, killer: WarfireEntityState) -> void:
	var destroyed_main_base := false
	if entity.kind == WarfireEntityState.Kind.BUILDING:
		var owner := world.get_player(entity.owner_id)
		if owner != null and entity.has_tag("tag.main_base"):
			owner.base_destroyed = true
			destroyed_main_base = true
	world.record_event("ENTITY_DIED", {"entity_id": entity.entity_id, "definition_id": entity.definition_id, "owner_id": entity.owner_id, "killer_id": killer.entity_id})
	world.remove_entity(entity.entity_id)
	if destroyed_main_base:
		_queue_replay_checkpoint("main_base_destroyed")
	for other_id in world.entity_ids_sorted():
		var other := world.get_entity(other_id)
		if other != null and other.target_entity_id == entity.entity_id:
			other.target_entity_id = 0
			if other.order.get("type", "") == "ATTACK":
				other.order.clear()


func _update_victory() -> void:
	if world.match_phase != "RUNNING":
		return
	var teams: Dictionary = {}
	for player_id in world.player_ids_sorted():
		var player := world.get_player(player_id)
		if not teams.has(player.team_id):
			teams[player.team_id] = []
		teams[player.team_id].append(player)
	for team_id in teams.keys():
		var all_enemy_bases_destroyed := true
		for other_team_id in teams.keys():
			if int(other_team_id) == int(team_id):
				continue
			for enemy in teams[other_team_id]:
				if not enemy.base_destroyed and not enemy.defeated:
					all_enemy_bases_destroyed = false
					break
			if not all_enemy_bases_destroyed:
				break
		if all_enemy_bases_destroyed:
			world.winner_team_id = int(team_id)
			world.match_phase = "ENDED"
			world.match_end_reason = "BASE_DESTROYED"
			world.record_event("MATCH_END", {"winner_team_id": world.winner_team_id, "reason": world.match_end_reason})
			_queue_replay_checkpoint("match_end")
			return


func _update_time_limit_victory() -> void:
	if world.match_phase != "RUNNING" or world.match_time_limit_ticks <= 0:
		return
	if world.tick < world.match_time_limit_ticks:
		return
	var metrics := _time_limit_metrics()
	var team_one = metrics.get("teams", {}).get(1, {})
	var team_two = metrics.get("teams", {}).get(2, {})
	var winner_team_id := -1
	if _time_limit_metric_greater(team_one, team_two, "surviving_main_bases"):
		winner_team_id = 1
	elif _time_limit_metric_greater(team_two, team_one, "surviving_main_bases"):
		winner_team_id = 2
	elif _time_limit_metric_greater(team_one, team_two, "base_hp_ratio_bp"):
		winner_team_id = 1
	elif _time_limit_metric_greater(team_two, team_one, "base_hp_ratio_bp"):
		winner_team_id = 2
	elif _time_limit_metric_greater(team_one, team_two, "military_value"):
		winner_team_id = 1
	elif _time_limit_metric_greater(team_two, team_one, "military_value"):
		winner_team_id = 2
	world.winner_team_id = winner_team_id
	world.match_phase = "ENDED"
	world.match_end_reason = "TIME_LIMIT"
	world.record_event("TIME_LIMIT_EVALUATED", metrics)
	world.record_event("MATCH_END", {"winner_team_id": winner_team_id, "reason": world.match_end_reason})
	_queue_replay_checkpoint("match_end")


func _time_limit_metric_greater(a: Dictionary, b: Dictionary, key: String) -> bool:
	return int(a.get(key, 0)) > int(b.get(key, 0))


func _time_limit_metrics() -> Dictionary:
	var metrics: Dictionary = {
		"teams": {
			1: {"surviving_main_bases": 0, "base_hp_ratio_bp": 0, "military_value": 0},
			2: {"surviving_main_bases": 0, "base_hp_ratio_bp": 0, "military_value": 0},
		},
		"time_limit_ticks": world.match_time_limit_ticks,
		"tick": world.tick,
	}
	var balance_profile_id := str(map_state.definition.get("balance_profile_id", ""))
	var military_values: Dictionary = registry.balance_profiles.get(balance_profile_id, {}).get("military_unit_values", {})
	for player_id in world.player_ids_sorted():
		var player := world.get_player(player_id)
		if player == null or not metrics["teams"].has(player.team_id):
			continue
		var team: Dictionary = metrics["teams"][player.team_id]
		if not player.base_destroyed and not player.defeated:
			team["surviving_main_bases"] = int(team["surviving_main_bases"]) + 1
	for entity_id in world.entity_ids_sorted(WarfireEntityState.Kind.BUILDING):
		var building := world.get_entity(entity_id)
		if building == null or not building.has_tag("tag.main_base"):
			continue
		var owner := world.get_player(building.owner_id)
		if owner == null or not metrics["teams"].has(owner.team_id):
			continue
		var max_health := maxi(1, building.max_hp)
		var ratio_bp := int(round(float(maxi(0, building.hp)) * 10000.0 / float(max_health)))
		var team: Dictionary = metrics["teams"][owner.team_id]
		team["base_hp_ratio_bp"] = int(team["base_hp_ratio_bp"]) + ratio_bp
	for entity_id in world.entity_ids_sorted(WarfireEntityState.Kind.UNIT):
		var unit := world.get_entity(entity_id)
		if unit == null or unit.has_tag("tag.worker"):
			continue
		var owner := world.get_player(unit.owner_id)
		if owner == null or not metrics["teams"].has(owner.team_id):
			continue
		var team: Dictionary = metrics["teams"][owner.team_id]
		team["military_value"] = int(team["military_value"]) + int(military_values.get(unit.definition_id, 0))
	return metrics


func owner_of(entity: WarfireEntityState) -> WarfirePlayerState:
	if entity == null or entity.owner_id < 0:
		return null
	return world.get_player(entity.owner_id)


func get_population_used(player_id: int) -> int:
	var total := 0
	for entity_id in world.entity_ids_sorted(WarfireEntityState.Kind.UNIT):
		var entity := world.get_entity(entity_id)
		if entity.owner_id == player_id:
			total += 1
	return total


func _unit_occupancy_counts() -> Dictionary:
	var counts: Dictionary = {}
	for entity_id in world.entity_ids_sorted(WarfireEntityState.Kind.UNIT):
		var entity := world.get_entity(entity_id)
		if entity != null:
			counts[entity.cell] = int(counts.get(entity.cell, 0)) + 1
	return counts


func _movement_cell_capacity(entity: WarfireEntityState) -> int:
	var unit_definition: Dictionary = registry.units.get(entity.definition_id, {})
	var movement_profile: Dictionary = registry.movement_profiles.get(str(unit_definition.get("movement_profile_id", "")), {})
	var policy := str(movement_profile.get("occupancy_policy", "EXCLUSIVE_CELL"))
	if policy == "EXCLUSIVE_CELL":
		return 1
	return maxi(1, int(movement_profile.get("cell_capacity", 1)))


func get_reserved_population(player_id: int) -> int:
	var total := 0
	for entity_id in world.entity_ids_sorted(WarfireEntityState.Kind.BUILDING):
		var building := world.get_entity(entity_id)
		if building.owner_id != player_id:
			continue
		for item in building.production_queue:
			total += int(item.get("population_cost", 0))
	return total


func _effective_move_speed_q(entity: WarfireEntityState) -> int:
	var unit_definition: Dictionary = registry.units.get(entity.definition_id, {})
	var movement: Dictionary = registry.movement_profiles.get(str(unit_definition.get("movement_profile_id", "")), {})
	var base_speed := int(movement.get("speed_q_per_tick", 250))
	return _apply_attribute_effects(entity, "move_speed", base_speed)


func _movement_int_value(entity: WarfireEntityState, key: String, fallback: int) -> int:
	var unit_definition: Dictionary = registry.units.get(entity.definition_id, {})
	var movement: Dictionary = registry.movement_profiles.get(str(unit_definition.get("movement_profile_id", "")), {})
	return int(movement.get(key, fallback))


func _try_local_avoidance(entity: WarfireEntityState, blocked_next: Vector2i, occupancy: Dictionary) -> bool:
	var target := _movement_goal_cell(entity, blocked_next)
	var candidates: Array[Vector2i] = []
	for offset in [Vector2i(0, -1), Vector2i(1, 0), Vector2i(0, 1), Vector2i(-1, 0)]:
		var offset_cell: Vector2i = offset
		var candidate := entity.cell + offset_cell
		if candidate == blocked_next or candidate == Vector2i(_movement_last_detour_cell.get(entity.entity_id, Vector2i(-99, -99))):
			continue
		if not map_state.is_static_walkable(candidate) or _movement_cell_has_world_blocker(candidate):
			continue
		if int(occupancy.get(candidate, 0)) >= _movement_cell_capacity(entity):
			continue
		candidates.append(candidate)
	if candidates.is_empty():
		return false
	candidates.sort_custom(func(a: Vector2i, b: Vector2i) -> bool:
		var ad := _distance_cells(a, target)
		var bd := _distance_cells(b, target)
		if ad != bd:
			return ad < bd
		if a.y != b.y:
			return a.y < b.y
		return a.x < b.x
	)
	var detour: Vector2i = candidates[0]
	entity.path.insert(entity.path_index, detour)
	_movement_last_detour_cell[entity.entity_id] = entity.cell
	world.record_event("UNIT_LOCAL_AVOIDANCE", {
		"entity_id": entity.entity_id,
		"from": [entity.cell.x, entity.cell.y],
		"blocked": [blocked_next.x, blocked_next.y],
		"detour": [detour.x, detour.y],
	})
	return true


func _movement_cell_has_world_blocker(cell: Vector2i) -> bool:
	for entity_id in world.entity_ids_sorted():
		var entity := world.get_entity(entity_id)
		if entity == null:
			continue
		if entity.kind == WarfireEntityState.Kind.RESOURCE and entity.resource_amount > 0:
			if entity.cell == cell:
				return true
		elif entity.kind == WarfireEntityState.Kind.BUILDING:
			var definition: Dictionary = registry.buildings.get(entity.definition_id, {})
			var footprint_value: Array = definition.get("footprint_cells", [1, 1])
			for occupied_cell in map_state.footprint_cells(entity.cell, Vector2i(int(footprint_value[0]), int(footprint_value[1]))):
				if occupied_cell == cell:
					return true
	return false


func _movement_goal_cell(entity: WarfireEntityState, fallback: Vector2i) -> Vector2i:
	var target_value: Variant = entity.order.get("target_cell", [])
	if target_value is Array and target_value.size() == 2:
		return Vector2i(int(target_value[0]), int(target_value[1]))
	var target_entity := world.get_entity(int(entity.order.get("target_entity_id", 0)))
	if target_entity != null:
		return target_entity.cell
	if not entity.path.is_empty():
		return entity.path[entity.path.size() - 1]
	return fallback


func _repath_blocked_unit(entity: WarfireEntityState) -> void:
	var goal := _movement_goal_cell(entity, entity.cell)
	entity.move_progress_q = 0
	entity.path_index = 0
	var order_type := str(entity.order.get("type", ""))
	if order_type == "BUILD" or order_type == "REPAIR":
		var building_target := world.get_entity(int(entity.order.get("target_entity_id", 0)))
		if building_target != null:
			entity.path = _path_to_building(entity.cell, building_target, entity)
			world.record_event("UNIT_REPATHED", {"entity_id": entity.entity_id, "target_entity_id": building_target.entity_id})
			return
	if order_type == "ATTACK":
		var target := world.get_entity(int(entity.order.get("target_entity_id", 0)))
		if target != null:
			_ensure_attack_path(entity, target)
			world.record_event("UNIT_REPATHED", {"entity_id": entity.entity_id, "target_entity_id": target.entity_id})
			return
	entity.path = path_service.find_path(world, entity.cell, goal)
	world.record_event("UNIT_REPATHED", {"entity_id": entity.entity_id, "goal": [goal.x, goal.y]})


func _effective_gather_rate(worker: WarfireEntityState, gather_profile: Dictionary) -> int:
	var base_rate := int(gather_profile.get("gather_amount_per_tick", 1))
	return maxi(1, _apply_attribute_effects(worker, "gather_rate", base_rate))


func _apply_attribute_effects(entity: WarfireEntityState, attribute: String, base_value: int) -> int:
	var value := base_value
	var player := world.get_player(entity.owner_id)
	if player == null:
		return value
	for instance in player.effect_instances:
		if str(instance.get("attribute", "")) != attribute:
			continue
		var required_tags: Array = instance.get("target_tags", [])
		if not _entity_has_all_tags(entity, required_tags):
			continue
		if instance.get("operation", "") == "ATTRIBUTE_ADD":
			value += int(instance.get("value_int", 0))
		elif instance.get("operation", "") == "ATTRIBUTE_MULTIPLY":
			value = int(round((value * int(instance.get("value_bp", 1000))) / 1000.0))
	return value


func _entity_has_all_tags(entity: WarfireEntityState, tags: Array) -> bool:
	for tag in tags:
		if not entity.has_tag(str(tag)):
			return false
	return true


func _attack_profile_for(entity: WarfireEntityState) -> Dictionary:
	if entity.kind == WarfireEntityState.Kind.UNIT:
		var unit_definition: Dictionary = registry.units.get(entity.definition_id, {})
		return registry.attack_profiles.get(str(unit_definition.get("attack_profile_id", "")), {})
	if entity.kind == WarfireEntityState.Kind.BUILDING:
		var building_definition: Dictionary = registry.buildings.get(entity.definition_id, {})
		return registry.attack_profiles.get(str(building_definition.get("attack_profile_id", "")), {})
	return {}


func _acquire_target(attacker: WarfireEntityState, range_cells: int) -> WarfireEntityState:
	if range_cells <= 0:
		return null
	var attack_profile := _attack_profile_for(attacker)
	var target_tags: Array = attack_profile.get("target_tags", [])
	var candidates: Array[WarfireEntityState] = []
	for entity_id in world.entity_ids_sorted():
		var candidate := world.get_entity(entity_id)
		if candidate == null or candidate.team_id == attacker.team_id:
			continue
		if candidate.kind != WarfireEntityState.Kind.UNIT and candidate.kind != WarfireEntityState.Kind.BUILDING:
			continue
		if _distance_to_entity(attacker.cell, candidate) > range_cells:
			continue
		if not _target_matches_tags(candidate, target_tags):
			continue
		candidates.append(candidate)
	candidates.sort_custom(func(a: WarfireEntityState, b: WarfireEntityState) -> bool:
		var ad := _distance_to_entity(attacker.cell, a)
		var bd := _distance_to_entity(attacker.cell, b)
		if ad != bd:
			return ad < bd
		if a.kind != b.kind:
			return int(a.kind) < int(b.kind)
		return a.entity_id < b.entity_id
	)
	return candidates[0] if not candidates.is_empty() else null


func _target_matches_tags(target: WarfireEntityState, target_tags: Array) -> bool:
	if target_tags.is_empty():
		return true
	for tag in target_tags:
		if target.has_tag(str(tag)):
			return true
	return false


func _ensure_attack_path(attacker: WarfireEntityState, target: WarfireEntityState) -> void:
	if target.kind == WarfireEntityState.Kind.BUILDING:
		attacker.path = _path_to_building(attacker.cell, target, attacker)
	else:
		attacker.path = path_service.find_path(world, attacker.cell, target.cell)
	attacker.path_index = 0
	attacker.move_progress_q = 0


func _path_to_building(
	from_cell: Vector2i,
	building: WarfireEntityState,
	unit: WarfireEntityState = null
) -> Array[Vector2i]:
	var definition: Dictionary = registry.buildings.get(building.definition_id, {})
	var footprint_value: Array = definition.get("footprint_cells", [1, 1])
	var footprint := Vector2i(int(footprint_value[0]), int(footprint_value[1]))
	var goals: Array[Vector2i] = []
	var seen: Dictionary = {}
	for footprint_cell in map_state.footprint_cells(building.cell, footprint):
		for offset in [Vector2i(1, 0), Vector2i(-1, 0), Vector2i(0, 1), Vector2i(0, -1)]:
			var candidate: Vector2i = footprint_cell + offset
			if seen.has(candidate):
				continue
			seen[candidate] = true
			if not map_state.is_static_walkable(candidate) or _movement_cell_has_world_blocker(candidate):
				continue
			goals.append(candidate)
	if goals.is_empty():
		return []
	if unit != null:
		var occupancy := _unit_occupancy_counts()
		var capacity := _movement_cell_capacity(unit)
		var available_goals: Array[Vector2i] = []
		for candidate in goals:
			if int(occupancy.get(candidate, 0)) < capacity:
				available_goals.append(candidate)
		if not available_goals.is_empty():
			goals = available_goals
	return path_service.find_path_to_goal_cells(world, from_cell, goals)


func _queue_replay_checkpoint(label: String) -> void:
	if replay_recorder != null and not label.is_empty():
		_pending_checkpoints.append(label)


func _flush_replay_checkpoints() -> void:
	if replay_recorder == null:
		return
	for label in _pending_checkpoints:
		replay_recorder.record_checkpoint(world, label)
	_pending_checkpoints.clear()


func _is_adjacent_to_building(cell: Vector2i, building: WarfireEntityState, range_cells: int) -> bool:
	var definition: Dictionary = registry.buildings.get(building.definition_id, {})
	var footprint_value: Array = definition.get("footprint_cells", [1, 1])
	var footprint := Vector2i(int(footprint_value[0]), int(footprint_value[1]))
	for footprint_cell in map_state.footprint_cells(building.cell, footprint):
		if _distance_cells(cell, footprint_cell) <= range_cells:
			return true
	return false


func _find_nearest_dropoff(from_cell: Vector2i, player_id: int) -> WarfireEntityState:
	var candidates: Array[WarfireEntityState] = []
	for building_id in world.entity_ids_sorted(WarfireEntityState.Kind.BUILDING):
		var building := world.get_entity(building_id)
		if building.owner_id == player_id and building.complete and building.has_tag("tag.resource_dropoff"):
			candidates.append(building)
	candidates.sort_custom(func(a: WarfireEntityState, b: WarfireEntityState) -> bool:
		var ad := _distance_cells(from_cell, a.cell)
		var bd := _distance_cells(from_cell, b.cell)
		if ad != bd:
			return ad < bd
		return a.entity_id < b.entity_id
	)
	return candidates[0] if not candidates.is_empty() else null


func _can_place_building(building_id: String, anchor: Vector2i, player_id: int) -> bool:
	return _building_placement_error(building_id, anchor, player_id).is_empty()


func _building_placement_error(building_id: String, anchor: Vector2i, player_id: int) -> String:
	var definition: Dictionary = registry.buildings.get(building_id, {})
	if definition.is_empty():
		return "UNKNOWN_BUILDING"
	if "tag.main_base" in definition.get("tags", []):
		return "BUILDING_NOT_BUILDABLE"
	if not _is_building_unlocked(player_id, building_id):
		return "BUILDING_LOCKED"
	var footprint_value: Array = definition.get("footprint_cells", [1, 1])
	var footprint := Vector2i(int(footprint_value[0]), int(footprint_value[1]))
	var cells := map_state.footprint_cells(anchor, footprint)
	for cell in cells:
		if not map_state.is_inside(cell):
			return "BUILDING_OUT_OF_BOUNDS"
	var occupied: Dictionary = {}
	for entity_id in world.entity_ids_sorted():
		var entity := world.get_entity(entity_id)
		if entity == null:
			continue
		if entity.kind == WarfireEntityState.Kind.RESOURCE:
			occupied[entity.cell] = true
		elif entity.kind == WarfireEntityState.Kind.BUILDING:
			var existing: Dictionary = registry.buildings.get(entity.definition_id, {})
			var existing_footprint: Array = existing.get("footprint_cells", [1, 1])
			for cell in map_state.footprint_cells(entity.cell, Vector2i(int(existing_footprint[0]), int(existing_footprint[1]))):
				occupied[cell] = true
		elif entity.kind == WarfireEntityState.Kind.UNIT:
			occupied[entity.cell] = true
	for cell in cells:
		if not map_state.is_static_walkable(cell):
			return "BUILDING_TERRAIN_BLOCKED"
		if occupied.has(cell):
			return "BUILDING_CELL_OCCUPIED"
	return ""


func _find_free_building_anchor(origin: Vector2i, building_id: String, radius: int, player_id: int) -> Vector2i:
	for distance in range(2, radius + 1):
		for y in range(origin.y - distance, origin.y + distance + 1):
			for x in range(origin.x - distance, origin.x + distance + 1):
				var candidate := Vector2i(x, y)
				if _can_place_building(building_id, candidate, player_id):
					return candidate
	return INVALID_CELL


func _find_free_cell_around(origin: Vector2i, radius: int, player_id: int) -> Vector2i:
	var occupied: Dictionary = {}
	for entity_id in world.entity_ids_sorted():
		var entity := world.get_entity(entity_id)
		if entity == null:
			continue
		if entity.kind == WarfireEntityState.Kind.UNIT:
			occupied[entity.cell] = true
		elif entity.kind == WarfireEntityState.Kind.RESOURCE:
			occupied[entity.cell] = true
		elif entity.kind == WarfireEntityState.Kind.BUILDING:
			var definition: Dictionary = registry.buildings.get(entity.definition_id, {})
			var footprint_value: Array = definition.get("footprint_cells", [1, 1])
			for cell in map_state.footprint_cells(entity.cell, Vector2i(int(footprint_value[0]), int(footprint_value[1]))):
				occupied[cell] = true
	var candidates: Array[Vector2i] = []
	for distance in range(1, radius + 1):
		for dy in range(-distance, distance + 1):
			for dx in range(-distance, distance + 1):
				if absi(dx) != distance and absi(dy) != distance:
					continue
				var candidate := origin + Vector2i(dx, dy)
				if map_state.is_static_walkable(candidate) and not occupied.has(candidate):
					candidates.append(candidate)
	candidates.sort_custom(func(a: Vector2i, b: Vector2i) -> bool:
		var ad := a.x + a.y
		var bd := b.x + b.y
		if ad != bd:
			return ad > bd
		if a.y != b.y:
			return a.y > b.y
		return a.x < b.x
	)
	if not candidates.is_empty():
		return candidates[0]
	return INVALID_CELL


func _collect_owned_units(player_id: int, unit_ids: Array) -> Array[WarfireEntityState]:
	var result: Array[WarfireEntityState] = []
	for value in unit_ids:
		var entity := world.get_entity(int(value))
		if entity != null and entity.kind == WarfireEntityState.Kind.UNIT and entity.owner_id == player_id:
			result.append(entity)
	result.sort_custom(func(a: WarfireEntityState, b: WarfireEntityState) -> bool: return a.entity_id < b.entity_id)
	return result


func _owned_has_tag(player_id: int, unit_ids: Array, tag: String) -> bool:
	for entity in _collect_owned_units(player_id, unit_ids):
		if entity.has_tag(tag):
			return true
	return false


func _first_owned_unit_with_tag(player_id: int, unit_ids: Array, tag: String) -> WarfireEntityState:
	for entity in _collect_owned_units(player_id, unit_ids):
		if entity.has_tag(tag):
			return entity
	return null


func _player_has_complete_building(player_id: int, definition_id: String) -> bool:
	for entity_id in world.entity_ids_sorted(WarfireEntityState.Kind.BUILDING):
		var building := world.get_entity(entity_id)
		if building != null and building.owner_id == player_id and building.definition_id == definition_id and building.complete:
			return true
	return false


func _is_unit_unlocked(player_id: int, unit_id: String) -> bool:
	var player := world.get_player(player_id)
	return unit_id in registry.get_unlocked_unit_ids_for_age(player.age_id)


func _is_building_unlocked(player_id: int, building_id: String) -> bool:
	var player := world.get_player(player_id)
	var building: Dictionary = registry.buildings.get(building_id, {})
	if "tag.main_base" in building.get("tags", []):
		return false
	return building_id in registry.get_unlocked_building_ids_for_age(player.age_id)


func _can_afford(player_id: int, cost: Dictionary) -> bool:
	var player := world.get_player(player_id)
	if player == null:
		return false
	for resource_id in cost:
		if int(player.resources.get(resource_id, 0)) < int(cost[resource_id]):
			return false
	return true


func _spend_resources(player_id: int, cost: Dictionary) -> void:
	var player := world.get_player(player_id)
	for resource_id in cost:
		player.resources[resource_id] = int(player.resources.get(resource_id, 0)) - int(cost[resource_id])


func _refund_resources(player_id: int, cost: Dictionary) -> void:
	var player := world.get_player(player_id)
	if player == null:
		return
	for resource_id in cost:
		player.resources[resource_id] = int(player.resources.get(resource_id, 0)) + int(cost[resource_id])


func _valid_cell_value(value: Variant) -> bool:
	return value is Array and value.size() == 2 and map_state.is_inside(Vector2i(int(value[0]), int(value[1])))


func _cell_from_value(value: Variant) -> Vector2i:
	if value is Array and value.size() == 2:
		return Vector2i(int(value[0]), int(value[1]))
	return INVALID_CELL


func _distance_cells(a: Vector2i, b: Vector2i) -> int:
	return absi(a.x - b.x) + absi(a.y - b.y)


func _distance_to_entity(from_cell: Vector2i, target: WarfireEntityState) -> int:
	if target.kind != WarfireEntityState.Kind.BUILDING:
		return _distance_cells(from_cell, target.cell)
	var definition: Dictionary = registry.buildings.get(target.definition_id, {})
	var footprint_value: Array = definition.get("footprint_cells", [1, 1])
	var footprint := Vector2i(int(footprint_value[0]), int(footprint_value[1]))
	var best := 1 << 30
	for cell in map_state.footprint_cells(target.cell, footprint):
		best = mini(best, _distance_cells(from_cell, cell))
	return best


func _string_array(value: Variant) -> Array[String]:
	var result: Array[String] = []
	if value is Array:
		for item in value:
			result.append(str(item))
	return result
