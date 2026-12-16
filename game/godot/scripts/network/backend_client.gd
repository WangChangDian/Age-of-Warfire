class_name WarfireBackendClient
extends Node

const GUEST_LOGIN_PATH := "/api/v1/auth/guest"
const PROFILE_ME_PATH := "/api/v1/profile/me"
const ROOMS_PATH := "/api/v1/rooms"
const MATCHES_PATH := "/api/v1/matches"
const PLAYERS_ME_MATCHES_PATH := "/api/v1/players/me/matches"
const MIN_MATCH_LIST_LIMIT := 1
const MAX_MATCH_LIST_LIMIT := 100
const DEFAULT_TIMEOUT_SECONDS := 8.0
const CATALOG_HASH_PATTERN := "^sha256:[0-9a-f]{64}$"
const DATETIME_PATTERN := "^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\\.[0-9]+)?(?:Z|[+-][0-9]{2}:[0-9]{2})$"
const ERROR_CODE_PATTERN := "^[A-Z][A-Z0-9_]{1,63}$"

const USER_ERROR_MESSAGES := {
	"BACKEND_NOT_CONFIGURED": "未配置联机后端",
	"BACKEND_URL_INVALID": "联机后端地址无效",
	"BACKEND_CONFIG_INVALID": "联机后端配置无效",
	"BACKEND_CONFIG_FIELD_MISSING": "联机后端配置缺少 base_url",
	"BACKEND_CONFIG_FIELD_INVALID": "联机后端配置 base_url 无效",
	"BACKEND_SESSION_INVALID": "本地联机登录数据无效，请重新进入联机",
	"BACKEND_SESSION_FIELDS_INVALID": "本地联机登录数据无效",
	"BACKEND_SESSION_WRITE_FAILED": "无法保存联机登录状态",
	"BACKEND_SESSION_CLEAR_FAILED": "无法清理联机登录状态",
	"BACKEND_SESSION_MISSING": "本地联机登录状态缺失",
	"BACKEND_REQUEST_INVALID": "联机请求参数无效",
	"BACKEND_RESPONSE_JSON_INVALID": "联机后端返回了无法解析的数据",
	"BACKEND_RESPONSE_INVALID": "联机后端返回数据无效",
	"REQUEST_TIMEOUT": "联机请求超时，请检查网络后重试",
	"REQUEST_CANCELLED": "操作已取消",
	"NETWORK_UNREACHABLE": "无法连接联机后端，请检查地址与网络",
	"NETWORK_REQUEST_FAILED": "联机请求失败，请检查网络后重试",
	"NETWORK_REQUEST_BUSY": "已有联机请求进行中，请稍候",
	"NETWORK_REQUEST_METHOD_INVALID": "不支持的联机请求方式",
	"NETWORK_REQUEST_INVALID": "联机请求参数无效",
	"NETWORK_TRANSPORT_UNAVAILABLE": "联机请求组件不可用",
	"AUTH_UNAUTHORIZED": "登录已失效，请重新进入联机",
	"UNAUTHORIZED": "登录已失效，请重新进入联机",
	"BACKEND_BAD_REQUEST": "联机请求参数无效",
	"BACKEND_FORBIDDEN": "当前账号无权执行该操作",
	"BACKEND_NOT_FOUND": "请求的联机资源不存在",
	"BACKEND_CONFLICT": "当前操作与房间状态冲突，请刷新后重试",
	"BACKEND_RATE_LIMITED": "操作过于频繁，请稍后重试",
	"BACKEND_SERVER_ERROR": "联机后端暂时不可用，请稍后重试",
	"BACKEND_HTTP_ERROR": "联机请求失败，请稍后重试",
	"BACKEND_UNKNOWN_ERROR": "联机服务返回了未识别的错误",
	"ALREADY_IN_ROOM": "你已在其他房间中，请先离开当前房间",
	"ROOM_NOT_OPEN": "房间已不再开放",
	"TEAM_FULL": "所选队伍已满",
	"ROOM_FULL": "房间已满",
	"MEMBERS_NOT_READY": "还有成员未准备",
	"TEAMS_NOT_BALANCED": "双方人数不平衡",
	"ROOM_OWNER_REQUIRED": "只有房主可以开始对局",
	"MAP_NOT_FOUND": "地图不存在或不可用",
	"MAP_NOT_AVAILABLE": "地图当前不可用",
	"MAP_SLOTS_UNSUPPORTED": "该地图不支持所选人数，请选择较小的对战规模",
	"MAP_CATALOG_MISMATCH": "地图内容与当前版本不匹配，请刷新后重试",
	"CONTENT_CATALOG_NOT_CONFIGURED": "联机服务端内容目录尚未配置",
	"ROOM_NOT_FOUND": "房间不存在或已关闭",
	"ROOM_MEMBER_NOT_FOUND": "你不在该房间中",
	"TEAM_NO_INVALID": "队伍编号无效",
	"PROFILE_NOT_FOUND": "玩家资料不存在",
	"ROOM_NOT_IN_MATCH": "房间尚未开始对局",
	"MATCH_NOT_FOUND": "对局不存在",
	"MATCH_PARTICIPANT_REQUIRED": "只有对局参与者可以查看该对局",
	"LIMIT_INVALID": "战绩查询数量必须在 1 到 100 之间",
	"MATCH_SERVER_NOT_READY": "战场服务器尚未就绪，请稍后重试",
}

const RAW_ERROR_CODE_ALIASES := {
	"BAD_REQUEST": "BACKEND_BAD_REQUEST",
	"FORBIDDEN": "BACKEND_FORBIDDEN",
	"NOT_FOUND": "BACKEND_NOT_FOUND",
	"CONFLICT": "BACKEND_CONFLICT",
	"SERVICE_UNAVAILABLE": "BACKEND_SERVER_ERROR",
	"INTERNAL_ERROR": "BACKEND_SERVER_ERROR",
	"REQUEST_FAILED": "BACKEND_HTTP_ERROR",
}

const KNOWN_ERROR_CODES := [
	"ALREADY_IN_ROOM",
	"ROOM_NOT_OPEN",
	"TEAM_FULL",
	"ROOM_FULL",
	"MEMBERS_NOT_READY",
	"TEAMS_NOT_BALANCED",
	"ROOM_OWNER_REQUIRED",
	"MAP_NOT_FOUND",
	"MAP_NOT_AVAILABLE",
	"MAP_SLOTS_UNSUPPORTED",
	"MAP_CATALOG_MISMATCH",
	"CONTENT_CATALOG_NOT_CONFIGURED",
	"ROOM_NOT_FOUND",
	"ROOM_MEMBER_NOT_FOUND",
	"TEAM_NO_INVALID",
	"PROFILE_NOT_FOUND",
	"ROOM_NOT_IN_MATCH",
	"MATCH_NOT_FOUND",
	"MATCH_PARTICIPANT_REQUIRED",
	"LIMIT_INVALID",
	"MATCH_SERVER_NOT_READY",
	"UNAUTHORIZED",
]

var config: Dictionary = {}
var base_url: String = ""
var session: WarfireBackendSession = WarfireBackendSession.new()
var session_path: String = WarfireBackendSession.SESSION_PATH
var transport: WarfireBackendTransport = null
var timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS
var _configured: bool = false
var _log_entries: Array[String] = []


func _ready() -> void:
	if not _configured:
		configure()


func _exit_tree() -> void:
	cancel_pending_request()


func configure(config_override: Dictionary = {}, transport_override: WarfireBackendTransport = null) -> Dictionary:
	if transport_override != null:
		transport = transport_override
	if config_override.is_empty():
		config = WarfireBackendConfig.load_config()
	else:
		config = config_override.duplicate(true)
		if config.has("base_url") or bool(config.get("configured", false)):
			var validation := WarfireBackendConfig.validate_base_url(str(config.get("base_url", "")))
			if not bool(validation.get("ok", false)):
				config = {
					"ok": false,
					"configured": false,
					"base_url": "",
					"error": "BACKEND_URL_INVALID",
					"message": "联机后端地址无效",
				}
			else:
				config["ok"] = true
				config["configured"] = true
				config["base_url"] = str(validation.get("base_url", ""))
				config["error"] = ""
				config["message"] = ""
	_configured = true
	if not bool(config.get("configured", false)):
		base_url = ""
		var error_code := str(config.get("error", "BACKEND_NOT_CONFIGURED"))
		var message := str(config.get("message", ""))
		if message.is_empty():
			message = user_message_for_code(error_code)
		return {"ok": false, "error": error_code, "message": message, "http_status": 0}
	base_url = str(config.get("base_url", ""))
	return {"ok": true, "error": "", "message": "", "http_status": 0}


func is_configured() -> bool:
	return bool(config.get("configured", false)) and not base_url.is_empty()


func ensure_session() -> Dictionary:
	if not is_configured():
		return _failure("BACKEND_NOT_CONFIGURED")
	if session.has_session():
		return {"ok": true, "error": "", "message": ""}
	var restored := session.restore(session_path)
	if not bool(restored.get("ok", false)):
		var cleared := session.clear(session_path)
		if not bool(cleared.get("ok", false)):
			return _failure("BACKEND_SESSION_CLEAR_FAILED")
	elif bool(restored.get("restored", false)) and session.has_session():
		return {"ok": true, "error": "", "message": ""}
	return await _create_guest_internal()


func restore_session() -> Dictionary:
	if not is_configured():
		return _failure("BACKEND_NOT_CONFIGURED")
	var restored := session.restore(session_path)
	if not bool(restored.get("ok", false)):
		return _failure(str(restored.get("error", "BACKEND_SESSION_INVALID")), str(restored.get("message", "")))
	return {
		"ok": true,
		"error": "",
		"message": "",
		"restored": bool(restored.get("restored", false)),
	}


func reset_session() -> Dictionary:
	var cleared := session.reset(session_path)
	if not bool(cleared.get("ok", false)):
		return _failure(str(cleared.get("error", "BACKEND_SESSION_CLEAR_FAILED")), str(cleared.get("message", "")))
	return {"ok": true, "error": "", "message": ""}


func cancel_pending_request() -> void:
	if transport != null and is_instance_valid(transport):
		transport.cancel()


func get_log_entries() -> Array:
	return _log_entries.duplicate()


func create_guest() -> Dictionary:
	if not is_configured():
		return _failure("BACKEND_NOT_CONFIGURED")
	return await _create_guest_internal()


func get_profile() -> Dictionary:
	var result: Dictionary = await _request_json(
		"GET", PROFILE_ME_PATH, null, 200, "object", Callable(self, "_validate_profile")
	)
	if not bool(result.get("ok", false)):
		return result
	return _sync_profile_session(result)


func update_profile(nickname: String) -> Dictionary:
	var normalized_nickname := nickname.strip_edges()
	if not WarfireBackendSession.is_nickname(normalized_nickname, 2):
		return _failure("BACKEND_REQUEST_INVALID")
	var result: Dictionary = await _request_json(
		"PATCH", PROFILE_ME_PATH, {"nickname": normalized_nickname}, 200, "object", Callable(self, "_validate_profile")
	)
	if not bool(result.get("ok", false)):
		return result
	return _sync_profile_session(result)


func list_rooms() -> Dictionary:
	var result: Dictionary = await _request_json(
		"GET", ROOMS_PATH, null, 200, "array", Callable(self, "_validate_room_list")
	)
	return result


func create_room(map_id: String, map_revision: int, slots_per_team: int) -> Dictionary:
	if map_id.strip_edges().is_empty() or map_id.length() > 64:
		return _failure("BACKEND_REQUEST_INVALID")
	if map_revision < 1:
		return _failure("BACKEND_REQUEST_INVALID")
	if slots_per_team < 1 or slots_per_team > 4:
		return _failure("BACKEND_REQUEST_INVALID")
	var body := {
		"mapId": map_id,
		"mapRevision": map_revision,
		"slotsPerTeam": slots_per_team,
	}
	return await _request_json("POST", ROOMS_PATH, body, 201, "object", Callable(self, "_validate_room"))


func get_room(room_id: String) -> Dictionary:
	if not WarfireBackendSession.is_uuid(room_id):
		return _failure("BACKEND_REQUEST_INVALID")
	return await _request_json("GET", _room_path(room_id), null, 200, "object", Callable(self, "_validate_room"))


func join_room(room_id: String, team_no: int = 0) -> Dictionary:
	if not WarfireBackendSession.is_uuid(room_id):
		return _failure("BACKEND_REQUEST_INVALID")
	var body: Dictionary = {}
	if team_no != 0:
		if team_no < 1 or team_no > 2:
			return _failure("BACKEND_REQUEST_INVALID")
		body["teamNo"] = team_no
	return await _request_json("POST", _room_path(room_id) + "/join", body, 200, "object", Callable(self, "_validate_room"))


func leave_room(room_id: String) -> Dictionary:
	if not WarfireBackendSession.is_uuid(room_id):
		return _failure("BACKEND_REQUEST_INVALID")
	return await _request_no_content("POST", _room_path(room_id) + "/leave", null)


func set_room_ready(room_id: String, ready: bool) -> Dictionary:
	if not WarfireBackendSession.is_uuid(room_id):
		return _failure("BACKEND_REQUEST_INVALID")
	return await _request_json(
		"POST", _room_path(room_id) + "/ready", {"ready": ready}, 200, "object", Callable(self, "_validate_room")
	)


func start_room(room_id: String) -> Dictionary:
	if not WarfireBackendSession.is_uuid(room_id):
		return _failure("BACKEND_REQUEST_INVALID")
	return await _request_json(
		"POST", _room_path(room_id) + "/start", null, 200, "object", Callable(self, "_validate_start_match")
	)


func get_join_ticket(room_id: String) -> Dictionary:
	if not WarfireBackendSession.is_uuid(room_id):
		return _failure("BACKEND_REQUEST_INVALID")
	return await _request_json(
		"GET", _room_path(room_id) + "/join-ticket", null, 200, "object", Callable(self, "_validate_join_ticket")
	)


func get_spectator_ticket(room_id: String) -> Dictionary:
	if not WarfireBackendSession.is_uuid(room_id):
		return _failure("BACKEND_REQUEST_INVALID")
	return await _request_json(
		"GET", _room_path(room_id) + "/spectator-ticket", null, 200, "object", Callable(self, "_validate_spectator_ticket")
	)


func get_match(match_id: String) -> Dictionary:
	if not WarfireBackendSession.is_uuid(match_id):
		return _failure("BACKEND_REQUEST_INVALID")
	return await _request_json(
		"GET", MATCHES_PATH + "/" + match_id, null, 200, "object", Callable(self, "_validate_match_detail")
	)


func list_my_matches(limit: Variant = 20) -> Dictionary:
	if not _is_integer_number(limit):
		return _failure("LIMIT_INVALID")
	var page_limit := int(limit)
	if page_limit < MIN_MATCH_LIST_LIMIT or page_limit > MAX_MATCH_LIST_LIMIT:
		return _failure("LIMIT_INVALID")
	return await _request_json(
		"GET",
		PLAYERS_ME_MATCHES_PATH + "?limit=%d" % page_limit,
		null,
		200,
		"array",
		Callable(self, "_validate_player_match_list")
	)


static func user_message_for_code(error_code: String) -> String:
	if USER_ERROR_MESSAGES.has(error_code):
		return str(USER_ERROR_MESSAGES[error_code])
	return str(USER_ERROR_MESSAGES["BACKEND_UNKNOWN_ERROR"])


func _create_guest_internal() -> Dictionary:
	if not is_configured():
		return _failure("BACKEND_NOT_CONFIGURED")
	var raw := await _perform_request("POST", GUEST_LOGIN_PATH, null, false)
	if not bool(raw.get("ok", false)):
		return _map_transport_error(raw)
	var status := int(raw.get("http_status", 0))
	if status != 201:
		return _map_http_error(raw)
	var decoded := _decode_json(raw, "object")
	if not bool(decoded.get("ok", false)):
		return decoded
	var validation: Dictionary = _validate_guest_login(decoded.get("data"))
	if not bool(validation.get("ok", false)):
		return validation
	var guest: Dictionary = validation.get("data")
	var saved := session.save(
		str(guest.get("playerId", "")),
		str(guest.get("nickname", "")),
		str(guest.get("accessToken", "")),
		session_path
	)
	if not bool(saved.get("ok", false)):
		return _failure(str(saved.get("error", "BACKEND_SESSION_WRITE_FAILED")), str(saved.get("message", "")))
	return {
		"ok": true,
		"error": "",
		"message": "",
		"http_status": status,
		"data": {
			"playerId": str(guest.get("playerId", "")),
			"nickname": str(guest.get("nickname", "")),
			"expiresInSeconds": int(guest.get("expiresInSeconds", 0)),
		},
	}


func _authorized_request(method: String, path: String, body: Variant) -> Dictionary:
	if not is_configured():
		return _failure("BACKEND_NOT_CONFIGURED")
	var ensured := await ensure_session()
	if not bool(ensured.get("ok", false)):
		return ensured
	var raw := await _perform_request(method, path, body, true)
	if not bool(raw.get("ok", false)):
		return _map_transport_error(raw)
	if int(raw.get("http_status", 0)) != 401:
		return raw
	var cleared := session.clear(session_path)
	if not bool(cleared.get("ok", false)):
		return _failure("BACKEND_SESSION_CLEAR_FAILED")
	var reauth := await _create_guest_internal()
	if not bool(reauth.get("ok", false)):
		return reauth
	var retry_raw := await _perform_request(method, path, body, true)
	if not bool(retry_raw.get("ok", false)):
		return _map_transport_error(retry_raw)
	if int(retry_raw.get("http_status", 0)) == 401:
		session.clear(session_path)
		return _failure("AUTH_UNAUTHORIZED")
	return retry_raw


func _request_json(
	method: String,
	path: String,
	body: Variant,
	expected_status: int,
	expected_kind: String,
	validator: Callable
) -> Dictionary:
	var raw := await _authorized_request(method, path, body)
	if not bool(raw.get("ok", false)):
		return raw
	var status := int(raw.get("http_status", 0))
	if status != expected_status:
		return _map_http_error(raw)
	var decoded := _decode_json(raw, expected_kind)
	if not bool(decoded.get("ok", false)):
		return decoded
	var validation: Dictionary = validator.call(decoded.get("data"))
	if not bool(validation.get("ok", false)):
		return validation
	return {
		"ok": true,
		"error": "",
		"message": "",
		"http_status": status,
		"data": validation.get("data"),
	}


func _request_no_content(method: String, path: String, body: Variant) -> Dictionary:
	var raw := await _authorized_request(method, path, body)
	if not bool(raw.get("ok", false)):
		return raw
	var status := int(raw.get("http_status", 0))
	if status != 204:
		return _map_http_error(raw)
	if not str(raw.get("body", "")).strip_edges().is_empty():
		return _failure("BACKEND_RESPONSE_INVALID")
	return {
		"ok": true,
		"error": "",
		"message": "",
		"http_status": 204,
		"data": {},
	}


func _perform_request(method: String, path: String, body: Variant, with_auth: bool) -> Dictionary:
	var active_transport := _ensure_transport()
	if active_transport == null:
		return _transport_error("NETWORK_TRANSPORT_UNAVAILABLE")
	if with_auth and not session.has_session():
		return _transport_error("BACKEND_SESSION_MISSING")
	var headers := PackedStringArray(["Accept: application/json"])
	var body_text := ""
	if body != null:
		headers.append("Content-Type: application/json")
		if body is String:
			body_text = str(body)
		else:
			body_text = JSON.stringify(body, "", true)
	if with_auth:
		headers.append("Authorization: Bearer " + session.access_token)
	var request := {
		"method": method.to_upper(),
		"url": base_url + path,
		"headers": headers,
		"body": body_text,
		"timeout_seconds": timeout_seconds,
	}
	var raw: Dictionary = await active_transport.execute(request)
	if not raw.has("ok"):
		raw = _transport_error("NETWORK_REQUEST_FAILED")
	var outcome := str(int(raw.get("http_status", 0))) if bool(raw.get("ok", false)) else str(raw.get("error_code", "NETWORK_REQUEST_FAILED"))
	_append_log("%s %s -> %s" % [method.to_upper(), path, outcome])
	return raw


func _ensure_transport() -> WarfireBackendTransport:
	if transport != null and is_instance_valid(transport):
		return transport
	if not is_inside_tree():
		return null
	var http_transport := WarfireBackendHttpTransport.new()
	http_transport.name = "BackendHttpTransport"
	add_child(http_transport)
	transport = http_transport
	return transport


func _decode_json(raw: Dictionary, expected_kind: String) -> Dictionary:
	var body := str(raw.get("body", ""))
	if body.strip_edges().is_empty():
		return _failure("BACKEND_RESPONSE_JSON_INVALID")
	var parser := JSON.new()
	if parser.parse(body) != OK:
		return _failure("BACKEND_RESPONSE_JSON_INVALID")
	var payload: Variant = parser.data
	if expected_kind == "array":
		if not payload is Array:
			return _failure("BACKEND_RESPONSE_INVALID")
	else:
		if not payload is Dictionary:
			return _failure("BACKEND_RESPONSE_INVALID")
	return {"ok": true, "data": payload}


func _map_transport_error(raw: Dictionary) -> Dictionary:
	var error_code := str(raw.get("error_code", "NETWORK_REQUEST_FAILED"))
	if not USER_ERROR_MESSAGES.has(error_code):
		error_code = "NETWORK_REQUEST_FAILED"
	return _failure(error_code, user_message_for_code(error_code))


func _map_http_error(raw: Dictionary) -> Dictionary:
	var status := int(raw.get("http_status", 0))
	var extracted_code := _extract_error_code(str(raw.get("body", "")))
	var error_code := extracted_code
	if error_code.is_empty():
		error_code = _fallback_error_code(status)
	elif RAW_ERROR_CODE_ALIASES.has(error_code):
		error_code = str(RAW_ERROR_CODE_ALIASES[error_code])
	elif not USER_ERROR_MESSAGES.has(error_code):
		error_code = "BACKEND_UNKNOWN_ERROR"
	return {
		"ok": false,
		"error": error_code,
		"message": user_message_for_code(error_code),
		"http_status": status,
	}


func _extract_error_code(body: String) -> String:
	if body.strip_edges().is_empty():
		return ""
	var parser := JSON.new()
	if parser.parse(body) != OK or not parser.data is Dictionary:
		return ""
	var payload: Dictionary = parser.data
	var candidates := [payload.get("error"), payload.get("message"), payload.get("code")]
	for candidate in candidates:
		if candidate is String:
			var text := str(candidate).strip_edges()
			if _matches_pattern(text, ERROR_CODE_PATTERN):
				return text
	for candidate in candidates:
		if candidate is String:
			var text := str(candidate)
			for known_code in KNOWN_ERROR_CODES:
				if text.contains(known_code):
					return known_code
	return ""


func _fallback_error_code(status: int) -> String:
	match status:
		400:
			return "BACKEND_BAD_REQUEST"
		401:
			return "AUTH_UNAUTHORIZED"
		403:
			return "BACKEND_FORBIDDEN"
		404:
			return "BACKEND_NOT_FOUND"
		409:
			return "BACKEND_CONFLICT"
		429:
			return "BACKEND_RATE_LIMITED"
	return "BACKEND_SERVER_ERROR" if status >= 500 else "BACKEND_HTTP_ERROR"


func _validate_guest_login(value: Variant) -> Dictionary:
	if not value is Dictionary:
		return _invalid_response()
	var data: Dictionary = value
	var player_result := _read_uuid(data, "playerId")
	if not bool(player_result.get("ok", false)):
		return _invalid_response()
	var nickname_result := _read_string(data, "nickname", 1, WarfireBackendSession.MAX_NICKNAME_LENGTH, true)
	if not bool(nickname_result.get("ok", false)):
		return _invalid_response()
	var token_result := _read_string(data, "accessToken", 1, WarfireBackendSession.MAX_TOKEN_LENGTH, true)
	if not bool(token_result.get("ok", false)):
		return _invalid_response()
	var expires_result := _read_int(data, "expiresInSeconds", 1, 2147483647)
	if not bool(expires_result.get("ok", false)):
		return _invalid_response()
	return {
		"ok": true,
		"data": {
			"playerId": str(player_result.get("value", "")),
			"nickname": str(nickname_result.get("value", "")),
			"accessToken": str(token_result.get("value", "")),
			"expiresInSeconds": int(expires_result.get("value", 0)),
		},
	}


func _validate_profile(value: Variant) -> Dictionary:
	if not value is Dictionary:
		return _invalid_response()
	var data: Dictionary = value
	var player_result := _read_uuid(data, "playerId")
	if not bool(player_result.get("ok", false)):
		return _invalid_response()
	var nickname_result := _read_string(data, "nickname", 2, WarfireBackendSession.MAX_NICKNAME_LENGTH, true)
	if not bool(nickname_result.get("ok", false)):
		return _invalid_response()
	return {
		"ok": true,
		"data": {
			"playerId": str(player_result.get("value", "")),
			"nickname": str(nickname_result.get("value", "")),
		},
	}


func _sync_profile_session(result: Dictionary) -> Dictionary:
	if not session.has_session():
		return _failure("BACKEND_SESSION_MISSING")
	var profile: Variant = result.get("data")
	if not profile is Dictionary:
		return _invalid_response()
	var data: Dictionary = profile
	if str(data.get("playerId", "")) != str(session.player_id):
		return _invalid_response()
	var saved := session.save(
		str(session.player_id),
		str(data.get("nickname", "")),
		str(session.access_token),
		session_path
	)
	if not bool(saved.get("ok", false)):
		return _failure(str(saved.get("error", "BACKEND_SESSION_WRITE_FAILED")), str(saved.get("message", "")))
	return result


func _validate_room_list(value: Variant) -> Dictionary:
	if not value is Array:
		return _invalid_response()
	var rooms: Array = []
	for entry in value:
		var validation := _validate_room_summary(entry)
		if not bool(validation.get("ok", false)):
			return _invalid_response()
		rooms.append(validation.get("data"))
	return {"ok": true, "data": rooms}


func _validate_room_summary(value: Variant) -> Dictionary:
	if not value is Dictionary:
		return _invalid_response()
	var data: Dictionary = value
	var id_result := _read_uuid(data, "id")
	var code_result := _read_string(data, "roomCode", 1, 64, true)
	var owner_result := _read_uuid(data, "ownerPlayerId")
	var status_result := _read_string(data, "status", 1, 32, true)
	var map_result := _read_string(data, "mapId", 1, 64, true)
	var map_rev_result := _read_int(data, "mapRevision", 1, 2147483647)
	var slots_result := _read_int(data, "slotsPerTeam", 1, 4)
	var max_result := _read_int(data, "maxPlayers", 1, 64)
	var count_result := _read_int(data, "memberCount", 0, 64)
	var created_result := _read_datetime(data, "createdAt")
	if not _all_valid([
		id_result, code_result, owner_result, status_result, map_result, map_rev_result,
		slots_result, max_result, count_result, created_result,
	]):
		return _invalid_response()
	return {
		"ok": true,
		"data": {
			"id": str(id_result.get("value", "")),
			"roomCode": str(code_result.get("value", "")),
			"ownerPlayerId": str(owner_result.get("value", "")),
			"status": str(status_result.get("value", "")),
			"mapId": str(map_result.get("value", "")),
			"mapRevision": int(map_rev_result.get("value", 0)),
			"slotsPerTeam": int(slots_result.get("value", 0)),
			"maxPlayers": int(max_result.get("value", 0)),
			"memberCount": int(count_result.get("value", 0)),
			"createdAt": str(created_result.get("value", "")),
		},
	}


func _validate_room(value: Variant) -> Dictionary:
	if not value is Dictionary:
		return _invalid_response()
	var data: Dictionary = value
	var id_result := _read_uuid(data, "id")
	var code_result := _read_string(data, "roomCode", 1, 64, true)
	var owner_result := _read_uuid(data, "ownerPlayerId")
	var status_result := _read_enum(data, "status", ["OPEN", "STARTING", "IN_MATCH", "CLOSED"])
	var map_result := _read_string(data, "mapId", 1, 64, true)
	var map_rev_result := _read_int(data, "mapRevision", 1, 2147483647)
	var slots_result := _read_int(data, "slotsPerTeam", 1, 4)
	var max_result := _read_int(data, "maxPlayers", 1, 64)
	var members_result: Variant = data.get("members")
	var members: Array = []
	if members_result is Array:
		for entry in members_result:
			var member_validation := _validate_member(entry)
			if not bool(member_validation.get("ok", false)):
				return _invalid_response()
			members.append(member_validation.get("data"))
	var created_result := _read_datetime(data, "createdAt")
	var updated_result := _read_datetime(data, "updatedAt")
	if not members_result is Array or not _all_valid([
		id_result, code_result, owner_result, status_result, map_result, map_rev_result,
		slots_result, max_result, created_result, updated_result,
	]):
		return _invalid_response()
	return {
		"ok": true,
		"data": {
			"id": str(id_result.get("value", "")),
			"roomCode": str(code_result.get("value", "")),
			"ownerPlayerId": str(owner_result.get("value", "")),
			"status": str(status_result.get("value", "")),
			"mapId": str(map_result.get("value", "")),
			"mapRevision": int(map_rev_result.get("value", 0)),
			"slotsPerTeam": int(slots_result.get("value", 0)),
			"maxPlayers": int(max_result.get("value", 0)),
			"members": members,
			"createdAt": str(created_result.get("value", "")),
			"updatedAt": str(updated_result.get("value", "")),
		},
	}


func _validate_member(value: Variant) -> Dictionary:
	if not value is Dictionary:
		return _invalid_response()
	var data: Dictionary = value
	var player_result := _read_uuid(data, "playerId")
	var nickname_result := _read_string(data, "nickname", 1, WarfireBackendSession.MAX_NICKNAME_LENGTH, true)
	var team_result := _read_int(data, "teamNo", 1, 2)
	var seat_result := _read_int(data, "seatNo", 1, 4)
	var ready_result := _read_bool(data, "ready")
	var owner_result := _read_bool(data, "owner")
	if not _all_valid([player_result, nickname_result, team_result, seat_result, ready_result, owner_result]):
		return _invalid_response()
	return {
		"ok": true,
		"data": {
			"playerId": str(player_result.get("value", "")),
			"nickname": str(nickname_result.get("value", "")),
			"teamNo": int(team_result.get("value", 0)),
			"seatNo": int(seat_result.get("value", 0)),
			"ready": bool(ready_result.get("value", false)),
			"owner": bool(owner_result.get("value", false)),
		},
	}


func _validate_start_match(value: Variant) -> Dictionary:
	if not value is Dictionary:
		return _invalid_response()
	var data: Dictionary = value
	var room_result := _read_uuid(data, "roomId")
	var match_result := _read_uuid(data, "matchId")
	var status_result := _read_enum(data, "matchStatus", ["RUNNING"])
	var host_result := _read_string(data, "serverHost", 1, 255, true)
	var port_result := _read_int(data, "serverPort", 1, 65535)
	var protocol_result := _read_int(data, "protocolVersion", 1, 2147483647)
	var hash_result := _read_string(data, "contentCatalogHash", 1, 128, true)
	var ticket_result := _read_string(data, "joinTicket", 1, WarfireBackendSession.MAX_TOKEN_LENGTH, true)
	var map_result := _read_string(data, "mapId", 1, 64, true)
	var map_rev_result := _read_int(data, "mapRevision", 1, 2147483647)
	var seed_result := _read_int64(data, "rngSeed")
	if not _all_valid([
		room_result, match_result, status_result, host_result, port_result, protocol_result,
		hash_result, ticket_result, map_result, map_rev_result, seed_result,
	]):
		return _invalid_response()
	if not _matches_pattern(str(hash_result.get("value", "")), CATALOG_HASH_PATTERN):
		return _invalid_response()
	return {
		"ok": true,
		"data": {
			"roomId": str(room_result.get("value", "")),
			"matchId": str(match_result.get("value", "")),
			"matchStatus": str(status_result.get("value", "")),
			"serverHost": str(host_result.get("value", "")),
			"serverPort": int(port_result.get("value", 0)),
			"protocolVersion": int(protocol_result.get("value", 0)),
			"contentCatalogHash": str(hash_result.get("value", "")),
			"joinTicket": str(ticket_result.get("value", "")),
			"mapId": str(map_result.get("value", "")),
			"mapRevision": int(map_rev_result.get("value", 0)),
			"rngSeed": int(seed_result.get("value", 0)),
		},
	}


func _validate_join_ticket(value: Variant) -> Dictionary:
	if not value is Dictionary:
		return _invalid_response()
	var data: Dictionary = value
	var room_result := _read_uuid(data, "roomId")
	var match_result := _read_uuid(data, "matchId")
	var host_result := _read_string(data, "serverHost", 1, 255, true)
	var port_result := _read_int(data, "serverPort", 1, 65535)
	var protocol_result := _read_int(data, "protocolVersion", 1, 2147483647)
	var hash_result := _read_string(data, "contentCatalogHash", 1, 128, true)
	var ticket_result := _read_string(data, "joinTicket", 1, WarfireBackendSession.MAX_TOKEN_LENGTH, true)
	if not _all_valid([room_result, match_result, host_result, port_result, protocol_result, hash_result, ticket_result]):
		return _invalid_response()
	return {
		"ok": true,
		"data": {
			"roomId": str(room_result.get("value", "")),
			"matchId": str(match_result.get("value", "")),
			"serverHost": str(host_result.get("value", "")),
			"serverPort": int(port_result.get("value", 0)),
			"protocolVersion": int(protocol_result.get("value", 0)),
			"contentCatalogHash": str(hash_result.get("value", "")),
			"joinTicket": str(ticket_result.get("value", "")),
		},
	}


func _validate_spectator_ticket(value: Variant) -> Dictionary:
	var base := _validate_join_ticket(value)
	if not bool(base.get("ok", false)):
		return _invalid_response()
	var data: Dictionary = value
	var role_result := _read_enum(data, "role", ["SPECTATOR"])
	if not bool(role_result.get("ok", false)):
		return _invalid_response()
	var normalized: Dictionary = base.get("data")
	normalized["role"] = str(role_result.get("value", ""))
	return {"ok": true, "data": normalized}


func _validate_match_detail(value: Variant) -> Dictionary:
	if not value is Dictionary:
		return _invalid_response()
	var data: Dictionary = value
	var match_result := _read_uuid(data, "matchId")
	var status_result := _read_string(data, "status", 1, 64, true)
	var created_result := _read_datetime(data, "createdAt")
	var started_result := _read_nullable_datetime(data, "startedAt")
	var ended_result := _read_nullable_datetime(data, "endedAt")
	var protocol_result := _read_int(data, "protocolVersion", 1, 2147483647)
	var simulation_result := _read_string(data, "simulationVersion", 1, 128, true)
	var build_result := _read_string(data, "gameBuild", 1, 128, true)
	var ruleset_result := _read_nullable_string(data, "rulesetVersion", 0, 128)
	var catalog_result := _read_nullable_string(data, "contentCatalogHash", 0, 256)
	var tick_result := _read_int(data, "tickRate", 1, 2147483647)
	if not _all_valid([
		match_result, status_result, created_result, started_result, ended_result,
		protocol_result, simulation_result, build_result, ruleset_result, catalog_result,
		tick_result,
	]):
		return _invalid_response()
	if not data.has("room") or not data.has("map") or not data.has("result") \
			or not data.has("players") or not data.has("replay"):
		return _invalid_response()
	var room_result := _validate_match_room(data.get("room"))
	var map_result := _validate_match_map(data.get("map"))
	var result_result := _validate_nullable_match_result(data.get("result"))
	var players_result := _validate_match_players(data.get("players"))
	var replay_result := _validate_match_replay(data.get("replay"))
	if not _all_valid([room_result, map_result, result_result, players_result, replay_result]):
		return _invalid_response()
	return {
		"ok": true,
		"data": {
			"matchId": str(match_result.get("value", "")),
			"status": str(status_result.get("value", "")),
			"createdAt": str(created_result.get("value", "")),
			"startedAt": started_result.get("value"),
			"endedAt": ended_result.get("value"),
			"protocolVersion": int(protocol_result.get("value", 0)),
			"simulationVersion": str(simulation_result.get("value", "")),
			"gameBuild": str(build_result.get("value", "")),
			"rulesetVersion": ruleset_result.get("value"),
			"contentCatalogHash": catalog_result.get("value"),
			"tickRate": int(tick_result.get("value", 0)),
			"room": room_result.get("data"),
			"map": map_result.get("data"),
			"result": result_result.get("data"),
			"players": players_result.get("data"),
			"replay": replay_result.get("data"),
		},
	}


func _validate_match_room(value: Variant) -> Dictionary:
	if not value is Dictionary:
		return _invalid_response()
	var data: Dictionary = value
	var id_result := _read_uuid(data, "id")
	var code_result := _read_string(data, "roomCode", 1, 64, true)
	var owner_result := _read_uuid(data, "ownerPlayerId")
	var status_result := _read_string(data, "status", 1, 64, true)
	var slots_result := _read_int(data, "slotsPerTeam", 1, 4)
	var max_result := _read_int(data, "maxPlayers", 1, 64)
	var created_result := _read_datetime(data, "createdAt")
	var updated_result := _read_datetime(data, "updatedAt")
	if not _all_valid([
		id_result, code_result, owner_result, status_result, slots_result, max_result,
		created_result, updated_result,
	]):
		return _invalid_response()
	return {
		"ok": true,
		"data": {
			"id": str(id_result.get("value", "")),
			"roomCode": str(code_result.get("value", "")),
			"ownerPlayerId": str(owner_result.get("value", "")),
			"status": str(status_result.get("value", "")),
			"slotsPerTeam": int(slots_result.get("value", 0)),
			"maxPlayers": int(max_result.get("value", 0)),
			"createdAt": str(created_result.get("value", "")),
			"updatedAt": str(updated_result.get("value", "")),
		},
	}


func _validate_match_map(value: Variant) -> Dictionary:
	if not value is Dictionary:
		return _invalid_response()
	var data: Dictionary = value
	var map_result := _read_string(data, "mapId", 1, 64, true)
	var revision_result := _read_int(data, "mapRevision", 1, 2147483647)
	var title_result := _read_nullable_string(data, "title", 0, 120)
	var sha_result := _read_string(data, "mapSha256", 1, 256, true)
	var logical_result := _read_nullable_string(data, "mapLogicalHash", 0, 256)
	var presentation_result := _read_nullable_string(data, "mapPresentationHash", 0, 256)
	var root_result := _read_nullable_string(data, "mapRootHash", 0, 256)
	if not _all_valid([
		map_result, revision_result, title_result, sha_result, logical_result,
		presentation_result, root_result,
	]):
		return _invalid_response()
	return {
		"ok": true,
		"data": {
			"mapId": str(map_result.get("value", "")),
			"mapRevision": int(revision_result.get("value", 0)),
			"title": title_result.get("value"),
			"mapSha256": str(sha_result.get("value", "")),
			"mapLogicalHash": logical_result.get("value"),
			"mapPresentationHash": presentation_result.get("value"),
			"mapRootHash": root_result.get("value"),
		},
	}


func _validate_nullable_match_result(value: Variant) -> Dictionary:
	if value == null:
		return {"ok": true, "data": null}
	return _validate_match_result(value)


func _validate_match_result(value: Variant) -> Dictionary:
	if not value is Dictionary:
		return _invalid_response()
	var data: Dictionary = value
	var outcome_result := _read_enum(data, "outcome", ["WIN", "LOSS", "DRAW"])
	var winner_result := _read_nullable_int(data, "winnerTeamId", 1, 2)
	var settled_result := _read_nullable_datetime(data, "settledAt")
	if not _all_valid([outcome_result, winner_result, settled_result]):
		return _invalid_response()
	return {
		"ok": true,
		"data": {
			"outcome": str(outcome_result.get("value", "")),
			"winnerTeamId": winner_result.get("value"),
			"settledAt": settled_result.get("value"),
		},
	}


func _validate_match_players(value: Variant) -> Dictionary:
	if not value is Array:
		return _invalid_response()
	var players: Array = []
	for entry in value:
		var player_result := _validate_match_player(entry)
		if not bool(player_result.get("ok", false)):
			return _invalid_response()
		players.append(player_result.get("data"))
	return {"ok": true, "data": players}


func _validate_match_player(value: Variant) -> Dictionary:
	if not value is Dictionary:
		return _invalid_response()
	var data: Dictionary = value
	var player_result := _read_uuid(data, "playerId")
	var nickname_result := _read_nullable_string(data, "nickname", 0, WarfireBackendSession.MAX_NICKNAME_LENGTH)
	var team_result := _read_int(data, "teamNo", 1, 2)
	var seat_result := _read_int(data, "seatNo", 1, 4)
	var role_result := _read_enum(data, "role", ["PLAYER"])
	var final_status_result := _read_string(data, "finalStatus", 1, 64, true)
	var outcome_result := _read_nullable_enum(data, "outcome", ["WIN", "LOSS", "DRAW"])
	var civilization_result := _read_string(data, "civilizationId", 1, 96, true)
	var version_result := _read_string(data, "civilizationPackVersion", 1, 64, true)
	var hash_result := _read_string(data, "civilizationPackHash", 1, 128, true)
	if not _all_valid([
		player_result, nickname_result, team_result, seat_result, role_result,
		final_status_result, outcome_result, civilization_result, version_result, hash_result,
	]):
		return _invalid_response()
	return {
		"ok": true,
		"data": {
			"playerId": str(player_result.get("value", "")),
			"nickname": nickname_result.get("value"),
			"teamNo": int(team_result.get("value", 0)),
			"seatNo": int(seat_result.get("value", 0)),
			"role": str(role_result.get("value", "")),
			"finalStatus": str(final_status_result.get("value", "")),
			"outcome": outcome_result.get("value"),
			"civilizationId": str(civilization_result.get("value", "")),
			"civilizationPackVersion": str(version_result.get("value", "")),
			"civilizationPackHash": str(hash_result.get("value", "")),
		},
	}


func _validate_match_replay(value: Variant) -> Dictionary:
	if not value is Dictionary:
		return _invalid_response()
	var data: Dictionary = value
	var status_result := _read_string(data, "status", 1, 64, true)
	if not bool(status_result.get("ok", false)) or not data.has("metadata"):
		return _invalid_response()
	var metadata_result := _validate_nullable_replay_metadata(data.get("metadata"))
	if not bool(metadata_result.get("ok", false)):
		return _invalid_response()
	return {
		"ok": true,
		"data": {
			"status": str(status_result.get("value", "")),
			"metadata": metadata_result.get("data"),
		},
	}


func _validate_nullable_replay_metadata(value: Variant) -> Dictionary:
	if value == null:
		return {"ok": true, "data": null}
	if not value is Dictionary:
		return _invalid_response()
	var data: Dictionary = value
	var version_result := _read_int(data, "formatVersion", 1, 2147483647)
	var sha_result := _read_string(data, "sha256", 1, 256, true)
	var size_result := _read_nonnegative_int64(data, "sizeBytes")
	var duration_result := _read_nonnegative_int64(data, "durationMs")
	var status_result := _read_string(data, "status", 1, 64, true)
	var download_result := _read_bool(data, "downloadAvailable")
	if not _all_valid([version_result, sha_result, size_result, duration_result, status_result, download_result]):
		return _invalid_response()
	return {
		"ok": true,
		"data": {
			"formatVersion": int(version_result.get("value", 0)),
			"sha256": str(sha_result.get("value", "")),
			"sizeBytes": int(size_result.get("value", 0)),
			"durationMs": int(duration_result.get("value", 0)),
			"status": str(status_result.get("value", "")),
			"downloadAvailable": bool(download_result.get("value", false)),
		},
	}


func _validate_player_match_list(value: Variant) -> Dictionary:
	if not value is Array:
		return _invalid_response()
	var matches: Array = []
	for entry in value:
		var match_result := _validate_player_match_summary(entry)
		if not bool(match_result.get("ok", false)):
			return _invalid_response()
		matches.append(match_result.get("data"))
	return {"ok": true, "data": matches}


func _validate_player_match_summary(value: Variant) -> Dictionary:
	if not value is Dictionary:
		return _invalid_response()
	var data: Dictionary = value
	var match_result := _read_uuid(data, "matchId")
	var room_result := _read_uuid(data, "roomId")
	var room_code_result := _read_string(data, "roomCode", 1, 64, true)
	var map_result := _read_string(data, "mapId", 1, 64, true)
	var revision_result := _read_int(data, "mapRevision", 1, 2147483647)
	var title_result := _read_nullable_string(data, "mapTitle", 0, 120)
	var status_result := _read_string(data, "status", 1, 64, true)
	var created_result := _read_datetime(data, "createdAt")
	var started_result := _read_nullable_datetime(data, "startedAt")
	var ended_result := _read_nullable_datetime(data, "endedAt")
	var team_result := _read_int(data, "teamNo", 1, 2)
	var seat_result := _read_int(data, "seatNo", 1, 4)
	var outcome_result := _read_nullable_enum(data, "outcome", ["WIN", "LOSS", "DRAW"])
	var winner_result := _read_nullable_int(data, "winnerTeamId", 1, 2)
	var replay_result := _read_string(data, "replayStatus", 1, 64, true)
	if not _all_valid([
		match_result, room_result, room_code_result, map_result, revision_result, title_result,
		status_result, created_result, started_result, ended_result, team_result, seat_result,
		outcome_result, winner_result, replay_result,
	]):
		return _invalid_response()
	return {
		"ok": true,
		"data": {
			"matchId": str(match_result.get("value", "")),
			"roomId": str(room_result.get("value", "")),
			"roomCode": str(room_code_result.get("value", "")),
			"mapId": str(map_result.get("value", "")),
			"mapRevision": int(revision_result.get("value", 0)),
			"mapTitle": title_result.get("value"),
			"status": str(status_result.get("value", "")),
			"createdAt": str(created_result.get("value", "")),
			"startedAt": started_result.get("value"),
			"endedAt": ended_result.get("value"),
			"teamNo": int(team_result.get("value", 0)),
			"seatNo": int(seat_result.get("value", 0)),
			"outcome": outcome_result.get("value"),
			"winnerTeamId": winner_result.get("value"),
			"replayStatus": str(replay_result.get("value", "")),
		},
	}


func _read_string(
	data: Dictionary,
	key: String,
	min_length: int,
	max_length: int,
	require_nonblank: bool = false
) -> Dictionary:
	if not data.has(key):
		return {"ok": false}
	var value: Variant = data.get(key)
	if not value is String:
		return {"ok": false}
	var text := str(value)
	if text.length() < min_length or text.length() > max_length:
		return {"ok": false}
	if require_nonblank and text.strip_edges().is_empty():
		return {"ok": false}
	return {"ok": true, "value": text}


func _read_int(data: Dictionary, key: String, min_value: int, max_value: int) -> Dictionary:
	if not data.has(key):
		return {"ok": false}
	var value: Variant = data.get(key)
	if not _is_integer_number(value):
		return {"ok": false}
	var number := int(value)
	if number < min_value or number > max_value:
		return {"ok": false}
	return {"ok": true, "value": number}


func _read_int64(data: Dictionary, key: String) -> Dictionary:
	if not data.has(key):
		return {"ok": false}
	var value: Variant = data.get(key)
	if not _is_integer_number(value):
		return {"ok": false}
	return {"ok": true, "value": int(value)}


func _read_bool(data: Dictionary, key: String) -> Dictionary:
	if not data.has(key):
		return {"ok": false}
	var value: Variant = data.get(key)
	if not value is bool:
		return {"ok": false}
	return {"ok": true, "value": bool(value)}


func _read_uuid(data: Dictionary, key: String) -> Dictionary:
	var string_result := _read_string(data, key, 36, 36, true)
	if not bool(string_result.get("ok", false)):
		return {"ok": false}
	var text := str(string_result.get("value", ""))
	if not WarfireBackendSession.is_uuid(text):
		return {"ok": false}
	return {"ok": true, "value": text}


func _read_enum(data: Dictionary, key: String, allowed: Array) -> Dictionary:
	var string_result := _read_string(data, key, 1, 64, true)
	if not bool(string_result.get("ok", false)):
		return {"ok": false}
	var text := str(string_result.get("value", ""))
	if not text in allowed:
		return {"ok": false}
	return {"ok": true, "value": text}


func _read_datetime(data: Dictionary, key: String) -> Dictionary:
	var string_result := _read_string(data, key, 1, 64, true)
	if not bool(string_result.get("ok", false)):
		return {"ok": false}
	var text := str(string_result.get("value", ""))
	if not _matches_pattern(text, DATETIME_PATTERN):
		return {"ok": false}
	return {"ok": true, "value": text}


func _read_nullable_string(
	data: Dictionary,
	key: String,
	min_length: int,
	max_length: int,
	require_nonblank: bool = false
) -> Dictionary:
	if not data.has(key):
		return {"ok": false}
	if data.get(key) == null:
		return {"ok": true, "value": null}
	return _read_string(data, key, min_length, max_length, require_nonblank)


func _read_nullable_int(data: Dictionary, key: String, min_value: int, max_value: int) -> Dictionary:
	if not data.has(key):
		return {"ok": false}
	if data.get(key) == null:
		return {"ok": true, "value": null}
	return _read_int(data, key, min_value, max_value)


func _read_nullable_enum(data: Dictionary, key: String, allowed: Array) -> Dictionary:
	if not data.has(key):
		return {"ok": false}
	if data.get(key) == null:
		return {"ok": true, "value": null}
	return _read_enum(data, key, allowed)


func _read_nullable_datetime(data: Dictionary, key: String) -> Dictionary:
	if not data.has(key):
		return {"ok": false}
	if data.get(key) == null:
		return {"ok": true, "value": null}
	return _read_datetime(data, key)


func _read_nonnegative_int64(data: Dictionary, key: String) -> Dictionary:
	var result := _read_int64(data, key)
	if not bool(result.get("ok", false)):
		return {"ok": false}
	if int(result.get("value", 0)) < 0:
		return {"ok": false}
	return result


static func _is_integer_number(value: Variant) -> bool:
	if value is int:
		return true
	if value is float:
		var number := float(value)
		return number == floor(number)
	return false


static func _matches_pattern(text: String, pattern: String) -> bool:
	var regex := RegEx.new()
	if regex.compile(pattern) != OK:
		return false
	return regex.search(text) != null


static func _all_valid(results: Array) -> bool:
	for result in results:
		if not result is Dictionary or not bool((result as Dictionary).get("ok", false)):
			return false
	return true


func _invalid_response() -> Dictionary:
	return _failure("BACKEND_RESPONSE_INVALID")


func _room_path(room_id: String) -> String:
	return ROOMS_PATH + "/" + room_id


func _failure(error_code: String, message: String = "") -> Dictionary:
	if message.is_empty():
		message = user_message_for_code(error_code)
	return {
		"ok": false,
		"error": error_code,
		"message": message,
		"http_status": 0,
	}


func _transport_error(error_code: String) -> Dictionary:
	return {
		"ok": false,
		"http_status": 0,
		"body": "",
		"error_code": error_code,
		"message": user_message_for_code(error_code),
	}


func _append_log(entry: String) -> void:
	if _log_entries.size() >= 128:
		_log_entries.pop_front()
	_log_entries.append(entry)
