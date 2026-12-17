extends SceneTree

const Tokens = preload("res://scripts/ui/ui_tokens.gd")
const ThemeBuilder = preload("res://scripts/ui/ui_theme.gd")
const Components = preload("res://scripts/ui/ui_components.gd")
const BootScript = preload("res://scripts/boot/Boot.gd")
const Effects = preload("res://scripts/ui/ui_effects.gd")
const AudioManager = preload("res://scripts/audio/audio_manager.gd")
const DrawerScript = preload("res://scripts/ui/action_drawer.gd")

var checks: int = 0
var failures: Array[String] = []


func _initialize() -> void:
	call_deferred("_run")


func _run() -> void:
	_test_tokens()
	_test_contrast()
	_test_theme()
	await _test_components()
	_test_existing_scene_contracts()
	_finish()


func _test_tokens() -> void:
	var required_colors := [
		"bg.deep", "bg.base", "panel.base", "panel.raised", "surface.base", "surface.hover",
		"surface.pressed", "surface.disabled", "border.subtle", "border.strong", "brass.base",
		"brass.bright", "brass.dark", "text.primary", "text.secondary", "text.muted", "text.inverse",
		"faction.ally", "faction.enemy", "faction.neutral", "state.success", "state.warning",
		"state.danger", "state.info", "overlay.scrim", "focus.ring",
	]
	for token_name in required_colors:
		_check(Tokens.COLOR_TOKENS.has(token_name), "color token exists: %s" % token_name)
		_check(Tokens.COLOR_TOKENS.get(token_name) is Color, "color token is Color: %s" % token_name)
	for role in ["display", "title", "section", "body", "label", "caption", "metric", "min"]:
		_check(Tokens.FONT_SIZE_TOKENS.has(role), "font size token exists: %s" % role)
	_check(Tokens.FONT_SIZE_MIN >= 13, "font minimum stays readable (>=13)")
	_check(Tokens.SPACING_TOKENS.has("md") and int(Tokens.SPACING_TOKENS["md"]) == 12, "spacing token md=12")
	_check(Tokens.RADIUS_TOKENS.has("md") and Tokens.RADIUS_TOKENS.has("lg"), "radius tokens exist")
	_check(Tokens.BORDER_TOKENS.has("thin") and Tokens.BORDER_TOKENS.has("strong"), "border tokens exist")
	_check(Tokens.TOUCH_MIN_SIZE >= Tokens.TOUCH_MIN_ANDROID_DP, "touch minimum covers Android 48dp")
	_check(Tokens.TOUCH_MIN_SIZE >= Tokens.TOUCH_MIN_IOS_PT, "touch minimum covers iOS 44pt")
	_check(Tokens.BUTTON_MIN_HEIGHT >= 48 and Tokens.INPUT_MIN_HEIGHT >= 48, "controls meet minimum touch height")
	_check(Tokens.ICON_BUTTON_SIZE >= 48, "icon button meets minimum touch size")
	for variant in ["primary", "secondary", "ghost", "danger", "toggle", "icon"]:
		_check(variant in Tokens.BUTTON_VARIANTS, "button variant registered: %s" % variant)
	var required_icons := [
		"resource.food", "resource.wood", "resource.gold", "status.population", "status.age",
		"command.build", "command.train", "command.research", "command.attack", "command.stop",
		"command.formation", "ui.settings", "ui.back", "ui.close", "ui.warning",
	]
	for icon_id in required_icons:
		_check(Tokens.is_known_icon(icon_id), "named icon id registered: %s" % icon_id)
	_check(Tokens.normalize_icon_id("gather") == Tokens.ICON_COMMAND_GATHER, "icon alias resolves")
	_check(Tokens.normalize_icon_id("unknown.icon") == Tokens.ICON_UI_WARNING, "unknown icon fails closed to warning")


func _test_contrast() -> void:
	_check(_contrast(Tokens.COLOR_TEXT_PRIMARY, Tokens.COLOR_PANEL_BASE) >= 4.5, "primary text contrast on panel >=4.5")
	_check(_contrast(Tokens.COLOR_TEXT_SECONDARY, Tokens.COLOR_PANEL_BASE) >= 4.5, "secondary text contrast on panel >=4.5")
	_check(_contrast(Tokens.COLOR_TEXT_MUTED, Tokens.COLOR_PANEL_BASE) >= 4.5, "muted text contrast on panel >=4.5")
	_check(_contrast(Tokens.COLOR_TEXT_PRIMARY, Tokens.COLOR_SURFACE_BASE) >= 4.5, "primary text contrast on surface >=4.5")
	_check(_contrast(Tokens.COLOR_TEXT_INVERSE, Tokens.COLOR_BRASS_BASE) >= 4.5, "inverse text on brass >=4.5")
	_check(_contrast(Tokens.COLOR_TEXT_INVERSE, Tokens.COLOR_BRASS_BRIGHT) >= 4.5, "inverse text on bright brass >=4.5")
	for tone_color in [Tokens.COLOR_STATE_SUCCESS, Tokens.COLOR_STATE_WARNING, Tokens.COLOR_STATE_DANGER, Tokens.COLOR_STATE_INFO]:
		_check(_contrast(tone_color, Tokens.COLOR_PANEL_BASE) >= 4.5, "semantic tone contrast on panel >=4.5")
	for faction_color in [Tokens.COLOR_FACTION_ALLY, Tokens.COLOR_FACTION_ENEMY, Tokens.COLOR_FACTION_NEUTRAL]:
		_check(_contrast(faction_color, Tokens.COLOR_PANEL_BASE) >= 3.0, "faction marker contrast on panel >=3.0")


func _test_theme() -> void:
	var built := ThemeBuilder.build_theme()
	_check(built != null, "shared theme builds")
	_check(built.default_font != null, "theme has Warfire font")
	_check(built.default_font_size == Tokens.FONT_SIZE_BODY, "theme default font size uses token")
	for state in ["normal", "hover", "pressed", "disabled", "focus"]:
		_check(built.get_stylebox(state, "Button") is StyleBoxFlat, "theme button style exists: %s" % state)
	_check(built.get_color("font_color", "Label") == Tokens.COLOR_TEXT_PRIMARY, "theme label color uses token")
	_check(built.get_stylebox("panel", "PanelContainer") is StyleBoxFlat, "theme panel style exists")
	_check(built.get_stylebox("normal", "LineEdit") is StyleBoxFlat, "theme input style exists")
	_check(built.get_stylebox("fill", "ProgressBar") is StyleBoxFlat, "theme progress fill exists")


func _test_components() -> void:
	AudioManager.apply_settings(AudioManager.default_settings())
	var host := Control.new()
	host.size = Vector2(800, 600)
	root.add_child(host)

	for variant in ["primary", "secondary", "ghost", "danger", "toggle", "icon"]:
		var button: Button = Components.make_button("测试%s" % variant, variant, Tokens.FONT_SIZE_BODY)
		host.add_child(button)
		_check(button.text == "测试%s" % variant, "button builder text: %s" % variant)
		_check(button.custom_minimum_size.y >= Tokens.BUTTON_MIN_HEIGHT, "button min touch height: %s" % variant)
		_check(button.focus_mode == Control.FOCUS_ALL, "button exposes focus: %s" % variant)
		for state in ["normal", "hover", "pressed", "disabled", "focus"]:
			_check(button.get_theme_stylebox(state) is StyleBoxFlat, "button style %s/%s" % [variant, state])
		_check(button.get_theme_color("font_color") is Color, "button font color: %s" % variant)
		if variant == "toggle":
			_check(button.toggle_mode, "toggle variant is toggle_mode")

	var icon_button: Button = Components.make_icon_button(Tokens.ICON_UI_SETTINGS, "设置")
	host.add_child(icon_button)
	_check(icon_button.custom_minimum_size.x >= 48.0 and icon_button.custom_minimum_size.y >= 48.0, "icon button has 48px hit area")
	_check(icon_button.tooltip_text == "设置", "icon button carries tooltip")
	_check(icon_button.get_child_count() == 1, "icon button contains vector icon child")
	var icon_child: Node = icon_button.get_child(0).get_child(0)
	_check(icon_child != null and icon_child.get("icon_id") == Tokens.ICON_UI_SETTINGS, "icon button uses named icon id")

	var panel: PanelContainer = Components.make_panel("panel")
	host.add_child(panel)
	_check(panel.get_theme_stylebox("panel") is StyleBoxFlat, "panel builder applies style")
	var card: PanelContainer = Components.make_card(false)
	var raised_card: PanelContainer = Components.make_card(true)
	host.add_child(card)
	host.add_child(raised_card)
	_check(card.get_theme_stylebox("panel") is StyleBoxFlat, "card builder applies style")
	_check(raised_card.get_theme_stylebox("panel") is StyleBoxFlat, "raised card builder applies style")
	var plain_card: PanelContainer = Components.make_plain_panel("card")
	host.add_child(plain_card)
	var plain_style := plain_card.get_theme_stylebox("panel") as StyleBoxFlat
	_check(plain_style != null and plain_style.content_margin_left == 0.0 and plain_style.content_margin_top == 0.0, "plain panel leaves spacing to explicit margins")
	var preview_script: Script = load("res://scripts/ui/map_preview.gd")
	var preview := preview_script.new() as Control
	host.add_child(preview)
	preview.call("configure", "map.warfire_grand_frontier", Vector2(72.0, 52.0))
	_check(preview.custom_minimum_size == Vector2(72.0, 52.0) and str(preview.get("map_id")) == "map.warfire_grand_frontier", "map preview configures from map id")

	var tabs: Dictionary = Components.make_tabs(["房间列表", "创建房间", "我的战绩"], 1)
	var tab_root := tabs.get("root") as HBoxContainer
	host.add_child(tab_root)
	var tab_buttons: Array = tabs.get("buttons", [])
	_check(tab_root != null and tab_buttons.size() == 3, "tab builder creates 3 tabs")
	_check((tab_buttons[1] as Button).button_pressed and not (tab_buttons[0] as Button).button_pressed, "tab builder selects initial tab")
	_check((tab_buttons[0] as Button).button_group == (tab_buttons[2] as Button).button_group, "tabs share ButtonGroup")

	var badge: PanelContainer = Components.make_badge("已准备", "success")
	host.add_child(badge)
	_check(badge.get_node("BadgeLabel") is Label, "badge builder creates label")
	Components.set_badge_text(badge, "未准备", "warning")
	_check((badge.get_node("BadgeLabel") as Label).text == "未准备", "badge text helper updates label")
	_check(str(badge.get_meta("tone")) == "warning", "badge tone metadata updates")

	var input: LineEdit = Components.make_input("请输入昵称")
	host.add_child(input)
	_check(input.placeholder_text == "请输入昵称" and input.custom_minimum_size.y >= 48.0, "input builder applies placeholder and touch height")
	_check(input.get_theme_stylebox("focus") is StyleBoxFlat, "input has focus style")

	var slider: HSlider = Components.make_slider(0.0, 1.0, 0.05, 0.6)
	host.add_child(slider)
	_check(is_equal_approx(slider.min_value, 0.0) and is_equal_approx(slider.max_value, 1.0) and is_equal_approx(slider.step, 0.05), "slider builder applies range and step")
	_check(is_equal_approx(slider.value, 0.6) and slider.custom_minimum_size.y >= 28.0, "slider builder applies value and track height")
	_check(slider.get_theme_stylebox("slider") is StyleBoxFlat and slider.get_theme_stylebox("grabber_area") is StyleBoxFlat, "slider builder applies themed track styles")

	var progress: ProgressBar = Components.make_progress_bar(42.0, true)
	host.add_child(progress)
	_check(progress.value == 42.0 and progress.show_percentage, "progress builder applies value and percentage")
	_check(progress.get_theme_stylebox("fill") is StyleBoxFlat, "progress builder applies fill style")

	var dialog: Dictionary = Components.make_dialog("退出游戏", "确认结束 App 进程？", "确定退出", "取消", "primary")
	var overlay := dialog.get("overlay") as ColorRect
	host.add_child(overlay)
	_check(not overlay.visible and overlay.mouse_filter == Control.MOUSE_FILTER_STOP, "dialog blocks input and starts hidden")
	_check((dialog.get("title_label") as Label).text == "退出游戏", "dialog title is exact")
	_check((dialog.get("message_label") as Label).text == "确认结束 App 进程？", "dialog message is exact")
	_check((dialog.get("confirm_button") as Button).text == "确定退出", "dialog confirm button is exact")
	_check((dialog.get("cancel_button") as Button).text == "取消", "dialog cancel button is exact")
	_check((dialog.get("confirm_button") as Button).custom_minimum_size.y >= 48.0, "dialog confirm meets touch height")

	var toast: PanelContainer = Components.make_toast("命令已下达", "success")
	host.add_child(toast)
	_check((toast.get_node("ToastLabel") as Label).text == "命令已下达", "toast builder includes message")
	var tooltip_target: Button = Components.make_button("设置", "ghost")
	host.add_child(tooltip_target)
	Components.apply_tooltip(tooltip_target, "打开设置")
	_check(tooltip_target.tooltip_text == "打开设置", "tooltip helper applies text")

	var labeled_button: Button = Components.make_icon_text_button(Tokens.ICON_UI_PROFILE, "游客", "ghost", 16, 168.0)
	host.add_child(labeled_button)
	_check(labeled_button.custom_minimum_size.x >= 168.0 and labeled_button.custom_minimum_size.y >= 48.0, "icon-text button meets layout and touch minimums")
	var labeled_button_label := labeled_button.get_node("ButtonContent/ButtonLabel") as Label
	_check(labeled_button_label != null and labeled_button_label.text == "游客", "icon-text button carries label")
	Components.set_button_label_text(labeled_button, "玩家")
	_check(labeled_button_label.text == "玩家", "icon-text helper updates label")
	Components.set_button_content_alpha(labeled_button, 0.55)
	_check(is_equal_approx((labeled_button.get_node("ButtonContent") as Control).modulate.a, 0.55), "icon-text helper dims disabled content")

	var difficulty_card_script: Script = load("res://scripts/ui/difficulty_card.gd")
	var difficulty_card := difficulty_card_script.new() as Button
	host.add_child(difficulty_card)
	difficulty_card.call("configure", "normal", "标准", "标准节奏，推荐首次对局", 2)
	_check(int(difficulty_card.get("difficulty_level")) == 2, "difficulty card stores its level")
	var difficulty_bars: Array = difficulty_card.get("difficulty_bars")
	_check(difficulty_bars.size() == 3, "difficulty card draws three pips")
	var difficulty_description := difficulty_card.get("description_label") as Label
	_check(difficulty_description != null and difficulty_description.text == "标准节奏，推荐首次对局", "difficulty card shows description")
	difficulty_card.button_pressed = true
	difficulty_card.call("refresh_visual")
	_check((difficulty_bars[0] as ColorRect).color == Tokens.COLOR_BRASS_BRIGHT, "selected difficulty pips use bright brass")
	difficulty_card.call("set_compact_mode", true)
	_check(not difficulty_description.visible and difficulty_card.custom_minimum_size.y == 64.0, "compact difficulty card hides secondary description without shrinking touch target")

	for icon_id in Tokens.ICON_IDS:
		var icon: Control = Components.make_icon(icon_id, 24.0)
		host.add_child(icon)
		_check(icon.get("icon_id") == icon_id, "icon builder preserves id: %s" % icon_id)
	_check(Components.icon_id_for_resource("resource.food") == Tokens.ICON_RESOURCE_FOOD, "resource icon mapping")

	var fx_button: Button = Components.make_button("动效", "secondary")
	host.add_child(fx_button)
	_check(Effects.motion_enabled(), "micro-motion is enabled by default")
	Effects.button_press(fx_button)
	_check(fx_button.has_meta("ui_effect_tween"), "button press starts a scale feedback tween")
	Effects.button_release(fx_button)
	var fx_control := Control.new()
	host.add_child(fx_control)
	Effects.fade_in(fx_control, 0.12, 0.0)
	_check(fx_control.has_meta("ui_effect_tween") and fx_control.modulate.a < 1.0, "panel fade starts from transparent")
	var drawer = DrawerScript.new()
	host.add_child(drawer)
	drawer.open_drawer("建造", "选择卡片", [
		{"section": "建筑", "icon": Tokens.ICON_COMMAND_BUILD, "title": "住房", "meta": "木 50", "detail": "时代：第一时代 · 人口", "reason": "资源不足", "enabled": false, "action": "build", "data": "test"},
		{"section": "建筑", "icon": Tokens.ICON_COMMAND_BUILD, "title": "兵营", "meta": "木 150", "detail": "时代：第一时代 · 军事", "reason": "", "enabled": true, "action": "build", "data": "test2"},
	])
	_check(drawer.is_open() and drawer.header_title_label.text == "建造", "action drawer opens with contextual title")
	var drawer_cards: Array = drawer.items_box.find_children("*", "Button", true, false)
	_check(drawer_cards.size() == 2, "action drawer builds one card per item")
	_check(drawer.items_box.find_children("DrawerSection", "Label", true, false).size() == 1, "action drawer groups cards by section")
	_check((drawer_cards[0] as Button).disabled and (drawer_cards[0] as Button).tooltip_text == "资源不足", "disabled action card exposes its reason")
	drawer.close_drawer()
	_check(not drawer.is_open(), "action drawer closes without touching selection")

	var reduced := AudioManager.default_settings()
	reduced["reduce_motion"] = true
	AudioManager.apply_settings(reduced)
	_check(not Effects.motion_enabled(), "reduce-motion preference disables effects")
	var static_button: Button = Components.make_button("静态", "secondary")
	host.add_child(static_button)
	Effects.button_press(static_button)
	_check(static_button.scale == Vector2.ONE and not static_button.has_meta("ui_effect_tween"), "reduced motion keeps button feedback static")
	var static_fade := Control.new()
	static_fade.modulate.a = 0.2
	host.add_child(static_fade)
	Effects.fade_in(static_fade, 0.12, 0.0)
	_check(is_equal_approx(static_fade.modulate.a, 1.0) and not static_fade.has_meta("ui_effect_tween"), "reduced motion makes fades instant")
	AudioManager.apply_settings(AudioManager.default_settings())

	for _frame in range(2):
		await process_frame
	host.free()
	await process_frame


func _test_existing_scene_contracts() -> void:
	for path in [
		"res://scenes/boot/Boot.tscn",
		"res://scenes/game/Battle.tscn",
		"res://scenes/game/Replay.tscn",
		"res://scripts/boot/Boot.gd",
		"res://scripts/boot/online_lobby_panel.gd",
		"res://scripts/presentation/battle_controller.gd",
		"res://scripts/presentation/replay_controller.gd",
		"res://scripts/presentation/minimap_view.gd",
	]:
		_check(ResourceLoader.exists(path), "existing UI file remains loadable: %s" % path)
	var boot_script: Script = load("res://scripts/boot/Boot.gd")
	_check(boot_script != null and boot_script.can_instantiate(), "Boot script stays instantiable")
	_check(BootScript.should_show_exit_button("iOS", false, true) == false, "iOS Release exit button policy stays hidden")
	_check(BootScript.exit_action_for("iOS", true) == "kill", "iOS Debug exit action policy remains")
	_check(BootScript.exit_action_for("Android", false) == "quit", "Android exit action policy remains")


func _contrast(first: Color, second: Color) -> float:
	var first_luminance := _relative_luminance(first)
	var second_luminance := _relative_luminance(second)
	var lighter := maxf(first_luminance, second_luminance)
	var darker := minf(first_luminance, second_luminance)
	return (lighter + 0.05) / (darker + 0.05)


func _relative_luminance(value: Color) -> float:
	var channels := [value.r, value.g, value.b]
	var linear: Array[float] = []
	for channel in channels:
		if channel <= 0.04045:
			linear.append(channel / 12.92)
		else:
			linear.append(pow((channel + 0.055) / 1.055, 2.4))
	return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


func _check(condition: bool, message: String) -> void:
	checks += 1
	if not condition:
		failures.append(message)


func _finish() -> void:
	if failures.is_empty():
		print("UI THEME TESTS PASSED: %d checks" % checks)
		quit(0)
	else:
		for failure in failures:
			print("UI THEME TEST FAILED: %s" % failure)
		print("UI THEME TESTS FAILED: %d/%d checks failed" % [failures.size(), checks])
		quit(1)
