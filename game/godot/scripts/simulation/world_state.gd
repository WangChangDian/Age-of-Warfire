class_name WarfireWorldState
extends RefCounted

const SIMULATION_VERSION := "0.1.1"
const TICK_RATE := 20

var tick: int = 0
var next_entity_id: int = 1
var players: Dictionary = {}
var entities: Dictionary = {}
var match_phase: String = "PREPARING"
var winner_team_id: int = -1
var match_end_reason: String = ""
var match_time_limit_ticks: int = 0
var event_log: Array[Dictionary] = []
var command_log: Array[Dictionary] = []
var rng_seed: int = 0
var map_id: String = ""
var catalog_hash: String = ""
var navigation_revision: int = 0


func add_player(player: WarfirePlayerState) -> void:
	players[player.player_id] = player


func get_player(player_id: int) -> WarfirePlayerState:
	return players.get(player_id) as WarfirePlayerState


func spawn_entity(entity: WarfireEntityState) -> int:
	if entity.entity_id <= 0:
		entity.entity_id = next_entity_id
		next_entity_id += 1
	else:
		next_entity_id = maxi(next_entity_id, entity.entity_id + 1)
	entities[entity.entity_id] = entity
	if entity.kind != WarfireEntityState.Kind.UNIT:
		mark_navigation_dirty()
	return entity.entity_id


func get_entity(entity_id: int) -> WarfireEntityState:
	return entities.get(entity_id) as WarfireEntityState


func remove_entity(entity_id: int) -> WarfireEntityState:
	var entity := get_entity(entity_id)
	if entity != null:
		entities.erase(entity_id)
		if entity.kind != WarfireEntityState.Kind.UNIT:
			mark_navigation_dirty()
	return entity


func mark_navigation_dirty() -> void:
	navigation_revision += 1


func entity_ids_sorted(kind_filter: int = -1) -> Array[int]:
	var ids: Array[int] = []
	for entity_id in entities.keys():
		var entity := get_entity(int(entity_id))
		if entity != null and (kind_filter < 0 or int(entity.kind) == kind_filter):
			ids.append(entity.entity_id)
	ids.sort()
	return ids


func player_ids_sorted() -> Array[int]:
	var ids: Array[int] = []
	for player_id in players.keys():
		ids.append(int(player_id))
	ids.sort()
	return ids


func record_event(event_type: String, data: Dictionary = {}) -> void:
	var event_data := data.duplicate(true)
	event_data["type"] = event_type
	event_data["tick"] = tick
	event_log.append(event_data)


func canonical_dict() -> Dictionary:
	var player_states: Array[Dictionary] = []
	for player_id in player_ids_sorted():
		player_states.append(get_player(player_id).to_dict())
	var entity_states: Array[Dictionary] = []
	for entity_id in entity_ids_sorted():
		entity_states.append(get_entity(entity_id).to_dict())
	return {
		"simulation_version": SIMULATION_VERSION,
		"tick_rate": TICK_RATE,
		"tick": tick,
		"next_entity_id": next_entity_id,
		"match_phase": match_phase,
		"winner_team_id": winner_team_id,
		"match_end_reason": match_end_reason,
		"match_time_limit_ticks": match_time_limit_ticks,
		"rng_seed": rng_seed,
		"map_id": map_id,
		"catalog_hash": catalog_hash,
		"players": player_states,
		"entities": entity_states,
	}
