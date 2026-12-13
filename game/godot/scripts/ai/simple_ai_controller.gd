class_name WarfireSimpleAIController
extends RefCounted

var simulation: WarfireSimulationRunner
var player_id: int = 2
var enemy_player_id: int = 1
var next_decision_tick: int = 20
var decision_interval: int = 40
var target_worker_count: int = 10
var min_attack_units: int = 5
var _resource_rotation: int = 0
var next_attack_tick: int = 300


func _init(runner: WarfireSimulationRunner, controlled_player_id: int, opposing_player_id: int) -> void:
	simulation = runner
	player_id = controlled_player_id
	enemy_player_id = opposing_player_id


func update() -> void:
	if simulation == null or simulation.world == null or simulation.world.match_phase != "RUNNING":
		return
	if simulation.world.tick < next_decision_tick:
		return
	next_decision_tick = simulation.world.tick + decision_interval
	_assign_idle_workers()
	_train_economy()
	_manage_population()
	_manage_barracks()
	_manage_research()
	_launch_attack()


func _assign_idle_workers() -> void:
	var workers := _entities_for_player(player_id, WarfireEntityState.Kind.UNIT, "tag.worker")
	for worker in workers:
		if not worker.order.is_empty():
			continue
		var resource := _choose_resource_for_worker(worker)
		if resource != null:
			simulation.submit_command(player_id, "GATHER", {"unit_ids": [worker.entity_id], "target_entity_id": resource.entity_id})


func _choose_resource_for_worker(worker: WarfireEntityState) -> WarfireEntityState:
	var desired: Array[String] = ["resource.food", "resource.wood", "resource.gold"]
	var resource_id: String = desired[_resource_rotation % desired.size()]
	_resource_rotation += 1
	var candidates := _resource_entities(resource_id)
	candidates.sort_custom(func(a: WarfireEntityState, b: WarfireEntityState) -> bool:
		var ad := absi(a.cell.x - worker.cell.x) + absi(a.cell.y - worker.cell.y)
		var bd := absi(b.cell.x - worker.cell.x) + absi(b.cell.y - worker.cell.y)
		if ad != bd:
			return ad < bd
		return a.entity_id < b.entity_id
	)
	return candidates[0] if not candidates.is_empty() else null


func _train_economy() -> void:
	var workers := _entities_for_player(player_id, WarfireEntityState.Kind.UNIT, "tag.worker")
	if workers.size() >= target_worker_count:
		return
	var base := _main_base()
	if base == null or not base.production_queue.is_empty():
		return
	var unit_definition: Dictionary = simulation.registry.units.get("unit.core.villager", {})
	if not _can_afford(unit_definition.get("cost", {})):
		return
	if simulation.get_population_used(player_id) + simulation.get_reserved_population(player_id) >= simulation.world.get_player(player_id).population_cap:
		return
	simulation.submit_command(player_id, "TRAIN_UNIT", {"building_id": base.entity_id, "unit_id": "unit.core.villager"})


func _manage_population() -> void:
	var player := simulation.world.get_player(player_id)
	if player == null:
		return
	if simulation.get_population_used(player_id) + simulation.get_reserved_population(player_id) < player.population_cap - 2:
		return
	var house_count := 0
	var under_construction := 0
	for building in _entities_for_player(player_id, WarfireEntityState.Kind.BUILDING):
		if building.definition_id == "building.core.house":
			if building.complete:
				house_count += 1
			else:
				under_construction += 1
	if under_construction > 0:
		return
	var base := _main_base()
	var worker := _any_worker()
	if base == null or worker == null:
		return
	var house_definition: Dictionary = simulation.registry.buildings.get("building.core.house", {})
	if not _can_afford(house_definition.get("cost", {})):
		return
	var anchor := simulation._find_free_building_anchor(base.cell, "building.core.house", 9, player_id)
	if anchor != WarfireSimulationRunner.INVALID_CELL:
		simulation.submit_command(player_id, "BUILD", {
			"unit_ids": [worker.entity_id],
			"building_definition_id": "building.core.house",
			"target_cell": [anchor.x, anchor.y],
		})


func _manage_barracks() -> void:
	if _barracks() != null:
		_train_army()
		return
	for building in _entities_for_player(player_id, WarfireEntityState.Kind.BUILDING):
		if building.definition_id == "building.core.barracks":
			return
	var base := _main_base()
	var worker := _any_worker()
	if base == null or worker == null:
		return
	var barracks_definition: Dictionary = simulation.registry.buildings.get("building.core.barracks", {})
	if not _can_afford(barracks_definition.get("cost", {})):
		return
	var anchor := simulation._find_free_building_anchor(base.cell, "building.core.barracks", 10, player_id)
	if anchor != WarfireSimulationRunner.INVALID_CELL:
		var result := simulation.submit_command(player_id, "BUILD", {
			"unit_ids": [worker.entity_id],
			"building_definition_id": "building.core.barracks",
			"target_cell": [anchor.x, anchor.y],
		})
		if bool(result.get("accepted", false)):
			simulation.world.record_event("AI_BUILD_ORDER", {"player_id": player_id, "building": "barracks"})


func _train_army() -> void:
	var barracks := _barracks()
	if barracks == null or not barracks.complete or barracks.production_queue.size() >= 2:
		return
	var player := simulation.world.get_player(player_id)
	var choices := ["unit.core.swordsman", "unit.core.archer"]
	if player.age_id == "age.2":
		choices = ["unit.core.spearman", "unit.core.light_cavalry", "unit.core.archer"]
	var index := simulation.world.tick / decision_interval
	var unit_id: String = choices[int(index) % choices.size()]
	var unit_definition: Dictionary = simulation.registry.units.get(unit_id, {})
	if not _can_afford(unit_definition.get("cost", {})):
		return
	simulation.submit_command(player_id, "TRAIN_UNIT", {"building_id": barracks.entity_id, "unit_id": unit_id})


func _manage_research() -> void:
	var player := simulation.world.get_player(player_id)
	var base := _main_base()
	if player == null or base == null or not player.research.is_empty():
		return
	if player.age_id == "age.1" and not player.completed_technology_ids.has("tech.core.improved_tools"):
		if not _can_afford(simulation.registry.technologies.get("tech.core.improved_tools", {}).get("cost", {})):
			return
		simulation.submit_command(player_id, "RESEARCH_TECH", {"building_id": base.entity_id, "technology_id": "tech.core.improved_tools"})
		return
	if player.age_id == "age.1" and player.completed_technology_ids.has("tech.core.improved_tools") and _barracks() != null:
		if not _can_afford(simulation.registry.ages.get("age.2", {}).get("upgrade_cost", {})):
			return
		simulation.submit_command(player_id, "RESEARCH_TECH", {"building_id": base.entity_id, "technology_id": "age.2"})


func _launch_attack() -> void:
	if simulation.world.tick < next_attack_tick:
		return
	next_attack_tick = simulation.world.tick + 240
	var enemy_base := _enemy_main_base()
	if enemy_base == null:
		return
	var army := _army_units()
	if army.size() < min_attack_units:
		next_attack_tick = simulation.world.tick + 60
		return
	var unit_ids: Array[int] = []
	for unit in army:
		unit_ids.append(unit.entity_id)
	simulation.submit_command(player_id, "ATTACK", {"unit_ids": unit_ids, "target_entity_id": enemy_base.entity_id})


func _main_base() -> WarfireEntityState:
	for building in _entities_for_player(player_id, WarfireEntityState.Kind.BUILDING, "tag.main_base"):
		return building
	return null


func _enemy_main_base() -> WarfireEntityState:
	for building in _entities_for_player(enemy_player_id, WarfireEntityState.Kind.BUILDING, "tag.main_base"):
		return building
	return null


func _barracks() -> WarfireEntityState:
	for building in _entities_for_player(player_id, WarfireEntityState.Kind.BUILDING):
		if building.definition_id == "building.core.barracks" and building.complete:
			return building
	return null


func _any_worker() -> WarfireEntityState:
	for worker in _entities_for_player(player_id, WarfireEntityState.Kind.UNIT, "tag.worker"):
		return worker
	return null


func _army_units() -> Array[WarfireEntityState]:
	var result: Array[WarfireEntityState] = []
	for unit in _entities_for_player(player_id, WarfireEntityState.Kind.UNIT):
		if unit.has_tag("tag.worker"):
			continue
		if unit.order.is_empty() or unit.order.get("type", "") == "ATTACK":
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
	for entity_id in simulation.world.entity_ids_sorted(WarfireEntityState.Kind.RESOURCE):
		var entity := simulation.world.get_entity(entity_id)
		if entity.definition_id == resource_id and entity.resource_amount > 0:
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
