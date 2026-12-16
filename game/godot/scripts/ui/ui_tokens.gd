class_name WarfireUiTokens
extends RefCounted

# Shared visual contract: docs/art/UI_UX_DESIGN_SYSTEM.md.
# Screens should reference these tokens or WarfireUiTheme/WarfireUiComponents
# instead of inventing local Color()/StyleBoxFlat palettes.

const COLOR_BG_DEEP := Color(0.027451, 0.039216, 0.031373, 1.0)
const COLOR_BG_BASE := Color(0.043137, 0.062745, 0.047059, 1.0)
const COLOR_PANEL_BASE := Color(0.078431, 0.101961, 0.082353, 0.901961)
const COLOR_PANEL_RAISED := Color(0.113725, 0.149020, 0.121569, 0.921569)
const COLOR_SURFACE_BASE := Color(0.133333, 0.168627, 0.137255, 1.0)
const COLOR_SURFACE_HOVER := Color(0.168627, 0.211765, 0.172549, 1.0)
const COLOR_SURFACE_PRESSED := Color(0.066667, 0.090196, 0.066667, 1.0)
const COLOR_SURFACE_DISABLED := Color(0.125490, 0.145098, 0.121569, 1.0)
const COLOR_BORDER_SUBTLE := Color(0.227451, 0.250980, 0.203922, 1.0)
const COLOR_BORDER_STRONG := Color(0.478431, 0.380392, 0.215686, 1.0)
const COLOR_BRASS_BASE := Color(0.788235, 0.603922, 0.270588, 1.0)
const COLOR_BRASS_BRIGHT := Color(0.905882, 0.737255, 0.411765, 1.0)
const COLOR_BRASS_DARK := Color(0.533333, 0.384314, 0.164706, 1.0)
const COLOR_TEXT_PRIMARY := Color(0.949020, 0.894118, 0.768627, 1.0)
const COLOR_TEXT_SECONDARY := Color(0.796078, 0.741176, 0.627451, 1.0)
const COLOR_TEXT_MUTED := Color(0.615686, 0.572549, 0.490196, 1.0)
const COLOR_TEXT_INVERSE := Color(0.090196, 0.074510, 0.047059, 1.0)
const COLOR_FACTION_ALLY := Color(0.407843, 0.713725, 0.850980, 1.0)
const COLOR_FACTION_ENEMY := Color(0.847059, 0.396078, 0.294118, 1.0)
const COLOR_FACTION_NEUTRAL := Color(0.819608, 0.725490, 0.482353, 1.0)
const COLOR_STATE_SUCCESS := Color(0.474510, 0.725490, 0.427451, 1.0)
const COLOR_STATE_WARNING := Color(0.890196, 0.650980, 0.301961, 1.0)
const COLOR_STATE_DANGER := Color(0.850980, 0.396078, 0.321569, 1.0)
const COLOR_STATE_INFO := Color(0.407843, 0.662745, 0.847059, 1.0)
const COLOR_OVERLAY_SCRIM := Color(0.019608, 0.027451, 0.019608, 0.850980)
const COLOR_FOCUS_RING := Color(0.941176, 0.792157, 0.466667, 1.0)
const COLOR_TRANSPARENT := Color(0.0, 0.0, 0.0, 0.0)
const COLOR_SHADOW := Color(0.0, 0.0, 0.0, 0.36)

const COLOR_TOKENS := {
	"bg.deep": COLOR_BG_DEEP,
	"bg.base": COLOR_BG_BASE,
	"panel.base": COLOR_PANEL_BASE,
	"panel.raised": COLOR_PANEL_RAISED,
	"surface.base": COLOR_SURFACE_BASE,
	"surface.hover": COLOR_SURFACE_HOVER,
	"surface.pressed": COLOR_SURFACE_PRESSED,
	"surface.disabled": COLOR_SURFACE_DISABLED,
	"border.subtle": COLOR_BORDER_SUBTLE,
	"border.strong": COLOR_BORDER_STRONG,
	"brass.base": COLOR_BRASS_BASE,
	"brass.bright": COLOR_BRASS_BRIGHT,
	"brass.dark": COLOR_BRASS_DARK,
	"text.primary": COLOR_TEXT_PRIMARY,
	"text.secondary": COLOR_TEXT_SECONDARY,
	"text.muted": COLOR_TEXT_MUTED,
	"text.inverse": COLOR_TEXT_INVERSE,
	"faction.ally": COLOR_FACTION_ALLY,
	"faction.enemy": COLOR_FACTION_ENEMY,
	"faction.neutral": COLOR_FACTION_NEUTRAL,
	"state.success": COLOR_STATE_SUCCESS,
	"state.warning": COLOR_STATE_WARNING,
	"state.danger": COLOR_STATE_DANGER,
	"state.info": COLOR_STATE_INFO,
	"overlay.scrim": COLOR_OVERLAY_SCRIM,
	"focus.ring": COLOR_FOCUS_RING,
}

const FONT_PATH := "res://assets/fonts/WarfireUI-Regular.ttf"
const FONT_SIZE_DISPLAY := 44
const FONT_SIZE_TITLE := 32
const FONT_SIZE_SECTION := 24
const FONT_SIZE_BODY := 18
const FONT_SIZE_LABEL := 18
const FONT_SIZE_CAPTION := 15
const FONT_SIZE_METRIC := 24
const FONT_SIZE_MIN := 13
const FONT_SIZE_TOKENS := {
	"display": FONT_SIZE_DISPLAY,
	"title": FONT_SIZE_TITLE,
	"section": FONT_SIZE_SECTION,
	"body": FONT_SIZE_BODY,
	"label": FONT_SIZE_LABEL,
	"caption": FONT_SIZE_CAPTION,
	"metric": FONT_SIZE_METRIC,
	"min": FONT_SIZE_MIN,
}

const SPACE_NONE := 0
const SPACE_XS := 4
const SPACE_SM := 8
const SPACE_MD := 12
const SPACE_LG := 16
const SPACE_XL := 20
const SPACE_XXL := 24
const SPACE_3XL := 32
const SPACE_4XL := 40
const SPACING_TOKENS := {
	"none": SPACE_NONE,
	"xs": SPACE_XS,
	"sm": SPACE_SM,
	"md": SPACE_MD,
	"lg": SPACE_LG,
	"xl": SPACE_XL,
	"xxl": SPACE_XXL,
	"3xl": SPACE_3XL,
	"4xl": SPACE_4XL,
}

const RADIUS_SMALL := 4
const RADIUS_MEDIUM := 8
const RADIUS_LARGE := 12
const RADIUS_PILL := 999
const RADIUS_TOKENS := {
	"sm": RADIUS_SMALL,
	"md": RADIUS_MEDIUM,
	"lg": RADIUS_LARGE,
	"pill": RADIUS_PILL,
}

const BORDER_THIN := 1
const BORDER_STRONG := 2
const BORDER_TOKENS := {"thin": BORDER_THIN, "strong": BORDER_STRONG}

const SHADOW_SMALL_SIZE := 8
const SHADOW_LARGE_SIZE := 16
const SHADOW_OFFSET_SMALL := Vector2(0, 4)
const SHADOW_OFFSET_LARGE := Vector2(0, 8)

const TOUCH_MIN_ANDROID_DP := 48
const TOUCH_MIN_IOS_PT := 44
const TOUCH_MIN_SIZE := 48
const BUTTON_MIN_HEIGHT := 48
const PRIMARY_BUTTON_MIN_HEIGHT := 56
const INPUT_MIN_HEIGHT := 48
const ICON_BUTTON_SIZE := 48
const COMPACT_WIDTH_BREAKPOINT := 1040
const COMPACT_HEIGHT_BREAKPOINT := 620

const MOTION_FAST := 0.12
const MOTION_NORMAL := 0.18
const MOTION_SLOW := 0.24

const BUTTON_VARIANTS := ["primary", "secondary", "ghost", "danger", "toggle", "icon"]
const LABEL_ROLES := ["display", "title", "section", "body", "label", "caption", "metric", "muted", "accent", "success", "warning", "danger", "info"]
const BADGE_TONES := ["neutral", "success", "warning", "danger", "info", "ally", "enemy"]

const ICON_RESOURCE_FOOD := "resource.food"
const ICON_RESOURCE_WOOD := "resource.wood"
const ICON_RESOURCE_GOLD := "resource.gold"
const ICON_STATUS_POPULATION := "status.population"
const ICON_STATUS_AGE := "status.age"
const ICON_COMMAND_BUILD := "command.build"
const ICON_COMMAND_TRAIN := "command.train"
const ICON_COMMAND_RESEARCH := "command.research"
const ICON_COMMAND_ATTACK := "command.attack"
const ICON_COMMAND_STOP := "command.stop"
const ICON_COMMAND_FORMATION := "command.formation"
const ICON_COMMAND_REPAIR := "command.repair"
const ICON_COMMAND_GATHER := "command.gather"
const ICON_COMMAND_MOVE := "command.move"
const ICON_COMMAND_ATTACK_MOVE := "command.attack_move"
const ICON_UI_SETTINGS := "ui.settings"
const ICON_UI_BACK := "ui.back"
const ICON_UI_CLOSE := "ui.close"
const ICON_UI_WARNING := "ui.warning"
const ICON_UI_PAUSE := "ui.pause"
const ICON_UI_REPLAY := "ui.replay"
const ICON_UI_MORE := "ui.more"
const ICON_UI_PROFILE := "ui.profile"
const ICON_UI_MATCHES := "ui.matches"
const ICON_UI_EXIT := "ui.exit"
const ICON_UI_HEALTH := "ui.health"
const ICON_UI_CLOCK := "ui.clock"

const ICON_IDS := [
	ICON_RESOURCE_FOOD,
	ICON_RESOURCE_WOOD,
	ICON_RESOURCE_GOLD,
	ICON_STATUS_POPULATION,
	ICON_STATUS_AGE,
	ICON_COMMAND_BUILD,
	ICON_COMMAND_TRAIN,
	ICON_COMMAND_RESEARCH,
	ICON_COMMAND_ATTACK,
	ICON_COMMAND_STOP,
	ICON_COMMAND_FORMATION,
	ICON_COMMAND_REPAIR,
	ICON_COMMAND_GATHER,
	ICON_COMMAND_MOVE,
	ICON_COMMAND_ATTACK_MOVE,
	ICON_UI_SETTINGS,
	ICON_UI_BACK,
	ICON_UI_CLOSE,
	ICON_UI_WARNING,
	ICON_UI_PAUSE,
	ICON_UI_REPLAY,
	ICON_UI_MORE,
	ICON_UI_PROFILE,
	ICON_UI_MATCHES,
	ICON_UI_EXIT,
	ICON_UI_HEALTH,
	ICON_UI_CLOCK,
]

const ICON_ALIASES := {
	"food": ICON_RESOURCE_FOOD,
	"wood": ICON_RESOURCE_WOOD,
	"gold": ICON_RESOURCE_GOLD,
	"population": ICON_STATUS_POPULATION,
	"age": ICON_STATUS_AGE,
	"build": ICON_COMMAND_BUILD,
	"train": ICON_COMMAND_TRAIN,
	"research": ICON_COMMAND_RESEARCH,
	"attack": ICON_COMMAND_ATTACK,
	"stop": ICON_COMMAND_STOP,
	"formation": ICON_COMMAND_FORMATION,
	"repair": ICON_COMMAND_REPAIR,
	"gather": ICON_COMMAND_GATHER,
	"move": ICON_COMMAND_MOVE,
	"attack_move": ICON_COMMAND_ATTACK_MOVE,
	"settings": ICON_UI_SETTINGS,
	"back": ICON_UI_BACK,
	"close": ICON_UI_CLOSE,
	"warning": ICON_UI_WARNING,
	"pause": ICON_UI_PAUSE,
	"replay": ICON_UI_REPLAY,
	"more": ICON_UI_MORE,
	"profile": ICON_UI_PROFILE,
	"matches": ICON_UI_MATCHES,
	"exit": ICON_UI_EXIT,
	"health": ICON_UI_HEALTH,
	"clock": ICON_UI_CLOCK,
}


static func color(token_name: String) -> Color:
	return COLOR_TOKENS.get(token_name, COLOR_TEXT_PRIMARY)


static func is_known_icon(icon_id: String) -> bool:
	return icon_id in ICON_IDS


static func normalize_icon_id(kind_or_id: String) -> String:
	if is_known_icon(kind_or_id):
		return kind_or_id
	return str(ICON_ALIASES.get(kind_or_id, ICON_UI_WARNING))


static func tone_color(tone: String) -> Color:
	match tone:
		"success":
			return COLOR_STATE_SUCCESS
		"warning":
			return COLOR_STATE_WARNING
		"danger":
			return COLOR_STATE_DANGER
		"info":
			return COLOR_STATE_INFO
		"ally":
			return COLOR_FACTION_ALLY
		"enemy":
			return COLOR_FACTION_ENEMY
		"neutral":
			return COLOR_FACTION_NEUTRAL
		_:
			return COLOR_BORDER_STRONG
