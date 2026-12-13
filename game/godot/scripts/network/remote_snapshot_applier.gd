class_name WarfireRemoteSnapshotApplier
extends RefCounted


static func from_snapshot(snapshot: Dictionary, expected_catalog_hash: String, expected_map_id: String) -> Dictionary:
	if str(snapshot.get("catalog_hash", "")) != expected_catalog_hash:
		return {"ok": false, "error": "CATALOG_HASH_MISMATCH", "world": null}
	if str(snapshot.get("map_id", "")) != expected_map_id:
		return {"ok": false, "error": "MAP_ID_MISMATCH", "world": null}
	if int(snapshot.get("viewer_player_id", 0)) <= 0:
		return {"ok": false, "error": "VIEWER_PLAYER_INVALID", "world": null}
	if not snapshot.get("players", []) is Array or not snapshot.get("entities", []) is Array:
		return {"ok": false, "error": "SNAPSHOT_ARRAYS_INVALID", "world": null}
	var world := WarfireWorldState.new()
	world.tick = int(snapshot.get("tick", 0))
	world.match_phase = str(snapshot.get("match_phase", "PREPARING"))
	world.winner_team_id = int(snapshot.get("winner_team_id", -1))
	world.match_end_reason = str(snapshot.get("match_end_reason", ""))
	world.match_time_limit_ticks = int(snapshot.get("match_time_limit_ticks", 0))
	world.map_id = str(snapshot.get("map_id", ""))
	world.catalog_hash = str(snapshot.get("catalog_hash", ""))
	world.rng_seed = 0
	for player_value in snapshot.get("players", []):
		if not player_value is Dictionary:
			return {"ok": false, "error": "PLAYER_VIEW_INVALID", "world": null}
		var player := WarfirePlayerState.from_dict(player_value)
		if player.player_id <= 0:
			return {"ok": false, "error": "PLAYER_VIEW_INVALID", "world": null}
		world.add_player(player)
	if world.get_player(int(snapshot.get("viewer_player_id", 0))) == null:
		return {"ok": false, "error": "VIEWER_PLAYER_MISSING", "world": null}
	for entity_value in snapshot.get("entities", []):
		if not entity_value is Dictionary:
			return {"ok": false, "error": "ENTITY_VIEW_INVALID", "world": null}
		var entity := WarfireEntityState.from_dict(entity_value)
		if entity.entity_id <= 0:
			return {"ok": false, "error": "ENTITY_VIEW_INVALID", "world": null}
		world.spawn_entity(entity)
	return {"ok": true, "error": "", "world": world}
