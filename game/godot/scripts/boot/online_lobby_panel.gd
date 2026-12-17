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
const UiTokens = preload("res://scripts/ui/ui_tokens.gd")
const UiTheme = preload("res://scripts/ui/ui_theme.gd")
const UiComponents = preload("res://scripts/ui/ui_components.gd")
const UiEffects = preload("res://scripts/ui/ui_effects.gd")
const MapPreviewScript = preload("res://scripts/ui/map_preview.gd")
const AudioManager = preload("res://scripts/audio/audio_manager.gd")
const BASE_MARGIN_HORIZONTAL := 24
const BASE_MARGIN_VERTICAL := 16

const TITLE_TEXT := "联机大厅"
const RETURN_TO_SINGLE_TEXT := "返回单人"
const BACKEND_CONNECTING_TEXT := "正在连接联机服务…"
const BACKEND_NOT_CONFIGURED_TEXT := "未配置联机后端"
const REFRESH_ROOMS_TEXT := "刷新房间"
const TAB_ROOMS_TEXT := "房间列表"
const TAB_CREATE_TEXT := "创建房间"
const TAB_PROFILE_TEXT := "我的战绩"
const OPEN_ROOMS_HEADING_TEXT := "开放房间"
const NO_ROOMS_TEXT := "暂无开放房间"
const CREATE_ROOM_HEADING_TEXT := "创建房间"
const CREATE_ROOM_TEXT := "创建并进入"
const JOIN_ROOM_TEXT := "加入房间"
const GUEST_PREFIX := "游客："
const PROFILE_ENTRY_TEXT := "资料 / 战绩"
const PROFILE_HEADING_TEXT := "游客资料"
const PROFILE_IDLE_TEXT := "当前游客资料"
const PROFILE_OFFLINE_TEXT := "离线模式：未配置联机后端"
const PROFILE_NOT_CONNECTED_TEXT := "尚未连接联机服务"
const PROFILE_NICKNAME_PREFIX := "昵称："
const PROFILE_PLAYER_ID_PREFIX := "玩家 ID："
const PROFILE_UNAVAILABLE_TEXT := "未连接"
const PROFILE_BACK_TEXT := "返回大厅"
const PROFILE_NICKNAME_EDIT_LABEL_TEXT := "修改昵称"
const PROFILE_NICKNAME_PLACEHOLDER_TEXT := "请输入 2 至 32 个字符"
const SAVE_NICKNAME_TEXT := "保存昵称"
const SAVING_NICKNAME_TEXT := "保存中…"
const PROFILE_NICKNAME_INVALID_TEXT := "昵称需为 2 至 32 个字符"
const PROFILE_NICKNAME_SAVED_TEXT := "昵称已保存"
const PROFILE_MATCHES_HEADING_TEXT := "最近比赛"
const MATCH_MODE_TEXT := "标准发展战"
const MATCH_DURATION_PREFIX := "时长："
const MATCH_DURATION_UNKNOWN := "—"
const ROOM_SEAT_TEMPLATE := "席位 %d"
const PROFILE_MATCHES_LOADING_TEXT := "正在加载战绩…"
const PROFILE_MATCHES_EMPTY_TEXT := "暂无最近比赛记录"
const PROFILE_MATCHES_FAILED_TEXT := "暂时无法加载战绩"
const PROFILE_MATCHES_RETRY_TEXT := "重试"
const MATCH_RESULT_WIN_TEXT := "胜"
const MATCH_RESULT_LOSS_TEXT := "负"
const MATCH_RESULT_DRAW_TEXT := "平"
const MATCH_RESULT_IN_PROGRESS_TEXT := "进行中"
const MATCH_RESULT_ENDED_TEXT := "已结束"
const MATCH_RESULT_CANCELLED_TEXT := "已取消"
const MATCH_ROOM_CODE_PREFIX := "房间码："
const MATCH_TEAM_SEAT_TEMPLATE := "%s · 席位 %d"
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
const ROOM_LIST_LOADING_TEXT := "正在加载开放房间…"
const ROOM_LIST_FAILED_TEXT := "房间列表加载失败"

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
var right_stack: VBoxContainer
var browser_section: VBoxContainer
var room_section: VBoxContainer
var profile_section: VBoxContainer
var profile_button: Button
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
var profile_back_button: Button
var profile_status_label: Label
var profile_nickname_label: Label
var profile_player_id_label: Label
var nickname_edit: LineEdit
var save_nickname_button: Button
var profile_feedback_label: Label
var matches_status_label: Label
var matches_retry_button: Button
var profile_matches_container: VBoxContainer
var feedback_label: Label
var safe_area: MarginContainer
var left_list_panel: PanelContainer
var right_create_panel: PanelContainer
var room_list_status_label: Label
var connection_status_dot: ColorRect
var navigation_row: HBoxContainer
var view_tab_buttons: Dictionary = {}
var room_previews: Dictionary = {}
var room_action_dock: HBoxContainer
var _view_tab_group: ButtonGroup
var _browser_tab: String = "rooms"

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
	background.name = "Background"
	background.color = UiTokens.COLOR_BG_DEEP
	background.mouse_filter = Control.MOUSE_FILTER_STOP
	background.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	add_child(background)

	var top_accent := ColorRect.new()
	top_accent.name = "TopAccent"
	top_accent.color = UiTokens.COLOR_BRASS_BASE.darkened(0.12)
	top_accent.mouse_filter = Control.MOUSE_FILTER_IGNORE
	top_accent.set_anchors_and_offsets_preset(Control.PRESET_TOP_WIDE)
	top_accent.custom_minimum_size = Vector2(0, 3)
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
	root_box.name = "RootBox"
	root_box.add_theme_constant_override("separation", UiTokens.SPACE_MD)
	safe_area.add_child(root_box)
	_build_header(root_box)
	_build_content(root_box)
	feedback_label = UiComponents.make_label("", "body", 16)
	feedback_label.name = "FeedbackLabel"
	feedback_label.custom_minimum_size = Vector2(0, 28)
	feedback_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	feedback_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	root_box.add_child(feedback_label)

	poll_timer = Timer.new()
	poll_timer.name = "RoomPollTimer"
	poll_timer.one_shot = false
	poll_timer.wait_time = POLL_INTERVAL_SECONDS
	poll_timer.timeout.connect(_on_poll_timer_timeout)
	add_child(poll_timer)
	visibility_changed.connect(_on_visibility_changed)

	_build_create_options()
	_browser_tab = "rooms"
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
		_show_browser_view()
		_set_controls_available(false)
		_set_feedback(ERROR_CONTENT_LOAD_TEXT, true)
		return
	if backend_client == null or not backend_client.is_configured():
		_show_browser_view()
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
		_set_profile_feedback("", false)
	visible = false


func request_return_to_single() -> void:
	AudioManager.play_event("audio.ui.cancel", self)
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
	var header_panel := UiComponents.make_panel("panel")
	header_panel.name = "HeaderPanel"
	header_panel.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	parent.add_child(header_panel)
	var margin := UiComponents.make_margin(UiTokens.SPACE_LG, UiTokens.SPACE_MD, UiTokens.SPACE_LG, UiTokens.SPACE_MD)
	header_panel.add_child(margin)
	var header_box := VBoxContainer.new()
	header_box.add_theme_constant_override("separation", UiTokens.SPACE_SM)
	margin.add_child(header_box)

	var row := HBoxContainer.new()
	row.name = "HeaderRow"
	row.add_theme_constant_override("separation", UiTokens.SPACE_MD)
	header_box.add_child(row)
	return_button = UiComponents.make_button(RETURN_TO_SINGLE_TEXT, "ghost", 16)
	return_button.name = "ReturnButton"
	return_button.custom_minimum_size = Vector2(124.0, UiTokens.BUTTON_MIN_HEIGHT)
	return_button.pressed.connect(request_return_to_single)
	row.add_child(return_button)
	title_label = UiComponents.make_label(TITLE_TEXT, "section", 28)
	title_label.name = "TitleLabel"
	title_label.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	row.add_child(title_label)

	var header_spacer := Control.new()
	header_spacer.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	header_spacer.mouse_filter = Control.MOUSE_FILTER_IGNORE
	row.add_child(header_spacer)
	var connection_box := HBoxContainer.new()
	connection_box.name = "ConnectionBox"
	connection_box.size_flags_horizontal = Control.SIZE_SHRINK_END
	connection_box.alignment = BoxContainer.ALIGNMENT_END
	connection_box.add_theme_constant_override("separation", UiTokens.SPACE_SM)
	row.add_child(connection_box)
	connection_status_dot = ColorRect.new()
	connection_status_dot.name = "ConnectionStatusDot"
	connection_status_dot.color = UiTokens.COLOR_STATE_WARNING
	connection_status_dot.custom_minimum_size = Vector2(10.0, 10.0)
	connection_status_dot.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	connection_status_dot.mouse_filter = Control.MOUSE_FILTER_IGNORE
	connection_box.add_child(connection_status_dot)
	connection_label = UiComponents.make_label(BACKEND_CONNECTING_TEXT, "caption", 15)
	connection_label.name = "ConnectionLabel"
	connection_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_LEFT
	connection_label.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
	connection_label.clip_text = true
	connection_label.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	connection_label.size_flags_horizontal = Control.SIZE_SHRINK_END
	connection_label.custom_minimum_size.x = 240.0
	connection_box.add_child(connection_label)

	navigation_row = HBoxContainer.new()
	navigation_row.name = "ViewTabs"
	navigation_row.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	navigation_row.add_theme_constant_override("separation", UiTokens.SPACE_SM)
	header_box.add_child(navigation_row)
	var tabs := UiComponents.make_tabs([TAB_ROOMS_TEXT, TAB_CREATE_TEXT, TAB_PROFILE_TEXT], 0)
	var tab_root := tabs.get("root") as HBoxContainer
	tab_root.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_view_tab_group = tabs.get("group") as ButtonGroup
	var buttons: Array = tabs.get("buttons", [])
	navigation_row.add_child(tab_root)
	view_tab_buttons = {"rooms": buttons[0], "create": buttons[1], "profile": buttons[2]}
	for tab_key in ["rooms", "create", "profile"]:
		var tab_button: Button = view_tab_buttons[tab_key]
		tab_button.custom_minimum_size = Vector2(0.0, UiTokens.BUTTON_MIN_HEIGHT)
		tab_button.pressed.connect(_on_view_tab_pressed.bind(tab_key))

func _build_content(parent: VBoxContainer) -> void:
	var content_row := HBoxContainer.new()
	content_row.name = "ContentRow"
	content_row.size_flags_vertical = Control.SIZE_EXPAND_FILL
	content_row.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	content_row.add_theme_constant_override("separation", UiTokens.SPACE_MD)
	parent.add_child(content_row)

	left_list_panel = UiComponents.make_panel("panel")
	left_list_panel.name = "RoomListPanel"
	left_list_panel.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	left_list_panel.size_flags_vertical = Control.SIZE_EXPAND_FILL
	content_row.add_child(left_list_panel)
	var left_margin := UiComponents.make_margin(UiTokens.SPACE_LG, UiTokens.SPACE_MD, UiTokens.SPACE_LG, UiTokens.SPACE_MD)
	left_list_panel.add_child(left_margin)
	var left_box := VBoxContainer.new()
	left_box.add_theme_constant_override("separation", UiTokens.SPACE_SM)
	left_margin.add_child(left_box)
	var list_header := HBoxContainer.new()
	list_header.add_theme_constant_override("separation", UiTokens.SPACE_SM)
	left_box.add_child(list_header)
	list_header.add_child(UiComponents.make_icon(UiTokens.ICON_UI_MATCHES, 22.0, UiTokens.COLOR_BRASS_BRIGHT))
	var list_heading := UiComponents.make_label(OPEN_ROOMS_HEADING_TEXT, "section", 21)
	list_heading.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	list_header.add_child(list_heading)
	refresh_rooms_button = UiComponents.make_button(REFRESH_ROOMS_TEXT, "secondary", 16)
	refresh_rooms_button.name = "RefreshRoomsButton"
	refresh_rooms_button.custom_minimum_size = Vector2(112.0, UiTokens.BUTTON_MIN_HEIGHT)
	refresh_rooms_button.pressed.connect(_on_refresh_rooms_pressed)
	list_header.add_child(refresh_rooms_button)
	room_list_status_label = UiComponents.make_label("", "caption", 15)
	room_list_status_label.name = "RoomListStatusLabel"
	room_list_status_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	room_list_status_label.visible = false
	left_box.add_child(room_list_status_label)
	var room_scroll := ScrollContainer.new()
	room_scroll.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	room_scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	room_scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	left_box.add_child(room_scroll)
	room_list_container = VBoxContainer.new()
	room_list_container.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	room_list_container.add_theme_constant_override("separation", UiTokens.SPACE_SM)
	room_scroll.add_child(room_list_container)

	right_create_panel = UiComponents.make_panel("panel")
	right_create_panel.name = "RightPanel"
	right_create_panel.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	right_create_panel.size_flags_vertical = Control.SIZE_EXPAND_FILL
	content_row.add_child(right_create_panel)
	var right_margin := UiComponents.make_margin(UiTokens.SPACE_XL, UiTokens.SPACE_LG, UiTokens.SPACE_XL, UiTokens.SPACE_LG)
	right_create_panel.add_child(right_margin)
	var right_root := VBoxContainer.new()
	right_root.name = "RightRoot"
	right_root.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	right_root.size_flags_vertical = Control.SIZE_EXPAND_FILL
	right_root.add_theme_constant_override("separation", UiTokens.SPACE_SM)
	right_margin.add_child(right_root)
	var right_scroll := ScrollContainer.new()
	right_scroll.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	right_scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	right_scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	right_root.add_child(right_scroll)
	right_stack = VBoxContainer.new()
	right_stack.name = "RightStack"
	right_stack.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	right_stack.add_theme_constant_override("separation", UiTokens.SPACE_MD)
	right_scroll.add_child(right_stack)

	browser_section = VBoxContainer.new()
	browser_section.name = "BrowserSection"
	browser_section.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	browser_section.size_flags_vertical = Control.SIZE_EXPAND_FILL
	browser_section.add_theme_constant_override("separation", UiTokens.SPACE_XS)
	right_stack.add_child(browser_section)
	var identity_row := HBoxContainer.new()
	identity_row.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	identity_row.add_theme_constant_override("separation", UiTokens.SPACE_SM)
	browser_section.add_child(identity_row)
	guest_label = UiComponents.make_label(GUEST_PREFIX, "caption", 15)
	guest_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	guest_label.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	guest_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	identity_row.add_child(guest_label)
	profile_button = UiComponents.make_button(PROFILE_ENTRY_TEXT, "secondary", 15)
	profile_button.name = "ProfileButton"
	profile_button.custom_minimum_size = Vector2(132.0, UiTokens.BUTTON_MIN_HEIGHT)
	profile_button.pressed.connect(_on_profile_pressed)
	identity_row.add_child(profile_button)

	var create_center := CenterContainer.new()
	create_center.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	create_center.size_flags_vertical = Control.SIZE_EXPAND_FILL
	browser_section.add_child(create_center)
	var create_card := UiComponents.make_plain_panel("card_raised")
	create_card.name = "CreateRoomCard"
	create_card.custom_minimum_size = Vector2(540.0, 0.0)
	create_center.add_child(create_card)
	var create_margin := UiComponents.make_margin(UiTokens.SPACE_LG, UiTokens.SPACE_XS, UiTokens.SPACE_LG, UiTokens.SPACE_XS)
	create_card.add_child(create_margin)
	var create_box := VBoxContainer.new()
	create_box.add_theme_constant_override("separation", UiTokens.SPACE_XS)
	create_margin.add_child(create_box)
	create_box.add_child(UiComponents.make_label(CREATE_ROOM_HEADING_TEXT, "section", 24))
	create_box.add_child(UiComponents.make_label(MAP_HEADING_TEXT, "label", 16))
	map_options_container = VBoxContainer.new()
	map_options_container.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	map_options_container.add_theme_constant_override("separation", UiTokens.SPACE_XS)
	create_box.add_child(map_options_container)
	create_box.add_child(UiComponents.make_label(SLOTS_HEADING_TEXT, "label", 16))
	slots_row = HBoxContainer.new()
	slots_row.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	slots_row.add_theme_constant_override("separation", UiTokens.SPACE_SM)
	create_box.add_child(slots_row)
	slots_capacity_label = UiComponents.make_label("", "warning", 15)
	slots_capacity_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	create_box.add_child(slots_capacity_label)
	create_room_button = UiComponents.make_button(CREATE_ROOM_TEXT, "primary", 20)
	create_room_button.name = "CreateRoomButton"
	create_room_button.custom_minimum_size = Vector2(0.0, 48.0)
	create_room_button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	create_room_button.pressed.connect(_on_create_room_pressed)
	create_box.add_child(create_room_button)

	room_section = VBoxContainer.new()
	room_section.name = "RoomSection"
	room_section.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	room_section.add_theme_constant_override("separation", UiTokens.SPACE_SM)
	room_section.visible = false
	right_stack.add_child(room_section)
	var room_summary := PanelContainer.new()
	room_summary.name = "RoomSummaryCard"
	room_summary.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	room_summary.add_theme_stylebox_override("panel", UiTheme.make_stylebox(UiTokens.COLOR_SURFACE_BASE, UiTokens.COLOR_BORDER_SUBTLE, UiTokens.BORDER_THIN, UiTokens.RADIUS_MEDIUM, 0, 0))
	room_section.add_child(room_summary)
	var room_summary_margin := UiComponents.make_margin(UiTokens.SPACE_LG, UiTokens.SPACE_XS, UiTokens.SPACE_LG, UiTokens.SPACE_XS)
	room_summary.add_child(room_summary_margin)
	var room_summary_box := VBoxContainer.new()
	room_summary_box.add_theme_constant_override("separation", UiTokens.SPACE_XS)
	room_summary_margin.add_child(room_summary_box)
	room_title_label = UiComponents.make_label("", "title", 26)
	room_title_label.name = "RoomTitleLabel"
	room_title_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	room_summary_box.add_child(room_title_label)
	room_meta_label = UiComponents.make_label("", "caption", 15)
	room_meta_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	room_summary_box.add_child(room_meta_label)
	start_requirement_label = UiComponents.make_label("", "warning", 14)
	start_requirement_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	room_summary_box.add_child(start_requirement_label)
	members_container = VBoxContainer.new()
	members_container.name = "MembersContainer"
	members_container.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	members_container.add_theme_constant_override("separation", UiTokens.SPACE_MD)
	room_section.add_child(members_container)
	_build_profile_section()

	room_action_dock = HBoxContainer.new()
	room_action_dock.name = "RoomActionDock"
	room_action_dock.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	room_action_dock.add_theme_constant_override("separation", UiTokens.SPACE_SM)
	room_action_dock.visible = false
	right_root.add_child(room_action_dock)
	ready_button = UiComponents.make_button(READY_TEXT, "secondary", 18)
	ready_button.name = "ReadyButton"
	ready_button.custom_minimum_size = Vector2(0.0, 52.0)
	ready_button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	ready_button.pressed.connect(_on_ready_pressed)
	room_action_dock.add_child(ready_button)
	start_button = UiComponents.make_button(START_MATCH_TEXT, "primary", 18)
	start_button.name = "StartButton"
	start_button.custom_minimum_size = Vector2(0.0, 52.0)
	start_button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	start_button.pressed.connect(_on_start_pressed)
	room_action_dock.add_child(start_button)
	leave_button = UiComponents.make_button(LEAVE_ROOM_TEXT, "ghost", 16)
	leave_button.name = "LeaveButton"
	leave_button.custom_minimum_size = Vector2(120.0, 52.0)
	leave_button.pressed.connect(_on_leave_pressed)
	room_action_dock.add_child(leave_button)

func _build_profile_section() -> void:
	profile_section = VBoxContainer.new()
	profile_section.name = "ProfileSection"
	profile_section.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	profile_section.add_theme_constant_override("separation", UiTokens.SPACE_SM)
	profile_section.visible = false
	right_stack.add_child(profile_section)
	var profile_header := HBoxContainer.new()
	profile_header.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	profile_header.add_theme_constant_override("separation", UiTokens.SPACE_SM)
	profile_section.add_child(profile_header)
	var profile_heading := UiComponents.make_label(PROFILE_HEADING_TEXT, "section", 24)
	profile_heading.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	profile_header.add_child(profile_heading)
	profile_back_button = UiComponents.make_button(PROFILE_BACK_TEXT, "secondary", 16)
	profile_back_button.name = "ProfileBackButton"
	profile_back_button.custom_minimum_size = Vector2(120.0, UiTokens.BUTTON_MIN_HEIGHT)
	profile_back_button.pressed.connect(_on_profile_back_pressed)
	profile_header.add_child(profile_back_button)
	profile_status_label = UiComponents.make_label(PROFILE_IDLE_TEXT, "caption", 15)
	profile_status_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	profile_section.add_child(profile_status_label)

	var profile_columns := HBoxContainer.new()
	profile_columns.name = "ProfileColumns"
	profile_columns.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	profile_columns.add_theme_constant_override("separation", UiTokens.SPACE_LG)
	profile_section.add_child(profile_columns)
	var identity_column := VBoxContainer.new()
	identity_column.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	identity_column.size_flags_stretch_ratio = 0.85
	identity_column.add_theme_constant_override("separation", UiTokens.SPACE_SM)
	profile_columns.add_child(identity_column)
	var info_panel := PanelContainer.new()
	info_panel.name = "ProfileInfoCard"
	info_panel.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	info_panel.add_theme_stylebox_override("panel", UiTheme.make_stylebox(UiTokens.COLOR_SURFACE_BASE, UiTokens.COLOR_BORDER_SUBTLE, UiTokens.BORDER_THIN, UiTokens.RADIUS_MEDIUM, 0, 0))
	identity_column.add_child(info_panel)
	var info_margin := UiComponents.make_margin(UiTokens.SPACE_MD, UiTokens.SPACE_MD, UiTokens.SPACE_MD, UiTokens.SPACE_MD)
	info_panel.add_child(info_margin)
	var info_row := HBoxContainer.new()
	info_row.add_theme_constant_override("separation", UiTokens.SPACE_MD)
	info_margin.add_child(info_row)
	info_row.add_child(UiComponents.make_icon(UiTokens.ICON_UI_PROFILE, 38.0, UiTokens.COLOR_BRASS_BRIGHT))
	var info_box := VBoxContainer.new()
	info_box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	info_box.add_theme_constant_override("separation", UiTokens.SPACE_XS)
	info_row.add_child(info_box)
	profile_nickname_label = UiComponents.make_label("", "label", 18)
	profile_nickname_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	info_box.add_child(profile_nickname_label)
	profile_player_id_label = UiComponents.make_label("", "caption", 14)
	profile_player_id_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	info_box.add_child(profile_player_id_label)
	identity_column.add_child(UiComponents.make_label(PROFILE_NICKNAME_EDIT_LABEL_TEXT, "label", 16))
	var nickname_row := HBoxContainer.new()
	nickname_row.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	nickname_row.add_theme_constant_override("separation", UiTokens.SPACE_SM)
	identity_column.add_child(nickname_row)
	nickname_edit = UiComponents.make_input(PROFILE_NICKNAME_PLACEHOLDER_TEXT)
	nickname_edit.name = "NicknameEdit"
	nickname_edit.max_length = WarfireBackendSession.MAX_NICKNAME_LENGTH
	nickname_edit.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	nickname_row.add_child(nickname_edit)
	save_nickname_button = UiComponents.make_button(SAVE_NICKNAME_TEXT, "primary", 16)
	save_nickname_button.name = "SaveNicknameButton"
	save_nickname_button.custom_minimum_size = Vector2(132.0, UiTokens.BUTTON_MIN_HEIGHT)
	save_nickname_button.pressed.connect(_on_save_nickname_pressed)
	nickname_row.add_child(save_nickname_button)
	profile_feedback_label = UiComponents.make_label("", "success", 14)
	profile_feedback_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	identity_column.add_child(profile_feedback_label)

	var matches_column := VBoxContainer.new()
	matches_column.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	matches_column.size_flags_stretch_ratio = 1.15
	matches_column.add_theme_constant_override("separation", UiTokens.SPACE_XS)
	profile_columns.add_child(matches_column)
	matches_column.add_child(UiComponents.make_label(PROFILE_MATCHES_HEADING_TEXT, "section", 22))
	var matches_status_row := HBoxContainer.new()
	matches_status_row.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	matches_status_row.add_theme_constant_override("separation", UiTokens.SPACE_SM)
	matches_column.add_child(matches_status_row)
	matches_status_label = UiComponents.make_label("", "caption", 15)
	matches_status_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	matches_status_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	matches_status_row.add_child(matches_status_label)
	matches_retry_button = UiComponents.make_button(PROFILE_MATCHES_RETRY_TEXT, "secondary", 15)
	matches_retry_button.name = "MatchesRetryButton"
	matches_retry_button.custom_minimum_size = Vector2(96.0, UiTokens.BUTTON_MIN_HEIGHT)
	matches_retry_button.visible = false
	matches_retry_button.pressed.connect(_on_matches_retry_pressed)
	matches_status_row.add_child(matches_retry_button)
	profile_matches_container = VBoxContainer.new()
	profile_matches_container.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	profile_matches_container.add_theme_constant_override("separation", UiTokens.SPACE_XS)
	matches_column.add_child(profile_matches_container)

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
			var map_card := UiComponents.make_plain_panel("card")
			map_card.size_flags_horizontal = Control.SIZE_EXPAND_FILL
			map_options_container.add_child(map_card)
			var row_margin := UiComponents.make_margin(UiTokens.SPACE_MD, UiTokens.SPACE_NONE, UiTokens.SPACE_MD, UiTokens.SPACE_NONE)
			map_card.add_child(row_margin)
			var map_row := HBoxContainer.new()
			map_row.add_theme_constant_override("separation", UiTokens.SPACE_MD)
			row_margin.add_child(map_row)
			var preview: Control = MapPreviewScript.new()
			preview.call("configure", map_id, Vector2(72.0, 52.0))
			map_row.add_child(preview)
			var button := UiComponents.make_toggle_button(MAP_REVISION_TEMPLATE % [display_name, revision], 16)
			button.name = "MapButton_%s" % map_id.replace(".", "_")
			button.button_group = _map_button_group
			button.alignment = HORIZONTAL_ALIGNMENT_LEFT
			button.custom_minimum_size = Vector2(0.0, 48.0)
			button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
			button.pressed.connect(_select_map.bind(map_id))
			map_row.add_child(button)
			map_buttons[map_id] = button
			if selected_map_id.is_empty():
				selected_map_id = map_id
	if map_buttons.is_empty():
		var empty_label := UiComponents.make_label(NO_MAP_TEXT, "danger", 16)
		empty_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		map_options_container.add_child(empty_label)

	_slot_button_group = ButtonGroup.new()
	for child in slots_row.get_children():
		slots_row.remove_child(child)
		child.queue_free()
	slot_buttons.clear()
	for slots in range(MIN_SLOTS_PER_TEAM, MAX_SLOTS_PER_TEAM + 1):
		var label := "%dV%d" % [slots, slots]
		var button := UiComponents.make_toggle_button(label, 16)
		button.name = "Slots%dButton" % slots
		button.button_group = _slot_button_group
		button.custom_minimum_size = Vector2(0.0, 48.0)
		button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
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
	AudioManager.play_event("audio.ui.click", self)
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
	AudioManager.play_event("audio.ui.click", self)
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
	_set_room_list_status(ROOM_LIST_LOADING_TEXT, "info")
	var rooms_result: Dictionary = await backend_client.list_rooms()
	if _request_is_stale(generation, token):
		return
	_finish_busy(token)
	if not bool(rooms_result.get("ok", false)):
		var init_message := _result_message(rooms_result)
		_set_room_list_status(init_message, "danger")
		_set_feedback(init_message, true)
		return
	_apply_room_list(rooms_result.get("data", []))
	_show_browser_view()
	_set_feedback("", false)
	if restored_room:
		_start_poll_timer()


func _on_profile_pressed() -> void:
	if _busy_operation != "" or _launching_battle or current_view == "profile":
		return
	AudioManager.play_event("audio.ui.click", self)
	_show_profile_view()
	UiEffects.fade_in(right_stack, 0.12, 0.0)
	_set_feedback("", false)
	_set_profile_feedback("", false)
	_clear_profile_matches()
	if backend_client == null or not backend_client.is_configured():
		_show_profile_matches_offline()
		return
	await _load_recent_matches()


func _load_recent_matches() -> void:
	if current_view != "profile" or backend_client == null or not backend_client.is_configured():
		return
	if _begin_busy("profile_matches", PROFILE_MATCHES_LOADING_TEXT) == 0:
		return
	var token := _busy_token
	var generation := _request_generation
	var player_before := str(backend_client.session.player_id)
	_clear_profile_matches()
	matches_status_label.text = PROFILE_MATCHES_LOADING_TEXT
	matches_status_label.visible = true
	var result: Dictionary = await backend_client.list_my_matches()
	if _request_is_stale(generation, token):
		return
	_finish_busy(token)
	if str(backend_client.session.player_id) != player_before:
		_refresh_profile_identity(true)
	_refresh_connection_label()
	if not bool(result.get("ok", false)):
		_show_profile_matches_failed()
		_set_feedback(_result_message(result), true)
		AudioManager.play_event("audio.ui.error", self)
		return
	_apply_profile_matches(result.get("data", []))
	_set_feedback("", false)


func _on_save_nickname_pressed() -> void:
	if _busy_operation != "" or _launching_battle or current_view != "profile":
		return
	if backend_client == null or not backend_client.is_configured():
		_set_profile_feedback(PROFILE_OFFLINE_TEXT, true)
		AudioManager.play_event("audio.ui.error", self)
		return
	if not backend_client.session.has_session():
		_set_profile_feedback(PROFILE_NOT_CONNECTED_TEXT, true)
		AudioManager.play_event("audio.ui.error", self)
		return
	var nickname := nickname_edit.text.strip_edges()
	if not WarfireBackendSession.is_nickname(nickname, 2):
		_set_profile_feedback(PROFILE_NICKNAME_INVALID_TEXT, true)
		_set_feedback(PROFILE_NICKNAME_INVALID_TEXT, true)
		AudioManager.play_event("audio.ui.error", self)
		return
	if _begin_busy("profile_save", SAVING_NICKNAME_TEXT) == 0:
		return
	var token := _busy_token
	var generation := _request_generation
	var result: Dictionary = await backend_client.update_profile(nickname)
	if _request_is_stale(generation, token):
		return
	_finish_busy(token)
	if not bool(result.get("ok", false)):
		var message := _result_message(result)
		_set_profile_feedback(message, true)
		_set_feedback(message, true)
		AudioManager.play_event("audio.ui.error", self)
		return
	_refresh_connection_label()
	_refresh_profile_identity(true)
	_set_profile_feedback(PROFILE_NICKNAME_SAVED_TEXT, false)
	_set_feedback(PROFILE_NICKNAME_SAVED_TEXT, false)
	AudioManager.play_event("audio.ui.confirm", self)


func _on_matches_retry_pressed() -> void:
	if _busy_operation != "" or _launching_battle or current_view != "profile":
		return
	AudioManager.play_event("audio.ui.click", self)
	await _load_recent_matches()


func _on_profile_back_pressed() -> void:
	AudioManager.play_event("audio.ui.cancel", self)
	_invalidate_requests()
	_set_feedback("", false)
	_set_profile_feedback("", false)
	_show_browser_view()
	UiEffects.fade_in(right_stack, 0.12, 0.0)


func _on_refresh_rooms_pressed() -> void:
	if not await _wait_for_poll_idle():
		return
	AudioManager.play_event("audio.ui.click", self)
	if _begin_busy("refresh", INFO_LOADING_ROOMS_TEXT) == 0:
		return
	_set_room_list_status(ROOM_LIST_LOADING_TEXT, "info")
	var token := _busy_token
	var generation := _request_generation
	var result: Dictionary = await backend_client.list_rooms()
	if _request_is_stale(generation, token):
		return
	_finish_busy(token)
	if not bool(result.get("ok", false)):
		var message := _result_message(result)
		_set_room_list_status(message, "danger")
		_set_feedback(message, true)
		AudioManager.play_event("audio.ui.error", self)
		return
	_apply_room_list(result.get("data", []))
	_set_feedback("", false)


func _on_create_room_pressed() -> void:
	if not await _wait_for_poll_idle():
		return
	AudioManager.play_event("audio.ui.click", self)
	if selected_map_id.is_empty() or not map_buttons.has(selected_map_id):
		_set_feedback(ERROR_MAP_REQUIRED_TEXT, true)
		AudioManager.play_event("audio.ui.error", self)
		return
	var revision := int(MAP_CATALOG_REVISIONS.get(selected_map_id, 0))
	if revision < 1:
		_set_feedback(ERROR_MAP_REQUIRED_TEXT, true)
		AudioManager.play_event("audio.ui.error", self)
		return
	var capacity := _selected_map_capacity()
	if capacity < MIN_SLOTS_PER_TEAM or selected_slots_per_team > capacity:
		_set_feedback(_slots_capacity_text(), true)
		_refresh_create_selection()
		_refresh_controls()
		AudioManager.play_event("audio.ui.error", self)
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
		AudioManager.play_event("audio.ui.error", self)
		return
	_set_feedback("", false)
	AudioManager.play_event("audio.ui.confirm", self)
	_apply_room(result.get("data", {}))


func _on_join_room_pressed(room_id: String) -> void:
	if not await _wait_for_poll_idle():
		return
	AudioManager.play_event("audio.ui.click", self)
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
		AudioManager.play_event("audio.ui.error", self)
		return
	_set_feedback("", false)
	AudioManager.play_event("audio.ui.confirm", self)
	_apply_room(result.get("data", {}))


func _on_ready_pressed() -> void:
	if not await _wait_for_poll_idle():
		return
	AudioManager.play_event("audio.ui.ready", self)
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
		AudioManager.play_event("audio.ui.error", self)
		if _is_room_membership_lost(result):
			_return_to_room_list_after_loss()
		return
	_set_feedback("", false)
	AudioManager.play_event("audio.ui.ready", self)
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
		AudioManager.play_event("audio.ui.error", self)
		return
	AudioManager.play_event("audio.ui.match_found", self)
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
		AudioManager.play_event("audio.ui.error", self)
		_start_poll_timer()
		return
	var ticket: Dictionary = result.get("data", {})
	_launch_from_ticket(ticket, current_room, true)


func _on_leave_pressed() -> void:
	if not await _wait_for_poll_idle():
		return
	AudioManager.play_event("audio.ui.cancel", self)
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
	room_previews.clear()
	_room_entries.clear()
	var open_rooms: Array[Dictionary] = []
	for entry in rooms:
		if entry is Dictionary:
			var room: Dictionary = entry
			if str(room.get("status", "")) == "OPEN":
				open_rooms.append(room.duplicate(true))
	if open_rooms.is_empty():
		_set_room_list_status("", "neutral")
		var empty_card := UiComponents.make_plain_panel("compact")
		empty_card.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		room_list_container.add_child(empty_card)
		var empty_margin := UiComponents.make_margin(UiTokens.SPACE_XXL, UiTokens.SPACE_XXL, UiTokens.SPACE_XXL, UiTokens.SPACE_XXL)
		empty_card.add_child(empty_margin)
		var empty_box := VBoxContainer.new()
		empty_box.alignment = BoxContainer.ALIGNMENT_CENTER
		empty_box.add_theme_constant_override("separation", UiTokens.SPACE_SM)
		empty_margin.add_child(empty_box)
		var empty_icon := UiComponents.make_icon(UiTokens.ICON_UI_MATCHES, 38.0, UiTokens.COLOR_TEXT_MUTED)
		empty_icon.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
		empty_box.add_child(empty_icon)
		var empty_label := UiComponents.make_label(NO_ROOMS_TEXT, "caption", 17)
		empty_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		empty_box.add_child(empty_label)
		_refresh_controls()
		return
	_set_room_list_status("", "neutral")
	for room in open_rooms:
		_room_entries.append(room)
		var room_id := str(room.get("id", ""))
		var map_id := str(room.get("mapId", ""))
		var slots := int(room.get("slotsPerTeam", 1))
		var member_count := int(room.get("memberCount", 0))
		var max_players := int(room.get("maxPlayers", 0))
		var room_status := str(room.get("status", "OPEN"))
		var row_panel := UiComponents.make_plain_panel("card")
		row_panel.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		room_list_container.add_child(row_panel)
		var margin := UiComponents.make_margin(UiTokens.SPACE_MD, UiTokens.SPACE_SM, UiTokens.SPACE_MD, UiTokens.SPACE_SM)
		row_panel.add_child(margin)
		var row := HBoxContainer.new()
		row.add_theme_constant_override("separation", UiTokens.SPACE_MD)
		margin.add_child(row)
		var preview: Control = MapPreviewScript.new()
		preview.call("configure", map_id, Vector2(76.0, 54.0))
		row.add_child(preview)
		room_previews[room_id] = preview
		var info_box := VBoxContainer.new()
		info_box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		info_box.add_theme_constant_override("separation", UiTokens.SPACE_XS)
		row.add_child(info_box)
		var primary := UiComponents.make_label("%s%s · %s · %s" % [
			ROOM_CODE_PREFIX,
			str(room.get("roomCode", "")),
			_mode_text(slots),
			_status_text(room_status),
		], "label", 17)
		primary.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		info_box.add_child(primary)
		var secondary := UiComponents.make_label("%s%s · %s · %d/%d" % [
			OWNER_PREFIX,
			_owner_display(str(room.get("ownerPlayerId", ""))),
			_map_display_name(map_id),
			member_count,
			max_players,
		], "caption", 14)
		secondary.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		info_box.add_child(secondary)
		room_card_labels[room_id] = {"primary": primary, "secondary": secondary}
		var badges := HBoxContainer.new()
		badges.add_theme_constant_override("separation", UiTokens.SPACE_XS)
		info_box.add_child(badges)
		badges.add_child(UiComponents.make_badge(_mode_text(slots), "info"))
		badges.add_child(UiComponents.make_badge(_status_text(room_status), "success"))
		badges.add_child(UiComponents.make_badge("%d/%d" % [member_count, max_players], "neutral"))
		var join_button := UiComponents.make_button(JOIN_ROOM_TEXT, "primary", 16)
		join_button.name = "JoinRoomButton"
		join_button.custom_minimum_size = Vector2(104.0, UiTokens.BUTTON_MIN_HEIGHT)
		join_button.size_flags_vertical = Control.SIZE_SHRINK_CENTER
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
	UiTheme.apply_button_variant(ready_button, "secondary" if _is_local_owner() else "primary", 18)

func _rebuild_members() -> void:
	for child in members_container.get_children():
		members_container.remove_child(child)
		child.queue_free()
	var slots := int(current_room.get("slotsPerTeam", 1))
	var members: Array = current_room.get("members", [])
	var local_player_id := str(backend_client.session.player_id) if backend_client != null else ""
	var teams_row := HBoxContainer.new()
	teams_row.name = "TeamsRow"
	teams_row.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	teams_row.add_theme_constant_override("separation", UiTokens.SPACE_MD)
	members_container.add_child(teams_row)
	for team_no in [1, 2]:
		var team_members: Array = []
		for entry in members:
			if entry is Dictionary and int(entry.get("teamNo", 0)) == team_no:
				team_members.append(entry)
		team_members.sort_custom(func(left: Dictionary, right: Dictionary) -> bool:
			return int(left.get("seatNo", 0)) < int(right.get("seatNo", 0))
		)
		var team_card := PanelContainer.new()
		team_card.name = "Team%dCard" % team_no
		team_card.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		team_card.add_theme_stylebox_override("panel", UiTheme.make_stylebox(UiTokens.COLOR_PANEL_BASE, UiTokens.COLOR_BORDER_SUBTLE, UiTokens.BORDER_THIN, UiTokens.RADIUS_MEDIUM, 0, 0))
		teams_row.add_child(team_card)
		var team_margin := UiComponents.make_margin(UiTokens.SPACE_MD, UiTokens.SPACE_XS, UiTokens.SPACE_MD, UiTokens.SPACE_XS)
		team_card.add_child(team_margin)
		var team_box := VBoxContainer.new()
		team_box.add_theme_constant_override("separation", UiTokens.SPACE_XS)
		team_margin.add_child(team_box)
		var team_label := UiComponents.make_label(TEAM_COUNT_TEMPLATE % [
			TEAM_ONE_TEXT if team_no == 1 else TEAM_TWO_TEXT,
			team_members.size(),
			slots,
		], "label", 17)
		team_box.add_child(team_label)
		if team_members.is_empty():
			var empty_team := UiComponents.make_label("—", "muted", 15)
			empty_team.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
			team_box.add_child(empty_team)
			continue
		for member_value in team_members:
			var member: Dictionary = member_value
			var member_card := PanelContainer.new()
			member_card.size_flags_horizontal = Control.SIZE_EXPAND_FILL
			member_card.add_theme_stylebox_override("panel", UiTheme.make_stylebox(UiTokens.COLOR_SURFACE_PRESSED, UiTokens.COLOR_BORDER_SUBTLE, UiTokens.BORDER_THIN, UiTokens.RADIUS_SMALL, 0, 0))
			team_box.add_child(member_card)
			var member_margin := UiComponents.make_margin(UiTokens.SPACE_SM, UiTokens.SPACE_XS, UiTokens.SPACE_SM, UiTokens.SPACE_XS)
			member_card.add_child(member_margin)
			var member_row := HBoxContainer.new()
			member_row.add_theme_constant_override("separation", UiTokens.SPACE_SM)
			member_margin.add_child(member_row)
			member_row.add_child(UiComponents.make_icon(UiTokens.ICON_UI_PROFILE, 20.0, UiTokens.COLOR_TEXT_SECONDARY))
			var member_info := VBoxContainer.new()
			member_info.size_flags_horizontal = Control.SIZE_EXPAND_FILL
			member_info.add_theme_constant_override("separation", 0)
			member_row.add_child(member_info)
			var is_local := str(member.get("playerId", "")) == local_player_id
			var member_name := UiComponents.make_label("%s%s%s" % [
				str(member.get("nickname", "")),
				OWNER_TAG if bool(member.get("owner", false)) else "",
				YOU_TAG if is_local else "",
			], "label", 15)
			member_name.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
			member_info.add_child(member_name)
			member_info.add_child(UiComponents.make_label(ROOM_SEAT_TEMPLATE % int(member.get("seatNo", 0)), "caption", 14))
			var ready := bool(member.get("ready", false))
			member_row.add_child(UiComponents.make_badge(READY_LABEL if ready else NOT_READY_LABEL, "success" if ready else "warning"))

func _refresh_controls() -> void:
	var configured := backend_client != null and backend_client.is_configured()
	var has_session := configured and backend_client != null and backend_client.session.has_session()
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
	if profile_button != null:
		profile_button.disabled = _busy_operation != "" or _launching_battle
	if profile_back_button != null:
		profile_back_button.disabled = _launching_battle
	if nickname_edit != null:
		nickname_edit.editable = idle and has_session
	if save_nickname_button != null:
		save_nickname_button.disabled = not idle or not has_session
		save_nickname_button.text = SAVING_NICKNAME_TEXT if _busy_operation == "profile_save" else SAVE_NICKNAME_TEXT
	if matches_retry_button != null:
		matches_retry_button.disabled = not idle
	if connection_label != null:
		if not configured:
			connection_label.text = BACKEND_NOT_CONFIGURED_TEXT
		elif _launching_battle:
			connection_label.text = INFO_ENTERING_BATTLE_TEXT
		else:
			_refresh_connection_label()
	_refresh_view_tabs()


func _refresh_connection_label() -> void:
	var configured := backend_client != null and backend_client.is_configured()
	if connection_status_dot != null:
		if not configured:
			connection_status_dot.color = UiTokens.COLOR_STATE_DANGER
		elif backend_client.session.has_session():
			connection_status_dot.color = UiTokens.COLOR_STATE_SUCCESS
		else:
			connection_status_dot.color = UiTokens.COLOR_STATE_WARNING
	if not configured:
		if connection_label != null:
			connection_label.text = BACKEND_NOT_CONFIGURED_TEXT
			connection_label.tooltip_text = BACKEND_NOT_CONFIGURED_TEXT
		if guest_label != null:
			guest_label.text = GUEST_PREFIX + PROFILE_UNAVAILABLE_TEXT
		_refresh_profile_identity(false)
		return
	if connection_label != null:
		connection_label.text = "联机服务：%s" % backend_client.base_url
		connection_label.tooltip_text = backend_client.base_url
	if guest_label != null:
		if backend_client.session.has_session():
			guest_label.text = GUEST_PREFIX + backend_client.session.nickname
		else:
			guest_label.text = GUEST_PREFIX + PROFILE_UNAVAILABLE_TEXT
	_refresh_profile_identity(false)

func _refresh_profile_identity(fill_edit: bool) -> void:
	var configured := backend_client != null and backend_client.is_configured()
	var has_session := configured and backend_client != null and backend_client.session.has_session()
	if profile_status_label != null:
		if not configured:
			profile_status_label.text = PROFILE_OFFLINE_TEXT
		elif has_session:
			profile_status_label.text = PROFILE_IDLE_TEXT
		else:
			profile_status_label.text = PROFILE_NOT_CONNECTED_TEXT
	var nickname := PROFILE_UNAVAILABLE_TEXT
	var player_id := PROFILE_UNAVAILABLE_TEXT
	var edit_nickname := ""
	if has_session:
		var session_nickname := str(backend_client.session.nickname)
		if not session_nickname.is_empty():
			nickname = session_nickname
			edit_nickname = session_nickname
		var session_player_id := str(backend_client.session.player_id)
		if not session_player_id.is_empty():
			player_id = session_player_id
	if profile_nickname_label != null:
		profile_nickname_label.text = PROFILE_NICKNAME_PREFIX + nickname
	if profile_player_id_label != null:
		profile_player_id_label.text = PROFILE_PLAYER_ID_PREFIX + player_id
	if fill_edit and nickname_edit != null:
		nickname_edit.text = edit_nickname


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
	if not _browser_tab in ["rooms", "create"]:
		_browser_tab = "rooms"
	_refresh_browser_layout()
	_refresh_view_tabs()
	_refresh_controls()

func _show_room_view() -> void:
	current_view = "room"
	_refresh_browser_layout()
	_refresh_view_tabs()

func _show_profile_view() -> void:
	_stop_poll_timer()
	current_view = "profile"
	_refresh_browser_layout()
	_refresh_view_tabs()
	_refresh_profile_identity(true)
	_refresh_controls()

func _refresh_browser_layout() -> void:
	if left_list_panel == null or right_create_panel == null:
		return
	if room_action_dock != null:
		room_action_dock.visible = current_view == "room"
	if current_view == "browser":
		var create_tab := _browser_tab == "create"
		left_list_panel.visible = not create_tab
		right_create_panel.visible = create_tab
		if browser_section != null:
			browser_section.visible = true
		if room_section != null:
			room_section.visible = false
		if profile_section != null:
			profile_section.visible = false
	elif current_view == "room":
		left_list_panel.visible = false
		right_create_panel.visible = true
		if browser_section != null:
			browser_section.visible = false
		if room_section != null:
			room_section.visible = true
		if profile_section != null:
			profile_section.visible = false
	else:
		left_list_panel.visible = false
		right_create_panel.visible = true
		if browser_section != null:
			browser_section.visible = false
		if room_section != null:
			room_section.visible = false
		if profile_section != null:
			profile_section.visible = true


func _refresh_view_tabs() -> void:
	if navigation_row != null:
		navigation_row.visible = current_view != "room"
	if view_tab_buttons.is_empty():
		return
	var active_tab := "rooms"
	if current_view == "profile":
		active_tab = "profile"
	elif _browser_tab == "create":
		active_tab = "create"
	for tab_key in view_tab_buttons:
		var tab_button: Button = view_tab_buttons[tab_key]
		if tab_button == null:
			continue
		tab_button.set_pressed_no_signal(tab_key == active_tab)
		tab_button.disabled = _launching_battle or _busy_operation != ""


func _on_view_tab_pressed(tab_id: String) -> void:
	if _launching_battle or _busy_operation != "":
		_refresh_view_tabs()
		return
	if current_view == "room":
		_refresh_view_tabs()
		return
	if tab_id == "profile":
		if current_view != "profile":
			_on_profile_pressed()
		return
	if not tab_id in ["rooms", "create"]:
		return
	AudioManager.play_event("audio.ui.click", self)
	if current_view == "profile":
		_invalidate_requests()
		_set_feedback("", false)
		_set_profile_feedback("", false)
	_browser_tab = tab_id
	_show_browser_view()
	UiEffects.fade_in(right_stack, 0.12, 0.0)


func _set_room_list_status(text: String, tone: String) -> void:
	if room_list_status_label == null:
		return
	room_list_status_label.text = text
	room_list_status_label.visible = not text.is_empty()
	if not text.is_empty():
		UiTheme.apply_label_role(room_list_status_label, tone if tone in ["warning", "danger", "success", "info"] else "caption", 15)

func _return_to_room_list() -> void:
	_stop_poll_timer()
	_poll_in_flight = false
	_invalidate_requests()
	current_room = {}
	_launching_battle = false
	_browser_tab = "rooms"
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
		if _busy_operation in ["profile_matches", "profile_save"]:
			_invalidate_requests()
			_refresh_controls()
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
	UiTheme.apply_label_role(feedback_label, "danger" if is_error else "success", 16)
	feedback_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER

func _set_profile_feedback(text: String, is_error: bool) -> void:
	if profile_feedback_label == null:
		return
	profile_feedback_label.text = text
	UiTheme.apply_label_role(profile_feedback_label, "danger" if is_error else "success", 14)

func _clear_profile_matches() -> void:
	if profile_matches_container != null:
		for child in profile_matches_container.get_children():
			profile_matches_container.remove_child(child)
			child.queue_free()
	if matches_status_label != null:
		matches_status_label.text = ""
		matches_status_label.visible = false
	if matches_retry_button != null:
		matches_retry_button.visible = false


func _show_profile_matches_offline() -> void:
	_clear_profile_matches()
	if matches_status_label != null:
		matches_status_label.text = PROFILE_OFFLINE_TEXT
		matches_status_label.visible = true
	if matches_retry_button != null:
		matches_retry_button.visible = false


func _show_profile_matches_failed() -> void:
	if matches_status_label != null:
		matches_status_label.text = PROFILE_MATCHES_FAILED_TEXT
		matches_status_label.visible = true
	if matches_retry_button != null:
		matches_retry_button.visible = true


func _apply_profile_matches(matches: Array) -> void:
	_clear_profile_matches()
	var rendered := 0
	for entry in matches:
		if not entry is Dictionary:
			continue
		_add_profile_match_card(entry)
		rendered += 1
	if rendered == 0:
		matches_status_label.text = PROFILE_MATCHES_EMPTY_TEXT
		matches_status_label.visible = true
		return
	matches_status_label.text = ""
	matches_status_label.visible = false


func _add_profile_match_card(match: Dictionary) -> void:
	var card := UiComponents.make_plain_panel("card")
	card.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	profile_matches_container.add_child(card)
	var margin := UiComponents.make_margin(UiTokens.SPACE_MD, UiTokens.SPACE_XS, UiTokens.SPACE_MD, UiTokens.SPACE_XS)
	card.add_child(margin)
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", UiTokens.SPACE_MD)
	margin.add_child(row)
	var result_text := _profile_match_result_text(str(match.get("status", "")), match.get("outcome"))
	var result_tone := "neutral"
	match result_text:
		MATCH_RESULT_WIN_TEXT:
			result_tone = "success"
		MATCH_RESULT_LOSS_TEXT:
			result_tone = "danger"
		MATCH_RESULT_DRAW_TEXT:
			result_tone = "info"
		MATCH_RESULT_IN_PROGRESS_TEXT:
			result_tone = "warning"
		_:
			result_tone = "neutral"
	var result_badge := UiComponents.make_badge(result_text, result_tone)
	result_badge.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	row.add_child(result_badge)
	var box := VBoxContainer.new()
	box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	box.add_theme_constant_override("separation", UiTokens.SPACE_XS)
	row.add_child(box)
	var primary := UiComponents.make_label("%s · %s · %s" % [
		_profile_match_map_name(match),
		MATCH_MODE_TEXT,
		_profile_match_date(match),
	], "label", 16)
	primary.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	box.add_child(primary)
	var secondary := UiComponents.make_label("%s%s · %s · %s%s" % [
		MATCH_ROOM_CODE_PREFIX,
		str(match.get("roomCode", "")),
		_profile_match_team_seat(match),
		MATCH_DURATION_PREFIX,
		_profile_match_duration(match),
	], "caption", 14)
	secondary.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	box.add_child(secondary)

func _profile_match_duration(match: Dictionary) -> String:
	var started_value: Variant = match.get("startedAt")
	var ended_value: Variant = match.get("endedAt")
	if not started_value is String or not ended_value is String:
		return MATCH_DURATION_UNKNOWN
	var started := _parse_iso_datetime(str(started_value))
	var ended := _parse_iso_datetime(str(ended_value))
	if started < 0 or ended < started:
		return MATCH_DURATION_UNKNOWN
	var seconds := ended - started
	return "%02d:%02d" % [int(seconds / 60), seconds % 60]


func _parse_iso_datetime(raw: String) -> int:
	if raw.length() < 19:
		return -1
	var date_part := raw.left(10).split("-")
	var time_part := raw.substr(11, 8).split(":")
	if date_part.size() != 3 or time_part.size() != 3:
		return -1
	var year := int(date_part[0])
	var month := int(date_part[1])
	var day := int(date_part[2])
	var hour := int(time_part[0])
	var minute := int(time_part[1])
	var second := int(time_part[2])
	if year < 1970 or month < 1 or month > 12 or day < 1 or day > 31:
		return -1
	return (((year * 372 + month * 31 + day) * 24 + hour) * 60 + minute) * 60 + second


func _profile_match_result_text(status: String, outcome: Variant) -> String:
	if outcome is String:
		match str(outcome):
			"WIN":
				return MATCH_RESULT_WIN_TEXT
			"LOSS":
				return MATCH_RESULT_LOSS_TEXT
			"DRAW":
				return MATCH_RESULT_DRAW_TEXT
	match status:
		"CREATED", "RUNNING":
			return MATCH_RESULT_IN_PROGRESS_TEXT
		"ENDED":
			return MATCH_RESULT_ENDED_TEXT
		"CANCELLED":
			return MATCH_RESULT_CANCELLED_TEXT
	return status


func _profile_match_map_name(match: Dictionary) -> String:
	var title_value: Variant = match.get("mapTitle")
	if title_value is String and not str(title_value).strip_edges().is_empty():
		return str(title_value)
	return _map_display_name(str(match.get("mapId", "")))


func _profile_match_date(match: Dictionary) -> String:
	var created_at := str(match.get("createdAt", ""))
	return created_at.left(10)


func _profile_match_team_seat(match: Dictionary) -> String:
	var team_no := int(match.get("teamNo", 0))
	var seat_no := int(match.get("seatNo", 0))
	var team_text := "队伍 %d" % team_no
	if team_no == 1:
		team_text = TEAM_ONE_TEXT
	elif team_no == 2:
		team_text = TEAM_TWO_TEXT
	return MATCH_TEAM_SEAT_TEMPLATE % [team_text, seat_no]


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
