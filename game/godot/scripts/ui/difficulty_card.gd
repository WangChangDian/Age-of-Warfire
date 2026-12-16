class_name WarfireDifficultyCard
extends Button

const Tokens = preload("res://scripts/ui/ui_tokens.gd")
const ThemeBuilder = preload("res://scripts/ui/ui_theme.gd")
const Components = preload("res://scripts/ui/ui_components.gd")

var difficulty_value: String = "normal"
var difficulty_level: int = 2
var title_label: Label
var description_label: Label
var difficulty_bars: Array[ColorRect] = []
var _column: VBoxContainer
var _content_margin: MarginContainer


func _init() -> void:
	mouse_filter = Control.MOUSE_FILTER_STOP
	focus_mode = Control.FOCUS_ALL
	toggle_mode = true
	text = ""
	custom_minimum_size = Vector2(0.0, 116.0)
	size_flags_horizontal = Control.SIZE_EXPAND_FILL


func configure(value: String, title_text: String, description_text: String, level: int) -> void:
	difficulty_value = value
	difficulty_level = clampi(level, 1, 3)
	_build_content()
	_apply_card_styles()
	tooltip_text = description_text
	title_label.text = title_text
	description_label.text = description_text
	if not toggled.is_connected(_on_toggled):
		toggled.connect(_on_toggled)
	refresh_visual()


func _build_content() -> void:
	if title_label != null:
		return
	var margin := Components.make_margin(Tokens.SPACE_MD, Tokens.SPACE_SM, Tokens.SPACE_MD, Tokens.SPACE_SM)
	margin.name = "CardContent"
	margin.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(margin)
	margin.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	_content_margin = margin
	var column := VBoxContainer.new()
	column.mouse_filter = Control.MOUSE_FILTER_IGNORE
	column.add_theme_constant_override("separation", Tokens.SPACE_SM)
	margin.add_child(column)
	_column = column
	var top_row := HBoxContainer.new()
	top_row.mouse_filter = Control.MOUSE_FILTER_IGNORE
	top_row.add_theme_constant_override("separation", Tokens.SPACE_SM)
	column.add_child(top_row)
	title_label = Components.make_label("", "label", Tokens.FONT_SIZE_BODY)
	title_label.name = "CardTitle"
	title_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	title_label.mouse_filter = Control.MOUSE_FILTER_IGNORE
	top_row.add_child(title_label)
	var bars_row := HBoxContainer.new()
	bars_row.name = "DifficultyBars"
	bars_row.mouse_filter = Control.MOUSE_FILTER_IGNORE
	bars_row.alignment = BoxContainer.ALIGNMENT_END
	bars_row.add_theme_constant_override("separation", 3)
	top_row.add_child(bars_row)
	for index in range(3):
		var bar := ColorRect.new()
		bar.custom_minimum_size = Vector2(6.0, 18.0)
		bar.mouse_filter = Control.MOUSE_FILTER_IGNORE
		bars_row.add_child(bar)
		difficulty_bars.append(bar)
	description_label = Components.make_label("", "caption", 14)
	description_label.name = "CardDescription"
	description_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	description_label.size_flags_vertical = Control.SIZE_EXPAND_FILL
	description_label.mouse_filter = Control.MOUSE_FILTER_IGNORE
	column.add_child(description_label)


func _apply_card_styles() -> void:
	add_theme_stylebox_override("normal", ThemeBuilder.make_stylebox(Tokens.COLOR_SURFACE_BASE, Tokens.COLOR_BORDER_SUBTLE, Tokens.BORDER_THIN, Tokens.RADIUS_MEDIUM, 0, 0))
	add_theme_stylebox_override("hover", ThemeBuilder.make_stylebox(Tokens.COLOR_SURFACE_HOVER, Tokens.COLOR_BRASS_BASE, Tokens.BORDER_THIN, Tokens.RADIUS_MEDIUM, 0, 0))
	add_theme_stylebox_override("pressed", ThemeBuilder.make_stylebox(Tokens.COLOR_PANEL_RAISED, Tokens.COLOR_BRASS_BRIGHT, Tokens.BORDER_STRONG, Tokens.RADIUS_MEDIUM, 0, 0))
	add_theme_stylebox_override("hover_pressed", ThemeBuilder.make_stylebox(Tokens.COLOR_SURFACE_HOVER, Tokens.COLOR_FOCUS_RING, Tokens.BORDER_STRONG, Tokens.RADIUS_MEDIUM, 0, 0))
	add_theme_stylebox_override("disabled", ThemeBuilder.make_stylebox(Tokens.COLOR_SURFACE_DISABLED, Tokens.COLOR_BORDER_SUBTLE, Tokens.BORDER_THIN, Tokens.RADIUS_MEDIUM, 0, 0))
	add_theme_stylebox_override("focus", ThemeBuilder.make_stylebox(Tokens.COLOR_TRANSPARENT, Tokens.COLOR_FOCUS_RING, Tokens.BORDER_STRONG, Tokens.RADIUS_MEDIUM, 0, 0, 0, Vector2.ZERO, false))


func refresh_visual() -> void:
	if difficulty_bars.is_empty():
		return
	var active_color := Tokens.COLOR_BRASS_BRIGHT if button_pressed else Tokens.COLOR_BRASS_BASE
	for index in range(difficulty_bars.size()):
		difficulty_bars[index].color = active_color if index < difficulty_level else Tokens.COLOR_BORDER_SUBTLE
	if description_label != null:
		description_label.add_theme_color_override("font_color", Tokens.COLOR_TEXT_PRIMARY if button_pressed else Tokens.COLOR_TEXT_SECONDARY)


func _on_toggled(_pressed: bool) -> void:
	refresh_visual()


func set_compact_mode(compact: bool) -> void:
	if description_label != null:
		description_label.visible = not compact
	if _column != null:
		_column.alignment = BoxContainer.ALIGNMENT_CENTER if compact else BoxContainer.ALIGNMENT_BEGIN
	custom_minimum_size.y = 64.0 if compact else 116.0
