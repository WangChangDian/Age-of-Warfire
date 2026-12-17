extends SceneTree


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
