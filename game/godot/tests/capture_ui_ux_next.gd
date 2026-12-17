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
		for _frame in range(4):
			await process_frame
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
