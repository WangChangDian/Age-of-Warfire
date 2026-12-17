class_name WarfireUiComponents
extends RefCounted

const Tokens = preload("res://scripts/ui/ui_tokens.gd")
const ThemeBuilder = preload("res://scripts/ui/ui_theme.gd")
const Effects = preload("res://scripts/ui/ui_effects.gd")


static func make_button(text: String, variant: String = "secondary", font_size: int = Tokens.FONT_SIZE_BODY) -> Button:
	var button := Button.new()
	button.text = text
	button.mouse_filter = Control.MOUSE_FILTER_STOP
	ThemeBuilder.apply_button_variant(button, variant, font_size)
	if variant == "primary":
		button.custom_minimum_size = Vector2(button.custom_minimum_size.x, Tokens.PRIMARY_BUTTON_MIN_HEIGHT)
	elif variant == "icon":
		button.custom_minimum_size = Vector2(Tokens.ICON_BUTTON_SIZE, Tokens.ICON_BUTTON_SIZE)
	else:
		button.custom_minimum_size = Vector2(button.custom_minimum_size.x, Tokens.BUTTON_MIN_HEIGHT)
	button.button_down.connect(Effects.button_press.bind(button))
	button.button_up.connect(Effects.button_release.bind(button))
	return button


static func make_toggle_button(text: String, font_size: int = Tokens.FONT_SIZE_BODY) -> Button:
	var button := make_button(text, "toggle", font_size)
	button.toggle_mode = true
	return button


static func make_icon_button(icon_id: String, tooltip_text: String = "", button_size: float = Tokens.ICON_BUTTON_SIZE) -> Button:
	var button := Button.new()
	button.text = ""
	button.mouse_filter = Control.MOUSE_FILTER_STOP
	button.custom_minimum_size = Vector2(button_size, button_size)
	ThemeBuilder.apply_button_variant(button, "icon", Tokens.FONT_SIZE_BODY)
	button.tooltip_text = tooltip_text if not tooltip_text.is_empty() else icon_id
	var centering := CenterContainer.new()
	centering.mouse_filter = Control.MOUSE_FILTER_IGNORE
	button.add_child(centering)
	centering.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	var icon := make_icon(icon_id, clampf(button_size * 0.5, 16.0, 28.0), Tokens.COLOR_TEXT_PRIMARY)
	centering.add_child(icon)
	return button


static func make_icon_text_button(icon_id: String, text: String, variant: String = "ghost", font_size: int = Tokens.FONT_SIZE_BODY, minimum_width: float = 140.0) -> Button:
	var button := make_button("", variant, font_size)
	button.custom_minimum_size = Vector2(maxf(minimum_width, Tokens.BUTTON_MIN_HEIGHT), Tokens.BUTTON_MIN_HEIGHT)
	var content := HBoxContainer.new()
	content.name = "ButtonContent"
	content.mouse_filter = Control.MOUSE_FILTER_IGNORE
	content.alignment = BoxContainer.ALIGNMENT_CENTER
	content.add_theme_constant_override("separation", Tokens.SPACE_SM)
	button.add_child(content)
	content.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	var icon := make_icon(icon_id, 20.0, Tokens.COLOR_TEXT_SECONDARY)
	content.add_child(icon)
	var label := make_label(text, "label", font_size)
	label.name = "ButtonLabel"
	label.mouse_filter = Control.MOUSE_FILTER_IGNORE
	content.add_child(label)
	return button


static func set_button_label_text(button: Button, text: String) -> void:
	if button == null:
		return
	var label := button.get_node_or_null("ButtonContent/ButtonLabel") as Label
	if label != null:
		label.text = text


static func set_button_content_alpha(button: Button, alpha: float) -> void:
	if button == null:
		return
	var content := button.get_node_or_null("ButtonContent") as Control
	if content != null:
		content.modulate.a = clampf(alpha, 0.0, 1.0)


static func make_panel(variant: String = "panel") -> PanelContainer:
	var panel := PanelContainer.new()
	panel.mouse_filter = Control.MOUSE_FILTER_STOP
	ThemeBuilder.apply_panel_variant(panel, variant)
	return panel


static func make_plain_panel(variant: String = "card") -> PanelContainer:
	var panel := PanelContainer.new()
	panel.mouse_filter = Control.MOUSE_FILTER_STOP
	var style := ThemeBuilder.panel_style(variant)
	style.content_margin_left = 0.0
	style.content_margin_right = 0.0
	style.content_margin_top = 0.0
	style.content_margin_bottom = 0.0
	panel.add_theme_stylebox_override("panel", style)
	return panel


static func make_card(raised: bool = false) -> PanelContainer:
	return make_panel("card_raised" if raised else "card")


static func make_margin(left: int, top: int, right: int, bottom: int) -> MarginContainer:
	var margin := MarginContainer.new()
	margin.add_theme_constant_override("margin_left", left)
	margin.add_theme_constant_override("margin_top", top)
	margin.add_theme_constant_override("margin_right", right)
	margin.add_theme_constant_override("margin_bottom", bottom)
	return margin


static func make_label(text: String, role: String = "body", override_size: int = -1) -> Label:
	var label := Label.new()
	label.text = text
	label.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	ThemeBuilder.apply_label_role(label, role, override_size)
	return label


static func make_tabs(titles: Array, initial_index: int = 0) -> Dictionary:
	var bar := HBoxContainer.new()
	bar.name = "UiTabBar"
	bar.add_theme_constant_override("separation", Tokens.SPACE_SM)
	var group := ButtonGroup.new()
	var buttons: Array[Button] = []
	var selected := clampi(initial_index, 0, maxi(0, titles.size() - 1))
	for index in range(titles.size()):
		var button := make_toggle_button(str(titles[index]))
		button.name = "Tab%dButton" % index
		button.button_group = group
		button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		button.set_pressed_no_signal(index == selected)
		bar.add_child(button)
		buttons.append(button)
	return {"root": bar, "group": group, "buttons": buttons}


static func make_badge(text: String, tone: String = "neutral") -> PanelContainer:
	var badge := PanelContainer.new()
	badge.mouse_filter = Control.MOUSE_FILTER_IGNORE
	badge.set_meta("tone", tone)
	apply_badge_style(badge, tone)
	var label := make_label(text, "caption", Tokens.FONT_SIZE_CAPTION)
	label.name = "BadgeLabel"
	label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	label.autowrap_mode = TextServer.AUTOWRAP_OFF
	badge.add_child(label)
	return badge


static func apply_badge_style(badge: PanelContainer, tone: String = "neutral") -> void:
	var tone_color := Tokens.tone_color(tone)
	var background := tone_color.darkened(0.70)
	if tone == "neutral":
		background = Tokens.COLOR_SURFACE_BASE
	badge.set_meta("tone", tone)
	badge.add_theme_stylebox_override("panel", ThemeBuilder.make_stylebox(background, tone_color, Tokens.BORDER_THIN, Tokens.RADIUS_PILL, Tokens.SPACE_SM, Tokens.SPACE_XS))


static func set_badge_text(badge: PanelContainer, text: String, tone: String = "") -> void:
	if not tone.is_empty():
		apply_badge_style(badge, tone)
	var label := badge.get_node_or_null("BadgeLabel") as Label
	if label != null:
		label.text = text


static func make_input(placeholder: String = "") -> LineEdit:
	var input := LineEdit.new()
	input.placeholder_text = placeholder
	input.mouse_filter = Control.MOUSE_FILTER_STOP
	ThemeBuilder.apply_input_style(input)
	return input


static func make_progress_bar(value: float = 0.0, show_percentage: bool = false) -> ProgressBar:
	var progress := ProgressBar.new()
	progress.min_value = 0.0
	progress.max_value = 100.0
	progress.value = clampf(value, 0.0, 100.0)
	progress.show_percentage = show_percentage
	ThemeBuilder.apply_progress_style(progress)
	return progress


static func make_slider(min_value: float = 0.0, max_value: float = 1.0, step: float = 0.05, value: float = 1.0) -> HSlider:
	var slider := HSlider.new()
	slider.min_value = min_value
	slider.max_value = maxf(min_value + 0.0001, max_value)
	slider.step = maxf(0.0001, step)
	slider.value = clampf(value, slider.min_value, slider.max_value)
	slider.mouse_filter = Control.MOUSE_FILTER_STOP
	ThemeBuilder.apply_slider_style(slider)
	return slider


static func make_dialog(title: String, message: String, confirm_text: String = "确定退出", cancel_text: String = "取消", confirm_variant: String = "primary") -> Dictionary:
	var overlay := ColorRect.new()
	overlay.name = "UiDialogOverlay"
	overlay.color = Tokens.COLOR_OVERLAY_SCRIM
	overlay.mouse_filter = Control.MOUSE_FILTER_STOP
	overlay.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	overlay.visible = false

	var safe := MarginContainer.new()
	safe.name = "SafeArea"
	safe.mouse_filter = Control.MOUSE_FILTER_IGNORE
	safe.add_theme_constant_override("margin_left", Tokens.SPACE_XXL)
	safe.add_theme_constant_override("margin_top", Tokens.SPACE_LG)
	safe.add_theme_constant_override("margin_right", Tokens.SPACE_XXL)
	safe.add_theme_constant_override("margin_bottom", Tokens.SPACE_LG)
	overlay.add_child(safe)
	safe.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)

	var center := CenterContainer.new()
	center.mouse_filter = Control.MOUSE_FILTER_IGNORE
	safe.add_child(center)

	var panel := make_panel("dialog")
	panel.custom_minimum_size = Vector2(480.0, 0.0)
	center.add_child(panel)

	var content := VBoxContainer.new()
	content.add_theme_constant_override("separation", Tokens.SPACE_MD)
	panel.add_child(content)

	var title_label := make_label(title, "title", 30)
	title_label.name = "DialogTitle"
	title_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	content.add_child(title_label)

	var message_label := make_label(message, "body")
	message_label.name = "DialogMessage"
	message_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	ThemeBuilder.apply_label_role(message_label, "body", Tokens.FONT_SIZE_BODY)
	message_label.add_theme_color_override("font_color", Tokens.COLOR_TEXT_SECONDARY)
	content.add_child(message_label)

	var buttons := HBoxContainer.new()
	buttons.alignment = BoxContainer.ALIGNMENT_END
	buttons.add_theme_constant_override("separation", Tokens.SPACE_MD)
	content.add_child(buttons)

	var cancel_button: Button = null
	if not cancel_text.is_empty():
		cancel_button = make_button(cancel_text, "secondary", Tokens.FONT_SIZE_BODY)
		cancel_button.custom_minimum_size = Vector2(140.0, Tokens.BUTTON_MIN_HEIGHT)
		buttons.add_child(cancel_button)

	var confirm_button := make_button(confirm_text, confirm_variant, Tokens.FONT_SIZE_BODY)
	confirm_button.custom_minimum_size = Vector2(160.0, Tokens.BUTTON_MIN_HEIGHT)
	buttons.add_child(confirm_button)

	return {
		"overlay": overlay,
		"safe_area": safe,
		"center": center,
		"panel": panel,
		"content": content,
		"title_label": title_label,
		"message_label": message_label,
		"buttons": buttons,
		"cancel_button": cancel_button,
		"confirm_button": confirm_button,
	}


static func make_toast(text: String, tone: String = "info") -> PanelContainer:
	var toast := make_panel("toast")
	toast.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var tone_color := Tokens.tone_color(tone)
	toast.add_theme_stylebox_override("panel", ThemeBuilder.make_stylebox(Tokens.COLOR_PANEL_RAISED, tone_color, Tokens.BORDER_THIN, Tokens.RADIUS_MEDIUM, Tokens.SPACE_LG, Tokens.SPACE_MD, Tokens.SHADOW_SMALL_SIZE, Tokens.SHADOW_OFFSET_SMALL))
	var label := make_label(text, "body")
	label.name = "ToastLabel"
	label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	toast.add_child(label)
	return toast


static func apply_tooltip(control: Control, text: String) -> void:
	control.tooltip_text = text


static func make_icon(icon_id: String, pixel_size: float = 24.0, color: Color = Tokens.COLOR_TEXT_PRIMARY) -> WarfireUiIcon:
	var icon := WarfireUiIcon.new()
	return icon.configure(icon_id, pixel_size, color)


static func icon_id_for_resource(resource_id: String) -> String:
	match resource_id:
		"resource.food":
			return Tokens.ICON_RESOURCE_FOOD
		"resource.wood":
			return Tokens.ICON_RESOURCE_WOOD
		"resource.gold":
			return Tokens.ICON_RESOURCE_GOLD
		_:
			return Tokens.ICON_UI_WARNING
