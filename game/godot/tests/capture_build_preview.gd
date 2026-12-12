extends SceneTree


func _initialize() -> void:
	call_deferred("_capture")


func _capture() -> void:
	var scene_resource := load("res://scenes/game/Battle.tscn")
	var scene: Node = scene_resource.instantiate()
	root.add_child(scene)
	for _frame in range(5):
		await process_frame
	var controller := scene as WarfireBattleController
	controller._start_battle()
	var base: WarfireEntityState = null
	for entity_id in controller.simulation.world.entity_ids_sorted(WarfireEntityState.Kind.BUILDING):
		var building := controller.simulation.world.get_entity(entity_id)
		if building.owner_id == 1 and building.has_tag("tag.main_base"):
			base = building
			break
	if base == null:
		print("BUILD PREVIEW CAPTURE FAILED: no base")
		quit(1)
		return
	controller._handle_action("build", "building.core.barracks")
	var placement := controller.simulation._find_free_building_anchor(base.cell, "building.core.barracks", 8, 1)
	controller._on_ground_tapped(placement)
	for _frame in range(20):
		await process_frame
	await RenderingServer.frame_post_draw
	var image := root.get_texture().get_image()
	var output_dir := OS.get_environment("HOME") + "/.warfire/smoke"
	DirAccess.make_dir_recursive_absolute(output_dir)
	var path := output_dir + "/battle-build-preview.png"
	var error := image.save_png(path)
	print("BUILD_PREVIEW_CAPTURE path=%s error=%d valid=%s" % [path, error, str(controller.pending_build_valid)])
	quit(0 if error == OK else 1)
