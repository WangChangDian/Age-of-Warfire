class_name WarfireGameProtocol
extends RefCounted

const PROTOCOL_VERSION := 1
const MAGIC := "WFP1"
const HEADER_BYTES := 10
const MAX_PACKET_BYTES := 256 * 1024
const MAX_JSON_BYTES := MAX_PACKET_BYTES - HEADER_BYTES
const MAX_SEQUENCE := 2_147_483_647

const HELLO := "HELLO"
const AUTH_RESULT := "AUTH_RESULT"
const MATCH_START := "MATCH_START"
const MATCH_READY := "MATCH_READY"
const COMMAND := "COMMAND"
const COMMAND_ACK := "COMMAND_ACK"
const COMMAND_REJECTED := "COMMAND_REJECTED"
const FULL_SNAPSHOT := "FULL_SNAPSHOT"
const GAME_EVENT := "GAME_EVENT"
const MATCH_END := "MATCH_END"
const PING := "PING"
const PONG := "PONG"
const RESYNC_REQUEST := "RESYNC_REQUEST"
const RESYNC_RESPONSE := "RESYNC_RESPONSE"
const SERVER_ERROR := "SERVER_ERROR"

const CLIENT_MESSAGE_TYPES := [HELLO, MATCH_READY, COMMAND, PING, RESYNC_REQUEST]
const SERVER_MESSAGE_TYPES := [AUTH_RESULT, MATCH_START, COMMAND_ACK, COMMAND_REJECTED, FULL_SNAPSHOT, GAME_EVENT, MATCH_END, PONG, RESYNC_RESPONSE, SERVER_ERROR]
const COMMAND_TYPES := [
	"MOVE",
	"ATTACK",
	"ATTACK_MOVE",
	"GATHER",
	"BUILD",
	"REPAIR",
	"STOP",
	"SET_RALLY_POINT",
	"TRAIN_UNIT",
	"CANCEL_PRODUCTION",
	"RESEARCH_TECH",
]


static func make_message(message_type: String, sequence: int, payload: Dictionary = {}, match_id: String = "") -> Dictionary:
	return {
		"protocol_version": PROTOCOL_VERSION,
		"message_type": message_type,
		"match_id": match_id,
		"sequence": sequence,
		"client_tick_hint": 0,
		"payload": payload.duplicate(true),
	}


static func encode(message: Dictionary) -> Dictionary:
	var validation := validate_message(message)
	if not bool(validation.get("ok", false)):
		return {"ok": false, "error": validation.get("error", "MESSAGE_INVALID"), "bytes": PackedByteArray()}
	var json := JSON.stringify(message, "", true).to_utf8_buffer()
	if json.size() > MAX_JSON_BYTES:
		return {"ok": false, "error": "PACKET_TOO_LARGE", "bytes": PackedByteArray()}
	var packet := PackedByteArray()
	packet.resize(HEADER_BYTES + json.size())
	packet.encode_u32(0, MAGIC.to_utf8_buffer().decode_u32(0))
	packet.encode_u16(4, PROTOCOL_VERSION)
	packet.encode_u32(6, json.size())
	for index in range(json.size()):
		packet[HEADER_BYTES + index] = json[index]
	return {"ok": true, "error": "", "bytes": packet}


static func decode(packet: PackedByteArray) -> Dictionary:
	if packet.size() < HEADER_BYTES:
		return {"ok": false, "error": "PACKET_TRUNCATED", "message": {}}
	if packet.size() > MAX_PACKET_BYTES:
		return {"ok": false, "error": "PACKET_TOO_LARGE", "message": {}}
	if packet.slice(0, 4).get_string_from_utf8() != MAGIC:
		return {"ok": false, "error": "MAGIC_INVALID", "message": {}}
	var version := packet.decode_u16(4)
	if version != PROTOCOL_VERSION:
		return {"ok": false, "error": "PROTOCOL_VERSION_MISMATCH", "message": {}}
	var json_size := packet.decode_u32(6)
	if json_size > MAX_JSON_BYTES or packet.size() != HEADER_BYTES + json_size:
		return {"ok": false, "error": "PACKET_LENGTH_MISMATCH", "message": {}}
	var parser := JSON.new()
	var json_text := packet.slice(HEADER_BYTES).get_string_from_utf8()
	if parser.parse(json_text) != OK or not (parser.data is Dictionary):
		return {"ok": false, "error": "JSON_INVALID", "message": {}}
	var message := _normalize_json_numbers(parser.data) as Dictionary
	var validation := validate_message(message)
	if not bool(validation.get("ok", false)):
		return {"ok": false, "error": validation.get("error", "MESSAGE_INVALID"), "message": {}}
	return {"ok": true, "error": "", "message": message}


static func _normalize_json_numbers(value: Variant) -> Variant:
	if value is float and value == floor(value):
		return int(value)
	if value is Array:
		var result: Array = []
		for item in value:
			result.append(_normalize_json_numbers(item))
		return result
	if value is Dictionary:
		var result: Dictionary = {}
		for key in value.keys():
			result[key] = _normalize_json_numbers(value[key])
		return result
	return value


static func validate_message(message: Dictionary) -> Dictionary:
	if int(message.get("protocol_version", -1)) != PROTOCOL_VERSION:
		return {"ok": false, "error": "PROTOCOL_VERSION_MISMATCH"}
	var message_type := str(message.get("message_type", ""))
	if not (message_type in CLIENT_MESSAGE_TYPES or message_type in SERVER_MESSAGE_TYPES):
		return {"ok": false, "error": "MESSAGE_TYPE_UNKNOWN"}
	var sequence := int(message.get("sequence", 0))
	if sequence < 1 or sequence > MAX_SEQUENCE:
		return {"ok": false, "error": "SEQUENCE_INVALID"}
	if not (message.get("payload", null) is Dictionary):
		return {"ok": false, "error": "PAYLOAD_INVALID"}
	if not (message.get("match_id", "") is String):
		return {"ok": false, "error": "MATCH_ID_INVALID"}
	var tick_hint = message.get("client_tick_hint", 0)
	if not (tick_hint is int or tick_hint is float):
		return {"ok": false, "error": "TICK_HINT_INVALID"}
	return {"ok": true, "error": ""}


static func validate_command(payload: Dictionary) -> Dictionary:
	var command_type := str(payload.get("command_type", ""))
	if not command_type in COMMAND_TYPES:
		return {"ok": false, "error": "COMMAND_TYPE_UNKNOWN"}
	if not (payload.get("command_id", "") is String) or str(payload.get("command_id", "")).is_empty():
		return {"ok": false, "error": "COMMAND_ID_INVALID"}
	if not (payload.get("args", null) is Dictionary):
		return {"ok": false, "error": "COMMAND_ARGS_INVALID"}
	return {"ok": true, "error": ""}
