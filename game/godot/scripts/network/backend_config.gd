class_name WarfireBackendConfig
extends RefCounted

const ENV_BASE_URL := "WARFIRE_BACKEND_BASE_URL"
const USER_CONFIG_PATH := "user://backend_config.json"
const RESOURCE_CONFIG_PATH := "res://backend.local.json"
const MAX_URL_LENGTH := 2048
const MAX_HOST_LENGTH := 253


static func load_config() -> Dictionary:
	var env_url := OS.get_environment(ENV_BASE_URL).strip_edges()
	if not env_url.is_empty():
		return resolve(env_url, "", "")
	return resolve("", USER_CONFIG_PATH, RESOURCE_CONFIG_PATH)


static func resolve(
	env_url: String,
	user_path: String = USER_CONFIG_PATH,
	resource_path: String = RESOURCE_CONFIG_PATH
) -> Dictionary:
	var trimmed_env := env_url.strip_edges()
	if not trimmed_env.is_empty():
		var env_validation := validate_base_url(trimmed_env)
		if not bool(env_validation.get("ok", false)):
			return _failure("BACKEND_URL_INVALID", "联机后端地址无效", "env")
		return {
			"ok": true,
			"configured": true,
			"base_url": str(env_validation.get("base_url", "")),
			"error": "",
			"message": "",
			"source": "env",
		}
	for entry in [["user", user_path], ["resource", resource_path]]:
		var source := str(entry[0])
		var path := str(entry[1])
		if path.is_empty() or not FileAccess.file_exists(path):
			continue
		var parsed := _read_config_file(path)
		if not bool(parsed.get("ok", false)):
			return {
				"ok": false,
				"configured": false,
				"base_url": "",
				"error": str(parsed.get("error", "BACKEND_CONFIG_INVALID")),
				"message": str(parsed.get("message", "联机后端配置无效")),
				"source": source,
			}
		var file_validation := validate_base_url(str(parsed.get("base_url", "")))
		if not bool(file_validation.get("ok", false)):
			return _failure("BACKEND_URL_INVALID", "联机后端地址无效", source)
		return {
			"ok": true,
			"configured": true,
			"base_url": str(file_validation.get("base_url", "")),
			"error": "",
			"message": "",
			"source": source,
		}
	return _failure("BACKEND_NOT_CONFIGURED", "未配置联机后端", "")


static func validate_base_url(raw_url: String) -> Dictionary:
	var value := raw_url.strip_edges()
	if value.is_empty() or value.length() > MAX_URL_LENGTH:
		return _invalid_url()
	if value.contains(" ") or value.contains("\t") or value.contains("\n") or value.contains("\r"):
		return _invalid_url()
	if value.contains("@") or value.contains("?") or value.contains("#"):
		return _invalid_url()
	var regex := RegEx.new()
	var compile_error := regex.compile(
		"^(?i)(https?)://([A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?|\\[[0-9A-Fa-f:]+\\])(?::([0-9]{1,5}))?(/[A-Za-z0-9._~%!$&'()*+,;=:/-]*)?$"
	)
	if compile_error != OK:
		return _invalid_url()
	var match := regex.search(value)
	if match == null:
		return _invalid_url()
	var scheme := match.get_string(1).to_lower()
	var host := match.get_string(2).to_lower()
	var port_text := match.get_string(3)
	var path := match.get_string(4)
	if host.is_empty() or host.length() > MAX_HOST_LENGTH:
		return _invalid_url()
	if not host.begins_with("["):
		if host.begins_with(".") or host.ends_with(".") or host.contains(".."):
			return _invalid_url()
		for label in host.split("."):
			if label.is_empty() or label.begins_with("-") or label.ends_with("-"):
				return _invalid_url()
	if path.contains("//"):
		return _invalid_url()
	while path.ends_with("/"):
		path = path.left(path.length() - 1)
	var origin := "%s://%s" % [scheme, host]
	if not port_text.is_empty():
		var port_number := int(port_text)
		if port_number < 1 or port_number > 65535:
			return _invalid_url()
		origin += ":%d" % port_number
	return {
		"ok": true,
		"base_url": origin + path,
		"error": "",
		"message": "",
	}


static func _read_config_file(path: String) -> Dictionary:
	var text := FileAccess.get_file_as_string(path)
	if text.strip_edges().is_empty():
		return {
			"ok": false,
			"error": "BACKEND_CONFIG_INVALID",
			"message": "联机后端配置无效",
		}
	var parser := JSON.new()
	if parser.parse(text) != OK or not parser.data is Dictionary:
		return {
			"ok": false,
			"error": "BACKEND_CONFIG_INVALID",
			"message": "联机后端配置无效",
		}
	var config: Dictionary = parser.data
	if not config.has("base_url"):
		return {
			"ok": false,
			"error": "BACKEND_CONFIG_FIELD_MISSING",
			"message": "联机后端配置缺少 base_url",
		}
	var raw_url: Variant = config.get("base_url")
	if not raw_url is String:
		return {
			"ok": false,
			"error": "BACKEND_CONFIG_FIELD_INVALID",
			"message": "联机后端配置 base_url 无效",
		}
	return {"ok": true, "base_url": str(raw_url)}


static func _invalid_url() -> Dictionary:
	return {
		"ok": false,
		"base_url": "",
		"error": "BACKEND_URL_INVALID",
		"message": "联机后端地址无效",
	}


static func _failure(error_code: String, message: String, source: String) -> Dictionary:
	return {
		"ok": false,
		"configured": false,
		"base_url": "",
		"error": error_code,
		"message": message,
		"source": source,
	}
