extends SceneTree

var failures: Array[String] = []
var checks: int = 0


func _initialize() -> void:
	var hello := WarfireGameProtocol.make_message(WarfireGameProtocol.HELLO, 1, {
		"player_id": 1,
		"join_token": "test-token",
		"content_catalog_hash": "sha256:test",
	}, "match.test")
	var encoded := WarfireGameProtocol.encode(hello)
	_check(bool(encoded.get("ok", false)), "valid HELLO encodes")
	var packet: PackedByteArray = encoded.get("bytes", PackedByteArray())
	var decoded := WarfireGameProtocol.decode(packet)
	if not bool(decoded.get("ok", false)):
		print("PROTOCOL DECODE ERROR: ", decoded.get("error", ""))
	_check(bool(decoded.get("ok", false)), "valid HELLO decodes")
	_check(decoded.get("message", {}) == hello, "HELLO roundtrip is lossless")
	_check(WarfireGameProtocol.encode(hello).get("bytes", PackedByteArray()) == packet, "packet encoding is deterministic")

	var bad_magic := packet.duplicate()
	bad_magic.encode_u32(0, 0)
	_check(WarfireGameProtocol.decode(bad_magic).get("error", "") == "MAGIC_INVALID", "bad magic is rejected")
	_check(WarfireGameProtocol.decode(packet.slice(0, 5)).get("error", "") == "PACKET_TRUNCATED", "truncated header is rejected")

	var version_mismatch := hello.duplicate(true)
	version_mismatch["protocol_version"] = 999
	_check(not bool(WarfireGameProtocol.encode(version_mismatch).get("ok", true)), "version mismatch is rejected")

	var unknown_message := hello.duplicate(true)
	unknown_message["message_type"] = "UNKNOWN"
	_check(not bool(WarfireGameProtocol.encode(unknown_message).get("ok", true)), "unknown message type is rejected")

	var command_payload := {
		"command_id": "cmd-001",
		"command_type": "MOVE",
		"args": {"unit_ids": [1], "target_cell": [8, 8]},
	}
	_check(bool(WarfireGameProtocol.validate_command(command_payload).get("ok", false)), "MOVE command payload validates")
	var cancel_payload := {
		"command_id": "cmd-002",
		"command_type": "CANCEL_PRODUCTION",
		"args": {"building_id": 1, "queue_index": 0},
	}
	_check(bool(WarfireGameProtocol.validate_command(cancel_payload).get("ok", false)), "CANCEL_PRODUCTION command payload validates")
	var bad_command := command_payload.duplicate(true)
	bad_command["command_type"] = "RUN_SCRIPT"
	_check(WarfireGameProtocol.validate_command(bad_command).get("error", "") == "COMMAND_TYPE_UNKNOWN", "unknown command type is rejected")
	var match_ready := WarfireGameProtocol.make_message(WarfireGameProtocol.MATCH_READY, 2, {}, "match.test")
	_check(bool(WarfireGameProtocol.encode(match_ready).get("ok", false)), "MATCH_READY encodes")
	_finish()


func _check(condition: bool, message: String) -> void:
	checks += 1
	if not condition:
		failures.append(message)


func _finish() -> void:
	if failures.is_empty():
		print("PROTOCOL TESTS PASSED: %d checks" % checks)
		quit(0)
	else:
		print("PROTOCOL TESTS FAILED: %d/%d checks failed" % [failures.size(), checks])
		for failure in failures:
			print(" - ", failure)
		quit(1)
