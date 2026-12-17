class_name WarfireActionDrawer
extends Control

signal item_selected(item: Dictionary)
signal closed

const UiTokens = preload("res://scripts/ui/ui_tokens.gd")
const UiTheme = preload("res://scripts/ui/ui_theme.gd")
const UiComponents = preload("res://scripts/ui/ui_components.gd")
const UiEffects = preload("res://scripts/ui/ui_effects.gd")

var panel: PanelContainer
var header_title_label: Label
var header_subtitle_label: Label
var close_button: Button
var item_scroll: ScrollContainer
var items_box: VBoxContainer
var hint_label: Label
var _compact_layout := false


func _ready() -> void:
	theme = UiTheme.build_theme()
	mouse_filter = Control.MOUSE_FILTER_STOP
	set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	visible = false
	var scrim := ColorRect.new()
	scrim.name = "ActionDrawerScrim"
	scrim.color = UiTokens.COLOR_OVERLAY_SCRIM
	scrim.mouse_filter = Control.MOUSE_FILTER_STOP
	scrim.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	add_child(scrim)

	panel = UiComponents.make_plain_panel("dialog")
	panel.name = "ActionDrawerPanel"
	panel.anchor_left = 0.0
	panel.anchor_top = 1.0
	panel.anchor_right = 1.0
	panel.anchor_bottom = 1.0
	panel.offset_left = 20.0
	panel.offset_top = -460.0
	panel.offset_right = -20.0
	panel.offset_bottom = -16.0
	panel.mouse_filter = Control.MOUSE_FILTER_STOP
	add_child(panel)
	var margin := UiComponents.make_margin(18, 12, 18, 12)
	panel.add_child(margin)
	var box := VBoxContainer.new()
	box.add_theme_constant_override("separation", UiTokens.SPACE_SM)
	margin.add_child(box)

	var header := HBoxContainer.new()
	header.add_theme_constant_override("separation", UiTokens.SPACE_SM)
	box.add_child(header)
	var header_icon := UiComponents.make_icon(UiTokens.ICON_UI_MORE, 24.0, UiTokens.COLOR_BRASS_BRIGHT)
	header_icon.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	header.add_child(header_icon)
	var title_box := VBoxContainer.new()
	title_box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	title_box.add_theme_constant_override("separation", 0)
	header.add_child(title_box)
	header_title_label = UiComponents.make_label("指挥面板", "title", 24)
	header_title_label.name = "DrawerTitle"
	header_title_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	title_box.add_child(header_title_label)
	header_subtitle_label = UiComponents.make_label("", "caption", 14)
	header_subtitle_label.name = "DrawerSubtitle"
	header_subtitle_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	header_subtitle_label.add_theme_color_override("font_color", UiTokens.COLOR_TEXT_SECONDARY)
	title_box.add_child(header_subtitle_label)
	close_button = UiComponents.make_icon_button(UiTokens.ICON_UI_CLOSE, "关闭指挥面板", UiTokens.ICON_BUTTON_SIZE)
	close_button.name = "DrawerCloseButton"
	close_button.pressed.connect(close_drawer)
	header.add_child(close_button)

	item_scroll = ScrollContainer.new()
	item_scroll.name = "DrawerScroll"
	item_scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	item_scroll.vertical_scroll_mode = ScrollContainer.SCROLL_MODE_AUTO
	item_scroll.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	item_scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	item_scroll.custom_minimum_size = Vector2(0.0, 210.0)
	item_scroll.follow_focus = true
	item_scroll.mouse_filter = Control.MOUSE_FILTER_STOP
	box.add_child(item_scroll)
	items_box = VBoxContainer.new()
	items_box.name = "DrawerItems"
	items_box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	items_box.add_theme_constant_override("separation", UiTokens.SPACE_XS)
	item_scroll.add_child(items_box)

	hint_label = UiComponents.make_label("点击卡片执行 · 返回/关闭不改变当前选择", "muted", 13)
	hint_label.name = "DrawerHint"
	hint_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	box.add_child(hint_label)


func apply_safe_area(left: float, _top: float, right: float, bottom: float, compact_layout: bool) -> void:
	_compact_layout = compact_layout
	if panel == null:
		return
	panel.offset_left = 20.0 + left
	panel.offset_right = -20.0 - right
	panel.offset_bottom = -16.0 - bottom
	panel.offset_top = (-390.0 if compact_layout else -460.0) - bottom


func open_drawer(title: String, subtitle: String, items: Array) -> void:
	header_title_label.text = title
	header_subtitle_label.text = subtitle
	header_subtitle_label.visible = not subtitle.is_empty()
	for child in items_box.get_children():
		items_box.remove_child(child)
		child.queue_free()
	var last_section := ""
	for raw_item in items:
		if not raw_item is Dictionary:
			continue
		var item := raw_item as Dictionary
		var section := str(item.get("section", ""))
		if not section.is_empty() and section != last_section:
			var section_label := UiComponents.make_label(section, "accent", 15)
			section_label.name = "DrawerSection"
			items_box.add_child(section_label)
			last_section = section
		items_box.add_child(_make_card(item))
	visible = true
	item_scroll.scroll_vertical = 0
	UiEffects.fade_in(panel, 0.16, 0.0)
	if close_button != null:
		close_button.grab_focus()


func close_drawer() -> void:
	if not visible:
		return
	visible = false
	closed.emit()


func is_open() -> bool:
	return visible


func _make_card(item: Dictionary) -> Button:
	var enabled := bool(item.get("enabled", true))
	var button := UiComponents.make_button("", "secondary", 16)
	button.custom_minimum_size = Vector2(0.0, 72.0 if _compact_layout else 80.0)
	button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	button.disabled = not enabled
	var detail_text := str(item.get("detail", ""))
	var reason_text := str(item.get("reason", "")) if not enabled else ""
	button.tooltip_text = reason_text if not reason_text.is_empty() else detail_text
	var content := HBoxContainer.new()
	content.mouse_filter = Control.MOUSE_FILTER_IGNORE
	content.add_theme_constant_override("separation", UiTokens.SPACE_SM)
	content.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	content.offset_left = 12.0
	content.offset_top = 6.0
	content.offset_right = -12.0
	content.offset_bottom = -6.0
	button.add_child(content)
	var icon_id := str(item.get("icon", UiTokens.ICON_UI_MORE))
	var tone := UiTokens.COLOR_BRASS_BRIGHT if enabled else UiTokens.COLOR_TEXT_MUTED
	var icon := UiComponents.make_icon(icon_id, 24.0, tone)
	icon.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	content.add_child(icon)
	var text_box := VBoxContainer.new()
	text_box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	text_box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	text_box.add_theme_constant_override("separation", 1)
	content.add_child(text_box)
	var title_row := HBoxContainer.new()
	title_row.mouse_filter = Control.MOUSE_FILTER_IGNORE
	title_row.add_theme_constant_override("separation", UiTokens.SPACE_SM)
	text_box.add_child(title_row)
	var title_label := UiComponents.make_label(str(item.get("title", "")), "label", 17)
	title_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	title_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	title_label.add_theme_color_override("font_color", UiTokens.COLOR_TEXT_PRIMARY if enabled else UiTokens.COLOR_TEXT_MUTED)
	title_row.add_child(title_label)
	var meta_text := str(item.get("meta", ""))
	if not meta_text.is_empty():
		var meta_label := UiComponents.make_label(meta_text, "caption", 14)
		meta_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
		meta_label.add_theme_color_override("font_color", UiTokens.COLOR_BRASS_BRIGHT if enabled else UiTokens.COLOR_TEXT_MUTED)
		title_row.add_child(meta_label)
	if not detail_text.is_empty():
		var detail_label := UiComponents.make_label(detail_text, "caption", 14)
		detail_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		detail_label.max_lines_visible = 2
		detail_label.add_theme_color_override("font_color", UiTokens.COLOR_TEXT_SECONDARY if enabled else UiTokens.COLOR_TEXT_MUTED)
		text_box.add_child(detail_label)
	if not reason_text.is_empty():
		var reason_label := UiComponents.make_label(reason_text, "caption", 14)
		reason_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		reason_label.add_theme_color_override("font_color", UiTokens.COLOR_STATE_WARNING)
		text_box.add_child(reason_label)
	button.pressed.connect(func() -> void:
		close_drawer()
		item_selected.emit(item)
	)
	return button
