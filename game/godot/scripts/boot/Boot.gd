class_name WarfireBoot
extends Control

const APP_VERSION := "0.1.0"
const TITLE_TEXT := "烽火纪元"
const ENGLISH_TITLE_TEXT := "AGE OF WARFIRE"
const SUBTITLE_TEXT := "移动端 2D 即时战略 · 标准发展战"
const MODE_TEXT := "离线 AI 对局  ·  1V1 标准发展战"
const HERO_TAGLINE_TEXT := "建立经济 · 科技升级 · 军团作战"
const MODE_ONLINE_HINT_TEXT := "联机大厅 · 房间协作 · 1V1–4V4"
const SINGLE_MODE_TEXT := "单人游戏"
const ONLINE_MODE_TEXT := "联机对战"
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
const SETTINGS_TITLE_TEXT := "设置"
const SETTINGS_SUBTITLE_TEXT := "音量与界面动效立即生效；画质在进入战斗或回放后生效，关闭时自动保存。"
const SETTINGS_MASTER_TEXT := "主音量"
const SETTINGS_MUSIC_TEXT := "音乐"
const SETTINGS_SFX_TEXT := "音效"
const SETTINGS_AMBIENT_TEXT := "环境"
const SETTINGS_MUTE_TEXT := "总静音"
const SETTINGS_AUDIO_STATUS_TEXT := "当前输出："
const SETTINGS_REDUCE_MOTION_TEXT := "降低界面动效"
const SETTINGS_QUALITY_TEXT := "画质档位"
const SETTINGS_QUALITY_OPTIONS := [["low", "Low"], ["medium", "Medium"], ["high", "High"]]
const SETTINGS_BACK_TEXT := "返回"
const PROFILE_GUEST_TEXT := "游客"
const PROFILE_TOOLTIP_TEXT := "资料 / 战绩"
const FOOTER_HINT_TEXT := "拖动地图 · 双指缩放 · 编队作战"
const VERSION_TAG_TEXT := "单机垂直切片"
const SCENE_LOAD_FAILED_TEXT := "无法进入战场，请重试"
const EXIT_FAILED_TEXT := "退出失败，请使用系统手势退出"
const SESSION_CLEAR_FAILED_TEXT := "无法清理残留联机会话，请重试"
const CONTENT_LOAD_FAILED_TEXT := "内容加载失败"
const BATTLE_SCENE := "res://scenes/game/Battle.tscn"
const CONTENT_PACK_MANIFEST := "res://data/content_packs/core.base/manifest.json"

const BASE_MARGIN_HORIZONTAL := 44
const BASE_MARGIN_VERTICAL := 28
const SafeArea = preload("res://scripts/presentation/safe_area.gd")
const UiTokens = preload("res://scripts/ui/ui_tokens.gd")
const UiTheme = preload("res://scripts/ui/ui_theme.gd")
const UiComponents = preload("res://scripts/ui/ui_components.gd")
const UiEffects = preload("res://scripts/ui/ui_effects.gd")
const BackdropScript = preload("res://scripts/boot/boot_backdrop.gd")
const DifficultyCardScript = preload("res://scripts/ui/difficulty_card.gd")
const BackendSession = preload("res://scripts/network/backend_session.gd")
const AudioManager = preload("res://scripts/audio/audio_manager.gd")

@onready var safe_area: MarginContainer = $SafeArea
@onready var top_bar: HBoxContainer = $SafeArea/Root/TopBar
@onready var menu_panel: PanelContainer = $SafeArea/Root/Layout/MenuPanel
@onready var english_title_label: Label = $SafeArea/Root/Layout/Hero/BrandRow/Titles/EnglishTitleLabel
@onready var title_label: Label = $SafeArea/Root/Layout/Hero/BrandRow/Titles/TitleLabel
@onready var subtitle_label: Label = $SafeArea/Root/Layout/Hero/SubtitleLabel
@onready var mode_label: Label = $SafeArea/Root/Layout/Hero/ModeLabel
@onready var footer_hint_label: Label = $SafeArea/Root/Layout/Hero/FooterHintLabel
@onready var version_label: Label = $SafeArea/Root/Layout/Hero/VersionLabel
@onready var single_mode_button: Button = $SafeArea/Root/Layout/MenuPanel/PanelMargin/MenuBox/ModeRow/SingleModeButton
@onready var online_mode_button: Button = $SafeArea/Root/Layout/MenuPanel/PanelMargin/MenuBox/ModeRow/OnlineModeButton
@onready var mode_hint_label: Label = $SafeArea/Root/Layout/MenuPanel/PanelMargin/MenuBox/ModeHintLabel
@onready var prep_label: Label = $SafeArea/Root/Layout/MenuPanel/PanelMargin/MenuBox/PrepLabel
@onready var difficulty_heading_label: Label = $SafeArea/Root/Layout/MenuPanel/PanelMargin/MenuBox/DifficultyHeadingLabel
@onready var difficulty_row: HBoxContainer = $SafeArea/Root/Layout/MenuPanel/PanelMargin/MenuBox/DifficultyRow
@onready var difficulty_note_label: Label = $SafeArea/Root/Layout/MenuPanel/PanelMargin/MenuBox/DifficultyNoteLabel
@onready var enter_button: Button = $SafeArea/Root/Layout/MenuPanel/PanelMargin/MenuBox/EnterButton
@onready var exit_app_button: Button = $SafeArea/Root/Layout/MenuPanel/PanelMargin/MenuBox/ExitAppButton
@onready var feedback_label: Label = $SafeArea/Root/Layout/MenuPanel/PanelMargin/MenuBox/FeedbackLabel
@onready var online_lobby_overlay: WarfireOnlineLobbyPanel = $OnlineLobbyOverlay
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
var backend_client: WarfireBackendClient
var profile_entry_button: Button
var profile_entry_label: Label
var settings_button: Button
var top_version_label: Label
var settings_overlay: ColorRect
var settings_safe_area: MarginContainer
var settings_panel: PanelContainer
var settings_title_label: Label
var settings_message_label: Label
var settings_back_button: Button
var settings_content: VBoxContainer
var settings_buttons: HBoxContainer
var settings_sliders: Dictionary = {}
var settings_value_labels: Dictionary = {}
var settings_mute_toggle: Button
var settings_reduce_motion_toggle: Button
var settings_audio_status_label: Label
var settings_quality_buttons: Dictionary = {}
var _settings_quality_group: ButtonGroup
var _settings_audio: Dictionary = {}
var _suppress_settings_signals := false
var _settings_dirty := false
var _difficulty_group: ButtonGroup
var _mode_button_group: ButtonGroup
var _lobby_mode := "single"
var _entering_battle := false
var _exit_requested := false
var _exit_confirmation_open := false
var _settings_open := false
var _online_overlay_open := false
var _online_overlay_built := false
var _online_content_registry: WarfireContentRegistry
var _safe_area_reported := false
var _compact_layout := false
var _backdrop: Control


func _ready() -> void:
	# The lobby is always an active scene; user audio preferences are applied below.
	get_tree().paused = false
	AudioManager.ensure_buses()
	AudioManager.set_backgrounded(false)
	AudioManager.apply_settings()
	_build_theme()
	_build_backdrop()
	_apply_reduce_motion_preference()
	_build_lobby_chrome()
	_apply_copy_and_buttons()
	_load_settings_controls()
	WarfireUserSettings.load_settings()
	ai_difficulty = WarfireUserSettings.ai_difficulty
	if not ai_difficulty in WarfireUserSettings.VALID_AI_DIFFICULTIES:
		ai_difficulty = "normal"
	_refresh_difficulty_buttons()
	_refresh_profile_entry()
	exit_app_button.visible = _exit_button_allowed()
	exit_confirm_overlay.visible = false
	settings_overlay.visible = false
	online_lobby_overlay.visible = false
	_online_overlay_open = false
	_settings_open = false
	_apply_responsive_layout()
	_apply_safe_area_layout()
	var lobby_music_result := AudioManager.play_loop_event("audio.music.lobby", self)
	AudioManager.log_diagnostics("boot_ready", {
		"boot_lobby_music_started": bool(lobby_music_result.get("ok", false)),
		"boot_lobby_music_playing": AudioManager.is_loop_playing("audio.music.lobby"),
		"exit_visible": exit_app_button.visible,
	})
	if AudioManager.diagnostics_enabled():
		call_deferred("_run_audio_diagnostics_deferred")
	resized.connect(_on_lobby_resized)
	print("Warfire lobby ready: v%s difficulty=%s exit_visible=%s debug_build=%s" % [
		APP_VERSION,
		ai_difficulty,
		str(exit_app_button.visible),
		str(OS.is_debug_build()),
	])


func _run_audio_diagnostics_deferred() -> void:
	await AudioManager.run_playback_bootstrap_diagnostic(self)
	await AudioManager.run_master_capture_diagnostic(self, 0.35)


static func should_show_exit_button(os_name: String, is_debug: bool, debug_enabled: bool = true) -> bool:
	if os_name == "iOS":
		return is_debug and debug_enabled
	return true


static func exit_action_for(os_name: String, is_debug: bool) -> String:
	if os_name == "iOS":
		return "kill" if is_debug else "disabled"
	return "quit"


static func is_compact_viewport(viewport_size: Vector2) -> bool:
	return viewport_size.x < float(UiTokens.COMPACT_WIDTH_BREAKPOINT) or viewport_size.y < float(UiTokens.COMPACT_HEIGHT_BREAKPOINT)


func _build_theme() -> void:
	ui_theme = UiTheme.build_theme()
	theme_font = ui_theme.default_font
	theme = ui_theme


func _build_backdrop() -> void:
	var old_background := get_node_or_null("Background") as CanvasItem
	if old_background != null:
		old_background.visible = false
	var hero_backdrop := get_node_or_null("HeroBackdrop") as CanvasItem
	if hero_backdrop != null:
		hero_backdrop.visible = false
	_backdrop = BackdropScript.new()
	_backdrop.name = "Backdrop"
	add_child(_backdrop)
	move_child(_backdrop, 0)
	var top_accent := get_node_or_null("TopAccent") as ColorRect
	if top_accent != null:
		top_accent.color = UiTokens.COLOR_BRASS_BASE.darkened(0.12)
		top_accent.offset_bottom = 3.0


func _build_lobby_chrome() -> void:
	top_bar.alignment = BoxContainer.ALIGNMENT_END
	top_version_label = UiComponents.make_label("v%s" % APP_VERSION, "muted", UiTokens.FONT_SIZE_MIN)
	top_version_label.name = "TopVersionLabel"
	top_version_label.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	top_bar.add_child(top_version_label)

	profile_entry_button = UiComponents.make_icon_text_button(
		UiTokens.ICON_UI_PROFILE,
		PROFILE_GUEST_TEXT,
		"ghost",
		16,
		168.0
	)
	profile_entry_button.name = "ProfileEntryButton"
	profile_entry_label = profile_entry_button.get_node_or_null("ButtonContent/ButtonLabel") as Label
	top_bar.add_child(profile_entry_button)

	settings_button = UiComponents.make_icon_text_button(
		UiTokens.ICON_UI_SETTINGS,
		SETTINGS_TITLE_TEXT,
		"ghost",
		16,
		112.0
	)
	settings_button.name = "SettingsButton"
	top_bar.add_child(settings_button)

	_build_settings_dialog()


func _build_settings_dialog() -> void:
	var dialog := UiComponents.make_dialog(
		SETTINGS_TITLE_TEXT,
		SETTINGS_SUBTITLE_TEXT,
		SETTINGS_BACK_TEXT,
		"",
		"secondary"
	)
	settings_overlay = dialog.get("overlay") as ColorRect
	settings_safe_area = dialog.get("safe_area") as MarginContainer
	settings_panel = dialog.get("panel") as PanelContainer
	settings_title_label = dialog.get("title_label") as Label
	settings_message_label = dialog.get("message_label") as Label
	settings_back_button = dialog.get("confirm_button") as Button
	settings_content = dialog.get("content") as VBoxContainer
	settings_buttons = dialog.get("buttons") as HBoxContainer
	settings_overlay.name = "SettingsOverlay"
	settings_back_button.name = "SettingsBackButton"
	settings_title_label.name = "SettingsTitle"
	settings_message_label.name = "SettingsMessage"
	settings_panel.custom_minimum_size = Vector2(620.0, 0.0)
	if settings_buttons != null:
		settings_buttons.alignment = BoxContainer.ALIGNMENT_CENTER
	settings_back_button.custom_minimum_size = Vector2(180.0, UiTokens.BUTTON_MIN_HEIGHT)
	add_child(settings_overlay)

	var controls := VBoxContainer.new()
	controls.name = "SettingsControls"
	controls.add_theme_constant_override("separation", UiTokens.SPACE_SM)
	settings_content.add_child(controls)
	settings_content.move_child(controls, settings_buttons.get_index())
	settings_audio_status_label = UiComponents.make_label("", "caption", 15)
	settings_audio_status_label.name = "SettingsAudioStatus"
	settings_audio_status_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	controls.add_child(settings_audio_status_label)
	for entry in [["master", SETTINGS_MASTER_TEXT], ["music", SETTINGS_MUSIC_TEXT], ["sfx", SETTINGS_SFX_TEXT], ["ambient", SETTINGS_AMBIENT_TEXT]]:
		controls.add_child(_make_settings_slider_row(str(entry[0]), str(entry[1])))

	var toggles := HBoxContainer.new()
	toggles.name = "SettingsToggles"
	toggles.add_theme_constant_override("separation", UiTokens.SPACE_MD)
	controls.add_child(toggles)
	settings_mute_toggle = UiComponents.make_toggle_button(SETTINGS_MUTE_TEXT, 16)
	settings_mute_toggle.name = "SettingsMuteToggle"
	settings_mute_toggle.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	settings_mute_toggle.tooltip_text = "开启后所有声音静音；再次点击关闭"
	settings_mute_toggle.toggled.connect(_on_settings_toggle_changed)
	toggles.add_child(settings_mute_toggle)
	settings_reduce_motion_toggle = UiComponents.make_toggle_button(SETTINGS_REDUCE_MOTION_TEXT, 16)
	settings_reduce_motion_toggle.name = "SettingsReduceMotionToggle"
	settings_reduce_motion_toggle.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	settings_reduce_motion_toggle.toggled.connect(_on_settings_toggle_changed)
	toggles.add_child(settings_reduce_motion_toggle)

	var quality_row := HBoxContainer.new()
	quality_row.name = "SettingsQualityRow"
	quality_row.add_theme_constant_override("separation", UiTokens.SPACE_SM)
	controls.add_child(quality_row)
	var quality_label := UiComponents.make_label(SETTINGS_QUALITY_TEXT, "label", 16)
	quality_label.custom_minimum_size.x = 96.0
	quality_row.add_child(quality_label)
	_settings_quality_group = ButtonGroup.new()
	for option in SETTINGS_QUALITY_OPTIONS:
		var quality_key := str(option[0])
		var quality_button := UiComponents.make_toggle_button(str(option[1]), 16)
		quality_button.name = "%sQualityButton" % quality_key.capitalize()
		quality_button.button_group = _settings_quality_group
		quality_button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		quality_button.pressed.connect(_on_quality_selected.bind(quality_key))
		quality_row.add_child(quality_button)
		settings_quality_buttons[quality_key] = quality_button


func _make_settings_slider_row(key: String, label_text: String) -> HBoxContainer:
	var row := HBoxContainer.new()
	row.name = "%sSettingsRow" % key.capitalize()
	row.add_theme_constant_override("separation", UiTokens.SPACE_SM)
	var row_label := UiComponents.make_label(label_text, "label", 16)
	row_label.custom_minimum_size.x = 88.0
	row.add_child(row_label)
	var default_value := float(AudioManager.default_settings().get(key, 1.0))
	var slider := UiComponents.make_slider(0.0, 1.0, 0.05, default_value)
	slider.name = "%sSlider" % key.capitalize()
	slider.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	slider.value_changed.connect(_on_settings_volume_changed.bind(key))
	slider.drag_ended.connect(_on_settings_volume_drag_ended.bind(key))
	row.add_child(slider)
	var value_label := UiComponents.make_label("100%", "caption", 15)
	value_label.name = "%sValueLabel" % key.capitalize()
	value_label.custom_minimum_size.x = 52.0
	value_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	row.add_child(value_label)
	settings_sliders[key] = slider
	settings_value_labels[key] = value_label
	return row


func _load_settings_controls() -> void:
	_settings_audio = AudioManager.load_settings()
	_settings_dirty = false
	_suppress_settings_signals = true
	for key in settings_sliders:
		var slider := settings_sliders[key] as HSlider
		if slider == null:
			continue
		var value := clampf(float(_settings_audio.get(key, 1.0)), 0.0, 1.0)
		slider.set_value_no_signal(value)
		_refresh_settings_value_label(key, value)
	if settings_mute_toggle != null:
		settings_mute_toggle.set_pressed_no_signal(bool(_settings_audio.get("muted", false)))
	if settings_reduce_motion_toggle != null:
		settings_reduce_motion_toggle.set_pressed_no_signal(bool(_settings_audio.get("reduce_motion", false)))
	var quality := str(_settings_audio.get("quality", "high"))
	if not quality in AudioManager.QUALITY_TIERS:
		quality = "high"
	for key in settings_quality_buttons:
		var button := settings_quality_buttons[key] as Button
		if button != null:
			button.set_pressed_no_signal(str(key) == quality)
	_suppress_settings_signals = false
	_refresh_settings_audio_status()


func _refresh_settings_value_label(key: String, value: float) -> void:
	var label := settings_value_labels.get(key, null) as Label
	if label != null:
		label.text = "%d%%" % int(round(clampf(value, 0.0, 1.0) * 100.0))


func _on_settings_volume_changed(value: float, key: String) -> void:
	_refresh_settings_value_label(key, value)
	_preview_settings_from_controls()


func _on_settings_volume_drag_ended(_value_changed: bool, _key: String) -> void:
	if _settings_dirty:
		_persist_and_apply_settings()


func _on_settings_toggle_changed(_pressed: bool) -> void:
	_persist_and_apply_settings()
	_refresh_settings_audio_status()
	AudioManager.play_event("audio.ui.click", self)


func _on_quality_selected(value: String) -> void:
	for key in settings_quality_buttons:
		(settings_quality_buttons[key] as Button).set_pressed_no_signal(str(key) == value)
	_persist_and_apply_settings()
	AudioManager.play_event("audio.ui.click", self)


func _persist_and_apply_settings() -> void:
	if _suppress_settings_signals:
		return
	var settings := _collect_settings_from_controls()
	var saved := AudioManager.save_settings(settings)
	if bool(saved.get("ok", false)):
		_settings_audio = saved.get("settings", settings) as Dictionary
	else:
		_settings_audio = settings
	_settings_dirty = false
	AudioManager.apply_settings(_settings_audio)
	_apply_reduce_motion_preference()
	_refresh_settings_audio_status()


func _preview_settings_from_controls() -> void:
	if _suppress_settings_signals:
		return
	var settings := _collect_settings_from_controls()
	_settings_audio = AudioManager.apply_settings(settings)
	_settings_dirty = true
	_apply_reduce_motion_preference()
	_refresh_settings_audio_status()


func _collect_settings_from_controls() -> Dictionary:
	var settings := AudioManager.default_settings()
	for key in settings_sliders:
		settings[key] = (settings_sliders[key] as HSlider).value
	settings["muted"] = settings_mute_toggle != null and settings_mute_toggle.button_pressed
	settings["reduce_motion"] = settings_reduce_motion_toggle != null and settings_reduce_motion_toggle.button_pressed
	var quality := str(AudioManager.active_settings().get("quality", "high"))
	for key in settings_quality_buttons:
		if (settings_quality_buttons[key] as Button).button_pressed:
			quality = str(key)
	settings["quality"] = quality if quality in AudioManager.QUALITY_TIERS else "high"
	return settings


func _refresh_settings_audio_status() -> void:
	if settings_audio_status_label == null:
		return
	var master := 1.0
	var music := 1.0
	var sfx := 1.0
	var ambient := 1.0
	var labels := {"master": master, "music": music, "sfx": sfx, "ambient": ambient}
	for key in labels:
		var slider := settings_sliders.get(key, null) as HSlider
		if slider != null:
			labels[key] = clampf(slider.value, 0.0, 1.0)
	master = float(labels["master"])
	music = float(labels["music"])
	sfx = float(labels["sfx"])
	ambient = float(labels["ambient"])
	if settings_mute_toggle != null and settings_mute_toggle.button_pressed:
		settings_audio_status_label.text = SETTINGS_AUDIO_STATUS_TEXT + "已静音（再次点击“总静音”恢复）"
		settings_audio_status_label.add_theme_color_override("font_color", UiTokens.COLOR_STATE_WARNING)
	elif master <= 0.0001:
		settings_audio_status_label.text = SETTINGS_AUDIO_STATUS_TEXT + "主音量为 0%"
		settings_audio_status_label.add_theme_color_override("font_color", UiTokens.COLOR_STATE_WARNING)
	else:
		settings_audio_status_label.text = SETTINGS_AUDIO_STATUS_TEXT + "正常 · 主音量 %d%% · 音乐 %d%% · 音效 %d%% · 环境 %d%%" % [int(round(master * 100.0)), int(round(music * 100.0)), int(round(sfx * 100.0)), int(round(ambient * 100.0))]
		settings_audio_status_label.add_theme_color_override("font_color", UiTokens.COLOR_TEXT_SECONDARY)


func _apply_reduce_motion_preference() -> void:
	var reduced := AudioManager.is_reduced_motion_enabled()
	if not _settings_audio.is_empty():
		reduced = bool(_settings_audio.get("reduce_motion", reduced))
	if _backdrop != null:
		_backdrop.set("motion_enabled", not reduced)


func _apply_copy_and_buttons() -> void:
	english_title_label.text = ENGLISH_TITLE_TEXT
	title_label.text = TITLE_TEXT
	subtitle_label.text = SUBTITLE_TEXT
	mode_label.text = HERO_TAGLINE_TEXT
	mode_hint_label.text = MODE_TEXT
	prep_label.text = PREP_LABEL_TEXT
	difficulty_heading_label.text = DIFFICULTY_HEADING_TEXT
	footer_hint_label.text = FOOTER_HINT_TEXT
	version_label.text = VERSION_TAG_TEXT
	enter_button.text = ENTER_BATTLE_TEXT
	exit_app_button.text = EXIT_APP_TEXT
	single_mode_button.text = SINGLE_MODE_TEXT
	online_mode_button.text = ONLINE_MODE_TEXT
	exit_confirm_title_label.text = EXIT_CONFIRM_TITLE_TEXT
	exit_confirm_message_label.text = EXIT_CONFIRM_MESSAGE_TEXT
	cancel_exit_button.text = EXIT_CONFIRM_CANCEL_TEXT
	confirm_exit_button.text = EXIT_CONFIRM_CONFIRM_TEXT
	feedback_label.text = ""
	profile_entry_button.tooltip_text = PROFILE_TOOLTIP_TEXT
	settings_button.tooltip_text = SETTINGS_TITLE_TEXT
	exit_confirm_overlay.color = UiTokens.COLOR_OVERLAY_SCRIM

	UiTheme.apply_label_role(english_title_label, "accent", 18)
	UiTheme.apply_label_role(title_label, "display")
	UiTheme.apply_label_role(subtitle_label, "body", 20)
	UiTheme.apply_label_role(mode_label, "caption", 16)
	UiTheme.apply_label_role(mode_hint_label, "caption", 16)
	UiTheme.apply_label_role(footer_hint_label, "muted", 15)
	UiTheme.apply_label_role(version_label, "muted", 13)
	UiTheme.apply_label_role(prep_label, "accent", 15)
	UiTheme.apply_label_role(difficulty_heading_label, "section")
	UiTheme.apply_label_role(difficulty_note_label, "body", 17)
	UiTheme.apply_label_role(feedback_label, "danger", 15)
	UiTheme.apply_label_role(exit_confirm_title_label, "title", 30)
	UiTheme.apply_label_role(exit_confirm_message_label, "body", 20)
	exit_confirm_message_label.add_theme_color_override("font_color", UiTokens.COLOR_TEXT_SECONDARY)

	UiTheme.apply_panel_variant(menu_panel, "panel")
	UiTheme.apply_panel_variant(exit_confirm_panel, "dialog")
	_mode_button_group = ButtonGroup.new()
	for mode_button in [single_mode_button, online_mode_button]:
		mode_button.toggle_mode = true
		mode_button.button_group = _mode_button_group
		mode_button.custom_minimum_size = Vector2(0.0, 64.0)
		UiTheme.apply_button_variant(mode_button, "toggle", 20)
	single_mode_button.set_pressed_no_signal(true)
	online_mode_button.set_pressed_no_signal(false)
	single_mode_button.pressed.connect(_on_single_mode_pressed)
	online_mode_button.pressed.connect(_on_online_mode_pressed)

	_difficulty_group = ButtonGroup.new()
	difficulty_buttons.clear()
	difficulty_row.add_theme_constant_override("separation", UiTokens.SPACE_MD)
	for option_index in range(DIFFICULTY_OPTIONS.size()):
		var option: Array = DIFFICULTY_OPTIONS[option_index]
		var value := str(option[0])
		var card: Button = DifficultyCardScript.new()
		card.name = "%sDifficultyButton" % value.capitalize()
		card.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		difficulty_row.add_child(card)
		card.call("configure", value, str(option[1]), str(option[2]), option_index + 1)
		card.button_group = _difficulty_group
		card.pressed.connect(_set_ai_difficulty.bind(value))
		difficulty_buttons[value] = card

	UiTheme.apply_button_variant(enter_button, "primary", 24)
	enter_button.pressed.connect(_enter_battle)
	UiTheme.apply_button_variant(exit_app_button, "ghost", 16)
	exit_app_button.custom_minimum_size = Vector2(exit_app_button.custom_minimum_size.x, UiTokens.BUTTON_MIN_HEIGHT)
	exit_app_button.pressed.connect(_on_exit_app_pressed)
	UiTheme.apply_button_variant(cancel_exit_button, "secondary", 20)
	cancel_exit_button.pressed.connect(_on_cancel_exit_pressed)
	UiTheme.apply_button_variant(confirm_exit_button, "danger", 20)
	confirm_exit_button.pressed.connect(_on_confirm_exit_pressed)
	profile_entry_button.pressed.connect(_on_profile_entry_pressed)
	settings_button.pressed.connect(_on_settings_pressed)
	settings_back_button.pressed.connect(_on_settings_close_pressed)
	online_lobby_overlay.return_to_single_requested.connect(_close_online_lobby)
	online_lobby_overlay.battle_launch_requested.connect(_enter_online_battle)


func _refresh_profile_entry() -> void:
	if profile_entry_button == null:
		return
	var display_name := PROFILE_GUEST_TEXT
	var session := BackendSession.new()
	var restored: Dictionary = session.restore()
	if bool(restored.get("ok", false)) and bool(restored.get("restored", false)) and session.has_session() and not session.nickname.is_empty():
		display_name = session.nickname
	UiComponents.set_button_label_text(profile_entry_button, display_name)
	profile_entry_button.tooltip_text = PROFILE_TOOLTIP_TEXT


func _on_profile_entry_pressed() -> void:
	if _entering_battle or _exit_confirmation_open or _settings_open or _online_overlay_open:
		return
	_on_online_mode_pressed()


func _on_settings_pressed() -> void:
	if _entering_battle or _exit_confirmation_open or _online_overlay_open or _settings_open:
		return
	_load_settings_controls()
	_settings_open = true
	settings_overlay.visible = true
	UiEffects.fade_in(settings_panel, 0.14, 0.0)
	feedback_label.text = ""
	_set_lobby_input_disabled(true)
	AudioManager.play_event("audio.ui.click", self)
	print("WARFIRE_SETTINGS_OPEN")


func _on_settings_close_pressed() -> void:
	_close_settings()


func _close_settings() -> void:
	if not _settings_open:
		return
	if _settings_dirty:
		_persist_and_apply_settings()
	_settings_open = false
	settings_overlay.visible = false
	_set_lobby_input_disabled(false)
	AudioManager.play_event("audio.ui.cancel", self)
	print("WARFIRE_SETTINGS_CLOSED")


func _set_ai_difficulty(value: String) -> void:
	if _exit_confirmation_open or _online_overlay_open or _settings_open:
		return
	if not value in WarfireUserSettings.VALID_AI_DIFFICULTIES:
		return
	ai_difficulty = value
	WarfireUserSettings.save_ai_difficulty(value)
	_refresh_difficulty_buttons()
	AudioManager.play_event("audio.ui.click", self)


func _refresh_difficulty_buttons() -> void:
	for option in DIFFICULTY_OPTIONS:
		var value := str(option[0])
		var button: Button = difficulty_buttons.get(value, null)
		if button != null:
			button.set_pressed_no_signal(value == ai_difficulty)
			if button.has_method("refresh_visual"):
				button.call("refresh_visual")
			if value == ai_difficulty:
				difficulty_note_label.text = str(option[2])


func _update_mode_hint() -> void:
	if mode_hint_label != null:
		mode_hint_label.text = MODE_ONLINE_HINT_TEXT if _lobby_mode == "online" else MODE_TEXT


func _on_single_mode_pressed() -> void:
	if _entering_battle or _exit_confirmation_open or _settings_open:
		single_mode_button.set_pressed_no_signal(_lobby_mode == "single")
		online_mode_button.set_pressed_no_signal(_lobby_mode == "online")
		return
	if _online_overlay_open:
		_close_online_lobby()
		return
	AudioManager.play_event("audio.ui.click", self)
	_lobby_mode = "single"
	single_mode_button.set_pressed_no_signal(true)
	online_mode_button.set_pressed_no_signal(false)
	mode_label.text = HERO_TAGLINE_TEXT
	_update_mode_hint()


func _on_online_mode_pressed() -> void:
	if _entering_battle or _exit_confirmation_open or _settings_open:
		single_mode_button.set_pressed_no_signal(_lobby_mode == "single")
		online_mode_button.set_pressed_no_signal(_lobby_mode == "online")
		return
	AudioManager.play_event("audio.ui.click", self)
	_lobby_mode = "online"
	single_mode_button.set_pressed_no_signal(false)
	online_mode_button.set_pressed_no_signal(true)
	_update_mode_hint()
	_open_online_lobby()


func _on_lobby_resized() -> void:
	_apply_responsive_layout()
	_apply_safe_area_layout()


func _apply_responsive_layout() -> void:
	if not is_inside_tree():
		return
	var effective_size := size
	if DisplayServer.get_name() != "headless":
		var window_size := Vector2(DisplayServer.window_get_size())
		if window_size.x > 0.0 and window_size.y > 0.0:
			effective_size = window_size
	_compact_layout = is_compact_viewport(effective_size)
	var layout := get_node_or_null("SafeArea/Root/Layout") as HBoxContainer
	var panel_margin := get_node_or_null("SafeArea/Root/Layout/MenuPanel/PanelMargin") as MarginContainer
	var menu_box := get_node_or_null("SafeArea/Root/Layout/MenuPanel/PanelMargin/MenuBox") as VBoxContainer
	var crest := get_node_or_null("SafeArea/Root/Layout/Hero/BrandRow/Crest") as Control
	if layout != null:
		layout.add_theme_constant_override("separation", UiTokens.SPACE_LG if _compact_layout else 36)
	if menu_panel != null:
		menu_panel.custom_minimum_size.x = 420.0 if _compact_layout else 480.0
	if panel_margin != null:
		var horizontal := UiTokens.SPACE_LG if _compact_layout else 28
		var vertical := UiTokens.SPACE_MD if _compact_layout else 24
		var top_margin := UiTokens.SPACE_MD if _compact_layout else 26
		panel_margin.add_theme_constant_override("margin_left", horizontal)
		panel_margin.add_theme_constant_override("margin_right", horizontal)
		panel_margin.add_theme_constant_override("margin_top", top_margin)
		panel_margin.add_theme_constant_override("margin_bottom", vertical)
	if menu_box != null:
		menu_box.add_theme_constant_override("separation", 6 if _compact_layout else 12)
	if crest != null:
		crest.custom_minimum_size = Vector2(64.0, 64.0) if _compact_layout else Vector2(80.0, 80.0)
	for button in [single_mode_button, online_mode_button]:
		button.custom_minimum_size.y = 64.0
	for button in difficulty_buttons.values():
		if button.has_method("set_compact_mode"):
			button.call("set_compact_mode", _compact_layout)
		else:
			(button as Control).custom_minimum_size.y = 96.0 if _compact_layout else 116.0
	enter_button.custom_minimum_size.y = 56.0 if _compact_layout else 64.0
	prep_label.visible = not _compact_layout
	difficulty_note_label.visible = true
	footer_hint_label.visible = not _compact_layout
	version_label.visible = not _compact_layout
	mode_hint_label.custom_minimum_size.y = 20.0 if _compact_layout else 22.0
	if exit_confirm_panel != null:
		exit_confirm_panel.custom_minimum_size.x = 408.0 if _compact_layout else 480.0
	if settings_panel != null:
		settings_panel.custom_minimum_size.x = 540.0 if _compact_layout else 620.0


func _open_online_lobby() -> void:
	if _entering_battle or _exit_confirmation_open or _settings_open or _online_overlay_open:
		return
	_prepare_online_overlay()
	_online_overlay_open = true
	online_lobby_overlay.visible = true
	UiEffects.fade_in(online_lobby_overlay, 0.14, 0.0)
	_set_lobby_input_disabled(true)
	online_lobby_overlay.open_overlay()


func _prepare_online_overlay() -> void:
	if not _online_overlay_built:
		_online_content_registry = WarfireContentRegistry.new()
		var load_errors := _online_content_registry.load_pack(CONTENT_PACK_MANIFEST)
		var load_error := ""
		if not load_errors.is_empty():
			load_error = CONTENT_LOAD_FAILED_TEXT + "\n" + "\n".join(load_errors)
		online_lobby_overlay.build(ui_theme, _online_content_registry, load_error)
		_online_overlay_built = true
		_apply_safe_area_layout()
	var client := _ensure_backend_client()
	if client != null:
		online_lobby_overlay.bind_backend_client(client)


func attach_backend_client(client: WarfireBackendClient) -> void:
	backend_client = client
	if _online_overlay_built and online_lobby_overlay != null:
		online_lobby_overlay.bind_backend_client(client)


func _ensure_backend_client() -> WarfireBackendClient:
	if backend_client != null and is_instance_valid(backend_client):
		return backend_client
	backend_client = WarfireBackendClient.new()
	backend_client.name = "BackendClient"
	add_child(backend_client)
	return backend_client


func _close_online_lobby() -> void:
	if not _online_overlay_open:
		return
	_online_overlay_open = false
	_lobby_mode = "single"
	online_lobby_overlay.close_overlay()
	online_lobby_overlay.visible = false
	single_mode_button.set_pressed_no_signal(true)
	online_mode_button.set_pressed_no_signal(false)
	mode_label.text = HERO_TAGLINE_TEXT
	_update_mode_hint()
	_refresh_profile_entry()
	_set_lobby_input_disabled(false)
	print("WARFIRE_ONLINE_LOBBY_CLOSED")


func _enter_battle() -> void:
	if _entering_battle or _exit_confirmation_open or _settings_open or _online_overlay_open:
		return
	var cleared := WarfireBattleSessionConfig.clear_user_session()
	if not bool(cleared.get("ok", false)):
		feedback_label.text = SESSION_CLEAR_FAILED_TEXT
		print("WARFIRE_LOBBY_SESSION_CLEAR_FAILED error=%s" % str(cleared.get("error", "")))
		return
	_entering_battle = true
	enter_button.disabled = true
	feedback_label.text = ""
	AudioManager.play_event("audio.ui.confirm", self)
	AudioManager.stop_loop_event("audio.music.lobby")
	var error := get_tree().change_scene_to_file(BATTLE_SCENE)
	if error == OK:
		return
	_entering_battle = false
	enter_button.disabled = false
	feedback_label.text = SCENE_LOAD_FAILED_TEXT
	AudioManager.play_loop_event("audio.music.lobby", self)
	print("WARFIRE_LOBBY_ENTER_FAILED error=%d" % error)


func _enter_online_battle() -> void:
	if _entering_battle:
		return
	_entering_battle = true
	_set_lobby_input_disabled(true)
	AudioManager.play_event("audio.ui.confirm", self)
	AudioManager.stop_loop_event("audio.music.lobby")
	var error := get_tree().change_scene_to_file(BATTLE_SCENE)
	if error == OK:
		print("WARFIRE_LOBBY_ONLINE_ENTERED")
		return
	_entering_battle = false
	WarfireBattleSessionConfig.clear_user_session()
	online_lobby_overlay.notify_launch_failed(SCENE_LOAD_FAILED_TEXT)
	_set_lobby_input_disabled(true)
	AudioManager.play_loop_event("audio.music.lobby", self)
	print("WARFIRE_LOBBY_ONLINE_ENTER_FAILED error=%d" % error)


func _exit_button_allowed() -> bool:
	return should_show_exit_button(
		OS.get_name(),
		OS.is_debug_build(),
		bool(ProjectSettings.get_setting("warfire/debug_exit_button", true))
	)


func _on_exit_app_pressed() -> void:
	if _exit_requested or _exit_confirmation_open or _settings_open or _online_overlay_open:
		return
	if not exit_app_button.visible or not _exit_button_allowed():
		return
	AudioManager.play_event("audio.ui.click", self)
	_show_exit_confirmation()


func _show_exit_confirmation() -> void:
	if _exit_requested or _exit_confirmation_open or _settings_open or _online_overlay_open:
		return
	_exit_confirmation_open = true
	exit_confirm_overlay.visible = true
	feedback_label.text = ""
	_set_lobby_input_disabled(true)
	print("WARFIRE_EXIT_CONFIRM_OPEN")


func _cancel_exit_confirmation() -> void:
	if not _exit_confirmation_open:
		return
	AudioManager.play_event("audio.ui.cancel", self)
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
	AudioManager.play_event("audio.ui.confirm", self)
	AudioManager.stop_loop_event("audio.music.lobby")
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
	var locked := disabled or _online_overlay_open or _settings_open
	enter_button.disabled = locked or _entering_battle
	exit_app_button.disabled = locked
	single_mode_button.disabled = locked
	online_mode_button.disabled = locked
	for button in difficulty_buttons.values():
		(button as Button).disabled = locked
	if settings_button != null:
		settings_button.disabled = locked or _entering_battle
		UiComponents.set_button_content_alpha(settings_button, 0.55 if settings_button.disabled else 1.0)
	if profile_entry_button != null:
		profile_entry_button.disabled = locked or _entering_battle
		UiComponents.set_button_content_alpha(profile_entry_button, 0.55 if profile_entry_button.disabled else 1.0)


func _notification(what: int) -> void:
	if what == NOTIFICATION_APPLICATION_PAUSED:
		AudioManager.set_backgrounded(true)
		return
	if what == NOTIFICATION_APPLICATION_RESUMED:
		AudioManager.set_backgrounded(false)
		return
	if what == NOTIFICATION_WM_GO_BACK_REQUEST:
		if _exit_confirmation_open:
			_cancel_exit_confirmation()
		elif _settings_open:
			_close_settings()
		elif _online_overlay_open:
			_close_online_lobby()


func _unhandled_input(event: InputEvent) -> void:
	if not event.is_action_pressed("ui_cancel"):
		return
	if _exit_confirmation_open:
		_cancel_exit_confirmation()
		get_viewport().set_input_as_handled()
	elif _settings_open:
		_close_settings()
		get_viewport().set_input_as_handled()
	elif _online_overlay_open:
		_close_online_lobby()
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
	var horizontal_margin := UiTokens.SPACE_XXL if _compact_layout else BASE_MARGIN_HORIZONTAL
	var vertical_margin := UiTokens.SPACE_LG if _compact_layout else BASE_MARGIN_VERTICAL
	_apply_safe_margins(safe_area, insets, horizontal_margin, vertical_margin)
	_apply_safe_margins(exit_confirm_safe_area, insets, horizontal_margin, vertical_margin)
	if settings_safe_area != null:
		_apply_safe_margins(settings_safe_area, insets, UiTokens.SPACE_XXL, UiTokens.SPACE_LG)
	if _online_overlay_built:
		online_lobby_overlay.apply_safe_area(insets)
	if OS.has_feature("mobile") and not _safe_area_reported:
		_safe_area_reported = true
		print("WARFIRE_SAFE_AREA scene=Boot viewport=%s window=%s safe=%s insets=%s" % [
			size,
			DisplayServer.window_get_size(),
			DisplayServer.get_display_safe_area(),
			insets,
		])



func _apply_safe_margins(container: MarginContainer, insets: Dictionary, horizontal: int, vertical: int) -> void:
	container.add_theme_constant_override("margin_left", horizontal + int(round(float(insets.get("left", 0.0)))))
	container.add_theme_constant_override("margin_top", vertical + int(round(float(insets.get("top", 0.0)))))
	container.add_theme_constant_override("margin_right", horizontal + int(round(float(insets.get("right", 0.0)))))
	container.add_theme_constant_override("margin_bottom", vertical + int(round(float(insets.get("bottom", 0.0)))))
