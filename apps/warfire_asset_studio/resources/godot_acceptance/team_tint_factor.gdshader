shader_type canvas_item;

// Grayscale team mask semantics: mask.r = tint factor (white full, black none,
// gray transition), mask.a = geometry coverage. Derived from the existing
// Warfire team_tint.gdshader, adapted to the P3 dual-output mask contract.
uniform sampler2D mask_texture : filter_linear, repeat_disable;
uniform vec4 team_color : source_color = vec4(0.32, 0.48, 0.86, 1.0);

void fragment() {
	vec4 base = texture(TEXTURE, UV);
	vec4 mask = texture(mask_texture, UV);
	float luminance = dot(base.rgb, vec3(0.2126, 0.7152, 0.0722));
	vec3 shaded_team = team_color.rgb * (0.50 + clamp(luminance, 0.0, 0.58) * 1.02);
	float factor = clamp(mask.r * mask.a, 0.0, 1.0);
	vec3 recoloured = mix(base.rgb, clamp(shaded_team, vec3(0.0), vec3(1.0)), factor);
	COLOR = vec4(recoloured, base.a);
}
