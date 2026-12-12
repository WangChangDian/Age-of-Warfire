class_name WarfireSnapshotSerializer
extends RefCounted

static func canonical_json(world: WarfireWorldState) -> String:
	return JSON.stringify(world.canonical_dict(), "", true)


static func state_hash(world: WarfireWorldState) -> String:
	var context := HashingContext.new()
	context.start(HashingContext.HASH_SHA256)
	context.update(canonical_json(world).to_utf8_buffer())
	return "sha256:" + context.finish().hex_encode()
