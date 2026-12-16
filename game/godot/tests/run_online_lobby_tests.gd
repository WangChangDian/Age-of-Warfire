extends SceneTree

const BOOT_SCENE := "res://scenes/boot/Boot.tscn"
const MOCK_BASE_URL := "http://127.0.0.1:8080"
const OWNER_SESSION_PATH := "user://online_lobby_test_owner_session.json"
const MEMBER_SESSION_PATH := "user://online_lobby_test_member_session.json"
const PLAYER_ONE := "11111111-1111-4111-8111-111111111111"
const PLAYER_TWO := "22222222-2222-4222-8222-222222222222"
const PLAYER_THREE := "33333333-3333-4333-8333-333333333333"
const TOKEN_ONE := "SECRET-TOKEN-ONE-DO-NOT-LOG"
const TOKEN_TWO := "SECRET-TOKEN-TWO-DO-NOT-LOG"
const TOKEN_THREE := "SECRET-TOKEN-THREE-DO-NOT-LOG"
const CREATED_AT := "2026-12-16T00:00:00Z"
const UPDATED_AT := "2026-12-16T00:00:05Z"

var checks: int = 0
var failures: Array[String] = []
var launch_events: int = 0
var _had_network_session := false
var _previous_network_session := ""


class MockControlPlaneTransport extends WarfireBackendTransport:
	signal held_request_released

	var catalog_hash: String
	var requests: Array = []
	var players: Dictionary = {}
	var token_to_player: Dictionary = {}
	var rooms: Dictionary = {}
	var room_order: Array = []
	var player_matches: Array = []
	var match_details: Dictionary = {}
	var forced_errors: Array = []
	var guest_index: int = 0
	var room_serial: int = 0
	var match_serial: int = 0
	var hold_next_path: String = ""
	var held_request_started: bool = false
	var held_request_cancelled: bool = false
	var cancel_calls: int = 0
	var _held_pending: bool = false
	var guest_defs: Array = [
		{"id": "11111111-1111-4111-8111-111111111111", "nickname": "PilotOne", "token": "SECRET-TOKEN-ONE-DO-NOT-LOG"},
		{"id": "33333333-3333-4333-8333-333333333333", "nickname": "PilotThree", "token": "SECRET-TOKEN-THREE-DO-NOT-LOG"},
		{"id": "44444444-4444-4444-8444-444444444444", "nickname": "PilotFour", "token": "SECRET-TOKEN-FOUR-DO-NOT-LOG"},
	]

	func _init(hash_value: String) -> void:
		catalog_hash = hash_value

	func execute(request: Dictionary) -> Dictionary:
		var method := str(request.get("method", ""))
		var url := str(request.get("url", ""))
		var path := url.trim_prefix(MOCK_BASE_URL)
		var base_path := path.get_slice("?", 0)
		var body_text := str(request.get("body", ""))
		requests.append({"method": method, "path": path, "url": url, "body": body_text})
		var hold_path := hold_next_path.get_slice("?", 0)
		if not hold_path.is_empty() and base_path == hold_path:
			hold_next_path = ""
			held_request_started = true
			held_request_cancelled = false
			_held_pending = true
			await held_request_released
			var was_cancelled := held_request_cancelled
			_held_pending = false
			held_request_started = false
			if was_cancelled:
				return {
					"ok": false,
					"http_status": 0,
					"body": "",
					"error_code": "REQUEST_CANCELLED",
					"message": "操作已取消",
				}
		var player_id := ""
		if base_path != "/api/v1/auth/guest":
			player_id = _authenticated_player(request)
			if player_id.is_empty():
				return _http_response(401, {"error": "UNAUTHORIZED", "message": "UNAUTHORIZED"})
		var forced := _take_forced_error(method, path)
		if not forced.is_empty():
			return _http_response(int(forced.get("status", 409)), {"error": str(forced.get("code", "CONFLICT")), "message": str(forced.get("code", "CONFLICT"))})
		if method == "POST" and path == "/api/v1/auth/guest":
			return _create_guest()
		if method == "GET" and base_path == "/api/v1/profile/me":
			return _get_profile(player_id)
		if method == "PATCH" and base_path == "/api/v1/profile/me":
			return _update_profile(player_id, _parse_body(body_text))
		if method == "GET" and base_path == "/api/v1/players/me/matches":
			return _list_my_matches(path)
		if method == "GET" and base_path.begins_with("/api/v1/matches/"):
			return _get_match(base_path.trim_prefix("/api/v1/matches/"), player_id)
		if method == "GET" and path == "/api/v1/rooms":
			return _list_rooms()
		if method == "POST" and path == "/api/v1/rooms":
			return _create_room(player_id, _parse_body(body_text))
		var parts := base_path.trim_prefix("/api/v1/rooms/").split("/")
		if parts.is_empty() or not rooms.has(parts[0]):
			return _http_response(404, {"error": "ROOM_NOT_FOUND", "message": "ROOM_NOT_FOUND"})
		var room_id := parts[0]
		var action := parts[1] if parts.size() > 1 else ""
		if action.is_empty() and method == "GET":
			return _http_response(200, room_response(room_id))
		if action == "join" and method == "POST":
			return _join_room(room_id, player_id)
		if action == "leave" and method == "POST":
			return _leave_room(room_id, player_id)
		if action == "ready" and method == "POST":
			return _set_ready(room_id, player_id, bool(_parse_body(body_text).get("ready", false)))
		if action == "start" and method == "POST":
			return _start_room(room_id, player_id)
		if action == "join-ticket" and method == "GET":
			return _join_ticket(room_id, player_id)
		return _http_response(404, {"error": "NOT_FOUND", "message": "NOT_FOUND"})

	func _get_profile(player_id: String) -> Dictionary:
		if not players.has(player_id):
			return _http_response(404, {"error": "PROFILE_NOT_FOUND", "message": "PROFILE_NOT_FOUND"})
		return _http_response(200, {"playerId": player_id, "nickname": str(players.get(player_id, ""))})

	func _update_profile(player_id: String, body: Dictionary) -> Dictionary:
		var nickname_value: Variant = body.get("nickname")
		if not nickname_value is String:
			return _http_response(400, {"error": "BAD_REQUEST", "message": "BAD_REQUEST"})
		var nickname := str(nickname_value)
		if nickname.length() < 2 or nickname.length() > 32 or nickname.strip_edges().is_empty():
			return _http_response(400, {"error": "BAD_REQUEST", "message": "BAD_REQUEST"})
		players[player_id] = nickname
		for room_value in rooms.values():
			if not room_value is Dictionary:
				continue
			var room: Dictionary = room_value
			for member_value in room.get("members", []):
				if member_value is Dictionary and str((member_value as Dictionary).get("playerId", "")) == player_id:
					(member_value as Dictionary)["nickname"] = nickname
		return _get_profile(player_id)

	func _list_my_matches(path: String) -> Dictionary:
		var limit := 20
		var query := path.get_slice("?", 1)
		if not query.is_empty():
			for pair in query.split("&"):
				if pair.begins_with("limit="):
					var raw_limit := pair.trim_prefix("limit=")
					if not raw_limit.is_valid_int():
						return _http_response(400, {"error": "LIMIT_INVALID", "message": "LIMIT_INVALID"})
					limit = int(raw_limit)
					if limit < 1 or limit > 100:
						return _http_response(400, {"error": "LIMIT_INVALID", "message": "LIMIT_INVALID"})
		var summaries: Array = []
		for entry in player_matches:
			if summaries.size() >= limit:
				break
			if entry is Dictionary:
				summaries.append((entry as Dictionary).duplicate(true))
		return _http_response(200, summaries)

	func _get_match(match_id: String, player_id: String) -> Dictionary:
		if not match_details.has(match_id):
			return _http_response(404, {"error": "MATCH_NOT_FOUND", "message": "MATCH_NOT_FOUND"})
		var detail: Dictionary = match_details[match_id]
		var detail_players: Variant = detail.get("players")
		if detail_players is Array:
			for entry in detail_players:
				if entry is Dictionary and str((entry as Dictionary).get("playerId", "")) == player_id:
					return _http_response(200, detail.duplicate(true))
			return _http_response(403, {"error": "MATCH_PARTICIPANT_REQUIRED", "message": "MATCH_PARTICIPANT_REQUIRED"})
		return _http_response(200, detail.duplicate(true))

	func cancel() -> void:
		cancel_calls += 1
		if _held_pending:
			held_request_cancelled = true
			_held_pending = false
			held_request_released.emit()

	func hold_next(path: String) -> void:
		hold_next_path = path.get_slice("?", 0)
		held_request_started = false
		held_request_cancelled = false

	func release_held_request() -> void:
		if _held_pending:
			_held_pending = false
			held_request_released.emit()

	func add_player_match(summary: Dictionary) -> void:
		player_matches.append(summary.duplicate(true))

	func add_match_detail(detail: Dictionary) -> void:
		match_details[str(detail.get("matchId", ""))] = detail.duplicate(true)

	func push_forced_error(method: String, path: String, status: int, code: String) -> void:
		forced_errors.append({"method": method, "path": path, "status": status, "code": code})

	func invalidate_tokens() -> void:
		token_to_player.clear()

	func ensure_player(player_id: String, nickname: String, token: String) -> void:
		players[player_id] = nickname
		token_to_player[token] = player_id

	func add_member(room_id: String, player_id: String, team_no: int, seat_no: int, ready: bool = false) -> bool:
		if not rooms.has(room_id):
			return false
		var room: Dictionary = rooms[room_id]
		if str(room.get("status", "")) != "OPEN":
			return false
		for member in room.get("members", []):
			if str(member.get("playerId", "")) == player_id:
				return true
		var max_players := int(room.get("slotsPerTeam", 1)) * 2
		if room.get("members", []).size() >= max_players:
			return false
		room.get("members", []).append({
			"playerId": player_id,
			"nickname": str(players.get(player_id, player_id.left(8))),
			"teamNo": team_no,
			"seatNo": seat_no,
			"ready": ready,
		})
		room["updatedAt"] = UPDATED_AT
		return true

	func remove_member(room_id: String, player_id: String) -> void:
		if not rooms.has(room_id):
			return
		var room: Dictionary = rooms[room_id]
		var members: Array = room.get("members", [])
		for index in range(members.size() - 1, -1, -1):
			if str(members[index].get("playerId", "")) == player_id:
				members.remove_at(index)
		if str(room.get("ownerPlayerId", "")) == player_id:
			if members.is_empty():
				room["status"] = "CLOSED"
			else:
				room["ownerPlayerId"] = str(members[0].get("playerId", ""))
		room["updatedAt"] = UPDATED_AT

	func mark_in_match(room_id: String) -> String:
		var room: Dictionary = rooms[room_id]
		match_serial += 1
		var match_id := "66666666-6666-4666-8666-%012d" % match_serial
		room["status"] = "IN_MATCH"
		room["matchId"] = match_id
		room["updatedAt"] = UPDATED_AT
		return match_id

	func ticket_for(player_id: String) -> String:
		return "SECRET-MOCK-TICKET-%s-DO-NOT-LOG" % player_id.left(8)

	func room_response(room_id: String) -> Dictionary:
		var room: Dictionary = rooms[room_id]
		var members: Array = []
		for member in room.get("members", []):
			var copy: Dictionary = member.duplicate(true)
			copy["owner"] = str(copy.get("playerId", "")) == str(room.get("ownerPlayerId", ""))
			members.append(copy)
		return {
			"id": room.get("id", room_id),
			"roomCode": room.get("roomCode", ""),
			"ownerPlayerId": room.get("ownerPlayerId", ""),
			"status": room.get("status", "OPEN"),
			"mapId": room.get("mapId", ""),
			"mapRevision": int(room.get("mapRevision", 1)),
			"slotsPerTeam": int(room.get("slotsPerTeam", 1)),
			"maxPlayers": int(room.get("maxPlayers", 2)),
			"members": members,
			"createdAt": room.get("createdAt", CREATED_AT),
			"updatedAt": room.get("updatedAt", UPDATED_AT),
		}

	func _create_guest() -> Dictionary:
		if guest_index >= guest_defs.size():
			return _http_response(503, {"error": "SERVICE_UNAVAILABLE", "message": "SERVICE_UNAVAILABLE"})
		var guest: Dictionary = guest_defs[guest_index]
		guest_index += 1
		ensure_player(str(guest.get("id", "")), str(guest.get("nickname", "")), str(guest.get("token", "")))
		return _http_response(201, {
			"playerId": guest.get("id", ""),
			"nickname": guest.get("nickname", ""),
			"accessToken": guest.get("token", ""),
			"expiresInSeconds": 3600,
		})

	func _list_rooms() -> Dictionary:
		var summaries: Array = []
		for room_id in room_order:
			var room: Dictionary = rooms[room_id]
			if str(room.get("status", "")) != "OPEN":
				continue
			summaries.append({
				"id": room.get("id", room_id),
				"roomCode": room.get("roomCode", ""),
				"ownerPlayerId": room.get("ownerPlayerId", ""),
				"status": room.get("status", "OPEN"),
				"mapId": room.get("mapId", ""),
				"mapRevision": int(room.get("mapRevision", 1)),
				"slotsPerTeam": int(room.get("slotsPerTeam", 1)),
				"maxPlayers": int(room.get("maxPlayers", 2)),
				"memberCount": (room.get("members", []) as Array).size(),
				"createdAt": room.get("createdAt", CREATED_AT),
			})
		return _http_response(200, summaries)

	func _create_room(player_id: String, body: Dictionary) -> Dictionary:
		for existing in rooms.values():
			if str(existing.get("status", "")) in ["OPEN", "STARTING", "IN_MATCH"]:
				for member in existing.get("members", []):
					if str(member.get("playerId", "")) == player_id:
						return _http_response(409, {"error": "ALREADY_IN_ROOM", "message": "ALREADY_IN_ROOM"})
		room_serial += 1
		var room_id := "55555555-5555-4555-8555-%012d" % room_serial
		var slots := int(body.get("slotsPerTeam", 1))
		var room := {
			"id": room_id,
			"roomCode": "ROOM%04d" % room_serial,
			"ownerPlayerId": player_id,
			"status": "OPEN",
			"mapId": str(body.get("mapId", "")),
			"mapRevision": int(body.get("mapRevision", 1)),
			"slotsPerTeam": slots,
			"maxPlayers": slots * 2,
			"members": [],
			"createdAt": CREATED_AT,
			"updatedAt": UPDATED_AT,
		}
		rooms[room_id] = room
		room_order.append(room_id)
		add_member(room_id, player_id, 1, 1, false)
		return _http_response(201, room_response(room_id))

	func _join_room(room_id: String, player_id: String) -> Dictionary:
		var room: Dictionary = rooms[room_id]
		if str(room.get("status", "")) != "OPEN":
			return _http_response(409, {"error": "ROOM_NOT_OPEN", "message": "ROOM_NOT_OPEN"})
		for member in room.get("members", []):
			if str(member.get("playerId", "")) == player_id:
				return _http_response(200, room_response(room_id))
		var team_one := 0
		var team_two := 0
		for member in room.get("members", []):
			if int(member.get("teamNo", 0)) == 1:
				team_one += 1
			elif int(member.get("teamNo", 0)) == 2:
				team_two += 1
		var team_no := 1 if team_one <= team_two else 2
		var seat_no := 1
		for member in room.get("members", []):
			if int(member.get("teamNo", 0)) == team_no:
				seat_no = max(seat_no, int(member.get("seatNo", 0)) + 1)
		if not add_member(room_id, player_id, team_no, seat_no, false):
			return _http_response(409, {"error": "ROOM_FULL", "message": "ROOM_FULL"})
		return _http_response(200, room_response(room_id))

	func _leave_room(room_id: String, player_id: String) -> Dictionary:
		var room: Dictionary = rooms[room_id]
		if str(room.get("status", "")) != "OPEN":
			return _http_response(409, {"error": "ROOM_NOT_OPEN", "message": "ROOM_NOT_OPEN"})
		remove_member(room_id, player_id)
		return _http_response(204, null)

	func _set_ready(room_id: String, player_id: String, ready_value: bool) -> Dictionary:
		var room: Dictionary = rooms[room_id]
		if str(room.get("status", "")) != "OPEN":
			return _http_response(409, {"error": "ROOM_NOT_OPEN", "message": "ROOM_NOT_OPEN"})
		var found := false
		for member in room.get("members", []):
			if str(member.get("playerId", "")) == player_id:
				member["ready"] = ready_value
				found = true
				break
		if not found:
			return _http_response(404, {"error": "ROOM_MEMBER_NOT_FOUND", "message": "ROOM_MEMBER_NOT_FOUND"})
		room["updatedAt"] = UPDATED_AT
		return _http_response(200, room_response(room_id))

	func _start_room(room_id: String, player_id: String) -> Dictionary:
		var room: Dictionary = rooms[room_id]
		if str(room.get("ownerPlayerId", "")) != player_id:
			return _http_response(403, {"error": "ROOM_OWNER_REQUIRED", "message": "ROOM_OWNER_REQUIRED"})
		if str(room.get("status", "")) != "OPEN":
			return _http_response(409, {"error": "ROOM_NOT_OPEN", "message": "ROOM_NOT_OPEN"})
		var team_one := 0
		var team_two := 0
		for member in room.get("members", []):
			if int(member.get("teamNo", 0)) == 1:
				team_one += 1
			elif int(member.get("teamNo", 0)) == 2:
				team_two += 1
			if not bool(member.get("ready", false)):
				return _http_response(409, {"error": "MEMBERS_NOT_READY", "message": "MEMBERS_NOT_READY"})
		if team_one < 1 or team_one != team_two:
			return _http_response(409, {"error": "TEAMS_NOT_BALANCED", "message": "TEAMS_NOT_BALANCED"})
		var match_id := mark_in_match(room_id)
		return _http_response(200, {
			"roomId": room_id,
			"matchId": match_id,
			"matchStatus": "RUNNING",
			"serverHost": "127.0.0.1",
			"serverPort": 17777,
			"protocolVersion": WarfireGameProtocol.PROTOCOL_VERSION,
			"contentCatalogHash": catalog_hash,
			"joinTicket": ticket_for(player_id),
			"mapId": room.get("mapId", ""),
			"mapRevision": int(room.get("mapRevision", 1)),
			"rngSeed": 20261216,
		})

	func _join_ticket(room_id: String, player_id: String) -> Dictionary:
		var room: Dictionary = rooms[room_id]
		if str(room.get("status", "")) != "IN_MATCH":
			return _http_response(409, {"error": "ROOM_NOT_IN_MATCH", "message": "ROOM_NOT_IN_MATCH"})
		var is_member := false
		for member in room.get("members", []):
			if str(member.get("playerId", "")) == player_id:
				is_member = true
				break
		if not is_member:
			return _http_response(404, {"error": "ROOM_MEMBER_NOT_FOUND", "message": "ROOM_MEMBER_NOT_FOUND"})
		var match_id := str(room.get("matchId", ""))
		if match_id.is_empty():
			match_id = mark_in_match(room_id)
		return _http_response(200, {
			"roomId": room_id,
			"matchId": match_id,
			"serverHost": "127.0.0.1",
			"serverPort": 17777,
			"protocolVersion": WarfireGameProtocol.PROTOCOL_VERSION,
			"contentCatalogHash": catalog_hash,
			"joinTicket": ticket_for(player_id),
		})

	func _authenticated_player(request: Dictionary) -> String:
		for header in request.get("headers", []):
			var text := str(header)
			if text.begins_with("Authorization: Bearer "):
				var token := text.trim_prefix("Authorization: Bearer ")
				return str(token_to_player.get(token, ""))
		return ""

	func _take_forced_error(method: String, path: String) -> Dictionary:
		for index in range(forced_errors.size()):
			var entry: Dictionary = forced_errors[index]
			var target_path := str(entry.get("path", ""))
			if str(entry.get("method", "")) == method and (target_path == path or target_path == path.get_slice("?", 0)):
				forced_errors.remove_at(index)
				return entry
		return {}

	func _parse_body(text: String) -> Dictionary:
		if text.strip_edges().is_empty():
			return {}
		var parsed: Variant = JSON.parse_string(text)
		return parsed if parsed is Dictionary else {}

	func _http_response(status: int, payload: Variant) -> Dictionary:
		return {
			"ok": true,
			"http_status": status,
			"body": "" if payload == null else JSON.stringify(payload),
			"error_code": "",
			"message": "",
		}


func _initialize() -> void:
	call_deferred("_run")


func _run() -> void:
	_backup_network_session()
	_clear_test_files()
	var registry := WarfireContentRegistry.new()
	var load_errors := registry.load_pack("res://data/content_packs/core.base/manifest.json")
	_check(load_errors.is_empty(), "content pack loads for lobby tests")
	await _test_browser_room_and_polling_cleanup(registry)
	await _test_owner_start_handoff(registry)
	await _test_member_join_owner_transfer_and_handoff(registry)
	await _test_profile_ui(registry)
	await _test_offline_profile_ui(registry)
	_restore_network_session()
	_clear_test_files()
	if failures.is_empty():
		print("ONLINE LOBBY TESTS PASSED: %d checks" % checks)
		quit(0)
	else:
		print("ONLINE LOBBY TESTS FAILED: %d/%d checks failed" % [failures.size(), checks])
		for failure in failures:
			print(" - ", failure)
		quit(1)


func _test_browser_room_and_polling_cleanup(registry: WarfireContentRegistry) -> void:
	var transport := MockControlPlaneTransport.new(registry.catalog_hash)
	var boot := await _new_boot_with_client(transport, OWNER_SESSION_PATH)
	if boot == null:
		return
	var client := boot.backend_client
	_check(boot._lobby_mode == "single", "lobby defaults to single-player mode")
	_check(not boot._online_overlay_built, "online lobby is lazy-built")
	_check(transport.requests.is_empty(), "launching the lobby does not contact backend")
	_check(boot.online_mode_button.text == WarfireBoot.ONLINE_MODE_TEXT, "online mode entry is explicit")
	_check(boot.single_mode_button.text == WarfireBoot.SINGLE_MODE_TEXT, "single-player mode entry is explicit")
	_check(boot.difficulty_row.get_child_count() == 3, "online mode does not alter AI difficulty row")
	_check(boot.mode_hint_label.text == WarfireBoot.MODE_TEXT, "single mode hint is explicit")

	boot.online_mode_button.emit_signal("pressed")
	await _wait_frames(8)
	var panel := boot.online_lobby_overlay
	_check(panel != null and panel._ui_built, "online overlay builds on first entry")
	_check(boot._online_overlay_open and panel.visible, "online overlay opens from lobby")
	_check(panel.mouse_filter == Control.MOUSE_FILTER_STOP, "online overlay blocks underlying input")
	_check(boot.enter_button.disabled and boot.exit_app_button.disabled and boot.single_mode_button.disabled, "online overlay disables lobby controls")
	_check(boot.settings_button.disabled and boot.profile_entry_button.disabled, "online overlay disables utility entries")
	_check(boot.mode_hint_label.text == WarfireBoot.MODE_ONLINE_HINT_TEXT, "online mode explains room and 1V1-4V4 scope")
	_check(panel.view_tab_buttons.size() == 3, "online lobby exposes three top tabs")
	_check(str(panel.view_tab_buttons["rooms"].text) == WarfireOnlineLobbyPanel.TAB_ROOMS_TEXT and str(panel.view_tab_buttons["create"].text) == WarfireOnlineLobbyPanel.TAB_CREATE_TEXT and str(panel.view_tab_buttons["profile"].text) == WarfireOnlineLobbyPanel.TAB_PROFILE_TEXT, "top tabs use exact localized labels")
	_check(panel.current_view == "browser" and panel.left_list_panel.visible and not panel.right_create_panel.visible, "room-list tab is the default browser view")
	_check(panel.view_tab_buttons["rooms"].button_pressed and not panel.view_tab_buttons["create"].button_pressed, "room-list tab is visibly selected")
	panel.view_tab_buttons["create"].emit_signal("pressed")
	_check(panel.current_view == "browser" and not panel.left_list_panel.visible and panel.right_create_panel.visible and panel.browser_section.visible, "create-room tab swaps in the create form")
	_check(panel.create_room_button.text == WarfireOnlineLobbyPanel.CREATE_ROOM_TEXT and panel.view_tab_buttons["create"].button_pressed, "create tab highlights the primary create action")
	panel.view_tab_buttons["rooms"].emit_signal("pressed")
	_check(panel.left_list_panel.visible and not panel.right_create_panel.visible and panel.view_tab_buttons["rooms"].button_pressed, "room-list tab restores the room list")
	_check(panel.connection_status_dot != null and panel.connection_label.tooltip_text == client.base_url, "connection status exposes a dot and compact address tooltip")
	_check(client.session.player_id == PLAYER_ONE, "guest session is created when online lobby opens")
	_check(panel.guest_label.text.contains("PilotOne"), "online lobby shows guest identity")
	_check(panel.map_buttons.size() == 2, "map choices come from content registry")
	_check(panel.map_buttons.has("map.warfire_crossroads") and panel.map_buttons.has("map.warfire_grand_frontier"), "both canonical maps are available from registry")
	_check(str(panel.map_buttons["map.warfire_crossroads"].text).contains("烽火十字路"), "map option shows localized map name")
	_check(str(panel.map_buttons["map.warfire_grand_frontier"].text).contains("大战前线"), "second map option shows localized map name")
	_check(panel.slot_buttons.size() == 4 and panel.selected_slots_per_team == 1, "slot choices cover 1V1 through 4V4 with 1V1 default")
	_check(WarfireOnlineLobbyPanel.map_slot_capacity_from_definition(registry.get_map("map.warfire_crossroads")) == 1, "crossroads capacity derives from map spawns as 1V1")
	_check(WarfireOnlineLobbyPanel.map_slot_capacity_from_definition(registry.get_map("map.warfire_grand_frontier")) == 4, "grand frontier capacity derives from map spawns as 4V4")
	_check(panel._selected_map_capacity() == 1 and panel.slot_buttons[2].disabled and panel.slot_buttons[3].disabled and panel.slot_buttons[4].disabled, "crossroads disables unsupported slot choices")
	_check(panel.slots_capacity_label.text == "该地图最多支持 1V1", "crossroads shows explicit slot capacity hint")
	panel.slot_buttons[2].emit_signal("pressed")
	_check(panel.selected_slots_per_team == 1, "crossroads rejects unsupported slot selection")
	panel.map_buttons["map.warfire_grand_frontier"].emit_signal("pressed")
	_check(panel._selected_map_capacity() == 4 and not panel.slot_buttons[4].disabled and panel.slots_capacity_label.text == "该地图最多支持 4V4", "grand frontier enables 1V1 through 4V4 choices")
	panel.slot_buttons[4].emit_signal("pressed")
	_check(panel.selected_slots_per_team == 4, "grand frontier accepts 4V4 selection")
	panel.map_buttons["map.warfire_crossroads"].emit_signal("pressed")
	_check(panel.selected_slots_per_team == 1 and panel.slot_buttons[2].disabled and panel.slots_capacity_label.text == "该地图最多支持 1V1", "switching back to crossroads clamps slots and disables unsupported choices")
	panel.selected_slots_per_team = 2
	var requests_before_invalid_create := transport.requests.size()
	panel.create_room_button.emit_signal("pressed")
	_check(panel.current_view == "browser" and transport.requests.size() == requests_before_invalid_create, "client blocks unsupported map-slot create before HTTP request")
	_check(panel.feedback_label.text == "该地图最多支持 1V1", "client explains why unsupported slot create was blocked")
	panel.selected_slots_per_team = 1
	panel._refresh_create_selection()
	_check(panel.return_button.text == WarfireOnlineLobbyPanel.RETURN_TO_SINGLE_TEXT, "online overlay exposes return-to-single action")
	panel.apply_safe_area({"left": 10.0, "top": 4.0, "right": 6.0, "bottom": 8.0})
	_check(panel.safe_area.get_theme_constant("margin_left") == 34, "online overlay applies left safe area inset")
	_check(panel.safe_area.get_theme_constant("margin_top") == 20, "online overlay applies top safe area inset")

	transport.invalidate_tokens()
	panel.refresh_rooms_button.emit_signal("pressed")
	await _wait_frames(8)
	_check(client.session.player_id == PLAYER_THREE, "401 refresh restores guest identity exactly once")
	_check(panel.guest_label.text.contains("PilotThree"), "guest label refreshes after 401 identity rebuild")
	_check(panel.current_view == "browser", "room list refresh succeeds after 401 recovery")

	transport.push_forced_error("POST", "/api/v1/rooms", 409, "ALREADY_IN_ROOM")
	panel.create_room_button.emit_signal("pressed")
	await _wait_frames(5)
	_check(panel.current_view == "browser", "failed room creation stays in browser")
	_check(panel.feedback_label.text.contains("其他房间"), "room error is translated to clear Chinese guidance")

	panel.map_buttons["map.warfire_grand_frontier"].emit_signal("pressed")
	panel.slot_buttons[4].emit_signal("pressed")
	transport.push_forced_error("POST", "/api/v1/rooms", 409, "MAP_SLOTS_UNSUPPORTED")
	panel.create_room_button.emit_signal("pressed")
	await _wait_frames(5)
	_check(panel.feedback_label.text.contains("不支持所选人数"), "server map-slot rejection is shown in Chinese")

	panel.map_buttons["map.warfire_grand_frontier"].emit_signal("pressed")
	panel.slot_buttons[2].emit_signal("pressed")
	panel.create_room_button.emit_signal("pressed")
	await _wait_frames(8)
	_check(panel.current_view == "room", "successful room creation opens room page")
	_check(not panel.current_room.is_empty(), "room page stores validated room state")
	var create_request := _last_request(transport, "POST", "/api/v1/rooms")
	var create_body: Variant = JSON.parse_string(str(create_request.get("body", "")))
	_check(create_body is Dictionary and str(create_body.get("mapId", "")) == "map.warfire_grand_frontier", "create room uses selected registry map")
	_check(create_body is Dictionary and int(create_body.get("mapRevision", 0)) == 1 and int(create_body.get("slotsPerTeam", 0)) == 2, "create room sends centralized map revision and selected slots")
	_check(panel.start_button.visible and panel.start_button.disabled, "owner start is visible but blocked for unbalanced room")
	_check(panel.start_requirement_label.text == WarfireOnlineLobbyPanel.START_REQUIREMENT_UNBALANCED_TEXT, "owner sees exact balance requirement")
	_check(not panel.poll_timer.is_stopped(), "room page starts polling when visible")
	_check(not panel.navigation_row.visible and panel.members_container.get_child_count() == 1, "room page focuses on the room without browser tabs")
	_check(panel.members_container.get_child(0).name == "TeamsRow" and panel.members_container.get_child(0).get_child_count() == 2, "room page renders two team columns")
	panel._notification(NOTIFICATION_APPLICATION_FOCUS_OUT)
	_check(panel.poll_timer.is_stopped(), "backgrounding stops room polling")
	panel._notification(NOTIFICATION_APPLICATION_RESUMED)
	_check(not panel.poll_timer.is_stopped(), "foregrounding resumes room polling")

	var created_room_id := str(panel.current_room.get("id", ""))
	panel.leave_button.emit_signal("pressed")
	await _wait_frames(10)
	_check(panel.current_view == "browser", "leaving room returns to room browser")
	_check(panel.left_list_panel.visible and panel.navigation_row.visible and panel.view_tab_buttons["rooms"].button_pressed, "leaving room restores room-list tab")
	_check(panel.poll_timer.is_stopped(), "leaving room stops polling")
	var left_room := transport.room_response(created_room_id)
	_check((left_room.get("members", []) as Array).is_empty(), "leaving created room removes active membership")
	panel._apply_room_list([])
	_check(panel.room_list_container.get_child_count() == 1 and panel.join_buttons.is_empty(), "empty room list renders one explicit empty-state card")

	var cancel_event := InputEventAction.new()
	cancel_event.action = "ui_cancel"
	cancel_event.pressed = true
	boot._unhandled_input(cancel_event)
	_check(not boot._online_overlay_open and not panel.visible, "ui_cancel closes online overlay")
	_check(boot._lobby_mode == "single" and boot.single_mode_button.button_pressed, "closing online overlay restores single mode")
	_check(boot.mode_hint_label.text == WarfireBoot.MODE_TEXT, "closing online overlay restores single mode hint")
	_check(not boot.enter_button.disabled and not boot.online_mode_button.disabled, "closing online overlay restores lobby controls")

	boot.online_mode_button.emit_signal("pressed")
	await _wait_frames(8)
	boot._notification(Node.NOTIFICATION_WM_GO_BACK_REQUEST)
	_check(not boot._online_overlay_open and not panel.visible, "Android Back closes online overlay before leaving lobby")
	panel._apply_room({
		"id": "55555555-5555-4555-8555-999999999999",
		"roomCode": "CLOSED01",
		"ownerPlayerId": PLAYER_ONE,
		"status": "CLOSED",
		"mapId": "map.warfire_crossroads",
		"mapRevision": 1,
		"slotsPerTeam": 1,
		"maxPlayers": 2,
		"members": [],
		"createdAt": CREATED_AT,
		"updatedAt": UPDATED_AT,
	})
	_check(panel.current_view == "browser", "closed room response returns to browser")
	_check(panel.feedback_label.text == WarfireOnlineLobbyPanel.INFO_ROOM_CLOSED_TEXT, "closed room reports explicit status")
	_check(client.get_log_entries().size() > 0, "backend client records safe request history")
	var log_dump := "\n".join(client.get_log_entries())
	_check(not log_dump.contains(TOKEN_ONE) and not log_dump.contains(TOKEN_THREE), "lobby logs never expose access tokens")
	transport.free()


func _test_owner_start_handoff(registry: WarfireContentRegistry) -> void:
	launch_events = 0
	var transport := MockControlPlaneTransport.new(registry.catalog_hash)
	var boot := await _new_boot_with_client(transport, OWNER_SESSION_PATH)
	if boot == null:
		return
	var client := boot.backend_client
	boot.online_mode_button.emit_signal("pressed")
	await _wait_frames(8)
	var panel := boot.online_lobby_overlay
	panel.create_room_button.emit_signal("pressed")
	await _wait_frames(8)
	var room_id := str(panel.current_room.get("id", ""))
	_check(not room_id.is_empty(), "owner room exists before start")
	transport.ensure_player(PLAYER_TWO, "PilotTwo", TOKEN_TWO)
	_check(transport.add_member(room_id, PLAYER_TWO, 2, 1, true), "opponent joins room for start test")
	panel.poll_timer.stop()
	panel._poll_in_flight = true
	var requests_before_poll_wait := transport.requests.size()
	panel.ready_button.emit_signal("pressed")
	await _wait_frames(4)
	_check(transport.requests.size() == requests_before_poll_wait, "room action waits for in-flight poll before requesting")
	panel._poll_in_flight = false
	await _wait_frames(8)
	_check(transport.requests.size() > requests_before_poll_wait, "deferred room action sends once poll completes")
	var ready_member := panel._find_local_member()
	_check(not ready_member.is_empty() and bool(ready_member.get("ready", false)), "deferred ready action completes after poll")
	_check(not panel.feedback_label.text.contains("已有联机请求进行中"), "poll contention does not surface network busy failure")
	panel.poll_timer.start()
	_check(not panel.start_button.disabled, "owner can start a balanced fully ready room")
	_disconnect_boot_battle_launch(boot, panel)
	panel.battle_launch_requested.connect(_on_test_battle_launch)
	panel.start_button.emit_signal("pressed")
	await _wait_frames(10)
	_check(launch_events == 1, "owner start emits one battle launch")
	_check(panel._launching_battle, "owner handoff locks repeat launch")
	_check(panel.poll_timer.is_stopped(), "owner handoff stops polling")
	var saved := _read_saved_network_session()
	_check(not saved.is_empty(), "owner start writes network session handoff")
	_check(str(saved.get("room_id", "")) == room_id, "owner handoff stores room identity")
	_check(str(saved.get("map_id", "")) == "map.warfire_crossroads", "owner handoff stores room map")
	_check(int(saved.get("server_port", 0)) == 17777, "owner handoff stores server endpoint")
	_check(int(saved.get("protocol_version", 0)) == WarfireGameProtocol.PROTOCOL_VERSION, "owner handoff stores protocol version")
	_check(str(saved.get("content_catalog_hash", "")) == registry.catalog_hash, "owner handoff stores content catalog hash")
	_check(str(saved.get("join_ticket", "")) == transport.ticket_for(PLAYER_ONE), "owner handoff stores only caller ticket")
	var loaded := WarfireBattleSessionConfig.load_remote()
	_check(bool(loaded.get("enabled", false)) and str(loaded.get("match_id", "")) == str(saved.get("match_id", "")), "saved handoff reloads as valid battle session")
	var log_dump := "\n".join(client.get_log_entries())
	_check(not log_dump.contains(TOKEN_ONE) and not log_dump.contains(transport.ticket_for(PLAYER_ONE)), "owner start logs never expose token or ticket")
	WarfireBattleSessionConfig.clear_user_session()
	transport.free()


func _test_member_join_owner_transfer_and_handoff(registry: WarfireContentRegistry) -> void:
	launch_events = 0
	var transport := MockControlPlaneTransport.new(registry.catalog_hash)
	var boot := await _new_boot_with_client(transport, MEMBER_SESSION_PATH)
	if boot == null:
		return
	var client := boot.backend_client
	boot.online_mode_button.emit_signal("pressed")
	await _wait_frames(8)
	var panel := boot.online_lobby_overlay
	panel.create_room_button.emit_signal("pressed")
	await _wait_frames(8)
	var room_id := str(panel.current_room.get("id", ""))
	transport.ensure_player(PLAYER_TWO, "PilotTwo", TOKEN_TWO)
	_check(transport.add_member(room_id, PLAYER_TWO, 2, 1, false), "second player is added to room")
	client.reset_session()
	var saved_member := client.session.save(PLAYER_TWO, "PilotTwo", TOKEN_TWO, client.session_path)
	_check(bool(saved_member.get("ok", false)), "member session is prepared for join flow")
	panel._return_to_room_list()
	await _wait_frames(8)
	_check(panel.join_buttons.has(room_id), "open room appears in list for joining member")
	_check(panel.room_previews.has(room_id), "room card renders a generated map preview")
	var card_labels: Dictionary = panel.room_card_labels.get(room_id, {})
	var primary_label := card_labels.get("primary", null) as Label
	var secondary_label := card_labels.get("secondary", null) as Label
	_check(primary_label != null and primary_label.text.contains("房间码：") and primary_label.text.contains("ROOM0001") and primary_label.text.contains("1V1") and primary_label.text.contains("开放"), "room card shows code, mode and status")
	_check(secondary_label != null and secondary_label.text.contains("房主：11111111") and secondary_label.text.contains("烽火十字路") and secondary_label.text.contains("2/2"), "room card shows owner, map and member count")
	panel.join_buttons[room_id].emit_signal("pressed")
	await _wait_frames(8)
	_check(panel.current_view == "room" and not panel._is_local_owner(), "joined member sees non-owner room controls")
	_check(not panel.start_button.visible and panel.ready_button.visible, "non-owner cannot start match but can ready")
	transport.remove_member(room_id, PLAYER_ONE)
	await panel._on_poll_timer_timeout()
	_check(panel._is_local_owner() and panel.start_button.visible, "owner transfer refreshes through room polling")
	var match_id := transport.mark_in_match(room_id)
	_disconnect_boot_battle_launch(boot, panel)
	panel.battle_launch_requested.connect(_on_test_battle_launch)
	await panel._on_poll_timer_timeout()
	await _wait_frames(10)
	_check(launch_events == 1, "IN_MATCH polling fetches ticket and emits one launch")
	var saved := _read_saved_network_session()
	_check(str(saved.get("match_id", "")) == match_id, "member handoff stores server match id")
	_check(str(saved.get("room_id", "")) == room_id, "member handoff stores room id")
	_check(str(saved.get("map_id", "")) == str(panel.current_room.get("mapId", "")), "member handoff combines room map id with join ticket")
	_check(str(saved.get("join_ticket", "")) == transport.ticket_for(PLAYER_TWO), "member handoff stores member-specific ticket")
	var log_dump := "\n".join(client.get_log_entries())
	_check(not log_dump.contains(TOKEN_TWO) and not log_dump.contains(transport.ticket_for(PLAYER_TWO)), "member handoff logs never expose token or ticket")
	WarfireBattleSessionConfig.clear_user_session()
	transport.free()


func _test_profile_ui(registry: WarfireContentRegistry) -> void:
	_clear_path(OWNER_SESSION_PATH)
	var transport := MockControlPlaneTransport.new(registry.catalog_hash)
	transport.add_player_match(_profile_match_summary(1, "ENDED", "WIN", "烽火前线", "map.warfire_crossroads", 1, 1))
	transport.add_player_match(_profile_match_summary(2, "ENDED", "LOSS", null, "map.warfire_grand_frontier", 2, 2))
	transport.add_player_match(_profile_match_summary(3, "ENDED", "DRAW", null, "map.warfire_crossroads", 1, 2))
	transport.add_player_match(_profile_match_summary(4, "RUNNING", null, null, "map.warfire_crossroads", 2, 1))
	var boot := await _new_boot_with_client(transport, OWNER_SESSION_PATH)
	if boot == null:
		transport.free()
		return
	var client := boot.backend_client
	boot.online_mode_button.emit_signal("pressed")
	await _wait_frames(8)
	var panel := boot.online_lobby_overlay
	_check(panel.current_view == "browser", "profile flow starts on browser view")
	_check(panel.profile_button != null and panel.profile_button.text == WarfireOnlineLobbyPanel.PROFILE_ENTRY_TEXT, "browser exposes localized profile entry")
	_check(panel.browser_section.is_ancestor_of(panel.profile_button), "profile entry lives in browser section")
	_check(not panel.profile_button.disabled, "profile entry is enabled when idle")

	panel.profile_button.emit_signal("pressed")
	await _wait_frames(8)
	_check(panel.current_view == "profile", "profile entry opens profile view")
	_check(panel.view_tab_buttons["profile"].button_pressed and panel.navigation_row.visible, "profile tab stays selected and navigation remains visible")
	_check(panel.profile_section.visible and not panel.browser_section.visible and not panel.room_section.visible, "profile view swaps right stack section")
	var list_request := _last_request_prefix(transport, "GET", "/api/v1/players/me/matches")
	_check(str(list_request.get("path", "")) == "/api/v1/players/me/matches?limit=20", "opening profile loads recent matches with default limit")
	_check(panel.profile_nickname_label.text.contains("PilotOne"), "profile view shows current guest nickname")
	_check(panel.profile_player_id_label.text.contains(PLAYER_ONE), "profile view shows current player id")
	_check(panel.nickname_edit.max_length == 32 and panel.nickname_edit.text == "PilotOne", "nickname edit starts with 32-char limit and current value")
	_check(panel.profile_matches_container.get_child_count() == 4, "profile renders recent match cards")
	var matches_text := _collect_label_texts(panel.profile_matches_container)
	_check(matches_text.contains("胜") and matches_text.contains("负") and matches_text.contains("平") and matches_text.contains("进行中"), "match cards show all result states")
	_check(matches_text.contains("烽火前线") and matches_text.contains("大战前线"), "match cards use API map title and local map fallback")
	_check(matches_text.contains("2026-12-16"), "match cards show ISO date prefix")
	_check(matches_text.contains("房间码：MATCH0001") and matches_text.contains("队伍一 · 席位 1") and matches_text.contains("队伍二 · 席位 2"), "match cards show API room and team-seat info")
	_check(matches_text.contains(WarfireOnlineLobbyPanel.MATCH_MODE_TEXT) and matches_text.contains(WarfireOnlineLobbyPanel.MATCH_DURATION_PREFIX), "match cards show mode and duration")

	transport.hold_next("/api/v1/profile/me")
	panel.nickname_edit.text = "  新飞行员  "
	var requests_before_save := transport.requests.size()
	panel.save_nickname_button.emit_signal("pressed")
	panel.save_nickname_button.emit_signal("pressed")
	var save_held := await _wait_for_held_request(transport)
	_check(save_held, "nickname save starts an in-flight request")
	_check(transport.requests.size() == requests_before_save + 1, "nickname save prevents duplicate submissions")
	_check(panel._busy_operation == "profile_save", "nickname save enters busy state")
	_check(panel.save_nickname_button.disabled and not panel.nickname_edit.editable, "nickname save disables edit and save controls")
	_check(not panel.profile_back_button.disabled and not panel.return_button.disabled, "return actions stay enabled while nickname save is in flight")
	transport.release_held_request()
	await _wait_frames(8)
	_check(client.session.nickname == "新飞行员" and str(transport.players.get(PLAYER_ONE, "")) == "新飞行员", "nickname save updates session and mock backend")
	_check(panel.guest_label.text.contains("新飞行员") and panel.profile_nickname_label.text.contains("新飞行员"), "nickname save refreshes browser and profile labels")
	_check(panel.nickname_edit.text == "新飞行员" and panel.profile_feedback_label.text == WarfireOnlineLobbyPanel.PROFILE_NICKNAME_SAVED_TEXT, "nickname save refreshes edit field and success feedback")
	_check(panel._busy_operation == "" and not panel.save_nickname_button.disabled, "nickname save restores controls after completion")
	var saved_session := _read_json_file(OWNER_SESSION_PATH)
	_check(str(saved_session.get("nickname", "")) == "新飞行员", "nickname save persists private session file")
	var save_request := _last_request_prefix(transport, "PATCH", "/api/v1/profile/me")
	var save_body: Variant = JSON.parse_string(str(save_request.get("body", "")))
	_check(save_body is Dictionary and str(save_body.get("nickname", "")) == "新飞行员", "nickname save request trims whitespace")

	transport.push_forced_error("PATCH", "/api/v1/profile/me", 409, "CONFLICT")
	panel.nickname_edit.text = "失败昵称"
	var requests_before_save_failure := transport.requests.size()
	panel.save_nickname_button.emit_signal("pressed")
	await _wait_frames(8)
	_check(client.session.nickname == "新飞行员" and str(transport.players.get(PLAYER_ONE, "")) == "新飞行员", "failed nickname save keeps previous session nickname")
	_check(panel.profile_feedback_label.text.contains("冲突") and panel.feedback_label.text.contains("冲突"), "failed nickname save shows Chinese conflict message")
	_check(panel.guest_label.text.contains("新飞行员") and not panel.profile_nickname_label.text.contains("失败昵称"), "failed nickname save keeps displayed identity unchanged")
	_check(panel._busy_operation == "" and not panel.save_nickname_button.disabled, "failed nickname save restores controls")
	_check(transport.requests.size() == requests_before_save_failure + 1, "failed nickname save sends one request")

	var requests_before_local_invalid := transport.requests.size()
	panel.nickname_edit.text = " a "
	panel.save_nickname_button.emit_signal("pressed")
	await _wait_frames(3)
	_check(panel.profile_feedback_label.text == WarfireOnlineLobbyPanel.PROFILE_NICKNAME_INVALID_TEXT, "invalid local nickname shows validation message")
	_check(transport.requests.size() == requests_before_local_invalid, "invalid local nickname sends no request")

	panel.profile_back_button.emit_signal("pressed")
	await _wait_frames(3)
	_check(panel.current_view == "browser" and panel.browser_section.visible and not panel.profile_section.visible, "profile back returns to browser view")
	_check(not panel.profile_button.disabled and panel._busy_operation == "", "profile back restores browser controls")

	transport.push_forced_error("GET", "/api/v1/players/me/matches", 503, "SERVICE_UNAVAILABLE")
	var requests_before_list_failure := transport.requests.size()
	panel.profile_button.emit_signal("pressed")
	await _wait_frames(8)
	_check(transport.requests.size() == requests_before_list_failure + 1, "opening profile requests match list once")
	_check(panel.current_view == "profile" and panel.matches_status_label.text == WarfireOnlineLobbyPanel.PROFILE_MATCHES_FAILED_TEXT, "match load failure shows exact failure state")
	_check(panel.matches_retry_button.visible and not panel.matches_retry_button.disabled, "match load failure exposes enabled retry")
	_check(panel.profile_matches_container.get_child_count() == 0, "match load failure renders no fabricated cards")
	_check(panel.feedback_label.text.contains("不可用"), "match load failure details use Chinese backend message")

	panel.matches_retry_button.emit_signal("pressed")
	await _wait_frames(8)
	_check(panel.profile_matches_container.get_child_count() == 4 and not panel.matches_status_label.visible and not panel.matches_retry_button.visible, "match retry recovers full list")
	_check(panel.feedback_label.text == "", "match retry clears failure feedback")

	panel.profile_back_button.emit_signal("pressed")
	await _wait_frames(2)
	transport.player_matches.clear()
	panel.profile_button.emit_signal("pressed")
	await _wait_frames(8)
	_check(panel.current_view == "profile" and panel.matches_status_label.text == WarfireOnlineLobbyPanel.PROFILE_MATCHES_EMPTY_TEXT, "empty match list shows explicit empty state")
	_check(panel.profile_matches_container.get_child_count() == 0 and not panel.matches_retry_button.visible, "empty match list renders no cards or retry")

	panel.profile_back_button.emit_signal("pressed")
	await _wait_frames(2)
	transport.add_player_match(_profile_match_summary(5, "ENDED", "WIN", null, "map.warfire_crossroads", 1, 1))
	transport.hold_next("/api/v1/players/me/matches")
	panel.profile_button.emit_signal("pressed")
	var load_held := await _wait_for_held_request(transport)
	_check(load_held, "profile match load can be held in flight")
	_check(panel._busy_operation == "profile_matches" and panel.matches_status_label.text == WarfireOnlineLobbyPanel.PROFILE_MATCHES_LOADING_TEXT, "profile match load shows loading state and busy operation")
	_check(panel.save_nickname_button.disabled and not panel.nickname_edit.editable and panel.profile_button.disabled, "profile match load disables save and entry controls")
	_check(not panel.profile_back_button.disabled and not panel.return_button.disabled, "profile and single return stay enabled during match load")
	var cancel_before_back := transport.cancel_calls
	panel.profile_back_button.emit_signal("pressed")
	await _wait_frames(8)
	_check(transport.cancel_calls == cancel_before_back + 1, "profile back cancels in-flight match request")
	_check(panel.current_view == "browser" and panel._busy_operation == "" and panel.feedback_label.text == "", "profile back clears busy state without late callback")
	_check(not panel.profile_button.disabled and not panel.save_nickname_button.disabled, "profile back unlocks controls after cancellation")

	panel.profile_button.emit_signal("pressed")
	await _wait_frames(8)
	_check(panel.current_view == "profile" and panel.profile_matches_container.get_child_count() == 1, "profile reloads matches after cancellation")
	panel.profile_back_button.emit_signal("pressed")
	await _wait_frames(2)
	transport.hold_next("/api/v1/players/me/matches")
	panel.profile_button.emit_signal("pressed")
	var close_held := await _wait_for_held_request(transport)
	_check(close_held, "profile match load can be held before overlay close")
	var cancel_before_close := transport.cancel_calls
	boot._close_online_lobby()
	await _wait_frames(8)
	_check(transport.cancel_calls == cancel_before_close + 1, "closing online overlay cancels in-flight profile request")
	_check(not boot._online_overlay_open and not panel.visible and panel._busy_operation == "" and panel.feedback_label.text == "", "closing online overlay leaves no late profile callback")
	var log_dump := "\n".join(client.get_log_entries())
	_check(not log_dump.contains(TOKEN_ONE), "profile UI requests never expose access token in logs")
	transport.free()


func _test_offline_profile_ui(registry: WarfireContentRegistry) -> void:
	_clear_path(OWNER_SESSION_PATH)
	var transport := MockControlPlaneTransport.new(registry.catalog_hash)
	var boot := await _new_boot_with_client(transport, OWNER_SESSION_PATH, false)
	if boot == null:
		transport.free()
		return
	boot.online_mode_button.emit_signal("pressed")
	await _wait_frames(8)
	var panel := boot.online_lobby_overlay
	_check(panel.visible and panel.current_view == "browser", "unconfigured online overlay opens on browser")
	_check(transport.requests.is_empty(), "unconfigured overlay performs no network requests")
	_check(not panel.profile_button.disabled and not panel.return_button.disabled, "unconfigured profile entry and single return remain reachable")

	panel.profile_button.emit_signal("pressed")
	await _wait_frames(5)
	_check(panel.current_view == "profile" and panel.profile_section.visible, "unconfigured profile opens locally")
	_check(panel.profile_status_label.text == WarfireOnlineLobbyPanel.PROFILE_OFFLINE_TEXT, "unconfigured profile shows explicit offline state")
	_check(transport.requests.is_empty(), "unconfigured profile sends no guest or match request")
	_check(panel.save_nickname_button.disabled and not panel.nickname_edit.editable, "unconfigured profile disables nickname editing")
	_check(panel.matches_status_label.text == WarfireOnlineLobbyPanel.PROFILE_OFFLINE_TEXT and not panel.matches_retry_button.visible, "unconfigured match area stays offline without retry")
	_check(not panel.profile_back_button.disabled and not panel.return_button.disabled, "offline profile return actions stay enabled")

	panel.profile_back_button.emit_signal("pressed")
	await _wait_frames(3)
	_check(panel.current_view == "browser" and panel.browser_section.visible, "offline profile back returns to browser")
	_check(transport.requests.is_empty(), "offline profile navigation sends no network request")

	panel.return_button.emit_signal("pressed")
	await _wait_frames(5)
	_check(not boot._online_overlay_open and boot._lobby_mode == "single" and not panel.visible, "offline profile flow returns to single lobby")
	transport.free()


func _new_boot_with_client(
	transport: WarfireBackendTransport,
	session_path: String,
	configured_override: bool = true
) -> WarfireBoot:
	var change_error := change_scene_to_file(BOOT_SCENE)
	_check(change_error == OK, "boot scene switches for test")
	await _wait_frames(4)
	var boot := current_scene as WarfireBoot
	if boot == null:
		_check(false, "boot scene is active")
		return null
	var client := WarfireBackendClient.new()
	client.name = "TestBackendClient"
	client.session_path = session_path
	var config := {"configured": true, "base_url": MOCK_BASE_URL}
	if not configured_override:
		config = {"configured": false, "error": "BACKEND_NOT_CONFIGURED", "message": "未配置联机后端"}
	var configured := client.configure(config, transport)
	if configured_override:
		_check(bool(configured.get("ok", false)), "test backend client configures")
	else:
		_check(str(configured.get("error", "")) == "BACKEND_NOT_CONFIGURED", "test backend client stays unconfigured for offline profile flow")
	boot.add_child(client)
	boot.attach_backend_client(client)
	return boot


func _disconnect_boot_battle_launch(boot: WarfireBoot, panel: WarfireOnlineLobbyPanel) -> void:
	var callable := Callable(boot, "_enter_online_battle")
	if panel.battle_launch_requested.is_connected(callable):
		panel.battle_launch_requested.disconnect(callable)


func _on_test_battle_launch() -> void:
	launch_events += 1


func _last_request(transport: MockControlPlaneTransport, method: String, path: String) -> Dictionary:
	for index in range(transport.requests.size() - 1, -1, -1):
		var request: Dictionary = transport.requests[index]
		if str(request.get("method", "")) == method and str(request.get("path", "")) == path:
			return request
	return {}


func _last_request_prefix(transport: MockControlPlaneTransport, method: String, path_prefix: String) -> Dictionary:
	for index in range(transport.requests.size() - 1, -1, -1):
		var request: Dictionary = transport.requests[index]
		if str(request.get("method", "")) == method and str(request.get("path", "")).begins_with(path_prefix):
			return request
	return {}


func _profile_match_summary(
	suffix: int,
	status: String,
	outcome: Variant,
	map_title: Variant,
	map_id: String,
	team_no: int,
	seat_no: int
) -> Dictionary:
	var ended := status == "ENDED"
	var winner_team: Variant = null
	if outcome == "WIN":
		winner_team = team_no
	elif outcome == "LOSS":
		winner_team = 3 - team_no
	return {
		"matchId": "77777777-7777-4777-8777-%012d" % suffix,
		"roomId": "88888888-8888-4888-8888-%012d" % suffix,
		"roomCode": "MATCH%04d" % suffix,
		"mapId": map_id,
		"mapRevision": 1,
		"mapTitle": map_title,
		"status": status,
		"createdAt": CREATED_AT,
		"startedAt": CREATED_AT if status != "CREATED" else null,
		"endedAt": UPDATED_AT if ended else null,
		"teamNo": team_no,
		"seatNo": seat_no,
		"outcome": outcome,
		"winnerTeamId": winner_team,
		"replayStatus": "READY" if ended else "PENDING",
	}


func _wait_for_held_request(transport: MockControlPlaneTransport) -> bool:
	for _index in range(120):
		if transport.held_request_started and transport._held_pending:
			return true
		await process_frame
	return false


func _read_json_file(path: String) -> Dictionary:
	if not FileAccess.file_exists(path):
		return {}
	var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(path))
	return parsed if parsed is Dictionary else {}


func _collect_label_texts(node: Node) -> String:
	var parts: Array[String] = []
	_append_label_texts(node, parts)
	return "\n".join(parts)


func _append_label_texts(node: Node, parts: Array[String]) -> void:
	if node is Label:
		parts.append((node as Label).text)
	for child in node.get_children():
		_append_label_texts(child, parts)


func _clear_path(path: String) -> void:
	if FileAccess.file_exists(path):
		DirAccess.remove_absolute(ProjectSettings.globalize_path(path))


func _read_saved_network_session() -> Dictionary:
	if not FileAccess.file_exists(WarfireBattleSessionConfig.USER_SESSION_PATH):
		return {}
	var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(WarfireBattleSessionConfig.USER_SESSION_PATH))
	return parsed if parsed is Dictionary else {}


func _wait_frames(count: int) -> void:
	for _index in range(count):
		await process_frame


func _backup_network_session() -> void:
	_had_network_session = FileAccess.file_exists(WarfireBattleSessionConfig.USER_SESSION_PATH)
	if _had_network_session:
		_previous_network_session = FileAccess.get_file_as_string(WarfireBattleSessionConfig.USER_SESSION_PATH)
	WarfireBattleSessionConfig.clear_user_session()


func _restore_network_session() -> void:
	WarfireBattleSessionConfig.clear_user_session()
	if _had_network_session:
		var file := FileAccess.open(WarfireBattleSessionConfig.USER_SESSION_PATH, FileAccess.WRITE)
		if file != null:
			file.store_string(_previous_network_session)
			file.close()


func _clear_test_files() -> void:
	for path in [OWNER_SESSION_PATH, MEMBER_SESSION_PATH]:
		if FileAccess.file_exists(path):
			DirAccess.remove_absolute(ProjectSettings.globalize_path(path))


func _check(condition: bool, message: String) -> void:
	checks += 1
	if not condition:
		failures.append(message)
