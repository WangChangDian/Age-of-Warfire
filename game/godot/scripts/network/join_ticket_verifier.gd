class_name WarfireJoinTicketVerifier
extends RefCounted

const PROTOCOL_VERSION := 1
const MIN_SECRET_LENGTH := 24

var secret_bytes: PackedByteArray
var used_nonces: Dictionary = {}


func _init(secret: String) -> void:
	if secret.length() < MIN_SECRET_LENGTH:
		push_error("join ticket secret must contain at least 24 characters")
	secret_bytes = secret.to_utf8_buffer()


func verify(ticket: String, expected_match_id: String, expected_catalog_hash: String, now_epoch_seconds: int) -> Dictionary:
	_prune_expired_nonces(now_epoch_seconds)
	var parts := ticket.split(".", true)
	if parts.size() != 2:
		return {"ok": false, "error": "TICKET_FORMAT_INVALID"}
	var payload_bytes := _decode_base64url(parts[0])
	var supplied_signature := _decode_base64url(parts[1])
	if payload_bytes.is_empty() or supplied_signature.size() != 32:
		return {"ok": false, "error": "TICKET_FORMAT_INVALID"}
	var expected_signature := _hmac_sha256(payload_bytes)
	if not _constant_time_equal(supplied_signature, expected_signature):
		return {"ok": false, "error": "TICKET_SIGNATURE_INVALID"}
	var fields := payload_bytes.get_string_from_utf8().split("|", true)
	if fields.size() != 9 or fields[0] != "v1":
		return {"ok": false, "error": "TICKET_PAYLOAD_INVALID"}
	if not fields[1].is_valid_int() or int(fields[1]) != PROTOCOL_VERSION:
		return {"ok": false, "error": "TICKET_PROTOCOL_MISMATCH"}
	if fields[2] != expected_match_id:
		return {"ok": false, "error": "TICKET_MATCH_MISMATCH"}
	if fields[3].length() < 8:
		return {"ok": false, "error": "TICKET_PLAYER_INVALID"}
	if not fields[4].is_valid_int():
		return {"ok": false, "error": "TICKET_TEAM_INVALID"}
	var team_id := int(fields[4])
	if team_id < 1 or team_id > 2:
		return {"ok": false, "error": "TICKET_TEAM_INVALID"}
	if fields[5] != "PLAYER" and fields[5] != "SPECTATOR":
		return {"ok": false, "error": "TICKET_ROLE_INVALID"}
	if not fields[6].is_valid_int():
		return {"ok": false, "error": "TICKET_EXPIRY_INVALID"}
	var expires_at := int(fields[6])
	if expires_at < now_epoch_seconds:
		return {"ok": false, "error": "TICKET_EXPIRED"}
	if fields[8] != expected_catalog_hash:
		return {"ok": false, "error": "TICKET_CONTENT_MISMATCH"}
	var nonce := fields[7]
	if nonce.is_empty() or used_nonces.has(nonce):
		return {"ok": false, "error": "TICKET_REPLAYED"}
	used_nonces[nonce] = expires_at
	return {
		"ok": true,
		"error": "",
		"claims": {
			"protocol_version": PROTOCOL_VERSION,
			"match_id": fields[2],
			"player_id": fields[3],
			"team_id": team_id,
			"role": fields[5],
			"expires_at_epoch_seconds": expires_at,
			"nonce": nonce,
			"content_catalog_hash": fields[8],
		},
	}


func _hmac_sha256(payload: PackedByteArray) -> PackedByteArray:
	var context := HMACContext.new()
	context.start(HashingContext.HASH_SHA256, secret_bytes)
	context.update(payload)
	return context.finish()


func _decode_base64url(value: String) -> PackedByteArray:
	var normalized := value.replace("-", "+").replace("_", "/")
	while normalized.length() % 4 != 0:
		normalized += "="
	return Marshalls.base64_to_raw(normalized)


func _constant_time_equal(a: PackedByteArray, b: PackedByteArray) -> bool:
	if a.size() != b.size():
		return false
	var difference := 0
	for index in range(a.size()):
		difference |= a[index] ^ b[index]
	return difference == 0


func _prune_expired_nonces(now_epoch_seconds: int) -> void:
	for nonce in used_nonces.keys():
		if int(used_nonces[nonce]) < now_epoch_seconds:
			used_nonces.erase(nonce)
