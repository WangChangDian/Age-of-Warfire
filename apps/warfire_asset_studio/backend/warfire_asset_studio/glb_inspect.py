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


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_glb(path: str | Path) -> tuple[bytes, dict[str, Any], bytes, list[dict[str, Any]]]:
    raw = Path(path).read_bytes()
    if len(raw) < 20:
        raise ValueError("GLB 文件过短")
    magic, version, declared, json_len, json_type = struct.unpack_from("<4sIII4s", raw, 0)
    if magic != b"glTF" or version != 2 or json_type != b"JSON":
        raise ValueError("不是有效的 glTF 2.0 GLB 文件")
    if declared != len(raw):
        raise ValueError(f"GLB 声明长度不一致: declared={declared} actual={len(raw)}")
    if 20 + json_len > len(raw):
        raise ValueError("JSON chunk 越界")
    doc = json.loads(raw[20 : 20 + json_len].decode("utf-8"))
    chunks = [{"type": "JSON", "bytes": json_len}]
    offset = 20 + json_len
    bin_chunk = b""
    while offset + 8 <= len(raw):
        length, kind = struct.unpack_from("<I4s", raw, offset)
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

    def _view(self, index: int) -> dict[str, Any]:
        views = self.doc.get("bufferViews", [])
        if not isinstance(index, int) or index < 0 or index >= len(views):
            raise ValueError(f"bufferView 索引非法: {index}")
        return views[index]

    def accessor(self, index: int) -> list[Any]:
        accessors = self.doc.get("accessors", [])
        if not isinstance(index, int) or index < 0 or index >= len(accessors):
            raise ValueError(f"accessor 索引非法: {index}")
        acc = accessors[index]
        if "sparse" in acc:
            raise ValueError("检查器暂不解析 sparse accessor")
        if "bufferView" not in acc:
            return []
        fmt_char, size = COMPONENT.get(acc.get("componentType"), (None, None))
        if fmt_char is None:
            raise ValueError(f"不支持的 componentType: {acc.get('componentType')}")
        count_comp = TYPE_COUNT.get(acc.get("type"), 0)
        if not count_comp:
            raise ValueError(f"不支持的 accessor type: {acc.get('type')}")
        view = self._view(acc["bufferView"])
        stride = int(view.get("byteStride") or (size * count_comp))
        start = int(view.get("byteOffset", 0)) + int(acc.get("byteOffset", 0))
        count = int(acc.get("count", 0))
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
        acc = self.doc["accessors"][index]
        if isinstance(acc.get("min"), list) and isinstance(acc.get("max"), list):
            return [float(x) for x in acc["min"]], [float(x) for x in acc["max"]]
        vals = self.accessor(index)
        if not vals:
            return [], []
        if isinstance(vals[0], tuple):
            return [min(v[i] for v in vals) for i in range(len(vals[0]))], [max(v[i] for v in vals) for i in range(len(vals[0]))]
        return [min(vals)], [max(vals)]


def _image_info(doc: GlbDocument) -> list[dict[str, Any]]:
    result = []
    for image in doc.doc.get("images", []):
        info: dict[str, Any] = {"name": image.get("name"), "mime": image.get("mimeType"), "width": None, "height": None, "embedded": False}
        if "uri" in image:
            info["uri"] = image["uri"]
        if "bufferView" in image:
            view = doc._view(image["bufferView"])
            start = int(view.get("byteOffset", 0))
            data = doc.blob[start : start + int(view.get("byteLength", 0))]
            info["embedded"] = True
            info["bytes"] = len(data)
            if data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) >= 24:
                info["mime"] = "image/png"
                info["width"], info["height"] = struct.unpack_from(">II", data, 16)
            elif data.startswith(b"\xff\xd8"):
                info["mime"] = "image/jpeg"
                pos = 2
                while pos + 9 < len(data):
                    if data[pos] != 0xFF:
                        pos += 1
                        continue
                    marker = data[pos + 1]
                    if marker in (0xC0, 0xC1, 0xC2, 0xC3):
                        info["height"], info["width"] = struct.unpack_from(">HH", data, pos + 5)
                        break
                    pos += 2 + int.from_bytes(data[pos + 2 : pos + 4], "big")
        result.append(info)
    return result


def _topology_for_primitive(
    doc: GlbDocument,
    positions: list[tuple[float, float, float]],
    indices: list[int],
) -> dict[str, int]:
    # Weld vertices by position for topology checks across hard-normal export seams.
    weld: dict[tuple[int, int, int], int] = {}
    remap: list[int] = []
    for pos in positions:
        key = (round(pos[0] * 1_000_000), round(pos[1] * 1_000_000), round(pos[2] * 1_000_000))
        if key not in weld:
            weld[key] = len(weld)
        remap.append(weld[key])
    if not indices:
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


def inspect_glb(path: str | Path) -> dict[str, Any]:
    file_path = Path(path)
    report: dict[str, Any] = {
        "schema_version": 1,
        "path": str(file_path),
        "filename": file_path.name,
        "bytes": file_path.stat().st_size if file_path.exists() else 0,
        "sha256": sha256_file(file_path) if file_path.exists() else None,
        "ok": False,
        "checks": [],
        "errors": [],
        "warnings": [],
        "summary": {},
        "bounds": {},
        "materials": {},
        "rig": {},
        "animations": {},
    }
    try:
        raw, raw_doc, blob, chunks = read_glb(file_path)
    except Exception as exc:
        report["errors"].append(str(exc))
        report["checks"].append({"id": "file_integrity", "label": "GLB 文件完整性", "status": "fail", "detail": str(exc)})
        return report

    doc = GlbDocument(raw_doc, blob)
    report["checks"].append({"id": "file_integrity", "label": "GLB 文件完整性", "status": "pass", "detail": f"glTF 2.0，{len(chunks)} 个 chunk，{len(raw)} bytes"})

    mesh_positions: list[tuple[float, float, float]] = []
    total_verts = total_tris = total_prims = 0
    topo = {"degenerate_triangles": 0, "invalid_indices": 0, "boundary_edges": 0, "non_manifold_edges": 0, "loose_vertices": 0, "triangles": 0}
    normal_count = normal_zero = normal_nonfinite = 0
    material_indices: set[int] = set()
    weight_rows: list[Any] = []
    joint_rows: list[Any] = []
    invalid_weight_joint_refs = 0
    primitive_errors: list[str] = []

    for mesh_index, mesh in enumerate(doc.doc.get("meshes", [])):
        for prim_index, prim in enumerate(mesh.get("primitives", [])):
            total_prims += 1
            attrs = prim.get("attributes", {})
            if "POSITION" not in attrs:
                primitive_errors.append(f"mesh {mesh_index} primitive {prim_index} 缺少 POSITION")
                continue
            try:
                positions = doc.accessor(attrs["POSITION"])
            except Exception as exc:
                primitive_errors.append(str(exc))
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
                    mesh_positions.append(t)
            if nonfinite_pos:
                primitive_errors.append(f"发现 {nonfinite_pos} 个非有限顶点坐标")
            total_verts += len(positions)
            indices: list[int] = []
            if "indices" in prim:
                try:
                    raw_indices = doc.accessor(prim["indices"])
                    indices = [int(v) for v in raw_indices]
                except Exception as exc:
                    primitive_errors.append(str(exc))
            else:
                indices = list(range(len(positions)))
            t = _topology_for_primitive(doc, pos_clean, indices)
            for key in topo:
                topo[key] += t.get(key, 0)
            total_tris += t.get("triangles", 0)
            if "material" in prim and isinstance(prim["material"], int):
                material_indices.add(prim["material"])
            if "NORMAL" in attrs:
                try:
                    normals = doc.accessor(attrs["NORMAL"])
                    normal_count += len(normals)
                    for n in normals:
                        if any(not math.isfinite(float(x)) for x in n):
                            normal_nonfinite += 1
                        elif sum(float(x) * float(x) for x in n) <= 1e-12:
                            normal_zero += 1
                except Exception as exc:
                    primitive_errors.append(str(exc))
            if "WEIGHTS_0" in attrs and "JOINTS_0" in attrs:
                try:
                    weight_rows.extend(doc.accessor(attrs["WEIGHTS_0"]))
                    joint_rows.extend(doc.accessor(attrs["JOINTS_0"]))
                except Exception as exc:
                    primitive_errors.append(str(exc))

    joints = []
    has_skin = False
    for skin in doc.doc.get("skins", []):
        has_skin = True
        for node_index in skin.get("joints", []):
            nodes = doc.doc.get("nodes", [])
            joints.append(nodes[node_index].get("name", f"joint_{node_index}") if 0 <= node_index < len(nodes) else f"joint_{node_index}")
    joint_count = len(joints)
    if joint_rows:
        for row in joint_rows:
            for idx in row:
                if joint_count and (int(idx) < 0 or int(idx) >= joint_count):
                    invalid_weight_joint_refs += 1
    max_influences = 0
    unweighted = 0
    max_weight_error = 0.0
    for row in weight_rows:
        vals = [float(v) for v in row if float(v) > 1e-6]
        max_influences = max(max_influences, len(vals))
        s = sum(float(v) for v in row)
        max_weight_error = max(max_weight_error, abs(s - 1.0))
        if s <= 1e-6:
            unweighted += 1
    if weight_rows and max_influences > 4:
        report["warnings"].append(f"单顶点最大有效骨骼影响数为 {max_influences}，超过 4")

    animations = []
    for anim in doc.doc.get("animations", []):
        duration = 0.0
        channels = anim.get("channels", [])
        for sampler in anim.get("samplers", []):
            inp = sampler.get("input")
            if isinstance(inp, int):
                try:
                    _mn, mx = doc.accessor_minmax(inp)
                    if mx:
                        duration = max(duration, float(mx[0]))
                except Exception:
                    pass
        animations.append({"name": anim.get("name") or f"animation_{len(animations)}", "channels": len(channels), "duration_seconds": round(duration, 6)})

    mins = [min(p[i] for p in mesh_positions) for i in range(3)] if mesh_positions else [0.0, 0.0, 0.0]
    maxs = [max(p[i] for p in mesh_positions) for i in range(3)] if mesh_positions else [0.0, 0.0, 0.0]
    size = [maxs[i] - mins[i] for i in range(3)]
    center = [(maxs[i] + mins[i]) * 0.5 for i in range(3)]
    images = _image_info(doc)
    materials = doc.doc.get("materials", [])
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
        "materials": [m.get("name") or f"material_{i}" for i, m in enumerate(materials)],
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
    mesh_ok = not primitive_errors and total_tris > 0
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
    mat_ok = len(materials) > 0 and (not material_indices or max(material_indices) < len(materials))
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
        anim_check = {"id": "animations", "label": "动作片段", "status": "pass" if all(a["channels"] > 0 for a in animations) else "fail", "detail": ", ".join(a["name"] for a in animations)}
    report["checks"].append(anim_check)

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
    if primitive_errors:
        report["errors"].extend(primitive_errors)
    report["ok"] = all(c["status"] != "fail" for c in report["checks"])
    return report


if __name__ == "__main__":
    import sys
    if len(sys.argv) != 2:
        raise SystemExit("usage: python -m warfire_asset_studio.glb_inspect <file.glb>")
    print(json.dumps(inspect_glb(sys.argv[1]), ensure_ascii=False, indent=2))
