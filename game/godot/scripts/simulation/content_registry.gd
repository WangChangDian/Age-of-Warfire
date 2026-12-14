class_name WarfireContentRegistry
extends RefCounted

var manifest: Dictionary = {}
var pack_root: String = ""
var catalog_hash: String = ""
var resources: Dictionary = {}
var movement_profiles: Dictionary = {}
var formation_profiles: Dictionary = {}
var balance_profiles: Dictionary = {}
var ai_profiles: Dictionary = {}
var attack_profiles: Dictionary = {}
var gather_profiles: Dictionary = {}
var production_profiles: Dictionary = {}
var repair_profiles: Dictionary = {}
var units: Dictionary = {}
var buildings: Dictionary = {}
var starting_profiles: Dictionary = {}
var civilizations: Dictionary = {}
var ages: Dictionary = {}
var technologies: Dictionary = {}
var technology_trees: Dictionary = {}
var abilities: Dictionary = {}
var maps: Dictionary = {}
var localization: Dictionary = {}
var definition_paths: Dictionary = {}


func load_pack(manifest_path: String) -> Array[String]:
	var errors: Array[String] = []
	var manifest_text := FileAccess.get_file_as_string(manifest_path)
	if manifest_text.is_empty():
		errors.append("cannot read manifest: %s" % manifest_path)
		return errors
	var parser := JSON.new()
	if parser.parse(manifest_text) != OK:
		errors.append("manifest JSON error at %d: %s" % [parser.get_error_line(), parser.get_error_message()])
		return errors
	manifest = parser.data as Dictionary
	pack_root = manifest_path.get_base_dir()
	catalog_hash = str(manifest.get("root_hash", ""))
	var localization_path := pack_root.path_join("content/localization/zh-CN.json")
	if FileAccess.file_exists(localization_path):
		var loc_parser := JSON.new()
		if loc_parser.parse(FileAccess.get_file_as_string(localization_path)) == OK:
			localization = loc_parser.data as Dictionary

	for relative in manifest.get("entry_definitions", []):
		var path := pack_root.path_join(str(relative))
		var text := FileAccess.get_file_as_string(path)
		if text.is_empty():
			errors.append("cannot read definition: %s" % relative)
			continue
		var json := JSON.new()
		if json.parse(text) != OK:
			errors.append("%s JSON error at %d: %s" % [relative, json.get_error_line(), json.get_error_message()])
			continue
		var definition := json.data as Dictionary
		var content_id := str(definition.get("id", ""))
		if content_id.is_empty():
			errors.append("%s missing id" % relative)
			continue
		if definition_paths.has(content_id):
			errors.append("duplicate content id: %s" % content_id)
			continue
		definition_paths[content_id] = path
		_store_definition(content_id, definition, errors)
	_validate_references(errors)
	return errors


func _store_definition(content_id: String, definition: Dictionary, errors: Array[String]) -> void:
	if content_id.begins_with("resource."):
		resources[content_id] = definition
	elif content_id.begins_with("movement."):
		movement_profiles[content_id] = definition
	elif content_id.begins_with("formation."):
		formation_profiles[content_id] = definition
	elif content_id.begins_with("balance."):
		balance_profiles[content_id] = definition
	elif content_id.begins_with("ai."):
		ai_profiles[content_id] = definition
	elif content_id.begins_with("attack."):
		attack_profiles[content_id] = definition
	elif content_id.begins_with("gather."):
		gather_profiles[content_id] = definition
	elif content_id.begins_with("production."):
		production_profiles[content_id] = definition
	elif content_id.begins_with("repair."):
		repair_profiles[content_id] = definition
	elif content_id.begins_with("unit."):
		units[content_id] = definition
	elif content_id.begins_with("building."):
		buildings[content_id] = definition
	elif content_id.begins_with("starting."):
		starting_profiles[content_id] = definition
	elif content_id.begins_with("civ."):
		civilizations[content_id] = definition
	elif content_id.begins_with("age."):
		ages[content_id] = definition
	elif content_id.begins_with("tech."):
		technologies[content_id] = definition
	elif content_id.begins_with("technology_tree."):
		technology_trees[content_id] = definition
	elif content_id.begins_with("ability."):
		abilities[content_id] = definition
	elif content_id.begins_with("map."):
		maps[content_id] = definition
	else:
		errors.append("unknown content id prefix: %s" % content_id)


func _validate_references(errors: Array[String]) -> void:
	for content_id in units:
		var unit: Dictionary = units[content_id]
		_require(unit.get("attack_profile_id"), attack_profiles, content_id, "attack_profile_id", errors)
		_require(unit.get("movement_profile_id"), movement_profiles, content_id, "movement_profile_id", errors)
	for content_id in movement_profiles:
		var movement: Dictionary = movement_profiles[content_id]
		_require(movement.get("formation_profile_id"), formation_profiles, content_id, "formation_profile_id", errors)
	for content_id in maps:
		var map: Dictionary = maps[content_id]
		_require(map.get("balance_profile_id"), balance_profiles, content_id, "balance_profile_id", errors)
	for content_id in balance_profiles:
		var balance: Dictionary = balance_profiles[content_id]
		var military_values: Dictionary = balance.get("military_unit_values", {})
		for unit_id in military_values:
			_require(unit_id, units, content_id, "military_unit_id", errors)
		for unit_id in units:
			var unit: Dictionary = units[unit_id]
			if "tag.worker" not in unit.get("tags", []) and not military_values.has(unit_id):
				errors.append("%s missing military value for %s" % [content_id, unit_id])
	for content_id in buildings:
		var building: Dictionary = buildings[content_id]
		var production_id = building.get("production_profile_id")
		if production_id != null:
			_require(production_id, production_profiles, content_id, "production_profile_id", errors)
		var attack_id = building.get("attack_profile_id")
		if attack_id != null:
			_require(attack_id, attack_profiles, content_id, "attack_profile_id", errors)
	for content_id in production_profiles:
		var profile: Dictionary = production_profiles[content_id]
		for entry in profile.get("entries", []):
			_require(entry.get("unit_id"), units, content_id, "unit_id", errors)
	for content_id in gather_profiles:
		var profile: Dictionary = gather_profiles[content_id]
		for resource_id in profile.get("resource_ids", []):
			_require(resource_id, resources, content_id, "resource_id", errors)
	for content_id in starting_profiles:
		var profile: Dictionary = starting_profiles[content_id]
		_require(profile.get("initial_age_id"), ages, content_id, "initial_age_id", errors)
		_require(profile.get("main_base_building_id"), buildings, content_id, "main_base_building_id", errors)
		_require(profile.get("repair_profile_id"), repair_profiles, content_id, "repair_profile_id", errors)
	for content_id in ai_profiles:
		var profile: Dictionary = ai_profiles[content_id]
		_require(profile.get("economy_unit_id"), units, content_id, "economy_unit_id", errors)
		_require(profile.get("population_building_id"), buildings, content_id, "population_building_id", errors)
		for resource_id in profile.get("resource_priority", []):
			_require(resource_id, resources, content_id, "resource_priority", errors)
	for content_id in civilizations:
		var civilization: Dictionary = civilizations[content_id]
		_require(civilization.get("starting_profile_id"), starting_profiles, content_id, "starting_profile_id", errors)
		_require(civilization.get("technology_tree_id"), technology_trees, content_id, "technology_tree_id", errors)
		for unit_id in civilization.get("unit_roster", []):
			_require(unit_id, units, content_id, "unit_roster", errors)
		for building_id in civilization.get("building_roster", []):
			_require(building_id, buildings, content_id, "building_roster", errors)
		for ability_id in civilization.get("passive_ability_ids", []):
			_require(ability_id, abilities, content_id, "passive_ability_ids", errors)
	_validate_technology_tree_definitions(errors)
	_validate_age_and_technology_graphs(errors)


func _validate_technology_tree_definitions(errors: Array[String]) -> void:
	var referenced_age_ids: Dictionary = {}
	var referenced_technology_ids: Dictionary = {}
	var tree_ids := technology_trees.keys()
	tree_ids.sort()
	for tree_value in tree_ids:
		var tree_id := str(tree_value)
		var tree: Dictionary = technology_trees[tree_id]
		var node_by_id: Dictionary = {}
		var age_to_node_id: Dictionary = {}
		var nodes: Array = tree.get("nodes", [])
		for node_value in nodes:
			if not node_value is Dictionary:
				errors.append("%s node must be an object" % tree_id)
				continue
			var node: Dictionary = node_value
			var node_id := str(node.get("id", ""))
			var age_id := str(node.get("age_id", ""))
			if node_id.is_empty():
				errors.append("%s node missing id" % tree_id)
				continue
			if node_by_id.has(node_id):
				errors.append("%s duplicate node id %s" % [tree_id, node_id])
				continue
			node_by_id[node_id] = node
			if not ages.has(age_id):
				errors.append("%s/%s missing age %s" % [tree_id, node_id, age_id])
			elif age_to_node_id.has(age_id):
				errors.append("%s age %s has multiple nodes %s and %s" % [tree_id, age_id, age_to_node_id[age_id], node_id])
			else:
				age_to_node_id[age_id] = node_id
			referenced_age_ids[age_id] = true
			var target_tier := int(ages.get(age_id, {}).get("tier", 0))
			for technology_value in node.get("technology_ids", []):
				var technology_id := str(technology_value)
				var technology: Dictionary = technologies.get(technology_id, {})
				if technology.is_empty():
					errors.append("%s/%s missing technology %s" % [tree_id, node_id, technology_id])
				elif str(technology.get("age_id", "")) != age_id:
					errors.append("%s/%s technology %s belongs to %s not %s" % [tree_id, node_id, technology_id, technology.get("age_id"), age_id])
				referenced_technology_ids[technology_id] = true
			for technology_value in node.get("required_technology_ids", []):
				var technology_id := str(technology_value)
				var technology: Dictionary = technologies.get(technology_id, {})
				if technology.is_empty():
					errors.append("%s/%s missing required technology %s" % [tree_id, node_id, technology_id])
					continue
				var prerequisite_age_id := str(technology.get("age_id", ""))
				var prerequisite_tier := int(ages.get(prerequisite_age_id, {}).get("tier", 0))
				if prerequisite_tier <= 0 or prerequisite_tier >= target_tier:
					errors.append("%s/%s required technology %s must belong to an earlier age" % [tree_id, node_id, technology_id])
			for building_value in node.get("required_building_ids", []):
				var building_id := str(building_value)
				if not buildings.has(building_id):
					errors.append("%s/%s missing required building %s" % [tree_id, node_id, building_id])

		var roots: Array = tree.get("root_node_ids", [])
		if roots.size() != 1:
			errors.append("%s expected exactly one root node, found %d" % [tree_id, roots.size()])
		for root_value in roots:
			var root_id := str(root_value)
			if not node_by_id.has(root_id):
				errors.append("%s unknown root node %s" % [tree_id, root_id])
				continue
			var root_age_id := str(node_by_id[root_id].get("age_id", ""))
			if not ages.get(root_age_id, {}).is_empty() and ages[root_age_id].get("prerequisite_age_id") != null:
				errors.append("%s root node %s uses non-root age %s" % [tree_id, root_id, root_age_id])

		var incoming: Dictionary = {}
		for node_id in node_by_id:
			incoming[node_id] = []
		for node_id in node_by_id:
			var node: Dictionary = node_by_id[node_id]
			var parent_age_id := str(node.get("age_id", ""))
			for next_value in node.get("next_node_ids", []):
				var next_node_id := str(next_value)
				if not node_by_id.has(next_node_id):
					errors.append("%s/%s unknown next node %s" % [tree_id, node_id, next_node_id])
					continue
				var parents: Array = incoming[next_node_id]
				parents.append(node_id)
				var child_age_id := str(node_by_id[next_node_id].get("age_id", ""))
				var prerequisite_age_id := str(ages.get(child_age_id, {}).get("prerequisite_age_id", ""))
				if prerequisite_age_id != parent_age_id:
					errors.append("%s/%s->%s age prerequisite mismatch" % [tree_id, node_id, next_node_id])
		for node_id in incoming:
			var parents: Array = incoming[node_id]
			if not (str(node_id) in roots) and parents.size() != 1:
				errors.append("%s/%s expected exactly one parent, found %d" % [tree_id, node_id, parents.size()])

		_visit_technology_tree_node(str(roots[0]) if roots.size() == 1 else "", node_by_id, {}, {}, tree_id, errors)
		var reachable: Dictionary = {}
		var stack: Array[String] = []
		for root_value in roots:
			var root_id := str(root_value)
			if node_by_id.has(root_id):
				stack.append(root_id)
		while not stack.is_empty():
			var node_id: String = stack.pop_back()
			if reachable.has(node_id):
				continue
			reachable[node_id] = true
			for next_value in node_by_id[node_id].get("next_node_ids", []):
				var next_node_id := str(next_value)
				if node_by_id.has(next_node_id) and not reachable.has(next_node_id):
					stack.append(next_node_id)
		var node_ids := node_by_id.keys()
		node_ids.sort()
		for node_id in node_ids:
			if not reachable.has(node_id):
				errors.append("%s/%s unreachable from root" % [tree_id, node_id])

	var age_ids := ages.keys()
	age_ids.sort()
	for age_id in age_ids:
		if not referenced_age_ids.has(age_id):
			errors.append("%s not referenced by any technology tree" % age_id)
	var technology_ids := technologies.keys()
	technology_ids.sort()
	for technology_id in technology_ids:
		if not referenced_technology_ids.has(technology_id):
			errors.append("%s not referenced by any technology tree" % technology_id)


func _visit_technology_tree_node(
	node_id: String,
	node_by_id: Dictionary,
	visiting: Dictionary,
	visited: Dictionary,
	tree_id: String,
	errors: Array[String]
) -> void:
	if node_id.is_empty() or not node_by_id.has(node_id):
		return
	if visiting.has(node_id):
		errors.append("%s cycle detected at %s" % [tree_id, node_id])
		return
	if visited.has(node_id):
		return
	visiting[node_id] = true
	for next_value in node_by_id[node_id].get("next_node_ids", []):
		var next_node_id := str(next_value)
		if node_by_id.has(next_node_id):
			_visit_technology_tree_node(next_node_id, node_by_id, visiting, visited, tree_id, errors)
	visiting.erase(node_id)
	visited[node_id] = true


func _validate_age_and_technology_graphs(errors: Array[String]) -> void:
	var age_edges: Dictionary = {}
	var age_ids := ages.keys()
	age_ids.sort()
	for age_id in age_ids:
		var age: Dictionary = ages[age_id]
		var prerequisite = age.get("prerequisite_age_id")
		if prerequisite == null:
			continue
		var prerequisite_id := str(prerequisite)
		if not ages.has(prerequisite_id):
			errors.append("%s missing prerequisite age %s" % [age_id, prerequisite_id])
			continue
		if prerequisite_id == str(age_id):
			errors.append("%s age cannot require itself" % age_id)
		if int(ages[prerequisite_id].get("tier", 0)) >= int(age.get("tier", 0)):
			errors.append("%s prerequisite age %s must have a lower tier" % [age_id, prerequisite_id])
		age_edges[age_id] = [prerequisite_id]

	var technology_edges: Dictionary = {}
	var technology_ids := technologies.keys()
	technology_ids.sort()
	for technology_id in technology_ids:
		var technology: Dictionary = technologies[technology_id]
		var age_id := str(technology.get("age_id", ""))
		if not ages.has(age_id):
			errors.append("%s missing age %s" % [technology_id, age_id])
			continue
		var current_tier := int(ages[age_id].get("tier", 0))
		var prerequisites: Array[String] = []
		for prerequisite_value in technology.get("prerequisite_ids", []):
			var prerequisite_id := str(prerequisite_value)
			if not technologies.has(prerequisite_id):
				errors.append("%s missing prerequisite technology %s" % [technology_id, prerequisite_id])
				continue
			if prerequisite_id == str(technology_id):
				errors.append("%s technology cannot require itself" % technology_id)
			var prerequisite_age_id := str(technologies[prerequisite_id].get("age_id", ""))
			var prerequisite_tier := int(ages.get(prerequisite_age_id, {}).get("tier", 0))
			if prerequisite_tier <= 0 or prerequisite_tier > current_tier:
				errors.append("%s prerequisite %s belongs to a later age" % [technology_id, prerequisite_id])
			prerequisites.append(prerequisite_id)
		technology_edges[technology_id] = prerequisites
	_validate_graph_cycles(age_edges, "age prerequisite", errors)
	_validate_graph_cycles(technology_edges, "technology prerequisite", errors)


func _validate_graph_cycles(edges: Dictionary, label: String, errors: Array[String]) -> void:
	var state: Dictionary = {}
	var node_ids := edges.keys()
	node_ids.sort()
	for node_id in node_ids:
		_visit_dependency_graph(str(node_id), edges, state, label, errors)


func _visit_dependency_graph(node_id: String, edges: Dictionary, state: Dictionary, label: String, errors: Array[String]) -> void:
	var marker := int(state.get(node_id, 0))
	if marker == 1:
		errors.append("%s cycle detected at %s" % [label, node_id])
		return
	if marker == 2:
		return
	state[node_id] = 1
	for next_value in edges.get(node_id, []):
		var next_id := str(next_value)
		if edges.has(next_id):
			_visit_dependency_graph(next_id, edges, state, label, errors)
	state[node_id] = 2


func _require(reference: Variant, registry: Dictionary, owner: String, label: String, errors: Array[String]) -> void:
	if reference == null:
		return
	var key := str(reference)
	if not registry.has(key):
		errors.append("%s missing %s reference %s" % [owner, label, key])


func get_map(map_id: String) -> Dictionary:
	return maps.get(map_id, {})


func get_localization(key: String, fallback: String = "") -> String:
	return str(localization.get(key, fallback if not fallback.is_empty() else key))


func load_json_reference(map_id: String, reference: String) -> Dictionary:
	if not maps.has(map_id):
		return {}
	var path := pack_root.path_join(reference)
	if not FileAccess.file_exists(path):
		return {}
	var parser := JSON.new()
	if parser.parse(FileAccess.get_file_as_string(path)) != OK:
		return {}
	return parser.data as Dictionary


func get_training_entry(production_profile_id: String, unit_id: String) -> Dictionary:
	var profile: Dictionary = production_profiles.get(production_profile_id, {})
	for entry in profile.get("entries", []):
		if entry.get("unit_id", "") == unit_id:
			return entry
	return {}


func get_technology_tree(technology_tree_id: String) -> Dictionary:
	return technology_trees.get(technology_tree_id, {})


func get_civilization_technology_tree(civilization_id: String) -> Dictionary:
	var civilization: Dictionary = civilizations.get(civilization_id, {})
	return get_technology_tree(str(civilization.get("technology_tree_id", "")))


func get_technology_tree_node_for_age(tree: Dictionary, age_id: String) -> Dictionary:
	for node_value in tree.get("nodes", []):
		if not node_value is Dictionary:
			continue
		var node: Dictionary = node_value
		if str(node.get("age_id", "")) == age_id:
			return node
	return {}


func get_technology_tree_node_by_id(tree: Dictionary, node_id: String) -> Dictionary:
	for node_value in tree.get("nodes", []):
		if not node_value is Dictionary:
			continue
		var node: Dictionary = node_value
		if str(node.get("id", "")) == node_id:
			return node
	return {}


func get_technology_ids_for_civilization_age(civilization_id: String, age_id: String) -> Array[String]:
	var result: Array[String] = []
	var tree := get_civilization_technology_tree(civilization_id)
	var node := get_technology_tree_node_for_age(tree, age_id)
	for technology_value in node.get("technology_ids", []):
		result.append(str(technology_value))
	return result


func get_required_technology_ids_for_civilization_age(civilization_id: String, age_id: String) -> Array[String]:
	var result: Array[String] = []
	var tree := get_civilization_technology_tree(civilization_id)
	var node := get_technology_tree_node_for_age(tree, age_id)
	for technology_value in node.get("required_technology_ids", []):
		result.append(str(technology_value))
	return result


func get_required_building_ids_for_civilization_age(civilization_id: String, age_id: String) -> Array[String]:
	var result: Array[String] = []
	var tree := get_civilization_technology_tree(civilization_id)
	var node := get_technology_tree_node_for_age(tree, age_id)
	for building_value in node.get("required_building_ids", []):
		result.append(str(building_value))
	return result


func is_technology_in_civilization_tree(civilization_id: String, technology_id: String) -> bool:
	var technology: Dictionary = technologies.get(technology_id, {})
	if technology.is_empty():
		return false
	var tree := get_civilization_technology_tree(civilization_id)
	var node := get_technology_tree_node_for_age(tree, str(technology.get("age_id", "")))
	return technology_id in node.get("technology_ids", [])


func get_next_age_for_civilization(civilization_id: String, current_age_id: String) -> Dictionary:
	var tree := get_civilization_technology_tree(civilization_id)
	var node := get_technology_tree_node_for_age(tree, current_age_id)
	if node.is_empty():
		return {}
	var candidates: Array[Dictionary] = []
	for next_node_id in node.get("next_node_ids", []):
		var next_node := get_technology_tree_node_by_id(tree, str(next_node_id))
		var age: Dictionary = ages.get(str(next_node.get("age_id", "")), {})
		if not age.is_empty():
			candidates.append(age)
	candidates.sort_custom(func(a: Dictionary, b: Dictionary) -> bool:
		var a_tier := int(a.get("tier", 0))
		var b_tier := int(b.get("tier", 0))
		return a_tier < b_tier if a_tier != b_tier else str(a.get("id", "")) < str(b.get("id", ""))
	)
	return candidates[0] if not candidates.is_empty() else {}


func get_unlocked_unit_ids_for_age(age_id: String) -> Array[String]:
	return _get_unlocked_ids_for_age(age_id, "unlock_unit_ids")


func get_unlocked_building_ids_for_age(age_id: String) -> Array[String]:
	return _get_unlocked_ids_for_age(age_id, "unlock_building_ids")


func _get_unlocked_ids_for_age(age_id: String, field: String) -> Array[String]:
	var current: Dictionary = ages.get(age_id, {})
	var current_tier := int(current.get("tier", 0))
	var ordered_ids := ages.keys()
	ordered_ids.sort_custom(func(a: Variant, b: Variant) -> bool:
		var a_age: Dictionary = ages[a]
		var b_age: Dictionary = ages[b]
		var a_tier := int(a_age.get("tier", 0))
		var b_tier := int(b_age.get("tier", 0))
		return a_tier < b_tier if a_tier != b_tier else str(a) < str(b)
	)
	var result: Array[String] = []
	for ordered_age_id in ordered_ids:
		var age: Dictionary = ages[ordered_age_id]
		if int(age.get("tier", 0)) > current_tier:
			continue
		for content_id in age.get(field, []):
			var normalized_id := str(content_id)
			if not result.has(normalized_id):
				result.append(normalized_id)
	return result
