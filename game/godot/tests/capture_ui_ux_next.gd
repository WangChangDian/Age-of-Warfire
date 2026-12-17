extends SceneTree

const AudioManager = preload("res://scripts/audio/audio_manager.gd")


class CaptureBackendTransport extends WarfireBackendTransport:
	const BASE_URL := "http://127.0.0.1:8080"
	const PLAYER_ONE := "11111111-1111-4111-8111-111111111111"
	const PLAYER_TWO := "22222222-2222-4222-8222-222222222222"
	const PLAYER_THREE := "33333333-3333-4333-8333-333333333333"
	const PLAYER_FOUR := "44444444-4444-4444-8444-444444444444"
	const CREATED_AT := "2026-12-17T08:00:00Z"
	const UPDATED_AT := "2026-12-17T08:12:30Z"

	func execute(request: Dictionary) -> Dictionary:
		var method := str(request.get("method", ""))
		var url := str(request.get("url", ""))
		var path := url.trim_prefix(BASE_URL)
		var base_path := path.get_slice("?", 0)
		if method == "POST" and base_path == "/api/v1/auth/guest":
			return _json(201, {
				"playerId": PLAYER_ONE,
				"nickname": "烽火队长",
				"accessToken": "capture-only-token",
				"expiresInSeconds": 3600,
			})
		if method == "GET" and base_path == "/api/v1/rooms":
			return _json(200, room_summaries())
		if method == "GET" and base_path == "/api/v1/profile/me":
			return _json(200, {"playerId": PLAYER_ONE, "nickname": "烽火队长"})
		if method == "GET" and base_path == "/api/v1/players/me/matches":
			return _json(200, profile_matches())
		return _json(404, {"error": "NOT_FOUND", "message": "NOT_FOUND"})

	func room_summaries() -> Array:
		return [
			{
				"id": "55555555-5555-4555-8555-000000000001",
				"roomCode": "C7K2Q9",
				"ownerPlayerId": PLAYER_TWO,
				"status": "OPEN",
				"mapId": "map.warfire_crossroads",
				"mapRevision": 1,
				"slotsPerTeam": 1,
				"maxPlayers": 2,
				"memberCount": 1,
				"createdAt": "2026-12-17T08:04:00Z",
			},
			{
				"id": "55555555-5555-4555-8555-000000000002",
				"roomCode": "F4M8X2",
				"ownerPlayerId": PLAYER_ONE,
				"status": "OPEN",
				"mapId": "map.warfire_grand_frontier",
				"mapRevision": 1,
				"slotsPerTeam": 4,
				"maxPlayers": 8,
				"memberCount": 4,
				"createdAt": "2026-12-17T08:06:00Z",
			},
		]

	func room_detail() -> Dictionary:
		return {
			"id": "55555555-5555-4555-8555-000000000002",
			"roomCode": "F4M8X2",
			"ownerPlayerId": PLAYER_ONE,
			"status": "OPEN",
			"mapId": "map.warfire_grand_frontier",
			"mapRevision": 1,
			"slotsPerTeam": 4,
			"maxPlayers": 8,
			"members": [
				{"playerId": PLAYER_ONE, "nickname": "烽火队长", "teamNo": 1, "seatNo": 1, "ready": true, "owner": true},
				{"playerId": PLAYER_TWO, "nickname": "烽火总兵", "teamNo": 2, "seatNo": 1, "ready": true, "owner": false},
				{"playerId": PLAYER_THREE, "nickname": "烽火将军", "teamNo": 1, "seatNo": 2, "ready": true, "owner": false},
				{"playerId": PLAYER_FOUR, "nickname": "烽火玩家", "teamNo": 2, "seatNo": 2, "ready": true, "owner": false},
			],
			"createdAt": "2026-12-17T08:06:00Z",
			"updatedAt": UPDATED_AT,
		}

	func profile_matches() -> Array:
		return [
			{
				"matchId": "77777777-7777-4777-8777-000000000001",
				"roomId": "88888888-8888-4888-8888-000000000001",
				"roomCode": "MATCH0001",
				"mapId": "map.warfire_crossroads",
				"mapRevision": 1,
				"mapTitle": "烽火十字路",
				"status": "ENDED",
				"createdAt": "2026-12-17T07:00:00Z",
				"startedAt": "2026-12-17T07:01:00Z",
				"endedAt": "2026-12-17T07:12:30Z",
				"teamNo": 1,
				"seatNo": 1,
				"outcome": "WIN",
				"winnerTeamId": 1,
				"replayStatus": "READY",
			},
			{
				"matchId": "77777777-7777-4777-8777-000000000002",
				"roomId": "88888888-8888-4888-8888-000000000002",
				"roomCode": "MATCH0002",
				"mapId": "map.warfire_grand_frontier",
				"mapRevision": 1,
				"mapTitle": null,
				"status": "ENDED",
				"createdAt": "2026-12-17T06:00:00Z",
				"startedAt": "2026-12-17T06:01:00Z",
				"endedAt": "2026-12-17T06:18:45Z",
				"teamNo": 2,
				"seatNo": 2,
				"outcome": "LOSS",
				"winnerTeamId": 1,
				"replayStatus": "READY",
			},
			{
				"matchId": "77777777-7777-4777-8777-000000000003",
				"roomId": "88888888-8888-4888-8888-000000000003",
				"roomCode": "MATCH0003",
				"mapId": "map.warfire_crossroads",
				"mapRevision": 1,
				"mapTitle": "烽火十字路",
				"status": "RUNNING",
				"createdAt": "2026-12-17T08:10:00Z",
				"startedAt": "2026-12-17T08:11:00Z",
				"endedAt": null,
				"teamNo": 1,
				"seatNo": 1,
				"outcome": null,
				"winnerTeamId": null,
				"replayStatus": "PENDING",
			},
		]

	func _json(status: int, payload: Variant) -> Dictionary:
		return {
			"ok": true,
			"http_status": status,
			"body": JSON.stringify(payload),
			"error_code": "",
			"message": "",
		}


func _initialize() -> void:
	call_deferred("_run")


func _run() -> void:
	var out_dir := OS.get_environment("WARFIRE_CAPTURE_OUT")
	if out_dir.is_empty():
		out_dir = OS.get_environment("HOME") + "/.warfire/smoke/ui-ux-next-20261217/screenshots"
	DirAccess.make_dir_recursive_absolute(out_dir)
	var suite := OS.get_environment("WARFIRE_CAPTURE_SUITE")
	if suite.is_empty():
		suite = "battle"
	var ok := true
	match suite:
		"boot":
			ok = await _capture_boot(out_dir)
		"battle":
			ok = await _capture_battle(out_dir)
		"art":
			ok = await _capture_art(out_dir)
		"stage5":
			ok = await _capture_stage5(out_dir)
		"batch2-stage1":
			ok = await _capture_batch2_stage1(out_dir)
		"batch2-stage2":
			ok = await _capture_batch2_stage2(out_dir)
		"batch2-stage3":
			ok = await _capture_batch2_stage3(out_dir)
		"batch3-stage1":
			ok = await _capture_batch3_stage1(out_dir)
		"batch3":
			ok = await _capture_batch3(out_dir)
		"all":
			ok = await _capture_boot(out_dir)
			if ok:
				ok = await _capture_battle(out_dir)
		_:
			push_error("Unknown capture suite: " + suite)
			ok = false
	quit(0 if ok else 1)


func _capture_boot(out_dir: String) -> bool:
	var boot_resource := load("res://scenes/boot/Boot.tscn") as PackedScene
	if boot_resource == null:
		return false
	var boot := boot_resource.instantiate()
	root.add_child(boot)
	for _frame in range(8):
		await process_frame
	if not await _save_frame(out_dir.path_join("stage1-boot-lobby.png")):
		return false
	if boot is WarfireBoot:
		(boot as WarfireBoot)._on_settings_pressed()
		await create_timer(0.25, true, false, true).timeout
		return await _save_frame(out_dir.path_join("stage2-boot-settings.png"))
	return true


func _capture_battle(out_dir: String) -> bool:
	var scene_resource := load("res://scenes/game/Battle.tscn") as PackedScene
	if scene_resource == null:
		return false
	var scene := scene_resource.instantiate()
	root.add_child(scene)
	for _frame in range(8):
		await process_frame
	var controller := scene as WarfireBattleController
	if controller == null or controller.simulation == null:
		return false
	if not await _save_frame(out_dir.path_join("stage1-battle-ready.png")):
		return false
	controller._start_battle()
	for _frame in range(4):
		await process_frame
	if not await _save_frame(out_dir.path_join("stage1-battle-main-worker-selected.png")):
		return false
	controller._on_context_action_pressed()
	for _frame in range(3):
		await process_frame
	if not await _save_frame(out_dir.path_join("stage3-battle-build-drawer.png")):
		return false
	controller.action_drawer.close_drawer()
	var base: WarfireEntityState = null
	for entity_id in controller.simulation.world.entity_ids_sorted(WarfireEntityState.Kind.BUILDING):
		var building := controller.simulation.world.get_entity(entity_id)
		if building != null and building.owner_id == 1 and building.has_tag("tag.main_base"):
			base = building
			break
	if base == null:
		return false
	controller._set_selection([base.entity_id])
	for _frame in range(3):
		await process_frame
	if not await _save_frame(out_dir.path_join("stage1-battle-building-selected.png")):
		return false
	controller._on_context_action_pressed()
	for _frame in range(3):
		await process_frame
	if not await _save_frame(out_dir.path_join("stage3-battle-building-drawer.png")):
		return false
	controller.action_drawer.close_drawer()
	var unit_id := controller.simulation.spawn_unit(1, "unit.core.swordsman", base.cell + Vector2i(5, 0))
	controller._set_selection([unit_id])
	for _frame in range(3):
		await process_frame
	if not await _save_frame(out_dir.path_join("stage1-battle-unit-selected.png")):
		return false
	controller._on_context_action_pressed()
	for _frame in range(3):
		await process_frame
	if not await _save_frame(out_dir.path_join("stage3-battle-unit-drawer.png")):
		return false
	controller.action_drawer.close_drawer()
	var worker_ids: Array[int] = []
	for entity_id in controller.simulation.world.entity_ids_sorted(WarfireEntityState.Kind.UNIT):
		var unit := controller.simulation.world.get_entity(entity_id)
		if unit != null and unit.owner_id == 1 and unit.has_tag("tag.worker"):
			worker_ids.append(entity_id)
	controller._set_selection(worker_ids)
	controller._toggle_minimap_collapsed()
	for _frame in range(4):
		await process_frame
	return await _save_frame(out_dir.path_join("stage1-battle-minimap-collapsed.png"))


func _save_frame(path: String) -> bool:
	for _frame in range(2):
		await process_frame
	await RenderingServer.frame_post_draw
	var image := root.get_texture().get_image()
	if image == null:
		return false
	var error := image.save_png(path)
	print("WARFIRE_UI_CAPTURE path=%s size=%s error=%d" % [path, str(image.get_size()), error])
	return error == OK


func _capture_art(out_dir: String) -> bool:
	var scene_resource := load("res://scenes/game/Battle.tscn") as PackedScene
	if scene_resource == null:
		return false
	var scene := scene_resource.instantiate()
	root.add_child(scene)
	for _frame in range(12):
		await process_frame
	var controller := scene as WarfireBattleController
	if controller == null or controller.battlefield == null:
		return false
	controller._start_battle()
	controller.set_process(false)
	controller.team_observation = null
	controller.battlefield.set_team_observation(null)
	controller.battlefield.art_quality_override = "high"
	for _frame in range(30):
		await process_frame
		if controller.battlefield._terrain_texture != null or controller.battlefield._terrain_failed:
			break
	var view = controller.battlefield
	view.camera_center = view.projection.cell_to_local(Vector2(10.0, 10.0))
	view._clamp_camera()
	view.zoom = 1.75
	view.queue_redraw()
	for _frame in range(4):
		await process_frame
	if not await _save_frame(out_dir.path_join("stage4-art-near.png")):
		return false
	view.zoom = 1.15
	view.queue_redraw()
	for _frame in range(4):
		await process_frame
	if not await _save_frame(out_dir.path_join("stage4-art-standard.png")):
		return false
	var started := Time.get_ticks_usec()
	for _frame in range(60):
		await process_frame
	var frame_avg_ms := float(Time.get_ticks_usec() - started) / 1000.0 / 60.0
	view.zoom = maxf(view.min_zoom * 1.05, 0.05)
	view.camera_center = view.projection.cell_to_local(Vector2(24.0, 24.0))
	view._clamp_camera()
	view.queue_redraw()
	for _frame in range(4):
		await process_frame
	if not await _save_frame(out_dir.path_join("stage4-art-far.png")):
		return false
	var metrics: Dictionary = view.get_art_metrics()
	print("WARFIRE_ART_METRICS quality=%s catalog_ready=%s catalog_us=%d terrain_build_us=%d frames=%d map_cells=%d frame_avg_ms=%.3f frame_avg_fps=%.1f" % [
		str(metrics.get("quality", "")),
		str(metrics.get("catalog_ready", false)),
		int(metrics.get("catalog_load_usec", 0)),
		int(metrics.get("terrain_build_usec", 0)),
		int(metrics.get("atlas_frames", 0)),
		int(metrics.get("map_cells", 0)),
		frame_avg_ms,
		1000.0 / maxf(0.001, frame_avg_ms),
	])
	return true


func _capture_stage5(out_dir: String) -> bool:
	var scene_resource := load("res://scenes/game/Battle.tscn") as PackedScene
	if scene_resource == null:
		return false
	var scene := scene_resource.instantiate()
	root.add_child(scene)
	for _frame in range(12):
		await process_frame
	var controller := scene as WarfireBattleController
	if controller == null or controller.battlefield == null or controller.simulation == null:
		return false
	controller._start_battle()
	controller.set_process(false)
	_clear_fog_for_capture(controller)
	controller.battlefield.art_quality_override = "high"
	for _frame in range(30):
		await process_frame
		if controller.battlefield._terrain_texture != null or controller.battlefield._terrain_failed:
			break
	var view = controller.battlefield
	var base: WarfireEntityState = null
	for entity_id in controller.simulation.world.entity_ids_sorted(WarfireEntityState.Kind.BUILDING):
		var entity := controller.simulation.world.get_entity(entity_id)
		if entity != null and entity.owner_id == 1 and entity.has_tag("tag.main_base"):
			base = entity
			break
	if base == null:
		return false
	view.camera_center = view.projection.cell_to_local(Vector2(10.0, 10.5))
	view._clamp_camera()
	view.zoom = 1.15
	view.queue_redraw()
	await _save_frame(out_dir.path_join("stage5-terrain-resources.png"))

	var house_cell := _staged_building_cell(controller, base.cell, "building.core.house", Vector2i(-2, 8))
	var barracks_cell := _staged_building_cell(controller, base.cell, "building.core.barracks", Vector2i(8, -2))
	if house_cell == WarfireSimulationRunner.INVALID_CELL or barracks_cell == WarfireSimulationRunner.INVALID_CELL:
		return false
	var house_id := 0
	var barracks_id := 0
	house_id = controller.simulation.spawn_building(1, "building.core.house", house_cell, true)
	barracks_id = controller.simulation.spawn_building(1, "building.core.barracks", barracks_cell, true)
	var worker_cell := _staged_unit_cell(controller, base.cell + Vector2i(2, 10), base.cell, 10)
	var sword_cell := _staged_unit_cell(controller, base.cell + Vector2i(5, 7), base.cell, 12)
	var archer_cell := _staged_unit_cell(controller, base.cell + Vector2i(8, 4), base.cell, 14)
	if worker_cell == WarfireSimulationRunner.INVALID_CELL or sword_cell == WarfireSimulationRunner.INVALID_CELL or archer_cell == WarfireSimulationRunner.INVALID_CELL:
		return false
	var worker_id := controller.simulation.spawn_unit(1, "unit.core.villager", worker_cell)
	var sword_id := controller.simulation.spawn_unit(1, "unit.core.swordsman", sword_cell)
	var archer_id := controller.simulation.spawn_unit(1, "unit.core.archer", archer_cell)
	if house_id == 0 or barracks_id == 0 or worker_id == 0 or sword_id == 0 or archer_id == 0:
		return false
	_clear_fog_for_capture(controller)
	var staged_cells: Array[Vector2i] = [house_cell, barracks_cell, base.cell, worker_cell, sword_cell, archer_cell]
	var staged_center := _staged_camera_center(controller, staged_cells) + Vector2(0.0, -10.0)
	view.zoom = 1.3
	view.camera_center = staged_center
	view._clamp_camera()
	controller._set_selection([worker_id, sword_id, archer_id])
	view.queue_redraw()
	await _save_frame(out_dir.path_join("stage5-buildings-units.png"))

	var house := controller.simulation.world.get_entity(house_id) if house_id != 0 else null
	var barracks := controller.simulation.world.get_entity(barracks_id) if barracks_id != 0 else null
	if house != null:
		house.hp = maxi(1, int(house.max_hp * 0.35))
	if barracks != null:
		barracks.complete = false
		barracks.construction_progress_ticks = int(barracks.construction_time_ticks * 0.45)
	controller._set_selection([])
	view.queue_redraw()
	await _save_frame(out_dir.path_join("stage5-building-states.png"))
	if house != null:
		house.hp = house.max_hp
	if barracks != null:
		barracks.complete = true
		barracks.construction_progress_ticks = barracks.construction_time_ticks

	controller._set_selection([sword_id, archer_id])
	var attack_move_cell := sword_cell + Vector2i(0, 3)
	if _cell_blocked_for_stage(controller, attack_move_cell):
		attack_move_cell = _find_empty_cell(controller, sword_cell, 2)
	controller._issue_attack_move(attack_move_cell)
	view.queue_redraw()
	await _save_frame(out_dir.path_join("stage5-selection-command.png"))
	controller._on_context_action_pressed()
	await _save_frame(out_dir.path_join("stage5-action-drawer.png"))
	controller.action_drawer.close_drawer()
	view.command_markers.clear()

	var enemy_cell := _staged_unit_cell(controller, sword_cell + Vector2i(0, 2), base.cell, 10)
	var enemy_id := controller.simulation.spawn_unit(2, "unit.core.swordsman", enemy_cell) if enemy_cell != WarfireSimulationRunner.INVALID_CELL else 0
	var combat_effect_seen := false
	if enemy_id != 0:
		var enemy := controller.simulation.world.get_entity(enemy_id)
		if enemy != null:
			enemy.hp = 15
		controller.simulation.refresh_visibility()
		controller._set_selection([sword_id, archer_id])
		controller._issue_attack(enemy_id)
		for _step in range(18):
			controller.simulation.step(10)
			controller._refresh_runtime()
			_clear_fog_for_capture(controller)
			if not controller.battlefield.attack_effects.is_empty() or not controller.battlefield.unit_death_effects.is_empty():
				combat_effect_seen = true
				break
		var sword := controller.simulation.world.get_entity(sword_id)
		var archer := controller.simulation.world.get_entity(archer_id)
		if sword != null and archer != null:
			var combat_center := _staged_camera_center(controller, [sword.cell, archer.cell, enemy_cell])
			view.zoom = 1.55
			view.camera_center = combat_center + Vector2(0.0, 2.0)
			view._clamp_camera()
			view.queue_redraw()
	await _save_frame(out_dir.path_join("stage5-combat-vfx.png"))
	view.attack_effects.clear()
	view.unit_death_effects.clear()
	view.command_markers.clear()

	var player := controller.simulation.world.get_player(1)
	for resource_id in player.resources:
		player.resources[resource_id] = 3000
	if not "tech.core.improved_tools" in player.completed_technology_ids:
		player.completed_technology_ids.append("tech.core.improved_tools")
	view.zoom = 1.3
	view.camera_center = staged_center
	view._clamp_camera()
	controller._set_selection([base.entity_id])
	controller._research("age.2")
	controller.simulation.step(650)
	controller._refresh_runtime()
	_clear_fog_for_capture(controller)
	view.queue_redraw()
	await _save_frame(out_dir.path_join("stage5-upgrade-vfx.png"))

	var metrics: Dictionary = view.get_art_metrics()
	print("WARFIRE_STAGE5_METRICS quality=%s frames=%d buildings=%d units=%d age=%s combat_vfx=%s pulse_effects=%d terrain_build_us=%d" % [
		str(metrics.get("quality", "")),
		int(metrics.get("atlas_frames", 0)),
		controller.simulation.world.entity_ids_sorted(WarfireEntityState.Kind.BUILDING).size(),
		controller.simulation.world.entity_ids_sorted(WarfireEntityState.Kind.UNIT).size(),
		str(player.age_id),
		str(combat_effect_seen),
		controller.battlefield.pulse_effects.size(),
		int(metrics.get("terrain_build_usec", 0)),
	])
	return true


func _capture_batch2_stage1(out_dir: String) -> bool:
	var scene_resource := load("res://scenes/game/Battle.tscn") as PackedScene
	if scene_resource == null:
		return false
	var scene := scene_resource.instantiate()
	root.add_child(scene)
	for _frame in range(12):
		await process_frame
	var controller := scene as WarfireBattleController
	if controller == null or controller.battlefield == null or controller.simulation == null:
		return false
	controller._start_battle()
	controller.set_process(false)
	_clear_fog_for_capture(controller)
	controller.battlefield.art_quality_override = "high"
	for _frame in range(30):
		await process_frame
		if controller.battlefield._terrain_texture != null or controller.battlefield._terrain_failed:
			break
	var view = controller.battlefield
	controller._set_selection([])

	var building_origin := Vector2i(22, 14)
	var building_layout := [
		{"definition_id": "building.core.house", "offset": Vector2i(-10, 2)},
		{"definition_id": "building.core.main_base", "offset": Vector2i(-4, -4)},
		{"definition_id": "building.core.tower", "offset": Vector2i(2, -10)},
		{"definition_id": "building.core.stable", "offset": Vector2i(-2, 10)},
		{"definition_id": "building.core.siege_workshop", "offset": Vector2i(4, 4)},
		{"definition_id": "building.core.barracks", "offset": Vector2i(10, -2)},
	]
	var staged_buildings: Dictionary = {}
	var staged_building_ids: Array[int] = []
	for entry in building_layout:
		var offset: Vector2i = entry.get("offset", Vector2i.ZERO)
		var definition_id := str(entry.get("definition_id", ""))
		var building_id := controller.simulation.spawn_building(1, definition_id, building_origin + offset, true)
		if building_id == 0:
			return false
		staged_buildings[definition_id] = building_id
		staged_building_ids.append(building_id)
	view.zoom = 1.22
	view.camera_center = view.projection.cell_to_local(Vector2(building_origin)) + Vector2(0.0, 30.0)
	view._clamp_camera()
	view.queue_redraw()
	if not await _save_frame(out_dir.path_join("batch2-stage1-buildings.png")):
		return false

	var stable_id := int(staged_buildings.get("building.core.stable", 0))
	var workshop_id := int(staged_buildings.get("building.core.siege_workshop", 0))
	var stable := controller.simulation.world.get_entity(stable_id) if stable_id != 0 else null
	var workshop := controller.simulation.world.get_entity(workshop_id) if workshop_id != 0 else null
	if stable != null:
		stable.hp = maxi(1, int(stable.max_hp * 0.35))
	if workshop != null:
		workshop.complete = false
		workshop.construction_progress_ticks = int(workshop.construction_time_ticks * 0.5)
	view.queue_redraw()
	if not await _save_frame(out_dir.path_join("batch2-stage1-building-states.png")):
		return false
	if stable != null:
		stable.hp = stable.max_hp
	if workshop != null:
		workshop.complete = true
		workshop.construction_progress_ticks = workshop.construction_time_ticks
	for building_id in staged_building_ids:
		controller.simulation.world.remove_entity(building_id)

	var unit_origin := Vector2i(24, 20)
	var unit_layout := [
		{"definition_id": "unit.core.villager", "offset": Vector2i(-11, 3)},
		{"definition_id": "unit.core.swordsman", "offset": Vector2i(-5, -3)},
		{"definition_id": "unit.core.archer", "offset": Vector2i(-1, -7)},
		{"definition_id": "unit.core.spearman", "offset": Vector2i(3, -11)},
		{"definition_id": "unit.core.light_cavalry", "offset": Vector2i(2, 6)},
		{"definition_id": "unit.core.heavy_cavalry", "offset": Vector2i(4, 4)},
		{"definition_id": "unit.core.siege_ram", "offset": Vector2i(6, 2)},
	]
	var staged_unit_ids: Array[int] = []
	for entry in unit_layout:
		var offset: Vector2i = entry.get("offset", Vector2i.ZERO)
		var definition_id := str(entry.get("definition_id", ""))
		var unit_id := controller.simulation.spawn_unit(1, definition_id, unit_origin + offset)
		if unit_id == 0:
			return false
		staged_unit_ids.append(unit_id)
	controller._set_selection([])
	view.zoom = 1.42
	view.camera_center = view.projection.cell_to_local(Vector2(unit_origin)) + Vector2(0.0, 22.0)
	view._clamp_camera()
	view.queue_redraw()
	if not await _save_frame(out_dir.path_join("batch2-stage1-units.png")):
		return false

	for unit_id in staged_unit_ids:
		var unit := controller.simulation.world.get_entity(unit_id)
		if unit != null:
			unit.order = {"type": "ATTACK"}
			unit.target_entity_id = 0
	view.unit_animation_time_override_ms = 240
	view.queue_redraw()
	if not await _save_frame(out_dir.path_join("batch2-stage1-animations.png")):
		return false
	view.unit_animation_time_override_ms = -1
	for unit_id in staged_unit_ids:
		controller.simulation.world.remove_entity(unit_id)

	var vfx_origin := Vector2i(24, 20)
	var food_cell := vfx_origin + Vector2i(-9, 3)
	var gather_worker_cell := vfx_origin + Vector2i(-7, 1)
	var construct_cell := vfx_origin + Vector2i(0, -8)
	var archer_cell := vfx_origin + Vector2i(3, 7)
	var enemy_cell := vfx_origin + Vector2i(7, 3)
	var destroyed_cell := vfx_origin + Vector2i(10, -2)
	var resource_id := _spawn_stage_resource(controller, "resource.food", food_cell)
	var gather_worker_id := controller.simulation.spawn_unit(1, "unit.core.villager", gather_worker_cell)
	var construct_building_id := controller.simulation.spawn_building(1, "building.core.tower", construct_cell, false)
	var flash_archer_id := controller.simulation.spawn_unit(1, "unit.core.archer", archer_cell)
	var flash_enemy_id := controller.simulation.spawn_unit(2, "unit.core.swordsman", enemy_cell)
	if resource_id == 0 or gather_worker_id == 0 or construct_building_id == 0 or flash_archer_id == 0 or flash_enemy_id == 0:
		return false
	var gather_worker := controller.simulation.world.get_entity(gather_worker_id)
	gather_worker.order = {"type": "GATHER"}
	gather_worker.target_entity_id = resource_id
	var construct_building := controller.simulation.world.get_entity(construct_building_id)
	construct_building.complete = false
	construct_building.construction_progress_ticks = int(construct_building.construction_time_ticks * 0.45)
	var flash_archer := controller.simulation.world.get_entity(flash_archer_id)
	var flash_enemy := controller.simulation.world.get_entity(flash_enemy_id)
	flash_archer.order = {"type": "ATTACK"}
	flash_archer.target_entity_id = flash_enemy_id
	view.add_attack_effect(flash_archer.cell, flash_enemy.cell, 1, "unit.core.archer", true)
	if not view.attack_effects.is_empty():
		view.attack_effects[-1]["life"] = 0.14
		view.attack_effects[-1]["max_life"] = 0.22
	view.add_world_pulse(destroyed_cell, "building_destroyed", 1)
	if not view.pulse_effects.is_empty():
		view.pulse_effects[-1]["life"] = 0.58
		view.pulse_effects[-1]["max_life"] = 0.75
	controller._set_selection([])
	view.zoom = 1.32
	view.camera_center = view.projection.cell_to_local(Vector2(vfx_origin)) + Vector2(0.0, 28.0)
	view._clamp_camera()
	view.queue_redraw()
	if not await _save_frame(out_dir.path_join("batch2-stage1-vfx.png")):
		return false

	var metrics: Dictionary = view.get_art_metrics()
	print("WARFIRE_BATCH2_STAGE1_METRICS quality=%s frames=%d terrain_build_us=%d buildings=%d units=%d" % [
		str(metrics.get("quality", "")),
		int(metrics.get("atlas_frames", 0)),
		int(metrics.get("terrain_build_usec", 0)),
		controller.simulation.world.entity_ids_sorted(WarfireEntityState.Kind.BUILDING).size(),
		controller.simulation.world.entity_ids_sorted(WarfireEntityState.Kind.UNIT).size(),
	])
	return true


func _capture_batch2_stage2(out_dir: String) -> bool:
	var boot_resource := load("res://scenes/boot/Boot.tscn") as PackedScene
	if boot_resource == null:
		return false
	var boot := boot_resource.instantiate()
	root.add_child(boot)
	for _frame in range(8):
		await process_frame
	if not boot is WarfireBoot:
		return false
	var lobby := boot as WarfireBoot
	lobby._on_settings_pressed()
	await create_timer(0.25, true, false, true).timeout
	if not await _save_frame(out_dir.path_join("batch2-stage2-settings.png")):
		return false
	var manifest_raw: Variant = JSON.parse_string(FileAccess.get_file_as_string("res://assets/audio/AUDIO_MANIFEST.json"))
	var loop_seconds := 0.0
	var variation_group_count := 0
	var mix_profile := ""
	if manifest_raw is Dictionary:
		var manifest := manifest_raw as Dictionary
		mix_profile = str(manifest.get("mix_profile", ""))
		variation_group_count = (manifest.get("variation_groups", {}) as Dictionary).size()
		for raw_asset in manifest.get("assets", []):
			if raw_asset is Dictionary:
				var asset := raw_asset as Dictionary
				if bool(asset.get("loop", false)):
					var duration := float(asset.get("duration_seconds", 0.0))
					if loop_seconds == 0.0 or duration < loop_seconds:
						loop_seconds = duration
	print("WARFIRE_BATCH2_STAGE2_METRICS mix_profile=%s loop_seconds=%.1f variation_groups=%d settings_subtitle=%s" % [
		mix_profile,
		loop_seconds,
		variation_group_count,
		lobby.settings_message_label.text,
	])
	lobby._close_settings()
	return true


func _capture_batch2_stage3(out_dir: String) -> bool:
	var scene_resource := load("res://scenes/game/Battle.tscn") as PackedScene
	if scene_resource == null:
		return false
	var scene := scene_resource.instantiate()
	root.add_child(scene)
	for _frame in range(12):
		await process_frame
	var controller := scene as WarfireBattleController
	if controller == null or controller.battlefield == null or controller.simulation == null:
		return false
	controller._start_battle()
	controller.set_process(false)
	_clear_fog_for_capture(controller)
	controller.battlefield.art_quality_override = "high"
	for _frame in range(30):
		await process_frame
		if controller.battlefield._terrain_texture != null or controller.battlefield._terrain_failed:
			break
	var view = controller.battlefield
	controller._set_selection([])
	view.zoom = 1.42
	var base: WarfireEntityState = null
	for entity_id in controller.simulation.world.entity_ids_sorted(WarfireEntityState.Kind.BUILDING):
		var candidate := controller.simulation.world.get_entity(entity_id)
		if candidate != null and candidate.owner_id == 1 and candidate.has_tag("tag.main_base"):
			base = candidate
			break
	if base == null:
		return false
	view.camera_center = view.projection.cell_to_local(Vector2(base.cell) + Vector2(3.0, 1.5))
	view._clamp_camera()
	view.queue_redraw()
	for _frame in range(3):
		await process_frame
	if not await _save_frame(out_dir.path_join("batch2-stage3-empty-selection.png")):
		return false
	var empty_panel_height := controller.selection_panel.offset_bottom - controller.selection_panel.offset_top

	var cluster_cell := base.cell + Vector2i(7, 2)
	var cluster_types := [
		"unit.core.villager", "unit.core.swordsman", "unit.core.archer", "unit.core.spearman",
		"unit.core.light_cavalry", "unit.core.heavy_cavalry", "unit.core.siege_ram", "unit.core.swordsman",
	]
	var cluster_ids: Array[int] = []
	for unit_index in range(16):
		var definition_id := str(cluster_types[unit_index % cluster_types.size()])
		var spawn_cell := cluster_cell + Vector2i(unit_index % 4, int(unit_index / 4))
		var unit_id := controller.simulation.spawn_unit(1, definition_id, spawn_cell)
		if unit_id == 0:
			return false
		cluster_ids.append(unit_id)
		var unit := controller.simulation.world.get_entity(unit_id)
		if unit == null:
			return false
		var offset := Vector2(-0.36 + float(unit_index % 4) * 0.24, -0.30 + float(int(unit_index / 4)) * 0.20)
		unit.pos_q = Vector2(cluster_cell) * WarfireEntityState.Q_PER_CELL + offset * WarfireEntityState.Q_PER_CELL
	view.zoom = 1.72
	view.camera_center = view.projection.cell_to_local(Vector2(cluster_cell)) + Vector2(0.0, 18.0)
	view._clamp_camera()
	view.queue_redraw()
	for _frame in range(4):
		await process_frame
	if not await _save_frame(out_dir.path_join("batch2-stage3-dense-labels.png")):
		return false
	var label_metrics: Dictionary = view.get_label_metrics()
	print("WARFIRE_BATCH2_STAGE3_METRICS empty_panel_height=%.1f label_candidates=%d labels_drawn=%d max_labels=%d viewport=%s cluster_units=%d" % [
		empty_panel_height,
		int(label_metrics.get("candidates", 0)),
		int(label_metrics.get("drawn", 0)),
		int(label_metrics.get("max_labels", 0)),
		str(view.size),
		cluster_ids.size(),
	])
	return true


func _spawn_stage_resource(controller: WarfireBattleController, definition_id: String, cell: Vector2i) -> int:
	var definition: Dictionary = controller.simulation.registry.resources.get(definition_id, {})
	if definition.is_empty():
		return 0
	var entity := WarfireEntityState.new()
	entity.definition_id = definition_id
	entity.kind = WarfireEntityState.Kind.RESOURCE
	entity.cell = cell
	entity.pos_q = cell * WarfireEntityState.Q_PER_CELL
	entity.max_hp = 1
	entity.hp = 1
	entity.resource_amount = 1200
	for tag in definition.get("tags", []):
		entity.tags.append(str(tag))
	return controller.simulation.world.spawn_entity(entity)


func _staged_building_cell(controller: WarfireBattleController, origin: Vector2i, building_id: String, preferred_offset: Vector2i) -> Vector2i:
	var offsets: Array[Vector2i] = [
		preferred_offset,
		preferred_offset + Vector2i(-1, 1),
		preferred_offset + Vector2i(1, -1),
		preferred_offset + Vector2i(-2, 0),
		preferred_offset + Vector2i(2, 0),
	]
	for offset in offsets:
		var candidate := origin + offset
		if controller.simulation._building_placement_error(building_id, candidate, 1).is_empty():
			return candidate
	return controller.simulation._find_free_building_anchor(origin, building_id, 14, 1)


func _staged_unit_cell(controller: WarfireBattleController, preferred: Vector2i, fallback_origin: Vector2i, fallback_radius: int) -> Vector2i:
	if not _cell_blocked_for_stage(controller, preferred):
		return preferred
	return _find_empty_cell(controller, fallback_origin, fallback_radius)


func _cell_blocked_for_stage(controller: WarfireBattleController, cell: Vector2i) -> bool:
	if not controller.simulation.map_state.is_static_walkable(cell):
		return true
	for entity_id in controller.simulation.world.entity_ids_sorted():
		var entity := controller.simulation.world.get_entity(entity_id)
		if entity == null:
			continue
		if entity.cell == cell:
			return true
		if entity.kind == WarfireEntityState.Kind.BUILDING:
			var definition: Dictionary = controller.simulation.registry.buildings.get(entity.definition_id, {})
			var footprint: Array = definition.get("footprint_cells", [1, 1])
			for occupied_cell in controller.simulation.map_state.footprint_cells(entity.cell, Vector2i(int(footprint[0]), int(footprint[1]))):
				if occupied_cell == cell:
					return true
	return false


func _staged_camera_center(controller: WarfireBattleController, cells: Array) -> Vector2:
	if cells.is_empty():
		return Vector2.ZERO
	var total := Vector2.ZERO
	for cell_value in cells:
		var cell: Vector2i = cell_value
		total += controller.battlefield.projection.cell_to_local(Vector2(cell))
	return total / float(cells.size())


func _screen_grid_span(columns: int, rows: int, column_step: int, row_step: int) -> int:
	return (columns - 1) * column_step + (rows - 1) * row_step + 1


func _screen_grid_cell(origin: Vector2i, column: int, row: int, columns: int, column_step: int, row_step: int) -> Vector2i:
	return origin + Vector2i(
		column * column_step + row * row_step,
		(columns - 1) * column_step - column * column_step + row * row_step
	)



func _capture_batch3(out_dir: String) -> bool:
	var boot_resource := load("res://scenes/boot/Boot.tscn") as PackedScene
	if boot_resource == null:
		return false
	var boot := boot_resource.instantiate()
	root.add_child(boot)
	for _frame in range(8):
		await process_frame
	await create_timer(0.2, true, false, true).timeout
	if not boot is WarfireBoot:
		return false
	var lobby := boot as WarfireBoot
	if not await _save_frame(out_dir.path_join("batch3-boot-lobby.png")):
		return false

	var transport := CaptureBackendTransport.new()
	var client := WarfireBackendClient.new()
	client.name = "CaptureBackendClient"
	client.session_path = "user://capture_online_session.json"
	client.add_child(transport)
	var configured := client.configure({"configured": true, "base_url": CaptureBackendTransport.BASE_URL}, transport)
	if not bool(configured.get("ok", false)):
		return false
	client.session.player_id = CaptureBackendTransport.PLAYER_ONE
	client.session.nickname = "烽火队长"
	client.session.access_token = "capture-only-token"
	boot.add_child(client)
	lobby.attach_backend_client(client)
	lobby._open_online_lobby()
	await create_timer(0.35, true, false, true).timeout
	var panel := lobby.online_lobby_overlay
	if panel == null or not panel._ui_built:
		return false
	panel._stop_poll_timer()
	panel._apply_room_list(transport.room_summaries())
	panel._show_browser_view()
	panel._set_feedback("", false)
	await create_timer(0.25, true, false, true).timeout
	if not await _save_frame(out_dir.path_join("batch3-online-lobby.png")):
		return false

	panel._apply_room(transport.room_detail())
	await create_timer(0.25, true, false, true).timeout
	if not await _save_frame(out_dir.path_join("batch3-online-room.png")):
		return false

	panel._stop_poll_timer()
	panel.current_room = {}
	panel._show_profile_view()
	panel._refresh_profile_identity(true)
	panel._apply_profile_matches(transport.profile_matches())
	await create_timer(0.25, true, false, true).timeout
	if not await _save_frame(out_dir.path_join("batch3-online-profile.png")):
		return false

	lobby._close_online_lobby()
	await process_frame
	boot.queue_free()
	await process_frame
	await process_frame
	AudioManager.stop_all_loops()

	var scene_resource := load("res://scenes/game/Battle.tscn") as PackedScene
	if scene_resource == null:
		return false
	var scene := scene_resource.instantiate()
	root.add_child(scene)
	for _frame in range(12):
		await process_frame
	await create_timer(0.25, true, false, true).timeout
	var controller := scene as WarfireBattleController
	if controller == null or controller.battlefield == null or controller.simulation == null:
		return false
	if not await _save_frame(out_dir.path_join("batch3-battle-ready.png")):
		return false

	controller._start_battle()
	controller.set_process(false)
	_clear_fog_for_capture(controller)
	var view = controller.battlefield
	view.art_quality_override = "high"
	for _frame in range(30):
		await process_frame
		if view._terrain_texture != null or view._terrain_failed:
			break
	var base: WarfireEntityState = _find_main_base_for_capture(controller)
	if base == null:
		return false
	controller._set_selection([])
	view.zoom = 1.30
	view.camera_center = view.projection.cell_to_local(Vector2(base.cell) + Vector2(1.5, 1.0))
	view._clamp_camera()
	view.queue_redraw()
	if not await _save_frame(out_dir.path_join("batch3-battle-hud.png")):
		return false

	var sword_cell := _staged_unit_cell(controller, base.cell + Vector2i(4, 2), base.cell, 5)
	var sword_id := controller.simulation.spawn_unit(1, "unit.core.swordsman", sword_cell)
	if sword_id <= 0:
		return false
	controller._set_selection([sword_id])
	view.zoom = 1.62
	view.camera_center = view.projection.cell_to_local(Vector2(sword_cell) + Vector2(0.0, 0.5))
	view._clamp_camera()
	view.queue_redraw()
	if not await _save_frame(out_dir.path_join("batch3-battle-selection.png")):
		return false

	controller._select_initial_workers()
	view.zoom = 1.34
	view.camera_center = view.projection.cell_to_local(Vector2(base.cell) + Vector2(1.0, 1.0))
	view._clamp_camera()
	controller._on_context_action_pressed()
	await create_timer(0.25, true, false, true).timeout
	if not await _save_frame(out_dir.path_join("batch3-battle-action-drawer.png")):
		return false
	if controller.action_drawer != null and controller.action_drawer.is_open():
		controller.action_drawer.close_drawer()
	await process_frame

	var cluster_origin := base.cell + Vector2i(6, 3)
	var cluster_ids: Array[int] = []
	var cluster_cells: Array[Vector2i] = []
	for cluster_index in range(8):
		var cluster_cell := _find_empty_cell(controller, cluster_origin, 2)
		if cluster_cell == WarfireSimulationRunner.INVALID_CELL:
			break
		var cluster_unit_id := controller.simulation.spawn_unit(1, "unit.core.swordsman", cluster_cell)
		if cluster_unit_id > 0:
			cluster_ids.append(cluster_unit_id)
			cluster_cells.append(cluster_cell)
	if cluster_ids.size() < 4:
		return false
	controller._set_selection(cluster_ids)
	view.zoom = 1.72
	view.camera_center = _staged_camera_center(controller, cluster_cells) + Vector2(0.0, 12.0)
	view._clamp_camera()
	view.queue_redraw()
	if not await _save_frame(out_dir.path_join("batch3-battle-dense-labels.png")):
		return false
	var label_metrics: Dictionary = view.get_label_metrics()
	var overlap_count := _count_rect_overlaps(view._last_drawn_label_rects)
	print("WARFIRE_BATCH3_LABELS candidates=%d drawn=%d max=%d overlaps=%d cluster=%d zoom=%.2f" % [
		int(label_metrics.get("candidates", 0)),
		int(label_metrics.get("drawn", 0)),
		int(label_metrics.get("max_labels", 0)),
		overlap_count,
		cluster_ids.size(),
		view.zoom,
	])
	if overlap_count > 0:
		return false

	var metrics: Dictionary = view.get_art_metrics()
	var avg_frame_usec := await _measure_average_frame_usec(30)
	var static_memory_mb := float(Performance.get_monitor(Performance.MEMORY_STATIC)) / 1048576.0
	var dimensions: Variant = metrics.get("atlas_dimensions", Vector2i.ZERO)
	var dimensions_array: Array[int] = [0, 0]
	if dimensions is Vector2i:
		dimensions_array = [int((dimensions as Vector2i).x), int((dimensions as Vector2i).y)]
	var window_size := DisplayServer.window_get_size()
	var perf := {
		"viewport": [int(window_size.x), int(window_size.y)],
		"quality": str(metrics.get("quality", "")),
		"catalog_load_usec": int(metrics.get("catalog_load_usec", 0)),
		"terrain_build_usec": int(metrics.get("terrain_build_usec", 0)),
		"terrain_texture_ready": bool(metrics.get("terrain_texture_ready", false)),
		"atlas_frames": int(metrics.get("atlas_frames", 0)),
		"atlas_dimensions": dimensions_array,
		"atlas_uncompressed_bytes_estimate": int(metrics.get("atlas_uncompressed_bytes_estimate", 0)),
		"unit_animation_redraw_interval_usec": int(metrics.get("unit_animation_redraw_interval_usec", 0)),
		"visible_animated_units": int(metrics.get("visible_animated_units", 0)),
		"vfx_art_assets_enabled": bool(metrics.get("vfx_art_assets_enabled", false)),
		"vfx_motion_enabled": bool(metrics.get("vfx_motion_enabled", false)),
		"average_frame_usec": avg_frame_usec,
		"average_frame_ms": snappedf(float(avg_frame_usec) / 1000.0, 0.01),
		"static_memory_mb": snappedf(static_memory_mb, 0.01),
		"label_candidates": int(label_metrics.get("candidates", 0)),
		"label_drawn": int(label_metrics.get("drawn", 0)),
		"label_overlaps": overlap_count,
	}
	var metrics_file := FileAccess.open(out_dir.path_join("batch3-metrics.json"), FileAccess.WRITE)
	if metrics_file == null:
		return false
	metrics_file.store_string(JSON.stringify(perf, "", true))
	metrics_file.close()
	print("WARFIRE_BATCH3_METRICS " + JSON.stringify(perf))

	controller._set_selection([])
	view.zoom = 1.30
	view.camera_center = view.projection.cell_to_local(Vector2(base.cell) + Vector2(1.0, 1.0))
	view._clamp_camera()
	controller.simulation.world.tick = 2468
	controller.simulation.world.winner_team_id = 1
	controller.simulation.world.match_end_reason = "BASE_DESTROYED"
	controller.simulation.world.match_phase = "ENDED"
	controller._show_match_end()
	await create_timer(0.3, true, false, true).timeout
	if not await _save_frame(out_dir.path_join("batch3-battle-result.png")):
		return false

	scene.queue_free()
	await process_frame
	await process_frame
	AudioManager.stop_all_loops()
	if not _write_capture_replay_fixture():
		return false
	var replay_resource := load("res://scenes/game/Replay.tscn") as PackedScene
	if replay_resource == null:
		return false
	var replay_scene := replay_resource.instantiate()
	root.add_child(replay_scene)
	for _frame in range(12):
		await process_frame
	await create_timer(0.25, true, false, true).timeout
	var replay := replay_scene as WarfireReplayController
	if replay == null or replay.playback == null:
		return false
	var midpoint := int(replay.playback.max_tick / 2)
	var seek_errors := replay.playback.seek_to_tick(midpoint)
	if not seek_errors.is_empty():
		return false
	replay._sync_simulation()
	replay._refresh()
	for _frame in range(4):
		await process_frame
	if not await _save_frame(out_dir.path_join("batch3-replay.png")):
		return false
	replay_scene.queue_free()
	await process_frame
	return true


func _find_main_base_for_capture(controller: WarfireBattleController) -> WarfireEntityState:
	for entity_id in controller.simulation.world.entity_ids_sorted(WarfireEntityState.Kind.BUILDING):
		var entity := controller.simulation.world.get_entity(entity_id)
		if entity != null and entity.owner_id == 1 and entity.has_tag("tag.main_base"):
			return entity
	return null


func _count_rect_overlaps(rects: Array[Rect2]) -> int:
	var overlaps := 0
	for first_index in range(rects.size()):
		for second_index in range(first_index + 1, rects.size()):
			if rects[first_index].intersects(rects[second_index]):
				overlaps += 1
	return overlaps


func _measure_average_frame_usec(frame_count: int) -> int:
	var started := Time.get_ticks_usec()
	for _frame in range(maxi(1, frame_count)):
		await process_frame
	return maxi(1, int(round(float(Time.get_ticks_usec() - started) / float(maxi(1, frame_count)))))


func _write_capture_replay_fixture() -> bool:
	var registry := WarfireContentRegistry.new()
	var errors := registry.load_pack("res://data/content_packs/core.base/manifest.json")
	if not errors.is_empty():
		return false
	var source := WarfireSimulationRunner.new()
	var specs := [
		{"player_id": 1, "team_id": 1, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team1.slot1", "team_slot": 1},
		{"player_id": 2, "team_id": 2, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team2.slot1", "team_slot": 1},
	]
	errors = source.start_match(registry, "map.warfire_crossroads", specs, 20261217)
	if not errors.is_empty():
		return false
	var worker_id := 0
	for entity_id in source.world.entity_ids_sorted(WarfireEntityState.Kind.UNIT):
		var entity := source.world.get_entity(entity_id)
		if entity.owner_id == 1 and entity.has_tag("tag.worker"):
			worker_id = entity.entity_id
			break
	if worker_id <= 0:
		return false
	var moved := source.submit_command(1, "MOVE", {"unit_ids": [worker_id], "target_cell": [18, 18]})
	if not bool(moved.get("accepted", false)):
		return false
	source.step(80)
	source.replay_recorder.record_checkpoint(source.world, "after_move")
	source.step(80)
	var replay_file := FileAccess.open("user://local_match_replay.json", FileAccess.WRITE)
	if replay_file == null:
		return false
	replay_file.store_string(JSON.stringify(source.replay_recorder.to_dict(), "", true))
	replay_file.close()
	return true


func _capture_batch3_stage1(out_dir: String) -> bool:
	var map_specs := [
		{"map_id": "map.warfire_crossroads", "slug": "crossroads"},
		{"map_id": "map.warfire_grand_frontier", "slug": "frontier"},
	]
	for map_spec in map_specs:
		var map_id := str(map_spec.get("map_id", ""))
		var slug := str(map_spec.get("slug", "map"))
		OS.set_environment("WARFIRE_DEBUG_MAP", map_id)
		var scene_resource := load("res://scenes/game/Battle.tscn") as PackedScene
		if scene_resource == null:
			return false
		var scene := scene_resource.instantiate()
		root.add_child(scene)
		for _frame in range(12):
			await process_frame
		var controller := scene as WarfireBattleController
		if controller == null or controller.battlefield == null or controller.simulation == null:
			return false
		controller._start_battle()
		controller.set_process(false)
		var view: WarfireBattlefieldView = controller.battlefield
		view.set_process(false)
		_clear_fog_for_capture(controller)
		view.art_quality_override = "high"
		for _frame in range(30):
			await process_frame
			if view._terrain_texture != null or view._terrain_failed:
				break
		var base := _find_capture_main_base(controller)
		if base == null:
			return false
		var base_cell := base.cell
		var map_size := controller.simulation.map_state.size_cells
		var theme_variant := int(view._terrain_theme_variant())
		controller._set_selection([])

		# 1) Both maps: terrain palette overview and resource cluster.
		view.zoom = 0.80 if map_size.x <= 48 else 0.66
		view.camera_center = view.projection.cell_to_local(Vector2(float(map_size.x) * 0.5, float(map_size.y) * 0.5))
		view._clamp_camera()
		view.queue_redraw()
		if not await _save_frame(out_dir.path_join("%s-terrain.png" % slug)):
			return false
		var resource_cells: Array[Vector2i] = []
		for entity_id in controller.simulation.world.entity_ids_sorted(WarfireEntityState.Kind.RESOURCE):
			var resource_entity := controller.simulation.world.get_entity(entity_id)
			if resource_entity != null and Vector2(resource_entity.cell).distance_to(Vector2(base_cell)) <= 6.5:
				resource_cells.append(resource_entity.cell)
		var resource_center: Vector2 = view.projection.cell_to_local(Vector2(base_cell))
		if not resource_cells.is_empty():
			resource_center = _staged_camera_center(controller, resource_cells)
		view.zoom = 1.08 if map_size.x <= 48 else 0.96
		view.camera_center = resource_center + Vector2(0.0, 8.0)
		view._clamp_camera()
		view.queue_redraw()
		if not await _save_frame(out_dir.path_join("%s-resources.png" % slug)):
			return false

		# 2) All six buildings in normal state, then all three states across the set.
		_clear_capture_world(controller, view)
		var building_columns := 3
		var building_rows := 2
		var building_span := _screen_grid_span(building_columns, building_rows, 4, 7)
		var building_origin := _find_open_gallery_origin(controller, Vector2i(building_span, building_span))
		var building_entries := [
			{"definition_id": "building.core.house", "column": 0, "row": 0},
			{"definition_id": "building.core.main_base", "column": 1, "row": 0},
			{"definition_id": "building.core.tower", "column": 2, "row": 0},
			{"definition_id": "building.core.stable", "column": 0, "row": 1},
			{"definition_id": "building.core.barracks", "column": 1, "row": 1},
			{"definition_id": "building.core.siege_workshop", "column": 2, "row": 1},
		]
		var building_ids: Dictionary = {}
		for entry in building_entries:
			var building_cell := _screen_grid_cell(building_origin, int(entry.get("column", 0)), int(entry.get("row", 0)), building_columns, 4, 7)
			var building_id := controller.simulation.spawn_building(1, str(entry.get("definition_id", "")), building_cell, true)
			if building_id == 0:
				return false
			building_ids[str(entry.get("definition_id", ""))] = building_id
		controller._set_selection([])
		view.zoom = 1.22
		view.camera_center = view.projection.cell_to_local(Vector2(building_origin) + Vector2(float(building_span - 1), float(building_span - 1)) * 0.5)
		view._clamp_camera()
		view.queue_redraw()
		if not await _save_frame(out_dir.path_join("%s-buildings.png" % slug)):
			return false
		var damaged_house := controller.simulation.world.get_entity(int(building_ids.get("building.core.house", 0)))
		var damaged_barracks := controller.simulation.world.get_entity(int(building_ids.get("building.core.barracks", 0)))
		var building_tower := controller.simulation.world.get_entity(int(building_ids.get("building.core.tower", 0)))
		var building_workshop := controller.simulation.world.get_entity(int(building_ids.get("building.core.siege_workshop", 0)))
		if damaged_house != null:
			damaged_house.hp = maxi(1, int(damaged_house.max_hp * 0.35))
		if damaged_barracks != null:
			damaged_barracks.hp = maxi(1, int(damaged_barracks.max_hp * 0.35))
		if building_tower != null:
			building_tower.complete = false
			building_tower.construction_progress_ticks = int(building_tower.construction_time_ticks * 0.52)
		if building_workshop != null:
			building_workshop.complete = false
			building_workshop.construction_progress_ticks = int(building_workshop.construction_time_ticks * 0.46)
		view.queue_redraw()
		if not await _save_frame(out_dir.path_join("%s-building-states.png" % slug)):
			return false

		# 3) All seven units in idle/move/attack sequences and villager gather frames.
		_clear_capture_world(controller, view)
		var unit_columns := 4
		var unit_rows := 2
		var unit_span := _screen_grid_span(unit_columns, unit_rows, 3, 5)
		var unit_origin := _find_open_gallery_origin(controller, Vector2i(unit_span, unit_span))
		var unit_entries := [
			{"definition_id": "unit.core.villager", "column": 0, "row": 0},
			{"definition_id": "unit.core.swordsman", "column": 1, "row": 0},
			{"definition_id": "unit.core.archer", "column": 2, "row": 0},
			{"definition_id": "unit.core.spearman", "column": 3, "row": 0},
			{"definition_id": "unit.core.light_cavalry", "column": 0, "row": 1},
			{"definition_id": "unit.core.heavy_cavalry", "column": 1, "row": 1},
			{"definition_id": "unit.core.siege_ram", "column": 2, "row": 1},
		]
		var unit_ids: Array[int] = []
		for entry in unit_entries:
			var unit_cell := _screen_grid_cell(unit_origin, int(entry.get("column", 0)), int(entry.get("row", 0)), unit_columns, 3, 5)
			var unit_id := controller.simulation.spawn_unit(1, str(entry.get("definition_id", "")), unit_cell)
			if unit_id == 0:
				return false
			unit_ids.append(unit_id)
		controller._set_selection([])
		view.zoom = 1.22
		view.camera_center = view.projection.cell_to_local(Vector2(unit_origin) + Vector2(float(unit_span - 1), float(unit_span - 1)) * 0.5)
		view._clamp_camera()
		view.unit_animation_time_override_ms = 0
		view.queue_redraw()
		if not await _save_frame(out_dir.path_join("%s-units-idle.png" % slug)):
			return false
		for unit_id in unit_ids:
			var unit := controller.simulation.world.get_entity(unit_id)
			if unit != null:
				unit.order = {"type": "MOVE"}
		view.unit_animation_time_override_ms = 160
		view.queue_redraw()
		if not await _save_frame(out_dir.path_join("%s-units-move.png" % slug)):
			return false
		for unit_id in unit_ids:
			var unit := controller.simulation.world.get_entity(unit_id)
			if unit != null:
				unit.order = {"type": "ATTACK"}
				unit.target_entity_id = 0
		view.unit_animation_time_override_ms = 200
		view.queue_redraw()
		if not await _save_frame(out_dir.path_join("%s-units-attack.png" % slug)):
			return false

		_clear_capture_world(controller, view)
		var gather_columns := 3
		var gather_span := _screen_grid_span(gather_columns, 1, 4, 0)
		var gather_open_origin := _find_open_gallery_origin(controller, Vector2i(gather_span + 2, gather_span + 2))
		var gather_origin := gather_open_origin + Vector2i(0, 2)
		for gather_index in range(gather_columns):
			var gather_cell := _screen_grid_cell(gather_origin, gather_index, 0, gather_columns, 4, 0)
			var gather_resource_id := _spawn_stage_resource(controller, "resource.food", gather_cell + Vector2i(2, -2))
			var gather_id := controller.simulation.spawn_unit(1, "unit.core.villager", gather_cell)
			if gather_resource_id == 0 or gather_id == 0:
				return false
			var gather_unit := controller.simulation.world.get_entity(gather_id)
			if gather_unit != null:
				gather_unit.order = {"type": "GATHER"}
				gather_unit.target_entity_id = gather_resource_id
				gather_unit.gather_carry = 1
		controller._set_selection([])
		view.zoom = 1.22
		view.camera_center = view.projection.cell_to_local(Vector2(gather_origin) + Vector2(5.0, 3.0))
		view._clamp_camera()
		for gather_phase in range(3):
			view.unit_animation_time_override_ms = gather_phase * 160
			view.queue_redraw()
			if not await _save_frame(out_dir.path_join("%s-worker-gather-%d.png" % [slug, gather_phase + 1])):
				return false
		view.unit_animation_time_override_ms = -1

		# 4) Key VFX and command feedback gallery in a spaced 5x4 screen grid.
		_clear_capture_world(controller, view)
		var vfx_columns := 5
		var vfx_rows := 4
		var vfx_span := _screen_grid_span(vfx_columns, vfx_rows, 3, 5)
		var vfx_origin := _find_open_gallery_origin(controller, Vector2i(vfx_span, vfx_span))
		var command_specs := [
			["MOVE", 0, 0], ["ATTACK", 1, 0], ["ATTACK_MOVE", 2, 0], ["REPAIR", 3, 0],
			["RALLY", 4, 0], ["BUILD", 0, 1], ["GATHER", 1, 1],
		]
		for command_spec in command_specs:
			var command_cell := _screen_grid_cell(vfx_origin, int(command_spec[1]), int(command_spec[2]), vfx_columns, 3, 5)
			view.add_command_marker(command_cell, str(command_spec[0]))
		var pulse_specs := [
			["building_completed", 2, 1], ["building_destroyed", 3, 1], ["age_researched", 4, 1],
			["tech_researched", 0, 2],
		]
		for pulse_spec in pulse_specs:
			var pulse_cell := _screen_grid_cell(vfx_origin, int(pulse_spec[1]), int(pulse_spec[2]), vfx_columns, 3, 5)
			view.add_world_pulse(pulse_cell, str(pulse_spec[0]), 1)
		var melee_from := _screen_grid_cell(vfx_origin, 1, 2, vfx_columns, 3, 5)
		var melee_to := _screen_grid_cell(vfx_origin, 2, 2, vfx_columns, 3, 5)
		view.add_attack_effect(melee_from, melee_to, 1, "unit.core.swordsman", false)
		if not view.attack_effects.is_empty():
			view.attack_effects[-1]["life"] = 0.14
			view.attack_effects[-1]["max_life"] = 0.22
		var ranged_from := _screen_grid_cell(vfx_origin, 3, 2, vfx_columns, 3, 5)
		var ranged_to := _screen_grid_cell(vfx_origin, 4, 2, vfx_columns, 3, 5)
		view.add_attack_effect(ranged_from, ranged_to, 1, "unit.core.archer", true)
		if not view.attack_effects.is_empty():
			view.attack_effects[-1]["life"] = 0.14
			view.attack_effects[-1]["max_life"] = 0.22
		var death_cell := _screen_grid_cell(vfx_origin, 2, 3, vfx_columns, 3, 5)
		view.add_unit_death_effect(death_cell, "unit.core.swordsman", 1)
		if not view.unit_death_effects.is_empty():
			view.unit_death_effects[-1]["life"] = 0.24
			view.unit_death_effects[-1]["max_life"] = 0.55
		var tower_cell := _screen_grid_cell(vfx_origin, 3, 3, vfx_columns, 3, 5)
		var tower_id := controller.simulation.spawn_building(1, "building.core.tower", tower_cell, false)
		if tower_id == 0:
			return false
		var tower := controller.simulation.world.get_entity(tower_id)
		if tower != null:
			tower.construction_progress_ticks = int(tower.construction_time_ticks * 0.55)
		var gather_worker_cell := _screen_grid_cell(vfx_origin, 0, 3, vfx_columns, 3, 5)
		var gather_resource_cell := _screen_grid_cell(vfx_origin, 1, 3, vfx_columns, 3, 5)
		var gather_resource_id := _spawn_stage_resource(controller, "resource.food", gather_resource_cell)
		var gather_worker_id := controller.simulation.spawn_unit(1, "unit.core.villager", gather_worker_cell)
		if gather_resource_id == 0 or gather_worker_id == 0:
			return false
		var gather_worker := controller.simulation.world.get_entity(gather_worker_id)
		if gather_worker != null:
			gather_worker.order = {"type": "GATHER"}
			gather_worker.target_entity_id = gather_resource_id
			gather_worker.gather_carry = 1
		controller._set_selection([])
		view.unit_animation_time_override_ms = 0
		view.zoom = 0.98
		view.camera_center = view.projection.cell_to_local(Vector2(vfx_origin) + Vector2(float(vfx_span - 1), float(vfx_span - 1)) * 0.5)
		view._clamp_camera()
		view.queue_redraw()
		if not await _save_frame(out_dir.path_join("%s-vfx.png" % slug)):
			return false

		var metrics: Dictionary = view.get_art_metrics()
		print("WARFIRE_BATCH3_STAGE1_METRICS map=%s slug=%s theme=%d frames=%d catalog_us=%d terrain_us=%d atlas=%s" % [
			map_id,
			slug,
			theme_variant,
			int(metrics.get("atlas_frames", 0)),
			int(metrics.get("catalog_load_usec", 0)),
			int(metrics.get("terrain_build_usec", 0)),
			str(metrics.get("atlas_dimensions", Vector2i.ZERO)),
		])
		OS.set_environment("WARFIRE_DEBUG_MAP", "")
		scene.queue_free()
		await process_frame
		await process_frame
	return true


func _clear_capture_world(controller: WarfireBattleController, view) -> void:
	controller._set_selection([])
	controller.simulation.world.entities.clear()
	controller.simulation.world.next_entity_id = 1
	controller.simulation.world.command_log.clear()
	controller.simulation.world.event_log.clear()
	view.command_markers.clear()
	view.attack_effects.clear()
	view.unit_death_effects.clear()
	view.pulse_effects.clear()
	view._unit_hit_until_usec.clear()
	view._visible_animated_unit_count = 0
	view.unit_animation_time_override_ms = -1


func _find_capture_main_base(controller: WarfireBattleController) -> WarfireEntityState:
	for entity_id in controller.simulation.world.entity_ids_sorted(WarfireEntityState.Kind.BUILDING):
		var entity := controller.simulation.world.get_entity(entity_id)
		if entity != null and entity.owner_id == 1 and entity.has_tag("tag.main_base"):
			return entity
	return null


func _find_open_gallery_origin(controller: WarfireBattleController, grid_size: Vector2i) -> Vector2i:
	var map_state := controller.simulation.map_state
	var map_size := map_state.size_cells
	var center := Vector2i(int(map_size.x / 2), int(map_size.y / 2))
	var max_radius := maxi(map_size.x, map_size.y)
	for radius in range(max_radius + 1):
		for dy in range(-radius, radius + 1):
			for dx in range(-radius, radius + 1):
				if maxi(absi(dx), absi(dy)) != radius:
					continue
				var origin := center - Vector2i(int(grid_size.x / 2), int(grid_size.y / 2)) + Vector2i(dx, dy)
				var open := true
				for gy in range(grid_size.y):
					for gx in range(grid_size.x):
						var cell := origin + Vector2i(gx, gy)
						if not map_state.is_inside(cell) or not map_state.is_static_walkable(cell):
							open = false
							break
					if not open:
						break
				if open:
					return origin
	return center - Vector2i(int(grid_size.x / 2), int(grid_size.y / 2))


func _clear_fog_for_capture(controller: WarfireBattleController) -> void:
	controller.team_observation = null
	controller.battlefield.set_team_observation(null)
	controller.battlefield.queue_redraw()


func _find_empty_cell(controller: WarfireBattleController, origin: Vector2i, start_radius: int) -> Vector2i:
	var map_state := controller.simulation.map_state
	for radius in range(start_radius, start_radius + 8):
		for dy in range(-radius, radius + 1):
			for dx in range(-radius, radius + 1):
				if absi(dx) != radius and absi(dy) != radius:
					continue
				var cell := origin + Vector2i(dx, dy)
				if not map_state.is_static_walkable(cell):
					continue
				var occupied := false
				for entity_id in controller.simulation.world.entity_ids_sorted():
					var entity := controller.simulation.world.get_entity(entity_id)
					if entity != null and entity.cell == cell:
						occupied = true
						break
				if not occupied:
					return cell
	return WarfireSimulationRunner.INVALID_CELL
