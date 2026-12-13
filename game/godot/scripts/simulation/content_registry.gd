class_name WarfireContentRegistry
extends RefCounted

var manifest: Dictionary = {}
var pack_root: String = ""
var catalog_hash: String = ""
var resources: Dictionary = {}
var movement_profiles: Dictionary = {}
var formation_profiles: Dictionary = {}
var balance_profiles: Dictionary = {}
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


func get_age_for_tech(tech_id: String) -> Dictionary:
	if ages.has(tech_id):
		return ages[tech_id]
	return {}


func next_age(current_age_id: String) -> Dictionary:
	var current: Dictionary = ages.get(current_age_id, {})
	if current.is_empty():
		return {}
	var current_tier := int(current.get("tier", 0))
	var candidates: Array[Dictionary] = []
	for age in ages.values():
		if int(age.get("tier", 0)) > current_tier:
			candidates.append(age)
	candidates.sort_custom(func(a: Dictionary, b: Dictionary) -> bool:
		return int(a.get("tier", 0)) < int(b.get("tier", 0))
	)
	return candidates[0] if not candidates.is_empty() else {}
