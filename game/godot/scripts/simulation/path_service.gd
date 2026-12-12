class_name WarfirePathService
extends RefCounted

const NEIGHBORS: Array[Vector2i] = [
	Vector2i(1, 0),
	Vector2i(0, 1),
	Vector2i(-1, 0),
	Vector2i(0, -1),
]

var map_state: WarfireMapState
var registry: WarfireContentRegistry


func _init(state: WarfireMapState, content_registry: WarfireContentRegistry) -> void:
	map_state = state
	registry = content_registry


func find_path(world: WarfireWorldState, start: Vector2i, goal: Vector2i) -> Array[Vector2i]:
	if start == goal:
		return []
	var blocked := _build_blocked_cells(world)
	if blocked.has(goal) or not _is_walkable(goal, blocked):
		return []
	var open: Array[Dictionary] = []
	var came_from: Dictionary = {}
	var g_score: Dictionary = {start: 0}
	open.append({"cell": start, "g": 0, "f": _heuristic(start, goal)})
	var closed: Dictionary = {}
	while not open.is_empty():
		open.sort_custom(_open_less)
		var current_entry: Dictionary = open.pop_front()
		var current: Vector2i = current_entry["cell"]
		if current == goal:
			return _reconstruct(came_from, current)
		if closed.has(current):
			continue
		closed[current] = true
		for offset in NEIGHBORS:
			var neighbor := current + offset
			if closed.has(neighbor) or not _is_walkable(neighbor, blocked):
				continue
			var tentative := int(g_score[current]) + map_state.get_move_cost(neighbor)
			if not g_score.has(neighbor) or tentative < int(g_score[neighbor]):
				came_from[neighbor] = current
				g_score[neighbor] = tentative
				open.append({"cell": neighbor, "g": tentative, "f": tentative + _heuristic(neighbor, goal)})
	return []


func find_path_to_adjacent(world: WarfireWorldState, start: Vector2i, target: Vector2i, include_target: bool = false) -> Array[Vector2i]:
	if include_target:
		return find_path(world, start, target)
	var blocked := _build_blocked_cells(world)
	var candidates: Array[Vector2i] = []
	for offset in NEIGHBORS:
		var candidate := target + offset
		if _is_walkable(candidate, blocked):
			candidates.append(candidate)
	candidates.sort_custom(func(a: Vector2i, b: Vector2i) -> bool:
		var ad := absi(a.x - start.x) + absi(a.y - start.y)
		var bd := absi(b.x - start.x) + absi(b.y - start.y)
		if ad != bd:
			return ad < bd
		if a.y != b.y:
			return a.y < b.y
		return a.x < b.x
	)
	var best: Array[Vector2i] = []
	for candidate in candidates:
		var path := find_path(world, start, candidate)
		if not path.is_empty() or start == candidate:
			if best.is_empty() or path.size() < best.size():
				best = path
	return best


func is_reachable(world: WarfireWorldState, start: Vector2i, goal: Vector2i) -> bool:
	return start == goal or not find_path(world, start, goal).is_empty()


func _is_walkable(cell: Vector2i, blocked: Dictionary) -> bool:
	return map_state.is_static_walkable(cell) and not blocked.has(cell)


func _heuristic(from_cell: Vector2i, to_cell: Vector2i) -> int:
	return absi(from_cell.x - to_cell.x) + absi(from_cell.y - to_cell.y)


func _open_less(a: Dictionary, b: Dictionary) -> bool:
	if int(a["f"]) != int(b["f"]):
		return int(a["f"]) < int(b["f"])
	if int(a["g"]) != int(b["g"]):
		return int(a["g"]) < int(b["g"])
	var ac: Vector2i = a["cell"]
	var bc: Vector2i = b["cell"]
	if ac.y != bc.y:
		return ac.y < bc.y
	return ac.x < bc.x


func _reconstruct(came_from: Dictionary, current: Vector2i) -> Array[Vector2i]:
	var path: Array[Vector2i] = [current]
	while came_from.has(current):
		current = came_from[current]
		path.push_front(current)
	path.pop_front()
	return path


func _build_blocked_cells(world: WarfireWorldState) -> Dictionary:
	var blocked: Dictionary = {}
	for entity_id in world.entity_ids_sorted():
		var entity := world.get_entity(entity_id)
		if entity == null:
			continue
		if entity.kind == WarfireEntityState.Kind.RESOURCE:
			if entity.resource_amount > 0:
				blocked[entity.cell] = true
		elif entity.kind == WarfireEntityState.Kind.BUILDING:
			var definition: Dictionary = registry.buildings.get(entity.definition_id, {})
			var footprint: Array = definition.get("footprint_cells", [1, 1])
			for cell in map_state.footprint_cells(entity.cell, Vector2i(int(footprint[0]), int(footprint[1]))):
				blocked[cell] = true
	return blocked
