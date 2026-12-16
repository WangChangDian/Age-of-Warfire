extends SceneTree

const TEST_SESSION_PATH := "user://backend_client_test_session.json"
const TEST_CONFIG_PATH := "user://backend_client_test_config.json"
const PLAYER_ID := "11111111-1111-4111-8111-111111111111"
const PLAYER_ID_TWO := "22222222-2222-4222-8222-222222222222"
const ROOM_ID := "33333333-3333-4333-8333-333333333333"
const MATCH_ID := "44444444-4444-4444-8444-444444444444"
const TEST_TOKEN_OLD := "SECRET-OLD-TOKEN-DO-NOT-LOG"
const TEST_TOKEN_NEW := "SECRET-NEW-TOKEN-DO-NOT-LOG"
const TEST_TOKEN_NEW_TWO := "SECRET-NEW-TOKEN-TWO-DO-NOT-LOG"
const TEST_TICKET := "SECRET-JOIN-TICKET-DO-NOT-LOG"
const TEST_CATALOG_HASH := "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
const TEST_SHA256 := "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
const CREATED_AT := "2026-12-16T00:00:00Z"
const UPDATED_AT := "2026-12-16T00:00:05Z"

var checks: int = 0
var failures: Array[String] = []
var _clients: Array = []
var _transports: Array = []


class FakeTransport extends WarfireBackendTransport:
	var responses: Array = []
	var requests: Array = []
	var cancel_calls: int = 0

	func execute(request: Dictionary) -> Dictionary:
		requests.append(request.duplicate(true))
		if responses.is_empty():
			return {
				"ok": false,
				"http_status": 0,
				"body": "",
				"error_code": "FAKE_NO_RESPONSE",
				"message": "fake queue empty",
			}
		var response: Variant = responses.pop_front()
		if response is Dictionary:
			return (response as Dictionary).duplicate(true)
		return {
			"ok": false,
			"http_status": 0,
			"body": "",
			"error_code": "FAKE_INVALID_RESPONSE",
			"message": "fake response invalid",
		}

	func cancel() -> void:
		cancel_calls += 1


func _initialize() -> void:
	call_deferred("_run")


func _run() -> void:
	_clear_test_files()
	_test_config_validation()
	_test_session_lifecycle()
	await _test_offline_default_isolation()
	await _test_profile_session_sync()
	await _test_guest_and_all_endpoints()
	await _test_match_details()
	await _test_player_match_list()
	await _test_schema_fail_closed()
	await _test_http_error_mapping()
	await _test_timeout_unreachable_and_cancel()
	await _test_401_single_reauth()
	await _test_401_repeated_rebuild_is_bounded()
	await _test_secret_redaction()
	_cleanup()
	if failures.is_empty():
		print("BACKEND CLIENT TESTS PASSED: %d checks" % checks)
		quit(0)
	else:
		print("BACKEND CLIENT TESTS FAILED: %d/%d checks failed" % [failures.size(), checks])
		for failure in failures:
			print(" - ", failure)
		quit(1)


func _test_config_validation() -> void:
	var http_result := WarfireBackendConfig.validate_base_url("http://127.0.0.1:8080/")
	_check(bool(http_result.get("ok", false)), "accepts http base URL")
	_check(str(http_result.get("base_url", "")) == "http://127.0.0.1:8080", "normalizes trailing slash")
	var https_result := WarfireBackendConfig.validate_base_url("HTTPS://Backend.Example.com:443/base/")
	_check(bool(https_result.get("ok", false)), "accepts https base URL")
	_check(str(https_result.get("base_url", "")) == "https://backend.example.com:443/base", "normalizes URL scheme/host/path")
	var ipv6_result := WarfireBackendConfig.validate_base_url("http://[::1]:8080/api")
	_check(bool(ipv6_result.get("ok", false)), "accepts bracketed IPv6 base URL")
	for invalid_url in [
		"",
		"ftp://example.com",
		"http://",
		"http://user@example.com",
		"http://example.com:70000",
		"http://example.com?x=1",
		"http://example.com/#frag",
		"http://example.com//api",
		"http://-bad.example.com",
	]:
		var invalid_result := WarfireBackendConfig.validate_base_url(str(invalid_url))
		_check(not bool(invalid_result.get("ok", true)), "rejects invalid base URL: %s" % str(invalid_url))
		_check(str(invalid_result.get("error", "")) == "BACKEND_URL_INVALID", "invalid URL uses stable error")

	var missing := WarfireBackendConfig.resolve("", "/tmp/warfire_missing_user_backend_config.json", "/tmp/warfire_missing_resource_backend_config.json")
	_check(not bool(missing.get("ok", true)), "missing config fails closed")
	_check(str(missing.get("error", "")) == "BACKEND_NOT_CONFIGURED", "missing config reports BACKEND_NOT_CONFIGURED")
	_check(not bool(missing.get("configured", true)), "missing config stays offline-compatible")

	_write_json(TEST_CONFIG_PATH, {"base_url": "http://127.0.0.1:9090/"})
	var file_result := WarfireBackendConfig.resolve("", TEST_CONFIG_PATH, "")
	_check(bool(file_result.get("ok", false)), "loads user config file")
	_check(str(file_result.get("base_url", "")) == "http://127.0.0.1:9090", "normalizes file base URL")
	_check(str(file_result.get("source", "")) == "user", "reports user config source")
	var env_result := WarfireBackendConfig.resolve("https://env.example.com/", TEST_CONFIG_PATH, "")
	_check(bool(env_result.get("ok", false)) and str(env_result.get("source", "")) == "env", "environment overrides config file")
	var invalid_env_result := WarfireBackendConfig.resolve("ftp://bad", TEST_CONFIG_PATH, "")
	_check(not bool(invalid_env_result.get("ok", true)), "invalid environment fails closed")
	_check(str(invalid_env_result.get("source", "")) == "env", "invalid environment does not fall back to file")

	_write_text(TEST_CONFIG_PATH, "{broken")
	var broken_result := WarfireBackendConfig.resolve("", TEST_CONFIG_PATH, "")
	_check(not bool(broken_result.get("ok", true)), "invalid config JSON fails closed")
	_check(str(broken_result.get("error", "")) == "BACKEND_CONFIG_INVALID", "invalid config JSON reports stable code")
	_write_json(TEST_CONFIG_PATH, {"endpoint": "http://127.0.0.1:9090"})
	var missing_field := WarfireBackendConfig.resolve("", TEST_CONFIG_PATH, "")
	_check(str(missing_field.get("error", "")) == "BACKEND_CONFIG_FIELD_MISSING", "config without base_url fails closed")
	_clear_path(TEST_CONFIG_PATH)


func _test_session_lifecycle() -> void:
	var store := WarfireBackendSession.new()
	_check(not bool(store.save("not-a-uuid", "测试游客", TEST_TOKEN_OLD, TEST_SESSION_PATH).get("ok", true)), "session rejects invalid player id")
	_check(bool(store.save(PLAYER_ID, "测试游客", TEST_TOKEN_OLD, TEST_SESSION_PATH).get("ok", false)), "session saves valid guest data")
	_check(FileAccess.file_exists(TEST_SESSION_PATH), "session file persists")
	var restored := WarfireBackendSession.new()
	var restore_result := restored.restore(TEST_SESSION_PATH)
	_check(bool(restore_result.get("ok", false)) and bool(restore_result.get("restored", false)), "session restores from disk")
	_check(restored.player_id == PLAYER_ID and restored.nickname == "测试游客" and restored.access_token == TEST_TOKEN_OLD, "restored session fields match")
	var reset_result := restored.reset(TEST_SESSION_PATH)
	_check(bool(reset_result.get("ok", false)), "session reset succeeds")
	_check(not restored.has_session() and not FileAccess.file_exists(TEST_SESSION_PATH), "session reset clears file and memory")
	_write_json(TEST_SESSION_PATH, {"playerId": "bad", "nickname": "测试游客", "accessToken": TEST_TOKEN_OLD})
	var invalid_store := WarfireBackendSession.new()
	var invalid_result := invalid_store.restore(TEST_SESSION_PATH)
	_check(not bool(invalid_result.get("ok", true)), "invalid session JSON fails closed")
	_check(str(invalid_result.get("error", "")) == "BACKEND_SESSION_INVALID", "invalid session reports stable code")
	invalid_store.clear(TEST_SESSION_PATH)


func _test_offline_default_isolation() -> void:
	_clear_path(TEST_SESSION_PATH)
	var context := _new_client([], false)
	var client: WarfireBackendClient = context["client"]
	var fake: FakeTransport = context["fake"]
	var result: Dictionary = await client.get_profile()
	_check(not bool(result.get("ok", true)), "unconfigured backend rejects online API")
	_check(str(result.get("error", "")) == "BACKEND_NOT_CONFIGURED", "unconfigured backend reports stable code")
	_check(fake.requests.is_empty(), "unconfigured backend performs no network request")
	var boot_scene := load("res://scenes/boot/Boot.tscn") as PackedScene
	var boot := boot_scene.instantiate()
	root.add_child(boot)
	await process_frame
	await process_frame
	_check(boot is WarfireBoot, "offline lobby still loads without backend config")
	_check(boot.enter_button != null and not boot.enter_button.disabled, "offline single-player entry remains available")
	boot.queue_free()
	await process_frame


func _test_profile_session_sync() -> void:
	_clear_path(TEST_SESSION_PATH)
	var context := _new_client([], true)
	var client: WarfireBackendClient = context["client"]
	var fake: FakeTransport = context["fake"]
	var initial_saved := client.session.save(PLAYER_ID, "旧昵称", TEST_TOKEN_OLD, TEST_SESSION_PATH)
	_check(bool(initial_saved.get("ok", false)), "profile sync test saves initial session")

	fake.responses.append(_ok_response(200, _profile_payload(PLAYER_ID, "服务端昵称")))
	var read_result: Dictionary = await client.get_profile()
	_check(bool(read_result.get("ok", false)) and str(read_result.get("data", {}).get("nickname", "")) == "服务端昵称", "profile read returns server nickname")
	_check(client.session.player_id == PLAYER_ID and client.session.nickname == "服务端昵称" and client.session.access_token == TEST_TOKEN_OLD, "profile read syncs session nickname")
	var read_store := _read_json(TEST_SESSION_PATH)
	_check(str(read_store.get("playerId", "")) == PLAYER_ID and str(read_store.get("nickname", "")) == "服务端昵称", "profile read persists synced nickname")

	fake.responses.append(_ok_response(200, _profile_payload(PLAYER_ID, "裁剪昵称")))
	var requests_before_update := fake.requests.size()
	var update_result: Dictionary = await client.update_profile("  裁剪昵称  ")
	_check(bool(update_result.get("ok", false)), "profile update succeeds with padded nickname")
	_check(fake.requests.size() == requests_before_update + 1, "profile update sends exactly one patch request")
	var update_request: Dictionary = fake.requests[fake.requests.size() - 1]
	var update_body: Variant = JSON.parse_string(str(update_request.get("body", "")))
	_check(update_body is Dictionary and str(update_body.get("nickname", "")) == "裁剪昵称", "profile update trims nickname before sending")
	_check(client.session.nickname == "裁剪昵称", "profile update syncs session nickname")
	var update_store := _read_json(TEST_SESSION_PATH)
	_check(str(update_store.get("nickname", "")) == "裁剪昵称", "profile update persists synced nickname")

	var requests_before_invalid := fake.requests.size()
	var short_result: Dictionary = await client.update_profile("  a  ")
	var long_result: Dictionary = await client.update_profile("x".repeat(33))
	_check(str(short_result.get("error", "")) == "BACKEND_REQUEST_INVALID", "profile update rejects short nickname after trim")
	_check(str(long_result.get("error", "")) == "BACKEND_REQUEST_INVALID", "profile update rejects nickname over 32 characters")
	_check(fake.requests.size() == requests_before_invalid, "invalid profile update sends no network request")

	var stored_before_mismatch := FileAccess.get_file_as_string(TEST_SESSION_PATH)
	fake.responses.append(_ok_response(200, _profile_payload(PLAYER_ID_TWO, "他人昵称")))
	var mismatch_result: Dictionary = await client.get_profile()
	_check(str(mismatch_result.get("error", "")) == "BACKEND_RESPONSE_INVALID", "profile response identity mismatch fails closed")
	_check(client.session.player_id == PLAYER_ID and client.session.nickname == "裁剪昵称", "profile identity mismatch leaves session unchanged")
	_check(FileAccess.get_file_as_string(TEST_SESSION_PATH) == stored_before_mismatch, "profile identity mismatch leaves session file unchanged")

	fake.responses.append(_ok_response(401, {"error": "UNAUTHORIZED"}))
	fake.responses.append(_ok_response(201, _guest_payload(PLAYER_ID_TWO, TEST_TOKEN_NEW)))
	fake.responses.append(_ok_response(200, _profile_payload(PLAYER_ID_TWO, "重建后昵称")))
	var rebuilt_result: Dictionary = await client.get_profile()
	_check(bool(rebuilt_result.get("ok", false)) and client.session.player_id == PLAYER_ID_TWO, "profile 401 uses rebuilt session identity")
	_check(client.session.nickname == "重建后昵称" and client.session.access_token == TEST_TOKEN_NEW, "profile 401 syncs rebuilt session nickname")
	var rebuilt_store := _read_json(TEST_SESSION_PATH)
	_check(str(rebuilt_store.get("playerId", "")) == PLAYER_ID_TWO and str(rebuilt_store.get("nickname", "")) == "重建后昵称", "profile 401 persists rebuilt identity and nickname")
	_check(str(rebuilt_store.get("accessToken", "")) == TEST_TOKEN_NEW, "profile 401 persists rebuilt access token")

	client.session.save(PLAYER_ID, "旧身份", TEST_TOKEN_OLD, TEST_SESSION_PATH)
	fake.responses.append(_ok_response(401, {"error": "UNAUTHORIZED"}))
	fake.responses.append(_ok_response(201, _guest_payload(PLAYER_ID_TWO, TEST_TOKEN_NEW_TWO)))
	fake.responses.append(_ok_response(200, _profile_payload(PLAYER_ID, "旧身份昵称")))
	var rebuilt_mismatch: Dictionary = await client.get_profile()
	_check(str(rebuilt_mismatch.get("error", "")) == "BACKEND_RESPONSE_INVALID", "profile retry is checked against rebuilt session identity")
	_check(client.session.player_id == PLAYER_ID_TWO and client.session.nickname == "测试游客", "rebuilt session remains authoritative after mismatched profile")

	client.session.save(PLAYER_ID, "写入前昵称", TEST_TOKEN_OLD, TEST_SESSION_PATH)
	var blocker_path := TEST_SESSION_PATH + ".blocker"
	_write_text(blocker_path, "blocker")
	client.session_path = blocker_path + "/session.json"
	fake.responses.append(_ok_response(200, _profile_payload(PLAYER_ID, "写盘失败昵称")))
	var write_failure: Dictionary = await client.get_profile()
	_check(str(write_failure.get("error", "")) == "BACKEND_SESSION_WRITE_FAILED", "profile write failure returns stable session write error")
	_check(client.session.nickname == "写入前昵称", "profile write failure keeps previous in-memory nickname")
	_clear_path(blocker_path)
	client.session_path = TEST_SESSION_PATH

	fake.responses.append(_ok_response(409, {"error": "CONFLICT", "message": "CONFLICT"}))
	var conflict_result: Dictionary = await client.update_profile("冲突昵称")
	_check(str(conflict_result.get("error", "")) == "BACKEND_CONFLICT" and int(conflict_result.get("http_status", 0)) == 409, "profile update conflict keeps existing conflict mapping")
	_check(str(conflict_result.get("message", "")).contains("冲突"), "profile update conflict has Chinese message")


func _test_guest_and_all_endpoints() -> void:
	_clear_path(TEST_SESSION_PATH)
	var context := _new_client([], true)
	var client: WarfireBackendClient = context["client"]
	var fake: FakeTransport = context["fake"]
	fake.responses.append(_ok_response(201, _guest_payload(PLAYER_ID, TEST_TOKEN_OLD)))
	var guest_result: Dictionary = await client.create_guest()
	_check(bool(guest_result.get("ok", false)), "guest login succeeds")
	_check(str(guest_result.get("data", {}).get("playerId", "")) == PLAYER_ID, "guest login returns player id")
	_check(not str(guest_result).contains(TEST_TOKEN_OLD), "guest login result never returns access token")
	_check(client.session.player_id == PLAYER_ID and client.session.access_token == TEST_TOKEN_OLD, "guest login stores private session")
	_check(FileAccess.file_exists(TEST_SESSION_PATH), "guest login persists private session file")
	_check(fake.requests.size() == 1 and str(fake.requests[0].get("url", "")) == "http://backend.test:8080/api/v1/auth/guest", "guest login hits configured endpoint")
	_check(str(fake.requests[0].get("method", "")) == "POST", "guest login uses POST")

	fake.responses.append(_ok_response(200, _profile_payload(PLAYER_ID, "测试游客")))
	fake.responses.append(_ok_response(200, _profile_payload(PLAYER_ID, "新的昵称")))
	fake.responses.append(_ok_response(200, [_room_summary_payload()]))
	fake.responses.append(_ok_response(201, _room_payload()))
	fake.responses.append(_ok_response(200, _room_payload()))
	fake.responses.append(_ok_response(200, _room_payload()))
	fake.responses.append(_ok_response(200, _room_payload()))
	fake.responses.append(_ok_response(204, null))
	fake.responses.append(_ok_response(200, _start_match_payload()))
	fake.responses.append(_ok_response(200, _join_ticket_payload()))
	fake.responses.append(_ok_response(200, _spectator_ticket_payload()))

	var profile_result: Dictionary = await client.get_profile()
	_check(bool(profile_result.get("ok", false)) and str(profile_result.get("data", {}).get("nickname", "")) == "测试游客", "profile read validates response")
	var updated_profile: Dictionary = await client.update_profile("新的昵称")
	_check(bool(updated_profile.get("ok", false)) and str(updated_profile.get("data", {}).get("nickname", "")) == "新的昵称", "profile update validates response")
	var rooms_result: Dictionary = await client.list_rooms()
	_check(bool(rooms_result.get("ok", false)) and rooms_result.get("data", []) is Array and rooms_result.get("data", []).size() == 1, "room list validates array response")
	var created_room: Dictionary = await client.create_room("map.warfire_crossroads", 1, 1)
	_check(bool(created_room.get("ok", false)) and str(created_room.get("data", {}).get("id", "")) == ROOM_ID, "room create validates room response")
	var fetched_room: Dictionary = await client.get_room(ROOM_ID)
	_check(bool(fetched_room.get("ok", false)), "room detail validates response")
	var joined_room: Dictionary = await client.join_room(ROOM_ID, 2)
	_check(bool(joined_room.get("ok", false)), "room join validates response")
	var ready_room: Dictionary = await client.set_room_ready(ROOM_ID, true)
	_check(bool(ready_room.get("ok", false)), "room ready validates response")
	var left_room: Dictionary = await client.leave_room(ROOM_ID)
	_check(bool(left_room.get("ok", false)) and int(left_room.get("http_status", 0)) == 204, "room leave accepts 204")
	var start_result: Dictionary = await client.start_room(ROOM_ID)
	_check(bool(start_result.get("ok", false)) and str(start_result.get("data", {}).get("matchId", "")) == MATCH_ID, "room start validates start response")
	_check(str(start_result.get("data", {}).get("joinTicket", "")) == TEST_TICKET, "room start returns caller ticket to caller only")
	var ticket_result: Dictionary = await client.get_join_ticket(ROOM_ID)
	_check(bool(ticket_result.get("ok", false)) and str(ticket_result.get("data", {}).get("joinTicket", "")) == TEST_TICKET, "join-ticket validates response")
	var spectator_result: Dictionary = await client.get_spectator_ticket(ROOM_ID)
	_check(bool(spectator_result.get("ok", false)) and str(spectator_result.get("data", {}).get("role", "")) == "SPECTATOR", "spectator-ticket validates response")

	var profile_request: Dictionary = fake.requests[1]
	var profile_headers: PackedStringArray = profile_request.get("headers", PackedStringArray())
	_check(profile_headers.has("Authorization: Bearer " + TEST_TOKEN_OLD), "authorized request carries bearer token")
	_check(str(profile_request.get("method", "")) == "GET" and str(profile_request.get("url", "")).ends_with("/api/v1/profile/me"), "profile request path/method match")
	var create_request: Dictionary = fake.requests[4]
	var create_body: Variant = JSON.parse_string(str(create_request.get("body", "")))
	_check(create_body is Dictionary and str(create_body.get("mapId", "")) == "map.warfire_crossroads" and int(create_body.get("mapRevision", 0)) == 1 and int(create_body.get("slotsPerTeam", 0)) == 1, "create-room request body matches OpenAPI")
	var ready_request: Dictionary = fake.requests[7]
	var ready_body: Variant = JSON.parse_string(str(ready_request.get("body", "")))
	_check(ready_body is Dictionary and bool(ready_body.get("ready", false)), "ready request body matches OpenAPI")
	_check(str(fake.requests[8].get("url", "")).ends_with("/api/v1/rooms/%s/leave" % ROOM_ID), "leave endpoint path matches")
	_check(str(fake.requests[9].get("url", "")).ends_with("/api/v1/rooms/%s/start" % ROOM_ID), "start endpoint path matches")
	_check(str(fake.requests[10].get("url", "")).ends_with("/api/v1/rooms/%s/join-ticket" % ROOM_ID), "join-ticket endpoint path matches")
	_check(str(fake.requests[11].get("url", "")).ends_with("/api/v1/rooms/%s/spectator-ticket" % ROOM_ID), "spectator-ticket endpoint path matches")


func _test_match_details() -> void:
	_clear_path(TEST_SESSION_PATH)
	var context := _new_client([], true)
	var client: WarfireBackendClient = context["client"]
	var fake: FakeTransport = context["fake"]
	client.session.save(PLAYER_ID, "测试游客", TEST_TOKEN_OLD, TEST_SESSION_PATH)

	fake.responses.append(_ok_response(200, _match_detail_payload(false)))
	var pending_result: Dictionary = await client.get_match(MATCH_ID)
	var pending_data: Dictionary = pending_result.get("data", {}) if pending_result.get("data") is Dictionary else {}
	var pending_replay: Dictionary = pending_data.get("replay", {}) if pending_data.get("replay") is Dictionary else {}
	var pending_map: Dictionary = pending_data.get("map", {}) if pending_data.get("map") is Dictionary else {}
	var pending_player := _first_dict(pending_data.get("players"))
	_check(bool(pending_result.get("ok", false)) and str(pending_data.get("matchId", "")) == MATCH_ID, "match detail validates running response")
	_check(int(pending_result.get("http_status", 0)) == 200, "match detail preserves http status")
	_check(pending_data.get("startedAt") is String and pending_data.get("endedAt") == null and pending_data.get("result") == null, "match detail preserves nullable timeline and result")
	_check(pending_replay.get("metadata") == null and pending_player.get("outcome") == null and pending_map.get("title") == null, "match detail preserves nullable nested fields")
	var pending_request: Dictionary = fake.requests[fake.requests.size() - 1]
	_check(str(pending_request.get("method", "")) == "GET" and str(pending_request.get("url", "")) == "http://backend.test:8080/api/v1/matches/" + MATCH_ID, "match detail request hits canonical endpoint")
	var pending_headers: PackedStringArray = pending_request.get("headers", PackedStringArray())
	_check(pending_headers.has("Authorization: Bearer " + TEST_TOKEN_OLD), "match detail request carries bearer token")

	fake.responses.append(_ok_response(200, _match_detail_payload(true)))
	var ended_result: Dictionary = await client.get_match(MATCH_ID)
	var ended_data: Dictionary = ended_result.get("data", {}) if ended_result.get("data") is Dictionary else {}
	var ended_match_result: Dictionary = ended_data.get("result", {}) if ended_data.get("result") is Dictionary else {}
	var ended_replay: Dictionary = ended_data.get("replay", {}) if ended_data.get("replay") is Dictionary else {}
	var ended_metadata: Dictionary = ended_replay.get("metadata", {}) if ended_replay.get("metadata") is Dictionary else {}
	_check(bool(ended_result.get("ok", false)) and str(ended_match_result.get("outcome", "")) == "WIN" and int(ended_match_result.get("winnerTeamId", 0)) == 1, "match detail validates ended result")
	_check(str(ended_metadata.get("sha256", "")) == TEST_SHA256 and int(ended_metadata.get("sizeBytes", -1)) == 0 and not bool(ended_metadata.get("downloadAvailable", true)), "match detail validates replay metadata")

	var requests_before_invalid := fake.requests.size()
	var invalid_uuid_result: Dictionary = await client.get_match("not-a-uuid")
	_check(str(invalid_uuid_result.get("error", "")) == "BACKEND_REQUEST_INVALID", "match detail rejects invalid UUID")
	_check(fake.requests.size() == requests_before_invalid, "invalid match UUID sends no network request")

	var missing_field := _match_detail_payload(true)
	missing_field.erase("replay")
	fake.responses.append(_ok_response(200, missing_field))
	var missing_field_result: Dictionary = await client.get_match(MATCH_ID)
	_check(str(missing_field_result.get("error", "")) == "BACKEND_RESPONSE_INVALID", "match detail missing field fails closed")

	var wrong_type := _match_detail_payload(true)
	wrong_type["tickRate"] = "20"
	fake.responses.append(_ok_response(200, wrong_type))
	var wrong_type_result: Dictionary = await client.get_match(MATCH_ID)
	_check(str(wrong_type_result.get("error", "")) == "BACKEND_RESPONSE_INVALID", "match detail wrong field type fails closed")

	var missing_nullable := _match_detail_payload(true)
	missing_nullable.erase("startedAt")
	fake.responses.append(_ok_response(200, missing_nullable))
	var missing_nullable_result: Dictionary = await client.get_match(MATCH_ID)
	_check(str(missing_nullable_result.get("error", "")) == "BACKEND_RESPONSE_INVALID", "match detail missing nullable field fails closed")

	var wrong_room := _match_detail_payload(true)
	(wrong_room.get("room", {}) as Dictionary).erase("updatedAt")
	fake.responses.append(_ok_response(200, wrong_room))
	var wrong_room_result: Dictionary = await client.get_match(MATCH_ID)
	_check(str(wrong_room_result.get("error", "")) == "BACKEND_RESPONSE_INVALID", "match detail missing nested field fails closed")

	var bad_outcome := _match_detail_payload(true)
	var bad_players: Array = bad_outcome.get("players", [])
	if not bad_players.is_empty() and bad_players[0] is Dictionary:
		(bad_players[0] as Dictionary)["outcome"] = "UNKNOWN"
	fake.responses.append(_ok_response(200, bad_outcome))
	var bad_outcome_result: Dictionary = await client.get_match(MATCH_ID)
	_check(str(bad_outcome_result.get("error", "")) == "BACKEND_RESPONSE_INVALID", "match detail invalid outcome fails closed")

	fake.responses.append(_ok_response(403, {"error": "MATCH_PARTICIPANT_REQUIRED", "message": "MATCH_PARTICIPANT_REQUIRED"}))
	var forbidden_result: Dictionary = await client.get_match(MATCH_ID)
	_check(str(forbidden_result.get("error", "")) == "MATCH_PARTICIPANT_REQUIRED" and int(forbidden_result.get("http_status", 0)) == 403, "match detail maps participant-only error")
	_check(str(forbidden_result.get("message", "")).contains("参与者"), "match participant error has Chinese message")

	fake.responses.append(_ok_response(404, {"error": "MATCH_NOT_FOUND", "message": "MATCH_NOT_FOUND"}))
	var not_found_result: Dictionary = await client.get_match(MATCH_ID)
	_check(str(not_found_result.get("error", "")) == "MATCH_NOT_FOUND" and int(not_found_result.get("http_status", 0)) == 404, "match detail maps not-found error")
	_check(str(not_found_result.get("message", "")).contains("对局"), "match not-found error has Chinese message")

	var requests_before_401 := fake.requests.size()
	fake.responses.append(_ok_response(401, {"error": "UNAUTHORIZED"}))
	fake.responses.append(_ok_response(201, _guest_payload(PLAYER_ID_TWO, TEST_TOKEN_NEW)))
	fake.responses.append(_ok_response(200, _match_detail_payload(true)))
	var recovered_result: Dictionary = await client.get_match(MATCH_ID)
	_check(bool(recovered_result.get("ok", false)), "match detail recovers after one 401 rebuild")
	_check(client.session.player_id == PLAYER_ID_TWO and client.session.access_token == TEST_TOKEN_NEW, "match detail 401 updates rebuilt session")
	_check(fake.requests.size() == requests_before_401 + 3, "match detail 401 performs one guest rebuild and one retry")
	var retry_request: Dictionary = fake.requests[fake.requests.size() - 1]
	var retry_headers: PackedStringArray = retry_request.get("headers", PackedStringArray())
	_check(retry_headers.has("Authorization: Bearer " + TEST_TOKEN_NEW), "match detail 401 retry uses rebuilt bearer token")


func _test_player_match_list() -> void:
	_clear_path(TEST_SESSION_PATH)
	var context := _new_client([], true)
	var client: WarfireBackendClient = context["client"]
	var fake: FakeTransport = context["fake"]
	client.session.save(PLAYER_ID, "测试游客", TEST_TOKEN_OLD, TEST_SESSION_PATH)

	fake.responses.append(_ok_response(200, [_player_match_summary_payload()]))
	var default_result: Dictionary = await client.list_my_matches()
	var default_data: Array = default_result.get("data", []) if default_result.get("data") is Array else []
	var default_entry := _first_dict(default_data)
	_check(bool(default_result.get("ok", false)) and default_data.size() == 1, "match list validates one summary")
	_check(str(default_entry.get("matchId", "")) == MATCH_ID and str(default_entry.get("replayStatus", "")) == "READY" and default_entry.get("mapTitle") == null, "match list preserves normalized fields and null map title")
	var default_request: Dictionary = fake.requests[fake.requests.size() - 1]
	_check(str(default_request.get("method", "")) == "GET" and str(default_request.get("url", "")).ends_with("/api/v1/players/me/matches?limit=20"), "match list default request uses limit 20")
	var default_headers: PackedStringArray = default_request.get("headers", PackedStringArray())
	_check(default_headers.has("Authorization: Bearer " + TEST_TOKEN_OLD), "match list request carries bearer token")

	fake.responses.append(_ok_response(200, []))
	var empty_result: Dictionary = await client.list_my_matches(7)
	_check(bool(empty_result.get("ok", false)) and empty_result.get("data", null) is Array and (empty_result.get("data", []) as Array).is_empty(), "match list accepts empty array")
	var empty_request: Dictionary = fake.requests[fake.requests.size() - 1]
	_check(str(empty_request.get("url", "")).ends_with("/api/v1/players/me/matches?limit=7"), "match list custom limit is encoded in query")

	fake.responses.append(_ok_response(200, []))
	fake.responses.append(_ok_response(200, []))
	var min_result: Dictionary = await client.list_my_matches(1)
	var min_request: Dictionary = fake.requests[fake.requests.size() - 1]
	var max_result: Dictionary = await client.list_my_matches(100)
	var max_request: Dictionary = fake.requests[fake.requests.size() - 1]
	_check(bool(min_result.get("ok", false)) and str(min_request.get("url", "")).ends_with("?limit=1"), "match list accepts lower limit boundary 1")
	_check(bool(max_result.get("ok", false)) and str(max_request.get("url", "")).ends_with("?limit=100"), "match list accepts upper limit boundary 100")

	var requests_before_invalid := fake.requests.size()
	for invalid_limit in [0, 101, -1, 1.5, "20", true]:
		var invalid_result: Dictionary = await client.list_my_matches(invalid_limit)
		_check(str(invalid_result.get("error", "")) == "LIMIT_INVALID", "match list rejects invalid limit: %s" % str(invalid_limit))
	_check(fake.requests.size() == requests_before_invalid, "invalid match list limits send no network request")

	var missing_field: Dictionary = _player_match_summary_payload()
	missing_field.erase("replayStatus")
	fake.responses.append(_ok_response(200, [missing_field]))
	var missing_field_result: Dictionary = await client.list_my_matches()
	_check(str(missing_field_result.get("error", "")) == "BACKEND_RESPONSE_INVALID", "match list missing field fails closed")

	var wrong_type: Dictionary = _player_match_summary_payload()
	wrong_type["teamNo"] = "1"
	fake.responses.append(_ok_response(200, [wrong_type]))
	var wrong_type_result: Dictionary = await client.list_my_matches()
	_check(str(wrong_type_result.get("error", "")) == "BACKEND_RESPONSE_INVALID", "match list wrong field type fails closed")

	fake.responses.append(_ok_response(200, {"matches": []}))
	var non_array_result: Dictionary = await client.list_my_matches()
	_check(str(non_array_result.get("error", "")) == "BACKEND_RESPONSE_INVALID", "match list non-array response fails closed")

	var requests_before_401 := fake.requests.size()
	fake.responses.append(_ok_response(401, {"error": "UNAUTHORIZED"}))
	fake.responses.append(_ok_response(201, _guest_payload(PLAYER_ID_TWO, TEST_TOKEN_NEW_TWO)))
	fake.responses.append(_ok_response(200, [_player_match_summary_payload()]))
	var recovered_result: Dictionary = await client.list_my_matches(5)
	_check(bool(recovered_result.get("ok", false)), "match list recovers after one 401 rebuild")
	_check(client.session.player_id == PLAYER_ID_TWO and client.session.access_token == TEST_TOKEN_NEW_TWO, "match list 401 updates rebuilt session")
	_check(fake.requests.size() == requests_before_401 + 3, "match list 401 performs one guest rebuild and one retry")
	var retry_request: Dictionary = fake.requests[fake.requests.size() - 1]
	var retry_headers: PackedStringArray = retry_request.get("headers", PackedStringArray())
	_check(str(retry_request.get("url", "")).ends_with("/api/v1/players/me/matches?limit=5"), "match list 401 retry preserves query")
	_check(retry_headers.has("Authorization: Bearer " + TEST_TOKEN_NEW_TWO), "match list 401 retry uses rebuilt bearer token")


func _test_schema_fail_closed() -> void:
	_clear_path(TEST_SESSION_PATH)
	var context := _new_client([], true)
	var client: WarfireBackendClient = context["client"]
	var fake: FakeTransport = context["fake"]
	var missing_token := _guest_payload(PLAYER_ID, TEST_TOKEN_OLD)
	missing_token.erase("accessToken")
	fake.responses.append(_ok_response(201, missing_token))
	var missing_result: Dictionary = await client.create_guest()
	_check(str(missing_result.get("error", "")) == "BACKEND_RESPONSE_INVALID", "guest response missing field fails closed")
	var wrong_expiry := _guest_payload(PLAYER_ID, TEST_TOKEN_OLD)
	wrong_expiry["expiresInSeconds"] = "3600"
	fake.responses.append(_ok_response(201, wrong_expiry))
	var wrong_result: Dictionary = await client.create_guest()
	_check(str(wrong_result.get("error", "")) == "BACKEND_RESPONSE_INVALID", "guest response wrong field type fails closed")
	fake.responses.append({"ok": true, "http_status": 201, "body": "{broken", "error_code": "", "message": ""})
	var invalid_json_result: Dictionary = await client.create_guest()
	_check(str(invalid_json_result.get("error", "")) == "BACKEND_RESPONSE_JSON_INVALID", "invalid response JSON fails closed")

	fake.responses.append(_ok_response(201, _guest_payload(PLAYER_ID, TEST_TOKEN_OLD)))
	await client.create_guest()
	var bad_room := _room_payload()
	bad_room.erase("members")
	fake.responses.append(_ok_response(201, bad_room))
	var bad_room_result: Dictionary = await client.create_room("map.warfire_crossroads", 1, 1)
	_check(str(bad_room_result.get("error", "")) == "BACKEND_RESPONSE_INVALID", "room response missing members fails closed")
	fake.responses.append(_ok_response(200, {"rooms": []}))
	var bad_list_result: Dictionary = await client.list_rooms()
	_check(str(bad_list_result.get("error", "")) == "BACKEND_RESPONSE_INVALID", "non-array room list fails closed")
	var bad_profile := _profile_payload(PLAYER_ID, "测试游客")
	bad_profile.erase("playerId")
	fake.responses.append(_ok_response(200, bad_profile))
	var bad_profile_result: Dictionary = await client.get_profile()
	_check(str(bad_profile_result.get("error", "")) == "BACKEND_RESPONSE_INVALID", "profile response missing id fails closed")
	var bad_start := _start_match_payload()
	bad_start["serverPort"] = 0
	fake.responses.append(_ok_response(200, bad_start))
	var bad_start_result: Dictionary = await client.start_room(ROOM_ID)
	_check(str(bad_start_result.get("error", "")) == "BACKEND_RESPONSE_INVALID", "start response invalid port fails closed")
	var bad_ticket := _join_ticket_payload()
	bad_ticket.erase("matchId")
	fake.responses.append(_ok_response(200, bad_ticket))
	var bad_ticket_result: Dictionary = await client.get_join_ticket(ROOM_ID)
	_check(str(bad_ticket_result.get("error", "")) == "BACKEND_RESPONSE_INVALID", "ticket response missing match fails closed")
	var invalid_request: Dictionary = await client.create_room("map.warfire_crossroads", 0, 1)
	_check(str(invalid_request.get("error", "")) == "BACKEND_REQUEST_INVALID", "invalid request fails before transport")


func _test_http_error_mapping() -> void:
	_clear_path(TEST_SESSION_PATH)
	var context := _new_client([], true)
	var client: WarfireBackendClient = context["client"]
	var fake: FakeTransport = context["fake"]
	client.session.save(PLAYER_ID, "测试游客", TEST_TOKEN_OLD, TEST_SESSION_PATH)

	fake.responses.append(_ok_response(403, {"error": "ROOM_OWNER_REQUIRED"}))
	var forbidden: Dictionary = await client.start_room(ROOM_ID)
	_check(str(forbidden.get("error", "")) == "ROOM_OWNER_REQUIRED" and int(forbidden.get("http_status", 0)) == 403, "403 maps ROOM_OWNER_REQUIRED")
	_check(str(forbidden.get("message", "")).contains("房主"), "403 maps Chinese owner message")

	fake.responses.append(_ok_response(404, {"error": "MAP_NOT_FOUND"}))
	var not_found: Dictionary = await client.create_room("map.warfire_crossroads", 1, 1)
	_check(str(not_found.get("error", "")) == "MAP_NOT_FOUND" and int(not_found.get("http_status", 0)) == 404, "404 maps MAP_NOT_FOUND")
	_check(str(not_found.get("message", "")).contains("地图"), "404 maps Chinese map message")

	fake.responses.append(_ok_response(409, {"error": "TEAMS_NOT_BALANCED"}))
	var conflict: Dictionary = await client.start_room(ROOM_ID)
	_check(str(conflict.get("error", "")) == "TEAMS_NOT_BALANCED" and int(conflict.get("http_status", 0)) == 409, "409 maps TEAMS_NOT_BALANCED")
	_check(str(conflict.get("message", "")).contains("人数"), "409 maps Chinese balance message")

	fake.responses.append(_ok_response(409, {"error": "MAP_SLOTS_UNSUPPORTED", "message": "MAP_SLOTS_UNSUPPORTED"}))
	var slot_conflict: Dictionary = await client.create_room("map.warfire_crossroads", 1, 4)
	_check(str(slot_conflict.get("error", "")) == "MAP_SLOTS_UNSUPPORTED" and int(slot_conflict.get("http_status", 0)) == 409, "409 maps MAP_SLOTS_UNSUPPORTED")
	_check(str(slot_conflict.get("message", "")).contains("地图") and str(slot_conflict.get("message", "")).contains("人数"), "409 maps Chinese map-slot capacity message")

	fake.responses.append(_ok_response(503, {"error": "CONTENT_CATALOG_NOT_CONFIGURED"}))
	var unavailable: Dictionary = await client.create_room("map.warfire_crossroads", 1, 1)
	_check(str(unavailable.get("error", "")) == "CONTENT_CATALOG_NOT_CONFIGURED" and int(unavailable.get("http_status", 0)) == 503, "503 maps catalog configuration error")
	fake.responses.append(_ok_response(409, {"error": "FUTURE_UNKNOWN_CODE", "message": "unmapped"}))
	var unknown: Dictionary = await client.start_room(ROOM_ID)
	_check(str(unknown.get("error", "")) == "BACKEND_UNKNOWN_ERROR", "unknown business error fails closed")
	fake.responses.append(_ok_response(409, {"status": 409, "error": "Conflict", "message": "TEAMS_NOT_BALANCED"}))
	var message_code: Dictionary = await client.start_room(ROOM_ID)
	_check(str(message_code.get("error", "")) == "TEAMS_NOT_BALANCED", "extracts known code embedded in server message")
	fake.responses.append(_ok_response(500, {"timestamp": "2026-12-16T00:00:00Z"}))
	var server_error: Dictionary = await client.get_profile()
	_check(str(server_error.get("error", "")) == "BACKEND_SERVER_ERROR" and int(server_error.get("http_status", 0)) == 500, "500 falls back to server error")
	fake.responses.append({"ok": true, "http_status": 400, "body": "", "error_code": "", "message": ""})
	var bad_request: Dictionary = await client.get_profile()
	_check(str(bad_request.get("error", "")) == "BACKEND_BAD_REQUEST", "400 without body maps bad request")
	for raw_case in [
		[400, "BAD_REQUEST", "BACKEND_BAD_REQUEST"],
		[403, "FORBIDDEN", "BACKEND_FORBIDDEN"],
		[404, "NOT_FOUND", "BACKEND_NOT_FOUND"],
		[409, "CONFLICT", "BACKEND_CONFLICT"],
		[503, "SERVICE_UNAVAILABLE", "BACKEND_SERVER_ERROR"],
	]:
		fake.responses.append(_ok_response(int(raw_case[0]), {"error": str(raw_case[1]), "message": str(raw_case[1])}))
		var alias_result: Dictionary = await client.get_profile()
		_check(str(alias_result.get("error", "")) == str(raw_case[2]), "control-plane generic error alias maps: %s" % str(raw_case[1]))

	for code in WarfireBackendClient.KNOWN_ERROR_CODES:
		var message := WarfireBackendClient.user_message_for_code(code)
		_check(not message.is_empty() and message != WarfireBackendClient.user_message_for_code("BACKEND_UNKNOWN_ERROR"), "known error has Chinese user message: %s" % code)


func _test_timeout_unreachable_and_cancel() -> void:
	var context := _new_client([], true)
	var client: WarfireBackendClient = context["client"]
	var fake: FakeTransport = context["fake"]
	client.session.save(PLAYER_ID, "测试游客", TEST_TOKEN_OLD, TEST_SESSION_PATH)

	fake.responses.append(_transport_failure("REQUEST_TIMEOUT"))
	var timeout_result: Dictionary = await client.get_profile()
	_check(str(timeout_result.get("error", "")) == "REQUEST_TIMEOUT", "timeout maps REQUEST_TIMEOUT")
	_check(str(timeout_result.get("message", "")).contains("超时"), "timeout has Chinese user message")
	fake.responses.append(_transport_failure("NETWORK_UNREACHABLE"))
	var unreachable_result: Dictionary = await client.get_profile()
	_check(str(unreachable_result.get("error", "")) == "NETWORK_UNREACHABLE", "unreachable maps NETWORK_UNREACHABLE")
	_check(str(unreachable_result.get("message", "")).contains("无法连接"), "unreachable has Chinese user message")
	client.cancel_pending_request()
	_check(fake.cancel_calls == 1, "cancel delegates to active transport")


func _test_401_single_reauth() -> void:
	_clear_path(TEST_SESSION_PATH)
	var context := _new_client([], true)
	var client: WarfireBackendClient = context["client"]
	var fake: FakeTransport = context["fake"]
	client.session.save(PLAYER_ID, "测试游客", TEST_TOKEN_OLD, TEST_SESSION_PATH)
	fake.responses.append(_ok_response(401, {"error": "UNAUTHORIZED"}))
	fake.responses.append(_ok_response(201, _guest_payload(PLAYER_ID_TWO, TEST_TOKEN_NEW)))
	fake.responses.append(_ok_response(200, _profile_payload(PLAYER_ID_TWO, "新游客")))
	var result: Dictionary = await client.get_profile()
	_check(bool(result.get("ok", false)), "401 recovers after single guest identity rebuild")
	_check(client.session.player_id == PLAYER_ID_TWO and client.session.access_token == TEST_TOKEN_NEW, "401 rebuild replaces private session")
	_check(fake.requests.size() == 3, "401 recovery performs one rebuild and one retry")
	_check(str(fake.requests[0].get("url", "")).ends_with("/api/v1/profile/me"), "401 first request is original API")
	_check(str(fake.requests[1].get("url", "")).ends_with("/api/v1/auth/guest"), "401 rebuild calls guest endpoint")
	_check(str(fake.requests[2].get("url", "")).ends_with("/api/v1/profile/me"), "401 retry replays original API")
	var first_headers: PackedStringArray = fake.requests[0].get("headers", PackedStringArray())
	var retry_headers: PackedStringArray = fake.requests[2].get("headers", PackedStringArray())
	_check(first_headers.has("Authorization: Bearer " + TEST_TOKEN_OLD), "401 first request uses old bearer token")
	_check(retry_headers.has("Authorization: Bearer " + TEST_TOKEN_NEW), "401 retry uses rebuilt bearer token")
	var saved_text := FileAccess.get_file_as_string(TEST_SESSION_PATH)
	_check(not saved_text.contains(TEST_TOKEN_OLD) and saved_text.contains(TEST_TOKEN_NEW), "401 rebuild replaces persisted private session")


func _test_401_repeated_rebuild_is_bounded() -> void:
	_clear_path(TEST_SESSION_PATH)
	var context := _new_client([], true)
	var client: WarfireBackendClient = context["client"]
	var fake: FakeTransport = context["fake"]
	client.session.save(PLAYER_ID, "测试游客", TEST_TOKEN_OLD, TEST_SESSION_PATH)
	fake.responses.append(_ok_response(401, {"error": "UNAUTHORIZED"}))
	fake.responses.append(_ok_response(201, _guest_payload(PLAYER_ID_TWO, TEST_TOKEN_NEW_TWO)))
	fake.responses.append(_ok_response(401, {"error": "UNAUTHORIZED"}))
	var result: Dictionary = await client.get_profile()
	_check(not bool(result.get("ok", true)), "persistent 401 fails after one rebuild")
	_check(str(result.get("error", "")) == "AUTH_UNAUTHORIZED", "persistent 401 returns AUTH_UNAUTHORIZED")
	var guest_requests := 0
	for request in fake.requests:
		if str(request.get("url", "")).ends_with("/api/v1/auth/guest"):
			guest_requests += 1
	_check(guest_requests == 1, "persistent 401 rebuilds guest identity at most once")
	_check(fake.requests.size() == 3, "persistent 401 stops after one retry")
	_check(not client.session.has_session() and not FileAccess.file_exists(TEST_SESSION_PATH), "persistent 401 clears private session")


func _test_secret_redaction() -> void:
	_clear_path(TEST_SESSION_PATH)
	var context := _new_client([], true)
	var client: WarfireBackendClient = context["client"]
	var fake: FakeTransport = context["fake"]
	fake.responses.append(_ok_response(201, _guest_payload(PLAYER_ID, TEST_TOKEN_OLD)))
	fake.responses.append(_ok_response(200, _start_match_payload()))
	fake.responses.append(_ok_response(500, {"error": "UNKNOWN", "message": TEST_TOKEN_OLD}))
	await client.create_guest()
	await client.start_room(ROOM_ID)
	var error_result: Dictionary = await client.get_profile()
	var safe_logs := str(client.get_log_entries())
	_check(not safe_logs.contains(TEST_TOKEN_OLD), "access token never appears in logs")
	_check(not safe_logs.contains(TEST_TICKET), "join ticket never appears in logs")
	_check(not str(error_result.get("message", "")).contains(TEST_TOKEN_OLD), "server message cannot leak access token into user error")


func _new_client(responses: Array, configured: bool) -> Dictionary:
	var fake := FakeTransport.new()
	fake.responses = responses.duplicate(true)
	var client := WarfireBackendClient.new()
	client.session_path = TEST_SESSION_PATH
	client.timeout_seconds = 0.5
	var config: Dictionary = {}
	if configured:
		config = {"base_url": "http://backend.test:8080"}
	else:
		config = {"configured": false, "error": "BACKEND_NOT_CONFIGURED", "message": "未配置联机后端"}
	client.configure(config, fake)
	_clients.append(client)
	_transports.append(fake)
	return {"client": client, "fake": fake}


func _guest_payload(player_id: String, token: String) -> Dictionary:
	return {
		"playerId": player_id,
		"nickname": "测试游客",
		"accessToken": token,
		"expiresInSeconds": 86400,
	}


func _profile_payload(player_id: String, nickname: String) -> Dictionary:
	return {"playerId": player_id, "nickname": nickname}


func _match_detail_payload(ended: bool = true) -> Dictionary:
	var result_value: Variant = null
	var metadata_value: Variant = null
	if ended:
		result_value = {
			"outcome": "WIN",
			"winnerTeamId": 1,
			"settledAt": UPDATED_AT,
		}
		metadata_value = {
			"formatVersion": 1,
			"sha256": TEST_SHA256,
			"sizeBytes": 0,
			"durationMs": 0,
			"status": "READY",
			"downloadAvailable": false,
		}
	return {
		"matchId": MATCH_ID,
		"status": "ENDED" if ended else "RUNNING",
		"createdAt": CREATED_AT,
		"startedAt": CREATED_AT,
		"endedAt": UPDATED_AT if ended else null,
		"protocolVersion": 1,
		"simulationVersion": "0.1.3",
		"gameBuild": "0.1.0-dev",
		"rulesetVersion": null,
		"contentCatalogHash": TEST_CATALOG_HASH,
		"tickRate": 20,
		"room": {
			"id": ROOM_ID,
			"roomCode": "ABCD1234",
			"ownerPlayerId": PLAYER_ID,
			"status": "CLOSED" if ended else "IN_MATCH",
			"slotsPerTeam": 1,
			"maxPlayers": 2,
			"createdAt": CREATED_AT,
			"updatedAt": UPDATED_AT,
		},
		"map": {
			"mapId": "map.warfire_crossroads",
			"mapRevision": 1,
			"title": null,
			"mapSha256": TEST_SHA256,
			"mapLogicalHash": null,
			"mapPresentationHash": null,
			"mapRootHash": null,
		},
		"result": result_value,
		"players": [{
			"playerId": PLAYER_ID,
			"nickname": null,
			"teamNo": 1,
			"seatNo": 1,
			"role": "PLAYER",
			"finalStatus": "WINNER" if ended else "ACTIVE",
			"outcome": "WIN" if ended else null,
			"civilizationId": "civilization.han",
			"civilizationPackVersion": "0.1.0",
			"civilizationPackHash": TEST_CATALOG_HASH,
		}],
		"replay": {
			"status": "READY" if ended else "PENDING",
			"metadata": metadata_value,
		},
	}


func _player_match_summary_payload() -> Dictionary:
	return {
		"matchId": MATCH_ID,
		"roomId": ROOM_ID,
		"roomCode": "ABCD1234",
		"mapId": "map.warfire_crossroads",
		"mapRevision": 1,
		"mapTitle": null,
		"status": "ENDED",
		"createdAt": CREATED_AT,
		"startedAt": CREATED_AT,
		"endedAt": UPDATED_AT,
		"teamNo": 1,
		"seatNo": 1,
		"outcome": "WIN",
		"winnerTeamId": 1,
		"replayStatus": "READY",
	}


func _room_summary_payload() -> Dictionary:
	return {
		"id": ROOM_ID,
		"roomCode": "ABCD1234",
		"ownerPlayerId": PLAYER_ID,
		"status": "OPEN",
		"mapId": "map.warfire_crossroads",
		"mapRevision": 1,
		"slotsPerTeam": 1,
		"maxPlayers": 2,
		"memberCount": 1,
		"createdAt": CREATED_AT,
	}


func _room_payload() -> Dictionary:
	return {
		"id": ROOM_ID,
		"roomCode": "ABCD1234",
		"ownerPlayerId": PLAYER_ID,
		"status": "OPEN",
		"mapId": "map.warfire_crossroads",
		"mapRevision": 1,
		"slotsPerTeam": 1,
		"maxPlayers": 2,
		"members": [{
			"playerId": PLAYER_ID,
			"nickname": "测试游客",
			"teamNo": 1,
			"seatNo": 1,
			"ready": false,
			"owner": true,
		}],
		"createdAt": CREATED_AT,
		"updatedAt": UPDATED_AT,
	}


func _start_match_payload() -> Dictionary:
	return {
		"roomId": ROOM_ID,
		"matchId": MATCH_ID,
		"matchStatus": "RUNNING",
		"serverHost": "127.0.0.1",
		"serverPort": 17777,
		"protocolVersion": 1,
		"contentCatalogHash": TEST_CATALOG_HASH,
		"joinTicket": TEST_TICKET,
		"mapId": "map.warfire_crossroads",
		"mapRevision": 1,
		"rngSeed": 20261213,
	}


func _join_ticket_payload() -> Dictionary:
	return {
		"roomId": ROOM_ID,
		"matchId": MATCH_ID,
		"serverHost": "127.0.0.1",
		"serverPort": 17777,
		"protocolVersion": 1,
		"contentCatalogHash": TEST_CATALOG_HASH,
		"joinTicket": TEST_TICKET,
	}


func _spectator_ticket_payload() -> Dictionary:
	var payload := _join_ticket_payload()
	payload["role"] = "SPECTATOR"
	return payload


func _ok_response(status: int, payload: Variant) -> Dictionary:
	var body := ""
	if payload != null:
		body = JSON.stringify(payload, "", true)
	return {
		"ok": true,
		"http_status": status,
		"body": body,
		"error_code": "",
		"message": "",
	}


func _transport_failure(error_code: String) -> Dictionary:
	return {
		"ok": false,
		"http_status": 0,
		"body": "",
		"error_code": error_code,
		"message": "fake transport failure",
	}


func _read_json(path: String) -> Dictionary:
	if not FileAccess.file_exists(path):
		return {}
	var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(path))
	return parsed if parsed is Dictionary else {}


func _first_dict(entries: Variant) -> Dictionary:
	if not entries is Array:
		return {}
	var values: Array = entries
	if values.is_empty() or not values[0] is Dictionary:
		return {}
	return values[0]


func _write_json(path: String, value: Variant) -> void:
	_write_text(path, JSON.stringify(value, "", true))


func _write_text(path: String, text: String) -> void:
	var file := FileAccess.open(path, FileAccess.WRITE)
	if file == null:
		return
	file.store_string(text)
	file.close()


func _clear_path(path: String) -> void:
	if FileAccess.file_exists(path):
		DirAccess.remove_absolute(ProjectSettings.globalize_path(path))


func _clear_test_files() -> void:
	_clear_path(TEST_SESSION_PATH)
	_clear_path(TEST_CONFIG_PATH)


func _cleanup() -> void:
	_clear_test_files()
	for client in _clients:
		if is_instance_valid(client):
			client.free()
	for fake in _transports:
		if is_instance_valid(fake):
			fake.free()
	_clients.clear()
	_transports.clear()


func _check(condition: bool, message: String) -> void:
	checks += 1
	if not condition:
		failures.append(message)
