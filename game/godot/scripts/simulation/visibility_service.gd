class_name WarfireVisibilityService
extends RefCounted

const TeamObservation = preload("res://scripts/simulation/team_observation.gd")

var registry: WarfireContentRegistry
var map_state: WarfireMapState
var revision: int = 0
var _observations: Dictionary = {}


func configure(content_registry: WarfireContentRegistry, state: WarfireMapState) -> void:
	registry = content_registry
	map_state = state
	revision = 0
	_observations.clear()


func update(world: WarfireWorldState) -> void:
	if world == null or registry == null or map_state == null:
		return
	revision += 1
	var teams := _team_ids(world)
	for team_id in teams:
		var observation = _ensure_observation(team_id, world.tick)
		observation.begin_update(world.tick)
		_mark_team_vision(world, team_id, observation)
		_update_entities(world, team_id, observation)
		observation.prune_remembered(world)


func get_observation(team_id: int):
	return _observations.get(team_id)


func get_player_observation(player_id: int, world: WarfireWorldState):
	if world == null:
		return null
	var player := world.get_player(player_id)
	if player == null:
		return null
	return get_observation(player.team_id)


func _ensure_observation(team_id: int, tick: int):
	var observation = get_observation(team_id)
	if observation == null:
		observation = TeamObservation.new()
		observation.configure(team_id, map_state.size_cells, tick)
		_observations[team_id] = observation
	return observation


func _team_ids(world: WarfireWorldState) -> Array[int]:
	var result: Array[int] = []
	for player_id in world.player_ids_sorted():
		var player := world.get_player(player_id)
		if player != null and not player.team_id in result:
			result.append(player.team_id)
	result.sort()
	return result


func _mark_team_vision(world: WarfireWorldState, team_id: int, observation) -> void:
	for entity_id in world.entity_ids_sorted():
		var source := world.get_entity(entity_id)
		if source == null or source.team_id != team_id:
			continue
		var sight := _sight_cells(source)
		if sight <= 0:
			continue
		observation.mark_visible_cell(source.cell)
		for y in range(maxi(0, source.cell.y - sight), mini(map_state.size_cells.y, source.cell.y + sight + 1)):
			for x in range(maxi(0, source.cell.x - sight), mini(map_state.size_cells.x, source.cell.x + sight + 1)):
				if absi(x - source.cell.x) + absi(y - source.cell.y) <= sight:
					observation.mark_visible_cell(Vector2i(x, y))


func _update_entities(world: WarfireWorldState, team_id: int, observation) -> void:
	for entity_id in world.entity_ids_sorted():
		var entity := world.get_entity(entity_id)
		if entity == null:
			continue
		var visible = entity.team_id == team_id or observation.is_cell_visible(entity.cell)
		if visible:
			observation.set_visible_entity(entity_id)
			if entity.team_id != team_id:
				observation.remember_entity(entity)
		elif observation.has_remembered_entity(entity_id):
			# Keep the last observed building/resource. Units are never remembered.
			if entity.kind == WarfireEntityState.Kind.UNIT:
				observation.remembered_entities.erase(entity_id)


func _sight_cells(entity: WarfireEntityState) -> int:
	if entity.kind == WarfireEntityState.Kind.UNIT:
		var definition: Dictionary = registry.units.get(entity.definition_id, {})
		return int(definition.get("attributes", {}).get("sight_cells", 0))
	if entity.kind == WarfireEntityState.Kind.BUILDING:
		var definition: Dictionary = registry.buildings.get(entity.definition_id, {})
		return int(definition.get("sight_cells", 0))
	return 0
