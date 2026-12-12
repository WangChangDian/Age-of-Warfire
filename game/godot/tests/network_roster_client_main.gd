extends SceneTree


func _initialize() -> void:
	var client := WarfireNetworkRosterClient.new()
	client.name = "NetworkRuntime"
	root.add_child(client)
