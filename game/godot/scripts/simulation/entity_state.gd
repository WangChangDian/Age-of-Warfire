class_name WarfireEntityState
extends RefCounted

enum Kind {
	UNIT,
	BUILDING,
	RESOURCE,
}

const Q_PER_CELL := 1024

var entity_id: int = 0
var definition_id: String = ""
var interaction_profile_id: String = ""
var kind: Kind = Kind.UNIT
var owner_id: int = -1
var team_id: int = -1
var cell: Vector2i = Vector2i.ZERO
var pos_q: Vector2i = Vector2i.ZERO
var hp: int = 1
var max_hp: int = 1
var complete: bool = true
var construction_progress_ticks: int = 0
var construction_time_ticks: int = 0
var tags: Array[String] = []
var order: Dictionary = {}
var path: Array[Vector2i] = []
var path_index: int = 0
var move_progress_q: int = 0
var attack_cooldown_ticks: int = 0
var target_entity_id: int = 0
var gather_carry: int = 0
var gather_resource_id: String = ""
var resource_amount: int = 0
var production_queue: Array[Dictionary] = []
var rally_cell: Vector2i = Vector2i(-1, -1)


func has_tag(tag: String) -> bool:
	return tag in tags


func to_dict() -> Dictionary:
	var sorted_tags := tags.duplicate()
	sorted_tags.sort()
	var path_cells: Array[Array] = []
	for path_cell in path:
		path_cells.append([path_cell.x, path_cell.y])
	var queue: Array[Dictionary] = []
	for item in production_queue:
		queue.append(item.duplicate(true))
	return {
		"entity_id": entity_id,
		"definition_id": definition_id,
		"interaction_profile_id": interaction_profile_id,
		"kind": int(kind),
		"owner_id": owner_id,
		"team_id": team_id,
		"cell": [cell.x, cell.y],
		"pos_q": [pos_q.x, pos_q.y],
		"hp": hp,
		"max_hp": max_hp,
		"complete": complete,
		"construction_progress_ticks": construction_progress_ticks,
		"construction_time_ticks": construction_time_ticks,
		"tags": sorted_tags,
		"order": order.duplicate(true),
		"path": path_cells,
		"path_index": path_index,
		"move_progress_q": move_progress_q,
		"attack_cooldown_ticks": attack_cooldown_ticks,
		"target_entity_id": target_entity_id,
		"gather_carry": gather_carry,
		"gather_resource_id": gather_resource_id,
		"resource_amount": resource_amount,
		"production_queue": queue,
		"rally_cell": [rally_cell.x, rally_cell.y],
	}


static func from_dict(data: Dictionary) -> WarfireEntityState:
	var entity := WarfireEntityState.new()
	entity.entity_id = int(data.get("entity_id", 0))
	entity.definition_id = str(data.get("definition_id", ""))
	entity.interaction_profile_id = str(data.get("interaction_profile_id", ""))
	entity.kind = int(data.get("kind", Kind.UNIT))
	entity.owner_id = int(data.get("owner_id", -1))
	entity.team_id = int(data.get("team_id", -1))
	entity.cell = _vector_from_value(data.get("cell", [0, 0]))
	entity.pos_q = _vector_from_value(data.get("pos_q", [0, 0]))
	entity.hp = int(data.get("hp", 1))
	entity.max_hp = int(data.get("max_hp", 1))
	entity.complete = bool(data.get("complete", true))
	entity.construction_progress_ticks = int(data.get("construction_progress_ticks", 0))
	entity.construction_time_ticks = int(data.get("construction_time_ticks", 0))
	for tag in data.get("tags", []):
		entity.tags.append(str(tag))
	entity.order = data.get("order", {}).duplicate(true) if data.get("order", {}) is Dictionary else {}
	for path_value in data.get("path", []):
		entity.path.append(_vector_from_value(path_value))
	entity.path_index = int(data.get("path_index", 0))
	entity.move_progress_q = int(data.get("move_progress_q", 0))
	entity.attack_cooldown_ticks = int(data.get("attack_cooldown_ticks", 0))
	entity.target_entity_id = int(data.get("target_entity_id", 0))
	entity.gather_carry = int(data.get("gather_carry", 0))
	entity.gather_resource_id = str(data.get("gather_resource_id", ""))
	entity.resource_amount = int(data.get("resource_amount", 0))
	for queue_value in data.get("production_queue", []):
		if queue_value is Dictionary:
			entity.production_queue.append(queue_value.duplicate(true))
	entity.rally_cell = _vector_from_value(data.get("rally_cell", [-1, -1]))
	return entity


static func _vector_from_value(value: Variant) -> Vector2i:
	if value is Array and value.size() >= 2:
		return Vector2i(int(value[0]), int(value[1]))
	return Vector2i.ZERO
