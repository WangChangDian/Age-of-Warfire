class_name WarfireFormationPlanner
extends RefCounted

const INVALID_CELL := Vector2i(-1, -1)


static func assign_targets(
		world: WarfireWorldState,
		registry: WarfireContentRegistry,
		map_state: WarfireMapState,
		units: Array[WarfireEntityState],
		requested_target: Vector2i) -> Dictionary:
	var sorted_units := units.duplicate()
	sorted_units.sort_custom(func(a: WarfireEntityState, b: WarfireEntityState) -> bool: return a.entity_id < b.entity_id)
	var targets: Dictionary = {}
	if sorted_units.is_empty():
		return {"targets": targets, "formation_profile_id": "", "layout": ""}
	if sorted_units.size() == 1:
		targets[sorted_units[0].entity_id] = requested_target
		return {"targets": targets, "formation_profile_id": "", "layout": "SINGLE"}
	var first_definition: Dictionary = registry.units.get(sorted_units[0].definition_id, {})
	var movement_profile: Dictionary = registry.movement_profiles.get(str(first_definition.get("movement_profile_id", "")), {})
	var formation_profile_id := str(movement_profile.get("formation_profile_id", ""))
	var formation: Dictionary = registry.formation_profiles.get(formation_profile_id, {})
	var layout := str(formation.get("layout", "BOX"))
	var spacing := maxi(1, int(formation.get("spacing_cells", 1)))
	var radius := maxi(int(formation.get("fallback_radius_cells", 4)), int(ceil(sqrt(float(sorted_units.size())))) + 1)
	var candidates := _candidate_cells(requested_target, layout, spacing, radius)
	var blocked := _blocked_cells(world, registry, map_state, sorted_units)
	var used: Dictionary = {}
	for unit in sorted_units:
		var assigned := INVALID_CELL
		for candidate in candidates:
			if used.has(candidate) or blocked.has(candidate) or not map_state.is_static_walkable(candidate):
				continue
			assigned = candidate
			break
		if assigned == INVALID_CELL:
			assigned = requested_target
		targets[unit.entity_id] = assigned
		used[assigned] = true
	return {"targets": targets, "formation_profile_id": formation_profile_id, "layout": layout}


static func _candidate_cells(target: Vector2i, layout: String, spacing: int, radius: int) -> Array[Vector2i]:
	var candidates: Array[Vector2i] = []
	if layout == "LINE":
		candidates.append(target)
		for offset in range(1, radius + 1):
			candidates.append(target + Vector2i(offset * spacing, 0))
			candidates.append(target - Vector2i(offset * spacing, 0))
	elif layout == "COLUMN" or layout == "SINGLE_FILE":
		candidates.append(target)
		for offset in range(1, radius + 1):
			candidates.append(target + Vector2i(0, offset * spacing))
			candidates.append(target - Vector2i(0, offset * spacing))
	elif layout == "WEDGE":
		candidates.append(target)
		for offset in range(1, radius + 1):
			candidates.append(target + Vector2i(offset * spacing, offset * spacing))
			candidates.append(target - Vector2i(offset * spacing, offset * spacing))
			candidates.append(target + Vector2i(-offset * spacing, offset * spacing))
			candidates.append(target + Vector2i(offset * spacing, -offset * spacing))
	else:
		for ring in range(0, radius + 1):
			for y in range(-ring, ring + 1):
				for x in range(-ring, ring + 1):
					if maxi(absi(x), absi(y)) != ring:
						continue
					candidates.append(target + Vector2i(x * spacing, y * spacing))
	return candidates


static func _blocked_cells(
		world: WarfireWorldState,
		registry: WarfireContentRegistry,
		map_state: WarfireMapState,
		selected_units: Array[WarfireEntityState]) -> Dictionary:
	var selected_ids: Dictionary = {}
	for unit in selected_units:
		selected_ids[unit.entity_id] = true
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
			var footprint_value: Array = definition.get("footprint_cells", [1, 1])
			for cell in map_state.footprint_cells(entity.cell, Vector2i(int(footprint_value[0]), int(footprint_value[1]))):
				blocked[cell] = true
		elif entity.kind == WarfireEntityState.Kind.UNIT and not selected_ids.has(entity_id):
			blocked[entity.cell] = true
	return blocked
