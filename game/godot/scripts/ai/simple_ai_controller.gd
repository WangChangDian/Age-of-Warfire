class_name WarfireSimpleAIController
extends RefCounted

var simulation: WarfireSimulationRunner
var observation
var player_id: int = 2
var enemy_player_id: int = 1
var next_decision_tick: int = 20
var decision_interval: int = 40
var target_worker_count: int = 10
var economy_unit_id: String = "unit.core.villager"
var population_building_id: String = "building.core.house"
var resource_priority: Array[String] = ["resource.food", "resource.wood", "resource.gold"]
var military_production_queue_limit: int = 2
var min_attack_units: int = 5
var attack_interval_ticks: int = 240
var scout_retry_ticks: int = 60
var minimum_population_buildings: int = 0
var minimum_defense_units: int = 0
var prioritize_age_progression: bool = false
var prefer_latest_age_units: bool = false
var last_known_enemy_cell: Vector2i = Vector2i(-1, -1)
var last_known_enemy_tick: int = -1
var _resource_rotation: int = 0
var next_attack_tick: int = 300


func _init(runner: WarfireSimulationRunner, controlled_player_id: int, opposing_player_id: int) -> void:
	simulation = runner
	player_id = controlled_player_id
	enemy_player_id = opposing_player_id


func apply_profile(profile: Dictionary) -> void:
	if profile.is_empty():
		return
	decision_interval = int(profile.get("decision_interval_ticks", decision_interval))
	target_worker_count = int(profile.get("target_worker_count", target_worker_count))
	economy_unit_id = str(profile.get("economy_unit_id", economy_unit_id))
	population_building_id = str(profile.get("population_building_id", population_building_id))
	var configured_priority: Array = profile.get("resource_priority", [])
	if not configured_priority.is_empty():
		var normalized_priority: Array[String] = []
		for resource_id in configured_priority:
			normalized_priority.append(str(resource_id))
		resource_priority = normalized_priority
	military_production_queue_limit = int(profile.get("military_production_queue_limit", military_production_queue_limit))
	minimum_population_buildings = int(profile.get("minimum_population_buildings", minimum_population_buildings))
	minimum_defense_units = int(profile.get("minimum_defense_units", minimum_defense_units))
	prioritize_age_progression = bool(profile.get("prioritize_age_progression", prioritize_age_progression))
	prefer_latest_age_units = bool(profile.get("prefer_latest_age_units", prefer_latest_age_units))
	min_attack_units = int(profile.get("min_attack_units", min_attack_units))
	attack_interval_ticks = int(profile.get("attack_interval_ticks", attack_interval_ticks))
	scout_retry_ticks = int(profile.get("scout_retry_ticks", scout_retry_ticks))
	var current_tick := simulation.world.tick if simulation != null and simulation.world != null else 0
	next_attack_tick = maxi(current_tick + 1, int(profile.get("first_attack_tick", next_attack_tick)))
	next_decision_tick = current_tick + decision_interval


func update() -> void:
	if simulation == null or simulation.world == null or simulation.world.match_phase != "RUNNING":
		return
	if simulation.world.tick < next_decision_tick:
		return
	observation = simulation.get_player_observation(player_id)
	_refresh_enemy_memory()
	next_decision_tick = simulation.world.tick + decision_interval
	_assign_idle_workers()
	_train_economy()
	_manage_age_progression()
	_manage_population()
	_manage_military_production()
	_launch_attack()


func _assign_idle_workers() -> void:
	var workers := _entities_for_player(player_id, WarfireEntityState.Kind.UNIT, "tag.worker")
	for worker in workers:
		if not worker.order.is_empty():
			continue
		var resource := _choose_resource_for_worker(worker)
		if resource != null:
			simulation.submit_command(player_id, "GATHER", {"unit_ids": [worker.entity_id], "target_entity_id": resource.entity_id})
			continue
		var scout_cell := _choose_scout_cell(worker)
		if scout_cell != WarfireSimulationRunner.INVALID_CELL:
			simulation.submit_command(player_id, "MOVE", {"unit_ids": [worker.entity_id], "target_cell": [scout_cell.x, scout_cell.y]})


func _choose_resource_for_worker(worker: WarfireEntityState) -> WarfireEntityState:
	var desired: Array[String] = []
	for resource_id in resource_priority:
		desired.append(str(resource_id))
	if desired.is_empty():
		return null
	var start_index := _resource_rotation % desired.size()
	for offset in range(desired.size()):
		var resource_id: String = desired[(start_index + offset) % desired.size()]
		var candidates := _resource_entities(resource_id)
		if candidates.is_empty():
			continue
		_resource_rotation = (start_index + offset + 1) % desired.size()
		candidates.sort_custom(func(a: WarfireEntityState, b: WarfireEntityState) -> bool:
			var ad := absi(a.cell.x - worker.cell.x) + absi(a.cell.y - worker.cell.y)
			var bd := absi(b.cell.x - worker.cell.x) + absi(b.cell.y - worker.cell.y)
			if ad != bd:
				return ad < bd
			return a.entity_id < b.entity_id
		)
		return candidates[0]
	_resource_rotation = (start_index + 1) % desired.size()
	return null


func _choose_scout_cell(worker: WarfireEntityState) -> Vector2i:
	if observation == null or simulation.map_state == null:
		return WarfireSimulationRunner.INVALID_CELL
	if _has_active_scout():
		return WarfireSimulationRunner.INVALID_CELL
	var known_by_cell: Dictionary = {}
	var known_ids: Array[int] = []
	for entity_id in observation.get_visible_entity_ids_sorted():
		if not known_ids.has(entity_id):
			known_ids.append(entity_id)
	for entity_id in observation.get_remembered_entity_ids_sorted():
		if not known_ids.has(entity_id):
			known_ids.append(entity_id)
	for entity_id in known_ids:
		var entity: WarfireEntityState = observation.get_view_entity(entity_id, simulation.world)
		if entity != null and entity.kind == WarfireEntityState.Kind.RESOURCE:
			known_by_cell[entity.cell] = entity
	var candidates: Array[Dictionary] = []
	for entity_id in observation.get_remembered_entity_ids_sorted():
		if observation.is_entity_visible(entity_id):
			continue
		var entity: WarfireEntityState = observation.get_view_entity(entity_id, simulation.world)
		if entity == null or entity.kind != WarfireEntityState.Kind.RESOURCE or entity.resource_amount <= 0:
			continue
		if not _is_home_resource_cell(entity.cell):
			continue
		candidates.append({
			"cell": entity.cell,
			"priority": _resource_priority_index(entity.definition_id),
		})
	var static_nodes: Array = simulation.map_state.definition.get("resource_nodes", [])
	for node_value in static_nodes:
		if not node_value is Dictionary:
			continue
		var node: Dictionary = node_value
		var raw_cell: Array = node.get("cell", [])
		if raw_cell.size() != 2:
			continue
		var cell := Vector2i(int(raw_cell[0]), int(raw_cell[1]))
		var resource_type_id := str(node.get("resource_type_id", ""))
		if _resource_priority_index(resource_type_id) < 0:
			continue
		if not _is_home_resource_cell(cell):
			continue
		if known_by_cell.has(cell):
			var known: WarfireEntityState = known_by_cell[cell]
			if known.resource_amount <= 0 or observation.is_entity_visible(known.entity_id):
				continue
		candidates.append({
			"cell": cell,
			"priority": _resource_priority_index(resource_type_id),
		})
	if candidates.is_empty():
		return WarfireSimulationRunner.INVALID_CELL
	candidates.sort_custom(func(a: Dictionary, b: Dictionary) -> bool:
		var a_priority := int(a.get("priority", 999))
		var b_priority := int(b.get("priority", 999))
		if a_priority != b_priority:
			return a_priority < b_priority
		var a_cell: Vector2i = a.get("cell", Vector2i.ZERO)
		var b_cell: Vector2i = b.get("cell", Vector2i.ZERO)
		var ad := absi(a_cell.x - worker.cell.x) + absi(a_cell.y - worker.cell.y)
		var bd := absi(b_cell.x - worker.cell.x) + absi(b_cell.y - worker.cell.y)
		if ad != bd:
			return ad < bd
		if a_cell.x != b_cell.x:
			return a_cell.x < b_cell.x
		return a_cell.y < b_cell.y
	)
	for candidate in candidates:
		var target := _scout_stand_cell(candidate.get("cell", Vector2i.ZERO), worker.cell)
		if target != WarfireSimulationRunner.INVALID_CELL:
			return target
	return WarfireSimulationRunner.INVALID_CELL


func _scout_stand_cell(resource_cell: Vector2i, worker_cell: Vector2i) -> Vector2i:
	var offsets: Array[Vector2i] = [
		Vector2i(1, 0), Vector2i(-1, 0), Vector2i(0, 1), Vector2i(0, -1),
		Vector2i(1, 1), Vector2i(1, -1), Vector2i(-1, 1), Vector2i(-1, -1),
	]
	var candidates: Array[Vector2i] = []
	for offset in offsets:
		var cell := resource_cell + offset
		if simulation.map_state.is_static_walkable(cell):
			candidates.append(cell)
	if candidates.is_empty():
		return WarfireSimulationRunner.INVALID_CELL
	candidates.sort_custom(func(a: Vector2i, b: Vector2i) -> bool:
		var ad := absi(a.x - worker_cell.x) + absi(a.y - worker_cell.y)
		var bd := absi(b.x - worker_cell.x) + absi(b.y - worker_cell.y)
		if ad != bd:
			return ad < bd
		if a.x != b.x:
			return a.x < b.x
		return a.y < b.y
	)
	return candidates[0]


func _has_active_scout() -> bool:
	for worker in _entities_for_player(player_id, WarfireEntityState.Kind.UNIT, "tag.worker"):
		if str(worker.order.get("type", "")) == "MOVE":
			return true
	return false


func _is_home_resource_cell(cell: Vector2i) -> bool:
	var base := _main_base()
	if base == null:
		return true
	var enemy_spawn := simulation.get_enemy_spawn_cell(player_id)
	if enemy_spawn == WarfireSimulationRunner.INVALID_CELL:
		return true
	var own_distance := absi(cell.x - base.cell.x) + absi(cell.y - base.cell.y)
	var enemy_distance := absi(cell.x - enemy_spawn.x) + absi(cell.y - enemy_spawn.y)
	return own_distance <= enemy_distance


func _resource_priority_index(resource_id: String) -> int:
	for index in range(resource_priority.size()):
		if resource_priority[index] == resource_id:
			return index
	return -1


func _train_economy() -> void:
	var workers := _entities_for_player(player_id, WarfireEntityState.Kind.UNIT, "tag.worker")
	if workers.size() >= target_worker_count:
		return
	var base := _main_base()
	if base == null or not base.production_queue.is_empty():
		return
	var unit_definition: Dictionary = simulation.registry.units.get(economy_unit_id, {})
	if not _can_afford_noncritical(unit_definition.get("cost", {})):
		return
	if simulation.get_population_used(player_id) + simulation.get_reserved_population(player_id) >= simulation.world.get_player(player_id).population_cap:
		return
	simulation.submit_command(player_id, "TRAIN_UNIT", {"building_id": base.entity_id, "unit_id": economy_unit_id})


func _manage_population() -> void:
	var player := simulation.world.get_player(player_id)
	if player == null:
		return
	var completed_buildings := 0
	var under_construction := 0
	for building in _entities_for_player(player_id, WarfireEntityState.Kind.BUILDING):
		if building.definition_id != population_building_id:
			continue
		if building.complete:
			completed_buildings += 1
		else:
			under_construction += 1
	var needs_minimum := completed_buildings + under_construction < minimum_population_buildings
	var needs_capacity := simulation.get_population_used(player_id) + simulation.get_reserved_population(player_id) >= player.population_cap - 2
	if not needs_minimum and not needs_capacity:
		return
	if under_construction > 0:
		return
	var base := _main_base()
	var worker := _select_builder()
	if base == null or worker == null:
		return
	var house_definition: Dictionary = simulation.registry.buildings.get(population_building_id, {})
	var house_cost: Dictionary = house_definition.get("cost", {})
	if needs_capacity:
		if not _can_afford(house_cost):
			return
	elif not _can_afford_noncritical(house_cost):
		return
	var anchor := simulation._find_free_building_anchor(base.cell, population_building_id, 9, player_id)
	if anchor == WarfireSimulationRunner.INVALID_CELL:
		return
	simulation.submit_command(player_id, "BUILD", {
		"unit_ids": [worker.entity_id],
		"building_definition_id": population_building_id,
		"target_cell": [anchor.x, anchor.y],
	})


func _manage_military_production() -> void:
	var player := simulation.world.get_player(player_id)
	if player == null:
		return
	var production_building_ids: Array[String] = []
	for building_id in simulation.registry.get_unlocked_building_ids_for_age(player.age_id):
		var definition: Dictionary = simulation.registry.buildings.get(building_id, {})
		if definition.is_empty():
			continue
		if "tag.military" not in definition.get("tags", []):
			continue
		if str(definition.get("production_profile_id", "")).is_empty():
			continue
		production_building_ids.append(building_id)

	for building_id in production_building_ids:
		if _has_building_or_construction(building_id):
			continue
		_start_building(building_id)
		return

	if prefer_latest_age_units:
		for building_id in production_building_ids:
			if not _has_complete_building(building_id):
				return

	var next_age := simulation.registry.get_next_age_for_civilization(player.civilization_id, player.age_id)
	var age_progression_phase := prioritize_age_progression and not next_age.is_empty()
	if age_progression_phase and _army_units().size() >= minimum_defense_units:
		return

	var training_order := production_building_ids.duplicate()
	if prefer_latest_age_units and not age_progression_phase:
		var minimum_building_tier := maxi(1, _age_tier(player.age_id) - 1)
		var filtered_order: Array[String] = []
		for building_id in production_building_ids:
			if _building_unlock_tier(building_id) >= minimum_building_tier:
				filtered_order.append(building_id)
		training_order = filtered_order
		training_order.reverse()
	for building_id in training_order:
		for building in _entities_for_player(player_id, WarfireEntityState.Kind.BUILDING):
			if building.definition_id != building_id or not building.complete or building.production_queue.size() >= military_production_queue_limit:
				continue
			if _train_from_production_building(building, prefer_latest_age_units and not age_progression_phase, age_progression_phase):
				return


func _start_building(building_id: String) -> bool:
	var base := _main_base()
	var worker := _select_builder()
	if base == null or worker == null:
		return false
	var definition: Dictionary = simulation.registry.buildings.get(building_id, {})
	if definition.is_empty() or not _can_afford(definition.get("cost", {})):
		return false
	var anchor := simulation._find_free_building_anchor(base.cell, building_id, 12, player_id)
	if anchor == WarfireSimulationRunner.INVALID_CELL:
		return false
	var result := simulation.submit_command(player_id, "BUILD", {
		"unit_ids": [worker.entity_id],
		"building_definition_id": building_id,
		"target_cell": [anchor.x, anchor.y],
	})
	if bool(result.get("accepted", false)):
		simulation.world.record_event("AI_BUILD_ORDER", {"player_id": player_id, "building": building_id})
		return true
	return false


func _train_from_production_building(building: WarfireEntityState, prefer_latest: bool, protect_research: bool) -> bool:
	var player := simulation.world.get_player(player_id)
	if player == null:
		return false
	var definition: Dictionary = simulation.registry.buildings.get(building.definition_id, {})
	var production_profile_id := str(definition.get("production_profile_id", ""))
	var candidate_unit_ids := simulation.registry.get_unlocked_unit_ids_for_age(player.age_id)
	if prefer_latest:
		candidate_unit_ids.reverse()
	for unit_id in candidate_unit_ids:
		var unit_definition: Dictionary = simulation.registry.units.get(unit_id, {})
		if unit_definition.is_empty() or "tag.worker" in unit_definition.get("tags", []):
			continue
		if simulation.registry.get_training_entry(production_profile_id, unit_id).is_empty():
			continue
		var cost: Dictionary = unit_definition.get("cost", {})
		if protect_research:
			if not _can_afford_noncritical(cost):
				continue
		elif not _can_afford(cost):
			continue
		var result := simulation.submit_command(player_id, "TRAIN_UNIT", {"building_id": building.entity_id, "unit_id": unit_id})
		if bool(result.get("accepted", false)):
			return true
	return false


func _manage_age_progression() -> void:
	var player := simulation.world.get_player(player_id)
	if player == null or not player.research.is_empty():
		return
	var next_age := simulation.registry.get_next_age_for_civilization(player.civilization_id, player.age_id)
	if next_age.is_empty():
		if not prioritize_age_progression or _latest_military_units_ready(player):
			_research_available_current_age_technology(player)
		return
	var next_age_id := str(next_age.get("id", ""))
	for required_building_id in simulation.registry.get_required_building_ids_for_civilization_age(player.civilization_id, next_age_id):
		if _has_building_or_construction(required_building_id):
			continue
		_start_building(required_building_id)
		return
	for required_technology_id in simulation.registry.get_required_technology_ids_for_civilization_age(player.civilization_id, next_age_id):
		if player.completed_technology_ids.has(required_technology_id):
			continue
		var research_id := _find_researchable_technology(player, required_technology_id)
		if research_id.is_empty():
			return
		var technology: Dictionary = simulation.registry.technologies.get(research_id, {})
		var research_building := _first_complete_building_with_tag("tag.technology_research")
		if research_building == null or not _can_afford(technology.get("cost", {})):
			return
		simulation.submit_command(player_id, "RESEARCH_TECH", {"building_id": research_building.entity_id, "technology_id": research_id})
		return
	for required_building_id in simulation.registry.get_required_building_ids_for_civilization_age(player.civilization_id, next_age_id):
		if not _has_complete_building(required_building_id):
			return
	var age_building := _first_complete_building_with_tag("tag.age_research")
	if age_building == null or not _can_afford(next_age.get("upgrade_cost", {})):
		return
	simulation.submit_command(player_id, "RESEARCH_TECH", {"building_id": age_building.entity_id, "technology_id": next_age_id})


func _research_available_current_age_technology(player) -> void:
	var technology_ids := simulation.registry.get_technology_ids_for_civilization_age(player.civilization_id, player.age_id)
	for technology_id in technology_ids:
		if player.completed_technology_ids.has(technology_id):
			continue
		var technology: Dictionary = simulation.registry.technologies.get(technology_id, {})
		var prerequisites_met := true
		for prerequisite_id in technology.get("prerequisite_ids", []):
			if not player.completed_technology_ids.has(str(prerequisite_id)):
				prerequisites_met = false
				break
		if not prerequisites_met:
			continue
		var research_building := _first_complete_building_with_tag("tag.technology_research")
		if research_building == null or not _can_afford(technology.get("cost", {})):
			return
		simulation.submit_command(player_id, "RESEARCH_TECH", {"building_id": research_building.entity_id, "technology_id": technology_id})
		return


func _find_researchable_technology(player, technology_id: String) -> String:
	if player.completed_technology_ids.has(technology_id):
		return ""
	var technology: Dictionary = simulation.registry.technologies.get(technology_id, {})
	if technology.is_empty():
		return ""
	for prerequisite_id in technology.get("prerequisite_ids", []):
		if player.completed_technology_ids.has(str(prerequisite_id)):
			continue
		return _find_researchable_technology(player, str(prerequisite_id))
	return technology_id


func _critical_reserve_cost() -> Dictionary:
	var player := simulation.world.get_player(player_id)
	if player == null or not player.research.is_empty():
		return {}
	var next_age := simulation.registry.get_next_age_for_civilization(player.civilization_id, player.age_id)
	if next_age.is_empty():
		return {}
	var next_age_id := str(next_age.get("id", ""))
	for required_building_id in simulation.registry.get_required_building_ids_for_civilization_age(player.civilization_id, next_age_id):
		if _has_building_or_construction(required_building_id):
			continue
		var building: Dictionary = simulation.registry.buildings.get(required_building_id, {})
		return building.get("cost", {})
	for required_technology_id in simulation.registry.get_required_technology_ids_for_civilization_age(player.civilization_id, next_age_id):
		if player.completed_technology_ids.has(required_technology_id):
			continue
		var research_id := _find_researchable_technology(player, required_technology_id)
		var technology: Dictionary = simulation.registry.technologies.get(research_id, {})
		return technology.get("cost", {})
	for required_building_id in simulation.registry.get_required_building_ids_for_civilization_age(player.civilization_id, next_age_id):
		if not _has_complete_building(required_building_id):
			return {}
	return next_age.get("upgrade_cost", {})


func _latest_military_units_ready(player, include_queued: bool = true) -> bool:
	if not prefer_latest_age_units:
		return true
	var current_tier := _age_tier(player.age_id)
	var minimum_tier := maxi(1, current_tier - 1)
	for building_id in simulation.registry.get_unlocked_building_ids_for_age(player.age_id):
		var definition: Dictionary = simulation.registry.buildings.get(building_id, {})
		if definition.is_empty() or "tag.military" not in definition.get("tags", []):
			continue
		if str(definition.get("production_profile_id", "")).is_empty():
			continue
		if _building_unlock_tier(building_id) < minimum_tier:
			continue
		if not _has_complete_building(building_id):
			return false
		if not _has_unit_from_building_profile(building_id, include_queued):
			return false
	return true


func _has_unit_from_building_profile(building_id: String, include_queued: bool = true) -> bool:
	var definition: Dictionary = simulation.registry.buildings.get(building_id, {})
	var production_profile: Dictionary = simulation.registry.production_profiles.get(str(definition.get("production_profile_id", "")), {})
	var profile_unit_ids: Dictionary = {}
	for entry in production_profile.get("entries", []):
		profile_unit_ids[str(entry.get("unit_id", ""))] = true
	if profile_unit_ids.is_empty():
		return false
	for entity_id in simulation.world.entity_ids_sorted(WarfireEntityState.Kind.UNIT):
		var unit := simulation.world.get_entity(entity_id)
		if unit != null and unit.owner_id == player_id and profile_unit_ids.has(unit.definition_id):
			return true
	if include_queued:
		for building in _entities_for_player(player_id, WarfireEntityState.Kind.BUILDING):
			if building.definition_id != building_id:
				continue
			for queued in building.production_queue:
				if queued is Dictionary and profile_unit_ids.has(str(queued.get("unit_id", ""))):
					return true
	return false


func _age_tier(age_id: String) -> int:
	var age: Dictionary = simulation.registry.ages.get(age_id, {})
	return int(age.get("tier", 0))


func _building_unlock_tier(building_id: String) -> int:
	var lowest := 0
	for age_id in simulation.registry.ages.keys():
		var age: Dictionary = simulation.registry.ages[age_id]
		if building_id not in age.get("unlock_building_ids", []):
			continue
		var tier := int(age.get("tier", 0))
		if lowest == 0 or (tier > 0 and tier < lowest):
			lowest = tier
	return lowest


func _refresh_enemy_memory() -> void:
	if observation == null:
		return
	for entity_id in observation.get_visible_entity_ids_sorted():
		var entity := simulation.world.get_entity(entity_id)
		if entity == null or entity.owner_id != enemy_player_id or entity.kind != WarfireEntityState.Kind.BUILDING:
			continue
		if entity.has_tag("tag.main_base") or last_known_enemy_cell == Vector2i(-1, -1):
			last_known_enemy_cell = entity.cell
			last_known_enemy_tick = simulation.world.tick


func _launch_attack() -> void:
	if simulation.world.tick < next_attack_tick:
		return
	if prioritize_age_progression:
		var player := simulation.world.get_player(player_id)
		if player != null and not simulation.registry.get_next_age_for_civilization(player.civilization_id, player.age_id).is_empty():
			next_attack_tick = simulation.world.tick + scout_retry_ticks
			return
		if player != null and not _latest_military_units_ready(player, false):
			next_attack_tick = simulation.world.tick + scout_retry_ticks
			return
	next_attack_tick = simulation.world.tick + attack_interval_ticks
	var army := _army_units()
	if army.size() < min_attack_units:
		next_attack_tick = simulation.world.tick + scout_retry_ticks
		return
	var unit_ids: Array[int] = []
	for unit in army:
		unit_ids.append(unit.entity_id)
	var enemy_base := _enemy_main_base()
	if enemy_base != null:
		simulation.submit_command(player_id, "ATTACK", {"unit_ids": unit_ids, "target_entity_id": enemy_base.entity_id})
		return
	# A2 uses the last observed enemy structure cell first; the map's static
	# spawn is only a fallback for the initial scouting push. Neither path
	# reads a hidden entity's current state.
	var target_cell := last_known_enemy_cell
	if target_cell == Vector2i(-1, -1):
		target_cell = simulation.get_enemy_spawn_cell(player_id)
	if target_cell != WarfireSimulationRunner.INVALID_CELL:
		simulation.submit_command(player_id, "ATTACK_MOVE", {"unit_ids": unit_ids, "target_cell": [target_cell.x, target_cell.y]})
		simulation.world.record_event("AI_SCOUT_ORDER", {"player_id": player_id, "target_cell": [target_cell.x, target_cell.y]})


func _main_base() -> WarfireEntityState:
	for building in _entities_for_player(player_id, WarfireEntityState.Kind.BUILDING, "tag.main_base"):
		return building
	return null


func _enemy_main_base() -> WarfireEntityState:
	if observation == null:
		return null
	for entity_id in observation.get_visible_entity_ids_sorted():
		var entity := simulation.world.get_entity(entity_id)
		if entity != null and entity.owner_id == enemy_player_id and entity.kind == WarfireEntityState.Kind.BUILDING and entity.has_tag("tag.main_base"):
			return entity
	return null


func _has_building_or_construction(definition_id: String) -> bool:
	for building in _entities_for_player(player_id, WarfireEntityState.Kind.BUILDING):
		if building.definition_id == definition_id:
			return true
	return false


func _first_complete_building_with_tag(tag: String) -> WarfireEntityState:
	for building in _entities_for_player(player_id, WarfireEntityState.Kind.BUILDING, tag):
		if building.complete:
			return building
	return null


func _has_complete_building(definition_id: String) -> bool:
	for building in _entities_for_player(player_id, WarfireEntityState.Kind.BUILDING):
		if building.definition_id == definition_id and building.complete:
			return true
	return false


func _select_builder() -> WarfireEntityState:
	var fallback: WarfireEntityState = null
	for worker in _entities_for_player(player_id, WarfireEntityState.Kind.UNIT, "tag.worker"):
		var order_type := str(worker.order.get("type", ""))
		if order_type == "BUILD":
			continue
		if order_type.is_empty():
			return worker
		if fallback == null:
			fallback = worker
	return fallback


func _army_units() -> Array[WarfireEntityState]:
	var result: Array[WarfireEntityState] = []
	for unit in _entities_for_player(player_id, WarfireEntityState.Kind.UNIT):
		if unit.has_tag("tag.worker"):
			continue
		var order_type := str(unit.order.get("type", ""))
		if order_type.is_empty() or order_type == "ATTACK" or order_type == "ATTACK_MOVE" or order_type == "MOVE":
			result.append(unit)
	return result


func _entities_for_player(target_player_id: int, kind: WarfireEntityState.Kind, tag: String = "") -> Array[WarfireEntityState]:
	var result: Array[WarfireEntityState] = []
	for entity_id in simulation.world.entity_ids_sorted(kind):
		var entity := simulation.world.get_entity(entity_id)
		if entity.owner_id == target_player_id and (tag.is_empty() or entity.has_tag(tag)):
			result.append(entity)
	return result


func _resource_entities(resource_id: String) -> Array[WarfireEntityState]:
	var result: Array[WarfireEntityState] = []
	if observation == null:
		return result
	for entity_id in observation.get_visible_entity_ids_sorted():
		var entity: WarfireEntityState = observation.get_view_entity(entity_id, simulation.world)
		if entity == null or entity.kind != WarfireEntityState.Kind.RESOURCE:
			continue
		if entity.definition_id != resource_id or entity.resource_amount <= 0:
			continue
		if not _is_home_resource_cell(entity.cell):
			continue
		result.append(entity)
	return result


func _can_afford(cost: Dictionary) -> bool:
	var player := simulation.world.get_player(player_id)
	if player == null:
		return false
	for resource_id in cost:
		if int(player.resources.get(resource_id, 0)) < int(cost[resource_id]):
			return false
	return true


func _can_afford_noncritical(cost: Dictionary) -> bool:
	var player := simulation.world.get_player(player_id)
	if player == null or not _can_afford(cost):
		return false
	if not prioritize_age_progression:
		return true
	var reserve := _critical_reserve_cost()
	for resource_id in cost:
		var remaining := int(player.resources.get(resource_id, 0)) - int(cost[resource_id])
		if remaining < int(reserve.get(resource_id, 0)):
			return false
	return true
