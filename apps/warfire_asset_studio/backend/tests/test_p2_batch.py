from __future__ import annotations

import json
import os
import shutil
import struct
import tempfile
import time
import unittest
import warnings
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

warnings.filterwarnings("ignore", category=DeprecationWarning)

from warfire_asset_studio import batch, db, pipeline
from warfire_asset_studio.api import create_app
from warfire_asset_studio.config import load_settings
from warfire_asset_studio.glb_inspect import inspect_glb
try:
    from round11_batch4_helpers import create_confirmed_draft, rig_params
except ImportError:  # package-style execution
    from .round11_batch4_helpers import create_confirmed_draft, rig_params

REPO = Path(__file__).resolve().parents[4]
FIXTURES = REPO / "WarfireAssetStudio" / "examples"
BASELINE = REPO / "WarfireAssetStudio" / "baseline" / "cases"
BATCH_FIXTURE = REPO / "WarfireAssetStudio" / "ui" / "checks" / "batch.json"
GODOT = os.environ.get("WAS_GODOT_PATH") or "/Applications/Godot.app/Contents/MacOS/Godot"
BLENDER = os.environ.get("WAS_BLENDER_PATH") or "/Applications/Blender.app/Contents/MacOS/Blender"
TOKEN = "was-p2-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}

EQUIPMENT_NAMES = {
    "青铜短剑": "equipment.bronze_sword",
    "太阳圆盾": "equipment.bronze_shield",
    "罗马短剑": "equipment.roman_sword",
    "长盾": "equipment.long_shield",
    "铁剑": "equipment.iron_sword",
    "木盾": "equipment.wooden_shield",
    "黑曜石剑": "equipment.obsidian_sword",
    "弯刀": "equipment.saber",
}


def scale_glb_root_nodes(source: Path, dest: Path, scale: float) -> None:
    """Uniformly scale glTF root node transforms without external libraries."""
    raw = source.read_bytes()
    magic, version, total = struct.unpack_from("<4sII", raw, 0)
    if magic != b"glTF" or version != 2 or total != len(raw):
        raise ValueError("invalid GLB")
    json_len, json_type = struct.unpack_from("<I4s", raw, 12)
    if json_type != b"JSON":
        raise ValueError("missing JSON chunk")
    doc = json.loads(raw[20 : 20 + json_len].decode("utf-8"))
    scene_index = doc.get("scene", 0)
    root_nodes = doc.get("scenes", [{}])[scene_index].get("nodes", [])
    for node_index in root_nodes:
        node = doc["nodes"][node_index]
        current = node.get("scale", [1.0, 1.0, 1.0])
        node["scale"] = [float(current[i]) * scale for i in range(3)]
    json_bytes = json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    json_bytes += b" " * ((4 - len(json_bytes) % 4) % 4)
    bin_chunk = raw[20 + json_len :]
    out = struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(json_bytes) + len(bin_chunk))
    out += struct.pack("<I4s", len(json_bytes), b"JSON") + json_bytes + bin_chunk
    dest.write_bytes(out)


class P2BatchBase(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="was_p2_")
        self.root = Path(self.temp.name)
        self.workspace = self.root / "workspace"
        self.settings = load_settings(
            repo_root=REPO,
            workspace_root=self.workspace,
            api_token=TOKEN,
            blender_path=BLENDER,
            godot_path=GODOT,
        )
        # Keep fixture-written DB/manifest paths on the same resolved workspace
        # root used by production batch/version validation (macOS /var alias).
        self.workspace = self.settings.workspace_root
        db.init_db(self.settings)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def client(self):
        return TestClient(create_app(self.settings))

    def ensure_authoritative_rig(self, client: TestClient, asset_id: str) -> str:
        """Recover a legacy rig into v2 and complete required human confirmation."""
        created = client.post(
            "/api/jobs", headers=AUTH,
            json={"type": "rig", "asset_id": asset_id, "params": {}},
        )
        self.assertEqual(created.status_code, 200, created.text)
        done = self.wait_job(client, created.json()["id"], timeout=120)
        self.assertEqual(done["state"], "passed", done.get("error_message"))
        version = str(done["result"]["version"])
        if done["result"].get("candidate"):
            confirmed = client.post(
                f"/api/assets/{asset_id}/versions/{version}/confirm", headers=AUTH,
                json={"actor": "p2-test", "reason": "确认 legacy rig 的估算 rest 后继续派生"},
            )
            self.assertEqual(confirmed.status_code, 200, confirmed.text)
        detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
        self.assertEqual(detail["latest_version"], version)
        self.assertTrue(detail["latest"]["manifest"]["rest_record"])
        return version

    def import_bytes(self, client: TestClient, path: Path, *, name: str, kind: str = "unit", civilization: str = "egypt", unit_type: str = "infantry") -> dict:
        response = client.post(
            "/api/assets/import",
            params={"filename": path.name, "name": name, "kind": kind, "civilization": civilization, "unit_type": unit_type},
            headers=AUTH,
            content=path.read_bytes(),
        )
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["asset"]

    def clone_asset(self, name: str, glb_path: Path, *, kind: str = "unit", confirmed: bool = False) -> str:
        asset = db.create_asset(self.settings, name=name, kind=kind, civilization="fixture", unit_type=name)
        asset_id = asset["id"]
        source_dir = self.workspace / "assets" / asset_id / "source"
        source_dir.mkdir(parents=True, exist_ok=True)
        target = source_dir / "source.glb"
        shutil.copy2(glb_path, target)
        manifest_path = None
        if confirmed:
            # The six-row scenario assumes the rigs have already been reviewed;
            # embed the same authoritative v2 record that the manifest carries.
            record, armature_name = pipeline.infer_rest_record_from_glb(
                target, template=pipeline.template_by_id("standard_humanoid_18")
            )
            pipeline.attach_rest_record_to_glb(target, target, record, armature_name)
        report = inspect_glb(target)
        report_path = source_dir / "inspection.json"
        report_path.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
        if confirmed:
            manifest_path = source_dir / "manifest.json"
            glb = {"path": target.name, "sha256": report["sha256"], "bytes": target.stat().st_size}
            record_digest = pipeline.record_sha256(record)
            manifest_path.write_text(json.dumps({
                "schema_version": 1, "asset_id": asset_id, "operation": "rig", "version": "v0001",
                "inspection": report, "glb": glb, "files": [glb], "rig": {"bones": report["rig"]["joint_count"]},
                "rest_record": record, "rest_record_sha256": record_digest,
                "rest_schema_version": pipeline.REST_SCHEMA_VERSION,
                "rest_contract_version": pipeline.REST_CONTRACT_VERSION,
                "rest_estimated": bool(record.get("estimated")),
                "rest_confirmation_required": bool(record.get("estimated")),
                "rest_confirmation_status": "confirmed",
                "rest_provenance": record.get("provenance"),
            }))
        db.add_version(
            self.settings,
            asset_id=asset_id,
            version="v0001",
            operation="rig" if confirmed else "import",
            state="published" if confirmed else "imported",
            manifest_path=str(manifest_path) if confirmed else None,
            source_sha256=report["sha256"],
            glb_path=str(target),
            report_path=str(report_path),
        )
        return asset_id

    def wait_job(self, client: TestClient, job_id: str, timeout: float = 120.0) -> dict:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            response = client.get(f"/api/jobs/{job_id}", headers=AUTH)
            self.assertEqual(response.status_code, 200, response.text)
            job = response.json()
            if job["state"] in {"passed", "failed", "interrupted", "cancelled"}:
                return job
            time.sleep(0.2)
        self.fail(f"job timeout: {job_id}")


class P2PrecheckAndApiTests(P2BatchBase):
    def test_batch_fixture_counts_exclusion_overrides_and_row_round(self) -> None:
        fixture = json.loads(BATCH_FIXTURE.read_text(encoding="utf-8"))
        # Never pass fixture.expected into production logic: strip it here.
        rows = [{k: v for k, v in row.items() if k != "expected"} for row in fixture["rows"]]
        ids: list[str] = []
        overrides: dict[str, dict] = {}
        for row in rows:
            asset_id = self.clone_asset(row["name"], FIXTURES / "mannequin_rig.glb", confirmed=True)
            ids.append(asset_id)
            equipment = {}
            if row.get("right"):
                equipment["hand.R"] = EQUIPMENT_NAMES[row["right"]]
            if row.get("left"):
                equipment["hand.L"] = EQUIPMENT_NAMES[row["left"]]
            override: dict = {"equipment": equipment}
            if row["rig"] != "标准人形":
                override["rig_template_id"] = "standard_cavalry"
            overrides[asset_id] = override
        selected = [ids[i] for i, row in enumerate(rows) if row["selected"]]
        options = {
            "steps": {"rig": True, "equip": True, "action": False},
            "required_equipment_slots": ["hand.R", "hand.L"],
            "skip_blocked": True,
        }
        with self.client() as client:
            created = client.post("/api/batches", headers=AUTH, json={
                "name": "批次样例", "asset_ids": ids, "selected_asset_ids": selected,
                "options": options, "row_overrides": overrides,
            })
            self.assertEqual(created.status_code, 200, created.text)
            snap = created.json()
            self.assertEqual(snap["preflight_counts"], {
                "total": 6, "selected": 5, "excluded": 1, "ready": 3, "pending": 2, "not_applicable": 0,
            })
            by_name = {row["asset"]["name"]: row for row in snap["rows"]}
            self.assertEqual(by_name["埃及农民"]["state"], "excluded")
            self.assertEqual(by_name["玛雅战士"]["reason_code"], "missing_equipment")
            self.assertEqual(by_name["蒙古骑兵"]["reason_code"], "template_unavailable")

            # Changing the action template keeps the excluded row excluded and row overrides intact.
            changed = client.put(f"/api/batches/{snap['id']}", headers=AUTH, json={
                "revision": snap["revision"],
                "options": {
                    "steps": {"rig": True, "equip": True, "action": True},
                    "required_equipment_slots": ["hand.R", "hand.L"],
                    "actions": ["idle", "walk"],
                    "skip_blocked": True,
                },
            })
            self.assertEqual(changed.status_code, 200, changed.text)
            changed_snap = changed.json()
            self.assertEqual(changed_snap["preflight_counts"]["ready"], 3)
            by_name2 = {row["asset"]["name"]: row for row in changed_snap["rows"]}
            self.assertEqual(by_name2["埃及农民"]["state"], "excluded")
            self.assertIn("hand.R", by_name2["华夏剑士"]["overrides"]["equipment"])
            # Changing only Huaxia's right weapon keeps other rows' config hashes unchanged and does not add a rig write.
            huaxia_id = next(row["asset_id"] for row in changed_snap["rows"] if row["asset"]["name"] == "华夏剑士")
            before_hashes = {row["asset"]["name"]: row["precheck"]["effective"]["config_hash"] for row in changed_snap["rows"]}
            updated_weapon = client.put(f"/api/batches/{snap['id']}", headers=AUTH, json={
                "revision": changed_snap["revision"],
                "row_overrides": {huaxia_id: {"equipment": {
                    "hand.R": "equipment.roman_sword",
                    "hand.L": "equipment.wooden_shield",
                }}},
            })
            self.assertEqual(updated_weapon.status_code, 200, updated_weapon.text)
            updated_snap = updated_weapon.json()
            after_by_name = {row["asset"]["name"]: row for row in updated_snap["rows"]}
            self.assertNotEqual(after_by_name["华夏剑士"]["precheck"]["effective"]["config_hash"], before_hashes["华夏剑士"])
            self.assertEqual(after_by_name["埃及剑士"]["precheck"]["effective"]["config_hash"], before_hashes["埃及剑士"])
            self.assertEqual(after_by_name["罗马剑士"]["precheck"]["effective"]["config_hash"], before_hashes["罗马剑士"])
            self.assertFalse(any(op.get("step") == "rig" and op.get("action") in {"create", "replace"} for op in after_by_name["华夏剑士"]["precheck"]["operations"]))

            # A derived single-row round fixes Maya's shield without mutating the original snapshot.
            maya_id = next(row["asset_id"] for row in changed_snap["rows"] if row["asset"]["name"] == "玛雅战士")
            derived = client.post(f"/api/batches/{snap['id']}/row-rounds", headers=AUTH, json={
                "asset_id": maya_id,
                "patch": {"equipment": {"hand.R": "equipment.obsidian_sword", "hand.L": "equipment.wooden_shield"}},
            })
            self.assertEqual(derived.status_code, 200, derived.text)
            derived_snap = derived.json()
            self.assertEqual(derived_snap["parent_snapshot_id"], snap["id"])
            self.assertEqual(derived_snap["preflight_counts"]["ready"], 1)
            self.assertEqual(len(derived_snap["rows"]), 1)
            original_again = client.get(f"/api/batches/{snap['id']}", headers=AUTH).json()
            self.assertEqual(original_again["preflight_counts"]["pending"], 2)

    def test_only_action_without_rig_blocks_and_static_asset_bypasses(self) -> None:
        with self.client() as client:
            static_id = self.import_bytes(client, FIXTURES / "mannequin_static.glb", name="无骨人形")["id"]
            building_id = self.import_bytes(client, BASELINE / "static.glb", name="静态建筑", kind="building")["id"]
            snap = client.post("/api/batches", headers=AUTH, json={
                "name": "步骤边界", "asset_ids": [static_id, building_id], "selected_asset_ids": [static_id, building_id],
                "options": {"steps": {"rig": False, "equip": False, "action": True}, "actions": ["idle"], "required_equipment_slots": []},
            }).json()
            by_id = {row["asset_id"]: row for row in snap["rows"]}
            self.assertEqual(by_id[static_id]["state"], "blocked")
            self.assertEqual(by_id[static_id]["reason_code"], "missing_rig_for_downstream")
            self.assertFalse(any(op.get("step") == "rig" and op.get("action") == "create" for op in by_id[static_id]["precheck"]["operations"]))
            self.assertEqual(by_id[building_id]["state"], "skipped")
            self.assertEqual(by_id[building_id]["reason_code"], "static_bypass")
            self.assertEqual(snap["preflight_counts"]["not_applicable"], 1)
            self.assertEqual(snap["preflight_counts"]["ready"], 0)
            run = client.post(f"/api/batches/{snap['id']}/execute", headers=AUTH, json={"revision": snap["revision"]})
            self.assertEqual(run.status_code, 409)
            self.assertEqual(run.json()["detail"], "no_ready_rows")


    def test_unit_template_resolution_and_ambiguity(self) -> None:
        with self.client() as client:
            asset = self.import_bytes(client, FIXTURES / "mannequin_rig.glb", name="埃及步兵", civilization="古埃及", unit_type="infantry")
            asset_id = asset["id"]
            base = {
                "steps": {"rig": True, "equip": False, "action": False},
                "required_equipment_slots": [],
                "common_template_confirmed": False,
                "unit_templates": [
                    {"civilization": "古埃及", "unit_type": "infantry", "rig_template_id": "standard_humanoid_18", "confirmed": True}
                ],
            }
            snap = client.post("/api/batches", headers=AUTH, json={
                "name": "兵种模板", "asset_ids": [asset_id], "selected_asset_ids": [asset_id], "options": base,
            }).json()
            effective = snap["rows"][0]["precheck"]["effective"]
            self.assertEqual(effective["rig_template_source"], "unit_template")
            self.assertEqual(snap["rows"][0]["state"], "skipped")  # existing rig reused => no write needed
            ambiguous_options = dict(base)
            ambiguous_options["unit_templates"] = [
                {"civilization": "古埃及", "unit_type": "infantry", "rig_template_id": "standard_humanoid_18", "confirmed": True},
                {"civilization": "古埃及", "unit_type": "*", "rig_template_id": "standard_other", "confirmed": True},
            ]
            updated = client.put(f"/api/batches/{snap['id']}", headers=AUTH, json={"revision": snap["revision"], "options": ambiguous_options})
            self.assertEqual(updated.status_code, 200, updated.text)
            self.assertEqual(updated.json()["rows"][0]["reason_code"], "rig_template_ambiguous")

    def test_assembly_validation_and_draft_api(self) -> None:
        with self.client() as client:
            asset_id = self.import_bytes(client, FIXTURES / "mannequin_rig.glb", name="装配测试")["id"]
            bad = client.put(f"/api/assets/{asset_id}/assembly", headers=AUTH, json={
                "items": [{"slot": "hand.R", "equipment_id": "equipment.bronze_shield", "correction": {}}]
            })
            self.assertEqual(bad.status_code, 409, bad.text)
            self.assertIn("不允许装配", bad.json()["detail"])
            good_items = [
                {"slot": "hand.R", "equipment_id": "equipment.bronze_sword", "correction": {}},
                {"slot": "hand.L", "equipment_id": "equipment.bronze_shield", "correction": {}},
            ]
            saved = client.put(f"/api/assets/{asset_id}/assembly", headers=AUTH, json={"items": good_items})
            self.assertEqual(saved.status_code, 200, saved.text)
            self.assertEqual(len(client.get(f"/api/assets/{asset_id}/assembly", headers=AUTH).json()["items"]), 2)
            applied = client.post(f"/api/assets/{asset_id}/assembly/apply", headers=AUTH, json={"items": good_items})
            self.assertEqual(applied.status_code, 409, applied.text)
            self.assertIn("确认", applied.json()["detail"])
            confirmed = self.clone_asset("已确认", FIXTURES / "mannequin_rig.glb", confirmed=True)
            applied = client.post(f"/api/assets/{confirmed}/assembly/apply", headers=AUTH, json={"items": good_items})
            self.assertEqual(applied.status_code, 200, applied.text)
            self.assertEqual(applied.json()["type"], "equip")

    def test_action_dependencies_before_enqueue(self) -> None:
        pending = self.clone_asset("待确认", FIXTURES / "mannequin_rig.glb")
        plain = self.clone_asset("无骨架", FIXTURES / "mannequin_static.glb")
        ready = self.clone_asset("已确认", FIXTURES / "mannequin_rig.glb", confirmed=True)
        with self.client() as client:
            for asset_id, actions in [(plain, ["idle"]), (pending, ["idle"]), (ready, ["attack"]), (ready, ["idle", "block"])]:
                response = client.post("/api/jobs", headers=AUTH, json={
                    "type": "actions", "asset_id": asset_id, "params": {"actions": actions},
                })
                self.assertEqual(response.status_code, 409, response.text)
                check = batch.precheck_row(self.settings, db.get_asset(self.settings, asset_id), "v0001",
                    {"steps": {"action": True}, "actions": actions})
                self.assertEqual(check["state"], "blocked", check)
            self.assertFalse(client.get("/api/jobs", headers=AUTH).json())
            response = client.post("/api/jobs", headers=AUTH, json={
                "type": "actions", "asset_id": ready, "params": {"actions": ["run", "gather", "build", "hit", "death", "ranged_attack"]},
            })
            self.assertEqual(response.status_code, 200, response.text)


class P2RealPipelineTests(P2BatchBase):
    def test_full_batch_preview_cache_and_height_independent_actions(self) -> None:
        with self.client() as client:
            asset_id = self.import_bytes(client, FIXTURES / "mannequin_static.glb", name="P2 全链人形")["id"]
            # R11-B4.1: unskinned creation happens only after explicit
            # pre-bind confirmation on the single-asset route. The batch then
            # reuses that published rig and exercises equipment/actions/cache.
            first_draft = create_confirmed_draft(client, asset_id, headers=AUTH, auto_ground=True)
            first_rig = client.post(
                "/api/jobs", headers=AUTH,
                json={"type": "rig", "asset_id": asset_id, "params": rig_params(first_draft, auto_ground=True)},
            )
            self.assertEqual(first_rig.status_code, 200, first_rig.text)
            first_rig_done = self.wait_job(client, first_rig.json()["id"], timeout=120)
            self.assertEqual(first_rig_done["state"], "passed", first_rig_done.get("error_message"))
            self.assertEqual(first_rig_done["result"]["version"], "v0002")
            options = {
                "steps": {"rig": True, "equip": True, "action": True},
                "required_equipment_slots": ["hand.R", "hand.L"],
                "equipment_defaults": {"hand.R": "equipment.bronze_sword", "hand.L": "equipment.bronze_shield", "sheath.R": "equipment.roman_sword"},
                "actions": ["idle", "attack", "block", "draw_weapon"], "action_policy": "only_missing", "skip_blocked": True,
            }
            snap = client.post("/api/batches", headers=AUTH, json={
                "name": "全链预览", "asset_ids": [asset_id], "selected_asset_ids": [asset_id], "options": options,
            }).json()
            self.assertEqual(snap["preflight_counts"]["ready"], 1)
            preview = client.post(f"/api/batches/{snap['id']}/preview", headers=AUTH, json={"revision": snap["revision"]})
            self.assertEqual(preview.status_code, 200, preview.text)
            preview_job = self.wait_job(client, preview.json()["jobs"][0]["id"], timeout=120)
            self.assertEqual(preview_job["state"], "passed", preview_job.get("error_message"))
            self.assertTrue(preview_job["result"]["stages"]["rig"].get("skipped"))
            self.assertTrue(preview_job["result"]["stages"]["equip"]["version"])
            self.assertTrue(preview_job["result"]["stages"]["action"]["version"])
            after_preview = client.get(f"/api/batches/{snap['id']}", headers=AUTH).json()
            self.assertEqual(after_preview["rows"][0]["state"], "ready")
            self.assertEqual(after_preview["rows"][0]["result"]["preview"]["state"], "passed")
            preview_asset = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            preview_versions = [(v["version"], v["operation"]) for v in preview_asset["versions"]]
            self.assertEqual([op for _, op in preview_versions], ["actions", "equip", "rig", "import"])
            # Preview is candidate-only: latest still points at the frozen,
            # already-confirmed rig source version and no new published
            # pointer is created for equip/actions before formal approval.
            self.assertEqual(preview_asset["latest_version"], "v0002")
            self.assertEqual(preview_asset["latest"]["version"], "v0002")
            candidates = [v for v in preview_asset["versions"] if v.get("state") == "candidate"]
            self.assertEqual(len(candidates), 2)
            self.assertEqual(next(v for v in preview_asset["versions"] if v["operation"] == "rig")["state"], "published")
            preview_action = next(v for v in preview_asset["versions"] if v["operation"] == "actions")
            self.assertEqual(preview_action["state"], "candidate")
            action_manifest = preview_action["manifest"]
            self.assertIn("idle", action_manifest["actions"])
            self.assertIn("attack", action_manifest["actions"])
            self.assertEqual(set(action_manifest["equipment_items"]), {"equipment.bronze_sword", "equipment.bronze_shield", "equipment.roman_sword"})
            self.assertTrue(action_manifest["godot"]["ok"])
            self.assertTrue(any(e.get("type") == "attack_peak" for e in action_manifest["action_events"]))
            switch_events = [e for e in action_manifest["action_events"] if e.get("type") == "socket_switch"]
            self.assertEqual(len(switch_events), 1)
            self.assertEqual(switch_events[0].get("from"), "hand.R")
            self.assertEqual(switch_events[0].get("to"), "sheath.R")
            equip_version = next(v for v in preview_asset["versions"] if v["operation"] == "equip")
            equip_report_path = next((Path(f["path"]) for f in equip_version["manifest"]["files"] if f.get("role") == "equip_report"), None)
            if equip_report_path is not None and not equip_report_path.is_absolute():
                equip_report_path = Path(equip_version["glb_path"]).parent / equip_report_path
            self.assertIsNotNone(equip_report_path)
            equip_report = json.loads(Path(equip_report_path).read_text(encoding="utf-8"))
            sheath_item = next(item for item in equip_report["items"] if item["slot"] == "sheath.R")
            self.assertGreater(sheath_item["follow_displacement"], 0.005)

            # Formal run after preview reuses cached stage versions and publishes nothing new.
            formal = client.post(f"/api/batches/{snap['id']}/execute", headers=AUTH, json={"revision": after_preview["revision"]})
            self.assertEqual(formal.status_code, 200, formal.text)
            formal_job = self.wait_job(client, formal.json()["jobs"][0]["id"], timeout=60)
            self.assertEqual(formal_job["state"], "passed", formal_job.get("error_message"))
            self.assertTrue(formal_job["result"]["cache_hit"])
            after_formal = client.get(f"/api/batches/{snap['id']}", headers=AUTH).json()
            self.assertEqual(after_formal["rows"][0]["state"], "passed")
            final_asset = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            self.assertEqual(len(final_asset["versions"]), len(preview_asset["versions"]))
            self.assertEqual(final_asset["latest_version"], preview_action["version"])
            self.assertEqual(final_asset["latest"]["version"], preview_action["version"])
            self.assertTrue(all(v.get("state") == "published" for v in final_asset["versions"] if v.get("operation") in {"rig", "equip", "actions"}))

            # A uniformly scaled (different height) rigged copy accepts the same rotation clips.
            scaled_dir = self.root / "scaled"
            scaled_dir.mkdir()
            scaled_glb = scaled_dir / "hero_72pct.glb"
            scale_glb_root_nodes(FIXTURES / "mannequin_rig.glb", scaled_glb, 0.72)
            self.assertTrue(inspect_glb(scaled_glb)["ok"])
            scaled_asset = self.import_bytes(client, scaled_glb, name="P2 不同身高人形")
            scaled_id = scaled_asset["id"]
            self.ensure_authoritative_rig(client, scaled_id)
            scaled_snap = client.post("/api/batches", headers=AUTH, json={
                "name": "身高复用动作",
                "asset_ids": [scaled_id], "selected_asset_ids": [scaled_id],
                "options": {"steps": {"rig": False, "equip": False, "action": True}, "actions": ["idle", "walk"], "required_equipment_slots": [], "skip_blocked": True},
            }).json()
            self.assertEqual(scaled_snap["preflight_counts"]["ready"], 1)
            scaled_run = client.post(f"/api/batches/{scaled_snap['id']}/execute", headers=AUTH, json={"revision": scaled_snap["revision"]})
            self.assertEqual(scaled_run.status_code, 200, scaled_run.text)
            scaled_job = self.wait_job(client, scaled_run.json()["jobs"][0]["id"], timeout=90)
            self.assertEqual(scaled_job["state"], "passed", scaled_job.get("error_message"))
            scaled_latest = client.get(f"/api/assets/{scaled_id}", headers=AUTH).json()["latest"]
            self.assertIn("idle", scaled_latest["manifest"]["actions"])
            self.assertIn("walk", scaled_latest["manifest"]["actions"])

    def test_external_static_equipment_glb_is_really_attached(self) -> None:
        with self.client() as client:
            asset_id = self.import_bytes(client, FIXTURES / "mannequin_rig.glb", name="外部装备测试")["id"]
            self.ensure_authoritative_rig(client, asset_id)
            items = [{
                "slot": "hand.R",
                "equipment_id": "equipment.bronze_sword",
                "glb_path": str(BASELINE / "static.glb"),
                "correction": {"offset": [0, 0, 0], "rotation_deg": [0, 0, 0], "scale": [0.25, 0.25, 0.25]},
            }]
            job = client.post(f"/api/assets/{asset_id}/assembly/apply", headers=AUTH, json={"items": items}).json()
            done = self.wait_job(client, job["id"], timeout=60)
            self.assertEqual(done["state"], "passed", done.get("error_message"))
            detail = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            manifest = detail["latest"]["manifest"]
            self.assertEqual(manifest["equipment_data_grade"], "mixed_or_external")
            self.assertTrue(manifest["godot"]["ok"])
            self.assertGreater(manifest["inspection"]["summary"]["mesh_count"], 1)

    def test_failed_row_retry_reuses_published_rig_without_duplicates(self) -> None:
        with self.client() as client:
            asset_id = self.import_bytes(client, FIXTURES / "mannequin_static.glb", name="P2 失败恢复")["id"]
            authority_draft = create_confirmed_draft(client, asset_id, headers=AUTH, auto_ground=True)
            authority = client.post(
                "/api/jobs", headers=AUTH,
                json={"type": "rig", "asset_id": asset_id, "params": rig_params(authority_draft, auto_ground=True)},
            )
            self.assertEqual(authority.status_code, 200, authority.text)
            authority_done = self.wait_job(client, authority.json()["id"], timeout=120)
            self.assertEqual(authority_done["state"], "passed", authority_done.get("error_message"))
            self.assertEqual(authority_done["result"]["version"], "v0002")
            options = {
                "steps": {"rig": True, "equip": True, "action": False},
                "required_equipment_slots": ["hand.R"], "equipment_defaults": {"hand.R": "equipment.bronze_sword"},
                "actions": [], "skip_blocked": True,
            }
            snap = client.post("/api/batches", headers=AUTH, json={
                "name": "失败恢复", "asset_ids": [asset_id], "selected_asset_ids": [asset_id], "options": options,
            }).json()
            original = pipeline._run_blender_adapter
            state = {"failed_once": False}

            def flaky(*args, **kwargs):
                if kwargs.get("script_name") == "apply_equipment.py" and not state["failed_once"]:
                    state["failed_once"] = True
                    raise RuntimeError("模拟装配阶段故障")
                return original(*args, **kwargs)

            with patch.object(pipeline, "_run_blender_adapter", side_effect=flaky):
                run = client.post(f"/api/batches/{snap['id']}/execute", headers=AUTH, json={"revision": snap["revision"]})
                self.assertEqual(run.status_code, 200, run.text)
                failed = self.wait_job(client, run.json()["jobs"][0]["id"], timeout=120)
                self.assertEqual(failed["state"], "failed")
                self.assertIn("模拟装配阶段故障", failed["error_message"])
                mid = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
                self.assertEqual([v["operation"] for v in mid["versions"]].count("rig"), 1)
                self.assertEqual([v["operation"] for v in mid["versions"]].count("equip"), 0)
                failed_batch = client.get(f"/api/batches/{snap['id']}", headers=AUTH).json()
                self.assertEqual(failed_batch["rows"][0]["state"], "failed")

                retried = client.post(f"/api/batches/{snap['id']}/rows/{asset_id}/retry", headers=AUTH)
                self.assertEqual(retried.status_code, 200, retried.text)
                done = self.wait_job(client, failed["id"], timeout=120)
                self.assertEqual(done["state"], "passed", done.get("error_message"))
                self.assertEqual(done["attempt"], 2)

            final_asset = client.get(f"/api/assets/{asset_id}", headers=AUTH).json()
            ops = [v["operation"] for v in final_asset["versions"]]
            self.assertEqual(ops.count("rig"), 1)
            self.assertEqual(ops.count("equip"), 1)
            final_batch = client.get(f"/api/batches/{snap['id']}", headers=AUTH).json()
            self.assertEqual(final_batch["rows"][0]["state"], "passed")


if __name__ == "__main__":
    unittest.main()
