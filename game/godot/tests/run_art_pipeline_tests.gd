extends SceneTree

const ArtCatalogScript = preload("res://scripts/presentation/art_catalog.gd")
const AudioManager = preload("res://scripts/audio/audio_manager.gd")
const MANIFEST_PATH := "res://assets/art/ART_MANIFEST.json"
const LICENSES_PATH := "res://assets/art/ART_LICENSES.json"

var checks: int = 0
var failures: Array[String] = []


func _initialize() -> void:
	call_deferred("_run")


func _run() -> void:
	var manifest_raw: Variant = JSON.parse_string(FileAccess.get_file_as_string(MANIFEST_PATH))
	_check(manifest_raw is Dictionary, "art manifest loads as JSON")
	if not manifest_raw is Dictionary:
		_finish()
		return
	var manifest := manifest_raw as Dictionary
	_check(str(manifest.get("art_profile_version", "")) == "temperate_v1", "art profile version is pinned")
	_check(str(manifest.get("source_type", "")) == "project_original_procedural_vector", "manifest declares original procedural source")
	var generator := str(manifest.get("generator", ""))
	_check(generator == "tools/generate_art_assets.py" and FileAccess.file_exists(ProjectSettings.globalize_path("res://../../" + generator)), "art generator exists at recorded path")
	var atlases: Array = manifest.get("atlases", [])
	_check(atlases.size() == 1, "manifest declares one terrain/resource atlas")
	if atlases.is_empty() or not atlases[0] is Dictionary:
		_finish()
		return
	var atlas := atlases[0] as Dictionary
	var atlas_file := str(atlas.get("file", ""))
	var source_file := str(atlas.get("source_file", ""))
	var atlas_abs := ProjectSettings.globalize_path(atlas_file)
	var source_abs := ProjectSettings.globalize_path(source_file)
	_check(FileAccess.file_exists(atlas_abs), "exported PNG atlas exists")
	_check(FileAccess.file_exists(source_abs), "vector SVG source exists")
	var atlas_bytes := FileAccess.get_file_as_bytes(atlas_abs) if FileAccess.file_exists(atlas_abs) else PackedByteArray()
	_check(atlas_bytes.size() > 24, "atlas PNG has payload")
	if atlas_bytes.size() >= 24:
		_check(atlas_bytes[0] == 137 and atlas_bytes[1] == 80 and atlas_bytes[2] == 78 and atlas_bytes[3] == 71, "atlas starts with PNG signature")
		var width := (int(atlas_bytes[16]) << 24) | (int(atlas_bytes[17]) << 16) | (int(atlas_bytes[18]) << 8) | int(atlas_bytes[19])
		var height := (int(atlas_bytes[20]) << 24) | (int(atlas_bytes[21]) << 16) | (int(atlas_bytes[22]) << 8) | int(atlas_bytes[23])
		var expected_size: Array = atlas.get("size", [])
		_check(expected_size.size() == 2 and width == int(expected_size[0]) and height == int(expected_size[1]), "atlas dimensions match manifest")
		_check(width == 2048 and height == 2048, "atlas reserves predicted 2048x2048 frame layout")
	_check(FileAccess.get_sha256(atlas_abs) == str(atlas.get("sha256", "")), "atlas SHA-256 matches manifest")
	_check(FileAccess.get_sha256(source_abs) == str(atlas.get("source_sha256", "")), "SVG source SHA-256 matches manifest")

	var licenses_raw: Variant = JSON.parse_string(FileAccess.get_file_as_string(LICENSES_PATH))
	_check(licenses_raw is Dictionary, "art license manifest loads")
	var license_map: Dictionary = {}
	if licenses_raw is Dictionary:
		for raw_license in (licenses_raw as Dictionary).get("licenses", []):
			if raw_license is Dictionary:
				license_map[str((raw_license as Dictionary).get("license_id", ""))] = raw_license as Dictionary
	_check(license_map.has("project_original_procedural_vector") and bool((license_map.get("project_original_procedural_vector", {}) as Dictionary).get("commercial_use_allowed", false)), "original art license allows commercial use")
	var licensed_asset_ids: Dictionary = {}
	if licenses_raw is Dictionary:
		for raw_license_asset in (licenses_raw as Dictionary).get("assets", []):
			if raw_license_asset is Dictionary:
				var license_asset := raw_license_asset as Dictionary
				var licensed_id := str(license_asset.get("asset_id", ""))
				licensed_asset_ids[licensed_id] = license_asset
				_check(str(license_asset.get("atlas_sha256", "")) == str(atlas.get("sha256", "")), "license asset references current atlas hash: %s" % licensed_id)

	var assets: Array = manifest.get("assets", [])
	_check(assets.size() == 173, "art manifest contains the completed 173-frame production slice")
	var atlas_grid: Dictionary = manifest.get("atlas_grid", {})
	_check(int(atlas_grid.get("columns", 0)) == 16 and int(atlas_grid.get("rows", 0)) == 16 and int(atlas_grid.get("cell_size", 0)) == 128, "manifest records 2048x2048 grid as 16x16 cells")
	_check(int(atlas_grid.get("total_slots", 0)) == 256 and int(atlas_grid.get("used_slots", 0)) == assets.size(), "atlas grid accounts for all 256 slots with 173 used")
	var assets_by_id: Dictionary = {}
	var terrain_roles: Dictionary = {}
	var resource_tags: Dictionary = {}
	var placed_rects: Array[Rect2] = []
	var animation_groups: Dictionary = {}
	for raw_asset in assets:
		if not raw_asset is Dictionary:
			continue
		var asset := raw_asset as Dictionary
		var asset_id := str(asset.get("asset_id", ""))
		_check(not asset_id.is_empty() and not assets_by_id.has(asset_id), "asset id is unique and non-empty: %s" % asset_id)
		assets_by_id[asset_id] = asset
		_check(str(asset.get("source_type", "")) == "project_original_procedural_vector", "asset declares original source: %s" % asset_id)
		_check(str(asset.get("license_id", "")) == "project_original_procedural_vector", "asset references original license: %s" % asset_id)
		var frame: Dictionary = asset.get("frame", {})
		var rect := Rect2(float(frame.get("x", 0)), float(frame.get("y", 0)), float(frame.get("w", 0)), float(frame.get("h", 0)))
		_check(rect.size.x > 0.0 and rect.size.y > 0.0, "frame has positive size: %s" % asset_id)
		_check(rect.position.x >= 0.0 and rect.position.y >= 0.0 and rect.end.x <= 2048.0 and rect.end.y <= 2048.0, "frame stays inside atlas: %s" % asset_id)
		var overlaps := false
		for existing_rect in placed_rects:
			if rect.intersects(existing_rect):
				overlaps = true
				break
		_check(not overlaps, "frame rectangles do not overlap: %s" % asset_id)
		placed_rects.append(rect)
		var anchor_raw: Array = asset.get("render_anchor", [])
		_check(anchor_raw.size() == 2 and float(anchor_raw[0]) >= 0.0 and float(anchor_raw[0]) <= 1.0 and float(anchor_raw[1]) >= 0.0 and float(anchor_raw[1]) <= 1.0, "render anchor stays normalized: %s" % asset_id)
		_check(str(asset.get("hash_scope", "")) == "atlas_png" and str(asset.get("sha256", "")) == str(atlas.get("sha256", "")), "asset hash references exported atlas: %s" % asset_id)
		var lod: Dictionary = asset.get("lod", {})
		_check(lod.has("low") and lod.has("medium") and lod.has("high"), "asset declares low/medium/high LOD: %s" % asset_id)
		_check(licensed_asset_ids.has(asset_id), "manifest frame is registered in art license manifest: %s" % asset_id)
		_check(str(asset.get("vector_body_sha256", "")).length() == 64, "asset records vector body digest: %s" % asset_id)
		var animation_group_id := str(asset.get("animation_group_id", ""))
		if not animation_group_id.is_empty():
			_check(int(asset.get("animation_frame", -1)) >= 0, "animation frame index is non-negative: %s" % asset_id)
			_check(int(asset.get("frame_duration_ms", 0)) > 0, "animation frame carries a positive duration: %s" % asset_id)
			if not animation_groups.has(animation_group_id):
				animation_groups[animation_group_id] = []
			(animation_groups[animation_group_id] as Array).append(asset)
		var terrain_role := str(asset.get("terrain_role", ""))
		if not terrain_role.is_empty():
			terrain_roles[terrain_role] = asset_id
		if str(asset.get("kind", "")) == "resource" and str(asset.get("render_state", "")) == "normal":
			for tag in asset.get("content_tags", []):
				resource_tags[str(tag)] = asset_id

	for raw_asset in assets:
		if raw_asset is Dictionary:
			var asset := raw_asset as Dictionary
			var asset_id := str(asset.get("asset_id", ""))
			var lod: Dictionary = asset.get("lod", {})
			for tier in ["low", "medium", "high"]:
				_check(assets_by_id.has(str(lod.get(tier, ""))), "LOD target exists: %s/%s" % [asset_id, tier])
			if str(asset.get("kind", "")) == "resource" and str(asset.get("render_state", "")) == "normal":
				var depleted_id := str(asset.get("depleted_asset_id", ""))
				_check(not depleted_id.is_empty() and assets_by_id.has(depleted_id), "resource declares existing depleted variant: %s" % asset_id)

		# Terrain themes, resources, decor/natural props and every animation group.
	for theme_prefix in ["terrain", "terrain.highland"]:
		for suffix in ["a", "b", "c"]:
			_check(assets_by_id.has("%s.grass.%s" % [theme_prefix, suffix]), "terrain theme has grass variant: %s/%s" % [theme_prefix, suffix])
		for role_id in ["transition.dirt", "road", "rock", "water.shallow", "shore"]:
			_check(assets_by_id.has("%s.%s" % [theme_prefix, role_id]), "terrain theme has full role frame: %s/%s" % [theme_prefix, role_id])
			_check(assets_by_id.has("%s.%s.low" % [theme_prefix, role_id]), "terrain theme has low role frame: %s/%s" % [theme_prefix, role_id])
		_check(assets_by_id.has("%s.grass.low" % theme_prefix), "terrain theme has low grass frame: %s" % theme_prefix)
	for required_tag in ["tag.resource.wood", "tag.resource.food", "tag.resource.gold"]:
		_check(resource_tags.has(required_tag), "resource tag maps to original sprite: %s" % required_tag)
	for resource_id in ["resource.wood.tree", "resource.food.bush", "resource.gold.mine"]:
		_check(assets_by_id.has(resource_id), "resource normal frame exists: %s" % resource_id)
		_check(assets_by_id.has(resource_id + ".depleted"), "resource depleted frame exists: %s" % resource_id)
		_check(assets_by_id.has(resource_id + ".low"), "resource low frame exists: %s" % resource_id)
	for required_vfx in [
		"resource.gather.spark", "vfx.melee_hit", "vfx.arrow_flight", "vfx.arrow_hit",
		"vfx.building_destroyed", "vfx.gather_pulse", "vfx.build_hammer",
		"vfx.command_move", "vfx.command_attack", "vfx.attack_move", "vfx.repair_spark",
		"vfx.building_completed", "vfx.age_researched", "vfx.tech_researched", "vfx.unit_died",
	]:
		_check(assets_by_id.has(required_vfx), "original VFX frame exists: %s" % required_vfx)
	for required_prop in [
		"natural.rock", "natural.rock.large", "natural.rock.highland", "natural.rock.highland.large",
		"decor.grass.tuft", "decor.pebbles", "decor.flowers", "decor.dry_grass", "decor.shrubs",
	]:
		_check(assets_by_id.has(required_prop), "natural/decor prop frame exists: %s" % required_prop)

	var expected_group_sizes: Dictionary = {}
	var unit_prefixes := [
		"unit.worker", "unit.swordsman", "unit.archer", "unit.spearman",
		"unit.light_cavalry", "unit.heavy_cavalry", "unit.siege_ram",
	]
	for unit_prefix in unit_prefixes:
		for state_name in ["idle", "move", "attack"]:
			expected_group_sizes["%s.%s" % [unit_prefix, state_name]] = 3
		expected_group_sizes["%s.hit" % unit_prefix] = 2
		expected_group_sizes["%s.death" % unit_prefix] = 2
	expected_group_sizes["unit.worker.gather"] = 3
	_check(animation_groups.size() == expected_group_sizes.size(), "manifest declares 36 complete unit animation groups")
	for group_id in expected_group_sizes:
		var group: Array = animation_groups.get(group_id, [])
		var expected_size := int(expected_group_sizes[group_id])
		_check(group.size() == expected_size, "unit animation group has expected frame count: %s" % str(group_id))
		if group.size() != expected_size:
			continue
		group.sort_custom(func(a: Dictionary, b: Dictionary) -> bool:
			return int(a.get("animation_frame", 0)) < int(b.get("animation_frame", 0))
		)
		var duration := int((group[0] as Dictionary).get("frame_duration_ms", 0))
		var profile_id := str((group[0] as Dictionary).get("visual_profile_id", ""))
		var state_name := str((group[0] as Dictionary).get("render_state", ""))
		var anchor: Array = (group[0] as Dictionary).get("render_anchor", [])
		var scale := float((group[0] as Dictionary).get("display_scale", 0.0))
		_check(duration > 0, "animation group has positive frame duration: %s" % str(group_id))
		var body_hashes: Dictionary = {}
		for frame_index in range(expected_size):
			var frame_asset := group[frame_index] as Dictionary
			var suffix := "" if frame_index == 0 else (".b" if frame_index == 1 else ".c")
			_check(str(frame_asset.get("asset_id", "")) == str(group_id) + suffix, "animation frame uses explicit stable asset id: %s/%d" % [str(group_id), frame_index])
			_check(int(frame_asset.get("animation_frame", -1)) == frame_index, "animation frame index is ordered: %s/%d" % [str(group_id), frame_index])
			_check(int(frame_asset.get("frame_duration_ms", 0)) == duration, "animation frames share duration: %s/%d" % [str(group_id), frame_index])
			_check(str(frame_asset.get("visual_profile_id", "")) == profile_id and str(frame_asset.get("render_state", "")) == state_name, "animation frames keep profile and state: %s/%d" % [str(group_id), frame_index])
			_check((frame_asset.get("render_anchor", []) as Array) == anchor and is_equal_approx(float(frame_asset.get("display_scale", 0.0)), scale), "animation frames keep anchor and display scale: %s/%d" % [str(group_id), frame_index])
			var body_hash := str(frame_asset.get("vector_body_sha256", ""))
			_check(not body_hashes.has(body_hash), "animation group contains distinct vector bodies: %s/%d" % [str(group_id), frame_index])
			body_hashes[body_hash] = true

	var catalog = ArtCatalogScript.new()
	_check(bool(catalog.ensure_loaded()), "art catalog loads 2048x2048 atlas and frames")
	_check(int(catalog.frame_count()) == assets.size(), "catalog registers every manifest frame")
	_check(catalog.atlas_texture() != null and catalog.atlas_sha256() == str(atlas.get("sha256", "")), "catalog retains atlas texture and hash")
	_check(catalog.atlas_dimensions() == Vector2i(2048, 2048), "catalog reports expanded atlas dimensions")
	_check(catalog.atlas_uncompressed_bytes_estimate() == 2048 * 2048 * 4, "catalog reports 16 MiB uncompressed atlas estimate")
	_check(int(catalog.load_time_usec()) >= 0, "catalog records load timing")
	var atlas_image: Image = catalog.atlas_texture().get_image() if catalog.atlas_texture() != null else null
	_check(atlas_image != null and atlas_image.get_width() == 2048 and atlas_image.get_height() == 2048, "catalog exposes raster pixels for frame containment validation")
	var slot_edge_bleed := 0
	if atlas_image != null:
		for raw_asset in assets:
			if not raw_asset is Dictionary:
				continue
			var asset := raw_asset as Dictionary
			if str(asset.get("kind", "")) == "terrain":
				continue
			var frame: Dictionary = asset.get("frame", {})
			var slot_x := (int(frame.get("x", 0)) / 128) * 128
			var slot_y := (int(frame.get("y", 0)) / 128) * 128
			for offset in range(128):
				if atlas_image.get_pixel(slot_x + offset, slot_y).a > 0.0 or atlas_image.get_pixel(slot_x + offset, slot_y + 127).a > 0.0 or atlas_image.get_pixel(slot_x, slot_y + offset).a > 0.0 or atlas_image.get_pixel(slot_x + 127, slot_y + offset).a > 0.0:
					slot_edge_bleed += 1
					break
	_check(slot_edge_bleed == 0, "every non-terrain frame stays inside its 128px atlas slot without edge clipping or bleed")

	var terrain_lod_pairs := [
		["terrain.grass.a", "terrain.grass.low"], ["terrain.grass.b", "terrain.grass.low"], ["terrain.grass.c", "terrain.grass.low"],
		["terrain.transition.dirt", "terrain.transition.dirt.low"], ["terrain.road", "terrain.road.low"],
		["terrain.rock", "terrain.rock.low"], ["terrain.water.shallow", "terrain.water.shallow.low"], ["terrain.shore", "terrain.shore.low"],
		["terrain.highland.grass.a", "terrain.highland.grass.low"], ["terrain.highland.grass.b", "terrain.highland.grass.low"], ["terrain.highland.grass.c", "terrain.highland.grass.low"],
		["terrain.highland.transition.dirt", "terrain.highland.transition.dirt.low"], ["terrain.highland.road", "terrain.highland.road.low"],
		["terrain.highland.rock", "terrain.highland.rock.low"], ["terrain.highland.water.shallow", "terrain.highland.water.shallow.low"], ["terrain.highland.shore", "terrain.highland.shore.low"],
	]
	for lod_pair in terrain_lod_pairs:
		var high_terrain := str(lod_pair[0])
		var low_terrain := str(lod_pair[1])
		_check(str(catalog.resolve_frame_id(high_terrain, "low")) == low_terrain, "catalog resolves terrain low LOD: %s" % high_terrain)
		_check(str(catalog.resolve_frame_id(high_terrain, "medium")) == high_terrain and str(catalog.resolve_frame_id(high_terrain, "high")) == high_terrain, "catalog resolves terrain medium/high LOD: %s" % high_terrain)
	for terrain_role in ["grass", "transition", "road", "rock", "water", "shore"]:
		var meadow_id := str(catalog.terrain_asset_id(terrain_role, 0, "high", 0))
		var highland_id := str(catalog.terrain_asset_id(terrain_role, 0, "high", 1))
		_check(not meadow_id.is_empty() and catalog.has_frame(meadow_id), "catalog maps meadow terrain role: %s" % terrain_role)
		_check(not highland_id.is_empty() and catalog.has_frame(highland_id), "catalog maps highland terrain role: %s" % terrain_role)
		_check(meadow_id != highland_id, "terrain themes resolve distinct frames: %s" % terrain_role)
	_check(str(catalog.terrain_asset_id("water")) == "terrain.water.shallow", "catalog keeps default water mapping")
	_check(str(catalog.terrain_asset_id("grass", 0, "low", 0)) == "terrain.grass.low", "catalog resolves meadow low grass directly")
	_check(str(catalog.terrain_asset_id("grass", 0, "low", 1)) == "terrain.highland.grass.low", "catalog resolves highland low grass directly")
	_check(str(catalog.terrain_prop_id("tuft", 0)) == "decor.grass.tuft" and str(catalog.terrain_prop_id("tuft", 1)) == "decor.dry_grass", "terrain prop mapping distinguishes meadow and highland tufts")
	_check(str(catalog.terrain_prop_id("flowers", 0)) == "decor.flowers" and str(catalog.terrain_prop_id("flowers", 1)) == "decor.shrubs", "terrain prop mapping distinguishes meadow flowers and highland shrubs")
	_check(str(catalog.terrain_prop_id("rock", 0)) == "natural.rock" and str(catalog.terrain_prop_id("rock", 1)) == "natural.rock.highland", "terrain prop mapping distinguishes theme rocks")

	var wood_def := {"tags": ["tag.resource.wood"]}
	var food_def := {"tags": ["tag.resource.food"]}
	var gold_def := {"tags": ["tag.resource.gold"]}
	_check(str(catalog.resource_asset_for_definition(wood_def, false)) == "resource.wood.tree", "catalog maps wood resource by content tag")
	_check(str(catalog.resource_asset_for_definition(wood_def, false, "low")) == "resource.wood.tree.low", "catalog maps low wood resource")
	_check(str(catalog.resource_asset_for_definition(wood_def, true)) == "resource.wood.tree.depleted", "catalog maps depleted wood variant")
	_check(str(catalog.resource_asset_for_definition(food_def, false)) == "resource.food.bush", "catalog maps food resource by content tag")
	_check(str(catalog.resource_asset_for_definition(food_def, false, "low")) == "resource.food.bush.low", "catalog maps low food resource")
	_check(str(catalog.resource_asset_for_definition(food_def, true)) == "resource.food.bush.depleted", "catalog maps depleted food variant")
	_check(str(catalog.resource_asset_for_definition(gold_def, false)) == "resource.gold.mine", "catalog maps gold resource by content tag")
	_check(str(catalog.resource_asset_for_definition(gold_def, false, "low")) == "resource.gold.mine.low", "catalog maps low gold resource")
	_check(str(catalog.resource_asset_for_definition(gold_def, true)) == "resource.gold.mine.depleted", "catalog maps depleted gold variant")
	_check(str(catalog.resource_asset_for_definition({"tags": ["tag.resource.unknown"]}, false)).is_empty(), "unknown resource tag returns empty fallback")
	_check(not catalog.draw_frame(null, "terrain.grass.a", Vector2.ZERO, 1.0), "missing canvas draw returns false safely")
	_check(not catalog.draw_frame(Control.new(), "missing.asset", Vector2.ZERO, 1.0), "missing catalog asset returns false safely")

	for profile_id in [
		"visual.building.core.main_base", "visual.building.core.house", "visual.building.core.barracks",
		"visual.building.core.tower", "visual.building.core.stable", "visual.building.core.siege_workshop",
	]:
		var building_states: Array[String] = catalog.profile_states("building", profile_id)
		for required_state in ["normal", "damaged", "constructing"]:
			_check(required_state in building_states, "building profile contains state: %s/%s" % [profile_id, required_state])

	var sequence_profiles := [
		["visual.unit.core.villager", "unit.core.villager", "unit.worker", true],
		["visual.unit.core.swordsman", "unit.core.swordsman", "unit.swordsman", false],
		["visual.unit.core.archer", "unit.core.archer", "unit.archer", false],
		["visual.unit.core.spearman", "unit.core.spearman", "unit.spearman", false],
		["visual.unit.core.light_cavalry", "unit.core.light_cavalry", "unit.light_cavalry", false],
		["visual.unit.core.heavy_cavalry", "unit.core.heavy_cavalry", "unit.heavy_cavalry", false],
		["visual.unit.core.siege_ram", "unit.core.siege_ram", "unit.siege_ram", false],
	]
	var registry := WarfireContentRegistry.new()
	var errors := registry.load_pack("res://data/content_packs/core.base/manifest.json")
	_check(errors.is_empty(), "content pack remains loadable without art content changes")
	_check(registry.units.size() == 7 and registry.buildings.size() == 6, "content definitions still contain seven units and six buildings")
	for profile_entry in sequence_profiles:
		var profile_id := str(profile_entry[0])
		var definition_id := str(profile_entry[1])
		var prefix := str(profile_entry[2])
		var unit_definition: Dictionary = registry.units.get(definition_id, {})
		var unit_states: Array[String] = catalog.profile_states("unit", profile_id)
		for required_state in ["idle", "move", "attack", "hit", "death"]:
			_check(required_state in unit_states, "unit profile contains state: %s/%s" % [profile_id, required_state])
		for state_name in ["idle", "move", "attack"]:
			_check(catalog.unit_sequence_ids(profile_id, state_name).size() == 3, "unit profile loads three-frame sequence: %s/%s" % [profile_id, state_name])
			_check(catalog.unit_sequence_for_definition(unit_definition, state_name, "high").size() == 3 and catalog.unit_sequence_for_definition(unit_definition, state_name, "medium").size() == 3, "unit plays three frames at medium/high: %s/%s" % [profile_id, state_name])
			_check(catalog.unit_sequence_for_definition(unit_definition, state_name, "low").size() == 1, "unit falls back to one frame at low: %s/%s" % [profile_id, state_name])
		for state_name in ["hit", "death"]:
			_check(catalog.unit_sequence_ids(profile_id, state_name).size() == 2, "unit profile loads two-frame formal state: %s/%s" % [profile_id, state_name])
			_check(catalog.unit_sequence_for_definition(unit_definition, state_name, "high").size() == 2 and catalog.unit_sequence_for_definition(unit_definition, state_name, "medium").size() == 2, "formal state plays two frames at medium/high: %s/%s" % [profile_id, state_name])
			_check(catalog.unit_sequence_for_definition(unit_definition, state_name, "low").size() == 1, "formal state falls back to one frame at low: %s/%s" % [profile_id, state_name])
		if bool(profile_entry[3]):
			_check(catalog.unit_sequence_ids(profile_id, "gather").size() == 3, "villager profile loads three-frame gather sequence")
			_check(catalog.unit_sequence_for_definition(unit_definition, "gather", "high").size() == 3 and catalog.unit_sequence_for_definition(unit_definition, "gather", "low").size() == 1, "villager gather sequence has full and low fallback")
		_check(str(catalog.unit_asset_for_definition(unit_definition, "idle", "high")) == prefix + ".idle", "unit idle resolves to primary frame: %s" % prefix)
	_check(str(catalog.unit_asset_for_definition(registry.units.get("unit.core.swordsman", {}), "attack", "low")) == "unit.swordsman.idle", "low quality degrades attack animation to idle frame")
	_check(str(catalog.unit_asset_for_definition({"visual_profile_id": "visual.unit.core.unknown_elephant"}, "idle", "high")).is_empty(), "unknown unit visual falls back to procedural path")
	for vfx_id in [
		"vfx.melee_hit", "vfx.arrow_flight", "vfx.arrow_hit", "vfx.building_destroyed",
		"vfx.gather_pulse", "vfx.build_hammer", "vfx.command_move", "vfx.command_attack",
		"vfx.attack_move", "vfx.repair_spark", "vfx.building_completed",
		"vfx.age_researched", "vfx.tech_researched", "vfx.unit_died",
	]:
		_check(catalog.has_frame(vfx_id), "catalog resolves original VFX frame: %s" % vfx_id)
	_check(catalog.has_frame("resource.gather.spark"), "catalog resolves gathering spark feedback frame")
	for building_id in registry.buildings:
		var building_definition: Dictionary = registry.buildings[building_id]
		for state_name in ["normal", "damaged", "constructing"]:
			for tier in ["low", "medium", "high"]:
				_check(not str(catalog.building_asset_for_definition(building_definition, state_name, tier)).is_empty(), "building tier resolves every state: %s/%s/%s" % [tier, building_id, state_name])
	_check(str(catalog.building_asset_for_definition(registry.buildings.get("building.core.main_base", {}), "damaged", "high")) == "building.main_base.damaged", "main base definition maps to damaged sprite by visual profile")
	_check(str(catalog.building_asset_for_definition(registry.buildings.get("building.core.tower", {}), "constructing", "high")) == "building.tower.constructing", "tower definition maps to constructing sprite")
	_check(str(catalog.building_asset_for_definition(registry.buildings.get("building.core.stable", {}), "damaged", "high")) == "building.stable.damaged", "stable definition maps to damaged sprite")
	_check(str(catalog.building_asset_for_definition(registry.buildings.get("building.core.siege_workshop", {}), "normal", "high")) == "building.siege_workshop.normal", "siege workshop definition maps to normal sprite")
	_check(str(catalog.unit_asset_for_definition(registry.units.get("unit.core.spearman", {}), "attack", "high")) == "unit.spearman.attack", "spearman definition maps to attack sprite")
	_check(str(catalog.unit_asset_for_definition(registry.units.get("unit.core.light_cavalry", {}), "move", "high")) == "unit.light_cavalry.move", "light cavalry definition maps to move sprite")
	_check(str(catalog.unit_asset_for_definition(registry.units.get("unit.core.heavy_cavalry", {}), "attack", "high")) == "unit.heavy_cavalry.attack", "heavy cavalry definition maps to attack sprite")
	_check(str(catalog.unit_asset_for_definition(registry.units.get("unit.core.siege_ram", {}), "idle", "high")) == "unit.siege_ram.idle", "siege ram definition maps to idle sprite")
	var worker_definition: Dictionary = registry.units.get("unit.core.villager", {})
	var worker_idle_high: Array[Dictionary] = catalog.unit_sequence_for_definition(worker_definition, "idle", "high")
	_check(str(worker_idle_high[0].get("asset_id", "")) == "unit.worker.idle" and str(worker_idle_high[1].get("asset_id", "")) == "unit.worker.idle.b" and str(worker_idle_high[2].get("asset_id", "")) == "unit.worker.idle.c", "catalog preserves explicit key-unit frame order")

	var simulation := WarfireSimulationRunner.new()
	errors = simulation.start_match(registry, "map.warfire_crossroads", [
		{"player_id": 1, "team_id": 1, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team1.slot1", "team_slot": 1},
		{"player_id": 2, "team_id": 2, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team2.slot1", "team_slot": 1},
	], 20261213)
	_check(errors.is_empty(), "crossroads simulation loads for art presentation")
	var view = load("res://scripts/presentation/battlefield_view.gd").new()
	root.add_child(view)
	view.configure(simulation, 1, WarfireInputModeController.new())
	view.art_quality_override = "high"
	_check(view.art_catalog != null and bool(view.art_catalog.is_ready()), "battlefield view attaches loaded art catalog")
	var original_motion_settings := AudioManager.active_settings()
	var animation_settings := original_motion_settings.duplicate(true)
	animation_settings["reduce_motion"] = false
	AudioManager.apply_settings(animation_settings)
	var animation_frames: Array = view._unit_sequence_frames(worker_definition, "idle", "high")
	_check(animation_frames.size() == 3, "battlefield view selects a three-frame key-unit sequence")
	_check(view._unit_sequence_frames(worker_definition, "idle", "low").size() == 1, "battlefield view keeps a single-frame low-quality fallback")
	view.unit_animation_time_override_ms = 0
	var frame_a: String = view._select_unit_sequence_asset(animation_frames, 0)
	view.unit_animation_time_override_ms = int((animation_frames[0] as Dictionary).get("duration_ms", 1))
	var frame_b: String = view._select_unit_sequence_asset(animation_frames, 0)
	view.unit_animation_time_override_ms = int((animation_frames[0] as Dictionary).get("duration_ms", 1)) + int((animation_frames[1] as Dictionary).get("duration_ms", 1))
	var frame_c: String = view._select_unit_sequence_asset(animation_frames, 0)
	var animation_total_ms := int((animation_frames[0] as Dictionary).get("duration_ms", 1)) + int((animation_frames[1] as Dictionary).get("duration_ms", 1)) + int((animation_frames[2] as Dictionary).get("duration_ms", 1))
	view.unit_animation_time_override_ms = animation_total_ms
	var frame_wrapped: String = view._select_unit_sequence_asset(animation_frames, 0)
	_check(frame_a == "unit.worker.idle" and frame_b == "unit.worker.idle.b" and frame_c == "unit.worker.idle.c", "presentation clock advances ordered key-unit frame sequence")
	_check(frame_wrapped == frame_a and frame_a != frame_b and frame_b != frame_c, "presentation animation loops without duplicating frames")
	var tick_before_animation := simulation.world.tick
	view.unit_animation_time_override_ms = 777
	view._select_unit_sequence_asset(animation_frames, 3)
	_check(simulation.world.tick == tick_before_animation, "presentation animation never advances simulation tick")
	view.unit_animation_time_override_ms = -1
	AudioManager.apply_settings(original_motion_settings)
	var role_counts: Dictionary = {}
	for y in range(simulation.map_state.size_cells.y):
		for x in range(simulation.map_state.size_cells.x):
			var role: String = view._terrain_art_role(Vector2i(x, y))
			role_counts[role] = int(role_counts.get(role, 0)) + 1
	_check(int(role_counts.get("grass", 0)) > 0 and int(role_counts.get("transition", 0)) > 0 and int(role_counts.get("road", 0)) > 0, "crossroads exposes grass, transition and road roles")
	_check(int(role_counts.get("water", 0)) > 0 and int(role_counts.get("rock", 0)) > 0, "crossroads blocker patches cover water and rock roles")
	var shore_neighbor_found := false
	for y in range(simulation.map_state.size_cells.y):
		for x in range(simulation.map_state.size_cells.x):
			if view._adjacent_to_water_art(Vector2i(x, y)):
				shore_neighbor_found = true
	_check(shore_neighbor_found and catalog.has_frame("terrain.shore"), "shore transition is available around water blockers")
	for definition_id in registry.resources:
		var definition: Dictionary = registry.resources[definition_id]
		_check(not str(catalog.resource_asset_for_definition(definition, false)).is_empty(), "resource definition has original sprite: %s" % definition_id)
	var metrics: Dictionary = view.get_art_metrics()
	_check(bool(metrics.get("catalog_ready", false)) and int(metrics.get("map_cells", 0)) == 48 * 48, "battlefield reports art catalog metrics and map size")
	_check(str(metrics.get("quality", "")) in ["low", "medium", "high"], "battlefield exposes low/medium/high quality interface")
	_check(metrics.get("atlas_dimensions", Vector2i.ZERO) == Vector2i(2048, 2048), "battlefield reports expanded atlas dimensions for memory estimates")
	_check(int(metrics.get("atlas_uncompressed_bytes_estimate", 0)) == 2048 * 2048 * 4, "battlefield estimates uncompressed atlas memory as 16 MiB")
	_check(int(metrics.get("terrain_theme_variant", -1)) == 1, "crossroads derives its highland terrain palette from decoration seed")
	_check(int(metrics.get("unit_animation_redraw_interval_usec", 0)) == WarfireBattlefieldView.UNIT_ANIMATION_REDRAW_USEC, "battlefield exposes animation redraw cadence")
	_check(bool(metrics.get("vfx_art_assets_enabled", false)) and bool(metrics.get("vfx_motion_enabled", false)), "high quality enables art VFX and motion")
	_check(str(metrics.get("label_rendering_mode", "")) == "deterministic_no_overlap", "battlefield records deterministic label overlap policy")
	_check(view._command_vfx_id("MOVE") == "vfx.command_move" and view._command_vfx_id("ATTACK") == "vfx.command_attack" and view._command_vfx_id("ATTACK_MOVE") == "vfx.attack_move" and view._command_vfx_id("REPAIR") == "vfx.repair_spark", "battlefield maps command feedback to dedicated VFX frames")
	_check(view._pulse_vfx_id("building_destroyed") == "vfx.building_destroyed" and view._pulse_vfx_id("building_completed") == "vfx.building_completed" and view._pulse_vfx_id("age_researched") == "vfx.age_researched" and view._pulse_vfx_id("tech_researched") == "vfx.tech_researched", "battlefield maps world pulses to dedicated VFX frames")
	var base := _find_building(simulation, 1, "tag.main_base")
	_check(base != null, "main base exists for building art state checks")
	if base != null:
		_check(view._building_art_state(base) == "normal", "completed undamaged building resolves normal art state")
		var original_hp := base.hp
		base.hp = 1
		_check(view._building_art_state(base) == "damaged", "low-health building resolves damaged art state")
		base.complete = false
		_check(view._building_art_state(base) == "constructing", "incomplete building resolves constructing art state")
		base.complete = true
		base.hp = original_hp
	var test_unit_id := simulation.spawn_unit(1, "unit.core.swordsman", Vector2i(10, 10))
	var test_unit := simulation.world.get_entity(test_unit_id)
	_check(view._unit_animation_state(test_unit, "high") == "idle", "idle authoritative unit resolves idle sprite state")
	test_unit.order = {"type": "MOVE"}
	_check(view._unit_animation_state(test_unit, "high") == "move", "moving authoritative unit resolves move sprite state")
	test_unit.order = {"type": "ATTACK"}
	_check(view._unit_animation_state(test_unit, "high") == "attack", "attacking authoritative unit resolves attack sprite state")
	view.note_unit_hit(test_unit_id)
	_check(view._unit_animation_state(test_unit, "high") == "hit", "recent damage event resolves hit sprite state")
	_check(view._unit_animation_state(test_unit, "low") == "idle", "low quality suppresses transient hit animation")
	view.art_quality_override = "low"
	var low_metrics: Dictionary = view.get_art_metrics()
	_check(not bool(low_metrics.get("vfx_art_assets_enabled", true)), "low quality disables atlas-backed VFX assets")
	view.art_quality_override = "medium"
	var medium_metrics: Dictionary = view.get_art_metrics()
	_check(bool(medium_metrics.get("vfx_art_assets_enabled", false)), "medium quality keeps atlas-backed VFX assets")
	view.art_quality_override = "high"
	view.add_attack_effect(Vector2i(10, 10), Vector2i(11, 10), 1, "unit.core.archer", true)
	_check(not view.attack_effects.is_empty() and bool(view.attack_effects[-1].get("ranged", false)), "ranged attack effect records projectile presentation")
	view.add_unit_death_effect(Vector2i(10, 10), "unit.core.swordsman", 1)
	_check(not view.unit_death_effects.is_empty() and str(view.unit_death_effects[-1].get("asset_id", "")) == "unit.swordsman.death", "death event resolves authoritative unit death frame")
	_check((view.unit_death_effects[-1].get("frame_entries", []) as Array).size() == 2, "death event carries the two-frame formal death sequence")
	view.add_world_pulse(Vector2i(8, 8), "age_researched", 1)
	_check(not view.pulse_effects.is_empty(), "upgrade event queues world feedback pulse")
	var previous_settings := AudioManager.active_settings()
	var reduced_settings := previous_settings.duplicate(true)
	reduced_settings["reduce_motion"] = true
	AudioManager.apply_settings(reduced_settings)
	_check(not view._vfx_motion_enabled(), "reduced-motion setting disables animated VFX paths")
	view.unit_animation_time_override_ms = 500
	_check(view._select_unit_sequence_asset(animation_frames, 0) == "unit.worker.idle", "reduced motion holds the first unit animation frame")
	view.unit_animation_time_override_ms = -1
	AudioManager.apply_settings(previous_settings)
	_check(view._vfx_motion_enabled() == not bool(previous_settings.get("reduce_motion", false)), "VFX motion preference restores after settings change")
	view._process(1.0)
	_check(view.attack_effects.is_empty() and view.unit_death_effects.is_empty() and view.pulse_effects.is_empty(), "transient VFX expire without touching simulation state")
	_check_map_art_coverage(catalog, registry, "map.warfire_crossroads")
	_check_map_art_coverage(catalog, registry, "map.warfire_grand_frontier")
	view.queue_free()
	await process_frame
	_finish()


func _check(condition: bool, message: String) -> void:
	checks += 1
	if not condition:
		failures.append(message)


func _check_map_art_coverage(catalog, registry: WarfireContentRegistry, map_id: String) -> void:
	var state := WarfireMapState.new()
	var errors := state.load_from(registry, map_id)
	_check(errors.is_empty(), "map loads for art coverage: %s" % map_id)
	if not errors.is_empty():
		return
	var runner := WarfireSimulationRunner.new()
	runner.map_state = state
	var map_view = load("res://scripts/presentation/battlefield_view.gd").new()
	map_view.art_catalog = catalog
	map_view.simulation = runner
	var expected_theme := posmod(int(state.definition.get("decoration_seed", 0)), 2)
	_check(map_view._terrain_theme_variant() == expected_theme, "map derives deterministic terrain palette from decoration seed: %s" % map_id)
	var roles: Dictionary = {}
	var shore_neighbors := 0
	for y in range(state.size_cells.y):
		for x in range(state.size_cells.x):
			var cell := Vector2i(x, y)
			roles[str(map_view._terrain_art_role(cell))] = true
			if map_view._adjacent_to_water_art(cell):
				shore_neighbors += 1
	_check(roles.has("grass") and roles.has("rock") and roles.has("water"), "map exercises grass, rock and water terrain roles: %s" % map_id)
	_check(shore_neighbors > 0, "map exercises water/shore adjacency: %s" % map_id)
	for role in roles:
		for tier in ["low", "medium", "high"]:
			var asset_id := str(catalog.terrain_asset_id(str(role), 0, tier, expected_theme))
			_check(not asset_id.is_empty() and bool(catalog.has_frame(asset_id)), "map terrain role resolves its theme LOD: %s/%s/%s" % [map_id, str(role), tier])
	_check(not str(catalog.terrain_asset_id("shore", 0, "high", expected_theme)).is_empty(), "map has themed shore overlay: %s" % map_id)
	var seen_resource_types: Dictionary = {}
	for raw_node in state.definition.get("resource_nodes", []):
		if not raw_node is Dictionary:
			continue
		var resource_type := str((raw_node as Dictionary).get("resource_type_id", ""))
		if resource_type.is_empty() or seen_resource_types.has(resource_type):
			continue
		seen_resource_types[resource_type] = true
		var definition: Dictionary = registry.resources.get(resource_type, {})
		for quality in ["low", "high"]:
			var normal_id := str(catalog.resource_asset_for_definition(definition, false, quality))
			var depleted_id := str(catalog.resource_asset_for_definition(definition, true, quality))
			_check(not normal_id.is_empty() and bool(catalog.has_frame(normal_id)), "map resource resolves normal frame: %s/%s/%s" % [map_id, resource_type, quality])
			_check(not depleted_id.is_empty() and bool(catalog.has_frame(depleted_id)), "map resource resolves depleted frame: %s/%s/%s" % [map_id, resource_type, quality])
	_check(seen_resource_types.size() == 3, "map exercises all three resource types: %s" % map_id)
	map_view.free()


func _find_building(sim: WarfireSimulationRunner, player_id: int, tag: String) -> WarfireEntityState:
	for entity_id in sim.world.entity_ids_sorted(WarfireEntityState.Kind.BUILDING):
		var entity := sim.world.get_entity(entity_id)
		if entity.owner_id == player_id and entity.has_tag(tag):
			return entity
	return null


func _finish() -> void:
	if failures.is_empty():
		print("ART PIPELINE TESTS PASSED: %d checks" % checks)
		quit(0)
	else:
		for failure in failures:
			print("ART PIPELINE TEST FAILED: %s" % failure)
		print("ART PIPELINE TESTS FAILED: %d/%d checks failed" % [failures.size(), checks])
		quit(1)
