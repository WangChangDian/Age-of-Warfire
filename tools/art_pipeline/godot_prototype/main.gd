extends Node2D

const ASSET_ROOT := "res://assets/"
const HIGH_CELL := 256
const LOW_CELL := 128
const EXPECTED_HIGH_CELL := 256
const EXPECTED_LOW_CELL := 128
const EXPECTED_HIGH_DISPLAY_SCALE := 1.0
const EXPECTED_LOW_DISPLAY_SCALE := 2.0
const EXPECTED_HIGH_FILTER := "linear"
const EXPECTED_LOW_FILTER := "nearest"
const CLEAN_SCREENSHOT_DIR := "screenshots"
const ANNOTATED_SCREENSHOT_DIR := "annotated"

var manifest: Dictionary = {}
var team_shader: Shader = preload("res://team_tint.gdshader")
var proj: WarfireMapProjection
var out_dir: String = ""
var active_scene: Node2D
var log_lines: PackedStringArray = PackedStringArray()
var failures: Array[String] = []
var radial_shadow_texture: ImageTexture
var terrain_layer_ref: TileMapLayer
var clean_screenshot_count: int = 0
var annotated_screenshot_count: int = 0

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
	var terrain_columns := int(manifest["terrain"]["tile_order"].size())
	if terrain_tex != null and terrain_tex.get_size() != Vector2(128 * terrain_columns, 64):
		_fail("terrain_atlas_size:%s expected_width=%d" % [str(terrain_tex.get_size()), 128 * terrain_columns])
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

func _terrain_type(i: int, j: int) -> int:
	# 0 = grass, 1 = sand, 2 = water. Priority for one-sided blending: grass < sand < water.
	# M1B-R3-E: axis-aligned diagonal bands (j axis) avoid tile-scale stair-step shorelines.
	# Top-right water band j <= -6 -> 3-cell sand bank j=-5..-3 -> central grass j=-2..8 -> bottom-left water j >= 9.
	# Town center (cell 1,1) and all displayed units/props sit on dry grass/sand.
	if j <= -6 or j >= 9:
		return 2
	if j <= -3:
		return 1
	return 0

func _terrain_tile_name(i: int, j: int) -> String:
	var center := _terrain_type(i, j)
	var variant := posmod(i, 4) * 4 + posmod(j, 4)
	if center == 2:
		return "shallow_water_%02d" % variant
	var offsets := [Vector2i(-1, 0), Vector2i(0, -1), Vector2i(1, 0), Vector2i(0, 1)]
	var water_mask := 0
	var sand_mask := 0
	for bit in range(4):
		var ntype := _terrain_type(i + offsets[bit].x, j + offsets[bit].y)
		if ntype == 2:
			water_mask |= (1 << bit)
		elif ntype == 1:
			sand_mask |= (1 << bit)
	if center == 1:
		if water_mask > 0:
			return "sand_water_conn_%02d" % water_mask
		return "sand_%02d" % variant
	if water_mask > 0 and sand_mask > 0:
		_fail("terrain_mixed_lower_cell:%d,%d" % [i, j])
	if water_mask > 0:
		return "grass_water_conn_%02d" % water_mask
	if sand_mask > 0:
		return "grass_sand_conn_%02d" % sand_mask
	return "grass_%02d" % variant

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
	var counts := {"base": 0, "grass_sand": 0, "sand_water": 0, "grass_water": 0}
	for i in range(-11, 12):
		for j in range(-11, 12):
			var tile_name := _terrain_tile_name(i, j)
			var idx := order.find(tile_name)
			if idx < 0:
				_fail("terrain_atlas_tile_missing:" + tile_name)
				continue
			layer.set_cell(Vector2i(i, j), 0, Vector2i(idx, 0))
			if tile_name.begins_with("grass_sand_conn_"):
				counts["grass_sand"] += 1
			elif tile_name.begins_with("sand_water_conn_"):
				counts["sand_water"] += 1
			elif tile_name.begins_with("grass_water_conn_"):
				counts["grass_water"] += 1
			else:
				counts["base"] += 1
	var used_count := layer.get_used_cells().size()
	var autotile_ok := int(counts["base"]) > 0 and int(counts["grass_sand"]) > 0 and int(counts["sand_water"]) > 0 and int(counts["grass_water"]) > 0 and used_count == 529
	if not autotile_ok:
		_fail("terrain_autotile_mapping")
	_log_line("TERRAIN_AUTOTILE_CHECK base_cells=%d grass_sand_edges=%d sand_water_edges=%d grass_water_edges=%d used_cells=%d ok=%s" % [counts["base"], counts["grass_sand"], counts["sand_water"], counts["grass_water"], used_count, str(autotile_ok)])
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
	var town_shadow: Dictionary = manifest["assets"]["town_center"].get("shadow", {})
	if town_shadow.has("path"):
		var shadow_sprite := _make_sprite(str(town_shadow["path"]), anchor, pos, Vector2(scale_factor, scale_factor))
		if shadow_sprite != null:
			shadows.add_child(shadow_sprite)
	else:
		_add_soft_shadow(shadows, pos + Vector2(0, 3), Vector2(8.6, 4.2) * scale_factor, 0.78)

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

func _save_screenshot(name: String, expected_size: Vector2i, group: String = CLEAN_SCREENSHOT_DIR) -> void:
	await _wait_frames(3)
	await RenderingServer.frame_post_draw
	var img := get_viewport().get_texture().get_image()
	if img == null or img.is_empty():
		_fail("empty_screenshot:" + name)
		return
	if img.get_size() != expected_size:
		_fail("screenshot_size:%s got=%s expected=%s" % [name, str(img.get_size()), str(expected_size)])
	DirAccess.make_dir_recursive_absolute(out_dir.path_join(group))
	var path := out_dir.path_join(group).path_join(name)
	var err := img.save_png(path)
	if err != OK:
		_fail("screenshot_save_error:%s err=%d" % [name, err])
	else:
		if group == CLEAN_SCREENSHOT_DIR:
			clean_screenshot_count += 1
		elif group == ANNOTATED_SCREENSHOT_DIR:
			annotated_screenshot_count += 1
		_log_line("SCREENSHOT group=%s name=%s size=%dx%d path=%s" % [group, name, img.get_width(), img.get_height(), path])

func _save_zoom_capture(name: String) -> void:
	await _wait_frames(3)
	await RenderingServer.frame_post_draw
	var img := get_viewport().get_texture().get_image()
	if img == null or img.is_empty():
		_fail("empty_zoom_capture:" + name)
		return
	if img.get_size() != Vector2i(1280, 720):
		_fail("zoom_capture_size:%s got=%s" % [name, str(img.get_size())])
		return
	DirAccess.make_dir_recursive_absolute(out_dir.path_join("raw").path_join("zoom_check"))
	var path := out_dir.path_join("raw").path_join("zoom_check").path_join(name)
	var err := img.save_png(path)
	if err != OK:
		_fail("zoom_capture_save_error:%s err=%d" % [name, err])

func _capture_scale_zoom() -> void:
	# Near / standard / far readability check around the 5x5 town center and units.
	var zoom_specs := [["near", 1.50], ["standard", 1.00], ["far", 0.65]]
	var count := 0
	for spec in zoom_specs:
		var label: String = spec[0]
		var zoom: float = float(spec[1])
		await _set_window_size(1280, 720)
		await _prepare_scene(Color(0.09, 0.12, 0.13, 1.0))
		var view_size := get_viewport().get_visible_rect().size
		var world_root := Node2D.new()
		world_root.name = "ZoomCheckWorld"
		active_scene.add_child(world_root)
		var focus_local := proj.cell_to_local(Vector2(1, 1))
		world_root.scale = Vector2(zoom, zoom)
		world_root.position = view_size * 0.5 + Vector2(0, 40) - focus_local * zoom
		_build_tilemap(world_root)
		var layers := _make_world_layers(world_root)
		var shadows: Node2D = layers["shadows"]
		var ysort: Node2D = layers["ysort"]
		var blue := _team_color("blue")
		var red := _team_color("red")
		var gold := _team_color("gold")
		_add_town_center(ysort, shadows, proj.cell_to_local(Vector2(1, 1)), gold)
		_add_palm(ysort, shadows, proj.cell_to_local(Vector2(4, 0)))
		_add_palm(ysort, shadows, proj.cell_to_local(Vector2(-2, 5)))
		_add_env_asset(ysort, shadows, "berry_bush", proj.cell_to_local(Vector2(-3, 2)))
		_add_env_asset(ysort, shadows, "rock", proj.cell_to_local(Vector2(-3, 4)))
		_add_env_asset(ysort, shadows, "desert_shrub", proj.cell_to_local(Vector2(1, 4)))
		_add_unit(ysort, shadows, proj.cell_to_local(Vector2(-1, 1)), "SE", "idle", 1, blue, 1.0, 0.33)
		_add_unit(ysort, shadows, proj.cell_to_local(Vector2(3, 4)), "SW", "walk", 4, red, 1.0, 0.0)
		await _save_zoom_capture("%s_1280x720.png" % label)
		count += 1
	_log_line("SCALE_ZOOM_CHECK near=1.50 standard=1.00 far=0.65 captures=%d ok=%s" % [count, str(count == 3)])
	if count != 3:
		_fail("scale_zoom_capture_count")

func _capture_standard(file_name: String, width: int, height: int, annotated_file: String = "") -> void:
	await _set_window_size(width, height)
	await _prepare_scene(Color(0.09, 0.12, 0.13, 1.0))
	var view_size := get_viewport().get_visible_rect().size
	var world_root := Node2D.new()
	world_root.name = "StandardWorld"
	world_root.position = view_size * 0.5 + Vector2(0, 35)
	active_scene.add_child(world_root)
	_build_tilemap(world_root)
	var layers := _make_world_layers(world_root)
	var shadows: Node2D = layers["shadows"]
	var ysort: Node2D = layers["ysort"]

	var blue := _team_color("blue")
	var red := _team_color("red")
	var gold := _team_color("gold")

	_add_town_center(ysort, shadows, proj.cell_to_local(Vector2(1, 1)), gold)
	_add_palm(ysort, shadows, proj.cell_to_local(Vector2(4, 0)))
	_add_palm(ysort, shadows, proj.cell_to_local(Vector2(-2, 5)))
	_add_palm(ysort, shadows, proj.cell_to_local(Vector2(5, 3)))
	_add_env_asset(ysort, shadows, "berry_bush", proj.cell_to_local(Vector2(-3, 2)))
	_add_env_asset(ysort, shadows, "gold_mine", proj.cell_to_local(Vector2(2, -3)))
	_add_env_asset(ysort, shadows, "rock", proj.cell_to_local(Vector2(-3, 4)))
	_add_env_asset(ysort, shadows, "desert_shrub", proj.cell_to_local(Vector2(1, 4)))
	_add_env_asset(ysort, shadows, "desert_shrub", proj.cell_to_local(Vector2(4, 2)), 0.90)

	var units := [
		{"cell": Vector2(-4, 0), "dir": "SE", "action": "idle", "frame": 1, "color": blue, "ring": 0.33},
		{"cell": Vector2(-5, 3), "dir": "E", "action": "walk", "frame": 2, "color": blue, "ring": 0.0},
		{"cell": Vector2(3, -3), "dir": "SW", "action": "walk", "frame": 4, "color": red, "ring": 0.0},
		{"cell": Vector2(0, 5), "dir": "NW", "action": "walk", "frame": 6, "color": red, "ring": 0.33},
	]
	for spec in units:
		_add_unit(ysort, shadows, proj.cell_to_local(spec["cell"]), spec["dir"], spec["action"], int(spec["frame"]), spec["color"], 1.0, float(spec["ring"]))

	# Clean viewport capture without large technical description bars.
	await _save_screenshot(file_name, Vector2i(width, height), CLEAN_SCREENSHOT_DIR)
	if annotated_file == "":
		return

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
		"Terrain bands: grass / smooth transition / sand / smooth transition / shallow water\nBlue & Red teams recolour only headband, waist/hanging sash, arm band and wrist band; skin, linen, wood and bronze stay natural.",
		Vector2(18, view_size.y - 66),
		Vector2(700, 52),
		14,
		Color(0.90, 0.88, 0.78, 0.95)
	)
	await _save_screenshot(annotated_file, Vector2i(width, height), ANNOTATED_SCREENSHOT_DIR)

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
	# D-005: this is only a sort-key position check, not a pixel/draw-order occlusion assertion.
	var behind_local_y := behind_pos.y
	var tree_local_y := palm_pos.y
	var front_local_y := front_pos.y
	_log_line("TREE_SORT_KEY_POSITION_CHECK behind_y=%.2f tree_y=%.2f front_y=%.2f behind_before_tree=%s front_after_tree=%s note=sort_key_position_only_not_pixel_occlusion_assertion" % [behind_local_y, tree_local_y, front_local_y, str(behind_local_y < tree_local_y), str(front_local_y > tree_local_y)])
	await _save_screenshot("02_tree_occlusion_closeup_1280x720.png", Vector2i(1280, 720), CLEAN_SCREENSHOT_DIR)

	var ui := _make_ui_layer()
	_add_text_panel(
		ui,
		"PALM TREE SORT-KEY POSITION CHECK | layered trunk + canopy\nProgrammatic Godot y-sort capture (not real-finger acceptance; visual occlusion reviewed manually)",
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
	await _save_screenshot("02_tree_occlusion_annotated_1280x720.png", Vector2i(1280, 720), ANNOTATED_SCREENSHOT_DIR)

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
	var building_pos := Vector2(0, 70)
	var blue := _team_color("blue")
	var red := _team_color("red")
	var gold := _team_color("gold")
	_add_town_center(ysort, shadows, building_pos, gold)
	var behind_pos := building_pos + Vector2(-265, -58)
	var front_pos := building_pos + Vector2(235, 72)
	_add_unit(ysort, shadows, behind_pos, "NE", "idle", 2, blue, 1.0, 0.31)
	_add_unit(ysort, shadows, front_pos, "NE", "idle", 3, red, 1.0, 0.31)
	# D-005: sort-key position check only, not an automatic pixel occlusion assertion.
	_log_line("BUILDING_SORT_KEY_POSITION_CHECK behind_y=%.2f building_y=%.2f front_y=%.2f behind_before_building=%s front_after_building=%s note=sort_key_position_only_not_pixel_occlusion_assertion" % [behind_pos.y, building_pos.y, front_pos.y, str(behind_pos.y < building_pos.y), str(front_pos.y > building_pos.y)])
	await _save_screenshot("03_building_occlusion_closeup_1280x720.png", Vector2i(1280, 720), CLEAN_SCREENSHOT_DIR)

	var ui := _make_ui_layer()
	_add_text_panel(
		ui,
		"TOWN CENTER SORT-KEY POSITION CHECK | behind vs front of building base\nProgrammatic Godot y-sort capture (not real-finger acceptance; visual occlusion reviewed manually)",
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
		"Building ground contact anchor and 5x5 visual footprint are placeholders only; logic footprint remains UNSET.\nY-sort uses ground base y, not PNG center/top.",
		Vector2(18, view_size.y - 66),
		Vector2(820, 52),
		14,
		Color(0.90, 0.88, 0.78, 0.95)
	)
	await _save_screenshot("03_building_occlusion_annotated_1280x720.png", Vector2i(1280, 720), ANNOTATED_SCREENSHOT_DIR)

func _capture_directions() -> void:
	await _set_window_size(1280, 720)
	await _prepare_scene(Color(0.12, 0.15, 0.165, 1.0))
	var directions: Array = manifest["directions"]
	var team_names := ["blue", "red", "gold", "teal"]
	var xs := [100.0, 250.0, 400.0, 550.0, 700.0, 850.0, 1000.0, 1150.0]
	var idle_y := 275.0
	var walk_y := 590.0
	var anchor_arr: Array = manifest["assets"]["villager"]["anchor_px"]
	var anchor := Vector2(float(anchor_arr[0]), float(anchor_arr[1]))
	var atlas_specs: Dictionary = manifest["assets"]["villager"]["atlases"]
	var idle_count := int(atlas_specs["idle"]["columns"])
	var walk_count := int(atlas_specs["walk"]["columns"])
	var gather_count := int(atlas_specs["gather"]["columns"])
	var build_count := int(atlas_specs["build"]["columns"])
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
	# Programmatically switch every sprite through each complete animation sequence, verifying texture changes.
	var frame_counts := {"idle": idle_count, "walk": walk_count, "gather": gather_count, "build": build_count}
	var changed := {"idle": 0, "walk": 0, "gather": 0, "build": 0}
	for action_name in ["idle", "walk", "gather", "build"]:
		var count := int(frame_counts[action_name])
		for idx in range(directions.size()):
			var dir := str(directions[idx])
			var target: Sprite2D = walk_sprites[idx] if action_name == "walk" else idle_sprites[idx]
			var color := _team_color(team_names[idx % team_names.size()])
			var prev: Texture2D = null
			for step in range(count):
				_apply_unit_frame(target, dir, action_name, step, color)
				if target.texture != prev:
					changed[action_name] += 1
				prev = target.texture
		await get_tree().process_frame
	var idle_expected := directions.size() * idle_count
	var walk_expected := directions.size() * walk_count
	var gather_expected := directions.size() * gather_count
	var build_expected := directions.size() * build_count
	var switch_ok := (
		int(changed["idle"]) == idle_expected
		and int(changed["walk"]) == walk_expected
		and int(changed["gather"]) == gather_expected
		and int(changed["build"]) == build_expected
	)
	_log_line("DIRECTION_ANIMATION_SWITCH idle_changes=%d idle_expected=%d walk_changes=%d walk_expected=%d gather_changes=%d gather_expected=%d build_changes=%d build_expected=%d ok=%s" % [changed["idle"], idle_expected, changed["walk"], walk_expected, changed["gather"], gather_expected, changed["build"], build_expected, str(switch_ok)])
	if not switch_ok:
		_fail("direction_animation_switch")
	# Keep deterministic representative frames for the clean viewport screenshot (N..NW order from manifest).
	for idx in range(directions.size()):
		var dir := str(directions[idx])
		_apply_unit_frame(idle_sprites[idx], dir, "idle", 2, idle_colors[idx])
		_apply_unit_frame(walk_sprites[idx], dir, "walk", 4, walk_colors[idx])
	await _save_screenshot("04_directions_idle_walk_1280x720.png", Vector2i(1280, 720), CLEAN_SCREENSHOT_DIR)

	# Technical annotations are stored separately under annotated/.
	var ui := _make_ui_layer()
	_add_text_panel(
		ui,
		"EGYPT VILLAGER | 8 DIRECTIONS x IDLE(8f @8 FPS) / WALK(10f @10 FPS) | GATHER(8f) / BUILD(8f) verified\nOrder N, NE, E, SE, S, SW, W, NW | N shows back, S shows front, E faces right, W faces left | P0 PROVISIONAL",
		Vector2(18, 12),
		Vector2(900, 62),
		17
	)
	_add_small_label(ui, "IDLE", Vector2(12, 170), Vector2(66, 24), 15, Color(0.96, 0.82, 0.48))
	_add_small_label(ui, "WALK", Vector2(12, 480), Vector2(66, 24), 15, Color(0.96, 0.82, 0.48))
	for idx in range(directions.size()):
		var dir := str(directions[idx])
		_add_small_label(ui, dir, Vector2(xs[idx] - 30, 98), Vector2(60, 24), 18, Color(0.93, 0.93, 0.86))
	_add_text_panel(
		ui,
		"Screenshot frames: Idle f2 / Walk f4\nIdle @125ms | Walk @100ms (PROVISIONAL)",
		Vector2(930, 12),
		Vector2(332, 62),
		13,
		Color(0.90, 0.90, 0.84, 0.95)
	)
	await _save_screenshot("04_directions_idle_walk_annotated_1280x720.png", Vector2i(1280, 720), ANNOTATED_SCREENSHOT_DIR)

func _filter_mode_from_name(filter_name: String) -> int:
	if filter_name == "linear":
		return CanvasItem.TEXTURE_FILTER_LINEAR
	if filter_name == "nearest":
		return CanvasItem.TEXTURE_FILTER_NEAREST
	_fail("unsupported_filter_declaration:" + filter_name)
	return CanvasItem.TEXTURE_FILTER_LINEAR

func _make_atlas_frame_sprite(beauty_rel: String, mask_rel: String, cell: int, col: int, row: int, pos: Vector2, display_scale: float, filter_mode: int, team_color: Color) -> Dictionary:
	var result := {
		"sprite": null,
		"beauty_loaded": false,
		"mask_loaded": false,
		"beauty_size": Vector2.ZERO,
		"mask_size": Vector2.ZERO,
	}
	var atlas_tex := _load_texture(beauty_rel)
	var mask_tex := _load_texture(mask_rel)
	if atlas_tex != null:
		result["beauty_loaded"] = true
		result["beauty_size"] = atlas_tex.get_size()
	if mask_tex != null:
		result["mask_loaded"] = true
		result["mask_size"] = mask_tex.get_size()
	if atlas_tex == null or mask_tex == null:
		return result
	if atlas_tex.get_size() != mask_tex.get_size():
		_fail("atlas_mask_size_mismatch:%s vs %s" % [beauty_rel, mask_rel])
		return result
	if cell <= 0 or col < 0 or row < 0 or (col + 1) * cell > atlas_tex.get_width() or (row + 1) * cell > atlas_tex.get_height():
		_fail("atlas_frame_region_out_of_bounds:%s cell=%d col=%d row=%d size=%s" % [beauty_rel, cell, col, row, str(atlas_tex.get_size())])
		return result
	var region := Rect2(col * cell, row * cell, cell, cell)
	var at := AtlasTexture.new()
	at.atlas = atlas_tex
	at.region = region
	at.filter_clip = true
	var mask_at := AtlasTexture.new()
	mask_at.atlas = mask_tex
	mask_at.region = region
	mask_at.filter_clip = true
	var sprite := Sprite2D.new()
	sprite.texture = at
	sprite.centered = false
	var anchor_high := Vector2(128.0, 208.0)
	var anchor_cell := anchor_high * (float(cell) / 256.0)
	sprite.offset = -anchor_cell
	sprite.position = pos
	sprite.scale = Vector2(display_scale, display_scale)
	sprite.texture_filter = filter_mode
	var mat := ShaderMaterial.new()
	mat.shader = team_shader
	mat.set_shader_parameter("mask_texture", mask_at)
	mat.set_shader_parameter("team_color", team_color)
	sprite.material = mat
	result["sprite"] = sprite
	return result

func _capture_team_and_quality() -> void:
	await _set_window_size(1280, 720)
	await _prepare_scene(Color(0.12, 0.15, 0.165, 1.0))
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

	# D-002: load real high/low beauty + mask atlases, apply the local team shader,
	# and compute all quality-tier assertions from actual load results and sprite properties.
	var idle_spec: Dictionary = manifest["assets"]["villager"]["atlases"]["idle"]
	var high_atlas: Dictionary = idle_spec.get("high", {})
	var low_atlas: Dictionary = idle_spec.get("low", {})
	var columns := int(idle_spec.get("columns", 0))
	var rows := int(idle_spec.get("rows", 0))
	var high_cell := int(high_atlas.get("cell_px", -1))
	var low_cell := int(low_atlas.get("cell_px", -1))
	var high_scale := float(high_atlas.get("display_scale", -1.0))
	var low_scale := float(low_atlas.get("display_scale", -1.0))
	var high_filter_name := str(high_atlas.get("filter", ""))
	var low_filter_name := str(low_atlas.get("filter", ""))
	if high_cell != EXPECTED_HIGH_CELL:
		_fail("quality_tier_high_cell_declaration:%d expected=%d" % [high_cell, EXPECTED_HIGH_CELL])
	if low_cell != EXPECTED_LOW_CELL:
		_fail("quality_tier_low_cell_declaration:%d expected=%d" % [low_cell, EXPECTED_LOW_CELL])
	if not is_equal_approx(high_scale, EXPECTED_HIGH_DISPLAY_SCALE):
		_fail("quality_tier_high_display_scale:%.2f expected=%.2f" % [high_scale, EXPECTED_HIGH_DISPLAY_SCALE])
	if not is_equal_approx(low_scale, EXPECTED_LOW_DISPLAY_SCALE):
		_fail("quality_tier_low_display_scale:%.2f expected=%.2f" % [low_scale, EXPECTED_LOW_DISPLAY_SCALE])
	if high_filter_name != EXPECTED_HIGH_FILTER:
		_fail("quality_tier_high_filter:%s expected=%s" % [high_filter_name, EXPECTED_HIGH_FILTER])
	if low_filter_name != EXPECTED_LOW_FILTER:
		_fail("quality_tier_low_filter:%s expected=%s" % [low_filter_name, EXPECTED_LOW_FILTER])
	var high_filter_mode := _filter_mode_from_name(high_filter_name)
	var low_filter_mode := _filter_mode_from_name(low_filter_name)
	var high_team_name := "blue"
	var low_team_name := "red"
	var high_team_color := _team_color(high_team_name)
	var low_team_color := _team_color(low_team_name)
	var high_result := _make_atlas_frame_sprite(
		str(high_atlas.get("beauty", "")),
		str(high_atlas.get("mask", "")),
		high_cell,
		0,
		1,
		Vector2(340, 642),
		high_scale,
		high_filter_mode,
		high_team_color
	)
	var low_result := _make_atlas_frame_sprite(
		str(low_atlas.get("beauty", "")),
		str(low_atlas.get("mask", "")),
		low_cell,
		0,
		1,
		Vector2(760, 642),
		low_scale,
		low_filter_mode,
		low_team_color
	)
	var high_sprite: Sprite2D = high_result["sprite"]
	var low_sprite: Sprite2D = low_result["sprite"]
	var expected_high_size := Vector2(columns * EXPECTED_HIGH_CELL, rows * EXPECTED_HIGH_CELL)
	var expected_low_size := Vector2(columns * EXPECTED_LOW_CELL, rows * EXPECTED_LOW_CELL)
	var high_size_ok: bool = high_result["beauty_loaded"] and high_result["mask_loaded"] and high_result["beauty_size"] == expected_high_size and high_result["mask_size"] == expected_high_size
	var low_size_ok: bool = low_result["beauty_loaded"] and low_result["mask_loaded"] and low_result["beauty_size"] == expected_low_size and low_result["mask_size"] == expected_low_size
	if not high_size_ok:
		_fail("quality_tier_high_atlas_size:%s mask=%s expected=%s" % [str(high_result["beauty_size"]), str(high_result["mask_size"]), str(expected_high_size)])
	if not low_size_ok:
		_fail("quality_tier_low_atlas_size:%s mask=%s expected=%s" % [str(low_result["beauty_size"]), str(low_result["mask_size"]), str(expected_low_size)])
	var high_sprite_ok: bool = high_sprite != null and high_sprite.texture_filter == high_filter_mode and high_sprite.scale.is_equal_approx(Vector2(high_scale, high_scale)) and high_sprite.material is ShaderMaterial
	var low_sprite_ok: bool = low_sprite != null and low_sprite.texture_filter == low_filter_mode and low_sprite.scale.is_equal_approx(Vector2(low_scale, low_scale)) and low_sprite.material is ShaderMaterial
	if not high_sprite_ok:
		_fail("quality_tier_high_sprite_contract")
	if not low_sprite_ok:
		_fail("quality_tier_low_sprite_contract")
	if high_sprite != null:
		active_scene.add_child(high_sprite)
	if low_sprite != null:
		active_scene.add_child(low_sprite)
	_add_soft_shadow(shadow_layer, Vector2(340, 642), Vector2(0.68, 0.30), 0.80)
	_add_soft_shadow(shadow_layer, Vector2(760, 642), Vector2(0.68, 0.30), 0.80)
	var high_atlas_loaded: bool = bool(high_result["beauty_loaded"]) and bool(high_result["mask_loaded"]) and high_size_ok and high_sprite_ok
	var low_atlas_loaded: bool = bool(low_result["beauty_loaded"]) and bool(low_result["mask_loaded"]) and low_size_ok and low_sprite_ok
	var high_mask_loaded: bool = bool(high_result["mask_loaded"])
	var low_mask_loaded: bool = bool(low_result["mask_loaded"])
	var quality_pass: bool = high_atlas_loaded and low_atlas_loaded and high_mask_loaded and low_mask_loaded and high_cell == EXPECTED_HIGH_CELL and low_cell == EXPECTED_LOW_CELL and is_equal_approx(high_scale, EXPECTED_HIGH_DISPLAY_SCALE) and is_equal_approx(low_scale, EXPECTED_LOW_DISPLAY_SCALE) and high_filter_name == EXPECTED_HIGH_FILTER and low_filter_name == EXPECTED_LOW_FILTER
	if not quality_pass:
		_fail("quality_tier_contract")
	_log_line("QUALITY_TIER_CHECK high_atlas_loaded=%s low_atlas_loaded=%s high_mask_loaded=%s low_mask_loaded=%s high_cell=%d low_cell=%d high_display_scale=%.1f low_display_scale=%.1f high_filter=%s low_filter=%s high_team=%s low_team=%s pass=%s" % [str(high_atlas_loaded), str(low_atlas_loaded), str(high_mask_loaded), str(low_mask_loaded), high_cell, low_cell, high_scale, low_scale, high_filter_name, low_filter_name, high_team_name, low_team_name, str(quality_pass)])

	# Clean viewport capture without technical description bars.
	await _save_screenshot("05_teamcolor_quality_tiers_1280x720.png", Vector2i(1280, 720), CLEAN_SCREENSHOT_DIR)

	var ui := _make_ui_layer()
	_add_text_panel(
		ui,
		"LOCAL TEAM COLOR MASK + HIGH / LOW QUALITY TIER\nOnly headband, waist/hanging sash, arm band and wrist band are recoloured; skin, linen, wood, bronze and eyes stay original.",
		Vector2(18, 12),
		Vector2(980, 62),
		17
	)
	for idx in range(team_sequence.size()):
		var color := _team_color(team_sequence[idx])
		_add_small_label(ui, team_labels[idx], Vector2(xs[idx] - 80, 315), Vector2(160, 24), 17, Color(color.r, color.g, color.b, 1.0))
	_add_small_label(ui, "LOCAL MASK APPLIED", Vector2(470, 88), Vector2(340, 24), 15, Color(0.90, 0.90, 0.82))
	var divider := ColorRect.new()
	divider.color = Color(0.35, 0.40, 0.40, 0.65)
	divider.position = Vector2(80, 360)
	divider.size = Vector2(1120, 2)
	ui.add_child(divider)
	_add_small_label(ui, "HIGH TIER | 256px atlas cell | blue team | linear", Vector2(120, 392), Vector2(440, 26), 16, Color(0.92, 0.92, 0.84))
	_add_small_label(ui, "LOW TIER | 128px atlas cell shown at 2x | red team | nearest", Vector2(600, 392), Vector2(440, 26), 16, Color(0.92, 0.92, 0.84))
	_add_text_panel(
		ui,
		"Tier swap loads separate beauty+mask atlases with same anchor/silhouette. Low tier uses nearest filter and 128px cells.",
		Vector2(240, 665),
		Vector2(800, 38),
		13,
		Color(0.88, 0.88, 0.82, 0.94)
	)
	await _save_screenshot("05_teamcolor_quality_tiers_annotated_1280x720.png", Vector2i(1280, 720), ANNOTATED_SCREENSHOT_DIR)

func _add_ax_line(parent: Node2D, pts: Array, color: Color, width: float) -> Line2D:
	var line := Line2D.new()
	var arr := PackedVector2Array()
	for pt in pts:
		arr.append(pt)
	line.points = arr
	line.width = width
	line.default_color = color
	line.antialiased = true
	parent.add_child(line)
	return line

func _capture_orientation_compass() -> void:
	await _set_window_size(1280, 720)
	await _prepare_scene(Color(0.10, 0.13, 0.15, 1.0))
	var table: Dictionary = manifest.get("direction_table", {})
	var directions: Array = manifest["directions"]
	var expected_order := ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
	var order_ok := directions == expected_order and table.size() == 8
	var n_vec := Vector2(0, 0)
	var s_vec := Vector2(0, 0)
	var e_vec := Vector2(0, 0)
	var w_vec := Vector2(0, 0)
	if table.has("N"):
		var nv: Array = table["N"]["screen_unit_vector"]
		n_vec = Vector2(float(nv[0]), float(nv[1]))
	if table.has("S"):
		var sv: Array = table["S"]["screen_unit_vector"]
		s_vec = Vector2(float(sv[0]), float(sv[1]))
	if table.has("E"):
		var ev: Array = table["E"]["screen_unit_vector"]
		e_vec = Vector2(float(ev[0]), float(ev[1]))
	if table.has("W"):
		var wv: Array = table["W"]["screen_unit_vector"]
		w_vec = Vector2(float(wv[0]), float(wv[1]))
	var signs_ok := n_vec.y < -0.99 and s_vec.y > 0.99 and e_vec.x > 0.99 and w_vec.x < -0.99

	var draw_root := Node2D.new()
	draw_root.name = "OrientationCompassDraw"
	active_scene.add_child(draw_root)
	# 1) Logical grid axes i/j using the configured 2:1 projection (screen x right, y down).
	var grid_origin := Vector2(760.0, 300.0)
	for i in range(-2, 3):
		for j in range(-2, 3):
			var c := grid_origin + Vector2((i - j) * 36.0, (i + j) * 18.0)
			_add_ax_line(draw_root, [c + Vector2(0, -18), c + Vector2(36, 0), c + Vector2(0, 18), c + Vector2(-36, 0), c + Vector2(0, -18)], Color(0.35, 0.43, 0.45, 0.7), 1.2)
	var tip_i := grid_origin + Vector2(64.0, 32.0) * 2.0
	var tip_j := grid_origin + Vector2(-64.0, 32.0) * 2.0
	_add_ax_line(draw_root, [grid_origin, tip_i], Color(1.0, 0.78, 0.32, 1.0), 4.0)
	_add_ax_line(draw_root, [grid_origin, tip_j], Color(0.42, 0.78, 1.0, 1.0), 4.0)
	_add_ax_line(draw_root, [grid_origin + Vector2(-6, 0), grid_origin + Vector2(6, 0)], Color(1.0, 0.35, 0.72, 1.0), 3.0)
	_add_ax_line(draw_root, [grid_origin + Vector2(0, -6), grid_origin + Vector2(0, 6)], Color(1.0, 0.35, 0.72, 1.0), 3.0)

	# 2) Screen compass with projected 8-direction arrows from the single-source direction table.
	var compass_center := Vector2(320.0, 300.0)
	var ring_pts: Array = []
	for idx in range(49):
		var ang := TAU * float(idx) / 48.0
		ring_pts.append(compass_center + Vector2(cos(ang), sin(ang)) * 118.0)
	_add_ax_line(draw_root, ring_pts, Color(0.45, 0.52, 0.54, 0.9), 2.0)
	_add_ax_line(draw_root, [compass_center + Vector2(-120, 0), compass_center + Vector2(120, 0)], Color(0.32, 0.40, 0.42, 0.9), 1.0)
	_add_ax_line(draw_root, [compass_center + Vector2(0, -120), compass_center + Vector2(0, 120)], Color(0.32, 0.40, 0.42, 0.9), 1.0)
	if table.size() == 8:
		for dir_name in directions:
			var entry: Dictionary = table[dir_name]
			var sv: Array = entry["screen_unit_vector"]
			var uv := Vector2(float(sv[0]), float(sv[1]))
			var tip := compass_center + uv * 104.0
			_add_ax_line(draw_root, [compass_center, tip], Color(1.0, 0.78, 0.32, 1.0), 3.0)
			_add_ax_line(draw_root, [tip, tip - uv * 10.0 + Vector2(-uv.y, uv.x) * 5.0], Color(1.0, 0.86, 0.52, 1.0), 2.5)
			_add_ax_line(draw_root, [tip, tip - uv * 10.0 - Vector2(-uv.y, uv.x) * 5.0], Color(1.0, 0.86, 0.52, 1.0), 2.5)

	# 3) Eight idle frames in strict N..NW order, showing N=back / S=front / E=right / W=left.
	var anchor_arr: Array = manifest["assets"]["villager"]["anchor_px"]
	var anchor := Vector2(float(anchor_arr[0]), float(anchor_arr[1]))
	var xs := [92.0, 250.0, 408.0, 566.0, 724.0, 882.0, 1040.0, 1198.0]
	for idx in range(directions.size()):
		var dir := str(directions[idx])
		var color := _team_color(["blue", "red", "gold", "teal"][idx % 4])
		var sprite := Sprite2D.new()
		sprite.centered = false
		sprite.offset = -anchor
		sprite.position = Vector2(xs[idx], 640.0)
		sprite.scale = Vector2(0.72, 0.72)
		sprite.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR
		active_scene.add_child(sprite)
		_apply_unit_frame(sprite, dir, "idle", 2, color)
		_add_soft_shadow(sprite.get_parent(), Vector2(xs[idx], 630.0), Vector2(0.45, 0.19), 0.75)

	var ui := _make_ui_layer()
	_add_text_panel(
		ui,
		"ORIENTATION COMPASS & EIGHT-DIRECTION PROOF | Godot 4.8 runtime | M1B-R3\nLogical grid i/j -> Blender world -> screen (y down). Order N, NE, E, SE, S, SW, W, NW. N shows back, S shows front, E faces right, W faces left.",
		Vector2(18, 12),
		Vector2(1240, 62),
		16
	)
	_add_small_label(ui, "1) LOGICAL GRID AXES i/j\n+i -> screen (+64, +32)\n+j -> screen (-64, +32)", Vector2(600, 76), Vector2(330, 70), 13, Color(0.92, 0.92, 0.82))
	_add_small_label(ui, "2) SCREEN COMPASS (N up, E right)\nprojected screen_unit_vector arrows", Vector2(145, 76), Vector2(350, 54), 13, Color(0.92, 0.92, 0.82))
	_add_small_label(ui, "N", Vector2(305, 170), Vector2(30, 22), 16, Color(0.98, 0.90, 0.60))
	_add_small_label(ui, "S", Vector2(305, 410), Vector2(30, 22), 16, Color(0.98, 0.90, 0.60))
	_add_small_label(ui, "E", Vector2(430, 288), Vector2(30, 22), 16, Color(0.98, 0.90, 0.60))
	_add_small_label(ui, "W", Vector2(175, 288), Vector2(30, 22), 16, Color(0.98, 0.90, 0.60))
	for idx in range(directions.size()):
		var dir := str(directions[idx])
		_add_small_label(ui, dir, Vector2(xs[idx] - 36, 532), Vector2(72, 24), 17, Color(0.96, 0.88, 0.62))
	_add_text_panel(
		ui,
		"3) RENDERED IDLE FRAMES | order N, NE, E, SE, S, SW, W, NW | anchor (128, 208) | same model/camera | local Team Color Mask",
		Vector2(18, 494),
		Vector2(1240, 32),
		14
	)
	_add_small_label(ui, "N = BACK", Vector2(60, 668), Vector2(130, 22), 14, Color(0.72, 0.86, 1.0))
	_add_small_label(ui, "S = FRONT", Vector2(690, 668), Vector2(150, 22), 14, Color(1.0, 0.74, 0.68))
	_add_small_label(ui, "E = RIGHT", Vector2(372, 668), Vector2(130, 22), 14, Color(0.90, 0.92, 0.84))
	_add_small_label(ui, "W = LEFT", Vector2(1000, 668), Vector2(130, 22), 14, Color(0.90, 0.92, 0.84))
	_log_line("ORIENTATION_COMPASS_CHECK order=%s n_up=%s s_down=%s e_right=%s w_left=%s ok=%s" % [",".join(directions), str(n_vec.y < -0.99), str(s_vec.y > 0.99), str(e_vec.x > 0.99), str(w_vec.x < -0.99), str(order_ok and signs_ok)])
	if not (order_ok and signs_ok):
		_fail("orientation_compass_contract")
	await _save_screenshot("07_orientation_compass_annotated_1280x720.png", Vector2i(1280, 720), ANNOTATED_SCREENSHOT_DIR)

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
	world_root.position = view_size * 0.5 + Vector2(0, 35)
	active_scene.add_child(world_root)
	var layer := _build_tilemap(world_root)
	terrain_layer_ref = layer
	var layers := _make_world_layers(world_root)
	var shadows: Node2D = layers["shadows"]
	var ysort: Node2D = layers["ysort"]
	var gold := _team_color("gold")
	var blue := _team_color("blue")
	_add_town_center(ysort, shadows, proj.cell_to_local(Vector2(1, 1)), gold, 1.0)
	_add_palm(ysort, shadows, proj.cell_to_local(Vector2(5, 0)), 0.86)
	_add_unit(ysort, shadows, proj.cell_to_local(Vector2(-4, 2)), "NE", "idle", 0, blue, 1.0, 0.36)
	# 5x5 visual footprint outline around the town center anchor (logic footprint UNSET).
	var footprint := Line2D.new()
	var fp_pts := PackedVector2Array()
	for corner in [Vector2(-2.5, -2.5), Vector2(2.5, -2.5), Vector2(2.5, 2.5), Vector2(-2.5, 2.5)]:
		fp_pts.append(Vector2((corner.x - corner.y) * 64.0, (corner.x + corner.y) * 32.0))
	fp_pts.append(fp_pts[0])
	footprint.points = fp_pts
	footprint.width = 2.4
	footprint.default_color = Color(1.0, 0.78, 0.28, 0.92)
	footprint.antialiased = true
	footprint.position = proj.cell_to_local(Vector2(1, 1))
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
		"Overlay: cyan crosses = expected cell centers; cyan diamonds = 128x64 cells; magenta = origin (0,0).\nGold diamond = 5x5 visual footprint PLACEHOLDER (logic footprint UNSET); blue ring = unit foot anchor selection circle.",
		Vector2(18, view_size.y - 66),
		Vector2(870, 52),
		14,
		Color(0.90, 0.88, 0.78, 0.95)
	)
	await _save_screenshot("06_grid_calibration_annotated_1280x720.png", Vector2i(1280, 720), ANNOTATED_SCREENSHOT_DIR)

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
	await _capture_scale_zoom()
	await _capture_tree_occlusion()
	await _capture_building_occlusion()
	await _capture_directions()
	await _capture_team_and_quality()
	await _capture_calibration()
	await _capture_orientation_compass()
	await _set_window_size(1280, 720)

	if failures.is_empty():
		_log_line("GODOT_PROTOTYPE_OK clean_screenshots=%d annotated_screenshots=%d failures=0" % [clean_screenshot_count, annotated_screenshot_count])
		_write_log()
		get_tree().quit(0)
	else:
		_log_line("GODOT_PROTOTYPE_FAIL count=%d details=%s" % [failures.size(), str(failures)])
		_write_log()
		get_tree().quit(1)
