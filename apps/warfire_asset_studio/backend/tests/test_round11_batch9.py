from __future__ import annotations

import dataclasses
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from warfire_asset_studio import api as api_module
from warfire_asset_studio.api import create_app
from warfire_asset_studio.config import load_settings
from warfire_asset_studio.glb_inspect import (
    GlbDocument,
    clear_inspection_cache,
    inspect_glb,
    inspection_cache_stats,
    sha256_file,
)
from warfire_asset_studio.importer import ImportRejected, import_glb_path

REPO = Path(__file__).resolve().parents[4]
APP_DIR = REPO / "apps" / "warfire_asset_studio"
BASELINE = REPO / "WarfireAssetStudio" / "baseline" / "cases"
BIG_BUILDING = REPO / "WarfireAssetStudio" / "测试GLB模型" / "古埃及" / "建筑" / "white_mesh (4).glb"
TEXTURED_CHARACTER = REPO / "WarfireAssetStudio" / "测试GLB模型" / "古埃及" / "士兵" / "textured_mesh.glb"

BIG_SHA = "c2e9cdadf431268bf05ea74a889f344665bbb776d936c4c411b8470785d065b6"
BIG_BYTES = 58_814_128
CHARACTER_SHA = "31ba67149709859a8470984d0936b4446fe70bc24fc94084f236903aeb58efe8"
CHARACTER_BYTES = 4_274_744
TOKEN = "was-round11-batch9-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


class Round11Batch9LargeFileTests(unittest.TestCase):
    def setUp(self) -> None:
        clear_inspection_cache()

    def test_real_large_building_and_character_use_compact_inspection_and_cache(self) -> None:
        self.assertTrue(BIG_BUILDING.is_file(), f"缺少真实大文件: {BIG_BUILDING}")
        self.assertTrue(TEXTURED_CHARACTER.is_file(), f"缺少真实贴图角色: {TEXTURED_CHARACTER}")
        before_big = sha256_file(BIG_BUILDING)
        before_character = sha256_file(TEXTURED_CHARACTER)
        self.assertEqual(before_big, BIG_SHA)
        self.assertEqual(before_character, CHARACTER_SHA)
        self.assertEqual(BIG_BUILDING.stat().st_size, BIG_BYTES)
        self.assertEqual(TEXTURED_CHARACTER.stat().st_size, CHARACTER_BYTES)
        stats_before = inspection_cache_stats()

        original_accessor = GlbDocument.accessor

        def guarded_accessor(parser: GlbDocument, index: int):
            # Million-vertex POSITION/NORMAL/INDICES accessors must stay on the
            # compact path and never materialise Python tuple lists.
            if parser.accessor_count(index) > 100_000:
                raise AssertionError(f"large accessor {index} fell back to list materialisation")
            return original_accessor(parser, index)

        with patch.object(GlbDocument, "accessor", guarded_accessor):
            report = inspect_glb(BIG_BUILDING)
        self.assertTrue(report["ok"], report.get("errors") or report.get("checks"))
        self.assertEqual(report["sha256"], BIG_SHA)
        self.assertEqual(report["bytes"], BIG_BYTES)
        self.assertEqual(report["summary"]["vertex_count"], 1_225_268)
        self.assertEqual(report["summary"]["triangle_count"], 2_450_558)
        self.assertEqual(report["summary"]["material_count"], 0)
        self.assertEqual(report["summary"]["texture_count"], 0)
        self.assertEqual(report["topology"], {
            "degenerate_triangles": 123,
            "invalid_indices": 0,
            "boundary_edges": 27,
            "non_manifold_edges": 0,
            "loose_vertices": 0,
            "triangles": 2_450_558,
        })
        self.assertEqual(report["normals"], {
            "normal_records": 1_225_268,
            "zero_normals": 0,
            "non_finite_normals": 0,
        })
        self.assertAlmostEqual(report["bounds"]["min"][0], -0.8918116092681885, places=6)
        self.assertAlmostEqual(report["bounds"]["max"][2], 0.9951857328414917, places=6)
        self.assertEqual(sha256_file(BIG_BUILDING), before_big)

        first_stats = inspection_cache_stats()
        self.assertEqual(first_stats["misses"], stats_before["misses"] + 1)
        self.assertEqual(first_stats["stores"], stats_before["stores"] + 1)
        second = inspect_glb(BIG_BUILDING)
        second_stats = inspection_cache_stats()
        self.assertEqual(second_stats["hits"], stats_before["hits"] + 1)
        self.assertEqual(second_stats["misses"], first_stats["misses"])
        self.assertEqual(second, report)

        character = inspect_glb(TEXTURED_CHARACTER)
        self.assertTrue(character["ok"], character.get("errors") or character.get("checks"))
        self.assertEqual(character["sha256"], CHARACTER_SHA)
        self.assertEqual(character["bytes"], CHARACTER_BYTES)
        self.assertEqual(character["summary"]["vertex_count"], 24_696)
        self.assertEqual(character["summary"]["triangle_count"], 40_000)
        self.assertEqual(character["summary"]["material_count"], 1)
        self.assertEqual(character["summary"]["texture_count"], 1)
        self.assertEqual(character["summary"]["image_count"], 1)
        self.assertEqual(sha256_file(TEXTURED_CHARACTER), before_character)

    def test_inspection_cache_is_sha_verified_and_not_stale_when_content_changes(self) -> None:
        source = BASELINE / "static.glb"
        with tempfile.TemporaryDirectory(prefix="was_b9_cache_") as temp_dir:
            target = Path(temp_dir) / "static.glb"
            shutil.copy2(source, target)
            stat = target.stat()
            first = inspect_glb(target)
            self.assertTrue(first["ok"])
            raw = bytearray(target.read_bytes())
            raw[-1] ^= 0x01
            target.write_bytes(raw)
            os.utime(target, ns=(stat.st_atime_ns, stat.st_mtime_ns))
            second = inspect_glb(target)
            self.assertNotEqual(second["sha256"], first["sha256"])
            self.assertEqual(second["bytes"], first["bytes"])
            stats = inspection_cache_stats()
            self.assertGreaterEqual(stats["misses"], 2)
            self.assertGreaterEqual(stats["stores"], 2)


class Round11Batch9StreamingImportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="was_r11_b9_")
        self.root = Path(self.temp.name)
        self.workspace = self.root / "workspace"
        self.settings = load_settings(
            repo_root=REPO,
            workspace_root=self.workspace,
            api_token=TOKEN,
            blender_path="/Applications/Blender.app/Contents/MacOS/Blender",
            godot_path="/Applications/Godot.app/Contents/MacOS/Godot",
        )

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_streamed_import_writes_temp_file_off_event_loop_and_cleans_up(self) -> None:
        payload = (BASELINE / "static.glb").read_bytes()
        seen: dict[str, object] = {}
        original = api_module.import_glb_path

        def wrapped(settings, temp_path, **kwargs):
            path = Path(temp_path)
            seen["temp_path"] = str(path)
            seen["size_at_call"] = path.stat().st_size if path.is_file() else -1
            return original(settings, temp_path, **kwargs)

        with patch.object(api_module, "import_glb_path", side_effect=wrapped):
            with TestClient(create_app(self.settings)) as client:
                response = client.post(
                    "/api/assets/import",
                    params={"filename": "static.glb", "name": "B9 Stream", "kind": "building"},
                    headers=AUTH,
                    content=payload,
                )
                self.assertEqual(response.status_code, 200, response.text)
                asset_id = response.json()["asset"]["id"]
                deduplicated = client.post(
                    "/api/assets/import",
                    params={"filename": "static.glb", "name": "B9 Stream", "kind": "building"},
                    headers=AUTH,
                    content=payload,
                )
                self.assertEqual(deduplicated.status_code, 200, deduplicated.text)
                self.assertTrue(deduplicated.json()["deduplicated"])
                detail = client.get(f"/api/assets/{asset_id}", headers=AUTH)
                self.assertEqual(detail.status_code, 200)
                self.assertIn("preconditions", detail.json())
        self.assertEqual(int(seen["size_at_call"]), len(payload))
        self.assertTrue(str(seen["temp_path"]).endswith(".glb"))
        temp_dir = self.workspace / "tmp"
        self.assertFalse(temp_dir.exists() and any(temp_dir.iterdir()), "streamed temp GLB was not cleaned up")

    def test_stream_limit_and_empty_temp_cleanup(self) -> None:
        payload = (BASELINE / "static.glb").read_bytes()
        tiny = dataclasses.replace(self.settings, max_upload_bytes=32)
        with TestClient(create_app(tiny)) as client:
            response = client.post(
                "/api/assets/import",
                params={"filename": "static.glb", "kind": "building"},
                headers=AUTH,
                content=payload,
            )
            self.assertEqual(response.status_code, 413, response.text)
        temp_dir = self.workspace / "tmp"
        self.assertFalse(temp_dir.exists() and any(temp_dir.iterdir()))

        empty_path = temp_dir / "empty.glb"
        temp_dir.mkdir(parents=True, exist_ok=True)
        empty_path.write_bytes(b"")
        with self.assertRaises(ImportRejected):
            import_glb_path(self.settings, empty_path, filename="empty.glb", kind="building")
        self.assertFalse(empty_path.exists())

    def test_frontend_batch9_lifecycle_wiring_is_present(self) -> None:
        viewer = (APP_DIR / "frontend" / "src" / "components" / "GlbViewer.vue").read_text(encoding="utf-8")
        cache = (APP_DIR / "frontend" / "src" / "modelViewCache.ts").read_text(encoding="utf-8")
        library = (APP_DIR / "frontend" / "src" / "views" / "LibraryView.vue").read_text(encoding="utf-8")
        api_ts = (APP_DIR / "frontend" / "src" / "api.ts").read_text(encoding="utf-8")
        lifecycle = (APP_DIR / "frontend" / "src" / "lifecycle.ts").read_text(encoding="utf-8")
        store_ts = (APP_DIR / "frontend" / "src" / "store.ts").read_text(encoding="utf-8")
        for token in (
            "cacheWhenInactive",
            "restoreCameraState",
            "scheduleRender",
            "visibilitychange",
            "registerModelView",
            "markRenderFrame",
            "disposeScene(preserveBlobLease",
        ):
            self.assertIn(token, viewer, f"GlbViewer 缺少生命周期接线: {token}")
        for token in ("maxResidentViews", "maxResidentBytes", "suspend", "evictions"):
            self.assertIn(token, cache, f"modelViewCache 缺少容量策略字段: {token}")
        self.assertIn("COMPACT_PREVIEW_TRIANGLE_LIMIT", library)
        self.assertIn(":cache-when-inactive=\"false\"", library)
        self.assertIn("body: file", api_ts)
        self.assertNotIn("body: await file.arrayBuffer()", api_ts)
        self.assertIn("renderedFrames", lifecycle)
        self.assertIn("websocketOpened", lifecycle)
        self.assertIn("markWebSocketOpened", store_ts)


if __name__ == "__main__":
    unittest.main()
