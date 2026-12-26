from __future__ import annotations

import base64
import io
import json
import os
import shutil
import tempfile
import time
import unittest
import warnings
from contextlib import contextmanager
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image

warnings.filterwarnings("ignore", category=DeprecationWarning)

from warfire_asset_studio import generation
from warfire_asset_studio import db
from warfire_asset_studio.api import create_app
from warfire_asset_studio.config import load_settings
from warfire_asset_studio.generation_contract import build_request, load_provider_contract

REPO = Path(__file__).resolve().parents[4]
TOKEN = "was-p4-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
STATIC_FIXTURE = REPO / "WarfireAssetStudio" / "baseline" / "cases" / "static.glb"


def png_bytes(color: tuple[int, int, int] = (180, 120, 60), size: tuple[int, int] = (96, 96)) -> bytes:
    img = Image.new("RGB", size, color)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


@contextmanager
def temp_env(values: dict[str, str | None]):
    old = {key: os.environ.get(key) for key in values}
    try:
        for key, value in values.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        yield
    finally:
        for key, value in old.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


class FakeFalResponse:
    def __init__(self, status_code: int, payload: dict):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        return self._payload


class FakeFalState:
    """In-memory fal queue fixture; tests never open a real HTTP connection."""

    def __init__(
        self,
        *,
        statuses: list[str] | None = None,
        result_payload: dict | None = None,
        submit_status: int = 200,
        cancel_status: int = 200,
    ):
        self.calls: list[dict] = []
        self.statuses = list(statuses or ["COMPLETED"])
        self.status_index = 0
        self.result_payload = result_payload or {"model_mesh": {"url": "https://cdn.example/model.glb"}}
        self.submit_status = submit_status
        self.cancel_status = cancel_status
        self.downloads: list[str] = []

    def client_factory(self, **kwargs):
        return FakeFalClient(self, kwargs)

    def download(self, url: str, dest: Path, max_bytes: int, timeout: float) -> dict:
        self.downloads.append(url)
        raw = STATIC_FIXTURE.read_bytes()
        if len(raw) > max_bytes:
            raise generation.DownloadError("下载超过大小上限", code="download_too_large")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(raw)
        return {
            "path": str(dest),
            "bytes": len(raw),
            "sha256": generation.hashlib.sha256(raw).hexdigest(),
        }


class FakeFalClient:
    def __init__(self, state: FakeFalState, kwargs: dict):
        self.state = state
        self.kwargs = kwargs

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def post(self, url: str, **kwargs):
        self.state.calls.append({"method": "POST", "url": url, **kwargs})
        if self.state.submit_status != 200:
            return FakeFalResponse(self.state.submit_status, {"detail": "fake failure"})
        return FakeFalResponse(200, {"request_id": "req_fake_001"})

    def get(self, url: str, **kwargs):
        self.state.calls.append({"method": "GET", "url": url, **kwargs})
        if url.endswith("/status"):
            idx = min(self.state.status_index, len(self.state.statuses) - 1)
            self.state.status_index += 1
            return FakeFalResponse(200, {"status": self.state.statuses[idx]})
        if "/requests/req_fake_001" in url:
            return FakeFalResponse(200, self.state.result_payload)
        return FakeFalResponse(404, {"detail": "not found"})

    def put(self, url: str, **kwargs):
        self.state.calls.append({"method": "PUT", "url": url, **kwargs})
        return FakeFalResponse(self.state.cancel_status, {"status": "CANCELLED"})


class P4GenerationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="was_p4_")
        self.root = Path(self.temp.name)
        self.workspace = self.root / "workspace"
        base = load_settings(repo_root=REPO, workspace_root=self.workspace, api_token=TOKEN)
        self.settings = replace(base, generation_runner_enabled=False)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def client(self):
        return TestClient(create_app(self.settings))

    def upload_ref(self, client: TestClient, group_id: str, raw: bytes, filename: str, view_label: str) -> dict:
        resp = client.post(
            f"/api/generation/groups/{group_id}/references",
            params={"filename": filename, "view_label": view_label},
            headers=AUTH, content=raw,
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        return resp.json()

    def create_group(self, client: TestClient, name: str, model_id: str = "rodin", prompt: str = "a simple wooden crate") -> dict:
        resp = client.post("/api/generation/groups", headers=AUTH, json={
            "name": name, "model_id": model_id, "prompt": prompt, "target_kind": "static",
        })
        self.assertEqual(resp.status_code, 200, resp.text)
        return resp.json()

    def make_batch(self, client: TestClient, group_ids: list[str], *, key: str, mode: str = "simulated", live_confirmed: bool = False):
        preview = client.post("/api/generation/preview", headers=AUTH, json={"group_ids": group_ids})
        self.assertEqual(preview.status_code, 200, preview.text)
        p = preview.json()
        self.assertTrue(p["can_submit"], p)
        created = client.post("/api/generation/batches", headers=AUTH, json={
            "idempotency_key": key, "manifest_hash": p["preview_hash"], "mode": mode,
            "group_ids": group_ids, "live_confirmed": live_confirmed,
        })
        return created, p

    def preview_and_confirm_live(self, settings, group_ids: list[str], key: str, *, live_confirmed: bool = True):
        preview = generation.preview_generation(settings, group_ids=group_ids, mode="live")
        self.assertTrue(preview["confirmation_ready"], preview)
        confirmation = generation.create_confirmation(
            settings,
            group_ids=group_ids,
            mode="live",
            idempotency_key=key,
            manifest_hash=preview["preview_hash"],
            live_confirmed=live_confirmed,
        )
        return preview, confirmation

    def make_live_batch(self, settings, group_ids: list[str], key: str):
        preview, confirmation = self.preview_and_confirm_live(settings, group_ids, key)
        batch = generation.create_batch(
            settings,
            idempotency_key=key,
            manifest_hash=preview["preview_hash"],
            mode="live",
            group_ids=group_ids,
            confirmation_nonce=confirmation["confirmation_nonce"],
            confirmation_fingerprint=confirmation["confirmation_fingerprint"],
        )
        return batch, preview, confirmation

    def copied_repo_settings(self, name: str):
        """Create an isolated settings copy with editable resource contracts."""
        root = self.root / name
        repo = root / "repo"
        shutil.copytree(REPO / "apps" / "warfire_asset_studio" / "resources", repo / "apps" / "warfire_asset_studio" / "resources")
        shutil.copytree(REPO / "WarfireAssetStudio" / "contracts", repo / "WarfireAssetStudio" / "contracts")
        workspace = root / "workspace"
        settings = replace(
            self.settings,
            repo_root=repo,
            workspace_root=workspace,
            db_path=workspace / "was.sqlite3",
        )
        db.init_db(settings)
        return settings, repo / "apps" / "warfire_asset_studio" / "resources" / "generation_providers.json"

    def make_fal_transport(self, state: FakeFalState, *, endpoint: str = "fal-ai/hyper3d/rodin/v2", result_path: str = "model_mesh.url"):
        return generation.FalQueueTransport(
            api_key="fal-fake-secret-value",
            endpoint=endpoint,
            api_base="https://queue.fal.run",
            result_path=result_path,
            client_factory=state.client_factory,
            download_fn=state.download,
        )

    def test_provider_contract_validation_and_draft_preservation(self) -> None:
        with temp_env({"ARK_API_KEY": None, "WAS_ALLOW_PAID_GENERATION": None}):
            with self.client() as client:
                providers = client.get("/api/generation/providers", headers=AUTH)
                self.assertEqual(providers.status_code, 200, providers.text)
                data = providers.json()
                self.assertEqual(data["default_mode"], "simulated")
                self.assertFalse(data["auto_resubmit"])
                by_id = {p["id"]: p for p in data["providers"]}
                self.assertIn("rodin", by_id)
                self.assertIn("trellis", by_id)
                self.assertIn("ark_hyper3d", by_id)
                self.assertEqual(by_id["ark_hyper3d"]["endpoint_id"], "ep-20261226002922-4wkgv")
                self.assertEqual(by_id["ark_hyper3d"]["provider"], "volcengine-ark")
                self.assertTrue(by_id["ark_hyper3d"]["transport_enabled"])
                self.assertEqual(by_id["ark_hyper3d"]["min_images"], 1)
                self.assertIn("image_to_static_glb", by_id["ark_hyper3d"]["modes"])
                self.assertNotIn("text_to_static_glb", by_id["ark_hyper3d"]["modes"])
                self.assertFalse(by_id["ark_hyper3d"]["live_available"])
                self.assertNotIn("hf_secret", json.dumps(data).lower())
                self.assertEqual(by_id["trellis"]["prompt_limit"], 0)
                self.assertEqual(by_id["rodin"]["max_images"], 5)
                self.assertEqual(by_id["rodin"]["provider"], "fal")
                self.assertEqual(by_id["rodin"]["api_base"], "https://queue.fal.run")
                self.assertEqual(by_id["rodin"]["endpoint"], "fal-ai/hyper3d/rodin/v2")
                self.assertEqual(by_id["rodin"]["result_path"], "model_mesh.url")
                self.assertEqual(by_id["rodin"]["pricing"]["maximum"], 0.40)
                self.assertIn("HighPack", by_id["rodin"]["pricing"]["forbidden_options"])
                self.assertEqual(by_id["trellis"]["provider"], "fal")
                self.assertEqual(by_id["trellis"]["endpoint"], "fal-ai/trellis-2")
                self.assertEqual(by_id["trellis"]["fixed"]["resolution"], 512)
                self.assertEqual(by_id["trellis"]["pricing"]["maximum"], 0.35)
                self.assertTrue(by_id["rodin"]["transport_enabled"])
                self.assertTrue(by_id["trellis"]["transport_enabled"])

                # Two images + prompt are invalid for TRELLIS; draft fields remain untouched.
                group = self.create_group(client, "骑手", model_id="trellis", prompt="keep this prompt")
                gid = group["id"]
                self.upload_ref(client, gid, png_bytes((200, 10, 10)), "front.png", "正面")
                self.upload_ref(client, gid, png_bytes((10, 200, 10)), "side.png", "侧面")
                preview = client.post("/api/generation/preview", headers=AUTH, json={"group_ids": [gid]}).json()
                self.assertFalse(preview["can_submit"])
                codes = {b["code"] for b in preview["groups"][0]["blockers"]}
                self.assertIn("image_count_incompatible", codes)
                self.assertIn("prompt_incompatible", codes)
                still = client.get(f"/api/generation/groups/{gid}", headers=AUTH).json()
                self.assertEqual(still["prompt"], "keep this prompt")
                self.assertEqual(len(still["references"]), 2)

                # Switching model keeps prompt/images/order; Rodin accepts 2 images + prompt.
                patched = client.put(f"/api/generation/groups/{gid}", headers=AUTH, json={"model_id": "rodin"}).json()
                self.assertEqual(patched["prompt"], "keep this prompt")
                self.assertEqual(len(patched["references"]), 2)
                preview2 = client.post("/api/generation/preview", headers=AUTH, json={"group_ids": [gid]}).json()
                self.assertTrue(preview2["can_submit"])
                order = [r["sha256"] for r in patched["references"]]
                reversed_group = client.put(f"/api/generation/groups/{gid}/references/order", headers=AUTH, json={"ids": [patched["references"][1]["id"], patched["references"][0]["id"]]})
                self.assertEqual(reversed_group.status_code, 200, reversed_group.text)
                self.assertEqual([r["sha256"] for r in reversed_group.json()["references"]], list(reversed(order)))

                # Ark requires at least one reference image, a prompt, and rejects
                # pose/unsupported settings without deleting drafts.
                text_only = self.create_group(client, "纯文字禁止", model_id="ark_hyper3d", prompt="a mech without images")
                text_preview = client.post("/api/generation/preview", headers=AUTH, json={"group_ids": [text_only["id"]]}).json()
                self.assertIn("image_required", {b["code"] for b in text_preview["groups"][0]["blockers"]})
                ark = self.create_group(client, "机甲", model_id="ark_hyper3d", prompt="")
                ark_id = ark["id"]
                self.upload_ref(client, ark_id, png_bytes((30, 30, 220)), "mech.png", "主图")
                blocked = client.post("/api/generation/preview", headers=AUTH, json={"group_ids": [ark_id]}).json()
                self.assertIn("prompt_required", {b["code"] for b in blocked["groups"][0]["blockers"]})
                updated_ark = client.put(f"/api/generation/groups/{ark_id}", headers=AUTH, json={"prompt": "orange quadrupedal mech", "pose_enabled": True}).json()
                blocked_pose = client.post("/api/generation/preview", headers=AUTH, json={"group_ids": [ark_id]}).json()
                self.assertIn("pose_incompatible", {b["code"] for b in blocked_pose["groups"][0]["blockers"]})
                self.assertTrue(updated_ark["pose_enabled"])
                self.assertEqual(updated_ark["prompt"], "orange quadrupedal mech")

    def test_idempotency_simulation_asset_acceptance_and_live_gate(self) -> None:
        with temp_env({"ARK_API_KEY": None, "WAS_ALLOW_PAID_GENERATION": None}):
            with self.client() as client:
                group = self.create_group(client, "模拟静态箱", model_id="rodin", prompt="a wooden crate")
                gid = group["id"]
                self.upload_ref(client, gid, png_bytes((150, 100, 50)), "crate.png", "主图")
                created, preview = self.make_batch(client, [gid], key="idem-p4-0001")
                self.assertEqual(created.status_code, 200, created.text)
                batch = created.json()
                self.assertEqual(batch["mode"], "simulated")
                self.assertEqual(len(batch["items"]), 1)
                # Duplicate click/idempotency key returns exactly the same batch.
                duplicate = client.post("/api/generation/batches", headers=AUTH, json={
                    "idempotency_key": "idem-p4-0001", "manifest_hash": preview["preview_hash"],
                    "mode": "simulated", "group_ids": [gid],
                })
                self.assertEqual(duplicate.status_code, 200, duplicate.text)
                self.assertEqual(duplicate.json()["id"], batch["id"])
                self.assertEqual(len(generation.list_items(self.settings)), 1)
                # Manifest changed after preview must be rejected without creating a batch or network request.
                stale = client.post("/api/generation/batches", headers=AUTH, json={
                    "idempotency_key": "idem-p4-stale", "manifest_hash": "0" * 64,
                    "mode": "simulated", "group_ids": [gid],
                })
                self.assertEqual(stale.status_code, 409)
                self.assertEqual(stale.json()["detail"]["code"], "manifest_changed")

                transport = generation.SimulatedTransport()
                generation.process_item(self.settings, batch["items"][0]["id"], transport)
                self.assertEqual(transport.submit_count, 1)
                self.assertEqual(transport.download_count, 1)
                after = client.get(f"/api/generation/batches/{batch['id']}", headers=AUTH).json()
                item = after["items"][0]
                self.assertEqual(item["display_state"], "可进入检查")
                self.assertEqual(item["quality_state"], "passed")
                self.assertFalse(item["submit_state"] == "intent_recorded")
                asset = client.get(f"/api/assets/{item['asset_id']}", headers=AUTH).json()
                self.assertEqual(asset["versions"][0]["operation"], "generation_download")
                self.assertFalse(asset["versions"][0]["manifest"]["formal_gameplay_asset"])
                self.assertEqual(asset["versions"][0]["manifest"]["manual_art_review_status"], "pending")
                self.assertIn("simulated_generation", asset["tags"])
                report = client.get(f"/api/generation/items/{item['id']}/report", headers=AUTH).json()
                self.assertTrue(report["generation_quality"]["ok"])
                # Repeat processing must never submit again.
                generation.process_item(self.settings, item["id"], transport)
                self.assertEqual(transport.submit_count, 1)

                # Ark live mode is blocked by default, even with a credential present; no network call.
                ark = self.create_group(client, "真实调用闸门", model_id="ark_hyper3d", prompt="a blue ceramic vase")
                self.upload_ref(client, ark["id"], png_bytes((20, 80, 220)), "vase.png", "主图")
                with temp_env({"ARK_API_KEY": "test-secret-value-do-not-leak", "WAS_ALLOW_PAID_GENERATION": None}):
                    caps = client.get("/api/generation/providers", headers=AUTH)
                    self.assertNotIn("test-secret-value-do-not-leak", caps.text)
                    ark_cap = next(p for p in caps.json()["providers"] if p["id"] == "ark_hyper3d")
                    self.assertTrue(ark_cap["credential_presence"]["ARK_API_KEY"])
                    self.assertFalse(ark_cap["live_available"])
                    preview_live = client.post("/api/generation/preview", headers=AUTH, json={"group_ids": [ark["id"]]}).json()
                    live = client.post("/api/generation/batches", headers=AUTH, json={
                        "idempotency_key": "idem-live-blocked", "manifest_hash": preview_live["preview_hash"],
                        "mode": "live", "group_ids": [ark["id"]], "live_confirmed": True,
                    })
                    self.assertEqual(live.status_code, 403, live.text)
                    self.assertEqual(live.json()["detail"]["code"], "live_blocked")
                    self.assertEqual(len(generation.list_items(self.settings)), 1)

                with temp_env({"ARK_API_KEY": "test-secret-value-do-not-leak", "WAS_ALLOW_PAID_GENERATION": "1"}):
                    gated = client.get("/api/generation/providers", headers=AUTH).json()
                    ark_gated = next(p for p in gated["providers"] if p["id"] == "ark_hyper3d")
                    self.assertTrue(ark_gated["live_available"])
                    self.assertEqual(ark_gated["live_validation"], "unverified_upload")
                    self.assertNotIn("test-secret-value-do-not-leak", json.dumps(gated))

    def test_timeout_unknown_and_restart_query_only(self) -> None:
        with temp_env({"ARK_API_KEY": None, "WAS_ALLOW_PAID_GENERATION": None}):
            with self.client() as client:
                group = self.create_group(client, "超时测试", model_id="rodin", prompt="stone tower")
                self.upload_ref(client, group["id"], png_bytes((90, 90, 90)), "tower.png", "主图")
                created, _ = self.make_batch(client, [group["id"]], key="idem-timeout-1")
                item_id = created.json()["items"][0]["id"]
                timeout_transport = generation.SimulatedTransport(submit_mode="timeout")
                result = generation.process_item(self.settings, item_id, timeout_transport)
                self.assertEqual(result["display_state"], "提交结果未知")
                self.assertEqual(result["submit_state"], "unknown")
                self.assertEqual(timeout_transport.submit_count, 1)
                # Recovery and repeated processing never resubmit.
                generation.recover_generation(self.settings)
                generation.process_item(self.settings, item_id, timeout_transport)
                generation.process_pending(self.settings, transport=timeout_transport)
                self.assertEqual(timeout_transport.submit_count, 1)
                self.assertEqual(generation._load_item_internal(self.settings, item_id)["submit_state"], "unknown")

                # A known remote id survives "restart": new transport only queries/downloads, never submits again.
                group2 = self.create_group(client, "恢复查询", model_id="rodin", prompt="stone tower 2")
                self.upload_ref(client, group2["id"], png_bytes((100, 100, 100)), "tower2.png", "主图")
                created2, _ = self.make_batch(client, [group2["id"]], key="idem-restart-2")
                item2 = created2.json()["items"][0]["id"]
                first_transport = generation.SimulatedTransport(status_sequence=["running"])
                first = generation.process_item(self.settings, item2, first_transport)
                self.assertEqual(first["submit_state"], "accepted")
                self.assertEqual(first["remote_state"], "running")
                self.assertEqual(first_transport.submit_count, 1)
                # New process/transport instance: remote_id already stored; only status/download occurs.
                second_transport = generation.SimulatedTransport(status_sequence=["completed"])
                second = generation.process_item(self.settings, item2, second_transport, force_poll=True)
                self.assertEqual(second["display_state"], "可进入检查")
                self.assertEqual(second_transport.submit_count, 0)
                self.assertEqual(second_transport.download_count, 1)

    def test_download_failure_resume_and_untextured_quality_reject(self) -> None:
        with temp_env({"ARK_API_KEY": None, "WAS_ALLOW_PAID_GENERATION": None}):
            with self.client() as client:
                group = self.create_group(client, "下载恢复", model_id="rodin", prompt="wooden barrel")
                self.upload_ref(client, group["id"], png_bytes((120, 70, 30)), "barrel.png", "主图")
                created, _ = self.make_batch(client, [group["id"]], key="idem-download-1")
                item_id = created.json()["items"][0]["id"]
                failing = generation.SimulatedTransport(download_mode="fail")
                failed = generation.process_item(self.settings, item_id, failing)
                self.assertEqual(failed["display_state"], "下载失败")
                self.assertEqual(failing.submit_count, 1)
                # Explicit redownload only resets download; no new submit.
                red = client.post(f"/api/generation/items/{item_id}/redownload", headers=AUTH)
                self.assertEqual(red.status_code, 200, red.text)
                ok = generation.SimulatedTransport(download_mode="ok")
                done = generation.process_item(self.settings, item_id, ok)
                self.assertEqual(done["display_state"], "可进入检查")
                self.assertEqual(ok.submit_count, 0)
                self.assertEqual(ok.download_count, 1)

                # Untextured fixture fails strict P4 quality and never becomes an asset.
                group2 = self.create_group(client, "无贴图质检", model_id="rodin", prompt="plain block")
                self.upload_ref(client, group2["id"], png_bytes((80, 80, 80)), "block.png", "主图")
                created2, _ = self.make_batch(client, [group2["id"]], key="idem-quality-2")
                item2 = created2.json()["items"][0]["id"]
                no_tex = generation.SimulatedTransport(download_mode="no_texture")
                rejected = generation.process_item(self.settings, item2, no_tex)
                self.assertEqual(rejected["display_state"], "质检未通过")
                self.assertEqual(rejected["quality_state"], "rejected")
                self.assertIsNone(rejected["asset_id"])
                self.assertEqual(len(generation.list_items(self.settings)), 2)
                rejected_file = self.workspace / "generation" / "candidates" / item2 / "rejected" / "candidate.glb"
                self.assertTrue(rejected_file.is_file())

    def test_ark_live_payload_and_transport_contract_without_network(self) -> None:
        """Offline contract checks for the exact Ark Hyper3D Gen2 request/query/download shape.

        All HTTP clients are fakes; this test never resolves or contacts a provider.
        """
        with temp_env({"ARK_API_KEY": "ark-fake-test-only", "WAS_ALLOW_PAID_GENERATION": "1"}):
            with self.client() as client:
                group = self.create_group(
                    client,
                    "Ark 图生协议",
                    model_id="ark_hyper3d",
                    prompt="Generate a 3D model from these reference images showing front and side views",
                )
                self.upload_ref(client, group["id"], png_bytes((220, 140, 40)), "front.png", "正面")
                internal = generation._group_internal(self.settings, group["id"])
                self.assertIsNotNone(internal)
                request = build_request(
                    self.settings,
                    model_id="ark_hyper3d",
                    group=internal,
                    refs=internal["references"],
                    mode="live",
                )
                self.assertEqual(request["provider"], "volcengine-ark")
                self.assertEqual(request["endpoint_id"], "ep-20261226002922-4wkgv")
                self.assertEqual(request["body"]["model"], "ep-20261226002922-4wkgv")
                self.assertEqual(set(request["body"]), {"model", "content"})
                self.assertEqual(request["body"]["content"][0]["type"], "text")
                image_part = request["body"]["content"][1]
                self.assertEqual(image_part["type"], "image_url")
                self.assertTrue(image_part["image_url"]["url"].startswith("data:image/png;base64,"))
                self.assertNotIn("ark-fake-test-only", json.dumps(request, ensure_ascii=False))

                # Pure text requests are rejected before any live dispatch.
                empty_internal = generation._group_internal(self.settings, self.create_group(
                    client, "无图阻断", model_id="ark_hyper3d", prompt="text only"
                )["id"])
                with self.assertRaises(generation.GenerationValidationError) as context:
                    build_request(self.settings, model_id="ark_hyper3d", group=empty_internal, refs=[], mode="live")
                self.assertEqual(context.exception.code, "image_required")

        api_base = "https://ark.cn-beijing.volces.com/api/v3/contents/generations/tasks"
        transport = generation.ArkHyper3DTransport(api_key="ark-fake-test-only", api_base=api_base, timeout=5.0)
        submit_calls: list[dict] = []

        class SubmitClient:
            def __init__(self, **kwargs):
                self.kwargs = kwargs
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def post(self, url, **kwargs):
                submit_calls.append({"url": url, **kwargs})
                return SimpleNamespace(status_code=200, json=lambda: {"id": "cgt-test-001"})

        with patch("httpx.Client", SubmitClient):
            submitted = transport.submit({"body": request["body"]})
        self.assertEqual(submitted.remote_id, "cgt-test-001")
        self.assertEqual(submit_calls[0]["url"], api_base)
        self.assertEqual(submit_calls[0]["headers"]["Authorization"], "Bearer ark-fake-test-only")
        self.assertEqual(submit_calls[0]["json"], request["body"])

        status_calls: list[dict] = []

        class StatusClient:
            def __init__(self, **kwargs):
                self.kwargs = kwargs
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def get(self, url, **kwargs):
                status_calls.append({"url": url, **kwargs})
                if len(status_calls) == 1:
                    return SimpleNamespace(status_code=200, json=lambda: {"status": "running"})
                return SimpleNamespace(status_code=200, json=lambda: {
                    "status": "succeeded",
                    "content": [
                        {"type": "preview", "url": "https://cdn.example/preview.png"},
                        {"type": "model", "file_url": "https://cdn.example/result/model.glb"},
                    ],
                })

        with patch("httpx.Client", StatusClient):
            running = transport.status("cgt-test-001", "https://evil.invalid/steal-token")
            completed = transport.status("cgt-test-001", "https://evil.invalid/steal-token")
        self.assertEqual(running["remote_state"], "running")
        self.assertEqual(completed["remote_state"], "completed")
        self.assertEqual(completed["result_locator_private"], "https://cdn.example/result/model.glb")
        self.assertTrue(all(call["url"] == f"{api_base}/cgt-test-001" for call in status_calls))
        self.assertTrue(all(call["headers"]["Authorization"] == "Bearer ark-fake-test-only" for call in status_calls))

        raw_glb = b"glTF" + b"model-bytes" * 32
        download_calls: list[dict] = []

        class DownloadResponse:
            status_code = 200
            headers = {"content-length": str(len(raw_glb))}
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def iter_bytes(self, size):
                yield raw_glb[:17]
                yield raw_glb[17:]

        class DownloadClient:
            def __init__(self, **kwargs):
                self.kwargs = kwargs
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def stream(self, method, url, **kwargs):
                download_calls.append({"method": method, "url": url, "kwargs": kwargs})
                return DownloadResponse()

        destination = self.root / "ark-download.glb"
        with patch("httpx.Client", DownloadClient), patch.object(generation, "_validate_remote_download_url", return_value=None):
            downloaded = transport.download("https://cdn.example/result/model.glb", destination, 1024 * 1024)
        self.assertEqual(downloaded["bytes"], len(raw_glb))
        self.assertEqual(downloaded["sha256"], generation.hashlib.sha256(raw_glb).hexdigest())
        self.assertEqual(destination.read_bytes(), raw_glb)
        self.assertNotIn("headers", download_calls[0]["kwargs"])
        self.assertFalse(destination.with_suffix(destination.suffix + ".part").exists())

        # SSRF guard: HTTP, embedded credentials, loopback and DNS-private results are rejected.
        with self.assertRaises(generation.DownloadError):
            generation._validate_remote_download_url("http://cdn.example/model.glb")
        with patch.object(generation.socket, "getaddrinfo", return_value=[(2, 1, 6, "", ("127.0.0.1", 443))]):
            with self.assertRaises(generation.DownloadError) as private:
                generation._validate_remote_download_url("https://cdn.example/model.glb")
            self.assertEqual(private.exception.code, "unsafe_result_url")
        with patch.object(generation.socket, "getaddrinfo", return_value=[(2, 1, 6, "", ("93.184.216.34", 443))]):
            self.assertIsNotNone(generation._validate_remote_download_url("https://cdn.example/model.glb"))

    def test_public_http_client_ignores_proxy_env_and_pins_validated_dns(self) -> None:
        import httpcore

        proxy_env = {
            "HTTP_PROXY": "http://127.0.0.1:9",
            "HTTPS_PROXY": "http://127.0.0.1:9",
            "ALL_PROXY": "socks5://127.0.0.1:9",
        }
        with patch.dict(os.environ, proxy_env, clear=False):
            client = generation._public_http_client(timeout=1.0, follow_redirects=False)
            try:
                self.assertEqual(client._mounts, {})
                pool = client._transport._pool
                self.assertEqual(type(pool._network_backend).__name__, "PublicOnlySyncBackend")
                # DNS rebinding to a loopback/private address is rejected at
                # socket-connect time, not just during the earlier pre-check.
                with patch.object(
                    generation.socket, "getaddrinfo",
                    return_value=[(2, 1, 6, "", ("127.0.0.1", 443))],
                ):
                    with self.assertRaises(httpcore.ConnectError):
                        pool._network_backend.connect_tcp("cdn.example", 443, timeout=1.0)
                # A validated public answer is pinned: the underlying socket
                # connects to the IP literal while TLS keeps the original host.
                calls: list[tuple[str, int]] = []

                def fake_connect(self, host, port, timeout=None, local_address=None, socket_options=None):
                    calls.append((host, port))
                    return "ok"

                with patch.object(
                    generation.socket, "getaddrinfo",
                    return_value=[(2, 1, 6, "", ("93.184.216.34", 443))],
                ):
                    with patch.object(httpcore.SyncBackend, "connect_tcp", new=fake_connect):
                        self.assertEqual(
                            pool._network_backend.connect_tcp("cdn.example", 443, timeout=1.0),
                            "ok",
                        )
                self.assertEqual(calls, [("93.184.216.34", 443)])
            finally:
                client.close()

    def test_reference_url_download_is_ssrf_safe_and_live_uses_https_source(self) -> None:
        image = png_bytes((40, 170, 210), (128, 128))
        with temp_env({"ARK_API_KEY": "ark-fake-test-only", "WAS_ALLOW_PAID_GENERATION": "1"}):
            with self.client() as client:
                group = self.create_group(client, "URL 参考图", model_id="ark_hyper3d", prompt="a test statue from reference")
                gid = group["id"]

                def fake_download(url: str, dest: Path, max_bytes: int, timeout: float = 30.0):
                    dest.write_bytes(image)
                    return {"path": str(dest), "bytes": len(image), "sha256": generation.hashlib.sha256(image).hexdigest()}

                with patch.object(generation, "_validate_remote_download_url", return_value=None), patch.object(
                    generation, "_download_public_https", side_effect=fake_download
                ):
                    added = client.post(
                        f"/api/generation/groups/{gid}/references/url",
                        headers=AUTH,
                        json={"url": "https://cdn.example/front.png", "view_label": "正面"},
                    )
                self.assertEqual(added.status_code, 200, added.text)
                public_ref = added.json()["references"][0]
                self.assertEqual(public_ref["source_kind"], "url")
                self.assertEqual(public_ref["source_host"], "cdn.example")
                self.assertNotIn("source_url", public_ref)
                internal = generation._group_internal(self.settings, gid)
                self.assertEqual(internal["references"][0]["source_url"], "https://cdn.example/front.png")
                local_path = Path(internal["references"][0]["abs_path"])
                self.assertEqual(local_path.read_bytes(), image)

                live_request = build_request(
                    self.settings, model_id="ark_hyper3d", group=internal, refs=internal["references"], mode="live"
                )
                self.assertEqual(live_request["live_upload_mode"], "https_url")
                self.assertEqual(
                    live_request["body"]["content"][1]["image_url"]["url"],
                    "https://cdn.example/front.png",
                )
                self.assertFalse(live_request["body"]["content"][1]["image_url"]["url"].startswith("data:"))

                # Unsafe non-HTTPS URL is rejected before any network access.
                rejected = client.post(
                    f"/api/generation/groups/{gid}/references/url",
                    headers=AUTH,
                    json={"url": "http://cdn.example/front.png"},
                )
                self.assertEqual(rejected.status_code, 400, rejected.text)
                self.assertEqual(rejected.json()["detail"]["code"], "unsafe_result_url")

                # A downloaded non-image is rejected and does not enter the reference list.
                with patch.object(generation, "_validate_remote_download_url", return_value=None), patch.object(
                    generation,
                    "_download_public_https",
                    side_effect=lambda url, dest, max_bytes, timeout=30.0: (dest.write_bytes(b"not-an-image"), {"path": str(dest), "bytes": 12, "sha256": "x"})[1],
                ):
                    invalid = client.post(
                        f"/api/generation/groups/{gid}/references/url",
                        headers=AUTH,
                        json={"url": "https://cdn.example/not-image.png"},
                    )
                self.assertEqual(invalid.status_code, 400, invalid.text)
                self.assertEqual(invalid.json()["detail"]["code"], "invalid_image")
                self.assertEqual(len(generation.get_group(self.settings, gid)["references"]), 1)


    def test_fal_queue_fake_transport_submit_status_download_cancel(self) -> None:
        with temp_env({"FAL_KEY": "fal-fake-secret-value", "WAS_ALLOW_PAID_GENERATION": "1"}):
            with self.client() as client:
                group = self.create_group(client, "fal 队列 Rodin", model_id="rodin", prompt="a wooden crate")
                self.upload_ref(client, group["id"], png_bytes((120, 80, 40)), "crate.png", "主图")
                internal = generation._group_internal(self.settings, group["id"])
                self.assertIsNotNone(internal)
                request = build_request(
                    self.settings, model_id="rodin", group=internal, refs=internal["references"], mode="live"
                )
                self.assertEqual(request["provider"], "fal")
                self.assertEqual(request["endpoint"], "fal-ai/hyper3d/rodin/v2")
                self.assertEqual(request["api_base"], "https://queue.fal.run")
                self.assertEqual(request["result_path"], "model_mesh.url")
                self.assertEqual(len(request["body"]["input_image_urls"]), 1)
                self.assertTrue(request["body"]["input_image_urls"][0].startswith("data:image/png;base64,"))
                self.assertNotIn("fal-fake-secret-value", json.dumps(request, ensure_ascii=False))

                state = FakeFalState(statuses=["IN_QUEUE", "IN_PROGRESS", "COMPLETED"])
                transport = self.make_fal_transport(state)
                submitted = transport.submit(request)
                self.assertEqual(submitted.remote_id, "req_fake_001")
                post_call = state.calls[0]
                self.assertEqual(post_call["method"], "POST")
                self.assertEqual(post_call["url"], "https://queue.fal.run/fal-ai/hyper3d/rodin/v2")
                self.assertEqual(post_call["headers"]["Authorization"], "Key fal-fake-secret-value")
                self.assertEqual(post_call["json"], request["body"])

                first = transport.status(submitted.remote_id, "https://evil.invalid/steal")
                second = transport.status(submitted.remote_id, "https://evil.invalid/steal")
                third = transport.status(submitted.remote_id, "https://evil.invalid/steal")
                self.assertEqual(first["remote_state"], "queued")
                self.assertEqual(second["remote_state"], "running")
                self.assertEqual(third["remote_state"], "completed")
                self.assertEqual(third["result_locator_private"], "https://cdn.example/model.glb")
                status_calls = [call for call in state.calls if call["method"] == "GET"]
                self.assertEqual(len(status_calls), 4)  # three status polls + one result fetch
                self.assertTrue(all(call["url"].startswith("https://queue.fal.run/") for call in status_calls))
                self.assertTrue(all("evil.invalid" not in call["url"] for call in status_calls))
                self.assertTrue(all(call["headers"]["Authorization"] == "Key fal-fake-secret-value" for call in status_calls))

                destination = self.root / "fal-result.glb"
                downloaded = transport.download(third["result_locator_private"], destination, 1024 * 1024)
                self.assertEqual(downloaded["sha256"], generation.hashlib.sha256(STATIC_FIXTURE.read_bytes()).hexdigest())
                self.assertEqual(state.downloads, ["https://cdn.example/model.glb"])
                self.assertFalse(any("cdn.example" in call["url"] for call in state.calls))
                cancelled = transport.cancel(submitted.remote_id, "https://evil.invalid/steal")
                self.assertEqual(cancelled, {"supported": True, "state": "cancelled"})
                cancel_call = state.calls[-1]
                self.assertEqual(cancel_call["method"], "PUT")
                self.assertEqual(cancel_call["url"], "https://queue.fal.run/fal-ai/hyper3d/rodin/v2/requests/req_fake_001/cancel")
                self.assertEqual(cancel_call["headers"]["Authorization"], "Key fal-fake-secret-value")

                # TRELLIS is a single-image scalar field and reads model_glb.url.
                trellis = self.create_group(client, "fal 队列 TRELLIS", model_id="trellis", prompt="")
                self.upload_ref(client, trellis["id"], png_bytes((20, 140, 220)), "one.png", "主图")
                trellis_internal = generation._group_internal(self.settings, trellis["id"])
                trellis_request = build_request(
                    self.settings, model_id="trellis", group=trellis_internal, refs=trellis_internal["references"], mode="live"
                )
                self.assertEqual(trellis_request["endpoint"], "fal-ai/trellis-2")
                self.assertIsInstance(trellis_request["body"]["image_url"], str)
                self.assertTrue(trellis_request["body"]["image_url"].startswith("data:image/png;base64,"))
                trellis_state = FakeFalState(
                    statuses=["COMPLETED"],
                    result_payload={"model_glb": {"url": "https://cdn.example/trellis.glb"}},
                )
                trellis_transport = self.make_fal_transport(
                    trellis_state, endpoint="fal-ai/trellis-2", result_path="model_glb.url"
                )
                trellis_submit = trellis_transport.submit(trellis_request)
                trellis_status = trellis_transport.status(trellis_submit.remote_id, None)
                self.assertEqual(trellis_status["remote_state"], "completed")
                self.assertEqual(trellis_status["result_locator_private"], "https://cdn.example/trellis.glb")

                reject_state = FakeFalState(submit_status=400)
                with self.assertRaises(generation.SubmitOutcomeError) as rejected:
                    self.make_fal_transport(reject_state).submit(request)
                self.assertEqual(rejected.exception.kind, "rejected")
                error_state = FakeFalState(submit_status=503)
                with self.assertRaises(generation.SubmitOutcomeError) as unknown:
                    self.make_fal_transport(error_state).submit(request)
                self.assertEqual(unknown.exception.kind, "unknown")

    def test_confirmation_snapshot_nonce_one_time_and_live_bool_gate(self) -> None:
        with temp_env({"FAL_KEY": "fal-fake-secret-value", "WAS_ALLOW_PAID_GENERATION": "1"}):
            with self.client() as client:
                group = self.create_group(client, "确认快照测试", model_id="rodin", prompt="stone tower")
                gid = group["id"]
                self.upload_ref(client, gid, png_bytes((90, 110, 130)), "tower.png", "主图")
                preview = generation.preview_generation(self.settings, group_ids=[gid], mode="live")
                self.assertTrue(preview["confirmation_ready"], preview)
                self.assertNotIn("fal-fake-secret-value", json.dumps(preview, ensure_ascii=False))
                aggregate = preview["confirmation_snapshot"]
                snapshot = aggregate["snapshots"][0]
                for field in (
                    "provider", "api_base", "endpoint_id", "endpoint_url", "model", "model_id",
                    "request_model", "request_body_sha256", "references", "mode", "paid",
                    "cost", "cost_mode", "contract_sha256", "provider_contract_sha256", "gate",
                ):
                    self.assertIn(field, snapshot)
                self.assertEqual(snapshot["provider"], "fal")
                self.assertEqual(snapshot["api_base"], "https://queue.fal.run")
                self.assertEqual(snapshot["endpoint_id"], "fal-ai/hyper3d/rodin/v2")
                self.assertEqual(snapshot["endpoint_url"], "https://queue.fal.run/fal-ai/hyper3d/rodin/v2")
                self.assertEqual(snapshot["model"], "rodin")
                self.assertEqual(len(snapshot["request_body_sha256"]), 64)
                self.assertEqual(snapshot["references"][0]["sha256"], generation._group_internal(self.settings, gid)["references"][0]["sha256"])
                self.assertEqual(snapshot["cost"]["billing_mode"], "per_call")
                self.assertEqual(snapshot["cost"]["estimated_amount"], 0.40)
                self.assertEqual(snapshot["cost_mode"], "per_call")
                self.assertTrue(snapshot["gate"]["available"])
                self.assertTrue(snapshot["gate"]["credentials_present"]["FAL_KEY"])
                self.assertEqual(snapshot["gate"]["gate_env"], "WAS_ALLOW_PAID_GENERATION")
                self.assertNotIn("source_url", snapshot["references"][0])
                self.assertIn("source_url_sha256", snapshot["references"][0])

                commit_key = "idem-confirm-0001"
                confirmation = generation.create_confirmation(
                    self.settings,
                    group_ids=[gid],
                    mode="live",
                    idempotency_key=commit_key,
                    manifest_hash=preview["preview_hash"],
                    live_confirmed=True,
                )
                nonce = confirmation["confirmation_nonce"]
                fingerprint = confirmation["confirmation_fingerprint"]
                self.assertEqual(fingerprint, aggregate["request_fingerprint"])
                self.assertGreaterEqual(len(nonce), 32)
                self.assertEqual(confirmation["expires_in_seconds"], 300)
                self.assertTrue((generation.confirmation_dir(self.settings) / f"{nonce}.json").is_file())

                # The legacy boolean alone is not an authorization token.
                with self.assertRaises(generation.GenerationError) as live_bool:
                    generation.create_batch(
                        self.settings,
                        idempotency_key="idem-no-nonce-0001",
                        manifest_hash=preview["preview_hash"],
                        mode="live",
                        group_ids=[gid],
                        live_confirmed=True,
                    )
                self.assertEqual(live_bool.exception.code, "live_confirmation_required")

                # Wrong fingerprint, mismatched binding and missing acknowledgement never create a batch.
                with self.assertRaises(generation.GenerationError) as mismatch:
                    generation.create_batch(
                        self.settings,
                        idempotency_key=commit_key,
                        manifest_hash=preview["preview_hash"],
                        mode="live",
                        group_ids=[gid],
                        confirmation_nonce=nonce,
                        confirmation_fingerprint="0" * 64,
                    )
                self.assertEqual(mismatch.exception.code, "confirmation_mismatch")
                with self.assertRaises(generation.GenerationError) as binding:
                    generation.create_batch(
                        self.settings,
                        idempotency_key="idem-wrong-binding-0002",
                        manifest_hash=preview["preview_hash"],
                        mode="live",
                        group_ids=[gid],
                        confirmation_nonce=nonce,
                        confirmation_fingerprint=fingerprint,
                    )
                self.assertEqual(binding.exception.code, "confirmation_binding_mismatch")
                with self.assertRaises(generation.GenerationError) as no_ack:
                    generation.create_confirmation(
                        self.settings,
                        group_ids=[gid],
                        mode="live",
                        idempotency_key="idem-no-ack-0003",
                        manifest_hash=preview["preview_hash"],
                        live_confirmed=False,
                    )
                self.assertEqual(no_ack.exception.code, "live_confirmation_required")
                with self.assertRaises(generation.GenerationError) as bad_ttl:
                    generation.create_confirmation(
                        self.settings,
                        group_ids=[gid],
                        mode="live",
                        idempotency_key="idem-bad-ttl-0004",
                        manifest_hash=preview["preview_hash"],
                        live_confirmed=True,
                        ttl_seconds=0,
                    )
                self.assertEqual(bad_ttl.exception.code, "confirmation_ttl_invalid")
                self.assertEqual(len(generation.list_batches(self.settings)), 0)

                with temp_env({"WAS_ALLOW_PAID_GENERATION": None}):
                    with self.assertRaises(generation.GenerationError) as closed_gate:
                        generation.create_batch(
                            self.settings,
                            idempotency_key=commit_key,
                            manifest_hash=preview["preview_hash"],
                            mode="live",
                            group_ids=[gid],
                            confirmation_nonce=nonce,
                            confirmation_fingerprint=fingerprint,
                        )
                self.assertEqual(closed_gate.exception.code, "live_gate_closed")

                batch = generation.create_batch(
                    self.settings,
                    idempotency_key=commit_key,
                    manifest_hash=preview["preview_hash"],
                    mode="live",
                    group_ids=[gid],
                    confirmation_nonce=nonce,
                    confirmation_fingerprint=fingerprint,
                )
                self.assertEqual(batch["mode"], "live")
                item = generation._load_item_internal(self.settings, batch["items"][0]["id"])
                self.assertIn("confirmation_snapshot", item["request_snapshot"])
                self.assertEqual(item["request_snapshot"]["confirmation_snapshot"]["endpoint_id"], "fal-ai/hyper3d/rodin/v2")
                self.assertNotIn(nonce, json.dumps(batch, ensure_ascii=False))

                # The nonce is one-time even when all request fields match.
                with self.assertRaises(generation.GenerationError) as used:
                    generation.create_batch(
                        self.settings,
                        idempotency_key="idem-reuse-0005",
                        manifest_hash=preview["preview_hash"],
                        mode="live",
                        group_ids=[gid],
                        confirmation_nonce=nonce,
                        confirmation_fingerprint=fingerprint,
                    )
                self.assertEqual(used.exception.code, "confirmation_used")
                self.assertEqual(len(generation.list_batches(self.settings)), 1)

    def test_confirmation_endpoint_reference_drift_and_expiry(self) -> None:
        with temp_env({"FAL_KEY": "fal-fake-secret-value", "WAS_ALLOW_PAID_GENERATION": "1"}):
            settings, config_path = self.copied_repo_settings("drift")
            original_text = config_path.read_text(encoding="utf-8")
            group = generation.create_group(settings, name="漂移测试", model_id="rodin", prompt="a crate")
            generation.add_reference(settings, group["id"], filename="drift.png", raw=png_bytes((88, 77, 66)))
            preview, confirmation = self.preview_and_confirm_live(settings, [group["id"]], "idem-drift-0001")

            # Provider api_base drift is rejected before nonce consumption.
            data = json.loads(original_text)
            data["providers"]["rodin"]["api_base"] = "https://other-queue.fal.run"
            config_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            with self.assertRaises(generation.GenerationError) as base_drift:
                generation.create_batch(
                    settings, idempotency_key="idem-drift-0001", manifest_hash=preview["preview_hash"],
                    mode="live", group_ids=[group["id"]],
                    confirmation_nonce=confirmation["confirmation_nonce"],
                    confirmation_fingerprint=confirmation["confirmation_fingerprint"],
                )
            self.assertEqual(base_drift.exception.code, "confirmation_drift")
            self.assertTrue(any(str(field).endswith("api_base") for field in base_drift.exception.details["changed_fields"]))

            # Provider endpoint/model drift is rejected too.
            data = json.loads(original_text)
            data["providers"]["rodin"]["endpoint"] = "fal-ai/hyper3d/rodin/v3"
            config_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            with self.assertRaises(generation.GenerationError) as endpoint_drift:
                generation.create_batch(
                    settings, idempotency_key="idem-drift-0001", manifest_hash=preview["preview_hash"],
                    mode="live", group_ids=[group["id"]],
                    confirmation_nonce=confirmation["confirmation_nonce"],
                    confirmation_fingerprint=confirmation["confirmation_fingerprint"],
                )
            self.assertEqual(endpoint_drift.exception.code, "confirmation_drift")
            self.assertTrue(any(str(field).endswith("endpoint_id") for field in endpoint_drift.exception.details["changed_fields"]))

            # Fixed request-body option drift invalidates the full request-body hash.
            config_path.write_text(original_text, encoding="utf-8")
            data = json.loads(original_text)
            data["providers"]["rodin"]["fixed"]["material"] = "CLAY"
            config_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            with self.assertRaises(generation.GenerationError) as body_drift:
                generation.create_batch(
                    settings, idempotency_key="idem-drift-0001", manifest_hash=preview["preview_hash"],
                    mode="live", group_ids=[group["id"]],
                    confirmation_nonce=confirmation["confirmation_nonce"],
                    confirmation_fingerprint=confirmation["confirmation_fingerprint"],
                )
            self.assertEqual(body_drift.exception.code, "confirmation_drift")
            self.assertTrue(any(str(field).endswith("request_body_sha256") for field in body_drift.exception.details["changed_fields"]))

            # Reference content drift is rejected without creating a batch.
            config_path.write_text(original_text, encoding="utf-8")
            ref_path = Path(generation._group_internal(settings, group["id"])["references"][0]["abs_path"])
            ref_path.write_bytes(ref_path.read_bytes() + b"tampered")
            with self.assertRaises(generation.GenerationError) as ref_drift:
                generation.create_batch(
                    settings, idempotency_key="idem-drift-0001", manifest_hash=preview["preview_hash"],
                    mode="live", group_ids=[group["id"]],
                    confirmation_nonce=confirmation["confirmation_nonce"],
                    confirmation_fingerprint=confirmation["confirmation_fingerprint"],
                )
            self.assertEqual(ref_drift.exception.code, "confirmation_drift")
            self.assertEqual(len(generation.list_batches(settings)), 0)

            # Expired confirmations are rejected; no live request is ever made.
            with self.client() as client:
                group2 = self.create_group(client, "过期测试", model_id="rodin", prompt="expired crate")
                self.upload_ref(client, group2["id"], png_bytes((50, 60, 70)), "expired.png", "主图")
                preview2 = generation.preview_generation(self.settings, group_ids=[group2["id"]], mode="live")
                t0 = datetime(2027, 1, 1, tzinfo=timezone.utc)
                with patch.object(generation, "_utc_now", return_value=t0):
                    confirmation2 = generation.create_confirmation(
                        self.settings,
                        group_ids=[group2["id"]],
                        mode="live",
                        idempotency_key="idem-expired-0001",
                        manifest_hash=preview2["preview_hash"],
                        live_confirmed=True,
                        ttl_seconds=15,
                    )
                with patch.object(generation, "_utc_now", return_value=t0 + timedelta(seconds=16)):
                    with self.assertRaises(generation.GenerationError) as expired:
                        generation.create_batch(
                            self.settings,
                            idempotency_key="idem-expired-0001",
                            manifest_hash=preview2["preview_hash"],
                            mode="live",
                            group_ids=[group2["id"]],
                            confirmation_nonce=confirmation2["confirmation_nonce"],
                            confirmation_fingerprint=confirmation2["confirmation_fingerprint"],
                        )
                self.assertEqual(expired.exception.code, "confirmation_expired")

    def test_disabled_transport_marks_not_submitted_without_unknown(self) -> None:
        with temp_env({"FAL_KEY": "fal-fake-secret-value", "WAS_ALLOW_PAID_GENERATION": "1"}):
            settings, config_path = self.copied_repo_settings("disabled-transport")
            group = generation.create_group(settings, name="传输关闭", model_id="rodin", prompt="a crate")
            generation.add_reference(settings, group["id"], filename="disabled.png", raw=png_bytes((11, 22, 33)))
            batch, _, _ = self.make_live_batch(settings, [group["id"]], "idem-transport-off-0001")
            item_id = batch["items"][0]["id"]
            data = json.loads(config_path.read_text(encoding="utf-8"))
            data["providers"]["rodin"]["transport_enabled"] = False
            config_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            result = generation.process_item(settings, item_id)
            self.assertEqual(result["submit_state"], "not_submitted")
            self.assertEqual(result["display_state"], "未提交（可重试）")
            self.assertEqual(result["error_code"], "transport_disabled")
            self.assertEqual(generation._load_item_internal(settings, item_id)["dispatch_attempt"], 0)
            self.assertEqual(generation._remote_ref(settings, item_id), {})

    def test_not_submitted_retry_backoff_cancel_and_accepted_gate_stop(self) -> None:
        with temp_env({"FAL_KEY": "fal-fake-secret-value", "WAS_ALLOW_PAID_GENERATION": "1"}):
            with self.client() as client:
                group1 = self.create_group(client, "缺 Key 取消", model_id="rodin", prompt="a crate")
                self.upload_ref(client, group1["id"], png_bytes((10, 20, 30)), "one.png", "主图")
                batch1, _, _ = self.make_live_batch(self.settings, [group1["id"]], "idem-missing-key-0001")
                item1 = batch1["items"][0]["id"]

                with temp_env({"FAL_KEY": None}):
                    missing = generation.process_item(self.settings, item1)
                self.assertEqual(missing["submit_state"], "not_submitted")
                self.assertEqual(missing["display_state"], "未提交（可重试）")
                self.assertEqual(missing["error_code"], "credential_missing")
                self.assertEqual(generation._load_item_internal(self.settings, item1)["dispatch_attempt"], 0)
                self.assertEqual(generation._remote_ref(self.settings, item1), {})
                cancelled_before_send = generation.cancel_item(self.settings, item1)
                self.assertEqual(cancelled_before_send["submit_state"], "cancelled")
                self.assertEqual(cancelled_before_send["remote_state"], "cancelled")

                group2 = self.create_group(client, "缺 Key 重试", model_id="rodin", prompt="a tower")
                self.upload_ref(client, group2["id"], png_bytes((40, 50, 60)), "two.png", "主图")
                batch2, _, _ = self.make_live_batch(self.settings, [group2["id"]], "idem-retry-key-0002")
                item2 = batch2["items"][0]["id"]
                with temp_env({"FAL_KEY": None}):
                    failed = generation.process_item(self.settings, item2)
                self.assertEqual(failed["submit_state"], "not_submitted")
                retried = generation.retry_item(self.settings, item2)
                self.assertEqual(retried["submit_state"], "intent_recorded")
                self.assertEqual(generation._load_item_internal(self.settings, item2)["dispatch_attempt"], 0)

                state = FakeFalState(statuses=["IN_QUEUE"])
                transport = self.make_fal_transport(state)
                accepted = generation.process_item(self.settings, item2, transport, now_epoch=1000.0)
                self.assertEqual(accepted["submit_state"], "accepted")
                self.assertEqual(accepted["remote_state"], "queued")
                self.assertEqual(len(state.calls), 2)  # POST + first status GET
                poll_state = generation._load_poll_state(self.settings, item2)
                self.assertAlmostEqual(poll_state["next_poll_epoch"], 1001.0, delta=0.01)
                self.assertEqual([generation._poll_delay(i) for i in (1, 2, 4, 7)], [1.0, 2.0, 8.0, 30.0])

                # Runners skip before next_poll_epoch and poll only when due.
                early_state = FakeFalState(statuses=["IN_QUEUE"])
                early_transport = self.make_fal_transport(early_state)
                generation.process_pending(self.settings, transport=early_transport, now_epoch=1000.4)
                self.assertEqual(early_state.calls, [])
                due_state = FakeFalState(statuses=["IN_QUEUE"])
                due_transport = self.make_fal_transport(due_state)
                generation.process_pending(self.settings, transport=due_transport, now_epoch=1001.1)
                self.assertEqual(len(due_state.calls), 1)
                self.assertEqual(due_state.calls[0]["method"], "GET")
                self.assertTrue(due_state.calls[0]["url"].endswith("/requests/req_fake_001/status"))
                self.assertAlmostEqual(generation._load_poll_state(self.settings, item2)["next_poll_epoch"], 1003.1, delta=0.01)

                # Accepted task keeps its remote ID but stops polling when the live gate or stop switch closes.
                with temp_env({"WAS_ALLOW_PAID_GENERATION": None}):
                    gated_state = FakeFalState(statuses=["COMPLETED"])
                    gated = generation.process_item(
                        self.settings, item2, self.make_fal_transport(gated_state), force_poll=True, now_epoch=1002.0
                    )
                self.assertEqual(gated_state.calls, [])
                self.assertEqual(gated["submit_state"], "accepted")
                self.assertEqual(gated["display_state"], "轮询已暂停")
                self.assertEqual(gated["error_code"], "live_gate_closed")
                self.assertEqual(generation._remote_ref(self.settings, item2)["remote_id"], "req_fake_001")

                with temp_env({"WAS_PAID_GENERATION_STOP": "1"}):
                    stopped_state = FakeFalState(statuses=["COMPLETED"])
                    stopped = generation.process_item(
                        self.settings, item2, self.make_fal_transport(stopped_state), force_poll=True, now_epoch=1003.0
                    )
                self.assertEqual(stopped_state.calls, [])
                self.assertEqual(stopped["error_code"], "stop_switch")
                self.assertEqual(generation._remote_ref(self.settings, item2)["remote_id"], "req_fake_001")

                # Reopening the gate resumes querying without resubmitting.
                complete_state = FakeFalState(statuses=["COMPLETED"])
                completed = generation.process_item(
                    self.settings, item2, self.make_fal_transport(complete_state), force_poll=True, now_epoch=1010.0
                )
                self.assertEqual(completed["submit_state"], "accepted")
                self.assertEqual(completed["remote_state"], "completed")
                self.assertEqual(completed["quality_state"], "passed")
                self.assertEqual(completed["display_state"], "可进入检查")
                self.assertFalse(any(call["method"] == "POST" for call in complete_state.calls))
                self.assertEqual(complete_state.downloads, ["https://cdn.example/model.glb"])
                self.assertNotIn("fal-fake-secret-value", json.dumps(generation.get_batch(self.settings, batch2["id"]), ensure_ascii=False))
                self.assertNotIn("fal-fake-secret-value", json.dumps(generation.list_batch_events(self.settings, batch2["id"]), ensure_ascii=False))
                internal_item = generation._load_item_internal(self.settings, item2)
                self.assertNotIn("fal-fake-secret-value", json.dumps(internal_item.get("request_snapshot"), ensure_ascii=False))

                # Accepted live polling is cancellable through the fal queue cancel endpoint.
                group3 = self.create_group(client, "运行中取消", model_id="rodin", prompt="a barrel")
                self.upload_ref(client, group3["id"], png_bytes((70, 80, 90)), "three.png", "主图")
                batch3, _, _ = self.make_live_batch(self.settings, [group3["id"]], "idem-cancel-live-0003")
                item3 = batch3["items"][0]["id"]
                running_state = FakeFalState(statuses=["IN_PROGRESS"])
                running = generation.process_item(
                    self.settings, item3, self.make_fal_transport(running_state), now_epoch=2000.0
                )
                self.assertEqual(running["remote_state"], "running")
                self.assertEqual(running["submit_state"], "accepted")
                generation.cancel_item(self.settings, item3)
                cancel_state = FakeFalState(statuses=["IN_PROGRESS"], cancel_status=200)
                cancel_transport = self.make_fal_transport(cancel_state)
                cancelled = generation.process_item(self.settings, item3, cancel_transport, now_epoch=2001.0)
                self.assertEqual(cancelled["remote_state"], "cancelled")
                self.assertEqual(cancelled["display_state"], "已取消")
                self.assertEqual(cancel_state.calls[-1]["method"], "PUT")
                self.assertTrue(cancel_state.calls[-1]["url"].endswith("/requests/req_fake_001/cancel"))
                self.assertFalse(any(call["method"] == "POST" for call in cancel_state.calls))


if __name__ == "__main__":
    unittest.main()
