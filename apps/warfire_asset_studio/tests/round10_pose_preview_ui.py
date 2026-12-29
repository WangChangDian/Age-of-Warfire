#!/usr/bin/env python3
"""Round 10 browser regression: FK/IK pose preview, isolation and shared topology vectors.

Runs the real FastAPI backend, Vite frontend and headless Chrome against a
temporary workspace.  No source asset is modified and no mock API is used.
"""
from __future__ import annotations

import json
import math
import os
import subprocess
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from ui_smoke import CDP, CHROME, NODE_BIN, REPO, choose_asset, fetch_json, kill_group, wait_for

from warfire_asset_studio.rest_contract import apply_bone_operation, build_rest_record, record_to_bone_map


APP_DIR = REPO / "apps/warfire_asset_studio"
SCREEN_DIR = REPO / "build" / "warfire_asset_studio_ui" / "round10_pose"
TOKEN = "was-round10-pose-ui-token"
API_PORT = int(os.environ.get("WAS_R10_POSE_API_PORT", "8795"))
WEB_PORT = int(os.environ.get("WAS_R10_POSE_WEB_PORT", "1455"))
CDP_PORT = int(os.environ.get("WAS_R10_POSE_CDP_PORT", "9360"))
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def api_get(path: str) -> Any:
    request = urllib.request.Request(f"http://127.0.0.1:{API_PORT}{path}", headers=AUTH)
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.loads(response.read().decode("utf-8"))


def api_post(path: str, body: dict[str, Any]) -> Any:
    request = urllib.request.Request(
        f"http://127.0.0.1:{API_PORT}{path}",
        data=json.dumps(body).encode("utf-8"),
        method="POST",
        headers={**AUTH, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def import_rig(path: Path) -> str:
    query = urllib.parse.urlencode({"filename": path.name, "name": "R10 Pose Preview UI", "kind": "humanoid"})
    request = urllib.request.Request(
        f"http://127.0.0.1:{API_PORT}/api/assets/import?{query}",
        data=path.read_bytes(),
        method="POST",
        headers={**AUTH, "Content-Type": "application/octet-stream"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))["asset"]["id"]


def run_rig_job(asset_id: str) -> dict[str, Any]:
    job = api_post("/api/jobs", {
        "type": "rig",
        "asset_id": asset_id,
        "params": {"template_id": "standard_humanoid_18", "auto_ground": True},
    })
    deadline = time.monotonic() + 300
    while time.monotonic() < deadline:
        current = api_get(f"/api/jobs/{job['id']}")
        if current.get("state") in {"passed", "failed", "cancelled", "interrupted"}:
            if current.get("state") != "passed":
                raise RuntimeError(f"rig job failed: {current.get('error_message')}")
            return current
        time.sleep(0.25)
    raise TimeoutError(f"rig job timeout: {job['id']}")


def js(driver: CDP, expression: str) -> Any:
    return driver.js(expression, await_promise=False)


def parse_csv3(value: str | None) -> list[float] | None:
    if not value:
        return None
    parts = [float(item) for item in value.split(",")]
    if len(parts) != 3 or not all(math.isfinite(item) for item in parts):
        return None
    return parts


def parse_csv2(value: str | None) -> list[float] | None:
    if not value:
        return None
    parts = [float(item) for item in value.split(",")]
    if len(parts) != 2 or not all(math.isfinite(item) for item in parts):
        return None
    return parts


def distance(a: list[float], b: list[float]) -> float:
    return math.sqrt(sum((float(x) - float(y)) ** 2 for x, y in zip(a, b)))


def main() -> int:
    SCREEN_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="was_r10_pose_ui_") as temp:
        root = Path(temp)
        workspace = root / "workspace"
        source = root / "mannequin_static.glb"
        source.write_bytes((REPO / "WarfireAssetStudio" / "examples" / "mannequin_static.glb").read_bytes())
        backend = vite = chrome = None
        driver: CDP | None = None
        try:
            env_backend = os.environ.copy()
            env_backend.update({
                "WAS_PORT": str(API_PORT), "WAS_API_TOKEN": TOKEN, "WAS_WORKSPACE": str(workspace),
                "WAS_ALLOWED_ORIGINS": f"http://127.0.0.1:{WEB_PORT},http://localhost:{WEB_PORT}",
            })
            backend = subprocess.Popen(
                [str(APP_DIR / "scripts" / "run_backend.sh")], cwd=str(APP_DIR), env=env_backend,
                text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True,
            )
            wait_for(lambda: fetch_json(f"http://127.0.0.1:{API_PORT}/api/health").get("ok") is True, 30, "backend health")
            asset_id = import_rig(source)
            run_rig_job(asset_id)
            detail = api_get(f"/api/assets/{asset_id}")
            current_version = next(v for v in detail["versions"] if v["version"] == detail["latest_version"])
            record = current_version["manifest"].get("rest_record")
            if not isinstance(record, dict):
                raise RuntimeError("rig manifest is missing rest_record")
            initial_version_count = len(detail["versions"])

            env_vite = os.environ.copy()
            env_vite["PATH"] = f"{NODE_BIN}:{env_vite.get('PATH', '')}"
            env_vite.update({"VITE_WAS_API_URL": f"http://127.0.0.1:{API_PORT}", "VITE_WAS_TOKEN": TOKEN})
            vite = subprocess.Popen(
                ["npm", "run", "dev", "--", "--port", str(WEB_PORT), "--strictPort"],
                cwd=str(APP_DIR / "frontend"), env=env_vite, text=True,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True,
            )
            wait_for(lambda: urllib.request.urlopen(f"http://127.0.0.1:{WEB_PORT}/", timeout=2).status == 200, 30, "vite")
            chrome = subprocess.Popen([
                CHROME, "--headless=new", "--no-first-run", "--no-default-browser-check",
                f"--remote-debugging-port={CDP_PORT}", f"--user-data-dir={root / 'chrome'}",
                "--window-size=1440,900", f"http://127.0.0.1:{WEB_PORT}/#/library",
            ], text=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            page = wait_for(
                lambda: next((tab for tab in fetch_json(f"http://127.0.0.1:{CDP_PORT}/json") if tab.get("type") == "page"), None),
                20, "chrome page",
            )
            driver = CDP(page["webSocketDebuggerUrl"])
            driver.wait_selector(".library-page", 25)
            driver.wait_selector(".asset-card", 20)
            choose_asset(driver, "R10 Pose Preview UI")
            if not driver.click_text("button", "进入模型制作"):
                raise RuntimeError("enter model button missing")
            driver.wait_hash("#/model/inspect", 20)
            if not driver.click_text("button", "进入骨骼绑定"):
                raise RuntimeError("enter rigging button missing")
            driver.wait_hash("#/model/rigging", 20)
            driver.wait_selector(".rig-viewer-wrap .glb-viewer canvas", 20)
            wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.boneSelectedReady") == "true", 25, "bone rest ready")

            # --- Shared topology vectors: frontend implementation must agree with
            # the Python contract on actual bound-skeleton data. ---
            local_map = record_to_bone_map(record)
            neck_expected = record_to_bone_map(apply_bone_operation(record, {"op": "move_joint", "joint": record["bones"]["neck"]["head_joint"], "delta_m": [0.1, 0.02, -0.03]}))
            hips_expected = record_to_bone_map(apply_bone_operation(record, {"op": "move_bone_segment", "bone": "hips", "delta_m": [0.1, 0.0, 0.0]}))
            thigh_expected = record_to_bone_map(apply_bone_operation(record, {"op": "set_bone_tail", "bone": "thigh.L", "tail": [0.12, 0.42, 0.12]}))
            arm_edit_expected = apply_bone_operation(record, {"op": "set_bone_tail", "bone": "upper_arm.L", "tail": [
                record["joints"][record["bones"]["upper_arm.L"]["tail_joint"]][0] + 0.05,
                record["joints"][record["bones"]["upper_arm.L"]["tail_joint"]][1] + 0.03,
                record["joints"][record["bones"]["upper_arm.L"]["tail_joint"]][2] - 0.02,
            ]})
            mirror_expected = record_to_bone_map(apply_bone_operation(arm_edit_expected, {"op": "mirror_subtree", "source_root": "upper_arm.L", "target_root": "upper_arm.R"}))
            vector_result = driver.js(
                f"""(async () => {{
                  const mod = await import('/src/boneTopology.ts');
                  const base = {json.dumps(local_map, ensure_ascii=False)};
                  const neck = mod.applyBoneEdit(base, 'neck', 'joint', [0.1, 0.02, -0.03]);
                  const hips = mod.applyBoneEdit(base, 'hips', 'segment', [0.1, 0, 0]);
                  const thigh = mod.applyBoneEdit(base, 'thigh.L', 'tail', [{0.12 - local_map['thigh.L']['tail'][0]}, {0.42 - local_map['thigh.L']['tail'][1]}, {0.12 - local_map['thigh.L']['tail'][2]}]);
                  const arm = mod.applyBoneEdit(base, 'upper_arm.L', 'tail', [0.05, 0.03, -0.02]);
                  const mirrored = mod.mirrorBoneSubtree(arm, 'upper_arm.L').map;
                  return {{neck, hips, thigh, arm, mirrored}};
                }})()""",
                await_promise=True,
            )
            for label, actual, expected in (
                ("neck", vector_result["neck"], neck_expected),
                ("hips", vector_result["hips"], hips_expected),
                ("thigh", vector_result["thigh"], thigh_expected),
                ("mirror", vector_result["mirrored"], mirror_expected),
            ):
                for bone, expected_node in expected.items():
                    if bone not in actual:
                        raise RuntimeError(f"frontend topology vector missing bone {label}:{bone}")
                    actual_node = actual[bone]
                    for endpoint in ("head", "tail"):
                        if distance(actual_node[endpoint], expected_node[endpoint]) > 1e-5:
                            raise RuntimeError(
                                f"frontend/backend topology vector mismatch {label}:{bone}.{endpoint} "
                                f"{actual_node[endpoint]} != {expected_node[endpoint]}"
                            )
                    for field in ("head_joint", "tail_joint", "parent"):
                        if actual_node.get(field) != expected_node.get(field):
                            raise RuntimeError(
                                f"frontend/backend topology field mismatch {label}:{bone}.{field} "
                                f"{actual_node.get(field)!r} != {expected_node.get(field)!r}"
                            )
                    actual_conn = actual_node.get("parent_connection") or {}
                    expected_conn = expected_node.get("parent_connection") or {}
                    for field in ("type", "anchor", "anchor_joint"):
                        if actual_conn.get(field) != expected_conn.get(field):
                            raise RuntimeError(
                                f"frontend/backend connection mismatch {label}:{bone}.{field} "
                                f"{actual_conn.get(field)!r} != {expected_conn.get(field)!r}"
                            )
                    actual_offset = actual_conn.get("local_offset")
                    expected_offset = expected_conn.get("local_offset")
                    if (actual_offset is None) != (expected_offset is None):
                        raise RuntimeError(
                            f"frontend/backend offset presence mismatch {label}:{bone} "
                            f"{actual_offset} != {expected_offset}"
                        )
                    if actual_offset is not None and distance(actual_offset, expected_offset) > 1e-5:
                        raise RuntimeError(
                            f"frontend/backend offset metadata mismatch {label}:{bone} "
                            f"{actual_offset} != {expected_offset}"
                        )

            # R10-09: legacy (metadata-free) topology must be computed in
            # armature-local space.  Compare the real Three.js BoneOverlay
            # build result against the Python contract at four nested-parent
            # scales with rotation and non-uniform inner scale.
            legacy_rows = [
                {
                    "name": name,
                    "parent": node.get("parent"),
                    "head": node["head"],
                    "tail": node["tail"],
                }
                for name, node in sorted(local_map.items())
            ]
            expected_legacy_map = record_to_bone_map(build_rest_record(
                legacy_rows,
                armature_name="R10ScaleArmature",
                template_id="standard_humanoid_18",
                template_version="1.0.0",
                provenance="r10_frontend_scale_contract",
                estimated=True,
            ))
            topology_scale_cases = driver.js(f"""(async () => {{
              const THREE = await import('/@id/three');
              const overlayMod = await import('/src/threeBoneOverlay.ts');
              const localMap = {json.dumps(local_map, ensure_ascii=False)};
              const names = Object.keys(localMap).sort();
              const scales = [0.01, 0.1, 1, 10];
              const results = {{}};
              for (const scale of scales) {{
                const outer = new THREE.Group();
                outer.name = 'R10OuterParent';
                outer.position.set(3.2, -1.7, 0.9);
                outer.rotation.set(0.21, -0.37, 0.18);
                outer.scale.setScalar(scale);
                const armature = new THREE.Group();
                armature.name = 'R10NestedArmature';
                armature.position.set(0.31, -0.27, 0.19);
                armature.rotation.set(0.19, 0.52, -0.23);
                armature.scale.set(1.07, 0.83, 1.13);
                outer.add(armature);
                const bones = new Map();
                for (const name of names) {{
                  const bone = new THREE.Bone();
                  bone.name = name;
                  bone.userData.name = name;
                  bones.set(name, bone);
                }}
                for (const name of names) {{
                  const node = localMap[name];
                  const bone = bones.get(name);
                  const parent = node.parent ? bones.get(node.parent) : null;
                  if (parent) {{
                    const parentNode = localMap[node.parent];
                    bone.position.set(
                      node.head[0] - parentNode.head[0],
                      node.head[1] - parentNode.head[1],
                      node.head[2] - parentNode.head[2],
                    );
                    parent.add(bone);
                  }} else {{
                    bone.position.set(node.head[0], node.head[1], node.head[2]);
                    armature.add(bone);
                  }}
                }}
                const holder = new THREE.Object3D();
                holder.name = 'R10SkeletonHolder';
                holder.isSkinnedMesh = true;
                holder.skeleton = {{
                  bones: names.map(name => bones.get(name)),
                  boneInverses: names.map(() => new THREE.Matrix4()),
                  update() {{}},
                }};
                armature.add(holder);
                outer.updateMatrixWorld(true);
                const inverseArmature = armature.matrixWorld.clone().invert();
                const overlay = new overlayMod.BoneOverlay(new THREE.Scene());
                const built = overlay.build(outer, 2, null).base;
                const output = {{}};
                for (const name of names) {{
                  const node = built[name];
                  if (!node) continue;
                  const head = new THREE.Vector3(...node.head).applyMatrix4(inverseArmature);
                  const tail = new THREE.Vector3(...node.tail).applyMatrix4(inverseArmature);
                  output[name] = {{
                    head: [head.x, head.y, head.z],
                    tail: [tail.x, tail.y, tail.z],
                    head_joint: node.head_joint || '',
                    tail_joint: node.tail_joint || '',
                    connection: node.parent_connection?.type || '',
                  }};
                }}
                results[String(scale)] = output;
                overlay.dispose();
              }}
              return results;
            }})()""", await_promise=True)
            leaves = {
                name for name, node in local_map.items()
                if not any(other.get("parent") == name for other in local_map.values())
            }
            for scale_key, actual_map in topology_scale_cases.items():
                if set(actual_map) != set(expected_legacy_map):
                    raise RuntimeError(f"scale topology bone set mismatch {scale_key}: {set(actual_map) ^ set(expected_legacy_map)}")
                for name, actual in actual_map.items():
                    expected = expected_legacy_map[name]
                    for endpoint in ("head", "tail"):
                        if endpoint == "tail" and name in leaves:
                            continue
                        if distance(actual[endpoint], expected[endpoint]) > 2e-4:
                            raise RuntimeError(
                                f"legacy topology scale {scale_key} mismatch {name}.{endpoint}: "
                                f"{actual[endpoint]} != {expected[endpoint]}"
                            )
                    if actual["connection"] != expected["parent_connection"]["type"]:
                        raise RuntimeError(
                            f"legacy topology connection mismatch scale {scale_key}:{name}: "
                            f"{actual['connection']} != {expected['parent_connection']['type']}"
                        )
                    for field in ("head_joint", "tail_joint"):
                        if actual[field] != expected.get(field, ""):
                            raise RuntimeError(
                                f"legacy topology joint mismatch scale {scale_key}:{name}.{field}: "
                                f"{actual[field]} != {expected.get(field, '')}"
                            )

            root_scale_topologies = driver.js("""(async () => {
              const THREE = await import('/@id/three');
              const overlayMod = await import('/src/threeBoneOverlay.ts');
              const results = {};
              for (const [scale, gap] of [[0.5, 0.00015], [2.0, 0.00006]]) {
                const outer = new THREE.Group();
                const armature = new THREE.Group();
                outer.add(armature);
                const names = ['hips', 'spine', 'neck', 'clavicle.L'];
                const bones = new Map(names.map(name => [name, new THREE.Bone()]));
                for (const [name, bone] of bones) {
                  bone.name = name;
                  bone.userData.name = name;
                }
                const hips = bones.get('hips');
                hips.scale.setScalar(scale);
                armature.add(hips);
                const spine = bones.get('spine');
                spine.position.set(0, 0.2, 0);
                hips.add(spine);
                const neck = bones.get('neck');
                neck.position.set(0, 0.1, 0);
                spine.add(neck);
                const clavicle = bones.get('clavicle.L');
                clavicle.position.set(gap, 0.1, 0);
                spine.add(clavicle);
                const holder = new THREE.Object3D();
                holder.isSkinnedMesh = true;
                holder.skeleton = {
                  bones: names.map(name => bones.get(name)),
                  boneInverses: names.map(() => new THREE.Matrix4()),
                  update() {},
                };
                armature.add(holder);
                outer.updateMatrixWorld(true);
                const overlay = new overlayMod.BoneOverlay(new THREE.Scene());
                const built = overlay.build(outer, 1, null).base;
                const neckHead = new THREE.Vector3(...built.neck.head);
                const clavicleHead = new THREE.Vector3(...built['clavicle.L'].head);
                results[String(scale)] = {
                  connection: built['clavicle.L'].parent_connection?.type || '',
                  gap: neckHead.distanceTo(clavicleHead),
                };
                overlay.dispose();
              }
              return results;
            })()""", await_promise=True)
            if root_scale_topologies.get("0.5", {}).get("connection") != "shared":
                raise RuntimeError(f"root bone scale 0.5 must stay in armature-local topology: {root_scale_topologies}")
            if root_scale_topologies.get("2", {}).get("connection") != "detached":
                raise RuntimeError(f"root bone scale 2.0 must stay in armature-local topology: {root_scale_topologies}")

            rotated_mirror_cases = driver.js(f"""(async () => {{
              const THREE = await import('/@id/three');
              const mod = await import('/src/boneTopology.ts');
              const base = {json.dumps(local_map, ensure_ascii=False)};
              const draft = {json.dumps(record_to_bone_map(arm_edit_expected), ensure_ascii=False)};
              const expected = {json.dumps(mirror_expected, ensure_ascii=False)};
              const results = {{}};
              for (const [label, yaw] of [['z90', Math.PI / 2], ['zn90', -Math.PI / 2], ['nested', 0.73]]) {{
                const localToWorld = new THREE.Matrix4().compose(
                  new THREE.Vector3(1.3, -0.7, 2.1),
                  new THREE.Quaternion().setFromEuler(new THREE.Euler(0.17, 0.31, yaw)),
                  new THREE.Vector3(0.8, 1.1, 0.65),
                );
                const localMatrix = localToWorld.toArray();
                const worldMatrix = localToWorld.clone().invert().toArray();
                const baseWorld = mod.transformBoneRestMapFrame(base, localMatrix);
                const draftWorld = mod.transformBoneRestMapFrame(draft, localMatrix);
                const baseLocal = mod.transformBoneRestMapFrame(baseWorld, worldMatrix);
                const draftLocal = mod.transformBoneRestMapFrame(draftWorld, worldMatrix);
                const localResult = mod.mirrorBoneSubtree(draftLocal, 'upper_arm.L', undefined, baseLocal);
                const worldResult = mod.transformBoneRestMapFrame(localResult.map, localMatrix);
                const expectedWorld = mod.transformBoneRestMapFrame(expected, localMatrix);
                const repeated = mod.mirrorBoneSubtree(localResult.map, 'upper_arm.L', undefined, baseLocal);
                const repeatedWorld = mod.transformBoneRestMapFrame(repeated.map, localMatrix);
                results[label] = {{
                  changed: localResult.changed,
                  actualRightHead: worldResult['upper_arm.R'].head,
                  expectedRightHead: expectedWorld['upper_arm.R'].head,
                  repeatedRightHead: repeatedWorld['upper_arm.R'].head,
                  actualLeftHead: worldResult['upper_arm.L'].head,
                  expectedLeftHead: expectedWorld['upper_arm.L'].head,
                }};
              }}
              return results;
            }})()""", await_promise=True)
            for label, actual in rotated_mirror_cases.items():
                if not actual.get("changed"):
                    raise RuntimeError(f"rotated mirror did not run {label}: {actual}")
                for field, expected_field in (
                    ("actualRightHead", "expectedRightHead"),
                    ("repeatedRightHead", "expectedRightHead"),
                    ("actualLeftHead", "expectedLeftHead"),
                ):
                    if distance(actual[field], actual[expected_field]) > 2e-4:
                        raise RuntimeError(
                            f"rotated mirror mismatch {label}:{field} "
                            f"{actual[field]} != {actual[expected_field]}"
                        )

            ik_cases = driver.js("""(async () => {
              const m = await import('/src/twoBoneIk.ts');
              const run = (o) => {
                const r = m.solveTwoBoneIk(o);
                return {
                  ok: r.ok, reachable: r.reachable, clamped: r.clamped, reason: r.reason,
                  lengthError: r.lengthError, targetError: r.targetError,
                  midLength: Math.hypot(...r.mid.map((v, i) => v - r.root[i])),
                  lowerLength: Math.hypot(...r.end.map((v, i) => v - r.mid[i])),
                };
              };
              return {
                unequal: run({root:[0,0,0], mid:[0,1,0], end:[0,1,3], target:[0,1.5,2], pole:[1,0,0]}),
                unequalNear: run({root:[0,0,0], mid:[0,0.2,0], end:[0,0.2,0.5], target:[0,0.1,0.02], pole:[1,0,0]}),
                equal: run({root:[0,0,0], mid:[0,0.3,0], end:[0,0.3,0.3], target:[0,0.4,0.2], pole:[1,0,0]}),
                far: run({root:[0,0,0], mid:[0,0.3,0], end:[0,0.3,0.3], target:[0,0.5,1.5], pole:[1,0,0]}),
                nanRoot: run({root:[NaN,0,0], mid:[0,1,0], end:[0,1,3], target:[0,1.5,2], pole:[1,0,0]}),
                infTarget: run({root:[0,0,0], mid:[0,1,0], end:[0,1,3], target:[0,Infinity,2], pole:[1,0,0]}),
                degenerate: run({root:[0,0,0], mid:[0,0,0], end:[0,1,3], target:[0,1.5,2], pole:[1,0,0]}),
              };
            })()""", await_promise=True)
            if not ik_cases.get("unequal", {}).get("ok") or ik_cases["unequal"].get("lengthError", 1) > 2e-4 or abs(ik_cases["unequal"].get("midLength", 0) - 1.0) > 2e-4 or abs(ik_cases["unequal"].get("lowerLength", 0) - 3.0) > 2e-4:
                raise RuntimeError(f"unequal IK case failed: {ik_cases}")
            if not ik_cases.get("equal", {}).get("ok") or ik_cases["equal"].get("lengthError", 1) > 2e-4:
                raise RuntimeError(f"equal IK case failed: {ik_cases}")
            if ik_cases.get("nanRoot", {}).get("ok") or ik_cases.get("nanRoot", {}).get("reason") != "invalid_input":
                raise RuntimeError(f"NaN IK input was not rejected: {ik_cases}")
            if ik_cases.get("infTarget", {}).get("ok") or ik_cases.get("degenerate", {}).get("ok"):
                raise RuntimeError(f"invalid/degenerate IK input was not rejected: {ik_cases}")
            if ik_cases.get("far", {}).get("ok") is not True or ik_cases["far"].get("reachable") is not False or ik_cases["far"].get("lengthError", 1) > 2e-4:
                raise RuntimeError(f"clamped far IK case broke lengths: {ik_cases}")

            def toggle_form(label: str) -> None:
                clicked = js(driver, f"""(() => {{
                  const row = [...document.querySelectorAll('.form-row')]
                    .find(el => (el.querySelector('label')?.textContent || '').trim() === {json.dumps(label)});
                  const toggle = row?.querySelector('button.toggle, [role=switch]');
                  if (!toggle || toggle.disabled) return false;
                  toggle.click();
                  return true;
                }})()""")
                if not clicked:
                    raise RuntimeError(f"toggle unavailable: {label}")

            def select_bone(name: str) -> None:
                selected = js(driver, f"""(() => {{
                  for (const select of document.querySelectorAll('.rig-inspector select')) {{
                    if ([...select.options].some(option => option.value === {json.dumps(name)})) {{
                      select.value = {json.dumps(name)};
                      select.dispatchEvent(new Event('change', {{bubbles: true}}));
                      return true;
                    }}
                  }}
                  return false;
                }})()""")
                if not selected:
                    raise RuntimeError(f"bone selector missing {name}")
                wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.boneSelected") == name, 8, f"select {name}")
                time.sleep(0.15)

            def viewer_dataset() -> dict[str, str]:
                raw = js(driver, """(() => {
                  const root = document.querySelector('.rig-viewer-wrap .glb-viewer');
                  return root ? {...root.dataset} : {};
                })()""")
                return {str(key): str(value) for key, value in (raw or {}).items()}

            def set_native_input(aria: str, value: float) -> None:
                changed = js(driver, f"""(() => {{
                  const input = [...document.querySelectorAll('input[aria-label]')]
                    .find(el => el.getAttribute('aria-label') === {json.dumps(aria)});
                  if (!input) return false;
                  const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
                  setter.call(input, String({value}));
                  input.dispatchEvent(new Event('input', {{bubbles: true}}));
                  return true;
                }})()""")
                if not changed:
                    raise RuntimeError(f"input missing: {aria}")

            def read_inputs(prefix: str) -> list[float] | None:
                raw = js(driver, f"""(() => [...document.querySelectorAll('input[aria-label]')]
                  .filter(el => (el.getAttribute('aria-label') || '').startsWith({json.dumps(prefix)}))
                  .map(el => Number(el.value)))()""")
                if not isinstance(raw, list) or len(raw) != 3 or not all(math.isfinite(float(v)) for v in raw):
                    return None
                return [float(v) for v in raw]

            def set_target(values: list[float]) -> None:
                for axis, suffix in enumerate(("X", "Y", "Z")):
                    set_native_input(f"IK 目标 {suffix}", values[axis])
                time.sleep(0.12)

            def set_pose_mode(mode: str) -> None:
                switched = js(driver, f"""(() => {{
                  const select = document.querySelector('#pose-preview-mode');
                  if (!select) return false;
                  select.value = {json.dumps(mode)};
                  select.dispatchEvent(new Event('change', {{bubbles: true}}));
                  return true;
                }})()""")
                if not switched:
                    raise RuntimeError("pose mode select unavailable")
                wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.poseMode") == mode, 8, f"pose mode {mode}")

            def set_isolate(enabled: bool) -> None:
                changed = js(driver, f"""(() => {{
                  const row = [...document.querySelectorAll('.bone-control-row')]
                    .find(el => (el.textContent || '').includes('局部隔离'));
                  const input = row?.querySelector('input[type=checkbox]');
                  if (!input || input.checked === {str(enabled).lower()}) return false;
                  input.click();
                  return true;
                }})()""")
                if not changed:
                    raise RuntimeError("isolation checkbox unavailable")

            # --- FK preview: real local rotation changes the skeleton preview
            # but never dirties the rest draft or creates a version. ---
            toggle_form("姿态预览")
            wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.posePreview") == "true", 10, "pose preview enabled")
            wait_for(lambda: js(driver, "Boolean(document.querySelector('.pose-preview-panel'))"), 8, "pose panel")
            wait_for(lambda: bool(viewer_dataset().get('poseIkRoot')), 10, "initial ik root diagnostics")
            set_pose_mode("fk")
            wait_for(lambda: viewer_dataset().get('poseMode') == 'fk' and bool(viewer_dataset().get('poseFkTail')), 8, "fk viewer ready")
            select_bone("forearm.R")
            wait_for(lambda: parse_csv2(viewer_dataset().get('boneHeadScreen')) is not None and parse_csv2(viewer_dataset().get('boneTailScreen')) is not None, 8, "forearm projection")
            tail_before = parse_csv2(viewer_dataset().get("boneTailScreen"))
            world_tail_before = parse_csv3(viewer_dataset().get("poseFkTail"))
            set_native_input("FK 旋转 X", 20)
            set_native_input("FK 旋转 Y", 30)
            set_native_input("FK 旋转 Z", 40)
            wait_for(lambda: viewer_dataset().get("poseFkRotation") == "20,30,40", 8, "fk rotation applied")
            try:
                wait_for(lambda: parse_csv3(viewer_dataset().get("poseFkTail")) != world_tail_before, 8, "fk moved skeleton preview")
            except TimeoutError as exc:
                raise RuntimeError(f"FK debug state before={world_tail_before} after={viewer_dataset()}") from exc
            wait_for(lambda: parse_csv2(viewer_dataset().get("boneTailScreen")) != tail_before, 8, "fk moved projected skeleton")
            if viewer_dataset().get("poseBoneRestDirty") != "false":
                raise RuntimeError("FK preview marked rest dirty")
            if js(driver, "document.querySelector('.rig-shell')?.dataset.boneDirty") != "false":
                raise RuntimeError("FK preview dirtied rest draft")
            tail_fk = parse_csv2(viewer_dataset().get("boneTailScreen"))
            if not driver.click_text("button", "重置 FK 姿态"):
                raise RuntimeError("FK reset button missing")
            wait_for(lambda: viewer_dataset().get("poseFkRotation") == "0,0,0", 8, "fk reset")
            wait_for(lambda: parse_csv2(viewer_dataset().get("boneTailScreen")) == tail_before, 8, "fk restored rest")
            driver.screenshot(SCREEN_DIR / "01_fk_pose_1440x900.png")

            # --- IK preview: reachable target, impossible far/near targets, bone
            # length preservation and explicit clamping evidence. ---
            set_pose_mode("ik")
            select_bone("hand.R")
            wait_for(lambda: read_inputs("IK 目标") is not None, 8, "ik target inputs")
            current_root = parse_csv3(viewer_dataset().get("poseIkRoot"))
            rest_target = read_inputs("IK 目标")
            if not current_root or not rest_target:
                raise RuntimeError("IK root/target diagnostics unavailable")
            rest_length = distance(current_root, rest_target)
            if rest_length <= 1e-4:
                raise RuntimeError(f"invalid arm chain length: {rest_length}")
            direction = [(rest_target[i] - current_root[i]) / rest_length for i in range(3)]
            reachable_ratio = None
            for ratio in (0.78, 0.84, 0.70, 0.62):
                set_target([current_root[i] + direction[i] * rest_length * ratio for i in range(3)])
                time.sleep(0.15)
                if viewer_dataset().get("poseIkReachable") == "true":
                    reachable_ratio = ratio
                    break
            if reachable_ratio is None:
                raise RuntimeError(f"IK reachable target was not accepted: {viewer_dataset()}")
            if viewer_dataset().get("poseIkReason") != "ok":
                raise RuntimeError(f"unexpected reachable reason: {viewer_dataset().get('poseIkReason')}")
            bend_reachable = float(viewer_dataset().get("poseIkBendAngle") or 0)
            length_error = float(viewer_dataset().get("poseBoneLengthError") or 1)
            target_error = float(viewer_dataset().get("poseIkTargetError") or 1)
            if not (5.0 <= bend_reachable <= 150.0):
                raise RuntimeError(f"IK reachable bend outside limits: {bend_reachable}")
            if length_error > 2e-4 or target_error > 2e-4:
                raise RuntimeError(f"IK precision failed: length={length_error}, target={target_error}")
            if viewer_dataset().get("poseBoneRestDirty") != "false":
                raise RuntimeError("IK preview marked rest dirty")
            driver.screenshot(SCREEN_DIR / "02_ik_reachable_1440x900.png")

            far_target = [current_root[i] + direction[i] * rest_length * 1.5 for i in range(3)]
            set_target(far_target)
            wait_for(lambda: viewer_dataset().get("poseIkReason") == "clamped_too_far", 8, "far target clamped")
            far_bend = float(viewer_dataset().get("poseIkBendAngle") or 999)
            far_error = float(viewer_dataset().get("poseIkTargetError") or 1)
            far_len = float(viewer_dataset().get("poseBoneLengthError") or 1)
            if viewer_dataset().get("poseIkReachable") != "false" or viewer_dataset().get("poseIkClamped") != "true":
                raise RuntimeError(f"far target not flagged unreachable: {viewer_dataset()}")
            if not (0.0 <= far_bend <= 6.0) or far_error > 2e-4 or far_len > 2e-4:
                raise RuntimeError(f"far clamp geometry invalid: bend={far_bend}, err={far_error}, len={far_len}")
            driver.screenshot(SCREEN_DIR / "03_ik_clamped_far_1440x900.png")

            set_target(current_root)
            wait_for(lambda: viewer_dataset().get("poseIkReason") == "clamped_too_close", 8, "near target clamped")
            near_bend = float(viewer_dataset().get("poseIkBendAngle") or 0)
            near_error = float(viewer_dataset().get("poseIkTargetError") or 1)
            near_len = float(viewer_dataset().get("poseBoneLengthError") or 1)
            if near_error > 2e-4 or near_len > 2e-4 or not (120.0 <= near_bend <= 151.0):
                raise RuntimeError(f"near clamp geometry invalid: bend={near_bend}, err={near_error}, len={near_len}")

            # Foot chain uses the same solver with the knee pole on the opposite side.
            select_bone("foot.L")
            wait_for(lambda: bool(viewer_dataset().get("poseIkRoot")), 8, "foot ik root")
            time.sleep(0.15)
            foot_root = parse_csv3(viewer_dataset().get("poseIkRoot"))
            foot_target = read_inputs("IK 目标")
            if not foot_root or not foot_target:
                raise RuntimeError("foot IK diagnostics unavailable")
            foot_length = distance(foot_root, foot_target)
            foot_dir = [(foot_target[i] - foot_root[i]) / foot_length for i in range(3)]
            set_target([foot_root[i] + foot_dir[i] * foot_length * 0.75 for i in range(3)])
            wait_for(lambda: viewer_dataset().get("poseIkReachable") == "true", 8, "foot ik reachable")
            if float(viewer_dataset().get("poseBoneLengthError") or 1) > 2e-4:
                raise RuntimeError("foot IK changed bone length")

            # Real pointer drag on the wrist joint updates the IK target while
            # keeping lengths/rest immutable.
            select_bone("hand.R")
            time.sleep(0.2)
            hand_root = parse_csv3(viewer_dataset().get("poseIkRoot"))
            hand_target = read_inputs("IK 目标")
            if not hand_root or not hand_target:
                raise RuntimeError("hand IK diagnostics unavailable")
            hand_length = distance(hand_root, hand_target)
            hand_dir = [(hand_target[i] - hand_root[i]) / hand_length for i in range(3)]
            set_target([hand_root[i] + hand_dir[i] * hand_length * 0.8 for i in range(3)])
            wait_for(lambda: viewer_dataset().get("poseIkReachable") == "true", 8, "hand target ready for drag")
            before_drag_target = read_inputs("IK 目标")
            screen_point = parse_csv2(viewer_dataset().get("boneHeadScreen"))
            rect = js(driver, """(() => {
              const canvas = document.querySelector('.rig-viewer-wrap .glb-viewer canvas');
              const rect = canvas?.getBoundingClientRect();
              return rect ? {left: rect.left, top: rect.top} : null;
            })()""")
            if not screen_point or not rect:
                raise RuntimeError("pointer drag preconditions missing")
            x = float(rect["left"]) + screen_point[0]
            y = float(rect["top"]) + screen_point[1]
            driver.send("Input.dispatchMouseEvent", {"type": "mousePressed", "x": x, "y": y, "button": "left", "buttons": 1, "clickCount": 1})
            for step in range(1, 5):
                driver.send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x + 12 * step / 4, "y": y, "button": "left", "buttons": 1})
                time.sleep(0.04)
            driver.send("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": x + 12, "y": y, "button": "left", "buttons": 0, "clickCount": 1})
            wait_for(lambda: read_inputs("IK 目标") != before_drag_target, 8, "IK pointer dragged target")
            after_drag_target = read_inputs("IK 目标")
            if float(viewer_dataset().get("poseBoneLengthError") or 1) > 2e-4:
                raise RuntimeError("IK pointer drag changed bone lengths")
            driver.screenshot(SCREEN_DIR / "04_ik_pointer_drag_1440x900.png")

            # Turning preview off must restore the viewer and never create a version.
            toggle_form("姿态预览")
            wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.posePreview") == "false", 8, "pose preview disabled")
            after_pose_versions = len(api_get(f"/api/assets/{asset_id}")["versions"])
            if after_pose_versions != initial_version_count:
                raise RuntimeError(f"pose preview created versions: {initial_version_count} -> {after_pose_versions}")

            # --- Local isolation in rest editing. ---
            toggle_form("骨骼编辑")
            wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.boneEdit") == "true", 10, "bone edit enabled")
            select_bone("forearm.R")
            set_isolate(True)
            wait_for(lambda: viewer_dataset().get("boneIsolateBone") == "forearm.R", 8, "isolation active")
            isolated_count = int(viewer_dataset().get("boneIsolatedCount") or 0)
            if isolated_count != 2:
                raise RuntimeError(f"isolated right forearm subtree should show 2 bones, got {isolated_count}")
            driver.screenshot(SCREEN_DIR / "05_local_isolation_1440x900.png")
            set_isolate(False)
            wait_for(lambda: int(viewer_dataset().get("boneIsolatedCount") or 0) >= 18, 8, "isolation cleared")

            # The new pose panel must also remain reachable in the narrow layout.
            toggle_form("骨骼编辑")
            wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.boneEdit") == "false", 8, "bone edit disabled before narrow pose check")
            toggle_form("姿态预览")
            wait_for(lambda: js(driver, "document.querySelector('.rig-shell')?.dataset.posePreview") == "true", 8, "pose preview enabled for narrow check")
            driver.send("Emulation.setDeviceMetricsOverride", {"width": 480, "height": 800, "deviceScaleFactor": 1, "mobile": False})
            time.sleep(0.5)
            narrow = js(driver, """(() => ({
              overflow: document.documentElement.scrollWidth,
              viewport: window.innerWidth,
              panel: Boolean(document.querySelector('.pose-preview-panel')),
              panelHeight: document.querySelector('.pose-preview-panel')?.getBoundingClientRect().height || 0,
              inputCount: document.querySelectorAll('.pose-preview-panel input').length,
            }))()""")
            if not narrow.get("panel") or int(narrow.get("inputCount") or 0) < 3 or int(narrow.get("overflow") or 0) > int(narrow.get("viewport") or 0) + 1:
                raise RuntimeError(f"narrow pose panel layout invalid: {narrow}")
            driver.screenshot(SCREEN_DIR / "06_pose_480x800.png")

            if driver.errors:
                raise RuntimeError(f"browser errors: {driver.errors}")
            print("ROUND10_POSE_PREVIEW_UI_OK " + json.dumps({
                "shared_vectors": ["neck", "hips", "thigh.L", "mirror_subtree"],
                "legacy_topology_scales": sorted(topology_scale_cases),
                "root_scale_topologies": root_scale_topologies,
                "rotated_mirror_cases": rotated_mirror_cases,
                "ik_cases": ik_cases,
                "fk_tail_before": tail_before,
                "fk_tail_after": tail_fk,
                "ik_reachable_ratio": reachable_ratio,
                "ik_reachable_bend_deg": round(bend_reachable, 3),
                "ik_length_error_m": length_error,
                "ik_target_error_m": target_error,
                "ik_far_bend_deg": round(far_bend, 3),
                "ik_near_bend_deg": round(near_bend, 3),
                "pointer_target_before": before_drag_target,
                "pointer_target_after": after_drag_target,
                "versions_after_preview": after_pose_versions,
                "isolated_bones": isolated_count,
                "narrow_pose_panel": narrow,
                "screens": [str(p) for p in sorted(SCREEN_DIR.glob("0*.png"))],
            }, ensure_ascii=False))
            return 0
        finally:
            if driver:
                driver.close()
            kill_group(chrome)
            kill_group(vite)
            kill_group(backend)


if __name__ == "__main__":
    raise SystemExit(main())
