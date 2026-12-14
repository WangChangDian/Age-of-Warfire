class_name WarfireTeamObservation
extends RefCounted

const CELL_UNKNOWN := 0
const CELL_EXPLORED := 1
const CELL_VISIBLE := 2

var team_id: int = 0
var tick: int = 0
var map_size: Vector2i = Vector2i.ZERO
var visible_cells := PackedByteArray()
var explored_cells := PackedByteArray()
var visible_entity_ids: Dictionary = {}
var remembered_entities: Dictionary = {}
var _cell_count: int = 0


func configure(team_id_value: int, map_size_value: Vector2i, tick_value: int = 0) -> void:
	team_id = team_id_value
	map_size = map_size_value
	tick = tick_value
	_cell_count = maxi(0, map_size.x * map_size.y)
	visible_cells.resize(_cell_count)
	visible_cells.fill(0)
	explored_cells.resize(_cell_count)
	explored_cells.fill(0)
	visible_entity_ids.clear()
	remembered_entities.clear()


func begin_update(tick_value: int) -> void:
	tick = tick_value
	if visible_cells.size() != _cell_count:
		visible_cells.resize(_cell_count)
	visible_cells.fill(0)
	if explored_cells.size() != _cell_count:
		explored_cells.resize(_cell_count)
		explored_cells.fill(0)
	visible_entity_ids.clear()


func mark_visible_cell(cell: Vector2i) -> void:
	if not _is_inside(cell):
		return
	var index := _cell_index(cell)
	visible_cells[index] = 1
	explored_cells[index] = 1


func get_cell_state(cell: Vector2i) -> int:
	if not _is_inside(cell):
		return CELL_UNKNOWN
	var index := _cell_index(cell)
	if int(visible_cells[index]) != 0:
		return CELL_VISIBLE
	if int(explored_cells[index]) != 0:
		return CELL_EXPLORED
	return CELL_UNKNOWN


func is_cell_visible(cell: Vector2i) -> bool:
	return get_cell_state(cell) == CELL_VISIBLE


func is_cell_explored(cell: Vector2i) -> bool:
	return get_cell_state(cell) != CELL_UNKNOWN


func set_visible_entity(entity_id: int) -> void:
	if entity_id > 0:
		visible_entity_ids[entity_id] = true


func is_entity_visible(entity_id: int) -> bool:
	return visible_entity_ids.has(entity_id)


func remember_entity(entity: WarfireEntityState) -> void:
	if entity == null or entity.entity_id <= 0:
		return
	if entity.kind != WarfireEntityState.Kind.BUILDING and entity.kind != WarfireEntityState.Kind.RESOURCE:
		return
	var snapshot := {
		"entity_id": entity.entity_id,
		"definition_id": entity.definition_id,
		"interaction_profile_id": entity.interaction_profile_id,
		"kind": int(entity.kind),
		"owner_id": entity.owner_id,
		"team_id": entity.team_id,
		"cell": [entity.cell.x, entity.cell.y],
		"pos_q": [entity.pos_q.x, entity.pos_q.y],
		"hp": entity.hp,
		"max_hp": entity.max_hp,
		"complete": entity.complete,
		"construction_progress_ticks": entity.construction_progress_ticks,
		"construction_time_ticks": entity.construction_time_ticks,
		"tags": entity.tags.duplicate(),
		"resource_amount": entity.resource_amount,
	}
	remembered_entities[entity.entity_id] = WarfireEntityState.from_dict(snapshot)


func has_remembered_entity(entity_id: int) -> bool:
	return remembered_entities.has(entity_id)


func get_remembered_entity(entity_id: int) -> WarfireEntityState:
	return remembered_entities.get(entity_id) as WarfireEntityState


func get_visible_entity_ids_sorted() -> Array[int]:
	var result: Array[int] = []
	for entity_id in visible_entity_ids.keys():
		result.append(int(entity_id))
	result.sort()
	return result


func get_remembered_entity_ids_sorted() -> Array[int]:
	var result: Array[int] = []
	for entity_id in remembered_entities.keys():
		result.append(int(entity_id))
	result.sort()
	return result


func get_render_entity_ids_sorted() -> Array[int]:
	var result: Array[int] = []
	var seen: Dictionary = {}
	for entity_id in visible_entity_ids.keys():
		var value := int(entity_id)
		if not seen.has(value):
			seen[value] = true
			result.append(value)
	for entity_id in remembered_entities.keys():
		var value := int(entity_id)
		if not seen.has(value):
			seen[value] = true
			result.append(value)
	result.sort()
	return result


func get_interactive_entity_ids_sorted() -> Array[int]:
	return get_visible_entity_ids_sorted()


func get_visible_cell_count() -> int:
	var count := 0
	for value in visible_cells:
		if int(value) != 0:
			count += 1
	return count


func get_explored_cell_count() -> int:
	var count := 0
	for value in explored_cells:
		if int(value) != 0:
			count += 1
	return count


func get_view_entity(entity_id: int, world: WarfireWorldState) -> WarfireEntityState:
	if visible_entity_ids.has(entity_id):
		return world.get_entity(entity_id) if world != null else null
	return get_remembered_entity(entity_id)


func prune_remembered(world: WarfireWorldState) -> void:
	for entity_id in remembered_entities.keys():
		if world == null:
			remembered_entities.clear()
			return
		var remembered := get_remembered_entity(int(entity_id))
		if world.get_entity(int(entity_id)) == null and is_cell_visible(remembered.cell):
			# A known structure whose cell is currently visible has been
			# confirmed absent. If the cell is still hidden, retain the last
			# known structure rather than leaking a destruction event.
			remembered_entities.erase(entity_id)


func to_dict() -> Dictionary:
	return {
		"team_id": team_id,
		"tick": tick,
		"map_size": [map_size.x, map_size.y],
		"visible_entity_ids": get_visible_entity_ids_sorted(),
		"remembered_entity_ids": get_remembered_entity_ids_sorted(),
	}


func _is_inside(cell: Vector2i) -> bool:
	return cell.x >= 0 and cell.y >= 0 and cell.x < map_size.x and cell.y < map_size.y


func _cell_index(cell: Vector2i) -> int:
	return cell.y * map_size.x + cell.x
