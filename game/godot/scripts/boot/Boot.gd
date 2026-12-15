class_name WarfireBoot
extends Control

const APP_VERSION := "0.1.0"
const TITLE_TEXT := "烽火纪元"
const ENGLISH_TITLE_TEXT := "AGE OF WARFIRE"
const SUBTITLE_TEXT := "移动端 2D 即时战略 · 标准发展战"
const MODE_TEXT := "离线 AI 对局  ·  1V1 标准发展战"
const PREP_LABEL_TEXT := "作战准备"
const DIFFICULTY_HEADING_TEXT := "选择 AI 难度"
const DIFFICULTY_OPTIONS := [
	["easy", "轻松", "AI 发展较慢，适合熟悉操作"],
	["normal", "标准", "标准节奏，推荐首次对局"],
	["hard", "强硬", "AI 更快扩军，进攻更积极"],
]
const ENTER_BATTLE_TEXT := "进入游戏"
const EXIT_APP_TEXT := "退出 App"
const EXIT_CONFIRM_TITLE_TEXT := "退出游戏"
const EXIT_CONFIRM_MESSAGE_TEXT := "确认结束 App 进程？"
const EXIT_CONFIRM_CANCEL_TEXT := "取消"
const EXIT_CONFIRM_CONFIRM_TEXT := "确定退出"
const FOOTER_HINT_TEXT := "拖动地图 · 双指缩放 · 编队作战"
const VERSION_TEMPLATE := "v%s  ·  单机垂直切片"
const SCENE_LOAD_FAILED_TEXT := "无法进入战场，请重试"
const EXIT_FAILED_TEXT := "退出失败，请使用系统手势退出"
const BATTLE_SCENE := "res://scenes/game/Battle.tscn"

const BASE_MARGIN_HORIZONTAL := 44
const BASE_MARGIN_VERTICAL := 28
const SafeArea = preload("res://scripts/presentation/safe_area.gd")

@onready var safe_area: MarginContainer = $SafeArea
@onready var menu_panel: PanelContainer = $SafeArea/Layout/MenuPanel
@onready var english_title_label: Label = $SafeArea/Layout/Hero/BrandRow/Titles/EnglishTitleLabel
@onready var title_label: Label = $SafeArea/Layout/Hero/BrandRow/Titles/TitleLabel
@onready var subtitle_label: Label = $SafeArea/Layout/Hero/SubtitleLabel
@onready var mode_label: Label = $SafeArea/Layout/Hero/ModeLabel
@onready var footer_hint_label: Label = $SafeArea/Layout/Hero/FooterHintLabel
@onready var version_label: Label = $SafeArea/Layout/Hero/VersionLabel
@onready var prep_label: Label = $SafeArea/Layout/MenuPanel/PanelMargin/MenuBox/PrepLabel
@onready var difficulty_heading_label: Label = $SafeArea/Layout/MenuPanel/PanelMargin/MenuBox/DifficultyHeadingLabel
@onready var difficulty_row: HBoxContainer = $SafeArea/Layout/MenuPanel/PanelMargin/MenuBox/DifficultyRow
@onready var difficulty_note_label: Label = $SafeArea/Layout/MenuPanel/PanelMargin/MenuBox/DifficultyNoteLabel
@onready var enter_button: Button = $SafeArea/Layout/MenuPanel/PanelMargin/MenuBox/EnterButton
@onready var exit_app_button: Button = $SafeArea/Layout/MenuPanel/PanelMargin/MenuBox/ExitAppButton
@onready var feedback_label: Label = $SafeArea/Layout/MenuPanel/PanelMargin/MenuBox/FeedbackLabel
@onready var exit_confirm_overlay: ColorRect = $ExitConfirmOverlay
@onready var exit_confirm_safe_area: MarginContainer = $ExitConfirmOverlay/ExitConfirmSafeArea
@onready var exit_confirm_panel: PanelContainer = $ExitConfirmOverlay/ExitConfirmSafeArea/ExitConfirmCenter/ExitConfirmPanel
@onready var exit_confirm_title_label: Label = $ExitConfirmOverlay/ExitConfirmSafeArea/ExitConfirmCenter/ExitConfirmPanel/ExitConfirmMargin/ExitConfirmBox/ExitConfirmTitle
@onready var exit_confirm_message_label: Label = $ExitConfirmOverlay/ExitConfirmSafeArea/ExitConfirmCenter/ExitConfirmPanel/ExitConfirmMargin/ExitConfirmBox/ExitConfirmMessage
@onready var cancel_exit_button: Button = $ExitConfirmOverlay/ExitConfirmSafeArea/ExitConfirmCenter/ExitConfirmPanel/ExitConfirmMargin/ExitConfirmBox/ExitConfirmButtons/CancelExitButton
@onready var confirm_exit_button: Button = $ExitConfirmOverlay/ExitConfirmSafeArea/ExitConfirmCenter/ExitConfirmPanel/ExitConfirmMargin/ExitConfirmBox/ExitConfirmButtons/ConfirmExitButton

var ai_difficulty: String = "normal"
var difficulty_buttons: Dictionary = {}
var theme_font: Font
var ui_theme: Theme
var _difficulty_group: ButtonGroup
var _entering_battle := false
var _exit_requested := false
var _exit_confirmation_open := false
var _safe_area_reported := false


func _ready() -> void:
	# The lobby is always an active scene: never leave the tree paused or muted.
	get_tree().paused = false
	AudioServer.set_bus_mute(0, false)
	_build_theme()
	_apply_copy_and_buttons()
	WarfireUserSettings.load_settings()
	ai_difficulty = WarfireUserSettings.ai_difficulty
	if not ai_difficulty in WarfireUserSettings.VALID_AI_DIFFICULTIES:
		ai_difficulty = "normal"
	_refresh_difficulty_buttons()
	exit_app_button.visible = _exit_button_allowed()
	exit_confirm_overlay.visible = false
	_apply_safe_area_layout()
	resized.connect(_apply_safe_area_layout)
	print("Warfire lobby ready: v%s difficulty=%s exit_visible=%s debug_build=%s" % [
		APP_VERSION,
		ai_difficulty,
		str(exit_app_button.visible),
		str(OS.is_debug_build()),
	])


static func should_show_exit_button(os_name: String, is_debug: bool, debug_enabled: bool = true) -> bool:
	if os_name == "iOS":
		return is_debug and debug_enabled
	return true


static func exit_action_for(os_name: String, is_debug: bool) -> String:
	if os_name == "iOS":
		return "kill" if is_debug else "disabled"
	return "quit"


func _build_theme() -> void:
	theme_font = load("res://assets/fonts/WarfireUI-Regular.ttf") as Font
	if theme_font == null:
		theme_font = ThemeDB.fallback_font
	ui_theme = Theme.new()
	ui_theme.default_font = theme_font
	ui_theme.default_font_size = 18
	theme = ui_theme


func _apply_copy_and_buttons() -> void:
	english_title_label.text = ENGLISH_TITLE_TEXT
	title_label.text = TITLE_TEXT
	subtitle_label.text = SUBTITLE_TEXT
	mode_label.text = MODE_TEXT
	prep_label.text = PREP_LABEL_TEXT
	difficulty_heading_label.text = DIFFICULTY_HEADING_TEXT
	footer_hint_label.text = FOOTER_HINT_TEXT
	version_label.text = VERSION_TEMPLATE % APP_VERSION
	enter_button.text = ENTER_BATTLE_TEXT
	exit_app_button.text = EXIT_APP_TEXT
	exit_confirm_title_label.text = EXIT_CONFIRM_TITLE_TEXT
	exit_confirm_message_label.text = EXIT_CONFIRM_MESSAGE_TEXT
	cancel_exit_button.text = EXIT_CONFIRM_CANCEL_TEXT
	confirm_exit_button.text = EXIT_CONFIRM_CONFIRM_TEXT
	feedback_label.text = ""

	_style_label(english_title_label, 20, Color(0.78, 0.58, 0.29))
	_style_label(title_label, 72, Color(0.96, 0.90, 0.76))
	_style_label(subtitle_label, 24, Color(0.84, 0.80, 0.70))
	_style_label(mode_label, 18, Color(0.61, 0.63, 0.54))
	_style_label(footer_hint_label, 16, Color(0.58, 0.55, 0.47))
	_style_label(version_label, 15, Color(0.46, 0.44, 0.39))
	_style_label(prep_label, 15, Color(0.80, 0.60, 0.30))
	_style_label(difficulty_heading_label, 25, Color(0.95, 0.89, 0.77))
	_style_label(difficulty_note_label, 17, Color(0.71, 0.69, 0.61))
	_style_label(feedback_label, 15, Color(0.95, 0.58, 0.43))
	_style_label(exit_confirm_title_label, 36, Color(0.96, 0.87, 0.68))
	_style_label(exit_confirm_message_label, 22, Color(0.82, 0.80, 0.72))

	menu_panel.add_theme_stylebox_override("panel", _make_panel_style())
	exit_confirm_panel.add_theme_stylebox_override("panel", _make_panel_style())
	_difficulty_group = ButtonGroup.new()
	difficulty_buttons.clear()
	for option in DIFFICULTY_OPTIONS:
		var value := str(option[0])
		var button := Button.new()
		button.name = "%sDifficultyButton" % value.capitalize()
		button.text = str(option[1])
		button.toggle_mode = true
		button.button_group = _difficulty_group
		button.focus_mode = Control.FOCUS_NONE
		button.custom_minimum_size = Vector2(116, 58)
		button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		button.add_theme_font_size_override("font_size", 20)
		_apply_toggle_button_style(button)
		button.pressed.connect(_set_ai_difficulty.bind(value))
		difficulty_row.add_child(button)
		difficulty_buttons[value] = button

	_apply_primary_button_style(enter_button)
	enter_button.add_theme_font_size_override("font_size", 24)
	enter_button.pressed.connect(_enter_battle)
	_apply_secondary_button_style(exit_app_button)
	exit_app_button.add_theme_font_size_override("font_size", 19)
	exit_app_button.pressed.connect(_on_exit_app_pressed)
	_apply_secondary_button_style(cancel_exit_button)
	cancel_exit_button.add_theme_font_size_override("font_size", 20)
	cancel_exit_button.pressed.connect(_on_cancel_exit_pressed)
	_apply_primary_button_style(confirm_exit_button)
	confirm_exit_button.add_theme_font_size_override("font_size", 20)
	confirm_exit_button.pressed.connect(_on_confirm_exit_pressed)


func _style_label(label: Label, font_size: int, color: Color) -> void:
	label.add_theme_color_override("font_color", color)
	label.add_theme_font_size_override("font_size", font_size)


func _make_panel_style() -> StyleBoxFlat:
	var style := StyleBoxFlat.new()
	style.bg_color = Color(0.085, 0.078, 0.063, 0.97)
	style.border_color = Color(0.55, 0.42, 0.21, 0.85)
	style.set_border_width_all(2)
	style.set_corner_radius_all(18)
	style.shadow_color = Color(0.0, 0.0, 0.0, 0.32)
	style.shadow_size = 16
	style.shadow_offset = Vector2(0, 8)
	return style


func _make_button_style(background: Color, border: Color, border_width: int = 1) -> StyleBoxFlat:
	var style := StyleBoxFlat.new()
	style.bg_color = background
	style.border_color = border
	style.set_border_width_all(border_width)
	style.set_corner_radius_all(10)
	style.content_margin_left = 16
	style.content_margin_right = 16
	style.content_margin_top = 10
	style.content_margin_bottom = 10
	return style


func _apply_toggle_button_style(button: Button) -> void:
	button.add_theme_stylebox_override("normal", _make_button_style(
		Color(0.12, 0.115, 0.092),
		Color(0.42, 0.35, 0.23)
	))
	button.add_theme_stylebox_override("hover", _make_button_style(
		Color(0.19, 0.17, 0.12),
		Color(0.88, 0.68, 0.30),
		2
	))
	button.add_theme_stylebox_override("pressed", _make_button_style(
		Color(0.76, 0.56, 0.22),
		Color(1.0, 0.84, 0.48),
		2
	))
	button.add_theme_stylebox_override("hover_pressed", _make_button_style(
		Color(0.84, 0.63, 0.26),
		Color(1.0, 0.88, 0.55),
		2
	))
	button.add_theme_color_override("font_color", Color(0.91, 0.88, 0.79))
	button.add_theme_color_override("font_hover_color", Color(1.0, 0.90, 0.62))
	button.add_theme_color_override("font_pressed_color", Color(0.10, 0.08, 0.05))
	button.add_theme_color_override("font_hover_pressed_color", Color(0.10, 0.08, 0.05))


func _apply_primary_button_style(button: Button) -> void:
	button.focus_mode = Control.FOCUS_NONE
	button.add_theme_stylebox_override("normal", _make_button_style(
		Color(0.74, 0.54, 0.21),
		Color(0.96, 0.78, 0.42),
		2
	))
	button.add_theme_stylebox_override("hover", _make_button_style(
		Color(0.84, 0.63, 0.27),
		Color(1.0, 0.88, 0.55),
		2
	))
	button.add_theme_stylebox_override("pressed", _make_button_style(
		Color(0.60, 0.43, 0.17),
		Color(0.95, 0.75, 0.38),
		2
	))
	button.add_theme_color_override("font_color", Color(0.10, 0.08, 0.05))
	button.add_theme_color_override("font_hover_color", Color(0.08, 0.06, 0.04))
	button.add_theme_color_override("font_pressed_color", Color(0.96, 0.91, 0.80))


func _apply_secondary_button_style(button: Button) -> void:
	button.focus_mode = Control.FOCUS_NONE
	button.add_theme_stylebox_override("normal", _make_button_style(
		Color(0.10, 0.095, 0.078),
		Color(0.36, 0.32, 0.25)
	))
	button.add_theme_stylebox_override("hover", _make_button_style(
		Color(0.16, 0.145, 0.105),
		Color(0.74, 0.56, 0.28),
		2
	))
	button.add_theme_stylebox_override("pressed", _make_button_style(
		Color(0.20, 0.17, 0.10),
		Color(0.88, 0.68, 0.30),
		2
	))
	button.add_theme_color_override("font_color", Color(0.73, 0.69, 0.60))
	button.add_theme_color_override("font_hover_color", Color(0.96, 0.84, 0.58))
	button.add_theme_color_override("font_pressed_color", Color(1.0, 0.90, 0.68))


func _set_ai_difficulty(value: String) -> void:
	if _exit_confirmation_open:
		return
	if not value in WarfireUserSettings.VALID_AI_DIFFICULTIES:
		return
	ai_difficulty = value
	WarfireUserSettings.save_ai_difficulty(value)
	_refresh_difficulty_buttons()


func _refresh_difficulty_buttons() -> void:
	for option in DIFFICULTY_OPTIONS:
		var value := str(option[0])
		var button: Button = difficulty_buttons.get(value, null)
		if button != null:
			button.set_pressed_no_signal(value == ai_difficulty)
			if value == ai_difficulty:
				difficulty_note_label.text = str(option[2])


func _enter_battle() -> void:
	if _entering_battle or _exit_confirmation_open:
		return
	_entering_battle = true
	enter_button.disabled = true
	feedback_label.text = ""
	var error := get_tree().change_scene_to_file(BATTLE_SCENE)
	if error == OK:
		return
	_entering_battle = false
	enter_button.disabled = false
	feedback_label.text = SCENE_LOAD_FAILED_TEXT
	print("WARFIRE_LOBBY_ENTER_FAILED error=%d" % error)


func _exit_button_allowed() -> bool:
	return should_show_exit_button(
		OS.get_name(),
		OS.is_debug_build(),
		bool(ProjectSettings.get_setting("warfire/debug_exit_button", true))
	)


func _on_exit_app_pressed() -> void:
	if _exit_requested or _exit_confirmation_open:
		return
	if not exit_app_button.visible or not _exit_button_allowed():
		return
	_show_exit_confirmation()


func _show_exit_confirmation() -> void:
	if _exit_requested or _exit_confirmation_open:
		return
	_exit_confirmation_open = true
	exit_confirm_overlay.visible = true
	feedback_label.text = ""
	_set_lobby_input_disabled(true)
	print("WARFIRE_EXIT_CONFIRM_OPEN")


func _cancel_exit_confirmation() -> void:
	if not _exit_confirmation_open:
		return
	_exit_confirmation_open = false
	exit_confirm_overlay.visible = false
	_set_lobby_input_disabled(false)
	print("WARFIRE_EXIT_CONFIRM_CANCELLED")


func _on_cancel_exit_pressed() -> void:
	_cancel_exit_confirmation()


func _on_confirm_exit_pressed() -> void:
	if _exit_requested or not _exit_confirmation_open:
		return
	var action := exit_action_for(OS.get_name(), OS.is_debug_build())
	if action == "disabled":
		_cancel_exit_confirmation()
		feedback_label.text = EXIT_FAILED_TEXT
		return
	_exit_requested = true
	_exit_confirmation_open = false
	exit_confirm_overlay.visible = false
	_set_lobby_input_disabled(true)
	print("WARFIRE_EXIT_CONFIRM_ACCEPTED")
	print("Warfire app exit requested")
	if action == "kill":
		# Debug QA only: iOS Release hides the button behind an explicit platform policy.
		var kill_result := OS.kill(OS.get_process_id())
		print("Warfire iOS app exit kill result: %s" % kill_result)
		if kill_result != OK:
			_exit_requested = false
			_set_lobby_input_disabled(false)
			feedback_label.text = EXIT_FAILED_TEXT
		return
	get_tree().quit()


func _set_lobby_input_disabled(disabled: bool) -> void:
	enter_button.disabled = disabled or _entering_battle
	exit_app_button.disabled = disabled
	for button in difficulty_buttons.values():
		(button as Button).disabled = disabled


func _notification(what: int) -> void:
	if what == NOTIFICATION_WM_GO_BACK_REQUEST and _exit_confirmation_open:
		_cancel_exit_confirmation()


func _unhandled_input(event: InputEvent) -> void:
	if _exit_confirmation_open and event.is_action_pressed("ui_cancel"):
		_cancel_exit_confirmation()
		get_viewport().set_input_as_handled()


func _apply_safe_area_layout() -> void:
	var insets: Dictionary = {
		"left": 0.0,
		"top": 0.0,
		"right": 0.0,
		"bottom": 0.0,
	}
	if OS.has_feature("mobile"):
		insets = SafeArea.display_insets(size)
	safe_area.add_theme_constant_override("margin_left", BASE_MARGIN_HORIZONTAL + int(round(float(insets.get("left", 0.0)))))
	safe_area.add_theme_constant_override("margin_top", BASE_MARGIN_VERTICAL + int(round(float(insets.get("top", 0.0)))))
	safe_area.add_theme_constant_override("margin_right", BASE_MARGIN_HORIZONTAL + int(round(float(insets.get("right", 0.0)))))
	safe_area.add_theme_constant_override("margin_bottom", BASE_MARGIN_VERTICAL + int(round(float(insets.get("bottom", 0.0)))))
	exit_confirm_safe_area.add_theme_constant_override("margin_left", BASE_MARGIN_HORIZONTAL + int(round(float(insets.get("left", 0.0)))))
	exit_confirm_safe_area.add_theme_constant_override("margin_top", BASE_MARGIN_VERTICAL + int(round(float(insets.get("top", 0.0)))))
	exit_confirm_safe_area.add_theme_constant_override("margin_right", BASE_MARGIN_HORIZONTAL + int(round(float(insets.get("right", 0.0)))))
	exit_confirm_safe_area.add_theme_constant_override("margin_bottom", BASE_MARGIN_VERTICAL + int(round(float(insets.get("bottom", 0.0)))))
	if OS.has_feature("mobile") and not _safe_area_reported:
		_safe_area_reported = true
		print("WARFIRE_SAFE_AREA scene=Boot viewport=%s window=%s safe=%s insets=%s" % [
			size,
			DisplayServer.window_get_size(),
			DisplayServer.get_display_safe_area(),
			insets,
		])
