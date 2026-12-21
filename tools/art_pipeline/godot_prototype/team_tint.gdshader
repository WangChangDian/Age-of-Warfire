shader_type canvas_item;

// P0 prototype: recolour only the pixels covered by the separate local Team Color Mask.
// Skin, linen, wood, bronze, eyes and architectural materials stay untouched.
uniform sampler2D mask_texture : source_color, filter_linear, repeat_disable;
uniform vec4 team_color : source_color = vec4(0.32, 0.48, 0.86, 1.0);

void fragment() {
	vec4 base = texture(TEXTURE, UV);
	vec4 mask = texture(mask_texture, UV);
	float luminance = dot(base.rgb, vec3(0.2126, 0.7152, 0.0722));
	vec3 shaded_team = team_color.rgb * (0.50 + clamp(luminance, 0.0, 0.58) * 1.02);
	vec3 recoloured = mix(base.rgb, clamp(shaded_team, vec3(0.0), vec3(1.0)), mask.a);
	COLOR = vec4(recoloured, base.a);
}
