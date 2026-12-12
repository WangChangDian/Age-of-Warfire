extends SceneTree


func _initialize() -> void:
	call_deferred("_capture")


func _capture() -> void:
	var scene_resource := load("res://scenes/game/Battle.tscn")
	var scene: Node = scene_resource.instantiate()
	root.add_child(scene)
	for _frame in range(90):
		await process_frame
	if scene is WarfireBattleController:
		var controller := scene as WarfireBattleController
		var base := controller.battlefield._find_main_base(1)
		if base != null:
			print("BATTLE_DEBUG view_size=%s camera=%s zoom=%s base_cell=%s base_screen=%s" % [
				str(controller.battlefield.size),
				str(controller.battlefield.camera_center),
				str(controller.battlefield.zoom),
				str(base.cell),
				str(controller.battlefield._screen_for_cell(base.cell)),
			])
		for entity_id in controller.simulation.world.entity_ids_sorted(WarfireEntityState.Kind.UNIT):
			var unit := controller.simulation.world.get_entity(entity_id)
			if unit.owner_id == 1:
				print("BATTLE_UNIT id=%d cell=%s screen=%s selected=%s" % [unit.entity_id, str(unit.cell), str(controller.battlefield._screen_for_entity(unit)), str(unit.entity_id in controller.selected_ids)])
	var image := root.get_texture().get_image()
	var output_dir := OS.get_environment("HOME") + "/.warfire/smoke"
	DirAccess.make_dir_recursive_absolute(output_dir)
	var path := output_dir + "/battle-viewport.png"
	var error := image.save_png(path)
	print("BATTLE_CAPTURE path=%s error=%d size=%s" % [path, error, str(image.get_size())])
	quit(0 if error == OK else 1)
