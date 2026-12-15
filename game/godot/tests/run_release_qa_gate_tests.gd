extends SceneTree

var checks: int = 0
var failures: Array[String] = []


func _initialize() -> void:
	call_deferred("_run")


func _run() -> void:
	_check(WarfireBattleController.debug_qa_enabled(true, true, false), "debug build allows QA environment hook")
	_check(WarfireBattleController.debug_qa_enabled(true, false, true), "debug build allows QA flag hook")
	_check(WarfireBattleController.debug_qa_enabled(true, true, true), "debug build allows combined QA hooks")
	_check(not WarfireBattleController.debug_qa_enabled(false, true, false), "release build ignores QA environment hook")
	_check(not WarfireBattleController.debug_qa_enabled(false, false, true), "release build ignores QA flag hook")
	_check(not WarfireBattleController.debug_qa_enabled(false, true, true), "release build ignores combined QA hooks")
	_check(not WarfireBattleController.debug_qa_enabled(true, false, false), "disabled QA hook stays off in debug")
	_check(not WarfireBattleController.debug_qa_enabled(false, false, false), "disabled QA hook stays off in release")
	_check(not WarfireGodotRuntimeBridge.ios_file_bridge_enabled(false, "/tmp/events.jsonl"), "release ignores iOS file bridge QA environment")
	_check(WarfireGodotRuntimeBridge.ios_file_bridge_enabled(true, "/tmp/events.jsonl"), "debug allows explicit iOS file bridge")
	_check(not WarfireBoot.should_show_exit_button("iOS", false, true), "iOS release hides the exit App button")
	_check(WarfireBoot.exit_action_for("iOS", false) == "disabled", "iOS release disables the kill exit action")
	if failures.is_empty():
		print("RELEASE QA GATE TESTS PASSED: %d checks" % checks)
		quit(0)
	else:
		print("RELEASE QA GATE TESTS FAILED: %d/%d checks failed" % [failures.size(), checks])
		for failure in failures:
			print(" - ", failure)
		quit(1)


func _check(condition: bool, message: String) -> void:
	checks += 1
	if not condition:
		failures.append(message)
