extends SceneTree


func _initialize() -> void:
	var server := WarfireHeadlessGameServer.new()
	server.name = "NetworkRuntime"
	root.add_child(server)
