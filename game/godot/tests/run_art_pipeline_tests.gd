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
		_check(width == 1024 and height == 768, "atlas reserves predicted frame layout")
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

	var assets: Array = manifest.get("assets", [])
	_check(assets.size() >= 24, "art manifest contains terrain, resources, natural props and LOD frames")
	var assets_by_id: Dictionary = {}
	var terrain_roles: Dictionary = {}
	var resource_tags: Dictionary = {}
	var launcher: Dictionary = {}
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
		_check(rect.position.x >= 0.0 and rect.position.y >= 0.0 and rect.end.x <= 1024.0 and rect.end.y <= 768.0, "frame stays inside atlas: %s" % asset_id)
		_check(not launcher.has(rect), "frame rectangles do not overlap: %s" % asset_id)
		launcher[rect] = true
		var anchor_raw: Array = asset.get("render_anchor", [])
		_check(anchor_raw.size() == 2 and float(anchor_raw[0]) >= 0.0 and float(anchor_raw[0]) <= 1.0 and float(anchor_raw[1]) >= 0.0 and float(anchor_raw[1]) <= 1.0, "render anchor stays normalized: %s" % asset_id)
		_check(str(asset.get("hash_scope", "")) == "atlas_png" and str(asset.get("sha256", "")) == str(atlas.get("sha256", "")), "asset hash references exported atlas: %s" % asset_id)
		var lod: Dictionary = asset.get("lod", {})
		_check(lod.has("low") and lod.has("medium") and lod.has("high"), "asset declares low/medium/high LOD: %s" % asset_id)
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

	for required_role in ["grass", "transition", "road", "rock", "water", "shore"]:
		_check(terrain_roles.has(required_role), "terrain role has original atlas frame: %s" % required_role)
	for required_tag in ["tag.resource.wood", "tag.resource.food", "tag.resource.gold"]:
		_check(resource_tags.has(required_tag), "resource tag maps to original sprite: %s" % required_tag)
	_check(assets_by_id.has("natural.rock") and assets_by_id.has("resource.gather.spark"), "natural rock and gathering spark frames exist")
	for asset_id in ["terrain.grass.a", "resource.wood.tree", "resource.gold.mine"]:
		if assets_by_id.has(asset_id):
			var lod_map: Dictionary = (assets_by_id[asset_id] as Dictionary).get("lod", {})
			for tier in ["low", "medium", "high"]:
				_check(assets_by_id.has(str(lod_map.get(tier, ""))), "LOD target exists: %s/%s" % [asset_id, tier])

	var catalog = ArtCatalogScript.new()
	_check(bool(catalog.ensure_loaded()), "art catalog loads atlas and frames")
	_check(int(catalog.frame_count()) == assets.size(), "catalog registers every manifest frame")
	_check(catalog.atlas_texture() != null and catalog.atlas_sha256() == str(atlas.get("sha256", "")), "catalog retains atlas texture and hash")
	_check(str(catalog.resolve_frame_id("terrain.grass.a", "low")) == "terrain.grass.low", "catalog resolves low terrain LOD")
	_check(str(catalog.resolve_frame_id("terrain.grass.a", "high")) == "terrain.grass.a", "catalog resolves high terrain LOD")
	_check(str(catalog.terrain_asset_id("water")) == "terrain.water.shallow", "catalog maps water role to frame")
	_check(str(catalog.resource_asset_for_definition({"tags": ["tag.resource.wood"]}, false)) == "resource.wood.tree", "catalog maps wood resource by content tag")
	_check(str(catalog.resource_asset_for_definition({"tags": ["tag.resource.wood"]}, true)) == "resource.wood.tree.depleted", "catalog maps depleted wood variant")
	_check(str(catalog.resource_asset_for_definition({"tags": ["tag.resource.unknown"]}, false)).is_empty(), "unknown resource tag returns empty fallback")
	_check(not catalog.draw_frame(null, "terrain.grass.a", Vector2.ZERO, 1.0), "missing canvas draw returns false safely")
	_check(not catalog.draw_frame(Control.new(), "missing.asset", Vector2.ZERO, 1.0), "missing catalog asset returns false safely")
	_check(int(catalog.load_time_usec()) >= 0, "catalog records load timing")
	for profile_id in ["visual.building.core.main_base", "visual.building.core.house", "visual.building.core.barracks"]:
		var building_states: Array[String] = catalog.profile_states("building", profile_id)
		for required_state in ["normal", "damaged", "constructing"]:
			_check(required_state in building_states, "building profile contains state: %s/%s" % [profile_id, required_state])
	for profile_entry in [
		["visual.unit.core.villager", ["idle", "move", "gather", "death"]],
		["visual.unit.core.swordsman", ["idle", "move", "attack", "hit", "death"]],
		["visual.unit.core.archer", ["idle", "move", "attack", "hit", "death"]],
	]:
		var unit_states: Array[String] = catalog.profile_states("unit", str(profile_entry[0]))
		for required_state in profile_entry[1]:
			_check(str(required_state) in unit_states, "unit profile contains state: %s/%s" % [profile_entry[0], required_state])
	_check(catalog.has_frame("vfx.melee_hit"), "original melee hit VFX frame exists")

	var registry := WarfireContentRegistry.new()
	var errors := registry.load_pack("res://data/content_packs/core.base/manifest.json")
	_check(errors.is_empty(), "content pack remains loadable without art content changes")
	_check(str(catalog.building_asset_for_definition(registry.buildings.get("building.core.main_base", {}), "damaged", "high")) == "building.main_base.damaged", "main base definition maps to damaged sprite by visual profile")
	_check(str(catalog.unit_asset_for_definition(registry.units.get("unit.core.archer", {}), "attack", "high")) == "unit.archer.attack", "archer definition maps to attack frame by visual profile")
	_check(str(catalog.unit_asset_for_definition(registry.units.get("unit.core.villager", {}), "gather", "high")) == "unit.worker.gather", "worker definition maps to gather frame by visual profile")
	_check(str(catalog.unit_asset_for_definition(registry.units.get("unit.core.swordsman", {}), "attack", "low")) == "unit.swordsman.idle", "low quality degrades attack animation to idle frame")
	_check(str(catalog.unit_asset_for_definition({"visual_profile_id": "visual.unit.core.spearman"}, "idle", "high")).is_empty(), "unimplemented unit visual falls back to procedural path")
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
	view.add_attack_effect(Vector2i(10, 10), Vector2i(11, 10), 1, "unit.core.archer", true)
	_check(not view.attack_effects.is_empty() and bool(view.attack_effects[-1].get("ranged", false)), "ranged attack effect records projectile presentation")
	view.add_unit_death_effect(Vector2i(10, 10), "unit.core.swordsman", 1)
	_check(not view.unit_death_effects.is_empty() and str(view.unit_death_effects[-1].get("asset_id", "")) == "unit.swordsman.death", "death event resolves authoritative unit death frame")
	view.add_world_pulse(Vector2i(8, 8), "age_researched", 1)
	_check(not view.pulse_effects.is_empty(), "upgrade event queues world feedback pulse")
	var previous_settings := AudioManager.active_settings()
	var reduced_settings := previous_settings.duplicate(true)
	reduced_settings["reduce_motion"] = true
	AudioManager.apply_settings(reduced_settings)
	_check(not view._vfx_motion_enabled(), "reduced-motion setting disables animated VFX paths")
	AudioManager.apply_settings(previous_settings)
	_check(view._vfx_motion_enabled() == not bool(previous_settings.get("reduce_motion", false)), "VFX motion preference restores after settings change")
	view._process(1.0)
	_check(view.attack_effects.is_empty() and view.unit_death_effects.is_empty() and view.pulse_effects.is_empty(), "transient VFX expire without touching simulation state")
	view.queue_free()
	await process_frame
	_finish()


func _check(condition: bool, message: String) -> void:
	checks += 1
	if not condition:
		failures.append(message)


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
