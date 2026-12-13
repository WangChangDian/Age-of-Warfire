class_name WarfirePathService
extends RefCounted

const NEIGHBORS: Array[Vector2i] = [
	Vector2i(1, 0),
	Vector2i(0, 1),
	Vector2i(-1, 0),
	Vector2i(0, -1),
]
const DEFAULT_PATH_BUDGET_PER_TICK := 4
const DEFAULT_NODE_BUDGET_PER_TICK := 2048
const MAX_CACHE_ENTRIES := 4096

const STATUS_FOUND := "FOUND"
const STATUS_UNREACHABLE := "UNREACHABLE"
const STATUS_DEFERRED := "DEFERRED"

var map_state: WarfireMapState
var registry: WarfireContentRegistry

var last_query_status: String = ""
var last_query_cache_hit: bool = false
var total_search_count: int = 0
var cache_hit_count: int = 0
var deferred_count: int = 0
var max_search_us: int = 0
var total_search_nodes: int = 0

var _blocked_cells: Dictionary = {}
var _blocked_revision: int = -1
var _path_cache: Dictionary = {}
var _cache_revision: int = -1
var _budget_enabled: bool = false
var _path_budget_per_tick: int = DEFAULT_PATH_BUDGET_PER_TICK
var _node_budget_per_tick: int = DEFAULT_NODE_BUDGET_PER_TICK
var _tick_search_count: int = 0
var _tick_search_nodes: int = 0
var _last_search_nodes: int = 0
var _last_search_deferred: bool = false
var _last_tick_search_count: int = 0
var _peak_tick_search_count: int = 0
var _last_tick_search_nodes: int = 0
var _peak_tick_search_nodes: int = 0


func _init(state: WarfireMapState, content_registry: WarfireContentRegistry) -> void:
	map_state = state
	registry = content_registry


func begin_tick(_tick: int, budget: int = DEFAULT_PATH_BUDGET_PER_TICK, node_budget: int = DEFAULT_NODE_BUDGET_PER_TICK) -> void:
	_budget_enabled = true
	_path_budget_per_tick = maxi(0, budget)
	_node_budget_per_tick = maxi(1, node_budget)
	_tick_search_count = 0
	_tick_search_nodes = 0


func end_tick() -> void:
	if not _budget_enabled:
		return
	_last_tick_search_count = _tick_search_count
	_peak_tick_search_count = maxi(_peak_tick_search_count, _last_tick_search_count)
	_last_tick_search_nodes = _tick_search_nodes
	_peak_tick_search_nodes = maxi(_peak_tick_search_nodes, _last_tick_search_nodes)


func reset_statistics() -> void:
	last_query_status = ""
	last_query_cache_hit = false
	total_search_count = 0
	cache_hit_count = 0
	deferred_count = 0
	max_search_us = 0
	total_search_nodes = 0
	_tick_search_count = 0
	_tick_search_nodes = 0
	_last_search_nodes = 0
	_last_search_deferred = false
	_last_tick_search_count = 0
	_peak_tick_search_count = 0
	_last_tick_search_nodes = 0
	_peak_tick_search_nodes = 0


func get_statistics() -> Dictionary:
	return {
		"total_searches": total_search_count,
		"cache_hits": cache_hit_count,
		"deferred": deferred_count,
		"last_tick_searches": _last_tick_search_count,
		"peak_tick_searches": _peak_tick_search_count,
		"budget_per_tick": _path_budget_per_tick,
		"max_search_ms": float(max_search_us) / 1000.0,
		"node_budget_per_tick": _node_budget_per_tick,
		"total_search_nodes": total_search_nodes,
		"last_tick_search_nodes": _last_tick_search_nodes,
		"peak_tick_search_nodes": _peak_tick_search_nodes,
	}


func find_path(world: WarfireWorldState, start: Vector2i, goal: Vector2i) -> Array[Vector2i]:
	var goals: Array[Vector2i] = [goal]
	return _path_from_result(_query_goals(world, start, goals))


func find_path_to_adjacent(world: WarfireWorldState, start: Vector2i, target: Vector2i, include_target: bool = false) -> Array[Vector2i]:
	if include_target:
		return find_path(world, start, target)
	var targets: Array[Vector2i] = [target]
	return find_path_to_adjacent_cells(world, start, targets)


func find_path_to_adjacent_cells(world: WarfireWorldState, start: Vector2i, target_cells: Array[Vector2i]) -> Array[Vector2i]:
	var goals := _adjacent_goals(world, target_cells)
	return _path_from_result(_query_goals(world, start, goals))


func is_reachable(world: WarfireWorldState, start: Vector2i, goal: Vector2i) -> bool:
	var result := _query_goals(world, start, [goal])
	return str(result.get("status", "")) == STATUS_FOUND


func _query_goals(world: WarfireWorldState, start: Vector2i, goals: Array[Vector2i]) -> Dictionary:
	_ensure_revision(world)
	last_query_cache_hit = false
	var blocked := _blocked_for_revision(world)
	var goal_set: Dictionary = {}
	var walkable_goals: Array[Vector2i] = []
	for goal in _sorted_cells(goals):
		if not map_state.is_static_walkable(goal) or blocked.has(goal):
			continue
		goal_set[goal] = true
		walkable_goals.append(goal)
	if goal_set.is_empty():
		last_query_status = STATUS_UNREACHABLE
		return {"status": STATUS_UNREACHABLE, "path": [] as Array[Vector2i]}
	if goal_set.has(start):
		last_query_status = STATUS_FOUND
		return {"status": STATUS_FOUND, "path": [] as Array[Vector2i]}
	var cache_key := _cache_key(start, walkable_goals)
	if _path_cache.has(cache_key):
		cache_hit_count += 1
		last_query_cache_hit = true
		var cached_path := _copy_path(_path_cache[cache_key])
		if cached_path.is_empty():
			last_query_status = STATUS_UNREACHABLE
			return {"status": STATUS_UNREACHABLE, "path": cached_path}
		last_query_status = STATUS_FOUND
		return {"status": STATUS_FOUND, "path": cached_path}
	if _budget_enabled and (_tick_search_count >= _path_budget_per_tick or _tick_search_nodes >= _node_budget_per_tick):
		deferred_count += 1
		last_query_status = STATUS_DEFERRED
		return {"status": STATUS_DEFERRED, "path": [] as Array[Vector2i]}
	var search_node_budget := _node_budget_per_tick
	if _budget_enabled:
		search_node_budget = _node_budget_per_tick - _tick_search_nodes
	_tick_search_count += 1
	total_search_count += 1
	var search_started_us := Time.get_ticks_usec()
	var path := _search_path(start, goal_set, blocked, search_node_budget)
	max_search_us = maxi(max_search_us, Time.get_ticks_usec() - search_started_us)
	_tick_search_nodes += _last_search_nodes
	total_search_nodes += _last_search_nodes
	if _last_search_deferred:
		deferred_count += 1
		last_query_status = STATUS_DEFERRED
		return {"status": STATUS_DEFERRED, "path": [] as Array[Vector2i]}
	if _path_cache.size() >= MAX_CACHE_ENTRIES:
		_path_cache.clear()
	_path_cache[cache_key] = path.duplicate()
	if path.is_empty():
		last_query_status = STATUS_UNREACHABLE
		return {"status": STATUS_UNREACHABLE, "path": path}
	last_query_status = STATUS_FOUND
	return {"status": STATUS_FOUND, "path": path}


func _adjacent_goals(world: WarfireWorldState, target_cells: Array[Vector2i]) -> Array[Vector2i]:
	_ensure_revision(world)
	var blocked := _blocked_for_revision(world)
	var goals: Array[Vector2i] = []
	var seen: Dictionary = {}
	for target in _sorted_cells(target_cells):
		for offset in NEIGHBORS:
			var candidate := target + offset
			if seen.has(candidate):
				continue
			if not _is_walkable(candidate, blocked):
				continue
			seen[candidate] = true
			goals.append(candidate)
	return _sorted_cells(goals)


func _ensure_revision(world: WarfireWorldState) -> void:
	var revision := int(world.navigation_revision)
	if revision == _cache_revision:
		return
	_cache_revision = revision
	_blocked_revision = -1
	_blocked_cells.clear()
	_path_cache.clear()


func _blocked_for_revision(world: WarfireWorldState) -> Dictionary:
	var revision := int(world.navigation_revision)
	if revision == _blocked_revision:
		return _blocked_cells
	_blocked_cells = _build_blocked_cells(world)
	_blocked_revision = revision
	return _blocked_cells


func _path_from_result(result: Dictionary) -> Array[Vector2i]:
	return _copy_path(result.get("path", []))


func _copy_path(value: Variant) -> Array[Vector2i]:
	var path: Array[Vector2i] = []
	if value is Array:
		for cell in value:
			if cell is Vector2i:
				path.append(cell)
	return path


func _sorted_cells(cells: Array[Vector2i]) -> Array[Vector2i]:
	var sorted := cells.duplicate()
	sorted.sort_custom(func(a: Vector2i, b: Vector2i) -> bool:
		if a.y != b.y:
			return a.y < b.y
		return a.x < b.x
	)
	return sorted


func _cache_key(start: Vector2i, goals: Array[Vector2i]) -> String:
	var parts: PackedStringArray = []
	for goal in _sorted_cells(goals):
		parts.append("%d,%d" % [goal.x, goal.y])
	return "%d,%d|%s" % [start.x, start.y, "|".join(parts)]


func _search_path(start: Vector2i, goals: Dictionary, blocked: Dictionary, node_budget: int) -> Array[Vector2i]:
	var open: Array[Dictionary] = []
	var came_from: Dictionary = {}
	var g_score: Dictionary = {start: 0}
	_heap_push(open, {"cell": start, "g": 0, "f": _heuristic(start, _nearest_goal(start, goals))})
	var closed: Dictionary = {}
	var expanded := 0
	_last_search_deferred = false
	_last_search_nodes = 0
	while not open.is_empty():
		expanded += 1
		if expanded > node_budget:
			_last_search_nodes = expanded - 1
			_last_search_deferred = true
			return [] as Array[Vector2i]
		var current_entry: Dictionary = _heap_pop(open)
		var current: Vector2i = current_entry["cell"]
		var current_g := int(current_entry["g"])
		if closed.has(current):
			continue
		if goals.has(current):
			_last_search_nodes = expanded
			return _reconstruct(came_from, current)
		closed[current] = true
		for offset in NEIGHBORS:
			var neighbor := current + offset
			if closed.has(neighbor) or not _is_walkable(neighbor, blocked):
				continue
			var tentative := current_g + maxi(1, map_state.get_move_cost(neighbor))
			if not g_score.has(neighbor) or tentative < int(g_score[neighbor]):
				came_from[neighbor] = current
				g_score[neighbor] = tentative
				var h := _heuristic(neighbor, _nearest_goal(neighbor, goals))
				_heap_push(open, {"cell": neighbor, "g": tentative, "f": tentative + h})
	_last_search_nodes = expanded
	return [] as Array[Vector2i]


func _nearest_goal(cell: Vector2i, goals: Dictionary) -> Vector2i:
	var best := cell
	var best_distance := 0x7fffffff
	for goal in goals.keys():
		var goal_cell: Vector2i = goal
		var value := _heuristic(cell, goal_cell)
		if value < best_distance or (value == best_distance and (goal_cell.y < best.y or (goal_cell.y == best.y and goal_cell.x < best.x))):
			best_distance = value
			best = goal_cell
	return best


func _is_walkable(cell: Vector2i, blocked: Dictionary) -> bool:
	return map_state.is_static_walkable(cell) and not blocked.has(cell)


func _heuristic(from_cell: Vector2i, to_cell: Vector2i) -> int:
	return absi(from_cell.x - to_cell.x) + absi(from_cell.y - to_cell.y)


func _heap_push(heap: Array[Dictionary], entry: Dictionary) -> void:
	heap.append(entry)
	var index := heap.size() - 1
	while index > 0:
		var parent := int((index - 1) / 2)
		if not _heap_less(heap[index], heap[parent]):
			break
		var temporary := heap[parent]
		heap[parent] = heap[index]
		heap[index] = temporary
		index = parent


func _heap_pop(heap: Array[Dictionary]) -> Dictionary:
	var result: Dictionary = heap[0]
	var last: Dictionary = heap.pop_back()
	if heap.is_empty():
		return result
	heap[0] = last
	var index := 0
	while true:
		var left := index * 2 + 1
		if left >= heap.size():
			break
		var right := left + 1
		var smallest := left
		if right < heap.size() and _heap_less(heap[right], heap[left]):
			smallest = right
		if not _heap_less(heap[smallest], heap[index]):
			break
		var temporary := heap[index]
		heap[index] = heap[smallest]
		heap[smallest] = temporary
		index = smallest
	return result


func _heap_less(a: Dictionary, b: Dictionary) -> bool:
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
