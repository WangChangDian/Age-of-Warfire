extends SceneTree

const SpectatorClient = preload("res://scripts/network/network_spectator_client.gd")


func _initialize() -> void:
	var client = SpectatorClient.new()
	client.name = "NetworkRuntime"
	root.add_child(client)
