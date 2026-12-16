class_name WarfireUiTheme
extends RefCounted

const Tokens = preload("res://scripts/ui/ui_tokens.gd")


static func load_ui_font() -> Font:
	var resource: Resource = load(Tokens.FONT_PATH)
	if resource is Font:
		return resource as Font
	return ThemeDB.fallback_font


static func make_stylebox(
	background: Color,
	border: Color,
	border_width: int = Tokens.BORDER_THIN,
	radius: int = Tokens.RADIUS_MEDIUM,
	padding_h: int = Tokens.SPACE_LG,
	padding_v: int = Tokens.SPACE_SM,
	shadow_size: int = 0,
	shadow_offset: Vector2 = Vector2.ZERO,
	draw_center: bool = true
) -> StyleBoxFlat:
	var style := StyleBoxFlat.new()
	style.bg_color = background
	style.draw_center = draw_center
	style.border_color = border
	style.set_border_width_all(border_width)
	style.set_corner_radius_all(radius)
	style.content_margin_left = padding_h
	style.content_margin_right = padding_h
	style.content_margin_top = padding_v
	style.content_margin_bottom = padding_v
	if shadow_size > 0:
		style.shadow_color = Tokens.COLOR_SHADOW
		style.shadow_size = shadow_size
		style.shadow_offset = shadow_offset
	return style


static func panel_style(variant: String = "panel") -> StyleBoxFlat:
	match variant:
		"compact":
			return make_stylebox(
				Tokens.COLOR_PANEL_BASE,
				Tokens.COLOR_BORDER_SUBTLE,
				Tokens.BORDER_THIN,
				Tokens.RADIUS_MEDIUM,
				Tokens.SPACE_LG,
				Tokens.SPACE_MD
			)
		"hud":
			return make_stylebox(
				Tokens.COLOR_PANEL_BASE,
				Tokens.COLOR_BORDER_STRONG,
				Tokens.BORDER_THIN,
				Tokens.RADIUS_MEDIUM,
				Tokens.SPACE_MD,
				Tokens.SPACE_SM
			)
		"card":
			return make_stylebox(
				Tokens.COLOR_SURFACE_BASE,
				Tokens.COLOR_BORDER_SUBTLE,
				Tokens.BORDER_THIN,
				Tokens.RADIUS_MEDIUM,
				Tokens.SPACE_LG,
				Tokens.SPACE_MD
			)
		"card_raised":
			return make_stylebox(
				Tokens.COLOR_PANEL_RAISED,
				Tokens.COLOR_BORDER_STRONG,
				Tokens.BORDER_THIN,
				Tokens.RADIUS_MEDIUM,
				Tokens.SPACE_LG,
				Tokens.SPACE_MD
			)
		"dialog":
			return make_stylebox(
				Tokens.COLOR_PANEL_RAISED,
				Tokens.COLOR_BRASS_DARK,
				Tokens.BORDER_STRONG,
				Tokens.RADIUS_LARGE,
				Tokens.SPACE_3XL,
				Tokens.SPACE_XXL,
				Tokens.SHADOW_LARGE_SIZE,
				Tokens.SHADOW_OFFSET_LARGE
			)
		"toast":
			return make_stylebox(
				Tokens.COLOR_PANEL_RAISED,
				Tokens.COLOR_BORDER_STRONG,
				Tokens.BORDER_THIN,
				Tokens.RADIUS_MEDIUM,
				Tokens.SPACE_LG,
				Tokens.SPACE_MD,
				Tokens.SHADOW_SMALL_SIZE,
				Tokens.SHADOW_OFFSET_SMALL
			)
		_:
			return make_stylebox(
				Tokens.COLOR_PANEL_BASE,
				Tokens.COLOR_BORDER_STRONG,
				Tokens.BORDER_STRONG,
				Tokens.RADIUS_LARGE,
				Tokens.SPACE_XXL,
				Tokens.SPACE_XL,
				Tokens.SHADOW_LARGE_SIZE,
				Tokens.SHADOW_OFFSET_LARGE
			)


static func _button_palette(variant: String) -> Dictionary:
	match variant:
		"primary":
			return {
				"normal_bg": Tokens.COLOR_BRASS_BASE,
				"hover_bg": Tokens.COLOR_BRASS_BRIGHT,
				"pressed_bg": Tokens.COLOR_STATE_WARNING.darkened(0.50),
				"disabled_bg": Tokens.COLOR_SURFACE_DISABLED,
				"normal_border": Tokens.COLOR_BRASS_BRIGHT,
				"hover_border": Tokens.COLOR_FOCUS_RING,
				"pressed_border": Tokens.COLOR_BRASS_BASE,
				"normal_font": Tokens.COLOR_TEXT_INVERSE,
				"hover_font": Tokens.COLOR_TEXT_INVERSE,
				"pressed_font": Tokens.COLOR_TEXT_PRIMARY,
				"disabled_font": Tokens.COLOR_TEXT_MUTED,
			}
		"ghost":
			return {
				"normal_bg": Tokens.COLOR_TRANSPARENT,
				"hover_bg": Tokens.COLOR_SURFACE_HOVER,
				"pressed_bg": Tokens.COLOR_SURFACE_PRESSED,
				"disabled_bg": Tokens.COLOR_TRANSPARENT,
				"normal_border": Tokens.COLOR_TRANSPARENT,
				"hover_border": Tokens.COLOR_BORDER_SUBTLE,
				"pressed_border": Tokens.COLOR_BRASS_DARK,
				"normal_font": Tokens.COLOR_TEXT_SECONDARY,
				"hover_font": Tokens.COLOR_TEXT_PRIMARY,
				"pressed_font": Tokens.COLOR_BRASS_BRIGHT,
				"disabled_font": Tokens.COLOR_TEXT_MUTED,
			}
		"danger":
			return {
				"normal_bg": Tokens.COLOR_STATE_DANGER.darkened(0.58),
				"hover_bg": Tokens.COLOR_STATE_DANGER.darkened(0.42),
				"pressed_bg": Tokens.COLOR_STATE_DANGER.darkened(0.68),
				"disabled_bg": Tokens.COLOR_SURFACE_DISABLED,
				"normal_border": Tokens.COLOR_STATE_DANGER,
				"hover_border": Tokens.COLOR_STATE_WARNING,
				"pressed_border": Tokens.COLOR_STATE_DANGER,
				"normal_font": Tokens.COLOR_TEXT_PRIMARY,
				"hover_font": Tokens.COLOR_TEXT_PRIMARY,
				"pressed_font": Tokens.COLOR_TEXT_PRIMARY,
				"disabled_font": Tokens.COLOR_TEXT_MUTED,
			}
		"toggle":
			return {
				"normal_bg": Tokens.COLOR_SURFACE_BASE,
				"hover_bg": Tokens.COLOR_SURFACE_HOVER,
				"pressed_bg": Tokens.COLOR_BRASS_BASE,
				"disabled_bg": Tokens.COLOR_SURFACE_DISABLED,
				"normal_border": Tokens.COLOR_BORDER_SUBTLE,
				"hover_border": Tokens.COLOR_BRASS_BASE,
				"pressed_border": Tokens.COLOR_BRASS_BRIGHT,
				"normal_font": Tokens.COLOR_TEXT_PRIMARY,
				"hover_font": Tokens.COLOR_TEXT_PRIMARY,
				"pressed_font": Tokens.COLOR_TEXT_INVERSE,
				"disabled_font": Tokens.COLOR_TEXT_MUTED,
			}
		"icon":
			return {
				"normal_bg": Tokens.COLOR_TRANSPARENT,
				"hover_bg": Tokens.COLOR_SURFACE_HOVER,
				"pressed_bg": Tokens.COLOR_SURFACE_PRESSED,
				"disabled_bg": Tokens.COLOR_TRANSPARENT,
				"normal_border": Tokens.COLOR_TRANSPARENT,
				"hover_border": Tokens.COLOR_BORDER_SUBTLE,
				"pressed_border": Tokens.COLOR_BRASS_DARK,
				"normal_font": Tokens.COLOR_TEXT_SECONDARY,
				"hover_font": Tokens.COLOR_TEXT_PRIMARY,
				"pressed_font": Tokens.COLOR_BRASS_BRIGHT,
				"disabled_font": Tokens.COLOR_TEXT_MUTED,
			}
		_:
			return {
				"normal_bg": Tokens.COLOR_SURFACE_BASE,
				"hover_bg": Tokens.COLOR_SURFACE_HOVER,
				"pressed_bg": Tokens.COLOR_SURFACE_PRESSED,
				"disabled_bg": Tokens.COLOR_SURFACE_DISABLED,
				"normal_border": Tokens.COLOR_BORDER_SUBTLE,
				"hover_border": Tokens.COLOR_BRASS_BASE,
				"pressed_border": Tokens.COLOR_BRASS_BRIGHT,
				"normal_font": Tokens.COLOR_TEXT_PRIMARY,
				"hover_font": Tokens.COLOR_TEXT_PRIMARY,
				"pressed_font": Tokens.COLOR_TEXT_PRIMARY,
				"disabled_font": Tokens.COLOR_TEXT_MUTED,
			}


static func apply_button_variant(button: Button, variant: String = "secondary", font_size: int = Tokens.FONT_SIZE_BODY) -> void:
	var selected_variant: String = variant if variant in Tokens.BUTTON_VARIANTS else "secondary"
	var palette: Dictionary = _button_palette(selected_variant)
	var normal_bg: Color = palette["normal_bg"]
	var hover_bg: Color = palette["hover_bg"]
	var pressed_bg: Color = palette["pressed_bg"]
	var disabled_bg: Color = palette["disabled_bg"]
	var normal_border: Color = palette["normal_border"]
	var hover_border: Color = palette["hover_border"]
	var pressed_border: Color = palette["pressed_border"]
	var normal_font: Color = palette["normal_font"]
	var hover_font: Color = palette["hover_font"]
	var pressed_font: Color = palette["pressed_font"]
	var disabled_font: Color = palette["disabled_font"]
	var hover_pressed_bg: Color = hover_bg if selected_variant != "toggle" else Tokens.COLOR_BRASS_BRIGHT
	var hover_pressed_border: Color = hover_border if selected_variant != "toggle" else Tokens.COLOR_FOCUS_RING
	var hover_pressed_font: Color = hover_font if selected_variant != "toggle" else Tokens.COLOR_TEXT_INVERSE
	button.focus_mode = Control.FOCUS_ALL
	button.add_theme_stylebox_override("normal", make_stylebox(normal_bg, normal_border))
	button.add_theme_stylebox_override("hover", make_stylebox(hover_bg, hover_border, Tokens.BORDER_STRONG))
	button.add_theme_stylebox_override("pressed", make_stylebox(pressed_bg, pressed_border, Tokens.BORDER_STRONG))
	button.add_theme_stylebox_override("hover_pressed", make_stylebox(hover_pressed_bg, hover_pressed_border, Tokens.BORDER_STRONG))
	button.add_theme_stylebox_override("disabled", make_stylebox(disabled_bg, Tokens.COLOR_BORDER_SUBTLE))
	button.add_theme_stylebox_override("focus", make_stylebox(Tokens.COLOR_TRANSPARENT, Tokens.COLOR_FOCUS_RING, Tokens.BORDER_STRONG, Tokens.RADIUS_MEDIUM, Tokens.SPACE_LG, Tokens.SPACE_SM, 0, Vector2.ZERO, false))
	button.add_theme_color_override("font_color", normal_font)
	button.add_theme_color_override("font_hover_color", hover_font)
	button.add_theme_color_override("font_pressed_color", pressed_font)
	button.add_theme_color_override("font_hover_pressed_color", hover_pressed_font)
	button.add_theme_color_override("font_focus_color", hover_font)
	button.add_theme_color_override("font_disabled_color", disabled_font)
	button.add_theme_font_size_override("font_size", font_size)
	if selected_variant == "toggle":
		button.toggle_mode = true


static func apply_label_role(label: Label, role: String = "body", override_size: int = -1) -> void:
	var role_name := role if role in Tokens.LABEL_ROLES else "body"
	var font_size := Tokens.FONT_SIZE_BODY
	var font_color := Tokens.COLOR_TEXT_PRIMARY
	match role_name:
		"display":
			font_size = Tokens.FONT_SIZE_DISPLAY
			font_color = Tokens.COLOR_TEXT_PRIMARY
		"title":
			font_size = Tokens.FONT_SIZE_TITLE
			font_color = Tokens.COLOR_TEXT_PRIMARY
		"section":
			font_size = Tokens.FONT_SIZE_SECTION
			font_color = Tokens.COLOR_TEXT_PRIMARY
		"label":
			font_size = Tokens.FONT_SIZE_LABEL
			font_color = Tokens.COLOR_TEXT_PRIMARY
		"caption":
			font_size = Tokens.FONT_SIZE_CAPTION
			font_color = Tokens.COLOR_TEXT_SECONDARY
		"metric":
			font_size = Tokens.FONT_SIZE_METRIC
			font_color = Tokens.COLOR_TEXT_PRIMARY
		"muted":
			font_size = Tokens.FONT_SIZE_CAPTION
			font_color = Tokens.COLOR_TEXT_MUTED
		"accent":
			font_size = Tokens.FONT_SIZE_BODY
			font_color = Tokens.COLOR_BRASS_BRIGHT
		"success":
			font_size = Tokens.FONT_SIZE_BODY
			font_color = Tokens.COLOR_STATE_SUCCESS
		"warning":
			font_size = Tokens.FONT_SIZE_BODY
			font_color = Tokens.COLOR_STATE_WARNING
		"danger":
			font_size = Tokens.FONT_SIZE_BODY
			font_color = Tokens.COLOR_STATE_DANGER
		"info":
			font_size = Tokens.FONT_SIZE_BODY
			font_color = Tokens.COLOR_STATE_INFO
		_:
			font_size = Tokens.FONT_SIZE_BODY
			font_color = Tokens.COLOR_TEXT_PRIMARY
	if override_size > 0:
		font_size = maxi(Tokens.FONT_SIZE_MIN, override_size)
	label.add_theme_font_size_override("font_size", font_size)
	label.add_theme_color_override("font_color", font_color)


static func apply_panel_variant(panel: PanelContainer, variant: String = "panel") -> void:
	panel.add_theme_stylebox_override("panel", panel_style(variant))


static func apply_input_style(input: LineEdit, font_size: int = Tokens.FONT_SIZE_BODY) -> void:
	input.focus_mode = Control.FOCUS_ALL
	input.custom_minimum_size = Vector2(maxf(input.custom_minimum_size.x, 220.0), maxf(input.custom_minimum_size.y, Tokens.INPUT_MIN_HEIGHT))
	input.add_theme_font_size_override("font_size", font_size)
	input.add_theme_color_override("font_color", Tokens.COLOR_TEXT_PRIMARY)
	input.add_theme_color_override("font_placeholder_color", Tokens.COLOR_TEXT_MUTED)
	input.add_theme_color_override("font_selected_color", Tokens.COLOR_TEXT_PRIMARY)
	input.add_theme_color_override("caret_color", Tokens.COLOR_BRASS_BRIGHT)
	input.add_theme_color_override("selection_color", Tokens.COLOR_BRASS_BASE.darkened(0.35))
	input.add_theme_color_override("font_uneditable_color", Tokens.COLOR_TEXT_MUTED)
	input.add_theme_stylebox_override("normal", make_stylebox(Tokens.COLOR_SURFACE_PRESSED, Tokens.COLOR_BORDER_SUBTLE, Tokens.BORDER_THIN, Tokens.RADIUS_SMALL, Tokens.SPACE_MD, Tokens.SPACE_SM))
	input.add_theme_stylebox_override("focus", make_stylebox(Tokens.COLOR_SURFACE_PRESSED, Tokens.COLOR_FOCUS_RING, Tokens.BORDER_STRONG, Tokens.RADIUS_SMALL, Tokens.SPACE_MD, Tokens.SPACE_SM))
	input.add_theme_stylebox_override("read_only", make_stylebox(Tokens.COLOR_SURFACE_DISABLED, Tokens.COLOR_BORDER_SUBTLE, Tokens.BORDER_THIN, Tokens.RADIUS_SMALL, Tokens.SPACE_MD, Tokens.SPACE_SM))


static func apply_progress_style(progress: ProgressBar, font_size: int = Tokens.FONT_SIZE_CAPTION) -> void:
	progress.custom_minimum_size.y = maxf(progress.custom_minimum_size.y, 18.0)
	progress.add_theme_font_size_override("font_size", maxi(Tokens.FONT_SIZE_MIN, font_size))
	progress.add_theme_color_override("font_color", Tokens.COLOR_TEXT_PRIMARY)
	progress.add_theme_color_override("font_outline_color", Tokens.COLOR_BG_DEEP)
	progress.add_theme_constant_override("outline_size", 2)
	progress.add_theme_stylebox_override("background", make_stylebox(Tokens.COLOR_SURFACE_PRESSED, Tokens.COLOR_BORDER_SUBTLE, Tokens.BORDER_THIN, Tokens.RADIUS_PILL, 0, 0))
	progress.add_theme_stylebox_override("fill", make_stylebox(Tokens.COLOR_BRASS_BASE, Tokens.COLOR_BRASS_BRIGHT, Tokens.BORDER_THIN, Tokens.RADIUS_PILL, 0, 0))


static func apply_slider_style(slider: HSlider, height: float = 28.0) -> void:
	slider.custom_minimum_size.y = maxf(slider.custom_minimum_size.y, height)
	slider.add_theme_stylebox_override("slider", make_stylebox(Tokens.COLOR_SURFACE_PRESSED, Tokens.COLOR_BORDER_SUBTLE, Tokens.BORDER_THIN, Tokens.RADIUS_PILL, 0, 0))
	slider.add_theme_stylebox_override("grabber_area", make_stylebox(Tokens.COLOR_BRASS_BASE, Tokens.COLOR_BRASS_BRIGHT, Tokens.BORDER_THIN, Tokens.RADIUS_PILL, 0, 0))
	slider.add_theme_stylebox_override("grabber_area_highlight", make_stylebox(Tokens.COLOR_BRASS_BRIGHT, Tokens.COLOR_FOCUS_RING, Tokens.BORDER_THIN, Tokens.RADIUS_PILL, 0, 0))


static func build_theme() -> Theme:
	var theme := Theme.new()
	theme.default_font = load_ui_font()
	theme.default_font_size = Tokens.FONT_SIZE_BODY

	theme.set_stylebox("normal", "Button", make_stylebox(Tokens.COLOR_SURFACE_BASE, Tokens.COLOR_BORDER_SUBTLE))
	theme.set_stylebox("hover", "Button", make_stylebox(Tokens.COLOR_SURFACE_HOVER, Tokens.COLOR_BRASS_BASE, Tokens.BORDER_STRONG))
	theme.set_stylebox("pressed", "Button", make_stylebox(Tokens.COLOR_SURFACE_PRESSED, Tokens.COLOR_BRASS_BRIGHT, Tokens.BORDER_STRONG))
	theme.set_stylebox("disabled", "Button", make_stylebox(Tokens.COLOR_SURFACE_DISABLED, Tokens.COLOR_BORDER_SUBTLE))
	theme.set_stylebox("focus", "Button", make_stylebox(Tokens.COLOR_TRANSPARENT, Tokens.COLOR_FOCUS_RING, Tokens.BORDER_STRONG, Tokens.RADIUS_MEDIUM, Tokens.SPACE_LG, Tokens.SPACE_SM, 0, Vector2.ZERO, false))
	theme.set_color("font_color", "Button", Tokens.COLOR_TEXT_PRIMARY)
	theme.set_color("font_hover_color", "Button", Tokens.COLOR_TEXT_PRIMARY)
	theme.set_color("font_pressed_color", "Button", Tokens.COLOR_TEXT_PRIMARY)
	theme.set_color("font_disabled_color", "Button", Tokens.COLOR_TEXT_MUTED)
	theme.set_color("font_focus_color", "Button", Tokens.COLOR_TEXT_PRIMARY)
	theme.set_font_size("font_size", "Button", Tokens.FONT_SIZE_BODY)

	theme.set_color("font_color", "Label", Tokens.COLOR_TEXT_PRIMARY)
	theme.set_font_size("font_size", "Label", Tokens.FONT_SIZE_BODY)
	theme.set_color("font_color", "TooltipLabel", Tokens.COLOR_TEXT_PRIMARY)
	theme.set_font_size("font_size", "TooltipLabel", Tokens.FONT_SIZE_CAPTION)
	theme.set_stylebox("panel", "TooltipPanel", panel_style("compact"))
	theme.set_stylebox("panel", "PanelContainer", panel_style("panel"))
	theme.set_stylebox("panel", "Panel", panel_style("panel"))

	theme.set_stylebox("normal", "LineEdit", make_stylebox(Tokens.COLOR_SURFACE_PRESSED, Tokens.COLOR_BORDER_SUBTLE, Tokens.BORDER_THIN, Tokens.RADIUS_SMALL, Tokens.SPACE_MD, Tokens.SPACE_SM))
	theme.set_stylebox("focus", "LineEdit", make_stylebox(Tokens.COLOR_SURFACE_PRESSED, Tokens.COLOR_FOCUS_RING, Tokens.BORDER_STRONG, Tokens.RADIUS_SMALL, Tokens.SPACE_MD, Tokens.SPACE_SM))
	theme.set_stylebox("read_only", "LineEdit", make_stylebox(Tokens.COLOR_SURFACE_DISABLED, Tokens.COLOR_BORDER_SUBTLE, Tokens.BORDER_THIN, Tokens.RADIUS_SMALL, Tokens.SPACE_MD, Tokens.SPACE_SM))
	theme.set_color("font_color", "LineEdit", Tokens.COLOR_TEXT_PRIMARY)
	theme.set_color("font_placeholder_color", "LineEdit", Tokens.COLOR_TEXT_MUTED)
	theme.set_color("caret_color", "LineEdit", Tokens.COLOR_BRASS_BRIGHT)
	theme.set_color("selection_color", "LineEdit", Tokens.COLOR_BRASS_BASE.darkened(0.35))
	theme.set_font_size("font_size", "LineEdit", Tokens.FONT_SIZE_BODY)

	theme.set_stylebox("background", "ProgressBar", make_stylebox(Tokens.COLOR_SURFACE_PRESSED, Tokens.COLOR_BORDER_SUBTLE, Tokens.BORDER_THIN, Tokens.RADIUS_PILL, 0, 0))
	theme.set_stylebox("fill", "ProgressBar", make_stylebox(Tokens.COLOR_BRASS_BASE, Tokens.COLOR_BRASS_BRIGHT, Tokens.BORDER_THIN, Tokens.RADIUS_PILL, 0, 0))
	theme.set_color("font_color", "ProgressBar", Tokens.COLOR_TEXT_PRIMARY)
	theme.set_font_size("font_size", "ProgressBar", Tokens.FONT_SIZE_CAPTION)

	theme.set_stylebox("separator", "HSeparator", make_stylebox(Tokens.COLOR_BORDER_SUBTLE, Tokens.COLOR_TRANSPARENT, 0, 0, 0, 0))
	theme.set_stylebox("separator", "VSeparator", make_stylebox(Tokens.COLOR_BORDER_SUBTLE, Tokens.COLOR_TRANSPARENT, 0, 0, 0, 0))
	return theme
