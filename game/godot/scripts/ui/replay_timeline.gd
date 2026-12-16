class_name WarfireReplayTimeline
extends Control

const Tokens = preload("res://scripts/ui/ui_tokens.gd")

var max_tick: int = 0
var checkpoint_ticks: Array[int] = []


func _init() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	custom_minimum_size = Vector2(0.0, 14.0)


func configure(max_tick_value: int, checkpoints: Array) -> void:
	max_tick = maxi(0, max_tick_value)
	checkpoint_ticks.clear()
	for entry in checkpoints:
		if entry is Dictionary:
			var tick := int(entry.get("tick", 0))
			if not tick in checkpoint_ticks:
				checkpoint_ticks.append(tick)
	checkpoint_ticks.sort()
	queue_redraw()


func _draw() -> void:
	var width := size.x
	if width <= 0.0:
		return
	var y := size.y * 0.5
	var x0 := 6.0
	var x1 := width - 6.0
	draw_line(Vector2(x0, y), Vector2(x1, y), Tokens.COLOR_BORDER_SUBTLE, 2.0, true)
	for fraction in [0.0, 0.25, 0.5, 0.75, 1.0]:
		var x := lerpf(x0, x1, fraction)
		draw_line(Vector2(x, y - 3.0), Vector2(x, y + 3.0), Tokens.COLOR_BORDER_STRONG, 1.0, true)
	if max_tick <= 0:
		return
	for tick in checkpoint_ticks:
		var fraction := clampf(float(tick) / float(max_tick), 0.0, 1.0)
		var x := lerpf(x0, x1, fraction)
		draw_line(Vector2(x, y - 6.0), Vector2(x, y + 6.0), Tokens.COLOR_BRASS_BRIGHT, 2.0, true)
		draw_circle(Vector2(x, y), 2.6, Tokens.COLOR_BRASS_BRIGHT)
