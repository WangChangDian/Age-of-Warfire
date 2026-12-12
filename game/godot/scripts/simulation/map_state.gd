class_name WarfireMapState
extends RefCounted

var definition: Dictionary = {}
var map_id: String = ""
var size_cells: Vector2i = Vector2i.ZERO
var blockers: Array[PackedByteArray] = []
var move_costs: Array[PackedInt32Array] = []


func load_from(registry: WarfireContentRegistry, requested_map_id: String) -> Array[String]:
	var errors: Array[String] = []
	definition = registry.get_map(requested_map_id)
	if definition.is_empty():
		errors.append("map not found: %s" % requested_map_id)
		return errors
	map_id = requested_map_id
	var size: Array = definition.get("size_cells", [])
	if size.size() != 2:
		errors.append("map %s has invalid size_cells" % map_id)
		return errors
	size_cells = Vector2i(int(size[0]), int(size[1]))
	var navigation: Dictionary = definition.get("navigation", {})
	var blocker_data := registry.load_json_reference(map_id, str(navigation.get("blocker_ref", "")))
	var cost_data := registry.load_json_reference(map_id, str(navigation.get("cost_ref", "")))
	errors.append_array(_read_grid(blocker_data, "blocker", blockers))
	errors.append_array(_read_grid(cost_data, "move_cost", move_costs))
	return errors


func _read_grid(data: Dictionary, label: String, destination: Array) -> Array[String]:
	var errors: Array[String] = []
	var grid_size: Array = data.get("size_cells", [])
	if grid_size.size() != 2 or int(grid_size[0]) != size_cells.x or int(grid_size[1]) != size_cells.y:
		errors.append("map %s %s grid size mismatch" % [map_id, label])
		return errors
	var values: Array = data.get("values", [])
	if values.size() != size_cells.y:
		errors.append("map %s %s row count mismatch" % [map_id, label])
		return errors
	destination.clear()
	for y in range(size_cells.y):
		var row: Array = values[y]
		if row.size() != size_cells.x:
			errors.append("map %s %s row %d width mismatch" % [map_id, label, y])
			return errors
		if label == "blocker":
			var packed := PackedByteArray()
			packed.resize(size_cells.x)
			for x in range(size_cells.x):
				packed[x] = 1 if int(row[x]) != 0 else 0
			destination.append(packed)
		else:
			var costs := PackedInt32Array()
			costs.resize(size_cells.x)
			for x in range(size_cells.x):
				costs[x] = maxi(1, int(row[x]))
			destination.append(costs)
	return errors


func is_inside(cell: Vector2i) -> bool:
	return cell.x >= 0 and cell.y >= 0 and cell.x < size_cells.x and cell.y < size_cells.y


func is_static_walkable(cell: Vector2i) -> bool:
	return is_inside(cell) and blockers[cell.y][cell.x] == 0


func get_move_cost(cell: Vector2i) -> int:
	if not is_inside(cell):
		return 0
	return move_costs[cell.y][cell.x]


func footprint_cells(anchor: Vector2i, footprint: Vector2i) -> Array[Vector2i]:
	var cells: Array[Vector2i] = []
	for y in range(footprint.y):
		for x in range(footprint.x):
			cells.append(anchor + Vector2i(x, y))
	return cells
