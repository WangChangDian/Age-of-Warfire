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
