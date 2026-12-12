extends SceneTree


func _initialize() -> void:
	var client := WarfireNetworkTestClient.new()
	client.name = "NetworkRuntime"
	root.add_child(client)
