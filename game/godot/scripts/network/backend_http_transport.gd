class_name WarfireBackendHttpTransport
extends WarfireBackendTransport

const DEFAULT_TIMEOUT_SECONDS := 8.0

var _active_http: HTTPRequest = null
var _active_waiter: RequestWaiter = null


class RequestWaiter extends RefCounted:
	signal completed(result: Dictionary)

	var finished: bool = false


func execute(request: Dictionary) -> Dictionary:
	if not is_inside_tree():
		return _transport_error("NETWORK_TRANSPORT_UNAVAILABLE", "联机请求组件不可用")
	if _active_waiter != null and not _active_waiter.finished:
		return _transport_error("NETWORK_REQUEST_BUSY", "已有联机请求进行中，请稍候")
	var method := _method_from_string(str(request.get("method", "GET")))
	if method < 0:
		return _transport_error("NETWORK_REQUEST_METHOD_INVALID", "不支持的联机请求方式")
	var url := str(request.get("url", ""))
	if url.is_empty():
		return _transport_error("NETWORK_REQUEST_INVALID", "联机请求参数无效")
	var headers := _headers_from_variant(request.get("headers", []))
	var body := str(request.get("body", ""))
	var timeout := clampf(float(request.get("timeout_seconds", DEFAULT_TIMEOUT_SECONDS)), 0.1, 30.0)
	var http := HTTPRequest.new()
	http.name = "BackendHttpRequest"
	http.timeout = timeout
	add_child(http)
	var waiter := RequestWaiter.new()
	_active_http = http
	_active_waiter = waiter
	http.request_completed.connect(_on_request_completed.bind(http, waiter))
	var request_error := http.request(url, headers, method, body)
	if request_error != OK:
		_clear_active(http, waiter)
		waiter.finished = true
		http.queue_free()
		return _transport_error("NETWORK_REQUEST_FAILED", "联机请求失败，请检查网络后重试")
	var response: Dictionary = await waiter.completed
	return response


func cancel() -> void:
	if _active_waiter == null or _active_waiter.finished:
		return
	var http := _active_http
	var waiter := _active_waiter
	_clear_active(http, waiter)
	waiter.finished = true
	if http != null and is_instance_valid(http):
		http.cancel_request()
		http.queue_free()
	waiter.completed.emit(_transport_error("REQUEST_CANCELLED", "操作已取消"))


func _on_request_completed(
	result_code: int,
	response_code: int,
	_headers: PackedStringArray,
	response_body: PackedByteArray,
	http: HTTPRequest,
	waiter: RequestWaiter
) -> void:
	_clear_active(http, waiter)
	if waiter.finished:
		if is_instance_valid(http):
			http.queue_free()
		return
	waiter.finished = true
	if result_code != HTTPRequest.RESULT_SUCCESS:
		waiter.completed.emit(_map_result_code(result_code))
	else:
		waiter.completed.emit({
			"ok": true,
			"http_status": response_code,
			"body": response_body.get_string_from_utf8(),
			"error_code": "",
			"message": "",
		})
	if is_instance_valid(http):
		http.queue_free()


func _clear_active(http: HTTPRequest, waiter: RequestWaiter) -> void:
	if _active_http == http:
		_active_http = null
	if _active_waiter == waiter:
		_active_waiter = null


func _method_from_string(method_value: String) -> int:
	match method_value.to_upper():
		"GET":
			return HTTPClient.METHOD_GET
		"POST":
			return HTTPClient.METHOD_POST
		"PATCH":
			return HTTPClient.METHOD_PATCH
		"PUT":
			return HTTPClient.METHOD_PUT
		"DELETE":
			return HTTPClient.METHOD_DELETE
		_:
			return -1


func _headers_from_variant(value: Variant) -> PackedStringArray:
	var headers := PackedStringArray()
	if value is PackedStringArray:
		return value
	if value is Array:
		for item in value:
			if item is String:
				headers.append(item)
	return headers


func _map_result_code(result_code: int) -> Dictionary:
	if result_code == HTTPRequest.RESULT_TIMEOUT:
		return _transport_error("REQUEST_TIMEOUT", "联机请求超时，请检查网络后重试")
	if result_code in [
		HTTPRequest.RESULT_CANT_CONNECT,
		HTTPRequest.RESULT_CANT_RESOLVE,
		HTTPRequest.RESULT_CONNECTION_ERROR,
		HTTPRequest.RESULT_NO_RESPONSE,
	]:
		return _transport_error("NETWORK_UNREACHABLE", "无法连接联机后端，请检查地址与网络")
	return _transport_error("NETWORK_REQUEST_FAILED", "联机请求失败，请检查网络后重试")


func _transport_error(error_code: String, message: String) -> Dictionary:
	return {
		"ok": false,
		"http_status": 0,
		"body": "",
		"error_code": error_code,
		"message": message,
	}
