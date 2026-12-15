class_name WarfireBackendTransport
extends Node


func execute(_request: Dictionary) -> Dictionary:
	return {
		"ok": false,
		"http_status": 0,
		"body": "",
		"error_code": "NETWORK_TRANSPORT_UNAVAILABLE",
		"message": "联机请求组件不可用",
	}


func cancel() -> void:
	pass
