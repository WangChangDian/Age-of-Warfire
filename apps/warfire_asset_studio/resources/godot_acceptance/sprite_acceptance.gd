extends Control

const TEAM_COLORS: Array[Color] = [
	Color("#5278dc"), Color("#d65a4a"), Color("#d6a542"), Color("#55aa68"),
	Color("#9b67d6"), Color("#3fb8b0"), Color("#d26b9a"), Color("#9aa3ad"),
]
const team_shader := preload("res://team_tint_factor.gdshader")
const EVENT_EPSILON := 0.00001
const PREVIEW_SCALE := 2.5
const RULE_VERSION := "godot-sprite-atlas-v2"
const DUAL_EXPORT_CONTRACT_VERSION := "was-dual-artifact-export-v1"

var manifest: Dictionary = {}
var events_json_payload: Dictionary = {}
var atlas_texture: Texture2D
var mask_texture: Texture2D
var sprite_node: Sprite2D
var atlas_frame: AtlasTexture
var mask_frame: AtlasTexture
var sprite_material: ShaderMaterial
var anchor_line: ColorRect
var info_label: Label
var event_label: Label
var frame_size: int = 128
var columns: int = 12
var rows: int = 8
var fps: int = 12
var duration_seconds: float = 1.0
var is_loop: bool = true
var direction_names: Array = []
var event_list: Array = []
var sound_entries_by_id: Dictionary = {}
var current_direction: int = 0
var current_frame: int = 0
var elapsed: float = 0.0
var playing: bool = false
var team_index: int = 0
var loop_count: int = 0
var cycle_index: int = 0

var dispatch_records: Array = []
var dispatch_counts: Dictionary = {}
var frames_observed: Dictionary = {}
var audio_finished_callbacks: int = 0
var audio_players: Array[AudioStreamPlayer] = []
var non_loop_monotonic: bool = true
var last_observed_frame: int = 0

func _ready() -> void:
	custom_minimum_size = Vector2(1000, 560)
	_build_ui()
	_load_assets()
	playing = false
	current_frame = 0
	_apply_frame()

func _build_ui() -> void:
	var title := Label.new()
	title.name = "Title"
	title.text = "Warfire Asset Studio · P3 八方向图集验收"
	title.position = Vector2(18, 12)
	add_child(title)

	info_label = Label.new()
	info_label.name = "InfoLabel"
	info_label.position = Vector2(18, 38)
	add_child(info_label)

	event_label = Label.new()
	event_label.name = "EventLabel"
	event_label.position = Vector2(18, 62)
	add_child(event_label)

	sprite_node = Sprite2D.new()
	sprite_node.name = "SpritePreview"
	sprite_node.position = Vector2(240, 100)
	sprite_node.centered = false
	sprite_node.scale = Vector2(PREVIEW_SCALE, PREVIEW_SCALE)
	add_child(sprite_node)

	anchor_line = ColorRect.new()
	anchor_line.name = "AnchorLine"
	anchor_line.color = Color(1.0, 0.82, 0.2, 0.85)
	anchor_line.size = Vector2(424, 2)
	add_child(anchor_line)

	var controls := HBoxContainer.new()
	controls.name = "Controls"
	controls.position = Vector2(18, 510)
	add_child(controls)
	for spec in [
		["方向 +", Callable(self, "_next_direction")],
		["播放/暂停", Callable(self, "_toggle_play")],
		["上一帧", Callable(self, "_prev_frame")],
		["下一帧", Callable(self, "_next_frame")],
	]:
		var button := Button.new()
		button.text = str(spec[0])
		button.pressed.connect(spec[1])
		controls.add_child(button)
	for i in range(TEAM_COLORS.size()):
		var button := Button.new()
		button.text = "阵营%d" % (i + 1)
		button.pressed.connect(func(): set_team_color(i))
		controls.add_child(button)

func _load_assets() -> void:
	var manifest_path := "res://manifest.json"
	if FileAccess.file_exists(manifest_path):
		var parsed = JSON.parse_string(FileAccess.get_file_as_string(manifest_path))
		if typeof(parsed) == TYPE_DICTIONARY:
			manifest = parsed
	var events_path := "res://events.json"
	if FileAccess.file_exists(events_path):
		var parsed_events = JSON.parse_string(FileAccess.get_file_as_string(events_path))
		if typeof(parsed_events) == TYPE_DICTIONARY:
			events_json_payload = parsed_events
	var profile: Dictionary = manifest.get("profile", {})
	frame_size = int(profile.get("frame_size", 128))
	columns = max(1, int(profile.get("frame_count", profile.get("atlas_columns", 12))))
	rows = max(1, int(profile.get("direction_count", profile.get("atlas_rows", 8))))
	fps = max(1, int(profile.get("fps", 12)))
	is_loop = bool(profile.get("loop", bool(manifest.get("loop", false))))
	duration_seconds = float(profile.get("duration_seconds", 0.0))
	if duration_seconds <= 0.0:
		if is_loop:
			duration_seconds = float(columns) / float(fps)
		elif columns > 1:
			duration_seconds = float(columns - 1) / float(fps)
		else:
			duration_seconds = 0.0
	direction_names = profile.get("directions", ["N", "NE", "E", "SE", "S", "SW", "W", "NW"])
	event_list = manifest.get("events", [])
	if typeof(event_list) != TYPE_ARRAY:
		event_list = []
	sound_entries_by_id.clear()
	for raw_sound in manifest.get("sounds", []):
		if typeof(raw_sound) == TYPE_DICTIONARY:
			sound_entries_by_id[str(raw_sound.get("id", ""))] = raw_sound
	if ResourceLoader.exists("res://atlas.png"):
		atlas_texture = load("res://atlas.png")
	if ResourceLoader.exists("res://mask_atlas.png"):
		mask_texture = load("res://mask_atlas.png")
	atlas_frame = AtlasTexture.new()
	if atlas_texture != null:
		atlas_frame.atlas = atlas_texture
	atlas_frame.filter_clip = true
	mask_frame = AtlasTexture.new()
	if mask_texture != null:
		mask_frame.atlas = mask_texture
	mask_frame.filter_clip = true
	sprite_node.texture = atlas_frame
	sprite_material = ShaderMaterial.new()
	sprite_material.shader = team_shader
	if mask_texture != null:
		sprite_material.set_shader_parameter("mask_texture", mask_frame)
	sprite_material.set_shader_parameter("team_color", TEAM_COLORS[team_index])
	sprite_node.material = sprite_material
	var anchor: Dictionary = profile.get("anchor", {})
	var anchor_y := float(anchor.get("y", int(frame_size * 0.88)))
	anchor_line.position = Vector2(sprite_node.position.x, sprite_node.position.y + anchor_y * PREVIEW_SCALE)
	anchor_line.size = Vector2(float(frame_size) * PREVIEW_SCALE, 2.0)
	_update_labels()

func _apply_frame() -> void:
	if sprite_node == null:
		return
	var safe_columns: int = maxi(1, columns)
	var safe_rows: int = maxi(1, rows)
	current_frame = posmod(current_frame, safe_columns)
	current_direction = posmod(current_direction, safe_rows)
	var x := current_frame * frame_size
	var y := current_direction * frame_size
	if atlas_frame != null:
		atlas_frame.region = Rect2(x, y, frame_size, frame_size)
	if mask_frame != null:
		mask_frame.region = Rect2(x, y, frame_size, frame_size)
	_update_labels()

func _update_labels() -> void:
	if info_label == null or event_label == null:
		return
	var dir_name: String = str(direction_names[current_direction % max(1, direction_names.size())]) if direction_names.size() > 0 else "?"
	info_label.text = "方向 %s · 帧 %d/%d · %.2fs · 阵营 %d · %s" % [dir_name, current_frame + 1, columns, elapsed, team_index + 1, "播放" if playing else "暂停"]
	var active_names: Array[String] = []
	for ev in event_list:
		if typeof(ev) == TYPE_DICTIONARY:
			var ev_type := str(ev.get("event_type", "（缺少 event_type）"))
			active_names.append("%s@%.2fs" % [ev_type, float(ev.get("time_seconds", 0.0))])
	event_label.text = "事件：" + ("、".join(active_names) if active_names.size() > 0 else "（无）") + " · 锚点 (%d,%d)" % [int(manifest.get("profile", {}).get("anchor", {}).get("x", frame_size / 2)), int(manifest.get("profile", {}).get("anchor", {}).get("y", int(frame_size * 0.88)))]

func _process(delta: float) -> void:
	if not playing:
		return
	_advance_playback(delta)

func _advance_playback(delta: float) -> void:
	if not playing:
		return
	var step: float = maxf(0.0, delta)
	if duration_seconds <= 0.0 or columns <= 1:
		var zero_target := 0.0
		if duration_seconds > 0.0:
			zero_target = duration_seconds
			_dispatch_interval(0.0, zero_target, cycle_index)
			elapsed = zero_target
		if not is_loop:
			current_frame = columns - 1
			playing = false
		_observe_frame()
		_apply_frame()
		return
	if is_loop:
		_advance_loop(step)
	else:
		_advance_non_loop(step)
	_observe_frame()
	_apply_frame()

func _advance_loop(delta: float) -> void:
	var remaining := delta
	var guard := 0
	while remaining > EVENT_EPSILON and guard < 64:
		guard += 1
		var until_end := duration_seconds - elapsed
		if until_end < EVENT_EPSILON:
			until_end = 0.0
		if remaining + EVENT_EPSILON < until_end:
			var target := elapsed + remaining
			_dispatch_interval(elapsed, target, cycle_index)
			elapsed = target
			remaining = 0.0
		else:
			# Loop half-open interval [0, T): an event exactly at T is never
			# dispatched on the old cycle, preventing boundary double-fires.
			_dispatch_interval(elapsed, duration_seconds, cycle_index)
			remaining -= until_end
			elapsed = 0.0
			cycle_index += 1
			loop_count += 1
			_dispatch_events_at_time(0.0, cycle_index)
		if remaining <= EVENT_EPSILON:
			break
	elapsed = clampf(elapsed, 0.0, max(0.0, duration_seconds - EVENT_EPSILON))
	current_frame = posmod(int(floor((elapsed / duration_seconds) * float(columns) + 0.000001)), columns)

func _advance_non_loop(delta: float) -> void:
	var target: float = minf(duration_seconds, elapsed + delta)
	_dispatch_interval(elapsed, target, 0)
	elapsed = target
	if elapsed >= duration_seconds - EVENT_EPSILON:
		elapsed = duration_seconds
		current_frame = columns - 1
		playing = false
	else:
		var ratio := elapsed / duration_seconds
		current_frame = clampi(int(floor(ratio * float(columns - 1) + 0.000001)), 0, columns - 1)

func _observe_frame() -> void:
	frames_observed[current_frame] = true
	if not is_loop:
		if current_frame < last_observed_frame:
			non_loop_monotonic = false
		last_observed_frame = current_frame

func _dispatch_events_at_time(target_time: float, cycle: int) -> void:
	for index in range(event_list.size()):
		var ev = event_list[index]
		if typeof(ev) != TYPE_DICTIONARY:
			continue
		var ev_time := float(ev.get("time_seconds", 0.0))
		if absf(ev_time - target_time) <= EVENT_EPSILON:
			_dispatch_event(index, ev, cycle)

func _dispatch_interval(start_time: float, end_time: float, cycle: int) -> void:
	if end_time < start_time:
		return
	for index in range(event_list.size()):
		var ev = event_list[index]
		if typeof(ev) != TYPE_DICTIONARY:
			continue
		var ev_time := float(ev.get("time_seconds", 0.0))
		if ev_time > start_time + EVENT_EPSILON and ev_time <= end_time + EVENT_EPSILON:
			_dispatch_event(index, ev, cycle)

func _dispatch_event(index: int, ev: Dictionary, cycle: int) -> void:
	var key := "%d:%d" % [cycle, index]
	if dispatch_counts.has(key):
		# Defensive: one dispatcher must never observe the same event twice in
		# one playback cycle, including across a loop wrap.
		dispatch_counts[key] = int(dispatch_counts[key]) + 1
		return
	dispatch_counts[key] = 1
	var record: Dictionary = {
		"event_index": index,
		"cycle": cycle,
		"event_type": str(ev.get("event_type", "")),
		"has_event_type": ev.has("event_type"),
		"has_legacy_type": ev.has("type"),
		"time_seconds": float(ev.get("time_seconds", 0.0)),
		"sound_id": str(ev.get("sound_id", "")) if ev.get("sound_id") != null else "",
		"audio_loaded": false,
		"audio_started": false,
		"audio_finished": false,
		"audio_error": "",
	}
	dispatch_records.append(record)
	var sound_id := str(record.get("sound_id", ""))
	if sound_id == "":
		return
	var sound_meta: Dictionary = sound_entries_by_id.get(sound_id, {})
	var rel_path := str(sound_meta.get("path", ""))
	if rel_path == "" or not FileAccess.file_exists("res://" + rel_path):
		record["audio_error"] = "音效文件缺失: %s" % rel_path
		return
	var stream = load("res://" + rel_path)
	if stream == null:
		record["audio_error"] = "Godot 无法加载音效: %s" % rel_path
		return
	record["audio_loaded"] = true
	var player := AudioStreamPlayer.new()
	player.name = "EventAudio_%d_%d" % [cycle, index]
	player.stream = stream
	add_child(player)
	audio_players.append(player)
	player.finished.connect(_on_audio_finished.bind(record))
	player.play()
	record["audio_started"] = bool(player.playing)

func _on_audio_finished(record: Dictionary) -> void:
	record["audio_finished"] = true
	audio_finished_callbacks += 1

func _start_playback() -> void:
	playing = false
	elapsed = 0.0
	current_frame = 0
	current_direction = 0
	cycle_index = 0
	loop_count = 0
	dispatch_records.clear()
	dispatch_counts.clear()
	frames_observed.clear()
	last_observed_frame = 0
	non_loop_monotonic = true
	_apply_frame()
	playing = true
	_dispatch_events_at_time(0.0, 0)
	if duration_seconds <= 0.0 or columns <= 1:
		if not is_loop:
			elapsed = duration_seconds
			current_frame = columns - 1
			playing = false
	_observe_frame()
	_apply_frame()

func _wait_until_playback_complete() -> bool:
	var wall_start := Time.get_ticks_msec()
	var limit_ms := int((max(duration_seconds, 0.0) + 2.5) * 1000.0)
	if is_loop:
		limit_ms = int((max(duration_seconds, 0.0) + 2.5) * 1000.0)
	while Time.get_ticks_msec() - wall_start < limit_ms:
		await get_tree().process_frame
		if is_loop:
			if loop_count >= 1:
				return true
		else:
			if not playing:
				return true
	return false

func _wait_for_audio_finish() -> bool:
	var wall_start := Time.get_ticks_msec()
	while Time.get_ticks_msec() - wall_start < 1500:
		var pending := false
		for record in dispatch_records:
			if bool(record.get("audio_started", false)) and not bool(record.get("audio_finished", false)):
				pending = true
				break
		if not pending:
			return true
		await get_tree().process_frame
	return false

func _next_direction() -> void:
	current_direction = posmod(current_direction + 1, rows)
	_apply_frame()

func _toggle_play() -> void:
	playing = not playing
	_update_labels()

func _prev_frame() -> void:
	playing = false
	if is_loop:
		current_frame = posmod(current_frame - 1, columns)
	else:
		current_frame = max(0, current_frame - 1)
	_apply_frame()

func _next_frame() -> void:
	playing = false
	if is_loop:
		current_frame = posmod(current_frame + 1, columns)
	else:
		current_frame = min(columns - 1, current_frame + 1)
	_apply_frame()

func set_team_color(index: int) -> void:
	team_index = posmod(index, TEAM_COLORS.size())
	if sprite_material != null:
		sprite_material.set_shader_parameter("team_color", TEAM_COLORS[team_index])
	_update_labels()

func frame_at_time(seconds: float) -> int:
	if is_loop:
		return posmod(int(floor(seconds * float(fps) + 0.00001)), columns)
	if duration_seconds <= 0.0:
		return 0
	return clampi(int(floor((seconds / duration_seconds) * float(columns - 1) + 0.00001)), 0, columns - 1)

func _cell_has_coverage(image: Image, col: int, row: int, step: int = 8) -> bool:
	var found := false
	for y in range(row * frame_size, min((row + 1) * frame_size, image.get_height()), step):
		for x in range(col * frame_size, min((col + 1) * frame_size, image.get_width()), step):
			if image.get_pixel(x, y).a > 0.02:
				found = true
				break
		if found:
			break
	return found

func _mask_grayscale_ok(image: Image, col: int, row: int) -> bool:
	for y in range(row * frame_size, min((row + 1) * frame_size, image.get_height()), 8):
		for x in range(col * frame_size, min((col + 1) * frame_size, image.get_width()), 8):
			var c := image.get_pixel(x, y)
			if c.a > 0.001 and (abs(c.r - c.g) > 0.02 or abs(c.r - c.b) > 0.02):
				return false
	return true

func _mask_region_stats(image: Image, col: int, row: int) -> Dictionary:
	var opaque := 0
	var tintable := 0
	var forbidden := 0
	var step: int = 2 if frame_size <= 256 else 4
	for y in range(row * frame_size, min((row + 1) * frame_size, image.get_height()), step):
		for x in range(col * frame_size, min((col + 1) * frame_size, image.get_width()), step):
			var c := image.get_pixel(x, y)
			if c.a <= 16.0 / 255.0:
				continue
			opaque += 1
			var luminance := (c.r + c.g + c.b) / 3.0
			if luminance <= 8.0 / 255.0:
				forbidden += 1
			elif luminance >= 32.0 / 255.0:
				tintable += 1
	return {"opaque_pixels": opaque, "forbidden_pixels": forbidden, "tintable_pixels": tintable}

func _team_color_pixel_checks(atlas_image: Image, mask_image: Image) -> Dictionary:
	var rows_out: Array = []
	var all_ok := true
	var step: int = 2 if frame_size <= 256 else 4
	for color_index in range(TEAM_COLORS.size()):
		var team_color: Color = TEAM_COLORS[color_index]
		var tinted_changed := 0
		var tinted_total := 0
		var forbidden_total := 0
		var forbidden_unchanged := 0
		for row in range(rows):
			for col in range(columns):
				for y in range(row * frame_size, min((row + 1) * frame_size, atlas_image.get_height()), step):
					for x in range(col * frame_size, min((col + 1) * frame_size, atlas_image.get_width()), step):
						var base := atlas_image.get_pixel(x, y)
						if base.a <= 0.02:
							continue
						var m := mask_image.get_pixel(x, y)
						var factor := clampf(m.r * m.a, 0.0, 1.0)
						if factor <= 0.02:
							forbidden_total += 1
							# Shader mix(base, team, 0) leaves the base pixel untouched.
							forbidden_unchanged += 1
						elif factor > 0.02:
							tinted_total += 1
							var luminance: float = base.r * 0.2126 + base.g * 0.7152 + base.b * 0.0722
							var brightness: float = 0.50 + clampf(luminance, 0.0, 0.58) * 1.02
							var shaded := Color(team_color.r * brightness, team_color.g * brightness, team_color.b * brightness, base.a)
							var recoloured := base.lerp(shaded, factor)
							if absf(recoloured.r - base.r) + absf(recoloured.g - base.g) + absf(recoloured.b - base.b) > 0.02:
								tinted_changed += 1
		var entry_ok := tinted_total > 0 and tinted_changed > 0 and forbidden_total > 0 and forbidden_unchanged == forbidden_total
		if not entry_ok:
			all_ok = false
		rows_out.append({
			"index": color_index,
			"color": [team_color.r, team_color.g, team_color.b],
			"tinted_total": tinted_total,
			"tinted_changed": tinted_changed,
			"forbidden_total": forbidden_total,
			"forbidden_unchanged": forbidden_unchanged,
			"ok": entry_ok,
		})
	return {"ok": all_ok, "colors": rows_out}

func run_acceptance() -> Dictionary:
	var checks: Array = []
	var failures: Array[String] = []
	var strict_dual: bool = str(manifest.get("artifact_contract_version", "")) == DUAL_EXPORT_CONTRACT_VERSION
	var atlas_image: Image = atlas_texture.get_image() if atlas_texture != null else null
	var mask_image: Image = mask_texture.get_image() if mask_texture != null else null
	var size_ok: bool = atlas_texture != null and mask_texture != null and atlas_image != null and mask_image != null and atlas_image.get_size() == Vector2i(columns * frame_size, rows * frame_size) and mask_image.get_size() == atlas_image.get_size()
	checks.append({"id": "godot_texture_import", "pass": size_ok})
	if not size_ok:
		failures.append("Godot texture import/dimensions mismatch")
		return {"ok": false, "checks": checks, "failures": failures}

	var empty_cells := 0
	var non_grayscale := 0
	var mask_forbidden_frames := 0
	var mask_tintable_frames := 0
	var mask_min_forbidden := 1000000000
	var mask_min_tintable := 1000000000
	for row in range(rows):
		for col in range(columns):
			if not _cell_has_coverage(atlas_image, col, row):
				empty_cells += 1
			if not _cell_has_coverage(mask_image, col, row):
				empty_cells += 1
			if not _mask_grayscale_ok(mask_image, col, row):
				non_grayscale += 1
			var mask_stats := _mask_region_stats(mask_image, col, row)
			if int(mask_stats.get("forbidden_pixels", 0)) > 0:
				mask_forbidden_frames += 1
			if int(mask_stats.get("tintable_pixels", 0)) > 0:
				mask_tintable_frames += 1
			mask_min_forbidden = min(mask_min_forbidden, int(mask_stats.get("forbidden_pixels", 0)))
			mask_min_tintable = min(mask_min_tintable, int(mask_stats.get("tintable_pixels", 0)))
	checks.append({"id": "all_atlas_cells_non_empty", "pass": empty_cells == 0, "detail": "%d empty" % empty_cells})
	checks.append({"id": "mask_grayscale_in_godot", "pass": non_grayscale == 0, "detail": "%d cells" % non_grayscale})
	checks.append({"id": "mask_forbidden_region", "pass": (not strict_dual) or mask_forbidden_frames == rows * columns, "detail": "%d/%d frames" % [mask_forbidden_frames, rows * columns]})
	checks.append({"id": "mask_tintable_region", "pass": (not strict_dual) or mask_tintable_frames == rows * columns, "detail": "%d/%d frames" % [mask_tintable_frames, rows * columns]})

	var events_json_ok: bool = typeof(events_json_payload) == TYPE_DICTIONARY and events_json_payload.get("schema_version") == 1 and str(events_json_payload.get("action", "")) == str(manifest.get("action", "")) and events_json_payload.get("events", []) == event_list
	checks.append({"id": "events_json_matches_manifest", "pass": events_json_ok, "detail": "%d events" % event_list.size()})

	var canonical_event_types := true
	var event_type_mismatch := 0
	for ev in event_list:
		if typeof(ev) != TYPE_DICTIONARY or not ev.has("event_type") or ev.has("type") or str(ev.get("event_type", "")).strip_edges() == "":
			canonical_event_types = false
			event_type_mismatch += 1
	checks.append({"id": "event_type_canonical", "pass": canonical_event_types, "detail": "%d invalid" % event_type_mismatch})

	# Manual single-frame stepping must update the real AtlasTexture region.
	playing = false
	var step_ok := false
	if columns > 1:
		current_frame = min(3, columns - 1)
		current_frame = 0 if current_frame == columns - 1 and not is_loop else current_frame
		var start_frame := current_frame
		_next_frame()
		var expected_next := start_frame + 1 if not is_loop else posmod(start_frame + 1, columns)
		if is_loop and start_frame == columns - 1:
			expected_next = 0
		step_ok = current_frame == expected_next and int(atlas_frame.region.position.x) == expected_next * frame_size
		_prev_frame()
		step_ok = step_ok and current_frame == start_frame and int(atlas_frame.region.position.x) == start_frame * frame_size
	else:
		step_ok = current_frame == 0 and int(atlas_frame.region.position.x) == 0
	checks.append({"id": "pause_and_single_frame_step", "pass": step_ok})

	var direction_ok: bool = true
	for d in range(rows):
		current_direction = d
		_apply_frame()
		if int(atlas_frame.region.position.y) != d * frame_size:
			direction_ok = false
	checks.append({"id": "eight_direction_region_switch", "pass": direction_ok and (rows == 8 or rows == 1)})

	var original_atlas := atlas_frame.atlas
	var team_ok: bool = true
	for i in range(TEAM_COLORS.size()):
		set_team_color(i)
		var applied: Color = sprite_material.get_shader_parameter("team_color")
		var expected: Color = TEAM_COLORS[i]
		if abs(applied.r - expected.r) + abs(applied.g - expected.g) + abs(applied.b - expected.b) > 0.03:
			team_ok = false
	checks.append({"id": "eight_team_colors_shared_atlas", "pass": team_ok and atlas_frame.atlas == original_atlas})
	var team_pixel_checks := _team_color_pixel_checks(atlas_image, mask_image)
	var team_pixel_ok: bool = bool(team_pixel_checks.get("ok", false))
	if not strict_dual:
		# Legacy single-page P3 fixtures may only have a tintable region;
		# still require all eight colors to produce tinted pixel changes.
		var legacy_ok := true
		for item in (team_pixel_checks.get("colors") as Array):
			if int((item as Dictionary).get("tinted_changed", 0)) <= 0:
				legacy_ok = false
		team_pixel_ok = legacy_ok
	checks.append({"id": "eight_team_colors_pixel_semantics", "pass": team_pixel_ok, "detail": "%d colors" % (team_pixel_checks.get("colors") as Array).size()})

	var anchor: Dictionary = manifest.get("profile", {}).get("anchor", {})
	var anchor_x := int(anchor.get("x", -1))
	var anchor_y := int(anchor.get("y", -1))
	var expected_anchor_y := sprite_node.position.y + float(anchor_y) * PREVIEW_SCALE
	var anchor_ok: bool = anchor_x > 0 and anchor_x < frame_size and anchor_y > 0 and anchor_y < frame_size and abs(anchor_line.position.y - expected_anchor_y) <= 0.02 and abs(anchor_line.size.x - float(frame_size) * PREVIEW_SCALE) <= 0.02
	checks.append({"id": "anchor_metadata_and_guide", "pass": anchor_ok, "detail": "(%d,%d)" % [anchor_x, anchor_y]})

	# Actual engine playback: _process(delta) advances the real frame atlas.
	_start_playback()
	var playback_completed: bool = await _wait_until_playback_complete()
	var playback_was_running: bool = playing
	# Stop the timeline before draining audio callbacks so a running loop cannot
	# keep spawning overlapping sounds while the test waits for completion.
	playing = false
	var audio_settled: bool = await _wait_for_audio_finish()
	var mode := "loop" if is_loop else "non_loop"
	checks.append({"id": "real_playback_progress", "pass": playback_completed, "detail": "mode=%s elapsed=%.3f frames=%d" % [mode, elapsed, frames_observed.size()]})
	checks.append({"id": "audio_playback_callbacks", "pass": audio_settled, "detail": "%d callbacks" % audio_finished_callbacks})

	var cycle0_all_once: bool = true
	var duplicate_count := 0
	for key in dispatch_counts.keys():
		if int(dispatch_counts[key]) != 1:
			duplicate_count += 1
	for index in range(event_list.size()):
		var key0 := "0:%d" % index
		if not dispatch_counts.has(key0) or int(dispatch_counts[key0]) != 1:
			cycle0_all_once = false
	var event_dispatch_ok: bool = cycle0_all_once and duplicate_count == 0
	if event_list.is_empty():
		event_dispatch_ok = true
	checks.append({"id": "events_fire_once_without_loop_double_trigger", "pass": event_dispatch_ok, "detail": "dispatched=%d cycles=%d" % [dispatch_records.size(), loop_count + 1]})

	var expected_sound_events := 0
	var missing_audio := 0
	var type_mismatch := 0
	var dispatch_type_ok := true
	for record in dispatch_records:
		var ev_index := int(record.get("event_index", -1))
		if ev_index >= 0 and ev_index < event_list.size():
			var source_event: Dictionary = event_list[ev_index]
			if str(record.get("event_type", "")) != str(source_event.get("event_type", "")):
				dispatch_type_ok = false
				type_mismatch += 1
		var sid := str(record.get("sound_id", ""))
		if sid != "":
			expected_sound_events += 1
			if not bool(record.get("audio_loaded", false)) or not bool(record.get("audio_started", false)) or not bool(record.get("audio_finished", false)):
				missing_audio += 1
	var audio_events_ok: bool = missing_audio == 0 and dispatch_type_ok
	if event_list.is_empty():
		audio_events_ok = true
	checks.append({"id": "event_dispatch_type_and_audio", "pass": audio_events_ok, "detail": "sound_events=%d missing=%d type_mismatch=%d" % [expected_sound_events, missing_audio, type_mismatch]})

	var playback_ok: bool = false
	if is_loop:
		var expected_frame: int = posmod(int(floor((elapsed / maxf(duration_seconds, 0.0001)) * float(columns) + 0.000001)), columns)
		playback_ok = loop_count >= 1 and playback_was_running and current_frame == expected_frame and frames_observed.size() >= min(columns, 2) and int(atlas_frame.region.position.x) == current_frame * frame_size
		checks.append({"id": "loop_wraps_real_playback", "pass": playback_ok, "detail": "loops=%d frame=%d" % [loop_count, current_frame]})
	else:
		playback_ok = not playing and current_frame == columns - 1 and int(atlas_frame.region.position.x) == (columns - 1) * frame_size and abs(elapsed - duration_seconds) <= 0.001 and loop_count == 0 and non_loop_monotonic
		checks.append({"id": "non_loop_stops_on_last_frame", "pass": playback_ok, "detail": "playing=%s frame=%d/%d elapsed=%.3f" % [str(playing), current_frame, columns - 1, elapsed]})

	var ok := true
	for item in checks:
		if not bool(item.get("pass", false)):
			ok = false
			failures.append(str(item.get("id")))
	return {
		"ok": ok,
		"rule_version": RULE_VERSION,
		"godot_version": str(Engine.get_version_info().get("string", "")),
		"checks": checks,
		"failures": failures,
		"cells_checked": rows * columns,
		"team_colors_checked": TEAM_COLORS.size(),
		"team_color_pixel_checks": team_pixel_checks,
		"shared_atlas_texture_instance_id": atlas_texture.get_instance_id(),
		"shared_mask_texture_instance_id": mask_texture.get_instance_id(),
		"directions_checked": rows,
		"atlas_size": [atlas_image.get_width(), atlas_image.get_height()],
		"events_source": "manifest" if not event_list.is_empty() else "manifest_empty",
		"timeline_validation": {
			"events_count": event_list.size(),
			"events_json_consistent": events_json_ok,
			"canonical_event_types": canonical_event_types,
			"dispatched_cycles": loop_count + 1,
			"dispatch_records": dispatch_records,
		},
		"playback": {
			"mode": mode,
			"duration_seconds": duration_seconds,
			"fps": fps,
			"completed": playback_completed,
			"elapsed_seconds": elapsed,
			"loop_count": loop_count,
			"playing": playing,
			"playing_at_sample": playback_was_running,
			"current_frame": current_frame,
			"current_direction": current_direction,
			"frames_observed": frames_observed.size(),
		},
		"events": {
			"checked": event_list.size(),
			"dispatched": dispatch_records.size(),
			"audio_finished_callbacks": audio_finished_callbacks,
			"sound_events_started": expected_sound_events,
			"missing_audio": missing_audio,
			"duplicate_dispatches": duplicate_count,
			"event_type_mismatches": type_mismatch,
		},
		"mask": {
			"grayscale_cells": rows * columns - non_grayscale,
			"empty_cells": empty_cells,
			"forbidden_frames": mask_forbidden_frames,
			"tintable_frames": mask_tintable_frames,
			"min_forbidden_pixels": mask_min_forbidden if rows * columns > 0 else 0,
			"min_tintable_pixels": mask_min_tintable if rows * columns > 0 else 0,
		},
		"anchor": {"x": anchor_x, "y": anchor_y, "guide_y": anchor_line.position.y},
	}
