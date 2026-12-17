class_name WarfireUiEffects
extends RefCounted

const AudioManager = preload("res://scripts/audio/audio_manager.gd")


static func motion_enabled() -> bool:
	return not AudioManager.is_reduced_motion_enabled()


static func _stop_control_tween(control: Control) -> void:
	if control == null or not is_instance_valid(control):
		return
	if control.has_meta("ui_effect_tween"):
		var previous: Variant = control.get_meta("ui_effect_tween")
		if previous is Tween and (previous as Tween).is_valid():
			(previous as Tween).kill()


static func button_press(button: Button) -> void:
	if button == null or not is_instance_valid(button):
		return
	if not motion_enabled():
		button.scale = Vector2.ONE
		return
	_stop_control_tween(button)
	button.pivot_offset = button.size * 0.5
	var tween := button.create_tween()
	button.set_meta("ui_effect_tween", tween)
	tween.set_trans(Tween.TRANS_QUAD).set_ease(Tween.EASE_OUT)
	tween.tween_property(button, "scale", Vector2(0.97, 0.97), 0.06)


static func button_release(button: Button) -> void:
	if button == null or not is_instance_valid(button):
		return
	if not motion_enabled():
		button.scale = Vector2.ONE
		return
	_stop_control_tween(button)
	button.pivot_offset = button.size * 0.5
	var tween := button.create_tween()
	button.set_meta("ui_effect_tween", tween)
	tween.set_trans(Tween.TRANS_QUAD).set_ease(Tween.EASE_OUT)
	tween.tween_property(button, "scale", Vector2.ONE, 0.08)


static func fade_in(control: Control, duration: float = 0.16, from_alpha: float = 0.0) -> void:
	if control == null or not is_instance_valid(control):
		return
	if not motion_enabled():
		control.modulate.a = 1.0
		return
	_stop_control_tween(control)
	control.modulate.a = clampf(from_alpha, 0.0, 1.0)
	var tween := control.create_tween()
	control.set_meta("ui_effect_tween", tween)
	tween.set_trans(Tween.TRANS_QUAD).set_ease(Tween.EASE_OUT)
	tween.tween_property(control, "modulate:a", 1.0, maxf(0.01, duration))


static func flash_label(label: Label, highlight: Color, duration: float = 0.32) -> void:
	if label == null or not is_instance_valid(label):
		return
	if not motion_enabled():
		label.modulate = Color.WHITE
		return
	_stop_control_tween(label)
	label.modulate = highlight
	var tween := label.create_tween()
	label.set_meta("ui_effect_tween", tween)
	tween.set_trans(Tween.TRANS_QUAD).set_ease(Tween.EASE_OUT)
	tween.tween_property(label, "modulate", Color.WHITE, maxf(0.01, duration))


static func pulse_control(control: Control, amount: float = 1.03, duration: float = 0.12) -> void:
	if control == null or not is_instance_valid(control):
		return
	if not motion_enabled():
		control.scale = Vector2.ONE
		return
	_stop_control_tween(control)
	control.pivot_offset = control.size * 0.5
	var tween := control.create_tween()
	control.set_meta("ui_effect_tween", tween)
	tween.set_trans(Tween.TRANS_QUAD).set_ease(Tween.EASE_OUT)
	tween.tween_property(control, "scale", Vector2(amount, amount), duration * 0.45)
	tween.tween_property(control, "scale", Vector2.ONE, duration * 0.55)
