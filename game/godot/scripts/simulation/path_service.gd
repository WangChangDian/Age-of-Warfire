class_name WarfirePathService
extends RefCounted

const NEIGHBORS: Array[Vector2i] = [
	Vector2i(1, 0),
	Vector2i(0, 1),
	Vector2i(-1, 0),
	Vector2i(0, -1),
]
# AStarGrid2D is C++ backed; a 64x64 long path measured ~0.1ms.
# Keep deterministic query/goal budgets to bound worst-case 4V4 piles.
const DEFAULT_PATH_BUDGET_PER_TICK := 32
const DEFAULT_GOAL_SEARCH_BUDGET_PER_TICK := 64
const MAX_CACHE_ENTRIES := 4096
const MAX_GOALS_PER_QUERY := 64

const STATUS_FOUND := "FOUND"
const STATUS_UNREACHABLE := "UNREACHABLE"
const STATUS_DEFERRED := "DEFERRED"

var map_state: WarfireMapState
var registry: WarfireContentRegistry

var last_query_status: String = ""
var last_query_cache_hit: bool = false
var total_search_count: int = 0
var total_goal_searches: int = 0
var cache_hit_count: int = 0
var deferred_count: int = 0
var max_search_us: int = 0

var _astar: AStarGrid2D
var _astar_revision: int = -1
var _path_cache: Dictionary = {}
var _budget_enabled: bool = false
var _path_budget_per_tick: int = DEFAULT_PATH_BUDGET_PER_TICK
var _goal_budget_per_tick: int = DEFAULT_GOAL_SEARCH_BUDGET_PER_TICK
var _tick_search_count: int = 0
var _tick_goal_search_count: int = 0
var _last_tick_search_count: int = 0
var _peak_tick_search_count: int = 0
var _last_tick_goal_searches: int = 0
var _peak_tick_goal_searches: int = 0


func _init(state: WarfireMapState, content_registry: WarfireContentRegistry) -> void:
	map_state = state
	registry = content_registry


func begin_tick(
	_tick: int,
	budget: int = DEFAULT_PATH_BUDGET_PER_TICK,
	goal_budget: int = DEFAULT_GOAL_SEARCH_BUDGET_PER_TICK
) -> void:
	_budget_enabled = true
	_path_budget_per_tick = maxi(0, budget)
	_goal_budget_per_tick = maxi(1, goal_budget)
	_tick_search_count = 0
	_tick_goal_search_count = 0


func end_tick() -> void:
	if not _budget_enabled:
		return
	_last_tick_search_count = _tick_search_count
	_peak_tick_search_count = maxi(_peak_tick_search_count, _last_tick_search_count)
	_last_tick_goal_searches = _tick_goal_search_count
	_peak_tick_goal_searches = maxi(_peak_tick_goal_searches, _last_tick_goal_searches)


func reset_statistics() -> void:
	last_query_status = ""
	last_query_cache_hit = false
	total_search_count = 0
	total_goal_searches = 0
	cache_hit_count = 0
	deferred_count = 0
	max_search_us = 0
	_tick_search_count = 0
	_tick_goal_search_count = 0
	_last_tick_search_count = 0
	_peak_tick_search_count = 0
	_last_tick_goal_searches = 0
	_peak_tick_goal_searches = 0


func get_statistics() -> Dictionary:
	return {
		"total_searches": total_search_count,
		"total_goal_searches": total_goal_searches,
		"cache_hits": cache_hit_count,
		"deferred": deferred_count,
		"last_tick_searches": _last_tick_search_count,
		"peak_tick_searches": _peak_tick_search_count,
		"budget_per_tick": _path_budget_per_tick,
		"goal_budget_per_tick": _goal_budget_per_tick,
		"last_tick_goal_searches": _last_tick_goal_searches,
		"peak_tick_goal_searches": _peak_tick_goal_searches,
		"max_search_ms": float(max_search_us) / 1000.0,
	}


func find_path(world: WarfireWorldState, start: Vector2i, goal: Vector2i) -> Array[Vector2i]:
	var goals: Array[Vector2i] = [goal]
	return _path_from_result(_query_goals(world, start, goals))


func find_path_to_adjacent(
	world: WarfireWorldState,
	start: Vector2i,
	target: Vector2i,
	include_target: bool = false
) -> Array[Vector2i]:
	if include_target:
		return find_path(world, start, target)
	var targets: Array[Vector2i] = [target]
	return find_path_to_adjacent_cells(world, start, targets)


func find_path_to_adjacent_cells(
	world: WarfireWorldState,
	start: Vector2i,
	target_cells: Array[Vector2i]
) -> Array[Vector2i]:
	var goals := _adjacent_goals(world, target_cells)
	return _path_from_result(_query_goals(world, start, goals))


func find_path_to_goal_cells(
	world: WarfireWorldState,
	start: Vector2i,
	goals: Array[Vector2i]
) -> Array[Vector2i]:
	return _path_from_result(_query_goals(world, start, goals))


func is_reachable(world: WarfireWorldState, start: Vector2i, goal: Vector2i) -> bool:
	var result := _query_goals(world, start, [goal])
	return str(result.get("status", "")) == STATUS_FOUND


func _query_goals(world: WarfireWorldState, start: Vector2i, goals: Array[Vector2i]) -> Dictionary:
	_ensure_astar(world)
	last_query_cache_hit = false
	if not _astar.region.has_point(start):
		last_query_status = STATUS_UNREACHABLE
		return {"status": STATUS_UNREACHABLE, "path": [] as Array[Vector2i]}
	var clean_goals: Array[Vector2i] = []
	var goal_set: Dictionary = {}
	for goal in _sorted_cells(goals):
		if not _astar.region.has_point(goal):
			continue
		if _astar.is_point_solid(goal):
			continue
		goal_set[goal] = true
		clean_goals.append(goal)
	if clean_goals.is_empty():
		last_query_status = STATUS_UNREACHABLE
		return {"status": STATUS_UNREACHABLE, "path": [] as Array[Vector2i]}
	if goal_set.has(start):
		last_query_status = STATUS_FOUND
		return {"status": STATUS_FOUND, "path": [] as Array[Vector2i]}

	var cache_key := _cache_key(start, clean_goals)
	if _path_cache.has(cache_key):
		cache_hit_count += 1
		last_query_cache_hit = true
		var cached_path := _copy_path(_path_cache[cache_key])
		if cached_path.is_empty():
			last_query_status = STATUS_UNREACHABLE
			return {"status": STATUS_UNREACHABLE, "path": cached_path}
		last_query_status = STATUS_FOUND
		return {"status": STATUS_FOUND, "path": cached_path}

	if _budget_enabled and (
		_tick_search_count >= _path_budget_per_tick
		or _tick_goal_search_count >= _goal_budget_per_tick
	):
		deferred_count += 1
		last_query_status = STATUS_DEFERRED
		return {"status": STATUS_DEFERRED, "path": [] as Array[Vector2i]}

	_tick_search_count += 1
	total_search_count += 1
	var search_started_us := Time.get_ticks_usec()

	# A unit may stand on a cell that just became blocked (e.g. building finished).
	# Temporarily open the start cell so it can walk out, then restore the grid.
	var start_was_solid := _astar.is_point_solid(start)
	if start_was_solid:
		_astar.set_point_solid(start, false)

	var best: Array[Vector2i] = []
	var tested_all := true
	for goal in clean_goals:
		if _budget_enabled and _tick_goal_search_count >= _goal_budget_per_tick:
			tested_all = false
			break
		_tick_goal_search_count += 1
		total_goal_searches += 1
		var candidate := _astar.get_id_path(start, goal)
		if candidate.is_empty():
			continue
		if not candidate.is_empty() and candidate[0] == start:
			candidate.remove_at(0)
		if best.is_empty() or candidate.size() < best.size():
			best = candidate
		if candidate.is_empty():
			# Start equals goal is handled above; keep this defensive branch.
			best = candidate
			break

	if start_was_solid:
		_astar.set_point_solid(start, true)
	max_search_us = maxi(max_search_us, Time.get_ticks_usec() - search_started_us)

	if best.is_empty() and not tested_all:
		# Goal budget ran out before testing every goal; do not cache this as unreachable.
		deferred_count += 1
		last_query_status = STATUS_DEFERRED
		return {"status": STATUS_DEFERRED, "path": [] as Array[Vector2i]}

	if _path_cache.size() >= MAX_CACHE_ENTRIES:
		_path_cache.clear()
	_path_cache[cache_key] = best.duplicate()
	if best.is_empty():
		last_query_status = STATUS_UNREACHABLE
		return {"status": STATUS_UNREACHABLE, "path": [] as Array[Vector2i]}
	last_query_status = STATUS_FOUND
	return {"status": STATUS_FOUND, "path": best.duplicate()}


func _adjacent_goals(world: WarfireWorldState, target_cells: Array[Vector2i]) -> Array[Vector2i]:
	_ensure_astar(world)
	var goals: Array[Vector2i] = []
	var seen: Dictionary = {}
	for target in _sorted_cells(target_cells):
		for offset in NEIGHBORS:
			var candidate := target + offset
			if seen.has(candidate):
				continue
			if not _astar.region.has_point(candidate):
				continue
			if _astar.is_point_solid(candidate):
				continue
			seen[candidate] = true
			goals.append(candidate)
			if goals.size() >= MAX_GOALS_PER_QUERY:
				return _sorted_cells(goals)
	return _sorted_cells(goals)


func _ensure_astar(world: WarfireWorldState) -> void:
	var revision := int(world.navigation_revision)
	if _astar != null and revision == _astar_revision:
		return
	_astar_revision = revision
	_path_cache.clear()
	var astar := AStarGrid2D.new()
	astar.region = Rect2i(Vector2i.ZERO, map_state.size_cells)
	astar.cell_size = Vector2.ONE
	astar.diagonal_mode = AStarGrid2D.DIAGONAL_MODE_NEVER
	astar.default_compute_heuristic = AStarGrid2D.HEURISTIC_MANHATTAN
	astar.default_estimate_heuristic = AStarGrid2D.HEURISTIC_MANHATTAN
	astar.update()
	var blocked := _build_blocked_cells(world)
	for y in range(map_state.size_cells.y):
		for x in range(map_state.size_cells.x):
			var cell := Vector2i(x, y)
			var walkable := map_state.is_static_walkable(cell) and not blocked.has(cell)
			astar.set_point_solid(cell, not walkable)
			astar.set_point_weight_scale(cell, float(maxi(1, map_state.get_move_cost(cell))))
	_astar = astar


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
