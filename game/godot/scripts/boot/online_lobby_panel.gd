class_name WarfireOnlineLobbyPanel
extends Control

signal return_to_single_requested
signal battle_launch_requested

const MAP_CATALOG_REVISIONS := {
	"map.warfire_crossroads": 1,
	"map.warfire_grand_frontier": 1,
}
const POLL_INTERVAL_SECONDS := 1.0
const MIN_SLOTS_PER_TEAM := 1
const MAX_SLOTS_PER_TEAM := 4
const BASE_MARGIN_HORIZONTAL := 24
const BASE_MARGIN_VERTICAL := 16

const TITLE_TEXT := "联机大厅"
const RETURN_TO_SINGLE_TEXT := "返回单人"
const BACKEND_CONNECTING_TEXT := "正在连接联机服务…"
const BACKEND_NOT_CONFIGURED_TEXT := "未配置联机后端"
const REFRESH_ROOMS_TEXT := "刷新房间"
const OPEN_ROOMS_HEADING_TEXT := "开放房间"
const NO_ROOMS_TEXT := "暂无开放房间"
const CREATE_ROOM_HEADING_TEXT := "创建房间"
const CREATE_ROOM_TEXT := "创建房间"
const JOIN_ROOM_TEXT := "加入房间"
const GUEST_PREFIX := "游客："
const MAP_HEADING_TEXT := "选择地图"
const SLOTS_HEADING_TEXT := "每队席位"
const SLOTS_CAPACITY_TEMPLATE := "该地图最多支持 %dV%d"
const SLOTS_CAPACITY_UNAVAILABLE_TEXT := "该地图没有可用的双方出生点"
const MAP_REVISION_TEMPLATE := "%s · 修订 %d"
const NO_MAP_TEXT := "没有可用地图"
const ROOM_TITLE_TEMPLATE := "房间 %s"
const ROOM_CODE_PREFIX := "房间码："
const OWNER_PREFIX := "房主："
const STATUS_PREFIX := "状态："
const MAP_PREFIX := "地图："
const MODE_PREFIX := "模式："
const MEMBERS_PREFIX := "成员："
const TEAM_ONE_TEXT := "队伍一"
const TEAM_TWO_TEXT := "队伍二"
const TEAM_COUNT_TEMPLATE := "%s（%d/%d）"
const READY_TEXT := "准备"
const CANCEL_READY_TEXT := "取消准备"
const START_MATCH_TEXT := "开始对局"
const LEAVE_ROOM_TEXT := "离开房间"
const READY_LABEL := "已准备"
const NOT_READY_LABEL := "未准备"
const OWNER_TAG := "（房主）"
const YOU_TAG := "（你）"
const STATUS_OPEN_TEXT := "开放"
const STATUS_STARTING_TEXT := "启动中"
const STATUS_IN_MATCH_TEXT := "对局中"
const STATUS_CLOSED_TEXT := "已关闭"
const START_REQUIREMENT_READY_TEXT := "双方已平衡且全部准备，可以开始对局"
const START_REQUIREMENT_UNBALANCED_TEXT := "需要双方人数相同且至少各 1 人"
const START_REQUIREMENT_NOT_READY_TEXT := "还有成员未准备"
const START_REQUIREMENT_NOT_OPEN_TEXT := "当前房间状态不可开始对局"
const INFO_CONNECTING_TEXT := "正在恢复游客身份并同步房间…"
const INFO_LOADING_ROOMS_TEXT := "正在刷新房间列表…"
const INFO_CREATING_ROOM_TEXT := "正在创建房间…"
const INFO_JOINING_ROOM_TEXT := "正在加入房间…"
const INFO_LEAVING_ROOM_TEXT := "正在离开房间…"
const INFO_READY_TEXT := "正在更新准备状态…"
const INFO_STARTING_MATCH_TEXT := "正在启动对局…"
const INFO_FETCHING_TICKET_TEXT := "对局已开始，正在获取战场票据…"
const INFO_ENTERING_BATTLE_TEXT := "票据已就绪，正在进入战场…"
const INFO_ROOM_CLOSED_TEXT := "房间已关闭，已返回房间列表"
const INFO_ROOM_LEFT_TEXT := "已离开房间"
const ERROR_CONTENT_LOAD_TEXT := "内容加载失败，无法创建联机房间"
const ERROR_MAP_REQUIRED_TEXT := "请选择一张可用地图"
const ERROR_BACKEND_CONFIG_TEXT := "请配置联机后端后重试"
const ERROR_HANDOFF_INVALID_TEXT := "战场票据信息不完整，请返回房间重试"
const ERROR_HANDOFF_ROOM_TEXT := "房间信息与战场票据不一致，请返回房间重试"
const ERROR_HANDOFF_PROTOCOL_TEXT := "联机协议版本不匹配，请更新客户端"
const ERROR_HANDOFF_CATALOG_TEXT := "地图内容与当前版本不匹配，请刷新后重试"
const ERROR_SESSION_SAVE_TEXT := "无法保存联机战场会话，请检查存储空间后重试"
const ERROR_SCENE_LOAD_TEXT := "无法进入战场，请重试"
const ERROR_ROOM_LOST_TEXT := "你已不在该房间中，已返回房间列表"

var backend_client: WarfireBackendClient
var registry: WarfireContentRegistry
var current_view: String = "browser"
var current_room: Dictionary = {}
var selected_map_id: String = ""
var selected_slots_per_team: int = 1
var map_buttons: Dictionary = {}
var map_slot_capacities: Dictionary = {}
var slot_buttons: Dictionary = {}
var join_buttons: Dictionary = {}
var room_card_labels: Dictionary = {}
var poll_timer: Timer

var return_button: Button
var title_label: Label
var connection_label: Label
var guest_label: Label
var refresh_rooms_button: Button
var room_list_container: VBoxContainer
var browser_section: VBoxContainer
var room_section: VBoxContainer
var map_options_container: VBoxContainer
var slots_row: HBoxContainer
var slots_capacity_label: Label
var create_room_button: Button
var room_title_label: Label
var room_meta_label: Label
var start_requirement_label: Label
var members_container: VBoxContainer
var ready_button: Button
var start_button: Button
var leave_button: Button
var feedback_label: Label
var safe_area: MarginContainer

var _ui_built := false
var _content_load_error := ""
var _content_registry: WarfireContentRegistry
var _map_button_group: ButtonGroup
var _slot_button_group: ButtonGroup
var _busy_operation := ""
var _busy_token := 0
var _operation_serial := 0
var _request_generation := 0
var _poll_in_flight := false
var _app_in_background := false
var _launching_battle := false
var _last_poll_error := ""
var _room_entries: Array[Dictionary] = []


func _exit_tree() -> void:
	_stop_poll_timer()
	_poll_in_flight = false
	_invalidate_requests()
	if backend_client != null and is_instance_valid(backend_client):
		backend_client.cancel_pending_request()


func build(theme_resource: Theme, content_registry: WarfireContentRegistry, load_error: String = "") -> void:
	if _ui_built:
		return
	_ui_built = true
	theme = theme_resource
	_content_registry = content_registry
	_content_load_error = load_error
	set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	mouse_filter = Control.MOUSE_FILTER_STOP

	var background := ColorRect.new()
	background.color = Color(0.035, 0.038, 0.031, 0.985)
	background.mouse_filter = Control.MOUSE_FILTER_STOP
	background.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	add_child(background)

	var top_accent := ColorRect.new()
	top_accent.color = Color(0.62, 0.44, 0.19, 0.9)
	top_accent.mouse_filter = Control.MOUSE_FILTER_IGNORE
	top_accent.set_anchors_and_offsets_preset(Control.PRESET_TOP_WIDE)
	top_accent.custom_minimum_size = Vector2(0, 4)
	add_child(top_accent)

	safe_area = MarginContainer.new()
	safe_area.mouse_filter = Control.MOUSE_FILTER_IGNORE
	safe_area.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	safe_area.add_theme_constant_override("margin_left", BASE_MARGIN_HORIZONTAL)
	safe_area.add_theme_constant_override("margin_top", BASE_MARGIN_VERTICAL)
	safe_area.add_theme_constant_override("margin_right", BASE_MARGIN_HORIZONTAL)
	safe_area.add_theme_constant_override("margin_bottom", BASE_MARGIN_VERTICAL)
	add_child(safe_area)

	var root_box := VBoxContainer.new()
	root_box.add_theme_constant_override("separation", 10)
	safe_area.add_child(root_box)
	_build_header(root_box)
	_build_content(root_box)
	feedback_label = Label.new()
	feedback_label.custom_minimum_size = Vector2(0, 24)
	feedback_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	feedback_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	feedback_label.add_theme_font_size_override("font_size", 16)
	feedback_label.add_theme_color_override("font_color", Color(0.95, 0.64, 0.47))
	root_box.add_child(feedback_label)

	poll_timer = Timer.new()
	poll_timer.name = "RoomPollTimer"
	poll_timer.one_shot = false
	poll_timer.wait_time = POLL_INTERVAL_SECONDS
	poll_timer.timeout.connect(_on_poll_timer_timeout)
	add_child(poll_timer)
	visibility_changed.connect(_on_visibility_changed)

	_build_create_options()
	_set_feedback("", false)
	_show_browser_view()
	_refresh_controls()


func bind_backend_client(client: WarfireBackendClient) -> void:
	backend_client = client
	_refresh_connection_label()
	_refresh_controls()


func open_overlay() -> void:
	if not _ui_built:
		return
	visible = true
	_app_in_background = false
	_last_poll_error = ""
	_stop_poll_timer()
	_refresh_connection_label()
	if not _content_load_error.is_empty():
		_set_controls_available(false)
		_set_feedback(ERROR_CONTENT_LOAD_TEXT, true)
		return
	if backend_client == null or not backend_client.is_configured():
		_set_controls_available(false)
		_set_feedback(BACKEND_NOT_CONFIGURED_TEXT, true)
		return
	await _initialize_online_session()


func close_overlay() -> void:
	_stop_poll_timer()
	_poll_in_flight = false
	_invalidate_requests()
	_last_poll_error = ""
	if _ui_built and feedback_label != null:
		_set_feedback("", false)
	visible = false


func request_return_to_single() -> void:
	return_to_single_requested.emit()


func notify_launch_failed(message: String = ERROR_SCENE_LOAD_TEXT) -> void:
	_launching_battle = false
	_invalidate_requests()
	_set_feedback(message if not message.is_empty() else ERROR_SCENE_LOAD_TEXT, true)
	_refresh_controls()
	if visible and current_view == "room" and not current_room.is_empty():
		_start_poll_timer()


func apply_safe_area(insets: Dictionary) -> void:
	if safe_area == null:
		return
	safe_area.add_theme_constant_override("margin_left", BASE_MARGIN_HORIZONTAL + int(round(float(insets.get("left", 0.0)))))
	safe_area.add_theme_constant_override("margin_top", BASE_MARGIN_VERTICAL + int(round(float(insets.get("top", 0.0)))))
	safe_area.add_theme_constant_override("margin_right", BASE_MARGIN_HORIZONTAL + int(round(float(insets.get("right", 0.0)))))
	safe_area.add_theme_constant_override("margin_bottom", BASE_MARGIN_VERTICAL + int(round(float(insets.get("bottom", 0.0)))))


func _build_header(parent: VBoxContainer) -> void:
	var header_panel := PanelContainer.new()
	header_panel.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_style_panel(header_panel, Color(0.085, 0.078, 0.063, 0.96), Color(0.55, 0.42, 0.21, 0.85), 1, 14)
	parent.add_child(header_panel)
	var margin := MarginContainer.new()
	margin.add_theme_constant_override("margin_left", 16)
	margin.add_theme_constant_override("margin_top", 10)
	margin.add_theme_constant_override("margin_right", 16)
	margin.add_theme_constant_override("margin_bottom", 10)
	header_panel.add_child(margin)
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 14)
	margin.add_child(row)
	return_button = Button.new()
	return_button.text = RETURN_TO_SINGLE_TEXT
	return_button.focus_mode = Control.FOCUS_NONE
	return_button.custom_minimum_size = Vector2(122, 44)
	_style_button(return_button, false, false)
	return_button.pressed.connect(request_return_to_single)
	row.add_child(return_button)
	title_label = Label.new()
	title_label.text = TITLE_TEXT
	title_label.add_theme_font_size_override("font_size", 28)
	title_label.add_theme_color_override("font_color", Color(0.96, 0.87, 0.68))
	title_label.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	row.add_child(title_label)
	connection_label = Label.new()
	connection_label.text = BACKEND_CONNECTING_TEXT
	connection_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	connection_label.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
	connection_label.clip_text = true
	connection_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	connection_label.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	connection_label.add_theme_font_size_override("font_size", 15)
	connection_label.add_theme_color_override("font_color", Color(0.72, 0.74, 0.64))
	row.add_child(connection_label)


func _build_content(parent: VBoxContainer) -> void:
	var content_row := HBoxContainer.new()
	content_row.size_flags_vertical = Control.SIZE_EXPAND_FILL
	content_row.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	content_row.add_theme_constant_override("separation", 14)
	parent.add_child(content_row)

	var left_panel := PanelContainer.new()
	left_panel.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	left_panel.size_flags_stretch_ratio = 0.9
	left_panel.size_flags_vertical = Control.SIZE_EXPAND_FILL
	_style_panel(left_panel, Color(0.070, 0.074, 0.059, 0.98), Color(0.34, 0.30, 0.22, 0.9), 1, 14)
	content_row.add_child(left_panel)
	var left_margin := _make_margin(16, 14, 16, 14)
	left_panel.add_child(left_margin)
	var left_box := VBoxContainer.new()
	left_box.add_theme_constant_override("separation", 10)
	left_margin.add_child(left_box)
	var list_header := HBoxContainer.new()
	list_header.add_theme_constant_override("separation", 10)
	left_box.add_child(list_header)
	var list_heading := Label.new()
	list_heading.text = OPEN_ROOMS_HEADING_TEXT
	list_heading.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	list_heading.add_theme_font_size_override("font_size", 21)
	list_heading.add_theme_color_override("font_color", Color(0.95, 0.89, 0.77))
	list_header.add_child(list_heading)
	refresh_rooms_button = Button.new()
	refresh_rooms_button.text = REFRESH_ROOMS_TEXT
	refresh_rooms_button.focus_mode = Control.FOCUS_NONE
	refresh_rooms_button.custom_minimum_size = Vector2(112, 40)
	_style_button(refresh_rooms_button, false, true)
	refresh_rooms_button.pressed.connect(_on_refresh_rooms_pressed)
	list_header.add_child(refresh_rooms_button)
	var room_scroll := ScrollContainer.new()
	room_scroll.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	room_scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	room_scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	left_box.add_child(room_scroll)
	room_list_container = VBoxContainer.new()
	room_list_container.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	room_list_container.add_theme_constant_override("separation", 8)
	room_scroll.add_child(room_list_container)

	var right_panel := PanelContainer.new()
	right_panel.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	right_panel.size_flags_stretch_ratio = 1.1
	right_panel.size_flags_vertical = Control.SIZE_EXPAND_FILL
	_style_panel(right_panel, Color(0.070, 0.074, 0.059, 0.98), Color(0.34, 0.30, 0.22, 0.9), 1, 14)
	content_row.add_child(right_panel)
	var right_margin := _make_margin(16, 14, 16, 14)
	right_panel.add_child(right_margin)
	var right_scroll := ScrollContainer.new()
	right_scroll.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	right_scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	right_scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	right_margin.add_child(right_scroll)
	var right_stack := VBoxContainer.new()
	right_stack.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	right_stack.add_theme_constant_override("separation", 8)
	right_scroll.add_child(right_stack)

	browser_section = VBoxContainer.new()
	browser_section.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	browser_section.add_theme_constant_override("separation", 8)
	right_stack.add_child(browser_section)
	var create_heading := Label.new()
	create_heading.text = CREATE_ROOM_HEADING_TEXT
	create_heading.add_theme_font_size_override("font_size", 21)
	create_heading.add_theme_color_override("font_color", Color(0.95, 0.89, 0.77))
	browser_section.add_child(create_heading)
	guest_label = Label.new()
	guest_label.text = GUEST_PREFIX
	guest_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	guest_label.add_theme_font_size_override("font_size", 15)
	guest_label.add_theme_color_override("font_color", Color(0.74, 0.77, 0.66))
	browser_section.add_child(guest_label)
	var map_heading := Label.new()
	map_heading.text = MAP_HEADING_TEXT
	map_heading.add_theme_font_size_override("font_size", 16)
	map_heading.add_theme_color_override("font_color", Color(0.86, 0.80, 0.67))
	browser_section.add_child(map_heading)
	map_options_container = VBoxContainer.new()
	map_options_container.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	map_options_container.add_theme_constant_override("separation", 6)
	browser_section.add_child(map_options_container)
	var slots_heading := Label.new()
	slots_heading.text = SLOTS_HEADING_TEXT
	slots_heading.add_theme_font_size_override("font_size", 16)
	slots_heading.add_theme_color_override("font_color", Color(0.86, 0.80, 0.67))
	browser_section.add_child(slots_heading)
	slots_row = HBoxContainer.new()
	slots_row.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	slots_row.add_theme_constant_override("separation", 6)
	browser_section.add_child(slots_row)
	slots_capacity_label = Label.new()
	slots_capacity_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	slots_capacity_label.add_theme_font_size_override("font_size", 14)
	slots_capacity_label.add_theme_color_override("font_color", Color(0.82, 0.74, 0.54))
	browser_section.add_child(slots_capacity_label)
	create_room_button = Button.new()
	create_room_button.text = CREATE_ROOM_TEXT
	create_room_button.focus_mode = Control.FOCUS_NONE
	create_room_button.custom_minimum_size = Vector2(0, 48)
	create_room_button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_style_button(create_room_button, true, false)
	create_room_button.pressed.connect(_on_create_room_pressed)
	browser_section.add_child(create_room_button)

	room_section = VBoxContainer.new()
	room_section.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	room_section.add_theme_constant_override("separation", 8)
	room_section.visible = false
	right_stack.add_child(room_section)
	room_title_label = Label.new()
	room_title_label.add_theme_font_size_override("font_size", 24)
	room_title_label.add_theme_color_override("font_color", Color(0.96, 0.87, 0.68))
	room_section.add_child(room_title_label)
	room_meta_label = Label.new()
	room_meta_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	room_meta_label.add_theme_font_size_override("font_size", 15)
	room_meta_label.add_theme_color_override("font_color", Color(0.79, 0.80, 0.71))
	room_section.add_child(room_meta_label)
	start_requirement_label = Label.new()
	start_requirement_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	start_requirement_label.add_theme_font_size_override("font_size", 15)
	start_requirement_label.add_theme_color_override("font_color", Color(0.94, 0.75, 0.44))
	room_section.add_child(start_requirement_label)
	members_container = VBoxContainer.new()
	members_container.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	members_container.add_theme_constant_override("separation", 7)
	room_section.add_child(members_container)
	var action_row := HBoxContainer.new()
	action_row.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	action_row.add_theme_constant_override("separation", 8)
	room_section.add_child(action_row)
	ready_button = Button.new()
	ready_button.text = READY_TEXT
	ready_button.focus_mode = Control.FOCUS_NONE
	ready_button.custom_minimum_size = Vector2(0, 48)
	ready_button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_style_button(ready_button, true, false)
	ready_button.pressed.connect(_on_ready_pressed)
	action_row.add_child(ready_button)
	start_button = Button.new()
	start_button.text = START_MATCH_TEXT
	start_button.focus_mode = Control.FOCUS_NONE
	start_button.custom_minimum_size = Vector2(0, 48)
	start_button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_style_button(start_button, true, false)
	start_button.pressed.connect(_on_start_pressed)
	action_row.add_child(start_button)
	leave_button = Button.new()
	leave_button.text = LEAVE_ROOM_TEXT
	leave_button.focus_mode = Control.FOCUS_NONE
	leave_button.custom_minimum_size = Vector2(0, 48)
	leave_button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_style_button(leave_button, false, false)
	leave_button.pressed.connect(_on_leave_pressed)
	action_row.add_child(leave_button)


func _build_create_options() -> void:
	_map_button_group = ButtonGroup.new()
	for child in map_options_container.get_children():
		map_options_container.remove_child(child)
		child.queue_free()
	map_buttons.clear()
	map_slot_capacities.clear()
	selected_map_id = ""
	if _content_registry != null:
		var map_ids: Array = _content_registry.maps.keys()
		map_ids.sort()
		for map_id_value in map_ids:
			var map_id := str(map_id_value)
			var revision := int(MAP_CATALOG_REVISIONS.get(map_id, 0))
			if revision < 1:
				continue
			var definition: Dictionary = _content_registry.get_map(map_id)
			map_slot_capacities[map_id] = map_slot_capacity_from_definition(definition)
			var name_key := str(definition.get("name_key", ""))
			var display_name := _content_registry.get_localization(name_key, map_id)
			var button := Button.new()
			button.name = "MapButton_%s" % map_id.replace(".", "_")
			button.text = MAP_REVISION_TEMPLATE % [display_name, revision]
			button.toggle_mode = true
			button.button_group = _map_button_group
			button.focus_mode = Control.FOCUS_NONE
			button.alignment = HORIZONTAL_ALIGNMENT_LEFT
			button.custom_minimum_size = Vector2(0, 42)
			button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
			button.add_theme_font_size_override("font_size", 16)
			_style_toggle(button)
			button.pressed.connect(_select_map.bind(map_id))
			map_options_container.add_child(button)
			map_buttons[map_id] = button
			if selected_map_id.is_empty():
				selected_map_id = map_id
	if map_buttons.is_empty():
		var empty_label := Label.new()
		empty_label.text = NO_MAP_TEXT
		empty_label.add_theme_color_override("font_color", Color(0.95, 0.64, 0.47))
		map_options_container.add_child(empty_label)

	_slot_button_group = ButtonGroup.new()
	for child in slots_row.get_children():
		slots_row.remove_child(child)
		child.queue_free()
	slot_buttons.clear()
	for slots in range(MIN_SLOTS_PER_TEAM, MAX_SLOTS_PER_TEAM + 1):
		var label := "%dV%d" % [slots, slots]
		var button := Button.new()
		button.name = "Slots%dButton" % slots
		button.text = label
		button.toggle_mode = true
		button.button_group = _slot_button_group
		button.focus_mode = Control.FOCUS_NONE
		button.custom_minimum_size = Vector2(0, 42)
		button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		button.add_theme_font_size_override("font_size", 16)
		_style_toggle(button)
		button.pressed.connect(_select_slots.bind(slots))
		slots_row.add_child(button)
		slot_buttons[slots] = button
	_refresh_create_selection()


func _refresh_create_selection() -> void:
	var capacity := _selected_map_capacity()
	if capacity < MIN_SLOTS_PER_TEAM:
		selected_slots_per_team = MIN_SLOTS_PER_TEAM
	elif selected_slots_per_team > capacity:
		selected_slots_per_team = capacity
	var capacity_text := _slots_capacity_text()
	for map_id in map_buttons:
		var button: Button = map_buttons[map_id]
		button.set_pressed_no_signal(str(map_id) == selected_map_id)
	for slots in slot_buttons:
		var slot_value := int(slots)
		var button: Button = slot_buttons[slots]
		var supported := slot_value <= capacity
		button.set_pressed_no_signal(supported and slot_value == selected_slots_per_team)
		button.tooltip_text = "" if supported else capacity_text
	if slots_capacity_label != null:
		slots_capacity_label.text = capacity_text


func _select_map(map_id: String) -> void:
	if _busy_operation != "":
		_refresh_create_selection()
		return
	if not map_buttons.has(map_id):
		return
	selected_map_id = map_id
	_refresh_create_selection()
	_refresh_controls()


func _select_slots(slots: int) -> void:
	if _busy_operation != "":
		_refresh_create_selection()
		return
	if slots < MIN_SLOTS_PER_TEAM or slots > MAX_SLOTS_PER_TEAM or slots > _selected_map_capacity():
		_refresh_create_selection()
		return
	selected_slots_per_team = slots
	_refresh_create_selection()


static func map_slot_capacity_from_definition(definition: Dictionary) -> int:
	var slots_by_team: Dictionary = {}
	for spawn_value in definition.get("player_spawns", []):
		if not spawn_value is Dictionary:
			continue
		var spawn: Dictionary = spawn_value
		var team_id := str(spawn.get("team_id", "")).strip_edges()
		var team_slot := int(spawn.get("team_slot", 0))
		if team_id.is_empty() or team_slot < MIN_SLOTS_PER_TEAM or team_slot > MAX_SLOTS_PER_TEAM:
			continue
		if not slots_by_team.has(team_id):
			slots_by_team[team_id] = {}
		(slots_by_team[team_id] as Dictionary)[team_slot] = true
	if slots_by_team.size() < 2:
		return 0
	var capacity := MAX_SLOTS_PER_TEAM
	for team_id in slots_by_team:
		var team_slots: Dictionary = slots_by_team[team_id]
		var contiguous := 0
		for slot in range(MIN_SLOTS_PER_TEAM, MAX_SLOTS_PER_TEAM + 1):
			if not team_slots.has(slot):
				break
			contiguous = slot
		capacity = mini(capacity, contiguous)
	return capacity


func _selected_map_capacity() -> int:
	return int(map_slot_capacities.get(selected_map_id, 0))


func _slots_capacity_text() -> String:
	var capacity := _selected_map_capacity()
	if capacity < MIN_SLOTS_PER_TEAM:
		return SLOTS_CAPACITY_UNAVAILABLE_TEXT
	return SLOTS_CAPACITY_TEMPLATE % [capacity, capacity]


func _initialize_online_session() -> void:
	var token := _begin_busy("connect", INFO_CONNECTING_TEXT)
	if token == 0:
		return
	var generation := _request_generation
	var ensured: Dictionary = await backend_client.ensure_session()
	if _request_is_stale(generation, token):
		return
	if not bool(ensured.get("ok", false)):
		_finish_busy(token)
		_set_feedback(_result_message(ensured), true)
		return
	_refresh_connection_label()
	_refresh_controls()
	var restored_room := false
	if not current_room.is_empty():
		var room_id := str(current_room.get("id", ""))
		if not room_id.is_empty():
			_set_feedback(INFO_LOADING_ROOMS_TEXT, false)
			var room_result: Dictionary = await backend_client.get_room(room_id)
			if _request_is_stale(generation, token):
				return
			if bool(room_result.get("ok", false)):
				_finish_busy(token)
				_apply_room(room_result.get("data", {}))
				return
			current_room = {}
			restored_room = false
	_set_feedback(INFO_LOADING_ROOMS_TEXT, false)
	var rooms_result: Dictionary = await backend_client.list_rooms()
	if _request_is_stale(generation, token):
		return
	_finish_busy(token)
	if not bool(rooms_result.get("ok", false)):
		_set_feedback(_result_message(rooms_result), true)
		return
	_apply_room_list(rooms_result.get("data", []))
	_show_browser_view()
	_set_feedback("", false)
	if restored_room:
		_start_poll_timer()


func _on_refresh_rooms_pressed() -> void:
	if not await _wait_for_poll_idle():
		return
	if _begin_busy("refresh", INFO_LOADING_ROOMS_TEXT) == 0:
		return
	var token := _busy_token
	var generation := _request_generation
	var result: Dictionary = await backend_client.list_rooms()
	if _request_is_stale(generation, token):
		return
	_finish_busy(token)
	if not bool(result.get("ok", false)):
		_set_feedback(_result_message(result), true)
		return
	_apply_room_list(result.get("data", []))
	_set_feedback("", false)


func _on_create_room_pressed() -> void:
	if not await _wait_for_poll_idle():
		return
	if selected_map_id.is_empty() or not map_buttons.has(selected_map_id):
		_set_feedback(ERROR_MAP_REQUIRED_TEXT, true)
		return
	var revision := int(MAP_CATALOG_REVISIONS.get(selected_map_id, 0))
	if revision < 1:
		_set_feedback(ERROR_MAP_REQUIRED_TEXT, true)
		return
	var capacity := _selected_map_capacity()
	if capacity < MIN_SLOTS_PER_TEAM or selected_slots_per_team > capacity:
		_set_feedback(_slots_capacity_text(), true)
		_refresh_create_selection()
		_refresh_controls()
		return
	if _begin_busy("create", INFO_CREATING_ROOM_TEXT) == 0:
		return
	var token := _busy_token
	var generation := _request_generation
	var result: Dictionary = await backend_client.create_room(selected_map_id, revision, selected_slots_per_team)
	if _request_is_stale(generation, token):
		return
	_finish_busy(token)
	if not bool(result.get("ok", false)):
		_set_feedback(_result_message(result), true)
		return
	_set_feedback("", false)
	_apply_room(result.get("data", {}))


func _on_join_room_pressed(room_id: String) -> void:
	if not await _wait_for_poll_idle():
		return
	if _begin_busy("join", INFO_JOINING_ROOM_TEXT) == 0:
		return
	var token := _busy_token
	var generation := _request_generation
	var result: Dictionary = await backend_client.join_room(room_id)
	if _request_is_stale(generation, token):
		return
	_finish_busy(token)
	if not bool(result.get("ok", false)):
		_set_feedback(_result_message(result), true)
		return
	_set_feedback("", false)
	_apply_room(result.get("data", {}))


func _on_ready_pressed() -> void:
	if not await _wait_for_poll_idle():
		return
	var room_id := str(current_room.get("id", ""))
	if room_id.is_empty() or backend_client == null:
		return
	var member := _find_local_member()
	if member.is_empty():
		_set_feedback(ERROR_ROOM_LOST_TEXT, true)
		_return_to_room_list_after_loss()
		return
	var next_ready := not bool(member.get("ready", false))
	if _begin_busy("ready", INFO_READY_TEXT) == 0:
		return
	var token := _busy_token
	var generation := _request_generation
	var result: Dictionary = await backend_client.set_room_ready(room_id, next_ready)
	if _request_is_stale(generation, token):
		return
	_finish_busy(token)
	if not bool(result.get("ok", false)):
		_set_feedback(_result_message(result), true)
		if _is_room_membership_lost(result):
			_return_to_room_list_after_loss()
		return
	_set_feedback("", false)
	_apply_room(result.get("data", {}))


func _on_start_pressed() -> void:
	if not await _wait_for_poll_idle():
		return
	var room_id := str(current_room.get("id", ""))
	if room_id.is_empty() or backend_client == null or not _is_local_owner():
		return
	var block_reason := _start_block_reason()
	if not block_reason.is_empty():
		_set_feedback(block_reason, true)
		return
	if _begin_busy("start", INFO_STARTING_MATCH_TEXT) == 0:
		return
	_stop_poll_timer()
	var token := _busy_token
	var generation := _request_generation
	var result: Dictionary = await backend_client.start_room(room_id)
	if _request_is_stale(generation, token):
		return
	_finish_busy(token)
	if not bool(result.get("ok", false)):
		_set_feedback(_result_message(result), true)
		_start_poll_timer()
		return
	var ticket: Dictionary = result.get("data", {})
	_launch_from_ticket(ticket, current_room, true)


func _on_leave_pressed() -> void:
	if not await _wait_for_poll_idle():
		return
	var room_id := str(current_room.get("id", ""))
	if room_id.is_empty() or backend_client == null:
		_return_to_room_list()
		return
	_stop_poll_timer()
	if _begin_busy("leave", INFO_LEAVING_ROOM_TEXT) == 0:
		_start_poll_timer()
		return
	var token := _busy_token
	var generation := _request_generation
	var result: Dictionary = await backend_client.leave_room(room_id)
	if _request_is_stale(generation, token):
		return
	_finish_busy(token)
	if not bool(result.get("ok", false)):
		var error_code := str(result.get("error", ""))
		if error_code in ["ROOM_NOT_OPEN", "ROOM_NOT_FOUND", "ROOM_MEMBER_NOT_FOUND"]:
			_return_to_room_list()
			_set_feedback(INFO_ROOM_LEFT_TEXT, false)
			return
		_set_feedback(_result_message(result), true)
		_start_poll_timer()
		return
	_return_to_room_list()
	_set_feedback(INFO_ROOM_LEFT_TEXT, false)


func _apply_room_list(rooms: Array) -> void:
	for child in room_list_container.get_children():
		room_list_container.remove_child(child)
		child.queue_free()
	join_buttons.clear()
	room_card_labels.clear()
	_room_entries.clear()
	var open_rooms: Array[Dictionary] = []
	for entry in rooms:
		if entry is Dictionary:
			var room: Dictionary = entry
			if str(room.get("status", "")) == "OPEN":
				open_rooms.append(room.duplicate(true))
	if open_rooms.is_empty():
		var empty_label := Label.new()
		empty_label.text = NO_ROOMS_TEXT
		empty_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		empty_label.add_theme_font_size_override("font_size", 17)
		empty_label.add_theme_color_override("font_color", Color(0.62, 0.62, 0.55))
		room_list_container.add_child(empty_label)
		_refresh_controls()
		return
	for room in open_rooms:
		_room_entries.append(room)
		var room_id := str(room.get("id", ""))
		var row_panel := PanelContainer.new()
		row_panel.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		_style_panel(row_panel, Color(0.105, 0.105, 0.084, 0.96), Color(0.30, 0.27, 0.21, 0.9), 1, 10)
		room_list_container.add_child(row_panel)
		var margin := _make_margin(12, 10, 12, 10)
		row_panel.add_child(margin)
		var row := HBoxContainer.new()
		row.add_theme_constant_override("separation", 10)
		margin.add_child(row)
		var info_box := VBoxContainer.new()
		info_box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		info_box.add_theme_constant_override("separation", 2)
		row.add_child(info_box)
		var member_count := int(room.get("memberCount", 0))
		var max_players := int(room.get("maxPlayers", 0))
		var room_status := str(room.get("status", "OPEN"))
		var primary := Label.new()
		primary.text = "%s%s · %s · %s" % [
			ROOM_CODE_PREFIX,
			str(room.get("roomCode", "")),
			_mode_text(int(room.get("slotsPerTeam", 1))),
			_status_text(room_status),
		]
		primary.add_theme_font_size_override("font_size", 16)
		primary.add_theme_color_override("font_color", Color(0.94, 0.87, 0.72))
		primary.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
		primary.clip_text = true
		info_box.add_child(primary)
		var secondary := Label.new()
		secondary.text = "%s%s · %s · %d/%d" % [
			OWNER_PREFIX,
			_owner_display(str(room.get("ownerPlayerId", ""))),
			_map_display_name(str(room.get("mapId", ""))),
			member_count,
			max_players,
		]
		secondary.add_theme_font_size_override("font_size", 14)
		secondary.add_theme_color_override("font_color", Color(0.67, 0.69, 0.60))
		secondary.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
		secondary.clip_text = true
		info_box.add_child(secondary)
		room_card_labels[room_id] = {"primary": primary, "secondary": secondary}
		var join_button := Button.new()
		join_button.text = JOIN_ROOM_TEXT
		join_button.focus_mode = Control.FOCUS_NONE
		join_button.custom_minimum_size = Vector2(94, 42)
		_style_button(join_button, true, true)
		join_button.pressed.connect(_on_join_room_pressed.bind(room_id))
		row.add_child(join_button)
		join_buttons[room_id] = join_button
	_refresh_controls()


func _apply_room(room: Dictionary) -> void:
	if room.is_empty():
		return
	current_room = room.duplicate(true)
	current_view = "room"
	_show_room_view()
	_refresh_room_view()
	_refresh_controls()
	var status := str(current_room.get("status", ""))
	if status == "CLOSED":
		_stop_poll_timer()
		_return_to_room_list()
		_set_feedback(INFO_ROOM_CLOSED_TEXT, false)
		return
	if status == "IN_MATCH":
		_stop_poll_timer()
		if not _launching_battle and _busy_operation == "":
			_begin_member_handoff(current_room)
		return
	_start_poll_timer()


func _begin_member_handoff(room: Dictionary) -> void:
	var room_id := str(room.get("id", ""))
	if room_id.is_empty() or backend_client == null or _launching_battle:
		return
	if _begin_busy("join_ticket", INFO_FETCHING_TICKET_TEXT) == 0:
		return
	_stop_poll_timer()
	var token := _busy_token
	var generation := _request_generation
	var result: Dictionary = await backend_client.get_join_ticket(room_id)
	if _request_is_stale(generation, token):
		return
	_finish_busy(token)
	if not bool(result.get("ok", false)):
		_set_feedback(_result_message(result), true)
		_launching_battle = false
		_refresh_controls()
		_start_poll_timer()
		return
	_launch_from_ticket(result.get("data", {}), current_room, false)


func _launch_from_ticket(ticket: Dictionary, room: Dictionary, owner_start_response: bool) -> void:
	var validated := _validate_handoff(ticket, room, owner_start_response)
	if not bool(validated.get("ok", false)):
		_launching_battle = false
		_set_feedback(str(validated.get("message", ERROR_HANDOFF_INVALID_TEXT)), true)
		_refresh_controls()
		_start_poll_timer()
		return
	var saved := WarfireBattleSessionConfig.save_user_session(validated.get("session", {}))
	if not bool(saved.get("ok", false)):
		_launching_battle = false
		_set_feedback(ERROR_SESSION_SAVE_TEXT, true)
		_refresh_controls()
		_start_poll_timer()
		return
	_launching_battle = true
	_stop_poll_timer()
	_set_feedback(INFO_ENTERING_BATTLE_TEXT, false)
	_refresh_controls()
	print("WARFIRE_ONLINE_ROOM_HANDOFF room=%s source=%s" % [
		str(room.get("roomCode", "")),
		"owner_start" if owner_start_response else "join_ticket",
	])
	battle_launch_requested.emit()


func _validate_handoff(ticket: Dictionary, room: Dictionary, owner_start_response: bool) -> Dictionary:
	if ticket.is_empty() or room.is_empty():
		return {"ok": false, "message": ERROR_HANDOFF_INVALID_TEXT}
	var room_id := str(ticket.get("roomId", ""))
	var room_code_room_id := str(room.get("id", ""))
	var match_id := str(ticket.get("matchId", ""))
	var server_host := str(ticket.get("serverHost", "")).strip_edges()
	var server_port := int(ticket.get("serverPort", 0))
	var protocol_version := int(ticket.get("protocolVersion", 0))
	var catalog_hash := str(ticket.get("contentCatalogHash", ""))
	var ticket_value := str(ticket.get("joinTicket", ""))
	var map_id := str(ticket.get("mapId", ""))
	if not owner_start_response:
		map_id = str(room.get("mapId", map_id))
	if room_id.is_empty() or match_id.is_empty() or server_host.is_empty() or ticket_value.is_empty() or map_id.is_empty():
		return {"ok": false, "message": ERROR_HANDOFF_INVALID_TEXT}
	if server_port < 1 or server_port > 65535:
		return {"ok": false, "message": ERROR_HANDOFF_INVALID_TEXT}
	if room_id != room_code_room_id or map_id != str(room.get("mapId", "")):
		return {"ok": false, "message": ERROR_HANDOFF_ROOM_TEXT}
	if ticket.has("mapRevision") and int(ticket.get("mapRevision", 0)) != int(room.get("mapRevision", 0)):
		return {"ok": false, "message": ERROR_HANDOFF_ROOM_TEXT}
	if protocol_version != WarfireGameProtocol.PROTOCOL_VERSION:
		return {"ok": false, "message": ERROR_HANDOFF_PROTOCOL_TEXT}
	if _content_registry == null or catalog_hash != _content_registry.catalog_hash:
		return {"ok": false, "message": ERROR_HANDOFF_CATALOG_TEXT}
	return {
		"ok": true,
		"session": {
			"match_id": match_id,
			"map_id": map_id,
			"server_host": server_host,
			"server_port": server_port,
			"join_ticket": ticket_value,
			"room_id": room_id,
			"protocol_version": protocol_version,
			"content_catalog_hash": catalog_hash,
		},
	}


func _on_poll_timer_timeout() -> void:
	if not visible or _app_in_background or _poll_in_flight or _busy_operation != "" or _launching_battle:
		return
	if current_view != "room" or current_room.is_empty():
		_stop_poll_timer()
		return
	_poll_in_flight = true
	var generation := _request_generation
	var room_id := str(current_room.get("id", ""))
	var result: Dictionary = await backend_client.get_room(room_id)
	if generation != _request_generation or not visible or not _poll_in_flight:
		_poll_in_flight = false
		return
	_poll_in_flight = false
	if not bool(result.get("ok", false)):
		var error_code := str(result.get("error", ""))
		if error_code in ["ROOM_NOT_FOUND", "ROOM_MEMBER_NOT_FOUND"]:
			_return_to_room_list()
			_set_feedback(ERROR_ROOM_LOST_TEXT, true)
			return
		if error_code != _last_poll_error:
			_last_poll_error = error_code
			_set_feedback(_result_message(result), true)
		return
	_last_poll_error = ""
	_apply_room(result.get("data", {}))


func _refresh_room_view() -> void:
	if current_room.is_empty():
		return
	var status := str(current_room.get("status", "OPEN"))
	var slots := int(current_room.get("slotsPerTeam", 1))
	room_title_label.text = ROOM_TITLE_TEMPLATE % str(current_room.get("roomCode", ""))
	room_meta_label.text = "%s%s · %s · %s%s\n%s%s" % [
		MAP_PREFIX,
		_map_display_name(str(current_room.get("mapId", ""))),
		_mode_text(slots),
		STATUS_PREFIX,
		_status_text(status),
		OWNER_PREFIX,
		_owner_display(str(current_room.get("ownerPlayerId", ""))),
	]
	var block_reason := _start_block_reason()
	if not _is_local_owner():
		start_requirement_label.text = "%s%d/%d" % [MEMBERS_PREFIX, _room_member_count(), int(current_room.get("maxPlayers", slots * 2))]
	elif block_reason.is_empty():
		start_requirement_label.text = START_REQUIREMENT_READY_TEXT
	else:
		start_requirement_label.text = block_reason
	_rebuild_members()
	var local_member := _find_local_member()
	var local_ready := bool(local_member.get("ready", false))
	ready_button.text = CANCEL_READY_TEXT if local_ready else READY_TEXT
	ready_button.visible = not local_member.is_empty()
	start_button.visible = _is_local_owner()


func _rebuild_members() -> void:
	for child in members_container.get_children():
		members_container.remove_child(child)
		child.queue_free()
	var slots := int(current_room.get("slotsPerTeam", 1))
	var members: Array = current_room.get("members", [])
	for team_no in [1, 2]:
		var team_members: Array = []
		for entry in members:
			if entry is Dictionary and int(entry.get("teamNo", 0)) == team_no:
				team_members.append(entry)
		team_members.sort_custom(func(left: Dictionary, right: Dictionary) -> bool:
			return int(left.get("seatNo", 0)) < int(right.get("seatNo", 0))
		)
		var team_label := Label.new()
		team_label.text = TEAM_COUNT_TEMPLATE % [
			TEAM_ONE_TEXT if team_no == 1 else TEAM_TWO_TEXT,
			team_members.size(),
			slots,
		]
		team_label.add_theme_font_size_override("font_size", 17)
		team_label.add_theme_color_override("font_color", Color(0.95, 0.81, 0.52))
		members_container.add_child(team_label)
		if team_members.is_empty():
			var empty_team := Label.new()
			empty_team.text = "—"
			empty_team.add_theme_font_size_override("font_size", 15)
			empty_team.add_theme_color_override("font_color", Color(0.52, 0.54, 0.48))
			members_container.add_child(empty_team)
			continue
		for member_value in team_members:
			var member: Dictionary = member_value
			var member_label := Label.new()
			var local_player_id := str(backend_client.session.player_id) if backend_client != null else ""
			var is_local := str(member.get("playerId", "")) == local_player_id
			member_label.text = "· %s%s%s  ·  %s" % [
				str(member.get("nickname", "")),
				OWNER_TAG if bool(member.get("owner", false)) else "",
				YOU_TAG if is_local else "",
				READY_LABEL if bool(member.get("ready", false)) else NOT_READY_LABEL,
			]
			member_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
			member_label.add_theme_font_size_override("font_size", 15)
			member_label.add_theme_color_override("font_color", Color(0.80, 0.82, 0.73))
			members_container.add_child(member_label)


func _refresh_controls() -> void:
	var configured := backend_client != null and backend_client.is_configured()
	var idle := configured and _busy_operation == "" and not _launching_battle
	var can_return := not _launching_battle
	if return_button != null:
		return_button.disabled = not can_return
	if refresh_rooms_button != null:
		refresh_rooms_button.disabled = not idle
	if create_room_button != null:
		var capacity := _selected_map_capacity()
		create_room_button.disabled = not idle or map_buttons.is_empty() \
			or capacity < MIN_SLOTS_PER_TEAM or selected_slots_per_team > capacity
	if ready_button != null:
		ready_button.disabled = not idle or str(current_room.get("status", "")) != "OPEN" or _find_local_member().is_empty()
	if start_button != null:
		start_button.disabled = not idle or not _is_local_owner() or not _start_block_reason().is_empty()
	if leave_button != null:
		leave_button.disabled = not idle
	for map_button in map_buttons.values():
		(map_button as Button).disabled = not idle
	var slot_capacity := _selected_map_capacity()
	for slots in slot_buttons:
		(slot_buttons[slots] as Button).disabled = not idle or int(slots) > slot_capacity
	for join_button in join_buttons.values():
		(join_button as Button).disabled = not idle
	if connection_label != null:
		if not configured:
			connection_label.text = BACKEND_NOT_CONFIGURED_TEXT
		elif _launching_battle:
			connection_label.text = INFO_ENTERING_BATTLE_TEXT
		else:
			_refresh_connection_label()


func _refresh_connection_label() -> void:
	if connection_label == null:
		return
	if backend_client == null or not backend_client.is_configured():
		connection_label.text = BACKEND_NOT_CONFIGURED_TEXT
		return
	connection_label.text = "联机服务：%s" % backend_client.base_url
	if guest_label != null:
		if backend_client.session.has_session():
			guest_label.text = GUEST_PREFIX + backend_client.session.nickname
		else:
			guest_label.text = GUEST_PREFIX + "未连接"


func _set_controls_available(available: bool) -> void:
	if refresh_rooms_button != null:
		refresh_rooms_button.disabled = not available
	if create_room_button != null:
		create_room_button.disabled = not available or map_buttons.is_empty()
	if ready_button != null and not available:
		ready_button.disabled = true
	if start_button != null and not available:
		start_button.disabled = true
	if leave_button != null and not available:
		leave_button.disabled = true


func _show_browser_view() -> void:
	current_view = "browser"
	if browser_section != null:
		browser_section.visible = true
	if room_section != null:
		room_section.visible = false
	_refresh_controls()


func _show_room_view() -> void:
	if browser_section != null:
		browser_section.visible = false
	if room_section != null:
		room_section.visible = true


func _return_to_room_list() -> void:
	_stop_poll_timer()
	_poll_in_flight = false
	_invalidate_requests()
	current_room = {}
	_launching_battle = false
	_show_browser_view()
	_set_controls_available(true)
	_refresh_controls()
	if backend_client != null and backend_client.is_configured() and visible:
		_on_refresh_rooms_pressed()


func _return_to_room_list_after_loss() -> void:
	_set_feedback(ERROR_ROOM_LOST_TEXT, true)
	_return_to_room_list()


func _start_poll_timer() -> void:
	if poll_timer == null or not visible or _app_in_background or _launching_battle:
		return
	if current_view != "room" or current_room.is_empty():
		return
	if str(current_room.get("status", "")) in ["CLOSED"]:
		return
	if not poll_timer.is_stopped():
		return
	poll_timer.wait_time = POLL_INTERVAL_SECONDS
	poll_timer.start()


func _stop_poll_timer() -> void:
	if poll_timer != null and poll_timer.is_inside_tree():
		poll_timer.stop()


func _on_visibility_changed() -> void:
	if not visible:
		_stop_poll_timer()
	elif current_view == "room" and not current_room.is_empty() and not _launching_battle:
		_start_poll_timer()


func _notification(what: int) -> void:
	if not _ui_built:
		return
	if what in [NOTIFICATION_APPLICATION_FOCUS_OUT, NOTIFICATION_APPLICATION_PAUSED]:
		_app_in_background = true
		_stop_poll_timer()
	elif what in [NOTIFICATION_APPLICATION_FOCUS_IN, NOTIFICATION_APPLICATION_RESUMED]:
		_app_in_background = false
		if visible and current_view == "room" and not current_room.is_empty() and not _launching_battle:
			_start_poll_timer()


func _wait_for_poll_idle() -> bool:
	var generation := _request_generation
	while _poll_in_flight and is_inside_tree():
		await get_tree().process_frame
	return is_inside_tree() and visible and generation == _request_generation


func _begin_busy(operation: String, info_text: String = "") -> int:
	if _busy_operation != "" or _launching_battle or backend_client == null:
		return 0
	_operation_serial += 1
	_busy_token = _operation_serial
	_busy_operation = operation
	if not info_text.is_empty():
		_set_feedback(info_text, false)
	_refresh_controls()
	return _busy_token


func _finish_busy(token: int) -> void:
	if token != _busy_token:
		return
	_busy_operation = ""
	_busy_token = 0
	_refresh_controls()


func _request_is_stale(generation: int, token: int) -> bool:
	if generation != _request_generation or token != _busy_token:
		return true
	if not visible:
		_finish_busy(token)
		return true
	return false


func _invalidate_requests() -> void:
	_request_generation += 1
	_operation_serial += 1
	_busy_operation = ""
	_busy_token = 0
	if backend_client != null and is_instance_valid(backend_client):
		backend_client.cancel_pending_request()


func _find_local_member() -> Dictionary:
	if backend_client == null or current_room.is_empty():
		return {}
	var local_player_id := str(backend_client.session.player_id)
	if local_player_id.is_empty():
		return {}
	for entry in current_room.get("members", []):
		if entry is Dictionary and str(entry.get("playerId", "")) == local_player_id:
			return entry
	return {}


func _is_local_owner() -> bool:
	if backend_client == null or current_room.is_empty() or not backend_client.session.has_session():
		return false
	return str(current_room.get("ownerPlayerId", "")) == str(backend_client.session.player_id)


func _start_block_reason() -> String:
	if str(current_room.get("status", "")) != "OPEN":
		return START_REQUIREMENT_NOT_OPEN_TEXT
	var team_one := 0
	var team_two := 0
	var all_ready := true
	for entry in current_room.get("members", []):
		if not entry is Dictionary:
			continue
		var member: Dictionary = entry
		if int(member.get("teamNo", 0)) == 1:
			team_one += 1
		elif int(member.get("teamNo", 0)) == 2:
			team_two += 1
		if not bool(member.get("ready", false)):
			all_ready = false
	if team_one < 1 or team_two < 1 or team_one != team_two:
		return START_REQUIREMENT_UNBALANCED_TEXT
	if not all_ready:
		return START_REQUIREMENT_NOT_READY_TEXT
	return ""


func _room_member_count() -> int:
	return (current_room.get("members", []) as Array).size()


func _is_room_membership_lost(result: Dictionary) -> bool:
	return str(result.get("error", "")) in ["ROOM_MEMBER_NOT_FOUND", "ROOM_NOT_FOUND"]


func _result_message(result: Dictionary) -> String:
	var message := str(result.get("message", ""))
	if not message.is_empty():
		return message
	var error_code := str(result.get("error", ""))
	if error_code.is_empty():
		return "联机操作失败，请稍后重试"
	return WarfireBackendClient.user_message_for_code(error_code)


func _set_feedback(text: String, is_error: bool) -> void:
	if feedback_label == null:
		return
	feedback_label.text = text
	feedback_label.add_theme_color_override(
		"font_color",
		Color(0.95, 0.58, 0.43) if is_error else Color(0.74, 0.88, 0.66)
	)


func _map_display_name(map_id: String) -> String:
	if _content_registry == null:
		return map_id
	var definition: Dictionary = _content_registry.get_map(map_id)
	if definition.is_empty():
		return map_id
	var name_key := str(definition.get("name_key", ""))
	return _content_registry.get_localization(name_key, map_id)


func _mode_text(slots: int) -> String:
	return "%dV%d" % [slots, slots]


func _status_text(status: String) -> String:
	match status:
		"OPEN":
			return STATUS_OPEN_TEXT
		"STARTING":
			return STATUS_STARTING_TEXT
		"IN_MATCH":
			return STATUS_IN_MATCH_TEXT
		"CLOSED":
			return STATUS_CLOSED_TEXT
	return status


func _owner_display(owner_player_id: String) -> String:
	if backend_client != null and backend_client.session.has_session() and owner_player_id == str(backend_client.session.player_id):
		return "你"
	return owner_player_id.left(8) if owner_player_id.length() > 8 else owner_player_id


func _make_margin(left: int, top: int, right: int, bottom: int) -> MarginContainer:
	var margin := MarginContainer.new()
	margin.add_theme_constant_override("margin_left", left)
	margin.add_theme_constant_override("margin_top", top)
	margin.add_theme_constant_override("margin_right", right)
	margin.add_theme_constant_override("margin_bottom", bottom)
	return margin


func _style_panel(panel: PanelContainer, background: Color, border: Color, border_width: int, radius: int) -> void:
	var style := StyleBoxFlat.new()
	style.bg_color = background
	style.border_color = border
	style.set_border_width_all(border_width)
	style.set_corner_radius_all(radius)
	panel.add_theme_stylebox_override("panel", style)


func _style_button(button: Button, primary: bool, compact: bool) -> void:
	if primary:
		button.add_theme_stylebox_override("normal", _button_style(Color(0.74, 0.54, 0.21), Color(0.96, 0.78, 0.42), 2))
		button.add_theme_stylebox_override("hover", _button_style(Color(0.84, 0.63, 0.27), Color(1.0, 0.88, 0.55), 2))
		button.add_theme_stylebox_override("pressed", _button_style(Color(0.60, 0.43, 0.17), Color(0.95, 0.75, 0.38), 2))
		button.add_theme_stylebox_override("disabled", _button_style(Color(0.25, 0.22, 0.16), Color(0.36, 0.32, 0.25), 1))
		button.add_theme_color_override("font_color", Color(0.10, 0.08, 0.05))
		button.add_theme_color_override("font_hover_color", Color(0.08, 0.06, 0.04))
		button.add_theme_color_override("font_pressed_color", Color(0.96, 0.91, 0.80))
		button.add_theme_color_override("font_disabled_color", Color(0.60, 0.57, 0.50))
	else:
		button.add_theme_stylebox_override("normal", _button_style(Color(0.10, 0.095, 0.078), Color(0.36, 0.32, 0.25), 1))
		button.add_theme_stylebox_override("hover", _button_style(Color(0.16, 0.145, 0.105), Color(0.74, 0.56, 0.28), 2))
		button.add_theme_stylebox_override("pressed", _button_style(Color(0.20, 0.17, 0.10), Color(0.88, 0.68, 0.30), 2))
		button.add_theme_stylebox_override("disabled", _button_style(Color(0.10, 0.095, 0.078), Color(0.22, 0.20, 0.17), 1))
		button.add_theme_color_override("font_color", Color(0.79, 0.76, 0.67))
		button.add_theme_color_override("font_hover_color", Color(0.98, 0.87, 0.61))
		button.add_theme_color_override("font_pressed_color", Color(1.0, 0.90, 0.68))
		button.add_theme_color_override("font_disabled_color", Color(0.42, 0.41, 0.36))
	button.add_theme_font_size_override("font_size", 16 if compact else 18)


func _style_toggle(button: Button) -> void:
	button.add_theme_stylebox_override("normal", _button_style(Color(0.10, 0.095, 0.078), Color(0.34, 0.30, 0.23), 1))
	button.add_theme_stylebox_override("hover", _button_style(Color(0.17, 0.15, 0.10), Color(0.82, 0.64, 0.31), 2))
	button.add_theme_stylebox_override("pressed", _button_style(Color(0.74, 0.54, 0.21), Color(0.98, 0.82, 0.48), 2))
	button.add_theme_stylebox_override("hover_pressed", _button_style(Color(0.82, 0.61, 0.25), Color(1.0, 0.88, 0.55), 2))
	button.add_theme_stylebox_override("disabled", _button_style(Color(0.10, 0.095, 0.078), Color(0.22, 0.20, 0.17), 1))
	button.add_theme_color_override("font_color", Color(0.82, 0.79, 0.70))
	button.add_theme_color_override("font_hover_color", Color(1.0, 0.90, 0.62))
	button.add_theme_color_override("font_pressed_color", Color(0.10, 0.08, 0.05))
	button.add_theme_color_override("font_hover_pressed_color", Color(0.10, 0.08, 0.05))
	button.add_theme_color_override("font_disabled_color", Color(0.45, 0.43, 0.37))


func _button_style(background: Color, border: Color, border_width: int) -> StyleBoxFlat:
	var style := StyleBoxFlat.new()
	style.bg_color = background
	style.border_color = border
	style.set_border_width_all(border_width)
	style.set_corner_radius_all(10)
	style.content_margin_left = 12
	style.content_margin_right = 12
	style.content_margin_top = 6
	style.content_margin_bottom = 6
	return style
