from __future__ import annotations

import hashlib
import json
import math
import struct
from collections import Counter
from pathlib import Path
from typing import Any

COMPONENT = {
    5120: ("b", 1),
    5121: ("B", 1),
    5122: ("h", 2),
    5123: ("H", 2),
    5125: ("I", 4),
    5126: ("f", 4),
}
TYPE_COUNT = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT2": 4, "MAT3": 9, "MAT4": 16}
NORMALIZE_MAX = {5120: 127.0, 5121: 255.0, 5122: 32767.0, 5123: 65535.0, 5125: 4294967295.0}
TOP_LEVEL_LIST_FIELDS = (
    "scenes", "nodes", "meshes", "materials", "textures", "images", "samplers",
    "accessors", "bufferViews", "buffers", "skins", "animations", "cameras",
)


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _require_int(value: Any, label: str, *, minimum: int | None = None) -> int:
    if not _is_int(value):
        raise ValueError(f"{label} 必须为整数")
    if minimum is not None and value < minimum:
        raise ValueError(f"{label} 不得小于 {minimum}")
    return value


def _require_index(value: Any, size: int, label: str) -> int:
    index = _require_int(value, label, minimum=0)
    if index >= size:
        raise ValueError(f"{label} 索引越界: {index}（长度 {size}）")
    return index


def _material_texture_values(material: Any, prefix: str = "") -> list[tuple[str, Any]]:
    values: list[tuple[str, Any]] = []
    if isinstance(material, dict):
        for key, value in material.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            if str(key).lower().endswith("texture"):
                values.append((path, value))
            elif isinstance(value, (dict, list)):
                values.extend(_material_texture_values(value, path))
    elif isinstance(material, list):
        for index, value in enumerate(material):
            if isinstance(value, (dict, list)):
                values.extend(_material_texture_values(value, f"{prefix}[{index}]"))
    return values


def _validate_texture_info(value: Any, texture_count: int, label: str) -> int:
    if not isinstance(value, dict):
        raise ValueError(f"{label} 必须是对象")
    if "index" not in value:
        raise ValueError(f"{label} 缺少 texture index")
    index = _require_index(value["index"], texture_count, f"{label}.index")
    if "texCoord" in value:
        _require_int(value["texCoord"], f"{label}.texCoord", minimum=0)
    if "extensions" in value and not isinstance(value["extensions"], dict):
        raise ValueError(f"{label}.extensions 必须是对象")
    return index


def _require_finite(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} 必须为有限数值")
    try:
        number = float(value)
    except (OverflowError, ValueError) as exc:
        raise ValueError(f"{label} 必须为有限数值") from exc
    if not math.isfinite(number):
        raise ValueError(f"{label} 必须为有限数值")
    return number


def _vector(value: Any, length: int, default: tuple[float, ...], label: str) -> list[float]:
    if value is None:
        return list(default)
    if not isinstance(value, (list, tuple)) or len(value) != length:
        raise ValueError(f"{label} 必须为长度 {length} 的数组")
    return [_require_finite(item, f"{label}[{idx}]") for idx, item in enumerate(value)]


def _identity_matrix() -> list[list[float]]:
    return [[1.0 if row == col else 0.0 for col in range(4)] for row in range(4)]


def _matrix_multiply(left: list[list[float]], right: list[list[float]]) -> list[list[float]]:
    return [
        [sum(left[row][k] * right[k][col] for k in range(4)) for col in range(4)]
        for row in range(4)
    ]


def _transform_point(matrix: list[list[float]], point: tuple[float, float, float]) -> tuple[float, float, float]:
    x, y, z = point
    w = matrix[3][0] * x + matrix[3][1] * y + matrix[3][2] * z + matrix[3][3]
    if not math.isfinite(w) or abs(w) <= 1e-12:
        raise ValueError("节点矩阵产生了无效的齐次坐标")
    result = (
        (matrix[0][0] * x + matrix[0][1] * y + matrix[0][2] * z + matrix[0][3]) / w,
        (matrix[1][0] * x + matrix[1][1] * y + matrix[1][2] * z + matrix[1][3]) / w,
        (matrix[2][0] * x + matrix[2][1] * y + matrix[2][2] * z + matrix[2][3]) / w,
    )
    if not all(math.isfinite(value) for value in result):
        raise ValueError("节点矩阵变换结果不是有限数值")
    return result


def _node_local_matrix(node: dict[str, Any], label: str) -> list[list[float]]:
    trs_keys = ("translation", "rotation", "scale")
    if "matrix" in node:
        if any(key in node for key in trs_keys):
            raise ValueError(f"{label} 不得同时声明 matrix 与 TRS")
        values = node["matrix"]
        if not isinstance(values, (list, tuple)) or len(values) != 16:
            raise ValueError(f"{label}.matrix 必须为长度 16 的数组")
        numbers = [_require_finite(value, f"{label}.matrix[{idx}]") for idx, value in enumerate(values)]
        # glTF matrix is column-major; bounds math uses row-major matrices.
        return [[numbers[col * 4 + row] for col in range(4)] for row in range(4)]

    translation = _vector(node.get("translation"), 3, (0.0, 0.0, 0.0), f"{label}.translation")
    rotation = _vector(node.get("rotation"), 4, (0.0, 0.0, 0.0, 1.0), f"{label}.rotation")
    scale = _vector(node.get("scale"), 3, (1.0, 1.0, 1.0), f"{label}.scale")
    x, y, z, w = rotation
    norm = math.sqrt(x * x + y * y + z * z + w * w)
    if not math.isfinite(norm) or norm <= 1e-12:
        raise ValueError(f"{label}.rotation 必须为非零四元数")
    x, y, z, w = x / norm, y / norm, z / norm, w / norm
    sx, sy, sz = scale
    return [
        [(1.0 - 2.0 * (y * y + z * z)) * sx, 2.0 * (x * y - z * w) * sy, 2.0 * (x * z + y * w) * sz, translation[0]],
        [2.0 * (x * y + z * w) * sx, (1.0 - 2.0 * (x * x + z * z)) * sy, 2.0 * (y * z - x * w) * sz, translation[1]],
        [2.0 * (x * z - y * w) * sx, 2.0 * (y * z + x * w) * sy, (1.0 - 2.0 * (x * x + y * y)) * sz, translation[2]],
        [0.0, 0.0, 0.0, 1.0],
    ]


def _reject_json_constant(value: str) -> None:
    raise ValueError(f"非法 JSON 数值: {value}")


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_glb(path: str | Path) -> tuple[bytes, dict[str, Any], bytes, list[dict[str, Any]]]:
    try:
        raw = Path(path).read_bytes()
    except OSError as exc:
        raise ValueError(f"无法读取 GLB 文件: {exc}") from exc
    if len(raw) < 20:
        raise ValueError("GLB 文件过短")
    try:
        magic, version, declared, json_len, json_type = struct.unpack_from("<4sIII4s", raw, 0)
    except struct.error as exc:
        raise ValueError("GLB 文件头不完整") from exc
    if magic != b"glTF" or version != 2 or json_type != b"JSON":
        raise ValueError("不是有效的 glTF 2.0 GLB 文件")
    if declared != len(raw):
        raise ValueError(f"GLB 声明长度不一致: declared={declared} actual={len(raw)}")
    if json_len % 4 != 0:
        raise ValueError("JSON chunk 长度未按 4 字节对齐")
    if 20 + json_len > len(raw):
        raise ValueError("JSON chunk 越界")
    try:
        text = raw[20 : 20 + json_len].decode("utf-8")
        doc = json.loads(text, parse_constant=_reject_json_constant)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        raise ValueError(f"JSON chunk 解析失败: {exc}") from exc
    if not isinstance(doc, dict):
        raise ValueError("GLB JSON 顶层必须是对象")
    chunks = [{"type": "JSON", "bytes": json_len}]
    offset = 20 + json_len
    bin_chunk = b""
    while offset + 8 <= len(raw):
        try:
            length, kind = struct.unpack_from("<I4s", raw, offset)
        except struct.error as exc:
            raise ValueError("GLB chunk 头不完整") from exc
        if length % 4 != 0:
            raise ValueError("GLB chunk 长度未按 4 字节对齐")
        start = offset + 8
        end = start + length
        if end > len(raw):
            raise ValueError("GLB chunk 越界")
        label = kind.rstrip(b"\x00").decode("ascii", errors="replace")
        chunks.append({"type": label, "bytes": length})
        if kind == b"BIN\x00":
            bin_chunk = raw[start:end]
        offset = end
    if offset != len(raw):
        raise ValueError("GLB chunk 尾部存在未解析字节")
    return raw, doc, bin_chunk, chunks


class GlbDocument:
    def __init__(self, doc: dict[str, Any], blob: bytes):
        self.doc = doc
        self.blob = blob

    def validate_structure(self) -> None:
        if not isinstance(self.doc, dict):
            raise ValueError("GLB JSON 顶层必须是对象")
        if "asset" in self.doc and not isinstance(self.doc["asset"], dict):
            raise ValueError("asset 必须是对象")
        for field in TOP_LEVEL_LIST_FIELDS:
            value = self.doc.get(field, [])
            if not isinstance(value, list):
                raise ValueError(f"{field} 必须是数组")
            for idx, item in enumerate(value):
                if not isinstance(item, dict):
                    raise ValueError(f"{field}[{idx}] 必须是对象")

        nodes = self.doc.get("nodes", [])
        meshes = self.doc.get("meshes", [])
        materials = self.doc.get("materials", [])
        textures = self.doc.get("textures", [])
        scenes = self.doc.get("scenes", [])
        accessors = self.doc.get("accessors", [])
        skins = self.doc.get("skins", [])
        images = self.doc.get("images", [])
        samplers = self.doc.get("samplers", [])
        cameras = self.doc.get("cameras", [])
        buffer_views = self.doc.get("bufferViews", [])
        root_extensions = self.doc.get("extensions")
        if root_extensions is not None and not isinstance(root_extensions, dict):
            raise ValueError("extensions 必须是对象")
        variant_count = 0
        light_count = 0
        if isinstance(root_extensions, dict):
            variants_ext = root_extensions.get("KHR_materials_variants")
            if variants_ext is not None:
                if not isinstance(variants_ext, dict) or not isinstance(variants_ext.get("variants"), list):
                    raise ValueError("extensions.KHR_materials_variants.variants 必须是数组")
                for idx, variant in enumerate(variants_ext["variants"]):
                    if not isinstance(variant, dict):
                        raise ValueError(f"extensions.KHR_materials_variants.variants[{idx}] 必须是对象")
                variant_count = len(variants_ext["variants"])
            lights_ext = root_extensions.get("KHR_lights_punctual")
            if lights_ext is not None:
                if not isinstance(lights_ext, dict) or not isinstance(lights_ext.get("lights"), list):
                    raise ValueError("extensions.KHR_lights_punctual.lights 必须是数组")
                for idx, light in enumerate(lights_ext["lights"]):
                    if not isinstance(light, dict):
                        raise ValueError(f"extensions.KHR_lights_punctual.lights[{idx}] 必须是对象")
                light_count = len(lights_ext["lights"])

        if "scene" in self.doc:
            _require_index(self.doc["scene"], len(scenes), "scene")
        for scene_index, scene in enumerate(scenes):
            scene_nodes = scene.get("nodes", [])
            if not isinstance(scene_nodes, list):
                raise ValueError(f"scenes[{scene_index}].nodes 必须是数组")
            for idx, node_index in enumerate(scene_nodes):
                _require_index(node_index, len(nodes), f"scenes[{scene_index}].nodes[{idx}]")
        for node_index, node in enumerate(nodes):
            _node_local_matrix(node, f"nodes[{node_index}]")
            children = node.get("children", [])
            if not isinstance(children, list):
                raise ValueError(f"nodes[{node_index}].children 必须是数组")
            for idx, child in enumerate(children):
                _require_index(child, len(nodes), f"nodes[{node_index}].children[{idx}]")
            if "mesh" in node:
                _require_index(node["mesh"], len(meshes), f"nodes[{node_index}].mesh")
            if "skin" in node:
                _require_index(node["skin"], len(skins), f"nodes[{node_index}].skin")
            if "camera" in node:
                _require_index(node["camera"], len(cameras), f"nodes[{node_index}].camera")
            node_extensions = node.get("extensions")
            if node_extensions is not None:
                if not isinstance(node_extensions, dict):
                    raise ValueError(f"nodes[{node_index}].extensions 必须是对象")
                instancing = node_extensions.get("EXT_mesh_gpu_instancing")
                if instancing is not None:
                    if not isinstance(instancing, dict):
                        raise ValueError(f"nodes[{node_index}].extensions.EXT_mesh_gpu_instancing 必须是对象")
                    inst_attrs = instancing.get("attributes")
                    if not isinstance(inst_attrs, dict):
                        raise ValueError(f"nodes[{node_index}].extensions.EXT_mesh_gpu_instancing.attributes 必须是对象")
                    for semantic, accessor_index in inst_attrs.items():
                        _require_index(accessor_index, len(accessors), f"nodes[{node_index}].extensions.EXT_mesh_gpu_instancing.attributes.{semantic}")
                light_ext = node_extensions.get("KHR_lights_punctual")
                if light_ext is not None:
                    if not isinstance(light_ext, dict) or "light" not in light_ext:
                        raise ValueError(f"nodes[{node_index}].extensions.KHR_lights_punctual 缺少 light")
                    _require_index(light_ext["light"], light_count, f"nodes[{node_index}].extensions.KHR_lights_punctual.light")
        for mesh_index, mesh in enumerate(meshes):
            primitives = mesh.get("primitives", [])
            if not isinstance(primitives, list):
                raise ValueError(f"meshes[{mesh_index}].primitives 必须是数组")
            for prim_index, primitive in enumerate(primitives):
                if not isinstance(primitive, dict):
                    raise ValueError(f"meshes[{mesh_index}].primitives[{prim_index}] 必须是对象")
                attributes = primitive.get("attributes", {})
                if not isinstance(attributes, dict):
                    raise ValueError(f"meshes[{mesh_index}].primitives[{prim_index}].attributes 必须是对象")
                for semantic, accessor_index in attributes.items():
                    _require_index(accessor_index, len(accessors), f"primitive {mesh_index}/{prim_index} 属性 {semantic}")
                if "indices" in primitive:
                    _require_index(primitive["indices"], len(accessors), f"primitive {mesh_index}/{prim_index}.indices")
                if "material" in primitive:
                    _require_index(primitive["material"], len(materials), f"primitive {mesh_index}/{prim_index}.material")
                if "mode" in primitive:
                    mode = _require_int(primitive["mode"], f"primitive {mesh_index}/{prim_index}.mode", minimum=0)
                    if mode > 6:
                        raise ValueError(f"primitive {mesh_index}/{prim_index}.mode 超出 0..6")
                targets = primitive.get("targets")
                if targets is not None:
                    if not isinstance(targets, list):
                        raise ValueError(f"primitive {mesh_index}/{prim_index}.targets 必须是数组")
                    for target_index, target in enumerate(targets):
                        if not isinstance(target, dict):
                            raise ValueError(f"primitive {mesh_index}/{prim_index}.targets[{target_index}] 必须是对象")
                        for semantic, accessor_index in target.items():
                            _require_index(
                                accessor_index,
                                len(accessors),
                                f"primitive {mesh_index}/{prim_index}.targets[{target_index}].{semantic}",
                            )
                prim_extensions = primitive.get("extensions")
                if prim_extensions is not None:
                    if not isinstance(prim_extensions, dict):
                        raise ValueError(f"primitive {mesh_index}/{prim_index}.extensions 必须是对象")
                    draco = prim_extensions.get("KHR_draco_mesh_compression")
                    if draco is not None:
                        if not isinstance(draco, dict):
                            raise ValueError(f"primitive {mesh_index}/{prim_index}.extensions.KHR_draco_mesh_compression 必须是对象")
                        if "bufferView" not in draco:
                            raise ValueError(f"primitive {mesh_index}/{prim_index}.extensions.KHR_draco_mesh_compression 缺少 bufferView")
                        _require_index(
                            draco["bufferView"], len(buffer_views),
                            f"primitive {mesh_index}/{prim_index}.extensions.KHR_draco_mesh_compression.bufferView",
                        )
                        draco_attrs = draco.get("attributes")
                        if not isinstance(draco_attrs, dict) or not draco_attrs:
                            raise ValueError(f"primitive {mesh_index}/{prim_index}.extensions.KHR_draco_mesh_compression.attributes 必须是非空对象")
                        for semantic, accessor_index in draco_attrs.items():
                            _require_index(
                                accessor_index, len(accessors),
                                f"primitive {mesh_index}/{prim_index}.extensions.KHR_draco_mesh_compression.attributes.{semantic}",
                            )
                    variants_ext = prim_extensions.get("KHR_materials_variants")
                    if variants_ext is not None:
                        if not isinstance(variants_ext, dict) or not isinstance(variants_ext.get("mappings"), list):
                            raise ValueError(f"primitive {mesh_index}/{prim_index}.extensions.KHR_materials_variants.mappings 必须是数组")
                        for mapping_index, mapping in enumerate(variants_ext["mappings"]):
                            if not isinstance(mapping, dict) or "material" not in mapping:
                                raise ValueError(f"primitive {mesh_index}/{prim_index}.extensions.KHR_materials_variants.mappings[{mapping_index}] 缺少 material")
                            _require_index(
                                mapping["material"], len(materials),
                                f"primitive {mesh_index}/{prim_index}.extensions.KHR_materials_variants.mappings[{mapping_index}].material",
                            )
                            mapping_variants = mapping.get("variants", [])
                            if not isinstance(mapping_variants, list):
                                raise ValueError(f"primitive {mesh_index}/{prim_index}.extensions.KHR_materials_variants.mappings[{mapping_index}].variants 必须是数组")
                            for variant_index, variant in enumerate(mapping_variants):
                                _require_index(
                                    variant, variant_count,
                                    f"primitive {mesh_index}/{prim_index}.extensions.KHR_materials_variants.mappings[{mapping_index}].variants[{variant_index}]",
                                )
        for skin_index, skin in enumerate(skins):
            joints = skin.get("joints", [])
            if not isinstance(joints, list):
                raise ValueError(f"skins[{skin_index}].joints 必须是数组")
            for idx, node_index in enumerate(joints):
                _require_index(node_index, len(nodes), f"skins[{skin_index}].joints[{idx}]")
            for key in ("inverseBindMatrices", "skeleton"):
                if key in skin:
                    size = len(accessors) if key == "inverseBindMatrices" else len(nodes)
                    _require_index(skin[key], size, f"skins[{skin_index}].{key}")
        for animation_index, animation in enumerate(self.doc.get("animations", [])):
            animation_samplers = animation.get("samplers", [])
            animation_channels = animation.get("channels", [])
            if not isinstance(animation_samplers, list) or any(not isinstance(item, dict) for item in animation_samplers):
                raise ValueError(f"animations[{animation_index}].samplers 必须是对象数组")
            if not isinstance(animation_channels, list) or any(not isinstance(item, dict) for item in animation_channels):
                raise ValueError(f"animations[{animation_index}].channels 必须是对象数组")
            for sampler_index, sampler in enumerate(animation_samplers):
                for key in ("input", "output"):
                    if key not in sampler:
                        raise ValueError(f"animations[{animation_index}].samplers[{sampler_index}] 缺少 {key}")
                    _require_index(sampler[key], len(accessors), f"animations[{animation_index}].samplers[{sampler_index}].{key}")
            for channel_index, channel in enumerate(animation_channels):
                if "sampler" not in channel:
                    raise ValueError(f"animations[{animation_index}].channels[{channel_index}] 缺少 sampler")
                _require_index(channel["sampler"], len(animation_samplers), f"animations[{animation_index}].channels[{channel_index}].sampler")
                target = channel.get("target", {})
                if not isinstance(target, dict):
                    raise ValueError(f"animations[{animation_index}].channels[{channel_index}].target 必须是对象")
                if "node" in target:
                    _require_index(target["node"], len(nodes), f"animations[{animation_index}].channels[{channel_index}].target.node")
                if "path" in target and str(target["path"]) not in {"translation", "rotation", "scale", "weights"}:
                    raise ValueError(f"animations[{animation_index}].channels[{channel_index}].target.path 非法")
            for sampler_index, sampler in enumerate(animation_samplers):
                if "interpolation" in sampler and str(sampler["interpolation"]) not in {"LINEAR", "STEP", "CUBICSPLINE"}:
                    raise ValueError(f"animations[{animation_index}].samplers[{sampler_index}].interpolation 非法")
        for material_index, material in enumerate(materials):
            if "extensions" in material and not isinstance(material.get("extensions"), dict):
                raise ValueError(f"materials[{material_index}].extensions 必须是对象")
            for path, value in _material_texture_values(material):
                _validate_texture_info(value, len(textures), f"materials[{material_index}].{path}")
        for texture_index, texture in enumerate(textures):
            if "source" in texture:
                _require_index(texture["source"], len(images), f"textures[{texture_index}].source")
            if "sampler" in texture:
                _require_index(texture["sampler"], len(samplers), f"textures[{texture_index}].sampler")
            texture_extensions = texture.get("extensions")
            if texture_extensions is not None:
                if not isinstance(texture_extensions, dict):
                    raise ValueError(f"textures[{texture_index}].extensions 必须是对象")
                for ext_name, ext_value in texture_extensions.items():
                    if isinstance(ext_value, dict) and "source" in ext_value:
                        _require_index(
                            ext_value["source"], len(images),
                            f"textures[{texture_index}].extensions.{ext_name}.source",
                        )
        for buffer_index in range(len(self.doc.get("buffers", []))):
            self._buffer_layout(buffer_index)
        for view_index in range(len(self.doc.get("bufferViews", []))):
            self._view(view_index)
        for accessor_index in range(len(accessors)):
            self._accessor_layout(accessor_index)

    def _buffer_layout(self, index: int) -> tuple[dict[str, Any], int]:
        buffers = self.doc.get("buffers", [])
        _require_index(index, len(buffers), "buffer")
        buffer = buffers[index]
        if not isinstance(buffer, dict):
            raise ValueError(f"buffers[{index}] 必须是对象")
        declared_length = _require_int(buffer.get("byteLength"), f"buffers[{index}].byteLength", minimum=0)
        if "uri" in buffer:
            raise ValueError(f"buffers[{index}] 使用外部 URI，检查器仅支持 GLB 内嵌 BIN")
        if index != 0:
            raise ValueError(f"buffers[{index}] 无对应 BIN chunk")
        if declared_length > len(self.blob):
            raise ValueError(f"buffers[{index}].byteLength 超出 BIN chunk 范围")
        return buffer, declared_length

    def _view(self, index: int) -> dict[str, Any]:
        views = self.doc.get("bufferViews", [])
        _require_index(index, len(views), "bufferView")
        view = views[index]
        if not isinstance(view, dict):
            raise ValueError(f"bufferView[{index}] 必须是对象")
        buffer_index = _require_index(view.get("buffer"), len(self.doc.get("buffers", [])), f"bufferViews[{index}].buffer")
        _buffer, declared_length = self._buffer_layout(buffer_index)
        byte_offset = _require_int(view.get("byteOffset", 0), f"bufferViews[{index}].byteOffset", minimum=0)
        byte_length = _require_int(view.get("byteLength"), f"bufferViews[{index}].byteLength", minimum=0)
        if byte_offset + byte_length > declared_length:
            raise ValueError(f"bufferViews[{index}] 超出 buffer.byteLength 范围")
        if "byteStride" in view:
            stride = _require_int(view["byteStride"], f"bufferViews[{index}].byteStride", minimum=1)
            if stride < 4 or stride > 252 or stride % 4 != 0:
                raise ValueError(f"bufferViews[{index}].byteStride 必须在 4–252 且按 4 对齐")
        if byte_offset + byte_length > len(self.blob):
            raise ValueError(f"bufferViews[{index}] 超出 BIN chunk 范围")
        return view

    def _accessor_layout(self, index: int) -> tuple[dict[str, Any], str, int, int, int, int, int]:
        accessors = self.doc.get("accessors", [])
        _require_index(index, len(accessors), "accessor")
        acc = accessors[index]
        if not isinstance(acc, dict):
            raise ValueError(f"accessors[{index}] 必须是对象")
        if "sparse" in acc:
            raise ValueError("检查器暂不解析 sparse accessor")
        if "bufferView" not in acc:
            raise ValueError(f"accessors[{index}] 缺少 bufferView")
        component_type = _require_int(acc.get("componentType"), f"accessors[{index}].componentType")
        component = COMPONENT.get(component_type)
        if component is None:
            raise ValueError(f"不支持的 componentType: {component_type}")
        fmt_char, component_size = component
        type_name = acc.get("type")
        if not isinstance(type_name, str) or type_name not in TYPE_COUNT:
            raise ValueError(f"不支持的 accessor type: {type_name!r}")
        count_comp = TYPE_COUNT[type_name]
        count = _require_int(acc.get("count"), f"accessors[{index}].count", minimum=0)
        acc_offset = _require_int(acc.get("byteOffset", 0), f"accessors[{index}].byteOffset", minimum=0)
        if "normalized" in acc and not isinstance(acc["normalized"], bool):
            raise ValueError(f"accessors[{index}].normalized 必须为布尔值")
        view = self._view(acc["bufferView"])
        view_offset = _require_int(view.get("byteOffset", 0), "bufferView.byteOffset", minimum=0)
        view_length = _require_int(view.get("byteLength"), "bufferView.byteLength", minimum=0)
        if acc_offset > view_length or view_offset + acc_offset > len(self.blob):
            raise ValueError(f"accessors[{index}].byteOffset 超出 bufferView 范围")
        element_size = component_size * count_comp
        stride = _require_int(view["byteStride"], "bufferView.byteStride", minimum=1) if "byteStride" in view else element_size
        if stride < element_size:
            raise ValueError(f"accessors[{index}] byteStride 小于元素长度")
        if count:
            required_end = acc_offset + (count - 1) * stride + element_size
            if required_end > view_length:
                raise ValueError(f"accessors[{index}] 数据超出 bufferView 范围")
            if view_offset + required_end > len(self.blob):
                raise ValueError(f"accessors[{index}] 数据超出 BIN chunk 范围")
        return acc, fmt_char, component_size, count_comp, count, stride, view_offset + acc_offset

    def accessor(self, index: int) -> list[Any]:
        acc, fmt_char, _component_size, count_comp, count, stride, start = self._accessor_layout(index)
        result: list[Any] = []
        for i in range(count):
            off = start + i * stride
            vals = struct.unpack_from("<" + fmt_char * count_comp, self.blob, off)
            if acc.get("normalized") and acc.get("componentType") in NORMALIZE_MAX:
                denom = NORMALIZE_MAX[acc["componentType"]]
                vals = tuple(max(-1.0, v / denom) if fmt_char in {"b", "h"} else v / denom for v in vals)
            result.append(vals[0] if count_comp == 1 else tuple(float(v) if isinstance(v, float) else v for v in vals))
        return result

    def accessor_minmax(self, index: int) -> tuple[list[float], list[float]]:
        acc, _fmt, _size, count_comp, _count, _stride, _start = self._accessor_layout(index)
        if "min" in acc or "max" in acc:
            raw_min = acc.get("min")
            raw_max = acc.get("max")
            if not isinstance(raw_min, list) or not isinstance(raw_max, list):
                raise ValueError(f"accessors[{index}] min/max 必须同时为数组")
            if len(raw_min) != count_comp or len(raw_max) != count_comp:
                raise ValueError(f"accessors[{index}] min/max 长度与 accessor type 不一致")
            minimum = [_require_finite(value, f"accessors[{index}].min") for value in raw_min]
            maximum = [_require_finite(value, f"accessors[{index}].max") for value in raw_max]
            return minimum, maximum
        vals = self.accessor(index)
        if not vals:
            return [], []
        if isinstance(vals[0], tuple):
            return [min(v[i] for v in vals) for i in range(len(vals[0]))], [max(v[i] for v in vals) for i in range(len(vals[0]))]
        return [min(vals)], [max(vals)]


def _image_info(doc: GlbDocument) -> list[dict[str, Any]]:
    result = []
    for image_index, image in enumerate(doc.doc.get("images", [])):
        if not isinstance(image, dict):
            raise ValueError(f"images[{image_index}] 必须是对象")
        info: dict[str, Any] = {
            "name": _safe_name(image.get("name"), f"image_{image_index}") if "name" in image else None,
            "mime": image.get("mimeType") if isinstance(image.get("mimeType"), str) else None,
            "width": None,
            "height": None,
            "embedded": False,
        }
        if "uri" in image:
            if not isinstance(image["uri"], str):
                raise ValueError(f"images[{image_index}].uri 必须是字符串")
            info["uri"] = image["uri"]
        if "bufferView" in image:
            if "uri" in image:
                raise ValueError(f"images[{image_index}] 不得同时声明 uri 与 bufferView")
            view = doc._view(image["bufferView"])
            start = _require_int(view.get("byteOffset", 0), "image bufferView.byteOffset", minimum=0)
            length = _require_int(view.get("byteLength"), "image bufferView.byteLength", minimum=0)
            if start + length > len(doc.blob):
                raise ValueError(f"images[{image_index}].bufferView 超出 BIN chunk 范围")
            data = doc.blob[start : start + length]
            info["embedded"] = True
            info["bytes"] = len(data)
            if data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) >= 24:
                info["mime"] = "image/png"
                info["width"], info["height"] = struct.unpack_from(">II", data, 16)
            elif data.startswith(b"\xff\xd8"):
                info["mime"] = "image/jpeg"
                pos = 2
                while pos + 3 < len(data):
                    if data[pos] != 0xFF:
                        pos += 1
                        continue
                    while pos < len(data) and data[pos] == 0xFF:
                        pos += 1
                    if pos >= len(data):
                        break
                    marker = data[pos]
                    pos += 1
                    if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7 or marker == 0x01:
                        continue
                    if pos + 2 > len(data):
                        break
                    segment_length = int.from_bytes(data[pos : pos + 2], "big")
                    if segment_length < 2 or pos + segment_length > len(data):
                        break
                    if marker in (0xC0, 0xC1, 0xC2, 0xC3):
                        if segment_length >= 7:
                            info["height"], info["width"] = struct.unpack_from(">HH", data, pos + 3)
                        break
                    pos += segment_length
        result.append(info)
    return result


def _topology_for_primitive(
    doc: GlbDocument,
    positions: list[tuple[float, float, float]],
    indices: list[int] | None,
) -> dict[str, int]:
    # Weld vertices by position for topology checks across hard-normal export seams.
    weld: dict[tuple[int, int, int], int] = {}
    remap: list[int] = []
    for pos in positions:
        key = (round(pos[0] * 1_000_000), round(pos[1] * 1_000_000), round(pos[2] * 1_000_000))
        if key not in weld:
            weld[key] = len(weld)
        remap.append(weld[key])
    if indices is None:
        indices = list(range(len(positions)))
    if len(indices) % 3 != 0:
        return {"degenerate_triangles": 0, "invalid_indices": 1, "boundary_edges": 0, "non_manifold_edges": 0, "loose_vertices": 0, "triangles": 0}
    invalid = 0
    degenerate = 0
    edges: Counter[tuple[int, int]] = Counter()
    used: set[int] = set()
    n = len(positions)
    for t in range(0, len(indices), 3):
        tri = [indices[t], indices[t + 1], indices[t + 2]]
        if any(i < 0 or i >= n for i in tri):
            invalid += 1
            continue
        a, b, c = (remap[i] for i in tri)
        if a == b or b == c or a == c:
            degenerate += 1
            continue
        pa, pb, pc = positions[tri[0]], positions[tri[1]], positions[tri[2]]
        ux, uy, uz = pb[0] - pa[0], pb[1] - pa[1], pb[2] - pa[2]
        vx, vy, vz = pc[0] - pa[0], pc[1] - pa[1], pc[2] - pa[2]
        cx, cy, cz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
        if math.sqrt(cx * cx + cy * cy + cz * cz) <= 1e-12:
            degenerate += 1
            continue
        used.update((a, b, c))
        for e in ((a, b), (b, c), (c, a)):
            edges[(e[0], e[1]) if e[0] < e[1] else (e[1], e[0])] += 1
    boundary = sum(1 for c in edges.values() if c == 1)
    nonmanifold = sum(1 for c in edges.values() if c > 2)
    loose = len(weld) - len(used)
    return {
        "triangles": len(indices) // 3,
        "degenerate_triangles": degenerate,
        "invalid_indices": invalid,
        "boundary_edges": boundary,
        "non_manifold_edges": nonmanifold,
        "loose_vertices": max(0, loose),
    }


def _scene_mesh_instances(doc: GlbDocument) -> list[tuple[int, list[list[float]]]]:
    nodes = doc.doc.get("nodes", [])
    meshes = doc.doc.get("meshes", [])
    scenes = doc.doc.get("scenes", [])
    if not nodes:
        return [(mesh_index, _identity_matrix()) for mesh_index in range(len(meshes))]

    if scenes:
        scene_index = doc.doc.get("scene", 0)
        _require_index(scene_index, len(scenes), "scene")
        roots = scenes[scene_index].get("nodes", [])
    else:
        children = {child for node in nodes for child in node.get("children", [])}
        roots = [index for index in range(len(nodes)) if index not in children]

    instances: list[tuple[int, list[list[float]]]] = []

    def visit(node_index: int, parent_matrix: list[list[float]], ancestors: set[int]) -> None:
        _require_index(node_index, len(nodes), "scene node")
        if node_index in ancestors:
            raise ValueError(f"节点层级存在循环: node {node_index}")
        node = nodes[node_index]
        world_matrix = _matrix_multiply(parent_matrix, _node_local_matrix(node, f"nodes[{node_index}]"))
        if "mesh" in node:
            mesh_index = _require_index(node["mesh"], len(meshes), f"nodes[{node_index}].mesh")
            instances.append((mesh_index, world_matrix))
        for child_index in node.get("children", []):
            visit(child_index, world_matrix, ancestors | {node_index})

    for root_index in roots:
        visit(root_index, _identity_matrix(), set())
    return instances


def _new_inspection_report(file_path: Path) -> dict[str, Any]:
    byte_count = 0
    digest: str | None = None
    try:
        byte_count = file_path.stat().st_size
        digest = sha256_file(file_path)
    except OSError:
        pass
    return {
        "schema_version": 1,
        "path": str(file_path),
        "filename": file_path.name,
        "bytes": byte_count,
        "sha256": digest,
        "ok": False,
        "checks": [],
        "errors": [],
        "warnings": [],
        "summary": {},
        "bounds": {},
        "topology": {"degenerate_triangles": 0, "invalid_indices": 0, "boundary_edges": 0, "non_manifold_edges": 0, "loose_vertices": 0, "triangles": 0},
        "normals": {},
        "materials": {},
        "rig": {},
        "animations": {},
    }


def _append_report_failure(report: dict[str, Any], check_id: str, label: str, message: str) -> dict[str, Any]:
    detail = message.strip() or "未知 GLB 检查错误"
    report["errors"].append(detail)
    report["checks"].append({"id": check_id, "label": label, "status": "fail", "detail": detail})
    report["ok"] = False
    return report


def _safe_name(value: Any, fallback: str) -> str:
    return value if isinstance(value, str) and value else fallback


def inspect_glb(path: str | Path) -> dict[str, Any]:
    file_path = Path(path)
    report = _new_inspection_report(file_path)
    try:
        raw, raw_doc, blob, chunks = read_glb(file_path)
    except Exception as exc:
        return _append_report_failure(report, "file_integrity", "GLB 文件完整性", f"GLB 文件无效: {exc}")

    doc = GlbDocument(raw_doc, blob)
    report["checks"].append({"id": "file_integrity", "label": "GLB 文件完整性", "status": "pass", "detail": f"glTF 2.0，{len(chunks)} 个 chunk，{len(raw)} bytes"})
    try:
        doc.validate_structure()
    except Exception as exc:
        return _append_report_failure(report, "gltf_structure", "GLB 结构校验", f"GLB 结构无效: {exc}")
    try:
        return _inspect_document(report, doc)
    except Exception as exc:
        return _append_report_failure(
            report,
            "inspection_complete",
            "GLB 检查完成性",
            f"GLB 检查失败: {type(exc).__name__}: {exc}",
        )


def _inspect_document(report: dict[str, Any], doc: GlbDocument) -> dict[str, Any]:
    primitive_positions: dict[tuple[int, int], list[tuple[float, float, float]]] = {}
    total_verts = total_tris = total_prims = 0
    topo = {"degenerate_triangles": 0, "invalid_indices": 0, "boundary_edges": 0, "non_manifold_edges": 0, "loose_vertices": 0, "triangles": 0}
    normal_count = normal_zero = normal_nonfinite = 0
    material_indices: set[int] = set()
    weight_rows: list[Any] = []
    joint_rows: list[Any] = []
    invalid_weight_joint_refs = 0
    primitive_errors: list[str] = []
    resource_errors: list[str] = []
    animation_errors: list[str] = []
    materials = doc.doc.get("materials", [])

    for mesh_index, mesh in enumerate(doc.doc.get("meshes", [])):
        for prim_index, prim in enumerate(mesh.get("primitives", [])):
            total_prims += 1
            attrs = prim.get("attributes", {})
            if "POSITION" not in attrs:
                primitive_errors.append(f"mesh {mesh_index} primitive {prim_index} 缺少 POSITION")
                continue
            try:
                position_accessor = doc.doc["accessors"][attrs["POSITION"]]
                if position_accessor.get("type") != "VEC3" or position_accessor.get("componentType") != 5126:
                    raise ValueError("POSITION accessor 必须为 FLOAT VEC3")
                positions = doc.accessor(attrs["POSITION"])
            except Exception as exc:
                primitive_errors.append(f"mesh {mesh_index} primitive {prim_index} POSITION 非法: {exc}")
                continue
            pos_clean: list[tuple[float, float, float]] = []
            nonfinite_pos = 0
            for p in positions:
                if not isinstance(p, tuple) or len(p) != 3 or not all(math.isfinite(float(x)) for x in p):
                    nonfinite_pos += 1
                    pos_clean.append((0.0, 0.0, 0.0))
                else:
                    t = (float(p[0]), float(p[1]), float(p[2]))
                    pos_clean.append(t)
            primitive_positions[(mesh_index, prim_index)] = pos_clean
            if nonfinite_pos:
                primitive_errors.append(f"mesh {mesh_index} primitive {prim_index} 发现 {nonfinite_pos} 个非有限顶点坐标")
            total_verts += len(positions)
            indices: list[int] | None = None
            indices_valid = True
            if "indices" in prim:
                try:
                    index_accessor = doc.doc["accessors"][prim["indices"]]
                    if index_accessor.get("type") != "SCALAR" or index_accessor.get("componentType") not in (5121, 5123, 5125):
                        raise ValueError("indices accessor 必须为无符号整数 SCALAR")
                    raw_indices = doc.accessor(prim["indices"])
                    if any(not _is_int(value) for value in raw_indices):
                        raise ValueError("indices accessor 返回了非整数索引")
                    indices = [int(v) for v in raw_indices]
                except Exception as exc:
                    primitive_errors.append(f"mesh {mesh_index} primitive {prim_index} indices 非法: {exc}")
                    indices_valid = False
            if indices_valid:
                t = _topology_for_primitive(doc, pos_clean, indices)
            else:
                t = {"degenerate_triangles": 0, "invalid_indices": 1, "boundary_edges": 0, "non_manifold_edges": 0, "loose_vertices": 0, "triangles": 0}
            for key in topo:
                topo[key] += t.get(key, 0)
            total_tris += t.get("triangles", 0)
            if t.get("invalid_indices", 0):
                primitive_errors.append(f"mesh {mesh_index} primitive {prim_index} 含 {t['invalid_indices']} 个非法顶点索引")
            if "material" in prim:
                material_index = prim["material"]
                if not _is_int(material_index) or material_index < 0 or material_index >= len(materials):
                    primitive_errors.append(f"mesh {mesh_index} primitive {prim_index} 材质索引越界: {material_index!r}")
                else:
                    material_indices.add(material_index)
            if "NORMAL" in attrs:
                try:
                    normal_accessor = doc.doc["accessors"][attrs["NORMAL"]]
                    if normal_accessor.get("type") != "VEC3" or normal_accessor.get("componentType") != 5126:
                        raise ValueError("NORMAL accessor 必须为 FLOAT VEC3")
                    normals = doc.accessor(attrs["NORMAL"])
                    normal_count += len(normals)
                    for n in normals:
                        if not isinstance(n, tuple) or len(n) != 3 or any(not math.isfinite(float(x)) for x in n):
                            normal_nonfinite += 1
                        elif sum(float(x) * float(x) for x in n) <= 1e-12:
                            normal_zero += 1
                except Exception as exc:
                    primitive_errors.append(f"mesh {mesh_index} primitive {prim_index} NORMAL 非法: {exc}")
            if ("WEIGHTS_0" in attrs) != ("JOINTS_0" in attrs):
                primitive_errors.append(f"mesh {mesh_index} primitive {prim_index} WEIGHTS_0 与 JOINTS_0 必须成对出现")
            elif "WEIGHTS_0" in attrs and "JOINTS_0" in attrs:
                try:
                    weight_accessor = doc.doc["accessors"][attrs["WEIGHTS_0"]]
                    joint_accessor = doc.doc["accessors"][attrs["JOINTS_0"]]
                    if weight_accessor.get("type") != "VEC4" or joint_accessor.get("type") != "VEC4":
                        raise ValueError("WEIGHTS_0/JOINTS_0 必须为 VEC4 accessor")
                    if joint_accessor.get("componentType") not in (5121, 5123):
                        raise ValueError("JOINTS_0 必须为无符号整数 accessor")
                    weight_component = weight_accessor.get("componentType")
                    if weight_component not in (5126, 5121, 5123) or (weight_component != 5126 and not weight_accessor.get("normalized")):
                        raise ValueError("WEIGHTS_0 必须为 FLOAT 或 normalized 无符号整数 accessor")
                    weights = doc.accessor(attrs["WEIGHTS_0"])
                    joints_for_primitive = doc.accessor(attrs["JOINTS_0"])
                    if len(weights) != len(positions) or len(joints_for_primitive) != len(positions):
                        raise ValueError("WEIGHTS_0/JOINTS_0 顶点数量与 POSITION 不一致")
                    weight_rows.extend(weights)
                    joint_rows.extend(joints_for_primitive)
                except Exception as exc:
                    primitive_errors.append(f"mesh {mesh_index} primitive {prim_index} 蒙皮 accessor 非法: {exc}")

    joints = []
    has_skin = False
    nodes = doc.doc.get("nodes", [])
    for skin in doc.doc.get("skins", []):
        has_skin = True
        for node_index in skin.get("joints", []):
            joints.append(_safe_name(nodes[node_index].get("name"), f"joint_{node_index}"))
    joint_count = len(joints)
    if joint_rows:
        for row in joint_rows:
            for idx in row:
                if not _is_int(idx) or (joint_count and (idx < 0 or idx >= joint_count)):
                    invalid_weight_joint_refs += 1
    max_influences = 0
    unweighted = 0
    max_weight_error = 0.0
    for row in weight_rows:
        if not isinstance(row, tuple) or len(row) != 4:
            primitive_errors.append("WEIGHTS_0 含非四分量权重")
            continue
        vals = [float(v) for v in row if float(v) > 1e-6]
        max_influences = max(max_influences, len(vals))
        s = sum(float(v) for v in row)
        max_weight_error = max(max_weight_error, abs(s - 1.0))
        if s <= 1e-6:
            unweighted += 1
    if weight_rows and max_influences > 4:
        report["warnings"].append(f"单顶点最大有效骨骼影响数为 {max_influences}，超过 4")

    animations = []
    for animation_index, anim in enumerate(doc.doc.get("animations", [])):
        duration = 0.0
        channels = anim.get("channels", [])
        for sampler_index, sampler in enumerate(anim.get("samplers", [])):
            inp = sampler.get("input")
            if not _is_int(inp):
                animation_errors.append(f"animations[{animation_index}].samplers[{sampler_index}].input 索引非法")
                continue
            if _is_int(sampler.get("output")) is False:
                animation_errors.append(f"animations[{animation_index}].samplers[{sampler_index}].output 索引非法")
            try:
                _mn, mx = doc.accessor_minmax(inp)
                if mx:
                    duration = max(duration, _require_finite(mx[0], "animation duration"))
            except Exception as exc:
                animation_errors.append(f"animations[{animation_index}].samplers[{sampler_index}].input 非法: {exc}")
        animations.append({"name": _safe_name(anim.get("name"), f"animation_{animation_index}"), "channels": len(channels), "duration_seconds": round(duration, 6)})

    mesh_positions: list[tuple[float, float, float]] = []
    for mesh_index, world_matrix in _scene_mesh_instances(doc):
        for (position_mesh_index, _prim_index), positions in primitive_positions.items():
            if position_mesh_index != mesh_index:
                continue
            for position in positions:
                mesh_positions.append(_transform_point(world_matrix, position))
    mins = [min(p[i] for p in mesh_positions) for i in range(3)] if mesh_positions else [0.0, 0.0, 0.0]
    maxs = [max(p[i] for p in mesh_positions) for i in range(3)] if mesh_positions else [0.0, 0.0, 0.0]
    size = [maxs[i] - mins[i] for i in range(3)]
    center = [(maxs[i] + mins[i]) * 0.5 for i in range(3)]
    try:
        images = _image_info(doc)
    except Exception as exc:
        images = []
        resource_errors.append(f"内嵌图片资源非法: {exc}")
    textures = doc.doc.get("textures", [])
    report["summary"] = {
        "scene_count": len(doc.doc.get("scenes", [])),
        "node_count": len(doc.doc.get("nodes", [])),
        "mesh_count": len(doc.doc.get("meshes", [])),
        "primitive_count": total_prims,
        "vertex_count": total_verts,
        "triangle_count": total_tris,
        "material_count": len(materials),
        "texture_count": len(textures),
        "image_count": len(images),
        "animation_count": len(animations),
        "skin_count": len(doc.doc.get("skins", [])),
    }
    report["bounds"] = {"min": mins, "max": maxs, "size": size, "center": center, "height": size[1], "ground_y": mins[1]}
    report["materials"] = {
        "materials": [_safe_name(m.get("name"), f"material_{i}") for i, m in enumerate(materials)],
        "used_material_indices": sorted(material_indices),
        "textures": len(textures),
        "images": images,
    }
    report["topology"] = topo
    report["normals"] = {"normal_records": normal_count, "zero_normals": normal_zero, "non_finite_normals": normal_nonfinite}
    report["rig"] = {
        "has_skin": has_skin,
        "joint_count": joint_count,
        "joint_names": joints,
        "weighted_vertex_count": len(weight_rows),
        "unweighted_vertices": unweighted,
        "max_influences": max_influences,
        "max_weight_error": max_weight_error,
        "invalid_joint_references": invalid_weight_joint_refs,
    }
    report["animations"] = {"count": len(animations), "items": animations, "names": [a["name"] for a in animations]}

    # Check list is the real source for the model inspection page.
    mesh_ok = not primitive_errors and total_tris > 0 and topo["invalid_indices"] == 0
    mesh_status = "pass" if mesh_ok else "fail"
    if mesh_ok and (topo["boundary_edges"] or topo["non_manifold_edges"] or topo["degenerate_triangles"] or topo["loose_vertices"]):
        mesh_status = "warn"
    report["checks"].append({
        "id": "mesh_integrity",
        "label": "网格完整性",
        "status": mesh_status,
        "detail": (
            f"{total_tris} 三角面；边界边 {topo['boundary_edges']}，非流形边 {topo['non_manifold_edges']}，"
            f"退化面 {topo['degenerate_triangles']}，松散顶点 {topo['loose_vertices']}"
        ),
    })
    normals_ok = normal_count == total_verts and normal_zero == 0 and normal_nonfinite == 0 and not primitive_errors
    mat_ok = len(materials) > 0 and all(0 <= index < len(materials) for index in material_indices)
    norm_status = "pass" if normals_ok and mat_ok else ("fail" if not mat_ok or normal_nonfinite > 0 else "warn")
    report["checks"].append({
        "id": "normals_materials",
        "label": "法线与材质",
        "status": norm_status,
        "detail": f"法线 {normal_count} 条，零法线 {normal_zero}；材质 {len(materials)}，贴图 {len(images)}",
    })
    ground_ok = -0.03 <= mins[1] <= 0.12
    bounds_ok = size[1] > 0 and size[0] > 0 and size[2] > 0 and all(math.isfinite(v) for v in mins + maxs)
    report["checks"].append({
        "id": "bounds_orientation",
        "label": "尺寸与朝向 / 贴地",
        "status": "pass" if bounds_ok and ground_ok else ("fail" if not bounds_ok else "warn"),
        "detail": f"高 {size[1]:.4f} m，宽 {size[0]:.4f} m，深 {size[2]:.4f} m；最低点 Y={mins[1]:.4f} m（glTF Y-up）",
    })
    if not has_skin:
        rig_check = {"id": "rig", "label": "骨骼与蒙皮", "status": "skipped", "detail": "源文件没有蒙皮；静态资产可跳过绑骨，人形等待模板绑定"}
    else:
        rig_ok = joint_count > 0 and unweighted == 0 and max_weight_error <= 1e-4 and invalid_weight_joint_refs == 0
        rig_check = {
            "id": "rig",
            "label": "骨骼与蒙皮",
            "status": "pass" if rig_ok else "fail",
            "detail": f"{joint_count} 骨；未绑定顶点 {unweighted}；最大权重和误差 {max_weight_error:.6g}；最大影响 {max_influences}",
        }
    report["checks"].append(rig_check)
    if not animations:
        anim_check = {"id": "animations", "label": "动作片段", "status": "skipped", "detail": "尚未写入动作片段"}
    else:
        anim_check = {
            "id": "animations",
            "label": "动作片段",
            "status": "pass" if not animation_errors and all(a["channels"] > 0 for a in animations) else "fail",
            "detail": ", ".join(a["name"] for a in animations),
        }
    report["checks"].append(anim_check)
    if resource_errors:
        report["checks"].append({
            "id": "resources_integrity",
            "label": "资源数据完整性",
            "status": "fail",
            "detail": "；".join(resource_errors),
        })

    if topo["boundary_edges"]:
        report["warnings"].append(f"网格存在 {topo['boundary_edges']} 条边界边（可能是开口/破洞，或独立开口部件）")
    if topo["non_manifold_edges"]:
        report["warnings"].append(f"网格存在 {topo['non_manifold_edges']} 条非流形边")
    if topo["degenerate_triangles"]:
        report["warnings"].append(f"网格存在 {topo['degenerate_triangles']} 个退化三角面")
    if not images:
        report["warnings"].append("未发现内嵌贴图（仅常量材质时可接受）")
    if not has_skin:
        report["warnings"].append("GLB 没有骨架/蒙皮")
    report["errors"].extend(primitive_errors)
    report["errors"].extend(resource_errors)
    report["errors"].extend(animation_errors)
    report["ok"] = all(c["status"] != "fail" for c in report["checks"])
    return report


if __name__ == "__main__":
    import sys
    if len(sys.argv) != 2:
        raise SystemExit("usage: python -m warfire_asset_studio.glb_inspect <file.glb>")
    print(json.dumps(inspect_glb(sys.argv[1]), ensure_ascii=False, indent=2))
