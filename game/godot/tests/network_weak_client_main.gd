extends SceneTree

const NetworkWeakClient := preload("res://scripts/network/network_weak_test_client.gd")


func _initialize() -> void:
	var client := NetworkWeakClient.new()
	client.name = "NetworkRuntime"
	root.add_child(client)
