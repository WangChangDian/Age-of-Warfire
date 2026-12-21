extends Node2D

const ASSET_ROOT := "res://assets/"
const HIGH_CELL := 256
const LOW_CELL := 128

var manifest: Dictionary = {}
var team_shader: Shader = preload("res://team_tint.gdshader")
var proj: WarfireMapProjection
var out_dir: String = ""
var active_scene: Node2D
var log_lines: PackedStringArray = PackedStringArray()
var failures: Array[String] = []
var radial_shadow_texture: ImageTexture
var terrain_layer_ref: TileMapLayer

func _ready() -> void:
	call_deferred("_run")

func _parse_out_dir() -> String:
	var args := OS.get_cmdline_user_args()
	for idx in range(args.size()):
		if args[idx] == "--out-dir" and idx + 1 < args.size():
			return args[idx + 1]
		if args[idx].begins_with("--out-dir="):
			return args[idx].split("=", true, 1)[1]
	return "user://m1b_p0_screenshots"

func _log_line(text: String) -> void:
	print(text)
	log_lines.append(text)

func _fail(message: String) -> void:
	failures.append(message)
	_log_line("GODOT_PROTOTYPE_FAIL " + message)

func _write_log() -> void:
	DirAccess.make_dir_recursive_absolute(out_dir)
	var path := out_dir.path_join("godot_prototype.log")
	var f := FileAccess.open(path, FileAccess.WRITE)
	if f != null:
		f.store_string("\n".join(log_lines) + "\n")
		f.close()

func _load_json_res(path: String) -> Dictionary:
	if not FileAccess.file_exists(path):
		return {}
	var text := FileAccess.get_file_as_string(path)
	var parsed = JSON.parse_string(text)
	if typeof(parsed) != TYPE_DICTIONARY:
		return {}
	return parsed as Dictionary

func _hex_color(hex_text: String) -> Color:
	var h := hex_text.strip_edges().trim_prefix("#")
	if h.length() != 6:
		return Color.WHITE
	return Color(
		h.substr(0, 2).hex_to_int() / 255.0,
		h.substr(2, 2).hex_to_int() / 255.0,
		h.substr(4, 2).hex_to_int() / 255.0,
		1.0
	)

func _team_color(name: String) -> Color:
	var colors: Dictionary = manifest.get("team_colors", {})
	var raw = colors.get(name, "#FFFFFF")
	return _hex_color(str(raw))

func _load_texture(rel_path: String) -> Texture2D:
	var full := ASSET_ROOT + rel_path
	if rel_path == "" or not ResourceLoader.exists(full):
		_fail("missing_texture:" + full)
		return null
	var res = load(full)
	if res == null or not (res is Texture2D):
		_fail("not_texture:" + full)
		return null
	return res as Texture2D

func _make_radial_shadow_texture() -> ImageTexture:
	var size := 64
	var img := Image.create(size, size, false, Image.FORMAT_RGBA8)
	for y in range(size):
		for x in range(size):
			var nx := (float(x) + 0.5) / float(size) * 2.0 - 1.0
			var ny := (float(y) + 0.5) / float(size) * 2.0 - 1.0
			var d := sqrt(nx * nx + ny * ny)
			var a := clampf(1.0 - d, 0.0, 1.0)
			a = a * a * 0.46
			img.set_pixel(x, y, Color(0.11, 0.08, 0.055, a))
	return ImageTexture.create_from_image(img)

func _wait_frames(count: int) -> void:
	for _i in range(count):
		await get_tree().process_frame

func _set_window_size(width: int, height: int) -> void:
	var requested := Vector2i(width, height)
	get_window().size = requested
	DisplayServer.window_set_size(requested)
	await _wait_frames(3)
	var visible_size := get_viewport().get_visible_rect().size
	_log_line("WINDOW requested=%dx%d actual_viewport=%dx%d" % [width, height, int(visible_size.x), int(visible_size.y)])

func _verify_imported_assets() -> void:
	var checked := 0
	var atlas_specs: Dictionary = manifest["assets"]["villager"]["atlases"]
	for action in atlas_specs.keys():
		for tier in ["high", "low"]:
			var cell := HIGH_CELL if tier == "high" else LOW_CELL
			var frames := int(atlas_specs[action]["columns"])
			var dirs := int(atlas_specs[action]["rows"])
			for kind in ["beauty", "mask"]:
				var rel: String = str(atlas_specs[action][tier][kind])
				var tex := _load_texture(rel)
				checked += 1
				if tex != null:
					var expected := Vector2i(frames * cell, dirs * cell)
					if tex.get_size() != Vector2(expected):
						_fail("atlas_size:%s got=%s expected=%s" % [rel, str(tex.get_size()), str(expected)])
	# Touch representative runtime textures for static assets and all terrain strip.
	var terrain_atlas_path: String = str(manifest["terrain"]["atlas"]["path"])
	var terrain_tex := _load_texture(terrain_atlas_path)
	checked += 1
	if terrain_tex != null and terrain_tex.get_size() != Vector2(1280, 64):
		_fail("terrain_atlas_size:%s" % str(terrain_tex.get_size()))
	for asset_name in ["town_center", "palm_tree", "desert_shrub", "rock", "berry_bush", "gold_mine"]:
		var asset: Dictionary = manifest["assets"][asset_name]
		if asset.has("sprite"):
			if _load_texture(str(asset["sprite"]["path"])) != null:
				checked += 1
		if asset.has("mask"):
			if _load_texture(str(asset["mask"]["path"])) != null:
				checked += 1
		if asset.has("layers"):
			for layer_name in asset["layers"].keys():
				if _load_texture(str(asset["layers"][layer_name]["path"])) != null:
					checked += 1
	var frame0: Dictionary = manifest["assets"]["villager"]["runtime_frames"]["idle"]["N"][0]
	if _load_texture(str(frame0["texture"])) != null:
		checked += 1
	if _load_texture(str(frame0["mask_texture"])) != null:
		checked += 1
	_log_line("ASSET_IMPORT_LOAD_CHECK ok=%s checked=%d failures=%d" % [str(failures.is_empty()), checked, failures.size()])

func _prepare_scene(background: Color) -> void:
	if active_scene != null:
		active_scene.queue_free()
		await get_tree().process_frame
	active_scene = Node2D.new()
	active_scene.name = "ActivePrototypeScene"
	add_child(active_scene)
	if background.a > 0.0:
		var bg_layer := CanvasLayer.new()
		bg_layer.layer = -20
		active_scene.add_child(bg_layer)
		var bg_rect := ColorRect.new()
		bg_rect.color = background
		bg_rect.position = Vector2.ZERO
		bg_rect.size = get_viewport().get_visible_rect().size
		bg_rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
		bg_layer.add_child(bg_rect)

func _make_ui_layer() -> CanvasLayer:
	var ui := CanvasLayer.new()
	ui.layer = 20
	active_scene.add_child(ui)
	return ui

func _add_text_panel(ui: CanvasLayer, text: String, pos: Vector2, size: Vector2, font_size: int = 18, text_color: Color = Color(0.96, 0.90, 0.76), bg: Color = Color(0.045, 0.06, 0.07, 0.86)) -> ColorRect:
	var panel := ColorRect.new()
	panel.color = bg
	panel.position = pos
	panel.size = size
	panel.mouse_filter = Control.MOUSE_FILTER_IGNORE
	ui.add_child(panel)
	var label := Label.new()
	label.text = text
	label.position = Vector2(12, 8)
	label.size = size - Vector2(24, 16)
	label.add_theme_font_size_override("font_size", font_size)
	label.add_theme_color_override("font_color", text_color)
	label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	label.mouse_filter = Control.MOUSE_FILTER_IGNORE
	panel.add_child(label)
	return panel

func _add_small_label(ui: CanvasLayer, text: String, pos: Vector2, size: Vector2, font_size: int = 16, text_color: Color = Color(0.94, 0.90, 0.78)) -> void:
	var label := Label.new()
	label.text = text
	label.position = pos
	label.size = size
	label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	label.add_theme_font_size_override("font_size", font_size)
	label.add_theme_color_override("font_color", text_color)
	ui.add_child(label)

func _make_sprite(rel_path: String, anchor: Vector2, pos: Vector2, scale: Vector2 = Vector2.ONE, mask_rel: String = "", team_color: Color = Color.WHITE, filter_mode: int = CanvasItem.TEXTURE_FILTER_LINEAR) -> Sprite2D:
	var tex := _load_texture(rel_path)
	if tex == null:
		return null
	var sprite := Sprite2D.new()
	sprite.texture = tex
	sprite.centered = false
	sprite.offset = -anchor
	sprite.position = pos
	sprite.scale = scale
	sprite.texture_filter = filter_mode
	if mask_rel != "":
		var mask_tex := _load_texture(mask_rel)
		if mask_tex != null:
			var mat := ShaderMaterial.new()
			mat.shader = team_shader
			mat.set_shader_parameter("mask_texture", mask_tex)
			mat.set_shader_parameter("team_color", team_color)
			sprite.material = mat
	return sprite

func _add_soft_shadow(shadows_parent: Node2D, pos: Vector2, scale: Vector2, opacity: float = 0.90, rotation_rad: float = 0.0) -> void:
	var sprite := Sprite2D.new()
	sprite.texture = radial_shadow_texture
	sprite.centered = true
	sprite.position = pos + Vector2(0, 2)
	sprite.scale = scale
	sprite.rotation = rotation_rad
	sprite.modulate = Color(1, 1, 1, opacity)
	sprite.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR
	shadows_parent.add_child(sprite)

func _add_selection_ring(shadows_parent: Node2D, pos: Vector2, radius_cells: float, color: Color, width: float = 2.4) -> Line2D:
	var pts := PackedVector2Array()
	for idx in range(33):
		var a := TAU * float(idx) / 32.0
		var du := cos(a) * radius_cells
		var dv := sin(a) * radius_cells
		pts.append(Vector2((du - dv) * 64.0, (du + dv) * 32.0))
	var line := Line2D.new()
	line.points = pts
	line.closed = true
	line.width = width
	line.default_color = color
	line.antialiased = true
	line.position = pos
	shadows_parent.add_child(line)
	return line

func _terrain_tile_name(i: int, j: int) -> String:
	if j <= -4:
		var idx := ((i * 5 + j * 3) % 3 + 3) % 3
		return ["grass_00", "grass_01", "grass_02"][idx]
	if j == -3:
		return "sand_grass_transition"
	if j <= 1:
		var idx := ((i * 2 + j) % 3 + 3) % 3
		return ["sand_00", "sand_01", "sand_02"][idx]
	if j == 2:
		return "sand_water_transition"
	var idx := ((i * 3 + j) % 2 + 2) % 2
	return ["shallow_water_00", "shallow_water_01"][idx]

func _build_tilemap(world_root: Node2D) -> TileMapLayer:
	var terrain: Dictionary = manifest["terrain"]
	var order: Array = terrain["tile_order"]
	var atlas_path: String = str(terrain["atlas"]["path"])
	var atlas_tex := _load_texture(atlas_path)
	var tile_set := TileSet.new()
	tile_set.tile_shape = TileSet.TILE_SHAPE_ISOMETRIC
	tile_set.tile_layout = TileSet.TILE_LAYOUT_DIAMOND_DOWN
	tile_set.tile_size = Vector2i(128, 64)
	var source := TileSetAtlasSource.new()
	source.texture = atlas_tex
	source.texture_region_size = Vector2i(128, 64)
	for idx in range(order.size()):
		source.create_tile(Vector2i(idx, 0))
	tile_set.add_source(source, 0)
	var layer := TileMapLayer.new()
	layer.name = "Terrain_TileMapLayer"
	layer.tile_set = tile_set
	layer.position = Vector2(-64, -32)
	layer.z_index = -10
	layer.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR
	world_root.add_child(layer)
	for i in range(-11, 12):
		for j in range(-11, 12):
			var tile_name := _terrain_tile_name(i, j)
			var idx := order.find(tile_name)
			if idx < 0:
				_fail("terrain_atlas_tile_missing:" + tile_name)
				continue
			layer.set_cell(Vector2i(i, j), 0, Vector2i(idx, 0))
	return layer

func _make_world_layers(world_root: Node2D) -> Dictionary:
	var shadows := Node2D.new()
	shadows.name = "Shadows_And_Anchors"
	shadows.z_index = -5
	world_root.add_child(shadows)
	var ysort := Node2D.new()
	ysort.name = "World_YSort"
	ysort.y_sort_enabled = true
	ysort.z_index = 0
	world_root.add_child(ysort)
	return {"shadows": shadows, "ysort": ysort}

func _palm_anchor() -> Vector2:
	var a: Array = manifest["assets"]["palm_tree"]["anchor_px"]
	return Vector2(float(a[0]), float(a[1]))

func _add_palm(ysort: Node2D, shadows: Node2D, pos: Vector2, scale_factor: float = 1.0) -> void:
	var layers: Dictionary = manifest["assets"]["palm_tree"]["layers"]
	var anchor := _palm_anchor()
	var sc := Vector2(scale_factor, scale_factor)
	var trunk := _make_sprite(str(layers["trunk"]["path"]), anchor, pos, sc)
	var canopy := _make_sprite(str(layers["canopy"]["path"]), anchor, pos, sc)
	if trunk != null:
		ysort.add_child(trunk)
	if canopy != null:
		ysort.add_child(canopy)
	var shadow := _make_sprite(str(layers["shadow"]["path"]), anchor, pos, sc)
	if shadow != null:
		shadows.add_child(shadow)

func _add_town_center(ysort: Node2D, shadows: Node2D, pos: Vector2, team_color: Color, scale_factor: float = 1.0) -> void:
	var a: Array = manifest["assets"]["town_center"]["anchor_px"]
	var anchor := Vector2(float(a[0]), float(a[1]))
	var sprite := _make_sprite(
		str(manifest["assets"]["town_center"]["sprite"]["path"]),
		anchor,
		pos,
		Vector2(scale_factor, scale_factor),
		str(manifest["assets"]["town_center"]["mask"]["path"]),
		team_color
	)
	if sprite != null:
		ysort.add_child(sprite)
	_add_soft_shadow(shadows, pos + Vector2(0, 3), Vector2(5.8, 3.0) * scale_factor, 0.78)

func _add_env_asset(ysort: Node2D, shadows: Node2D, asset_name: String, pos: Vector2, scale_factor: float = 1.0) -> void:
	var asset: Dictionary = manifest["assets"][asset_name]
	var a: Array = asset["anchor_px"]
	var anchor := Vector2(float(a[0]), float(a[1]))
	var sc := Vector2(scale_factor, scale_factor)
	var sprite := _make_sprite(str(asset["sprite"]["path"]), anchor, pos, sc)
	if sprite != null:
		ysort.add_child(sprite)
	var shadow := _make_sprite(str(asset["shadow"]["path"]), anchor, pos, sc)
	if shadow != null:
		shadows.add_child(shadow)

func _unit_frame_data(direction: String, action: String, frame: int) -> Dictionary:
	return manifest["assets"]["villager"]["runtime_frames"][action][direction][frame]

func _apply_unit_frame(sprite: Sprite2D, direction: String, action: String, frame: int, team_color: Color) -> void:
	var data := _unit_frame_data(direction, action, frame)
	var tex := _load_texture(str(data["texture"]))
	var mask_tex := _load_texture(str(data["mask_texture"]))
	if sprite == null or tex == null or mask_tex == null:
		return
	sprite.texture = tex
	var mat := sprite.material as ShaderMaterial
	if mat == null:
		mat = ShaderMaterial.new()
		mat.shader = team_shader
		sprite.material = mat
	mat.set_shader_parameter("mask_texture", mask_tex)
	mat.set_shader_parameter("team_color", team_color)

func _add_unit(ysort: Node2D, shadows: Node2D, pos: Vector2, direction: String, action: String, frame: int, team_color: Color, scale_factor: float = 1.0, ring_radius: float = 0.0) -> Sprite2D:
	var a: Array = manifest["assets"]["villager"]["anchor_px"]
	var anchor := Vector2(float(a[0]), float(a[1]))
	var data := _unit_frame_data(direction, action, frame)
	var sprite := _make_sprite(
		str(data["texture"]),
		anchor,
		pos,
		Vector2(scale_factor, scale_factor),
		str(data["mask_texture"]),
		team_color
	)
	if sprite != null:
		ysort.add_child(sprite)
	_add_soft_shadow(shadows, pos, Vector2(0.68, 0.30) * scale_factor, 0.85)
	if ring_radius > 0.0:
		_add_selection_ring(shadows, pos, ring_radius, Color(team_color.r, team_color.g, team_color.b, 0.95), 2.5)
	return sprite

func _save_screenshot(name: String, expected_size: Vector2i) -> void:
	await _wait_frames(3)
	await RenderingServer.frame_post_draw
	var img := get_viewport().get_texture().get_image()
	if img == null or img.is_empty():
		_fail("empty_screenshot:" + name)
		return
	if img.get_size() != expected_size:
		_fail("screenshot_size:%s got=%s expected=%s" % [name, str(img.get_size()), str(expected_size)])
	DirAccess.make_dir_recursive_absolute(out_dir.path_join("screenshots"))
	var path := out_dir.path_join("screenshots").path_join(name)
	var err := img.save_png(path)
	if err != OK:
		_fail("screenshot_save_error:%s err=%d" % [name, err])
	else:
		_log_line("SCREENSHOT %s size=%dx%d path=%s" % [name, img.get_width(), img.get_height(), path])

func _capture_standard(file_name: String, width: int, height: int) -> void:
	await _set_window_size(width, height)
	await _prepare_scene(Color(0.09, 0.12, 0.13, 1.0))
	var view_size := get_viewport().get_visible_rect().size
	var world_root := Node2D.new()
	world_root.name = "StandardWorld"
	world_root.position = view_size * 0.5
	active_scene.add_child(world_root)
	_build_tilemap(world_root)
	var layers := _make_world_layers(world_root)
	var shadows: Node2D = layers["shadows"]
	var ysort: Node2D = layers["ysort"]

	var blue := _team_color("blue")
	var red := _team_color("red")
	var gold := _team_color("gold")

	_add_town_center(ysort, shadows, proj.cell_to_local(Vector2(-1, -1)), gold)
	_add_palm(ysort, shadows, proj.cell_to_local(Vector2(4, 0)))
	_add_palm(ysort, shadows, proj.cell_to_local(Vector2(-1, 5)))
	_add_palm(ysort, shadows, proj.cell_to_local(Vector2(5, 3)))
	_add_env_asset(ysort, shadows, "berry_bush", proj.cell_to_local(Vector2(-3, 2)))
	_add_env_asset(ysort, shadows, "gold_mine", proj.cell_to_local(Vector2(2, -1)))
	_add_env_asset(ysort, shadows, "rock", proj.cell_to_local(Vector2(-2, 4)))
	_add_env_asset(ysort, shadows, "desert_shrub", proj.cell_to_local(Vector2(1, 3)))
	_add_env_asset(ysort, shadows, "desert_shrub", proj.cell_to_local(Vector2(4, 2)), 0.90)

	var units := [
		{"cell": Vector2(-2, 1), "dir": "SE", "action": "idle", "frame": 1, "color": blue, "ring": 0.33},
		{"cell": Vector2(-4, 0), "dir": "E", "action": "walk", "frame": 2, "color": blue, "ring": 0.0},
		{"cell": Vector2(1, -2), "dir": "SW", "action": "walk", "frame": 4, "color": red, "ring": 0.0},
		{"cell": Vector2(0, 4), "dir": "NW", "action": "walk", "frame": 6, "color": red, "ring": 0.33},
	]
	for spec in units:
		_add_unit(ysort, shadows, proj.cell_to_local(spec["cell"]), spec["dir"], spec["action"], int(spec["frame"]), spec["color"], 1.0, float(spec["ring"]))

	var ui := _make_ui_layer()
	var left_panel_width := minf(610.0, view_size.x - 360.0)
	var left_font_size := 18 if width >= 1280 else 16
	_add_text_panel(
		ui,
		"WARFIRE M1B P0 | Ancient Egypt Age I - Procedural Prototype\nGodot 4.8 runtime capture | NOT FINAL ART | %dx%d | High tier" % [width, height],
		Vector2(18, 14),
		Vector2(left_panel_width, 76),
		left_font_size
	)
	_add_text_panel(
		ui,
		"Orthographic Yaw 45 / Elev 30 | Tile 128x64\n8 directions | Local Team Color Mask",
		Vector2(view_size.x - 336, 14),
		Vector2(318, 64),
		15,
		Color(0.90, 0.93, 0.92, 0.95)
	)
	_add_text_panel(
		ui,
		"Terrain bands: grass / smooth transition / sand / smooth transition / shallow water\nBlue & Red teams recolour only headband, belt and sash; skin, linen, wood and bronze stay natural.",
		Vector2(18, view_size.y - 66),
		Vector2(700, 52),
		14,
		Color(0.90, 0.88, 0.78, 0.95)
	)
	await _save_screenshot(file_name, Vector2i(width, height))

func _screen_of(world_root: Node2D, local_pos: Vector2) -> Vector2:
	return world_root.position + world_root.scale * local_pos

func _capture_tree_occlusion() -> void:
	await _set_window_size(1280, 720)
	await _prepare_scene(Color(0.09, 0.12, 0.13, 1.0))
	var view_size := get_viewport().get_visible_rect().size
	var world_root := Node2D.new()
	world_root.name = "TreeOcclusionWorld"
	active_scene.add_child(world_root)
	var zoom := 1.12
	var focus_local := proj.cell_to_local(Vector2(2, 0))
	world_root.scale = Vector2(zoom, zoom)
	world_root.position = Vector2(720.0, 565.0) - focus_local * zoom
	_build_tilemap(world_root)
	var layers := _make_world_layers(world_root)
	var shadows: Node2D = layers["shadows"]
	var ysort: Node2D = layers["ysort"]
	var palm_pos := focus_local
	_add_palm(ysort, shadows, palm_pos)
	var blue := _team_color("blue")
	var red := _team_color("red")
	var behind_pos := palm_pos + Vector2(-6, -24)
	var front_pos := palm_pos + Vector2(18, 46)
	_add_unit(ysort, shadows, behind_pos, "NE", "idle", 0, blue, 1.0, 0.31)
	_add_unit(ysort, shadows, front_pos, "NE", "idle", 1, red, 1.0, 0.31)
	# Verify sort keys used by the test in metadata/log.
	var behind_local_y := behind_pos.y
	var tree_local_y := palm_pos.y
	var front_local_y := front_pos.y
	_log_line("TREE_OCCLUSION_SORT behind_y=%.2f tree_y=%.2f front_y=%.2f behind_before_tree=%s front_after_tree=%s" % [behind_local_y, tree_local_y, front_local_y, str(behind_local_y < tree_local_y), str(front_local_y > tree_local_y)])

	var ui := _make_ui_layer()
	_add_text_panel(
		ui,
		"PALM TREE OCCLUSION TEST | layered trunk + canopy\nProgrammatic Godot y-sort capture (not real-finger acceptance)",
		Vector2(18, 14),
		Vector2(760, 62),
		16
	)
	var behind_screen := _screen_of(world_root, behind_pos)
	var front_screen := _screen_of(world_root, front_pos)
	_add_text_panel(ui, "BLUE: BEHIND palm (sort_y < tree base)", Vector2(maxf(18.0, behind_screen.x - 368.0), behind_screen.y - 185.0), Vector2(300, 36), 15, Color(0.49, 0.67, 1.0, 1.0), Color(0.045, 0.06, 0.07, 0.88))
	_add_text_panel(ui, "RED: IN FRONT (sort_y > tree base)", Vector2(front_screen.x + 42.0, front_screen.y - 122.0), Vector2(280, 36), 15, Color(1.0, 0.53, 0.48, 1.0), Color(0.045, 0.06, 0.07, 0.88))
	_add_text_panel(
		ui,
		"Y-sorted trunk and canopy share the tree base sort_y. Shadow is a separate under-object layer.\nBehind unit draws first -> trunk/canopy cover it. Front unit draws after -> unit covers trunk roots.",
		Vector2(18, view_size.y - 66),
		Vector2(810, 52),
		14,
		Color(0.90, 0.88, 0.78, 0.95)
	)
	await _save_screenshot("02_tree_occlusion_closeup_1280x720.png", Vector2i(1280, 720))

func _capture_building_occlusion() -> void:
	await _set_window_size(1280, 720)
	await _prepare_scene(Color(0.09, 0.12, 0.13, 1.0))
	var view_size := get_viewport().get_visible_rect().size
	var world_root := Node2D.new()
	world_root.name = "BuildingOcclusionWorld"
	active_scene.add_child(world_root)
	var zoom := 1.12
	world_root.scale = Vector2(zoom, zoom)
	world_root.position = view_size * 0.5
	_build_tilemap(world_root)
	var layers := _make_world_layers(world_root)
	var shadows: Node2D = layers["shadows"]
	var ysort: Node2D = layers["ysort"]
	var building_pos := Vector2.ZERO
	var blue := _team_color("blue")
	var red := _team_color("red")
	var gold := _team_color("gold")
	_add_town_center(ysort, shadows, building_pos, gold)
	var behind_pos := building_pos + Vector2(-168, -28)
	var front_pos := building_pos + Vector2(145, 54)
	_add_unit(ysort, shadows, behind_pos, "NE", "idle", 2, blue, 1.0, 0.31)
	_add_unit(ysort, shadows, front_pos, "NE", "idle", 3, red, 1.0, 0.31)
	_log_line("BUILDING_OCCLUSION_SORT behind_y=%.2f building_y=%.2f front_y=%.2f behind_before_building=%s front_after_building=%s" % [behind_pos.y, building_pos.y, front_pos.y, str(behind_pos.y < building_pos.y), str(front_pos.y > building_pos.y)])

	var ui := _make_ui_layer()
	_add_text_panel(
		ui,
		"TOWN CENTER OCCLUSION TEST | behind vs front of building base\nProgrammatic Godot y-sort capture (not real-finger acceptance)",
		Vector2(18, 14),
		Vector2(710, 62),
		16
	)
	var behind_screen := _screen_of(world_root, behind_pos)
	var front_screen := _screen_of(world_root, front_pos)
	_add_text_panel(ui, "BLUE: BEHIND building (sort_y < building base)", behind_screen + Vector2(-330, -195), Vector2(315, 36), 15, Color(0.49, 0.67, 1.0, 1.0), Color(0.045, 0.06, 0.07, 0.88))
	_add_text_panel(ui, "RED: IN FRONT (sort_y > building base)", front_screen + Vector2(15, 5), Vector2(295, 36), 15, Color(1.0, 0.53, 0.48, 1.0), Color(0.045, 0.06, 0.07, 0.88))
	_add_text_panel(
		ui,
		"Building ground contact anchor and 3x3 visual footprint are placeholders only; logic footprint remains UNSET.\nY-sort uses ground base y, not PNG center/top.",
		Vector2(18, view_size.y - 66),
		Vector2(820, 52),
		14,
		Color(0.90, 0.88, 0.78, 0.95)
	)
	await _save_screenshot("03_building_occlusion_closeup_1280x720.png", Vector2i(1280, 720))

func _capture_directions() -> void:
	await _set_window_size(1280, 720)
	await _prepare_scene(Color(0.12, 0.15, 0.165, 1.0))
	var ui := _make_ui_layer()
	_add_text_panel(
		ui,
		"EGYPT VILLAGER | 8 DIRECTIONS x IDLE(6f) / WALK(8f)\nP0 PROVISIONAL | local Team Color Mask | runtime frame switching verified",
		Vector2(18, 12),
		Vector2(860, 62),
		17
	)
	_add_small_label(ui, "IDLE", Vector2(12, 170), Vector2(66, 24), 15, Color(0.96, 0.82, 0.48))
	_add_small_label(ui, "WALK", Vector2(12, 480), Vector2(66, 24), 15, Color(0.96, 0.82, 0.48))
	var directions: Array = manifest["directions"]
	var team_names := ["blue", "red", "gold", "teal"]
	var xs := [100.0, 250.0, 400.0, 550.0, 700.0, 850.0, 1000.0, 1150.0]
	var idle_y := 275.0
	var walk_y := 590.0
	var anchor_arr: Array = manifest["assets"]["villager"]["anchor_px"]
	var anchor := Vector2(float(anchor_arr[0]), float(anchor_arr[1]))
	var shadow_layer := Node2D.new()
	shadow_layer.z_index = -1
	active_scene.add_child(shadow_layer)
	var idle_sprites: Array = []
	var walk_sprites: Array = []
	var idle_colors: Array = []
	var walk_colors: Array = []
	for idx in range(directions.size()):
		var dir := str(directions[idx])
		var color := _team_color(team_names[idx % team_names.size()])
		_add_small_label(ui, dir, Vector2(xs[idx] - 30, 98), Vector2(60, 24), 18, Color(0.93, 0.93, 0.86))
		_add_soft_shadow(shadow_layer, Vector2(xs[idx], idle_y), Vector2(0.64, 0.27), 0.80)
		_add_soft_shadow(shadow_layer, Vector2(xs[idx], walk_y), Vector2(0.64, 0.27), 0.80)
		var idle_sprite := Sprite2D.new()
		idle_sprite.centered = false
		idle_sprite.offset = -anchor
		idle_sprite.position = Vector2(xs[idx], idle_y)
		idle_sprite.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR
		active_scene.add_child(idle_sprite)
		var walk_sprite := Sprite2D.new()
		walk_sprite.centered = false
		walk_sprite.offset = -anchor
		walk_sprite.position = Vector2(xs[idx], walk_y)
		walk_sprite.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR
		active_scene.add_child(walk_sprite)
		idle_sprites.append(idle_sprite)
		walk_sprites.append(walk_sprite)
		idle_colors.append(color)
		walk_colors.append(color)
	# Programmatically switch every sprite through its complete animation sequence, verifying texture changes.
	var idle_changes := 0
	var walk_changes := 0
	for step in range(8):
		for idx in range(directions.size()):
			var dir := str(directions[idx])
			var prev_idle: Texture2D = idle_sprites[idx].texture
			var prev_walk: Texture2D = walk_sprites[idx].texture
			_apply_unit_frame(idle_sprites[idx], dir, "idle", step % 6, idle_colors[idx])
			_apply_unit_frame(walk_sprites[idx], dir, "walk", step % 8, walk_colors[idx])
			if idle_sprites[idx].texture != prev_idle:
				idle_changes += 1
			if walk_sprites[idx].texture != prev_walk:
				walk_changes += 1
		await get_tree().process_frame
	var idle_switch_ok := idle_changes == directions.size() * 8
	var walk_switch_ok := walk_changes == directions.size() * 8
	_log_line("DIRECTION_ANIMATION_SWITCH idle_changes=%d expected=%d walk_changes=%d expected=%d ok=%s" % [idle_changes, directions.size() * 8, walk_changes, directions.size() * 8, str(idle_switch_ok and walk_switch_ok)])
	if not (idle_switch_ok and walk_switch_ok):
		_fail("direction_animation_switch")
	# Keep deterministic representative frames for the screenshot.
	for idx in range(directions.size()):
		var dir := str(directions[idx])
		_apply_unit_frame(idle_sprites[idx], dir, "idle", 2, idle_colors[idx])
		_apply_unit_frame(walk_sprites[idx], dir, "walk", 4, walk_colors[idx])
	_add_text_panel(
		ui,
		"Screenshot frames: Idle f2 / Walk f4\nIdle @166.7ms | Walk @100ms (PROVISIONAL)",
		Vector2(890, 12),
		Vector2(372, 62),
		13,
		Color(0.90, 0.90, 0.84, 0.95)
	)
	await _save_screenshot("04_directions_idle_walk_1280x720.png", Vector2i(1280, 720))

func _make_atlas_frame_sprite(atlas_rel: String, cell: int, col: int, row: int, pos: Vector2, display_scale: float, filter_mode: int) -> Sprite2D:
	var atlas_tex := _load_texture(atlas_rel)
	if atlas_tex == null:
		return null
	var at := AtlasTexture.new()
	at.atlas = atlas_tex
	at.region = Rect2(col * cell, row * cell, cell, cell)
	at.filter_clip = true
	var sprite := Sprite2D.new()
	sprite.texture = at
	sprite.centered = false
	var anchor_high := Vector2(128.0, 208.0)
	var anchor_cell := anchor_high * (float(cell) / 256.0)
	sprite.offset = -anchor_cell
	sprite.position = pos
	sprite.scale = Vector2(display_scale, display_scale)
	sprite.texture_filter = filter_mode
	return sprite

func _capture_team_and_quality() -> void:
	await _set_window_size(1280, 720)
	await _prepare_scene(Color(0.12, 0.15, 0.165, 1.0))
	var ui := _make_ui_layer()
	_add_text_panel(
		ui,
		"LOCAL TEAM COLOR MASK + HIGH / LOW QUALITY TIER\nOnly headband, belt and sash are recoloured; skin, linen, wood, bronze and eyes stay original.",
		Vector2(18, 12),
		Vector2(980, 62),
		17
	)
	var shadow_layer := Node2D.new()
	shadow_layer.z_index = -1
	active_scene.add_child(shadow_layer)
	var team_sequence := ["red", "blue", "gold", "teal"]
	var team_labels := ["TEAM RED", "TEAM BLUE", "TEAM GOLD", "TEAM TEAL"]
	var xs := [200.0, 480.0, 760.0, 1040.0]
	for idx in range(team_sequence.size()):
		var color := _team_color(team_sequence[idx])
		var data := _unit_frame_data("NE", "idle", 0)
		var anchor_arr: Array = manifest["assets"]["villager"]["anchor_px"]
		var anchor := Vector2(float(anchor_arr[0]), float(anchor_arr[1]))
		var sprite := _make_sprite(str(data["texture"]), anchor, Vector2(xs[idx], 292.0), Vector2(1.12, 1.12), str(data["mask_texture"]), color)
		if sprite != null:
			active_scene.add_child(sprite)
		_add_soft_shadow(shadow_layer, Vector2(xs[idx], 292.0), Vector2(0.75, 0.32), 0.85)
		_add_small_label(ui, team_labels[idx], Vector2(xs[idx] - 80, 315), Vector2(160, 24), 17, Color(color.r, color.g, color.b, 1.0))
	_add_small_label(ui, "LOCAL MASK APPLIED", Vector2(470, 88), Vector2(340, 24), 15, Color(0.90, 0.90, 0.82))
	var divider := ColorRect.new()
	divider.color = Color(0.35, 0.40, 0.40, 0.65)
	divider.position = Vector2(80, 360)
	divider.size = Vector2(1120, 2)
	ui.add_child(divider)

	var high_atlas: Dictionary = manifest["assets"]["villager"]["atlases"]["idle"]["high"]
	var low_atlas: Dictionary = manifest["assets"]["villager"]["atlases"]["idle"]["low"]
	var high_sprite := _make_atlas_frame_sprite(str(high_atlas["beauty"]), int(high_atlas["cell_px"]), 0, 1, Vector2(340, 642), 1.0, CanvasItem.TEXTURE_FILTER_LINEAR)
	var low_sprite := _make_atlas_frame_sprite(str(low_atlas["beauty"]), int(low_atlas["cell_px"]), 0, 1, Vector2(760, 642), 2.0, CanvasItem.TEXTURE_FILTER_NEAREST)
	if high_sprite != null:
		active_scene.add_child(high_sprite)
	if low_sprite != null:
		active_scene.add_child(low_sprite)
	_add_soft_shadow(shadow_layer, Vector2(340, 642), Vector2(0.68, 0.30), 0.80)
	_add_soft_shadow(shadow_layer, Vector2(760, 642), Vector2(0.68, 0.30), 0.80)
	_add_small_label(ui, "HIGH TIER | 256px atlas cell | 90.5 px/world | linear", Vector2(120, 392), Vector2(440, 26), 16, Color(0.92, 0.92, 0.84))
	_add_small_label(ui, "LOW TIER | 128px atlas cell shown at 2x | nearest", Vector2(600, 392), Vector2(440, 26), 16, Color(0.92, 0.92, 0.84))
	_add_text_panel(
		ui,
		"Tier swap loads separate atlases with same anchor/silhouette. Low tier uses nearest filter and 128px cells.",
		Vector2(240, 665),
		Vector2(800, 38),
		13,
		Color(0.88, 0.88, 0.82, 0.94)
	)
	_log_line("QUALITY_TIER_CHECK high_atlas_loaded=true low_atlas_loaded=true high_cell=%d low_cell=%d low_display_scale=2.0" % [int(high_atlas["cell_px"]), int(low_atlas["cell_px"])])
	await _save_screenshot("05_teamcolor_quality_tiers_1280x720.png", Vector2i(1280, 720))

func _draw_calibration_overlay(overlay: Node2D) -> void:
	var grid_color := Color(0.73, 0.90, 0.94, 0.25)
	var cross_color := Color(0.64, 0.96, 1.0, 0.74)
	for i in range(-6, 7):
		for j in range(-6, 7):
			var c := proj.cell_to_local(Vector2(i, j))
			var pts := PackedVector2Array([
				c + Vector2(0, -32), c + Vector2(64, 0), c + Vector2(0, 32),
				c + Vector2(-64, 0), c + Vector2(0, -32)
			])
			overlay.draw_polyline(pts, grid_color, 1.2, true)
			overlay.draw_line(c + Vector2(-4, 0), c + Vector2(4, 0), cross_color, 1.2)
			overlay.draw_line(c + Vector2(0, -2), c + Vector2(0, 2), cross_color, 1.2)
	# Origin emphasis.
	var origin := proj.cell_to_local(Vector2.ZERO)
	overlay.draw_line(origin + Vector2(-18, 0), origin + Vector2(18, 0), Color(1.0, 0.2, 0.66, 1.0), 2.5)
	overlay.draw_line(origin + Vector2(0, -18), origin + Vector2(0, 18), Color(1.0, 0.2, 0.66, 1.0), 2.5)

func _capture_calibration() -> void:
	await _set_window_size(1280, 720)
	await _prepare_scene(Color(0.07, 0.09, 0.10, 1.0))
	var view_size := get_viewport().get_visible_rect().size
	var world_root := Node2D.new()
	world_root.name = "CalibrationWorld"
	world_root.position = view_size * 0.5
	active_scene.add_child(world_root)
	var layer := _build_tilemap(world_root)
	terrain_layer_ref = layer
	var layers := _make_world_layers(world_root)
	var shadows: Node2D = layers["shadows"]
	var ysort: Node2D = layers["ysort"]
	var gold := _team_color("gold")
	var blue := _team_color("blue")
	_add_town_center(ysort, shadows, proj.cell_to_local(Vector2(-1, -1)), gold, 0.88)
	_add_palm(ysort, shadows, proj.cell_to_local(Vector2(2, 0)), 0.86)
	_add_unit(ysort, shadows, proj.cell_to_local(Vector2(0, 1)), "NE", "idle", 0, blue, 1.0, 0.36)
	# 3x3 placeholder footprint outline around the town center anchor.
	var footprint := Line2D.new()
	var fp_pts := PackedVector2Array()
	for corner in [Vector2(-1.5, -1.5), Vector2(1.5, -1.5), Vector2(1.5, 1.5), Vector2(-1.5, 1.5)]:
		fp_pts.append(Vector2((corner.x - corner.y) * 64.0, (corner.x + corner.y) * 32.0))
	fp_pts.append(fp_pts[0])
	footprint.points = fp_pts
	footprint.width = 2.4
	footprint.default_color = Color(1.0, 0.78, 0.28, 0.92)
	footprint.antialiased = true
	footprint.position = proj.cell_to_local(Vector2(-1, -1))
	world_root.add_child(footprint)

	var overlay := Node2D.new()
	overlay.name = "CalibrationGridOverlay"
	overlay.z_index = 8
	world_root.add_child(overlay)
	overlay.draw.connect(_draw_calibration_overlay.bind(overlay))
	overlay.queue_redraw()

	# Numerical assertions: TileMapLayer built-in isometric mapping vs product WarfireMapProjection.
	var max_map_delta := 0.0
	for i in range(-8, 9):
		for j in range(-8, 9):
			var cell := Vector2i(i, j)
			var tile_local: Vector2 = layer.position + layer.map_to_local(cell)
			var expected_local := proj.cell_to_local(Vector2(i, j))
			max_map_delta = maxf(max_map_delta, tile_local.distance_to(expected_local))
	var max_roundtrip := 0.0
	for i in range(-16, 17):
		for j in range(-16, 17):
			var cell_f := Vector2(i, j)
			var local := proj.cell_to_local(cell_f)
			var back := proj.local_to_cell(local)
			max_roundtrip = maxf(max_roundtrip, back.distance_to(cell_f))
	var used_count := layer.get_used_cells().size()
	_log_line("GODOT_ISO_CALIBRATION tilemap_shape=ISOMETRIC layout=DIAMOND_DOWN tile_size=128x64 map_to_local_max_delta_px=%.9f roundtrip_max_cells=%.12f used_cells=%d pass=%s" % [max_map_delta, max_roundtrip, used_count, str(max_map_delta <= 0.001 and max_roundtrip <= 0.000001 and used_count == 529)])
	if max_map_delta > 0.001 or max_roundtrip > 0.000001 or used_count != 529:
		_fail("godot_iso_calibration")

	var ui := _make_ui_layer()
	_add_text_panel(
		ui,
		"GRID / ISO TRANSFORM CALIBRATION | Godot 4.8 runtime\nTileMapLayer(ISOMETRIC, DIAMOND_DOWN, 128x64) vs WarfireMapProjection\nmap_to_local max delta = %.6f px | round-trip max error = %.9f cells" % [max_map_delta, max_roundtrip],
		Vector2(18, 14),
		Vector2(700, 88),
		16
	)
	_add_text_panel(
		ui,
		"Overlay: cyan crosses = expected cell centers; cyan diamonds = 128x64 cells; magenta = origin (0,0).\nGold diamond = 3x3 visual footprint PLACEHOLDER (logic footprint UNSET); blue ring = unit foot anchor selection circle.",
		Vector2(18, view_size.y - 66),
		Vector2(870, 52),
		14,
		Color(0.90, 0.88, 0.78, 0.95)
	)
	await _save_screenshot("06_grid_calibration_1280x720.png", Vector2i(1280, 720))

func _run() -> void:
	out_dir = _parse_out_dir()
	DirAccess.make_dir_recursive_absolute(out_dir)
	manifest = _load_json_res(ASSET_ROOT + "runtime_manifest.json")
	if manifest.is_empty():
		_fail("runtime_manifest_missing_or_invalid")
		_write_log()
		get_tree().quit(1)
		return
	proj = WarfireMapProjection.new(128.0, 64.0, 1.0)
	radial_shadow_texture = _make_radial_shadow_texture()
	_log_line("GODOT_VERSION " + str(Engine.get_version_info()))
	_log_line("PROJECT_PATH " + ProjectSettings.globalize_path("res://"))
	_log_line("MANIFEST_SCHEMA " + str(manifest.get("schema_version", "")))
	await _verify_imported_assets()
	if not failures.is_empty():
		_log_line("GODOT_PROTOTYPE_FAIL_STAGE asset_import")
		_write_log()
		get_tree().quit(1)
		return

	await _capture_standard("01_standard_1280x720.png", 1280, 720)
	await _capture_standard("01b_standard_960x540.png", 960, 540)
	await _capture_tree_occlusion()
	await _capture_building_occlusion()
	await _capture_directions()
	await _capture_team_and_quality()
	await _capture_calibration()
	await _set_window_size(1280, 720)

	if failures.is_empty():
		_log_line("GODOT_PROTOTYPE_OK screenshots=7 failures=0")
		_write_log()
		get_tree().quit(0)
	else:
		_log_line("GODOT_PROTOTYPE_FAIL count=%d details=%s" % [failures.size(), str(failures)])
		_write_log()
		get_tree().quit(1)
