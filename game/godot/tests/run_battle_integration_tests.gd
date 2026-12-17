extends SceneTree

const AudioManager = preload("res://scripts/audio/audio_manager.gd")

var failures: Array[String] = []
var checks: int = 0


func _initialize() -> void:
	call_deferred("_run")


func _run() -> void:
	var scene_resource := load("res://scenes/game/Battle.tscn")
	var scene: Node = scene_resource.instantiate()
	root.add_child(scene)
	for _frame in range(3):
		await process_frame
	if not (scene is WarfireBattleController):
		_check(false, "battle controller instantiates")
		_finish()
		return
	var controller := scene as WarfireBattleController
	_check(not bool(ProjectSettings.get_setting("application/config/quit_on_go_back")), "mobile back requests are routed into the game")
	_check(WarfireBattleController.is_compact_viewport(Vector2(960, 540)), "battle classifies 960x540 as compact HUD")
	_check(not WarfireBattleController.is_compact_viewport(Vector2(1280, 720)), "battle keeps 1280x720 in standard HUD layout")
	_check(controller.simulation != null, "battle simulation starts")
	if controller.simulation == null:
		_finish()
		return
	controller._set_ai_difficulty("easy")
	_check(controller.ai.decision_interval == 60 and controller.ai.target_worker_count == 7 and controller.ai.min_attack_units == 8, "easy AI difficulty applies")
	_check(not controller.ai.prioritize_age_progression and controller.ai.minimum_defense_units == 0, "easy AI keeps legacy aggressive profile")
	controller._set_ai_difficulty("hard")
	_check(controller.ai.decision_interval == 30 and controller.ai.target_worker_count == 12 and controller.ai.min_attack_units == 4, "hard AI difficulty applies")
	controller._set_ai_difficulty("normal")
	_check(controller.ai.decision_interval == 40 and controller.ai.target_worker_count == 10 and controller.ai.min_attack_units == 5, "normal AI difficulty restores defaults")
	_check(controller.ai.prioritize_age_progression and controller.ai.prefer_latest_age_units, "normal AI applies age-priority strategy")
	_check(controller.ai.minimum_population_buildings == 2 and controller.ai.minimum_defense_units == 6, "normal AI applies minimum defense profile")
	_check(controller.ai.next_attack_tick == 9000, "normal AI delays decisive attack")
	var qa_age3_id: String = controller._qa_age_id_by_tier(3)
	var qa_age4_id: String = controller._qa_age_id_by_tier(4)
	var qa_age3_definition: Dictionary = controller.registry.ages.get(qa_age3_id, {})
	var qa_age4_definition: Dictionary = controller.registry.ages.get(qa_age4_id, {})
	var qa_age3_pair: Dictionary = controller._qa_find_production_pair(qa_age3_definition.get("unlock_building_ids", []), qa_age3_definition.get("unlock_unit_ids", []))
	var qa_age4_pair: Dictionary = controller._qa_find_production_pair(qa_age4_definition.get("unlock_building_ids", []), qa_age4_definition.get("unlock_unit_ids", []))
	_check(not qa_age3_id.is_empty() and not qa_age4_id.is_empty(), "age UI QA resolves tier 3 and tier 4 ages")
	_check(not qa_age3_pair.is_empty() and not qa_age4_pair.is_empty(), "age UI QA resolves new production pairs from content")
	_check(controller._unit_role_text(controller.registry.units["unit.core.swordsman"]) == "近战", "production labels expose melee role")
	_check(controller._unit_role_text(controller.registry.units["unit.core.archer"]) == "远程", "production labels expose ranged role")
	_check(controller._unit_role_text(controller.registry.units["unit.core.spearman"]) == "反骑", "production labels expose anti-cavalry role")
	_check(controller._unit_role_text(controller.registry.units["unit.core.light_cavalry"]) == "机动", "production labels expose cavalry role")
	_check(controller._match_format_text() == "1V1", "crossroads labels match as 1V1")
	var original_map_id := controller.simulation.world.map_id
	controller.simulation.world.map_id = "map.warfire_grand_frontier"
	_check(controller._match_format_text() == "4V4", "grand frontier labels match as 4V4")
	controller.simulation.world.map_id = original_map_id
	_check(controller.battlefield.team_observation != null, "battlefield observation is attached")
	_check(controller.minimap.team_observation != null, "minimap observation is attached")
	_check(controller.minimap_panel != null and controller.minimap_toggle_button != null, "minimap exposes a visual collapse control")
	_check(not controller.minimap_collapsed and controller.minimap.visible, "minimap starts expanded")
	await process_frame
	var expanded_minimap_rect := controller.minimap_panel.get_global_rect()
	var top_bar_rect := controller.top_bar_panel.get_global_rect()
	var selection_rect := controller.selection_panel.get_global_rect()
	var bottom_bar_rect := controller.bottom_bar_panel.get_global_rect()
	_check(controller.minimap_panel.anchor_top == 0.0 and controller.minimap_panel.anchor_bottom == 0.0, "minimap is anchored to the top-left HUD area")
	_check(expanded_minimap_rect.position.x <= 20.0 and expanded_minimap_rect.position.y <= 20.0, "expanded minimap sits in the upper-left corner")
	_check(not expanded_minimap_rect.intersects(top_bar_rect), "minimap and resource/action bar do not overlap")
	_check(top_bar_rect.position.x >= expanded_minimap_rect.end.x, "resource/time HUD starts to the right of the minimap")
	_check(selection_rect.position.x <= 20.0, "selection and formation panel hugs the left safe edge")
	_check(not selection_rect.intersects(expanded_minimap_rect), "selection panel stays clear of the minimap")
	_check(not selection_rect.intersects(bottom_bar_rect), "selection panel stays clear of the bottom action bar")
	_check(selection_rect.size.y <= 155.0, "selection panel uses a compact height")
	controller.minimap_toggle_button.emit_signal("pressed")
	await process_frame
	_check(controller.minimap_collapsed and not controller.minimap.visible, "minimap collapse hides the map view")
	var collapsed_minimap_rect := controller.minimap_panel.get_global_rect()
	_check(collapsed_minimap_rect.size.y < expanded_minimap_rect.size.y, "collapsed minimap releases vertical HUD space")
	_check(not collapsed_minimap_rect.intersects(controller.top_bar_panel.get_global_rect()), "collapsed minimap stays clear of the top bar")
	controller.minimap_toggle_button.emit_signal("pressed")
	await process_frame
	_check(not controller.minimap_collapsed and controller.minimap.visible, "minimap collapse toggles back to expanded")
	controller._compact_layout = true
	controller._layout_minimap_and_selection(0.0, 0.0, 0.0, 0.0)
	_check(controller.minimap_panel.offset_right <= 190.0, "compact HUD narrows the minimap")
	_check(controller.top_bar_panel.offset_left >= controller.minimap_panel.offset_right + 8.0, "compact top bar remains right of the minimap")
	_check(controller.selection_panel.offset_left <= 16.0, "compact selection panel remains at the left edge")
	_check(controller.selection_panel.offset_top >= -236.0, "compact selection panel reduces vertical footprint")
	controller._compact_layout = false
	controller._apply_safe_area_layout()
	await process_frame
	controller._set_selection([])
	await process_frame
	var empty_selection_rect := controller.selection_panel.get_global_rect()
	_check(empty_selection_rect.size.y <= 76.0, "empty selection panel compresses to a compact one-row height")
	_check(empty_selection_rect.size.x <= 430.0, "empty selection panel narrows when no formations exist")
	_check(not controller.selection_bottom_row.visible, "empty selection panel hides inactive detail and formation controls")
	controller._select_initial_workers()
	await process_frame
	_check(controller.selection_bottom_row.visible, "selecting units restores the detail and formation row")
	_check(controller.selection_panel.get_global_rect().size.y >= 120.0, "selected panel restores full working height")
	for group_button in controller.control_group_buttons.values():
		_check((group_button as Button).custom_minimum_size.y >= 48.0, "formation buttons retain 48px logical touch height")
	var label_view := controller.battlefield as WarfireBattlefieldView
	label_view._entity_label_candidates.clear()
	for label_index in range(40):
		label_view._entity_label_candidates.append({
			"text": "兵",
			"preferred": Vector2(180.0 + float(label_index % 8) * 3.0, 240.0 + float(label_index / 8) * 3.0),
			"font_size": 14,
			"centered": true,
			"priority": 90 if label_index == 0 else 40,
			"entity_id": label_index + 1,
		})
	var laid_out_labels: Array[Dictionary] = label_view.layout_entity_labels(label_view._entity_label_candidates, label_view.get_theme_default_font(), label_view.size)
	_check(laid_out_labels.size() <= WarfireBattlefieldView.MAX_ENTITY_LABELS, "dense unit labels respect the visible label budget")
	var label_overlap := false
	for first_index in range(laid_out_labels.size()):
		for second_index in range(first_index + 1, laid_out_labels.size()):
			var first_rect: Rect2 = laid_out_labels[first_index].get("rect", Rect2())
			var second_rect: Rect2 = laid_out_labels[second_index].get("rect", Rect2())
			if first_rect.intersects(second_rect):
				label_overlap = true
				break
		if label_overlap:
			break
	_check(not label_overlap, "dense unit labels use deterministic collision avoidance")
	var high_priority_cluster: Array[Dictionary] = []
	for cluster_index in range(12):
		high_priority_cluster.append({
			"text": "剑",
			"preferred": Vector2(640.0 + float(cluster_index % 4) * 2.0, 360.0 + float(cluster_index / 4) * 2.0),
			"font_size": 18,
			"centered": true,
			"priority": 90,
			"entity_id": 100 + cluster_index,
		})
	var cluster_labels: Array[Dictionary] = label_view.layout_entity_labels(high_priority_cluster, label_view.get_theme_default_font(), Vector2(1280.0, 720.0))
	_check(cluster_labels.size() >= 1 and cluster_labels.size() <= WarfireBattlefieldView.MAX_ENTITY_LABELS, "same-priority selected cluster keeps at least one readable label")
	var cluster_overlap := false
	for first_index in range(cluster_labels.size()):
		for second_index in range(first_index + 1, cluster_labels.size()):
			var first_rect: Rect2 = cluster_labels[first_index].get("rect", Rect2())
			var second_rect: Rect2 = cluster_labels[second_index].get("rect", Rect2())
			if first_rect.intersects(second_rect):
				cluster_overlap = true
				break
		if cluster_overlap:
			break
	_check(not cluster_overlap, "same-priority selected labels also avoid overlap in dense clusters")
	_check(int(cluster_labels[0].get("entity_id", 0)) == 100 and int(cluster_labels[0].get("priority", 0)) == 90, "highest-priority selected label remains placed first")
	label_view._entity_label_candidates.clear()
	controller.minimap.set_alert_cells([Vector2i(3, 3)])
	_check(controller.minimap.alert_cells.size() == 1, "minimap accepts alert markers")
	controller.minimap.clear_alert_cells()
	_check(controller.food_label.get_parent().get_child_count() == 2 and controller.gold_label.get_parent().get_child_count() == 2, "resource HUD pairs icons with values")
	_check(controller.network_state_badge != null and not controller.network_state_badge.visible, "local battle keeps network badge compact/hidden")
	var base := _find_building(controller.simulation, 1, "tag.main_base")
	var workers := _find_units(controller.simulation, 1, "tag.worker")
	_check(base != null, "human main base exists")
	_check(workers.size() == 3, "initial workers selected by controller")
	var sequence_checks := [
		["unit.core.villager", true], ["unit.core.swordsman", false], ["unit.core.archer", false],
		["unit.core.spearman", false], ["unit.core.light_cavalry", false],
		["unit.core.heavy_cavalry", false], ["unit.core.siege_ram", false],
	]
	for sequence_entry in sequence_checks:
		var unit_definition: Dictionary = controller.registry.units.get(str(sequence_entry[0]), {})
		for sequence_state in ["idle", "move", "attack"]:
			_check(label_view._unit_sequence_frames(unit_definition, sequence_state, "high").size() == 3, "battlefield selects three-frame sequence: %s/%s" % [str(sequence_entry[0]), sequence_state])
			_check(label_view._unit_sequence_frames(unit_definition, sequence_state, "low").size() == 1, "battlefield keeps low-quality single frame: %s/%s" % [str(sequence_entry[0]), sequence_state])
		for formal_state in ["hit", "death"]:
			_check(label_view._unit_sequence_frames(unit_definition, formal_state, "high").size() == 2, "battlefield selects two-frame formal state: %s/%s" % [str(sequence_entry[0]), formal_state])
			_check(label_view._unit_sequence_frames(unit_definition, formal_state, "low").size() == 1, "battlefield keeps one-frame formal fallback: %s/%s" % [str(sequence_entry[0]), formal_state])
		if bool(sequence_entry[1]):
			_check(label_view._unit_sequence_frames(unit_definition, "gather", "high").size() == 3 and label_view._unit_sequence_frames(unit_definition, "gather", "low").size() == 1, "battlefield selects villager gather sequence with low fallback")
	_check(label_view._command_vfx_id("MOVE") == "vfx.command_move" and label_view._command_vfx_id("ATTACK") == "vfx.command_attack" and label_view._command_vfx_id("ATTACK_MOVE") == "vfx.attack_move" and label_view._command_vfx_id("REPAIR") == "vfx.repair_spark", "command markers resolve dedicated atlas VFX ids")
	_check(label_view._pulse_vfx_id("building_destroyed") == "vfx.building_destroyed" and label_view._pulse_vfx_id("building_completed") == "vfx.building_completed" and label_view._pulse_vfx_id("age_researched") == "vfx.age_researched" and label_view._pulse_vfx_id("tech_researched") == "vfx.tech_researched", "world pulses resolve dedicated atlas VFX ids")
	label_view.add_unit_death_effect(base.cell + Vector2i(4, 4), "unit.core.swordsman", 1)
	var death_feedback: Dictionary = label_view.unit_death_effects[-1]
	var death_frames: Array = death_feedback.get("frame_entries", [])
	_check(death_frames.size() == 2, "unit death feedback queues both formal death frames")
	if death_frames.size() == 2:
		_check(str((death_frames[0] as Dictionary).get("asset_id", "")) == "unit.swordsman.death" and str((death_frames[1] as Dictionary).get("asset_id", "")) == "unit.swordsman.death.b", "unit death feedback preserves ordered death frame ids")
	label_view.unit_death_effects.clear()
	_check(controller.selected_ids.size() == 3, "controller owns initial selection")
	_check(controller.ready_overlay.visible, "ready overlay is shown before battle")
	_check(controller.ready_subtitle_label.text.contains(controller._ai_difficulty_text()), "ready overlay shows read-only lobby AI difficulty")
	var ready_difficulty_choices := 0
	for ready_button in controller.ready_overlay.find_children("*", "Button", true, false):
		if (ready_button as Button).text.strip_edges() in ["轻松", "标准", "强硬"]:
			ready_difficulty_choices += 1
	_check(ready_difficulty_choices == 0, "ready overlay has no selectable AI difficulty buttons")
	_check(controller.top_exit_button != null and controller.top_exit_button.pressed.is_connected(Callable(controller, "_exit_game")), "top exit button returns to lobby")
	_check(controller.ready_exit_button != null and controller.ready_exit_button.pressed.is_connected(Callable(controller, "_exit_game")), "ready overlay exit button returns to lobby")
	_check(controller.pause_exit_button != null and controller.pause_exit_button.pressed.is_connected(Callable(controller, "_exit_game")), "pause overlay exit button returns to lobby")
	_check(controller.match_exit_button != null and controller.match_exit_button.pressed.is_connected(Callable(controller, "_exit_game")), "match overlay exit button returns to lobby")
	controller._on_network_game_event({
		"event_type": "COMMAND_REJECTED",
		"command_id": "cmd-test",
		"command_type": "BUILD",
		"reason": "BUILDING_CELL_OCCUPIED",
	})
	_check("占用" in controller.status_label.text, "network game event maps application rejection to visible status")
	var original_local_player := controller.local_player_id
	controller.local_player_id = 2
	controller._refresh_runtime()
	_check("人口 %d/" % controller.simulation.get_population_used(2) in controller.population_label.text, "population HUD follows local player identity")
	controller.local_player_id = original_local_player
	controller._refresh_runtime()
	var group_a := controller.simulation.spawn_unit(1, "unit.core.swordsman", base.cell + Vector2i(5, 0))
	var group_b := controller.simulation.spawn_unit(1, "unit.core.swordsman", base.cell + Vector2i(6, 0))
	controller._set_selection([group_a, group_b])
	var combat_payload: Dictionary = controller._build_context_drawer_payload()
	var combat_items: Array = combat_payload.get("items", [])
	var combat_sections: Dictionary = {}
	var formation_count := 0
	for raw_item in combat_items:
		if raw_item is Dictionary:
			var item := raw_item as Dictionary
			combat_sections[str(item.get("section", ""))] = true
			if str(item.get("action", "")) == "control_group":
				formation_count += 1
	_check(str(combat_payload.get("title", "")) == "部队指令" and combat_sections.has("常用指令") and combat_sections.has("编队") and combat_sections.has("快捷"), "unit selection groups common commands, formations and shortcuts in drawer data")
	_check(formation_count == 4, "unit drawer exposes four compact formation cards")
	_check(controller.action_context_button != null and controller.action_context_button.visible, "context drawer button is always reachable")
	controller._on_context_action_pressed()
	await process_frame
	_check(controller.action_drawer != null and controller.action_drawer.is_open(), "unit context button opens the action drawer")
	_check(controller.action_drawer.items_box.get_child_count() >= combat_items.size(), "unit drawer renders its grouped cards")
	controller.action_drawer.close_drawer()
	_check(not controller.action_drawer.is_open() and controller.selected_ids == [group_a, group_b], "closing unit drawer preserves selection")
	controller.control_group_toggle.set_pressed_no_signal(true)
	controller._toggle_control_group_assignment()
	_check(controller.control_group_toggle.text == "取消", "control group assignment mode has visible state")
	controller._handle_control_group(2)
	_check(controller.control_groups[2] == [group_a, group_b], "control group saves the current unit selection")
	_check(not controller.control_group_toggle.button_pressed, "saving a control group exits assignment mode")
	controller._handle_action("select_workers", null)
	controller._handle_control_group(2)
	_check(controller.selected_ids == [group_a, group_b], "control group recalls saved units")
	controller.simulation.world.remove_entity(group_b)
	controller._handle_control_group(2)
	_check(controller.selected_ids == [group_a], "control group drops dead or missing unit ids")
	controller.simulation.world.remove_entity(group_a)
	var many_ids: Array[int] = []
	for index in range(26):
		var offset := Vector2i(8 + index % 6, 4 + floori(float(index) / 6.0))
		many_ids.append(controller.simulation.spawn_unit(1, "unit.core.swordsman", base.cell + offset))
	controller._set_selection(many_ids)
	_check(controller.selected_ids.size() == controller.MAX_SELECTION, "selection is truncated to the configured maximum")
	_check("最多同时选择" in controller.status_label.text, "selection truncation is explained to the player")
	controller._set_selection([many_ids[0], many_ids[0]])
	_check(controller.selected_ids.size() == 1, "selection removes duplicate entity ids")
	for entity_id in many_ids:
		controller.simulation.world.remove_entity(entity_id)
	controller._set_selection([base.entity_id])
	_check(controller.selection_hp_bar != null and controller.selection_hp_bar.visible and int(controller.selection_hp_bar.value) == base.hp, "selection card shows authoritative health bar")
	var building_payload: Dictionary = controller._build_context_drawer_payload()
	var building_items: Array = building_payload.get("items", [])
	var building_sections: Dictionary = {}
	var building_meta_complete := true
	for raw_item in building_items:
		if raw_item is Dictionary:
			var item := raw_item as Dictionary
			building_sections[str(item.get("section", ""))] = true
			if not item.has("meta") or not item.has("detail") or not item.has("reason") or not item.has("enabled"):
				building_meta_complete = false
	_check(str(building_payload.get("title", "")) == controller._definition_name(base.definition_id), "building drawer uses content-driven title")
	_check(building_sections.has("生产") and building_sections.has("科技") and building_sections.has("时代"), "building drawer groups production, technology and age cards")
	_check(building_meta_complete, "building cards expose cost, prerequisites and disabled-reason fields")
	var context_label := controller.action_context_button.get_node_or_null("ButtonContent/ButtonLabel") as Label
	_check(context_label != null and context_label.text == "生产/科技", "building context button labels grouped production and research")
	_check(controller.action_bar.get_child_count() > 0 and _action_button_exists(controller, "空闲农民") and _action_button_exists(controller, "空闲部队"), "context bar exposes idle quick actions")
	_check(controller.action_scroll != null, "context actions use a horizontal scroll container")
	_check(controller.action_scroll.horizontal_scroll_mode == ScrollContainer.SCROLL_MODE_AUTO, "context action scroll is automatic")
	_check(controller.action_scroll.mouse_filter == Control.MOUSE_FILTER_STOP, "context action gestures do not reach the battlefield")
	controller._set_selection([base.entity_id])
	controller._rebuild_actions()
	controller.bottom_bar_panel.offset_right = -700.0
	for _frame in range(2):
		await process_frame
	var action_bar_width := controller.action_bar.get_combined_minimum_size().x
	var action_viewport_width := controller.action_scroll.size.x
	_check(action_bar_width > action_viewport_width, "wide context action sets overflow a narrow viewport")
	_check(controller.action_more_button.visible, "overflow exposes an explicit more-actions affordance")
	controller.action_scroll.scroll_horizontal = 0
	controller._advance_action_scroll()
	await process_frame
	_check(controller.action_scroll.scroll_horizontal > 0, "more-actions affordance advances the context action bar")
	controller.bottom_bar_panel.offset_right = -10.0
	controller._apply_safe_area_layout()
	controller._start_battle()
	_check(not controller.ready_overlay.visible, "start button hides ready overlay")
	controller._set_selection([workers[0].entity_id])
	var worker_payload: Dictionary = controller._build_context_drawer_payload()
	var worker_items: Array = worker_payload.get("items", [])
	var worker_build_card: Dictionary = {}
	for raw_item in worker_items:
		if raw_item is Dictionary and str((raw_item as Dictionary).get("action", "")) == "build":
			worker_build_card = raw_item as Dictionary
			break
	_check(str(worker_payload.get("title", "")) == "建造" and not worker_build_card.is_empty(), "worker drawer exposes data-driven building cards")
	_check(str(worker_build_card.get("meta", "")) != "" and str(worker_build_card.get("detail", "")).contains("时代："), "worker build card shows cost and age context")
	var worker_player := controller.simulation.world.get_player(1)
	var saved_worker_resources: Dictionary = worker_player.resources.duplicate(true)
	for resource_id in worker_player.resources:
		worker_player.resources[resource_id] = 0
	var poor_worker_items: Array = controller._build_worker_drawer_items()
	var poor_reason := ""
	for raw_item in poor_worker_items:
		if raw_item is Dictionary and str((raw_item as Dictionary).get("action", "")) == "build":
			poor_reason = str((raw_item as Dictionary).get("reason", ""))
			_check(not bool((raw_item as Dictionary).get("enabled", true)), "unaffordable building card is disabled")
			break
	_check(poor_reason == "资源不足", "unaffordable building card explains resource shortage")
	worker_player.resources = saved_worker_resources
	controller._on_context_action_pressed()
	await process_frame
	_check(controller.action_drawer.is_open() and controller.action_drawer.header_title_label.text == "建造", "worker context opens the build card drawer")
	_check(controller.action_drawer.items_box.get_child_count() >= worker_items.size(), "build drawer renders building and repair cards")
	controller._handle_back_request()
	_check(not controller.action_drawer.is_open() and controller.selected_ids == [workers[0].entity_id], "Back closes build drawer without changing worker selection")
	controller._on_action_drawer_item_selected(worker_build_card)
	_check(controller.input_modes.mode == WarfireInputModeController.Mode.BUILD_PLACEMENT, "selecting a build card enters placement mode")
	_check(controller.selected_ids == [workers[0].entity_id], "build card keeps current worker selection")
	controller._handle_action("cancel", null)
	controller._set_game_paused(true)
	var paused_tick := controller.simulation.world.tick
	controller._process(1.0)
	_check(controller.pause_overlay.visible, "pause overlay is shown")
	_check(controller.simulation.world.tick == paused_tick, "pause stops simulation ticks")
	controller._set_game_paused(false)
	_check(not controller.pause_overlay.visible, "resume hides pause overlay")
	controller._notification(Node.NOTIFICATION_APPLICATION_FOCUS_OUT)
	_check(controller.game_paused, "application focus loss auto-pauses local match")
	controller._set_game_paused(false)
	controller.input_modes.set_attack_move()
	controller._notification(Node.NOTIFICATION_WM_GO_BACK_REQUEST)
	_check(controller.input_modes.is_default() and not controller.game_paused, "back request cancels an active command mode first")
	controller._notification(Node.NOTIFICATION_WM_GO_BACK_REQUEST)
	_check(controller.game_paused and controller.pause_overlay.visible, "back request opens pause in default gameplay state")
	controller._notification(Node.NOTIFICATION_WM_GO_BACK_REQUEST)
	_check(controller.game_paused and controller.pause_overlay.visible, "back request stays on pause until the player confirms")
	_check(controller.pause_exit_button != null and controller.pause_exit_button.text == "退出游戏", "pause overlay exposes an explicit exit action")
	controller._set_game_paused(false)
	controller.input_modes.set_box_select()
	var min_point := Vector2(99999, 99999)
	var max_point := Vector2(-99999, -99999)
	for worker in workers:
		var screen_position: Vector2 = controller.battlefield._screen_for_entity(worker)
		min_point.x = minf(min_point.x, screen_position.x)
		min_point.y = minf(min_point.y, screen_position.y)
		max_point.x = maxf(max_point.x, screen_position.x)
		max_point.y = maxf(max_point.y, screen_position.y)
	controller.battlefield._emit_box_selection(Rect2(min_point - Vector2(20, 20), max_point - min_point + Vector2(40, 40)))
	_check(controller.selected_ids.size() == workers.size(), "box selection selects all visible workers")
	_check(controller.input_modes.is_default(), "box selection exits box mode")
	controller._on_minimap_camera_requested(Vector2i(24, 24))
	_check(controller.battlefield.get_camera_cell_center().distance_to(Vector2(24, 24)) < 2.0, "minimap moves camera")
	if base == null or workers.is_empty():
		_finish()
		return

	var placement_out_of_bounds := controller.simulation._building_placement_error(
		"building.core.house", Vector2i(-2, -2), 1)
	_check(placement_out_of_bounds == "BUILDING_OUT_OF_BOUNDS", "building placement distinguishes out-of-bounds cells")
	var placement_occupied := controller.simulation._building_placement_error(
		"building.core.house", base.cell, 1)
	_check(placement_occupied == "BUILDING_CELL_OCCUPIED", "building placement distinguishes occupied cells")
	var blocked_cell := WarfireSimulationRunner.INVALID_CELL
	for y in range(controller.simulation.map_state.size_cells.y):
		for x in range(controller.simulation.map_state.size_cells.x):
			var candidate := Vector2i(x, y)
			if not controller.simulation.map_state.is_static_walkable(candidate):
				blocked_cell = candidate
				break
		if blocked_cell != WarfireSimulationRunner.INVALID_CELL:
			break
	_check(blocked_cell != WarfireSimulationRunner.INVALID_CELL, "integration blocked placement cell found")
	if blocked_cell != WarfireSimulationRunner.INVALID_CELL:
		var placement_blocked := controller.simulation._building_placement_error(
			"building.core.house", blocked_cell, 1)
		_check(placement_blocked == "BUILDING_TERRAIN_BLOCKED", "building placement distinguishes blocked terrain")
	_check(controller.simulation._building_placement_error(
		"building.core.main_base", base.cell + Vector2i(8, 8), 1) == "BUILDING_NOT_BUILDABLE", "building placement rejects main-base placement")
	controller._set_selection([workers[0].entity_id])
	controller._handle_action("build", "building.core.house")
	controller._on_ground_tapped(base.cell)
	_check(not controller.pending_build_valid and "占用" in controller.status_label.text, "invalid build preview explains occupied footprint")
	var before_rejection := controller.simulation.world.event_log.size()
	var rejected_build := controller.simulation.submit_command(1, "BUILD", {
		"unit_ids": [workers[0].entity_id],
		"building_definition_id": "building.core.house",
		"target_cell": [base.cell.x, base.cell.y],
	})
	_check(bool(rejected_build.get("accepted", false)), "placement rejection reaches authoritative application")
	controller.simulation.step(1)
	var rejection_reason := ""
	for index in range(controller.simulation.world.event_log.size() - 1, before_rejection - 1, -1):
		var event: Dictionary = controller.simulation.world.event_log[index]
		if str(event.get("type", "")) == "COMMAND_REJECTED" and str(event.get("command_type", "")) == "BUILD":
			rejection_reason = str(event.get("reason", ""))
			break
	_check(rejection_reason == "BUILDING_CELL_OCCUPIED", "authoritative build rejection preserves the placement reason")
	controller._handle_action("cancel", null)
	var player_one := controller.simulation.world.get_player(1)
	var age_requirement_cell := controller.simulation._find_free_building_anchor(base.cell, "building.core.barracks", 10, 1)
	_check(age_requirement_cell != WarfireSimulationRunner.INVALID_CELL, "age resource test barracks placement found")
	var age_requirement_barracks := 0
	var previous_completed_ids: Array[String] = player_one.completed_technology_ids.duplicate()
	if age_requirement_cell != WarfireSimulationRunner.INVALID_CELL:
		age_requirement_barracks = controller.simulation.spawn_building(1, "building.core.barracks", age_requirement_cell, true)
		player_one.completed_technology_ids.append("tech.core.improved_tools")
	var saved_resources: Dictionary = player_one.resources.duplicate(true)
	for resource_id in player_one.resources:
		player_one.resources[resource_id] = 0
	controller._set_selection([base.entity_id])
	controller._research("age.2")
	controller.simulation.step(1)
	controller._refresh_runtime()
	_check("资源不足" in controller.status_label.text and player_one.research.is_empty(), "age research reports insufficient resources")
	player_one.resources = saved_resources
	player_one.completed_technology_ids = previous_completed_ids
	if age_requirement_barracks != 0:
		controller.simulation.world.remove_entity(age_requirement_barracks)

	var research_building_cell := controller.simulation._find_free_building_anchor(base.cell, "building.core.barracks", 10, 1)
	_check(research_building_cell != WarfireSimulationRunner.INVALID_CELL, "research test barracks placement found")
	if research_building_cell != WarfireSimulationRunner.INVALID_CELL:
		var incomplete_barracks := controller.simulation.spawn_building(1, "building.core.barracks", research_building_cell, false)
		controller._set_selection([incomplete_barracks])
		controller._research("tech.core.improved_tools")
		controller.simulation.step(1)
		controller._refresh_runtime()
		_check("建筑尚未完成" in controller.status_label.text, "research reports incomplete building")
		controller.simulation.world.remove_entity(incomplete_barracks)

	var complete_barracks_cell := controller.simulation._find_free_building_anchor(base.cell, "building.core.barracks", 12, 1)
	if complete_barracks_cell != WarfireSimulationRunner.INVALID_CELL:
		var complete_barracks := controller.simulation.spawn_building(1, "building.core.barracks", complete_barracks_cell, true)
		controller._set_selection([complete_barracks])
		controller._research("tech.core.improved_tools")
		controller.simulation.step(1)
		controller._refresh_runtime()
		_check("不能执行此研究" in controller.status_label.text, "research reports wrong building type")
		controller.simulation.world.remove_entity(complete_barracks)

	player_one.research = {"kind": "technology", "id": "manual.pending", "building_id": base.entity_id, "remaining_ticks": 5}
	controller._set_selection([base.entity_id])
	controller._refresh_runtime()
	var age_card := _drawer_card(controller, "升级第二时代")
	_check(not age_card.is_empty() and not bool(age_card.get("enabled", true)) and "研究或升级" in str(age_card.get("reason", "")), "age and research cards disable while research is active")
	controller._research("tech.core.improved_tools")
	controller.simulation.step(1)
	controller._refresh_runtime()
	_check("已有研究或时代升级" in controller.status_label.text, "research reports an already active research")
	player_one.research.clear()
	player_one.completed_technology_ids.append("tech.core.improved_tools")
	controller._set_selection([base.entity_id])
	controller._research("tech.core.improved_tools")
	controller.simulation.step(1)
	controller._refresh_runtime()
	_check("已经完成" in controller.status_label.text, "research reports completed technology")
	player_one.completed_technology_ids.erase("tech.core.improved_tools")
	controller._refresh_runtime()

	player_one.completed_technology_ids.append("tech.core.improved_tools")
	controller._set_selection([base.entity_id])
	controller._refresh_runtime()
	age_card = _drawer_card(controller, "升级第二时代")
	_check(not age_card.is_empty() and not bool(age_card.get("enabled", true)) and "前置：" in str(age_card.get("reason", "")), "age card waits for required buildings")
	var age_gate_cell := controller.simulation._find_free_building_anchor(base.cell, "building.core.barracks", 14, 1)
	_check(age_gate_cell != WarfireSimulationRunner.INVALID_CELL, "age gate barracks placement found")
	var age_gate_barracks := 0
	if age_gate_cell != WarfireSimulationRunner.INVALID_CELL:
		age_gate_barracks = controller.simulation.spawn_building(1, "building.core.barracks", age_gate_cell, true)
		controller._refresh_runtime()
		age_card = _drawer_card(controller, "升级第二时代")
		_check(bool(age_card.get("enabled", false)), "age card enables when required buildings complete")
	if age_gate_barracks != 0:
		controller.simulation.world.remove_entity(age_gate_barracks)
	player_one.completed_technology_ids.erase("tech.core.improved_tools")
	controller._refresh_runtime()

	var food := _find_resource(controller.simulation, "resource.food", workers[0].cell)
	if food != null:
		var food_before := int(controller.simulation.world.get_player(1).resources.get("resource.food", 0))
		controller._set_selection([workers[0].entity_id])
		controller._on_entity_tapped(food.entity_id, Vector2.ZERO)
		controller.simulation.step(500)
		_check(int(controller.simulation.world.get_player(1).resources.get("resource.food", 0)) > food_before, "tap resource starts gather loop")
		_check(_last_command_marker_kind(controller.battlefield) == "GATHER", "accepted gather command shows a target marker")

	var house_cell := controller.simulation._find_free_building_anchor(base.cell, "building.core.house", 8, 1)
	_check(house_cell != WarfireSimulationRunner.INVALID_CELL, "integration house placement found")
	if house_cell != WarfireSimulationRunner.INVALID_CELL:
		controller._set_selection([workers[min(1, workers.size() - 1)].entity_id])
		controller._handle_action("build", "building.core.house")
		controller._on_ground_tapped(house_cell)
		_check(controller.pending_build_valid, "valid build preview is shown")
		_check(controller.simulation._building_placement_error("building.core.house", house_cell, 1).is_empty(), "valid build cell has no placement error")
		controller._confirm_build()
		_check(_last_command_marker_kind(controller.battlefield) == "BUILD", "accepted build command shows a target marker")
		controller.simulation.step(240)
		_check(_find_building(controller.simulation, 1, "tag.population", "building.core.house") != null, "UI build flow completes house")

	controller._set_selection([base.entity_id])
	controller._handle_action("train", "unit.core.villager")
	controller.simulation.step(220)
	_check(_find_units(controller.simulation, 1, "tag.worker").size() >= 4, "UI train flow completes worker")
	controller._set_selection([base.entity_id])
	var workers_before_cancel := _find_units(controller.simulation, 1, "tag.worker").size()
	controller._handle_action("train", "unit.core.villager")
	controller.simulation.step(1)
	controller._refresh_runtime()
	_check(not base.production_queue.is_empty(), "UI train action fills production queue")
	var has_cancel_action := false
	for child in controller.action_bar.get_children():
		if child is Button and "取消生产" in child.text:
			has_cancel_action = true
	_check(has_cancel_action, "UI exposes production cancel action")
	controller._handle_action("cancel_production", null)
	controller.simulation.step(1)
	_check(base.production_queue.is_empty(), "UI cancel action clears production queue")
	_check(_find_units(controller.simulation, 1, "tag.worker").size() == workers_before_cancel, "UI cancel action does not spawn a unit")
	# Move the camera away first so "home" has a measurable target.
	controller.battlefield.camera_center += Vector2(260, 160)
	controller.battlefield._clamp_camera()
	var camera_before := controller.battlefield.get_camera_cell_center()
	controller._focus_home()
	var home_camera := controller.battlefield.get_camera_cell_center()
	var before_distance := camera_before.distance_to(Vector2(base.cell))
	var after_distance := home_camera.distance_to(Vector2(base.cell))
	_check(after_distance < before_distance - 0.1, "home button changes camera toward base")

	var enemy_base := _find_building(controller.simulation, 2, "tag.main_base")
	var raider_id := controller.simulation.spawn_unit(2, "unit.core.swordsman", base.cell + Vector2i(3, 0))
	controller.simulation.refresh_visibility()
	controller.simulation.submit_command(2, "ATTACK", {"unit_ids": [raider_id], "target_entity_id": base.entity_id})
	controller.simulation.step(20)
	controller._refresh_runtime()
	_check("遭到攻击" in controller.status_label.text, "under-attack alert is shown")
	_check(controller._damage_target_kind({"target_definition_id": "building.core.house"}) == WarfireEntityState.Kind.BUILDING, "damage event derives building target kind from content registry")
	_check(controller._damage_target_kind({"target_definition_id": "unit.core.swordsman"}) == WarfireEntityState.Kind.UNIT, "damage event derives unit target kind from content registry")
	var ranged_tower_id := controller.simulation.spawn_building(1, "building.core.tower", base.cell + Vector2i(-3, 0), true)
	var ranged_tower := controller.simulation.world.get_entity(ranged_tower_id) if ranged_tower_id != 0 else null
	_check(controller._attacker_is_ranged(ranged_tower), "tower attack profile is classified as ranged for projectile VFX")
	_check(not controller._attacker_is_ranged(controller.simulation.world.get_entity(raider_id)), "melee attacker stays on melee VFX")
	if ranged_tower_id != 0:
		controller.simulation.world.remove_entity(ranged_tower_id)
	_check(not controller.battlefield.attack_effects.is_empty(), "authoritative damage event emits battlefield attack feedback")
	var marker_attacker_id := controller.simulation.spawn_unit(1, "unit.core.swordsman", base.cell + Vector2i(3, 1))
	controller.simulation.refresh_visibility()
	controller._set_selection([marker_attacker_id])
	controller._issue_attack(raider_id)
	_check(_last_command_marker_kind(controller.battlefield) == "ATTACK", "accepted attack command shows a target marker")
	controller.simulation.step(10)
	controller._refresh_runtime()
	_check(controller.battlefield._unit_hit_until_usec.has(raider_id), "authoritative unit damage event triggers transient hit frame")
	controller.battlefield._process(1.0)
	controller.simulation.world.remove_entity(marker_attacker_id)
	_check(controller.battlefield.command_markers.is_empty(), "command target markers expire after their visual lifetime")

	if enemy_base != null:
		enemy_base.hp = 1
		var attacker_id := controller.simulation.spawn_unit(1, "unit.core.swordsman", enemy_base.cell + Vector2i(3, 0))
		controller.simulation.refresh_visibility()
		controller.simulation.submit_command(1, "ATTACK", {"unit_ids": [attacker_id], "target_entity_id": enemy_base.entity_id})
		controller.simulation.step(20)
		controller._refresh_runtime()
		_check(controller.match_overlay.visible, "victory overlay becomes visible")
		_check(controller.match_result_label.text == "胜利", "victory overlay shows result")
		_check("所有敌方主基地" in controller.match_summary_label.text, "victory overlay shows victory reason")
		_check(not controller.match_replay_button.disabled, "victory overlay enables local replay")
		_check(controller.match_exit_button != null and controller.match_exit_button.text == "退出游戏", "match result exposes an explicit exit action")
		controller.simulation.world.winner_team_id = 2
		controller._match_end_shown = false
		controller._show_match_end()
		_check(controller.match_result_label.text == "战败", "defeat overlay shows result")
		_check("我方主基地" in controller.match_summary_label.text, "defeat overlay shows defeat reason")
		controller.simulation.world.winner_team_id = -1
		controller.simulation.world.match_end_reason = "TIME_LIMIT"
		controller.simulation.world.record_event("TIME_LIMIT_EVALUATED", {
			"teams": {
				1: {"surviving_main_bases": 1, "base_hp_ratio_bp": 9000, "military_value": 300},
				2: {"surviving_main_bases": 1, "base_hp_ratio_bp": 9000, "military_value": 300},
			},
		})
		controller._match_end_shown = false
		controller._show_match_end()
		_check(controller.match_result_label.text == "平局", "draw overlay shows result")
		_check("双方指标相同" in controller.match_summary_label.text, "draw overlay shows draw reason")
		_check("主基地 1:1" in controller.match_summary_label.text and "军力 300:300" in controller.match_summary_label.text, "draw overlay shows time-limit metrics")
	_check(AudioManager.is_loop_playing("audio.ambient.battle"), "Battle starts the shared ambient loop")
	scene.queue_free()
	await process_frame
	await process_frame
	_check(not AudioManager.is_loop_playing("audio.ambient.battle"), "Battle _exit_tree stops the ambient loop even without lobby transition")
	_finish()


func _last_command_marker_kind(view: WarfireBattlefieldView) -> String:
	if view.command_markers.is_empty():
		return ""
	return String(view.command_markers[-1].get("kind", ""))


func _action_button_exists(controller, text_fragment: String) -> bool:
	for child in controller.action_bar.get_children():
		if child is Button and text_fragment in child.text:
			return true
	return false


func _action_button_enabled(controller, text_fragment: String) -> bool:
	for child in controller.action_bar.get_children():
		if child is Button and text_fragment in child.text:
			return not child.disabled
	return false


func _drawer_card(controller, title_fragment: String) -> Dictionary:
	var payload: Dictionary = controller._build_context_drawer_payload()
	for raw_item in payload.get("items", []):
		if raw_item is Dictionary and title_fragment in str((raw_item as Dictionary).get("title", "")):
			return raw_item as Dictionary
	return {}


func _find_units(sim: WarfireSimulationRunner, player_id: int, tag: String) -> Array[WarfireEntityState]:
	var result: Array[WarfireEntityState] = []
	for entity_id in sim.world.entity_ids_sorted(WarfireEntityState.Kind.UNIT):
		var entity := sim.world.get_entity(entity_id)
		if entity.owner_id == player_id and entity.has_tag(tag):
			result.append(entity)
	return result


func _find_building(sim: WarfireSimulationRunner, player_id: int, tag: String, definition_id: String = "") -> WarfireEntityState:
	for entity_id in sim.world.entity_ids_sorted(WarfireEntityState.Kind.BUILDING):
		var entity := sim.world.get_entity(entity_id)
		if entity.owner_id == player_id and entity.has_tag(tag) and (definition_id.is_empty() or entity.definition_id == definition_id):
			return entity
	return null


func _find_resource(sim: WarfireSimulationRunner, resource_id: String, near: Vector2i) -> WarfireEntityState:
	var result: WarfireEntityState = null
	var best_distance := 1 << 30
	for entity_id in sim.world.entity_ids_sorted(WarfireEntityState.Kind.RESOURCE):
		var entity := sim.world.get_entity(entity_id)
		if entity.definition_id != resource_id:
			continue
		var distance := absi(entity.cell.x - near.x) + absi(entity.cell.y - near.y)
		if distance < best_distance:
			best_distance = distance
			result = entity
	return result


func _check(condition: bool, message: String) -> void:
	checks += 1
	if not condition:
		failures.append(message)


func _finish() -> void:
	if failures.is_empty():
		print("BATTLE INTEGRATION TESTS PASSED: %d checks" % checks)
		quit(0)
	else:
		print("BATTLE INTEGRATION TESTS FAILED: %d/%d checks failed" % [failures.size(), checks])
		for failure in failures:
			print(" - ", failure)
		quit(1)
