extends SceneTree

func _initialize() -> void:
	call_deferred("run")

func run() -> void:
	var packed = load("res://sprite_acceptance.tscn")
	if packed == null:
		print("WAS_SPRITE_VERIFY_JSON ", JSON.stringify({"ok": false, "failures": ["scene load failed"]}))
		quit(1)
		return
	var scene = packed.instantiate()
	root.add_child(scene)
	await process_frame
	var result: Dictionary = await scene.run_acceptance()
	print("WAS_SPRITE_VERIFY_JSON ", JSON.stringify(result))
	quit(0 if bool(result.get("ok", false)) else 1)
