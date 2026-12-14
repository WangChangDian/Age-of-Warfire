extends SceneTree

var failures: Array[String] = []
var checks: int = 0


func _initialize() -> void:
	var registry := WarfireContentRegistry.new()
	var errors := registry.load_pack("res://data/content_packs/core.base/manifest.json")
	_check(errors.is_empty(), "content pack loads")
	if not errors.is_empty():
		_finish()
		return

	var runner := WarfireSimulationRunner.new()
	var specs := [
		{"player_id": 1, "team_id": 1, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team1.slot1", "team_slot": 1},
		{"player_id": 2, "team_id": 2, "civilization_id": "civ.warfire", "spawn_id": "spawn.warfire.team2.slot1", "team_slot": 1},
	]
	errors = runner.start_match(registry, "map.warfire_crossroads", specs, 20261222)
	_check(errors.is_empty(), "match starts")
	if not errors.is_empty():
		_finish()
		return

	var view := WarfireBattlefieldView.new()
	view.simulation = runner
	view.input_modes = WarfireInputModeController.new()
	view.size = Vector2(1280, 720)
	view.zoom = 1.0
	view.camera_center = view.projection.cell_to_local(Vector2(24, 24))
	root.add_child(view)
	# Gesture tests only need geometry; remove entities so every tap is ground.
	runner.world.entities.clear()

	var tapped: Array[Vector2i] = []
	view.ground_tapped.connect(func(cell: Vector2i) -> void: tapped.append(cell))
	var press := view._screen_for_cell(Vector2i(20, 20))
	_check(runner.map_state.is_inside(view._screen_to_cell(press)), "test press starts inside map")

	tapped.clear()
	view._handle_screen_touch(_touch(press, true, 0))
	view._handle_screen_touch(_touch(press + Vector2(120, 0), false, 0))
	_check(tapped.is_empty(), "far release without drag does not issue a command")

	tapped.clear()
	view._handle_screen_touch(_touch(press, true, 0))
	view._handle_screen_drag(_drag(press + Vector2(60, 0), Vector2(60, 0), 0))
	view._handle_screen_touch(_touch(press + Vector2(60, 0), false, 0))
	_check(tapped.is_empty(), "one-finger camera drag does not issue a command")

	tapped.clear()
	view._handle_screen_touch(_touch(press, true, 0))
	view._handle_screen_drag(_drag(press + Vector2(100, 0), Vector2(100, 0), 0))
	view._handle_screen_drag(_drag(press + Vector2(2, 0), Vector2(-98, 0), 0))
	view._handle_screen_touch(_touch(press + Vector2(2, 0), false, 0))
	_check(tapped.is_empty(), "drag returning near the start still does not command")

	tapped.clear()
	view._handle_screen_touch(_touch(press, true, 0))
	view._handle_screen_touch(_touch(press, false, 0))
	_check(tapped.size() == 1 and runner.map_state.is_inside(tapped[0]), "short tap still emits an in-map ground command")

	tapped.clear()
	view._handle_screen_touch(_touch(Vector2(300, 300), true, 0))
	view._handle_screen_touch(_touch(Vector2(500, 300), true, 1))
	view._handle_screen_touch(_touch(Vector2(300, 300), false, 0))
	view._handle_screen_touch(_touch(Vector2(500, 300), false, 1))
	_check(tapped.is_empty(), "two-finger pinch release does not command")

	# First pinch: spread fingers far, then release.
	view.zoom = 1.3
	view._handle_screen_touch(_touch(Vector2(400, 300), true, 0))
	view._handle_screen_touch(_touch(Vector2(600, 300), true, 1))
	view._handle_screen_drag(_drag(Vector2(1000, 300), Vector2(400, 0), 1))
	var first_pinch_zoom := view.zoom
	view._handle_screen_touch(_touch(Vector2(400, 300), false, 0))
	view._handle_screen_touch(_touch(Vector2(1000, 300), false, 1))
	_check(first_pinch_zoom > 1.3, "first pinch zooms in")

	# Second pinch starts close to the original spread. It must not reuse the
	# previous gesture's distance and snap the zoom back out.
	view._handle_screen_touch(_touch(Vector2(400, 300), true, 0))
	view._handle_screen_touch(_touch(Vector2(600, 300), true, 1))
	view._handle_screen_drag(_drag(Vector2(650, 300), Vector2(50, 0), 1))
	_check(view.zoom >= first_pinch_zoom - 0.01, "second pinch seeds distance and does not zoom back out")
	view._handle_screen_touch(_touch(Vector2(400, 300), false, 0))
	view._handle_screen_touch(_touch(Vector2(650, 300), false, 1))

	_test_pinch_anchor(view)
	_test_max_zoom_anchor(view)
	_test_min_zoom_anchor(view)
	_test_camera_corner_centering(view)
	_test_camera_cannot_leave_map(view)
	_test_camera_map_size_profiles(view)
	_test_pan_inertia(view)
	_test_two_finger_pan(view)
	_test_one_finger_pinch(view)
	_test_min_zoom_frame_recenter(view)
	_test_pinch_anchor_at_frame_boundary(view)

	var outside_position := _find_outside_screen(view, runner)
	_check(outside_position.x >= 0, "black area maps to an out-of-map cell")
	if outside_position.x >= 0:
		tapped.clear()
		view._handle_screen_touch(_touch(outside_position, true, 0))
		view._handle_screen_touch(_touch(outside_position, false, 0))
		_check(tapped.size() == 1 and not runner.map_state.is_inside(tapped[0]), "black-area tap carries an out-of-map cell for the controller to reject")

	# Mouse path: no command after drag, command after click.
	view._touch_guard_until_us = 0
	tapped.clear()
	view._handle_mouse_button(_mouse_button(press, true))
	view._handle_mouse_motion(_mouse_motion(press + Vector2(80, 0), Vector2(80, 0)))
	view._handle_mouse_button(_mouse_button(press + Vector2(80, 0), false))
	_check(tapped.is_empty(), "mouse drag does not issue a command")

	view._touch_guard_until_us = 0
	tapped.clear()
	view._handle_mouse_button(_mouse_button(press, true))
	view._handle_mouse_button(_mouse_button(press, false))
	_check(tapped.size() == 1, "mouse click still issues a ground command")

	var move_runner := WarfireSimulationRunner.new()
	errors = move_runner.start_match(registry, "map.warfire_crossroads", specs, 20261223)
	_check(errors.is_empty(), "validation match starts")
	if errors.is_empty():
		var unit_id := move_runner.spawn_unit(1, "unit.core.villager", Vector2i(20, 20))
		var result := move_runner.submit_command(1, "MOVE", {
			"unit_ids": [unit_id],
			"target_cell": [-1, -1],
		})
		_check(not bool(result.get("accepted", false)), "out-of-map MOVE is rejected at submission")
		_check(str(result.get("reason", "")) == "INVALID_TARGET_CELL", "out-of-map MOVE reports INVALID_TARGET_CELL")
		var unit := move_runner.world.get_entity(unit_id)
		_check(unit != null and unit.path.is_empty(), "out-of-map MOVE leaves the unit without a path")

	_finish()


func _test_pinch_anchor(view: WarfireBattlefieldView) -> void:
	view.zoom = 1.2
	view.camera_center = view._map_local_bounds().get_center()
	view._clamp_camera()
	var midpoint := Vector2(640, 360)
	var anchor_before := view._screen_to_local(midpoint)
	view._handle_screen_touch(_touch(midpoint - Vector2(80, 0), true, 0))
	view._handle_screen_touch(_touch(midpoint + Vector2(80, 0), true, 1))
	view._handle_screen_drag(_drag(midpoint - Vector2(40, 0), Vector2(40, 0), 0))
	view._handle_screen_drag(_drag(midpoint + Vector2(40, 0), Vector2(-40, 0), 1))
	var anchor_after := view._screen_to_local(midpoint)
	_check(anchor_before.distance_to(anchor_after) < 0.5, "pinch midpoint anchor stays fixed")
	view._handle_screen_touch(_touch(midpoint - Vector2(40, 0), false, 0))
	view._handle_screen_touch(_touch(midpoint + Vector2(40, 0), false, 1))


func _test_max_zoom_anchor(view: WarfireBattlefieldView) -> void:
	view._update_zoom_limits()
	view.zoom = view.max_zoom
	view.camera_center = view._map_local_bounds().get_center()
	view._clamp_camera()
	var midpoint := Vector2(640, 360)
	var anchor_before := view._screen_to_local(midpoint)
	view._handle_screen_touch(_touch(midpoint - Vector2(40, 0), true, 0))
	view._handle_screen_touch(_touch(midpoint + Vector2(40, 0), true, 1))
	view._handle_screen_drag(_drag(midpoint - Vector2(140, 0), Vector2(-100, 0), 0))
	view._handle_screen_drag(_drag(midpoint + Vector2(140, 0), Vector2(100, 0), 1))
	var anchor_after := view._screen_to_local(midpoint)
	_check(is_equal_approx(view.zoom, view.max_zoom), "pinch clamps at max zoom")
	_check(anchor_before.distance_to(anchor_after) < 0.5, "max zoom keeps the midpoint anchor fixed")
	view._handle_screen_touch(_touch(midpoint - Vector2(140, 0), false, 0))
	view._handle_screen_touch(_touch(midpoint + Vector2(140, 0), false, 1))


func _test_camera_cannot_leave_map(view: WarfireBattlefieldView) -> void:
	view.size = Vector2(1280, 720)
	view.set_camera_frame_bottom_inset(100.0)
	view._update_zoom_limits()
	view.zoom = view.max_zoom
	var bounds := view._map_local_bounds()
	var aabb_corners := [
		bounds.position,
		Vector2(bounds.end.x, bounds.position.y),
		Vector2(bounds.position.x, bounds.end.y),
		bounds.end,
	]
	for aabb_corner in aabb_corners:
		view.camera_center = aabb_corner
		view._clamp_camera()
		var visible_corner := false
		for corner in view._map_corner_points():
			var corner_screen := view.size * 0.5 + (corner - view.camera_center) * view.zoom
			if Rect2(Vector2.ZERO, view.size).has_point(corner_screen):
				visible_corner = true
				break
		_check(visible_corner, "max zoom keeps at least one map corner visible")


func _test_camera_map_size_profiles(view: WarfireBattlefieldView) -> void:
	var original_size := view.simulation.map_state.size_cells
	view.size = Vector2(1280, 720)
	view.set_camera_frame_bottom_inset(100.0)
	for map_side in [16, 24, 32, 48, 64, 96]:
		view.simulation.map_state.size_cells = Vector2i(map_side, map_side)
		view._update_zoom_limits()
		var bounds := view._map_local_bounds()
		var frame := view._camera_frame_rect()
		var screen_size := bounds.size * view.min_zoom
		var fits := screen_size.x <= frame.size.x + 0.5 and screen_size.y <= frame.size.y + 0.5
		var tight := is_equal_approx(screen_size.x, frame.size.x) or is_equal_approx(screen_size.y, frame.size.y)
		_check(fits and tight, "map size %d gets a valid minimum-zoom frame" % map_side)
		view.camera_center = bounds.get_center()
		view.zoom = view.max_zoom
		view._clamp_camera()
		_check(view.simulation.map_state.is_inside(view._screen_to_cell(view.size * 0.5)), "map size %d keeps center content at max zoom" % map_side)
	view.simulation.map_state.size_cells = original_size
	view.set_camera_frame_bottom_inset(0.0)
	view.camera_center = view._map_local_bounds().get_center()
	view.zoom = 1.2
	view._clamp_camera()
	var view_rect := view.get_camera_view_rect()
	_check(view_rect.size.distance_to(view.size / view.zoom) < 0.5, "camera view rect matches the main viewport")


func _test_pan_inertia(view: WarfireBattlefieldView) -> void:
	view.size = Vector2(1280, 720)
	view.set_camera_frame_bottom_inset(100.0)
	view.zoom = 1.2
	view.camera_center = view._map_local_bounds().get_center()
	view._clamp_camera()
	view._pan_velocity = Vector2.ZERO
	view._pan_inertia_active = false
	var point := view.size * 0.5
	view._handle_screen_touch(_touch(point, true, 0))
	for step in range(4):
		point += Vector2(28, 0)
		view._handle_screen_drag(_drag(point, Vector2(28, 0), 0))
	view._handle_screen_touch(_touch(point, false, 0))
	_check(view._pan_inertia_active, "fast pan starts inertia on release")
	var before := view.camera_center
	view._process(0.05)
	_check(view.camera_center.x < before.x, "pan inertia continues in the drag direction")
	view._pan_inertia_active = false
	view._pan_velocity = Vector2.ZERO


func _test_two_finger_pan(view: WarfireBattlefieldView) -> void:
	view.zoom = 1.2
	view.camera_center = view._map_local_bounds().get_center()
	view._clamp_camera()
	var midpoint := Vector2(640, 360)
	var anchor_before := view._screen_to_local(midpoint)
	var left := midpoint - Vector2(80, 0)
	var right := midpoint + Vector2(80, 0)
	view._handle_screen_touch(_touch(left, true, 0))
	view._handle_screen_touch(_touch(right, true, 1))
	# Move both fingers in small alternating steps so the simulated distance
	# stays near constant, matching a real two-finger pan.
	for _step in range(10):
		left += Vector2(10, 0)
		view._handle_screen_drag(_drag(left, Vector2(10, 0), 0))
		right += Vector2(10, 0)
		view._handle_screen_drag(_drag(right, Vector2(10, 0), 1))
	var anchor_after := view._screen_to_local(midpoint + Vector2(100, 0))
	_check(anchor_before.distance_to(anchor_after) < 0.5, "two-finger pan follows fingers 1:1")
	view._handle_screen_touch(_touch(left, false, 0))
	view._handle_screen_touch(_touch(right, false, 1))


func _test_one_finger_pinch(view: WarfireBattlefieldView) -> void:
	view.zoom = 1.2
	view.camera_center = view._map_local_bounds().get_center()
	view._clamp_camera()
	var midpoint := Vector2(640, 360)
	var anchor_before := view._screen_to_local(midpoint)
	view._handle_screen_touch(_touch(midpoint - Vector2(80, 0), true, 0))
	view._handle_screen_touch(_touch(midpoint + Vector2(80, 0), true, 1))
	view._handle_screen_drag(_drag(midpoint + Vector2(180, 0), Vector2(100, 0), 1))
	var moved_midpoint := midpoint + Vector2(50, 0)
	var anchor_after := view._screen_to_local(moved_midpoint)
	_check(anchor_before.distance_to(anchor_after) < 0.5, "one moving finger keeps the anchor under the new midpoint")
	_check(view.zoom > 1.2, "one moving finger changes zoom")
	view._handle_screen_touch(_touch(midpoint - Vector2(80, 0), false, 0))
	view._handle_screen_touch(_touch(midpoint + Vector2(180, 0), false, 1))


func _test_min_zoom_anchor(view: WarfireBattlefieldView) -> void:
	view.size = Vector2(1280, 720)
	view._update_zoom_limits()
	view.zoom = view.min_zoom
	view.camera_center = view._map_local_bounds().get_center()
	view._clamp_camera()
	var midpoint := Vector2(640, 360)
	var anchor_before := view._screen_to_local(midpoint)
	view._handle_screen_touch(_touch(midpoint - Vector2(160, 0), true, 0))
	view._handle_screen_touch(_touch(midpoint + Vector2(160, 0), true, 1))
	view._handle_screen_drag(_drag(midpoint - Vector2(80, 0), Vector2(80, 0), 0))
	view._handle_screen_drag(_drag(midpoint + Vector2(80, 0), Vector2(-80, 0), 1))
	var anchor_after := view._screen_to_local(midpoint)
	_check(is_equal_approx(view.zoom, view.min_zoom), "pinch clamps at min zoom")
	_check(anchor_before.distance_to(anchor_after) < 0.5, "min zoom keeps the midpoint anchor fixed")
	view._handle_screen_touch(_touch(midpoint - Vector2(80, 0), false, 0))
	view._handle_screen_touch(_touch(midpoint + Vector2(80, 0), false, 1))


func _test_camera_corner_centering(view: WarfireBattlefieldView) -> void:
	view.size = Vector2(1280, 720)
	view._update_zoom_limits()
	view.zoom = view.max_zoom
	var corners := view._map_corner_points()
	for corner in corners:
		view.camera_center = corner
		view._clamp_camera()
		_check(view.camera_center.distance_to(corner) < 0.5, "camera can center a map corner")
		var corner_on_screen := view.size * 0.5 + (corner - view.camera_center) * view.zoom
		_check(corner_on_screen.distance_to(view.size * 0.5) < 0.5, "centered map corner reaches screen center")
	_check(view.max_zoom >= 2.39, "max zoom allows closer corner inspection")

	# Keep the pinch anchor valid even while the camera is centered on a corner.
	var corner := corners[0]
	view.camera_center = corner
	view._clamp_camera()
	var midpoint := view.size * 0.5
	var anchor_before := view._screen_to_local(midpoint)
	view._handle_screen_touch(_touch(midpoint - Vector2(40, 0), true, 0))
	view._handle_screen_touch(_touch(midpoint + Vector2(40, 0), true, 1))
	view._handle_screen_drag(_drag(midpoint - Vector2(120, 0), Vector2(-80, 0), 0))
	view._handle_screen_drag(_drag(midpoint + Vector2(120, 0), Vector2(80, 0), 1))
	var anchor_after := view._screen_to_local(midpoint)
	_check(anchor_before.distance_to(anchor_after) < 0.5, "corner pinch keeps the midpoint anchor fixed")
	view._handle_screen_touch(_touch(midpoint - Vector2(120, 0), false, 0))
	view._handle_screen_touch(_touch(midpoint + Vector2(120, 0), false, 1))


func _test_pinch_anchor_at_frame_boundary(view: WarfireBattlefieldView) -> void:
	view.size = Vector2(1280, 720)
	view.set_camera_frame_bottom_inset(100.0)
	view._update_zoom_limits()
	var corner := view._map_corner_points()[0]
	view.zoom = view.min_zoom
	view.camera_center = corner
	var midpoint := view.size * 0.5
	var anchor_before := view._screen_to_local(midpoint)
	view._handle_screen_touch(_touch(midpoint - Vector2(80, 0), true, 0))
	view._handle_screen_touch(_touch(midpoint + Vector2(80, 0), true, 1))
	view._handle_screen_drag(_drag(midpoint - Vector2(140, 0), Vector2(-60, 0), 0))
	view._handle_screen_drag(_drag(midpoint + Vector2(140, 0), Vector2(60, 0), 1))
	var anchor_after := view._screen_to_local(midpoint)
	_check(anchor_before.distance_to(anchor_after) < 0.5, "pinch keeps the midpoint anchor at a frame boundary")
	_check(view.camera_center.distance_to(corner) < 0.5, "active pinch does not clamp the camera away from its anchor")
	view._handle_screen_touch(_touch(midpoint - Vector2(140, 0), false, 0))
	view._handle_screen_touch(_touch(midpoint + Vector2(140, 0), false, 1))


func _test_min_zoom_frame_recenter(view: WarfireBattlefieldView) -> void:
	view.size = Vector2(1280, 720)
	view.set_camera_frame_bottom_inset(100.0)
	var bounds := view._map_local_bounds()
	var frame := view._camera_frame_rect()
	# Start at a corner and zoom all the way out. The camera must pull back so
	# the map remains framed above the bottom HUD instead of shrinking into a
	# corner that leaves the player looking at mostly black background.
	view.zoom = view.max_zoom
	view.camera_center = view._map_corner_points()[0]
	view._clamp_camera()
	view.zoom = view.min_zoom
	view._clamp_camera()
	var screen_min := view.size * 0.5 + (bounds.position - view.camera_center) * view.zoom
	var screen_end := view.size * 0.5 + (bounds.end - view.camera_center) * view.zoom
	_check(screen_min.x >= frame.position.x - 0.5 and screen_end.x <= frame.end.x + 0.5, "min zoom keeps the whole map inside the horizontal frame")
	_check(screen_min.y >= frame.position.y - 0.5 and screen_end.y <= frame.end.y + 0.5, "min zoom keeps the whole map above the bottom HUD")
	var covers_frame := is_equal_approx(screen_end.x - screen_min.x, frame.size.x) or is_equal_approx(screen_end.y - screen_min.y, frame.size.y)
	_check(covers_frame, "min zoom fits the map tightly inside the playable frame")
	_check(view.camera_center.distance_to(bounds.get_center()) > 1.0, "min zoom recenters the map for the HUD-clearance frame")

	# The zoomed-in corner framing remains available at maximum zoom.
	view.zoom = view.max_zoom
	view.camera_center = view._map_corner_points()[0]
	view._clamp_camera()
	_check(view.camera_center.distance_to(view._map_corner_points()[0]) < 0.5, "max zoom still permits map-corner centering")


func _find_outside_screen(view: WarfireBattlefieldView, runner: WarfireSimulationRunner) -> Vector2:
	var candidates := [Vector2.ZERO, Vector2(view.size.x, 0), Vector2(0, view.size.y), Vector2(view.size.x, view.size.y)]
	for candidate in candidates:
		if not runner.map_state.is_inside(view._screen_to_cell(candidate)):
			return candidate
	return Vector2(-1, -1)


func _touch(position: Vector2, pressed: bool, index: int) -> InputEventScreenTouch:
	var event := InputEventScreenTouch.new()
	event.position = position
	event.pressed = pressed
	event.index = index
	return event


func _drag(position: Vector2, relative: Vector2, index: int) -> InputEventScreenDrag:
	var event := InputEventScreenDrag.new()
	event.position = position
	event.relative = relative
	event.index = index
	return event


func _mouse_button(position: Vector2, pressed: bool) -> InputEventMouseButton:
	var event := InputEventMouseButton.new()
	event.position = position
	event.button_index = MOUSE_BUTTON_LEFT
	event.pressed = pressed
	return event


func _mouse_motion(position: Vector2, relative: Vector2) -> InputEventMouseMotion:
	var event := InputEventMouseMotion.new()
	event.position = position
	event.relative = relative
	return event


func _check(condition: bool, message: String) -> void:
	checks += 1
	if not condition:
		failures.append(message)


func _finish() -> void:
	if failures.is_empty():
		print("INPUT GESTURE TESTS PASSED: %d checks" % checks)
		quit(0)
	else:
		print("INPUT GESTURE TESTS FAILED: %d/%d checks failed" % [failures.size(), checks])
		for failure in failures:
			print(" - ", failure)
		quit(1)
