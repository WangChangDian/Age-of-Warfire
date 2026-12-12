extends SceneTree

const SECRET := "warfire-test-join-ticket-secret-32-bytes"
const MATCH_ID := "match.test"
const CATALOG_HASH := "sha256:content"
const KNOWN_TICKET := "djF8MXxtYXRjaC50ZXN0fDlmMjRlZjE1LTI2ZjQtNGViNS04MzNmLTBjNjVlNDBkNTkwOHwxfFBMQVlFUnwxNzk3MTIwMTIwfG5vbmNlLTAwMXxzaGEyNTY6Y29udGVudA.HY8ExM4ZUZ6vN6eeRRKz9t-REfYw8mNiJoJqk20wpCQ"
const NOW := 1797120000

var failures: Array[String] = []
var checks: int = 0


func _initialize() -> void:
	var verifier := WarfireJoinTicketVerifier.new(SECRET)
	var result := verifier.verify(KNOWN_TICKET, MATCH_ID, CATALOG_HASH, NOW)
	_check(bool(result.get("ok", false)), "known signed ticket verifies")
	var claims: Dictionary = result.get("claims", {})
	_check(claims.get("player_id", "") == "9f24ef15-26f4-4eb5-833f-0c65e40d5908", "ticket player claim")
	_check(int(claims.get("team_id", 0)) == 1, "ticket team claim")
	_check(verifier.verify(KNOWN_TICKET, MATCH_ID, CATALOG_HASH, NOW).get("error", "") == "TICKET_REPLAYED", "ticket nonce cannot be replayed")
	var tampered_error := str(verifier.verify(KNOWN_TICKET + "x", MATCH_ID, CATALOG_HASH, NOW).get("error", ""))
	_check(tampered_error in ["TICKET_SIGNATURE_INVALID", "TICKET_FORMAT_INVALID"], "tampered ticket is rejected")
	var wrong_match := WarfireJoinTicketVerifier.new(SECRET).verify(KNOWN_TICKET, "match.other", CATALOG_HASH, NOW)
	_check(wrong_match.get("error", "") == "TICKET_MATCH_MISMATCH", "cross-match ticket is rejected")
	var expired := WarfireJoinTicketVerifier.new(SECRET).verify(KNOWN_TICKET, MATCH_ID, CATALOG_HASH, NOW + 1000)
	_check(expired.get("error", "") == "TICKET_EXPIRED", "expired ticket is rejected")
	_finish()


func _check(condition: bool, message: String) -> void:
	checks += 1
	if not condition:
		failures.append(message)


func _finish() -> void:
	if failures.is_empty():
		print("JOIN TICKET TESTS PASSED: %d checks" % checks)
		quit(0)
	else:
		print("JOIN TICKET TESTS FAILED: %d/%d checks failed" % [failures.size(), checks])
		for failure in failures:
			print(" - ", failure)
		quit(1)
