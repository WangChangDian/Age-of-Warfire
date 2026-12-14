class_name WarfireSnapshotFilter
extends RefCounted


static func for_player(world: WarfireWorldState, registry: WarfireContentRegistry, viewer_player_id: int, observation = null) -> Dictionary:
	var viewer := world.get_player(viewer_player_id)
	if viewer == null:
		return {}
	var player_views: Array[Dictionary] = []
	for player_id in world.player_ids_sorted():
		var player := world.get_player(player_id)
		if player_id == viewer_player_id:
			player_views.append(player.to_dict())
		else:
			player_views.append({
				"player_id": player.player_id,
				"team_id": player.team_id,
				"civilization_id": player.civilization_id,
				"age_id": player.age_id,
				"base_destroyed": player.base_destroyed,
				"defeated": player.defeated,
			})
	var entity_views: Array[Dictionary] = []
	for entity_id in world.entity_ids_sorted():
		var entity := world.get_entity(entity_id)
		if observation != null:
			if observation.is_entity_visible(entity_id):
				entity_views.append(entity.to_dict())
		elif _is_visible_to_player(world, registry, viewer_player_id, entity):
			entity_views.append(entity.to_dict())
	return {
		"simulation_version": WarfireWorldState.SIMULATION_VERSION,
		"tick_rate": WarfireWorldState.TICK_RATE,
		"tick": world.tick,
		"match_phase": world.match_phase,
		"winner_team_id": world.winner_team_id,
		"match_end_reason": world.match_end_reason,
		"match_time_limit_ticks": world.match_time_limit_ticks,
		"map_id": world.map_id,
		"catalog_hash": world.catalog_hash,
		"viewer_player_id": viewer_player_id,
		"viewer_role": "PLAYER",
		"players": player_views,
		"entities": entity_views,
	}


static func for_spectator(world: WarfireWorldState) -> Dictionary:
	var player_views: Array[Dictionary] = []
	for player_id in world.player_ids_sorted():
		player_views.append(world.get_player(player_id).to_dict())
	var entity_views: Array[Dictionary] = []
	for entity_id in world.entity_ids_sorted():
		entity_views.append(world.get_entity(entity_id).to_dict())
	return {
		"simulation_version": WarfireWorldState.SIMULATION_VERSION,
		"tick_rate": WarfireWorldState.TICK_RATE,
		"tick": world.tick,
		"match_phase": world.match_phase,
		"winner_team_id": world.winner_team_id,
		"match_end_reason": world.match_end_reason,
		"match_time_limit_ticks": world.match_time_limit_ticks,
		"map_id": world.map_id,
		"catalog_hash": world.catalog_hash,
		"viewer_player_id": 0,
		"viewer_role": "SPECTATOR",
		"players": player_views,
		"entities": entity_views,
	}


static func _is_visible_to_player(world: WarfireWorldState, registry: WarfireContentRegistry, viewer_player_id: int, target: WarfireEntityState) -> bool:
	if target.owner_id == viewer_player_id:
		return true
	for entity_id in world.entity_ids_sorted():
		var source := world.get_entity(entity_id)
		if source == null or source.owner_id != viewer_player_id:
			continue
		var sight_cells := _sight_cells(registry, source)
		if sight_cells > 0 and _distance_cells(source.cell, target.cell) <= sight_cells:
			return true
	return false


static func _sight_cells(registry: WarfireContentRegistry, entity: WarfireEntityState) -> int:
	if entity.kind == WarfireEntityState.Kind.UNIT:
		var definition: Dictionary = registry.units.get(entity.definition_id, {})
		return int(definition.get("attributes", {}).get("sight_cells", 0))
	if entity.kind == WarfireEntityState.Kind.BUILDING:
		var definition: Dictionary = registry.buildings.get(entity.definition_id, {})
		return int(definition.get("sight_cells", 0))
	return 0


static func _distance_cells(a: Vector2i, b: Vector2i) -> int:
	return absi(a.x - b.x) + absi(a.y - b.y)
