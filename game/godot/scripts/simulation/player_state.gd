class_name WarfirePlayerState
extends RefCounted

var player_id: int = 0
var team_id: int = 0
var civilization_id: String = ""
var age_id: String = ""
var resources: Dictionary = {}
var population_cap: int = 0
var completed_technology_ids: Array[String] = []
var effect_instances: Array[Dictionary] = []
var research: Dictionary = {}
var base_destroyed: bool = false
var defeated: bool = false


func to_dict() -> Dictionary:
	var techs := completed_technology_ids.duplicate()
	techs.sort()
	var effects := effect_instances.duplicate(true)
	effects.sort_custom(func(a: Dictionary, b: Dictionary) -> bool:
		var a_key := "%s:%03d" % [a.get("source_id", ""), int(a.get("effect_index", 0))]
		var b_key := "%s:%03d" % [b.get("source_id", ""), int(b.get("effect_index", 0))]
		return a_key < b_key
	)
	return {
		"player_id": player_id,
		"team_id": team_id,
		"civilization_id": civilization_id,
		"age_id": age_id,
		"resources": resources.duplicate(true),
		"population_cap": population_cap,
		"completed_technology_ids": techs,
		"effect_instances": effects,
		"research": research.duplicate(true),
		"base_destroyed": base_destroyed,
		"defeated": defeated,
	}


static func from_dict(data: Dictionary) -> WarfirePlayerState:
	var player := WarfirePlayerState.new()
	player.player_id = int(data.get("player_id", 0))
	player.team_id = int(data.get("team_id", 0))
	player.civilization_id = str(data.get("civilization_id", ""))
	player.age_id = str(data.get("age_id", "age.1"))
	player.resources = data.get("resources", {}).duplicate(true) if data.get("resources", {}) is Dictionary else {}
	player.population_cap = int(data.get("population_cap", 0))
	for technology_id in data.get("completed_technology_ids", []):
		player.completed_technology_ids.append(str(technology_id))
	for effect_value in data.get("effect_instances", []):
		if effect_value is Dictionary:
			player.effect_instances.append(effect_value.duplicate(true))
	player.research = data.get("research", {}).duplicate(true) if data.get("research", {}) is Dictionary else {}
	player.base_destroyed = bool(data.get("base_destroyed", false))
	player.defeated = bool(data.get("defeated", false))
	return player
