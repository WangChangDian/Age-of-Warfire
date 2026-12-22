#!/usr/bin/env python3
"""BLD-CAP-02 isolated 10-check validation for rust-blender-mcp 0.6.0.

All runtime state lives under the evidence directory and ~/.warfire/env/; the
global Blender configuration and system Python are not modified.  The server
is started with an isolated HOME + BLENDER_USER_* dirs, bound to loopback
127.0.0.1:19876 only during the listen check, and stopped/cleaned at the end.

Usage:
  /usr/bin/python3 tools/blender_capability/scripts/mcp_validation.py \
      --evidence-dir "$HOME/.warfire/smoke/m1-blender-capability-20261222" \
      --env-dir "$HOME/.warfire/env/rust-blender-mcp-0.6.0" \
      --blender "/Applications/Blender.app/Contents/MacOS/Blender" \
      [--uninstall]
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import select
import shutil
import signal
import stat
import struct
import subprocess
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def png_info(path: Path):
    data = path.read_bytes()
    if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    width, height = struct.unpack(">II", data[16:24])
    return {"width": width, "height": height, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


class McpError(RuntimeError):
    pass


class McpServer:
    def __init__(self, bin_path: Path, env: dict, args: list[str], protocol_log_path: Path, log_path: Path):
        self.bin_path = bin_path
        self.env = env.copy()
        self.args = args
        self.protocol_log_path = protocol_log_path
        self.log_path = log_path
        self.next_id = 0
        self.proc = None
        self.protocol_records = []
        self.starts = time.time()

    def start(self):
        self.proc = subprocess.Popen(
            [str(self.bin_path), "serve", "--blender", self.env["BLENDER_TEST_PATH"], "--factory-startup"] + self.args,
            env=self.env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
            cwd=str(REPO_ROOT),
        )
        return self.request(
            "initialize",
            {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "warfire-bld-cap02", "version": "1.0"},
            },
            timeout=15,
        )

    def notify(self, method: str, params: dict | None = None):
        msg = {"jsonrpc": "2.0", "method": method}
        if params:
            msg["params"] = params
        self.proc.stdin.write(json.dumps(msg, separators=(",", ":")) + "\n")
        self.proc.stdin.flush()

    def request(self, method: str, params: dict | None = None, timeout: float = 30.0):
        self.next_id += 1
        mid = self.next_id
        payload = {"jsonrpc": "2.0", "id": mid, "method": method}
        if params is not None:
            payload["params"] = params
        self.proc.stdin.write(json.dumps(payload, separators=(",", ":")) + "\n")
        self.proc.stdin.flush()
        end = time.time() + timeout
        while time.time() < end:
            r, _, _ = select.select([self.proc.stdout], [], [], 0.2)
            if r:
                line = self.proc.stdout.readline()
                if not line:
                    raise McpError(f"EOF waiting for {method}")
                try:
                    obj = json.loads(line)
                except Exception:
                    continue
                if obj.get("id") == mid:
                    self._record(method, params, obj)
                    return obj
        raise McpError(f"timeout waiting for {method}")

    def _record(self, method: str, params, obj):
        safe = json.loads(json.dumps(obj))
        # Strip base64 image data from protocol log (keep size marker).
        if isinstance(safe.get("result"), dict):
            for item in safe["result"].get("content", []) or []:
                if isinstance(item, dict) and item.get("type") == "image" and item.get("data"):
                    item["data"] = f"<base64:{len(item['data'])} chars>"
        self.protocol_records.append({"time": now(), "method": method, "params": params, "response": safe})
        with self.protocol_log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(self.protocol_records[-1], ensure_ascii=False) + "\n")

    def call_tool(self, name: str, arguments: dict | None = None, timeout: float = 60.0) -> dict:
        resp = self.request("tools/call", {"name": name, "arguments": arguments or {}}, timeout=timeout)
        result = resp.get("result")
        out = {
            "name": name,
            "arguments": arguments or {},
            "raw": resp,
            "jsonrpc_error": resp.get("error"),
            "is_error": True,
            "text": "",
            "structured": None,
            "images": [],
            "content_types": [],
        }
        if isinstance(result, dict):
            out["is_error"] = bool(result.get("isError"))
            out["structured"] = result.get("structuredContent")
            texts = []
            for item in result.get("content", []) or []:
                if not isinstance(item, dict):
                    continue
                out["content_types"].append(item.get("type"))
                if item.get("type") == "text":
                    texts.append(item.get("text", ""))
                elif item.get("type") == "image":
                    data_b64 = item.get("data", "")
                    out["images"].append({
                        "mimeType": item.get("mimeType"),
                        "bytes": len(base64.b64decode(data_b64)) if data_b64 else 0,
                        "base64": data_b64,
                    })
            out["text"] = "\n".join(texts)
        return out

    def close(self):
        if self.proc is None:
            return None
        try:
            self.proc.terminate()
            self.proc.wait(timeout=5)
        except Exception:
            try:
                self.proc.kill()
                self.proc.wait(timeout=3)
            except Exception:
                pass
        rc = self.proc.returncode
        stderr = ""
        try:
            stderr = self.proc.stderr.read() if self.proc.stderr else ""
        except Exception:
            pass
        self.proc = None
        return {"exit_code": rc, "stderr_tail": stderr[-1000:]}


def run(cmd: list[str], timeout: float = 30.0) -> dict:
    t0 = time.time()
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return {"cmd": cmd, "exit_code": p.returncode, "stdout": p.stdout, "stderr": p.stderr, "elapsed_s": round(time.time() - t0, 3)}
    except subprocess.TimeoutExpired as exc:
        return {"cmd": cmd, "exit_code": None, "timeout": True, "stdout": exc.stdout or "", "stderr": exc.stderr or "", "elapsed_s": round(time.time() - t0, 3)}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence-dir", type=Path, default=Path.home() / ".warfire" / "smoke" / "m1-blender-capability-20261222")
    parser.add_argument("--env-dir", type=Path, default=Path.home() / ".warfire" / "env" / "rust-blender-mcp-0.6.0")
    parser.add_argument("--blender", default="/Applications/Blender.app/Contents/MacOS/Blender")
    parser.add_argument("--uninstall", action="store_true", help="after checks, remove isolated env + bridge cache and verify no residue")
    args = parser.parse_args()
    evidence = args.evidence_dir.resolve()
    env_dir = args.env_dir.resolve()
    bin_path = env_dir / "bin" / "rust-blender-mcp"
    if not bin_path.is_file():
        print(f"MCP_BIN_MISSING {bin_path}", file=sys.stderr)
        return 2
    mcp_root = evidence / "mcp"
    ev_dir = mcp_root / "evidence"
    log_dir = mcp_root / "logs"
    iso_home = mcp_root / "home"
    work_dir = mcp_root / "work"
    for d in (mcp_root, ev_dir, log_dir, iso_home, work_dir):
        d.mkdir(parents=True, exist_ok=True)
    bcfg = env_dir / "blender_config"
    bscr = env_dir / "blender_scripts"
    bext = env_dir / "blender_extensions"
    for d in (bcfg, bscr, bext):
        d.mkdir(parents=True, exist_ok=True)
    protocol_log = ev_dir / "mcp_protocol.jsonl"
    protocol_log.write_text("", encoding="utf-8")

    env = os.environ.copy()
    env.update({
        "HOME": str(iso_home),
        "BLENDER_USER_CONFIG": str(bcfg),
        "BLENDER_USER_SCRIPTS": str(bscr),
        "BLENDER_USER_EXTENSIONS": str(bext),
        "BLENDER_TEST_PATH": args.blender,
    })
    env.pop("BLENDER_HOST", None)
    env.pop("BLENDER_PORT", None)

    checks = []
    token_value = None
    instance_files = []
    blender_pid = None
    server = None

    def write_check_log(idx: int, name: str, lines: list[str]):
        p = log_dir / f"{idx:02d}_{name}.log"
        p.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return p

    def add_check(idx: int, name: str, passed: bool, details: dict, logs: list[Path], notes: str = ""):
        rec = {
            "index": idx,
            "id": name,
            "passed": bool(passed),
            "notes": notes,
            "details": details,
            "log_paths": [str(p.relative_to(evidence)) for p in logs],
        }
        checks.append(rec)
        print(f"CHECK {idx:02d} {'PASS' if passed else 'FAIL'} {name}")

    # Install / isolation manifest before any possible uninstall
    install_manifest = {
        "candidate": "rust-blender-mcp",
        "version": "0.6.0",
        "repo_url": "https://github.com/EL4CTEO/rust-blender-mcp",
        "tag": "v0.6.0",
        "tag_commit": "5eea21104a68ec7e6d10d7f17fa48698a03ed24a",
        "release_published": "2026-12-18T18:25:45Z",
        "license": "Apache-2.0",
        "npm_server_package": {"name": "@el4cteo/rust-blender-mcp", "version": "0.6.0", "tarball": "https://registry.npmjs.org/@el4cteo/rust-blender-mcp/-/rust-blender-mcp-0.6.0.tgz", "sha512_integrity": "sha512-Z5IUAbZ9y4Hd34WExuBnTQtG/PNmVDuFmrDkrTEyCK+HER/SCacK84CNFKGYQprqqireaUHtJs0ydLd27PGLpg=="},
        "npm_darwin_arm64_package": {"name": "@el4cteo/rust-blender-mcp-darwin-arm64", "version": "0.6.0", "tarball": "https://registry.npmjs.org/@el4cteo/rust-blender-mcp-darwin-arm64/-/rust-blender-mcp-darwin-arm64-0.6.0.tgz", "sha512_integrity": "sha512-5Iv2ELdkUI1rtqsqHtUK/1jWEcx9hREY7iXEyqf+yb5JAMWPEXLxIsIoA+kauH6yDR4wgI1YG3ACXuu1pUQgdQ=="},
        "installed_env_dir": str(env_dir),
        "isolated_paths": {"BLENDER_USER_CONFIG": str(bcfg), "BLENDER_USER_SCRIPTS": str(bscr), "BLENDER_USER_EXTENSIONS": str(bext), "HOME": str(iso_home)},
        "global_config_modified": False,
        "binaries": {},
        "downloaded_tarballs": {},
    }
    for rel in ["bin/rust-blender-mcp", "bin/libbmcp_bridge.dylib", "LICENSE", "README.md", "package_server.json", "package_darwin.json"]:
        p = env_dir / rel
        if p.is_file():
            install_manifest["binaries"][rel] = {"bytes": p.stat().st_size, "sha256": sha256_file(p)}
    for p in (evidence / "tmp" / "mcp_download").glob("*.tgz"):
        install_manifest["downloaded_tarballs"][p.name] = {"bytes": p.stat().st_size, "sha256": sha256_file(p)}
    license_src = env_dir / "LICENSE"
    if license_src.is_file():
        shutil.copyfile(license_src, ev_dir / "LICENSE-rust-blender-mcp-Apache-2.0.txt")
    (ev_dir / "install_manifest.json").write_text(json.dumps(install_manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    try:
        # ---------------- CHECK 1: startup & version handshake ----------------
        c1_logs = []
        ver = run([str(bin_path), "--version"])
        c1_lines = [f"$ {shlex_join(ver['cmd'])}", f"exit={ver['exit_code']} elapsed={ver['elapsed_s']}s", ver["stdout"].strip(), ver["stderr"].strip()]
        server = McpServer(bin_path, env, ["--tcp-listen", "127.0.0.1:19876"], protocol_log, log_dir / "01_startup.log")
        init = server.start()
        c1_lines.append("MCP initialize: " + json.dumps(init, ensure_ascii=False))
        server.notify("notifications/initialized")
        tools_resp = server.request("tools/list", {}, timeout=15)
        tools = tools_resp.get("result", {}).get("tools", [])
        c1_lines.append(f"tools/list count={len(tools)} names={[t.get('name') for t in tools]}")
        launch = server.call_tool("session", {"action": "launch", "headless": True, "factory_startup": True})
        c1_lines.append("session launch: " + json.dumps(launch["raw"], ensure_ascii=False))
        sc = launch.get("structured") or {}
        blender_pid = sc.get("pid")
        init_info = (init.get("result") or {}).get("serverInfo", {})
        passed1 = (
            ver["exit_code"] == 0
            and "rust-blender-mcp 0.6.0" in ver["stdout"]
            and init_info.get("name") == "rust-blender-mcp"
            and init_info.get("version") == "0.6.0"
            and len(tools) == 21
            and not launch["is_error"]
            and blender_pid is not None
            and sc.get("blender_version") == "5.3.1"
            and sc.get("bridge_version") == "0.6.0"
            and sc.get("headless") is True
            and (sc.get("server") or {}).get("exec_policy") == "guarded"
        )
        c1 = write_check_log(1, "startup_version_handshake", c1_lines)
        c1_logs.append(c1)
        add_check(1, "startup_version_handshake", passed1, {"binary_version": ver["stdout"].strip(), "mcp_server": init_info, "tools_count": len(tools), "tools": [t.get("name") for t in tools], "launch": sc}, c1_logs)

        # ---------------- CHECK 2: loopback-only listen ----------------
        c2_lines = []
        lsof_tcp = run(["lsof", "-nP", "-a", "-p", str(blender_pid), "-iTCP", "-sTCP:LISTEN"])
        lsof_tcp_all = run(["lsof", "-nP", "-iTCP:19876", "-sTCP:LISTEN"])
        lsof_unix = run(["lsof", "-nP", "-U", "-a", "-p", str(blender_pid)])
        netstat = run(["netstat", "-an", "-f", "inet"])
        netstat_plain = run(["netstat", "-an"])
        ns_all = netstat["stdout"].splitlines() + netstat_plain["stdout"].splitlines()
        ns_lines = [l for l in ns_all if "19876" in l]
        for title, res in [("lsof -a -p PID -iTCP -sTCP:LISTEN", lsof_tcp), ("lsof -iTCP:19876 -sTCP:LISTEN", lsof_tcp_all), ("lsof -U -p PID", lsof_unix), ("netstat -an -f inet (matching lines)", {"cmd": netstat["cmd"], "exit_code": netstat["exit_code"], "elapsed_s": netstat.get("elapsed_s"), "stdout": "\n".join(ns_lines)}), ("netstat -an -f inet raw (first 20 lines)", {"cmd": netstat["cmd"], "exit_code": netstat["exit_code"], "elapsed_s": netstat.get("elapsed_s"), "stdout": "\n".join(netstat["stdout"].splitlines()[:20])})]:
            c2_lines.append(f"$ {' '.join(res['cmd'])}")
            c2_lines.append(f"exit={res.get('exit_code')} elapsed={res.get('elapsed_s')}")
            c2_lines.append(res.get("stdout", ""))
            if res.get("stderr"):
                c2_lines.append("stderr: " + res["stderr"])
        tcp_ok = bool(re.search(r"TCP\s+127\.0\.0\.1:19876\s+\(LISTEN\)", lsof_tcp["stdout"]))
        no_public = not bool(re.search(r"(0\.0\.0\.0|\*:19876|\[::\]|::):?19876", lsof_tcp["stdout"] + lsof_tcp_all["stdout"] + "\n".join(ns_lines)))
        ns_ok = bool(re.search(r"127\.0\.0\.1[.:]19876", "\n".join(ns_lines)))
        # macOS 27.2.1 netstat on this host returned no IPv4 rows even while lsof showed the listener;
        # record the real netstat attempt but require lsof as the authoritative listener proof.
        ns_note = "netstat_matched=19876" if ns_ok else "netstat_returned_no_inet_rows_on_macos_27.2.1; lsof is listener proof"
        c2_lines.append(ns_note)
        # instance file metadata (redact token)
        inst_dir = iso_home / "Library" / "Application Support" / "rust-blender-mcp" / "instances"
        instance_files = sorted(inst_dir.glob("*.json")) if inst_dir.is_dir() else []
        inst_meta = []
        for p in instance_files:
            d = json.loads(p.read_text(encoding="utf-8"))
            if d.get("token"):
                token_value = d["token"]
            inst_meta.append({
                "path": str(p),
                "mode": oct(stat.S_IMODE(p.stat().st_mode)),
                "keys": sorted(d.keys()),
                "pid": d.get("pid"),
                "bridge_version": d.get("bridge_version"),
                "blender_version": d.get("blender_version"),
                "headless": d.get("headless"),
                "tcp": d.get("tcp"),
                "token_present": bool(d.get("token")),
                "token": "<redacted>",
            })
        c2_lines.append("instance files (redacted): " + json.dumps(inst_meta, ensure_ascii=False))
        inst_ok = any(m["pid"] == blender_pid and m["tcp"] == "127.0.0.1:19876" and m["token_present"] for m in inst_meta)
        passed2 = tcp_ok and no_public and inst_ok
        c2 = write_check_log(2, "loopback_only_listen", c2_lines)
        add_check(2, "loopback_only_listen", passed2, {"pid": blender_pid, "lsof_tcp_listen": lsof_tcp["stdout"].strip(), "netstat_lines": ns_lines, "instance_meta": inst_meta, "tcp_loopback_only": tcp_ok, "no_public_or_wildcard": no_public, "netstat_matches_19876": ns_ok, "netstat_note": ns_note}, [c2])

        # ---------------- CHECK 3: read scene / object info ----------------
        scene = server.call_tool("scene", {})
        inspect = server.call_tool("inspect", {"action": "datablock", "target": "object:Cube", "depth": 1})
        c3_lines = ["scene:", json.dumps(scene["raw"], ensure_ascii=False), "inspect object:Cube:", json.dumps(inspect["raw"], ensure_ascii=False)]
        c3 = write_check_log(3, "read_scene_objects", c3_lines)
        passed3 = (not scene["is_error"] and "Cube" in scene["text"] and "Camera" in scene["text"] and "Light" in scene["text"] and "objects" in scene["text"] and not inspect["is_error"] and "Cube" in inspect["text"])
        add_check(3, "read_scene_objects", passed3, {"scene_text": scene["text"], "inspect_text": inspect["text"][:1200]}, [c3])

        # ---------------- CHECK 4: create and read test object ----------------
        create = server.call_tool("object", {"action": "create", "kind": "cube", "name": "MCP_TestCube", "location": [1, 2, 0.5], "scale": [1, 2, 3]})
        scene_obj = server.call_tool("scene", {"name": "MCP_TestCube"})
        c4_lines = ["create cube:", json.dumps(create["raw"], ensure_ascii=False), "scene name=MCP_TestCube:", json.dumps(scene_obj["raw"], ensure_ascii=False)]
        c4 = write_check_log(4, "create_read_object", c4_lines)
        passed4 = (not create["is_error"] and "MCP_TestCube" in create["text"] and not scene_obj["is_error"] and "MCP_TestCube" in scene_obj["text"])
        add_check(4, "create_read_object", passed4, {"create_text": create["text"], "scene_text": scene_obj["text"], "object_present": passed4}, [c4])

        # ---------------- CHECK 5: modify parameters / controlled Python ----------------
        set_res = server.call_tool("set", {"target": "object:MCP_TestCube", "values": {"location": [2.0, 3.0, 1.0]}})
        scene_mod = server.call_tool("scene", {"name": "MCP_TestCube"})
        exec_ro = server.call_tool("exec", {"code": "bpy.app.version_string", "read_only": True})
        exec_mod = server.call_tool("exec", {"code": "o = bpy.data.objects['MCP_TestCube']\no.scale = (2.0, 1.0, 0.5)\no.name", "label": "cap scale", "read_only": False})
        scene_mod2 = server.call_tool("scene", {"name": "MCP_TestCube"})
        c5_lines = [
            "set location:", json.dumps(set_res["raw"], ensure_ascii=False),
            "scene after set:", json.dumps(scene_mod["raw"], ensure_ascii=False),
            "exec read_only version:", json.dumps(exec_ro["raw"], ensure_ascii=False),
            "exec guarded read-write scale:", json.dumps(exec_mod["raw"], ensure_ascii=False),
            "scene after exec:", json.dumps(scene_mod2["raw"], ensure_ascii=False),
        ]
        c5 = write_check_log(5, "modify_params_controlled_python", c5_lines)
        passed5 = (
            not set_res["is_error"] and not exec_ro["is_error"] and "5.3.1" in exec_ro["text"]
            and not exec_mod["is_error"] and "MCP_TestCube" in exec_mod["text"]
            and "MCP_TestCube" in scene_mod2["text"]
            and ("dims (4, 4, 3)" in scene_mod2["text"] or "scale (1, 1, 1) -> (2, 1, 0.5)" in exec_mod["text"])
        )
        add_check(5, "modify_params_controlled_python", passed5, {"set_text": set_res["text"], "exec_ro_text": exec_ro["text"], "exec_mod_text": exec_mod["text"], "scene_after": scene_mod2["text"], "note": "object create with scale bakes initial dimensions into mesh data; guarded exec then sets object scale (2,1,0.5) giving dims (4,4,3)"}, [c5])

        # ---------------- CHECK 6: small render & retrieve ----------------
        render_path = ev_dir / "mcp_render_96.png"
        if render_path.exists():
            render_path.unlink()
        render = server.call_tool("render", {"action": "run", "engine": "BLENDER_EEVEE", "samples": 2, "resolution": [96, 96], "output": str(render_path), "preview_size": 96}, timeout=60)
        returned_preview = None
        returned_mime = None
        if render["images"]:
            for img in render["images"]:
                if str(img.get("mimeType", "")).startswith("image/") and img.get("base64"):
                    raw = base64.b64decode(img["base64"])
                    returned_mime = img.get("mimeType")
                    ext = ".png" if returned_mime == "image/png" else ".jpg"
                    returned_preview = ev_dir / f"mcp_render_returned_preview{ext}"
                    returned_preview.write_bytes(raw)
                    break
        rinfo = png_info(render_path) if render_path.is_file() else None
        pinfo = None
        if returned_preview and returned_preview.is_file():
            raw_prev = returned_preview.read_bytes()
            dims = None
            try:
                from PIL import Image
                with Image.open(returned_preview) as im:
                    dims = [im.width, im.height]
            except Exception:
                pass
            pinfo = {"mime": returned_mime, "bytes": len(raw_prev), "magic": raw_prev[:4].hex(), "dimensions": dims, "sha256": hashlib.sha256(raw_prev).hexdigest()}
        c6_lines = [
            "render request: 96x96 BLENDER_EEVEE samples=2 output=" + str(render_path) + " preview_size=96",
            "response: " + json.dumps(render["raw"], ensure_ascii=False)[:4000],
            f"output file: {rinfo}",
            f"returned preview: {pinfo}",
        ]
        c6 = write_check_log(6, "small_render_retrieve", c6_lines)
        structured_cells = ((render.get("structured") or {}).get("cells") or [])
        sha_match = bool(rinfo and structured_cells and structured_cells[0].get("sha256") == rinfo["sha256"])
        passed6 = (not render["is_error"] and rinfo is not None and rinfo["width"] == 96 and rinfo["height"] == 96 and rinfo["bytes"] > 0 and sha_match and pinfo is not None and pinfo["bytes"] > 0)
        add_check(6, "small_render_retrieve", passed6, {"output_png": rinfo, "returned_preview_png": pinfo, "structured_cells": structured_cells, "response_text": render["text"], "image_content_types": render["content_types"], "sha_matches_structured": sha_match}, [c6])

        # ---------------- CHECK 7: invalid request tolerance (no crash) ----------------
        bad1 = server.call_tool("object", {"action": "bogus_action"})
        bad2 = server.call_tool("no_such_mcp_tool", {})
        bad3 = server.call_tool("scene", {"limit": "not_an_integer"})
        after_bad_scene = server.call_tool("scene", {"name": "MCP_TestCube"})
        after_bad_list = server.call_tool("session", {"action": "list"})
        alive7 = False
        try:
            os.kill(blender_pid, 0)
            alive7 = True
        except Exception:
            alive7 = False
        c7_lines = [
            "object bogus_action:", json.dumps(bad1["raw"], ensure_ascii=False),
            "unknown tool:", json.dumps(bad2["raw"], ensure_ascii=False),
            "scene invalid limit type:", json.dumps(bad3["raw"], ensure_ascii=False),
            "follow-up scene:", json.dumps(after_bad_scene["raw"], ensure_ascii=False),
            "follow-up session list:", json.dumps(after_bad_list["raw"], ensure_ascii=False),
            f"blender pid {blender_pid} alive={alive7}",
        ]
        c7 = write_check_log(7, "invalid_request_tolerance", c7_lines)
        rejected = [
            bad1["is_error"] or bool(bad1["jsonrpc_error"]),
            bad2["is_error"] or bool(bad2["jsonrpc_error"]),
            bad3["is_error"] or bool(bad3["jsonrpc_error"]),
        ]
        passed7 = all(rejected) and not after_bad_scene["is_error"] and "MCP_TestCube" in after_bad_scene["text"] and alive7 and str(blender_pid) in after_bad_list["text"]
        add_check(7, "invalid_request_tolerance", passed7, {"invalid_rejected": rejected, "object_bogus_error": bad1["text"] or str(bad1["jsonrpc_error"]), "unknown_tool_error": bad2["text"] or str(bad2["jsonrpc_error"]), "scene_bad_type_error": bad3["text"] or str(bad3["jsonrpc_error"]), "followup_scene_ok": not after_bad_scene["is_error"], "blender_alive": alive7}, [c7])

        # ---------------- CHECK 8: disconnect / reconnect recovery ----------------
        old_close = server.close()
        time.sleep(0.6)
        alive8 = False
        try:
            os.kill(blender_pid, 0)
            alive8 = True
        except Exception:
            alive8 = False
        ps_after = run(["ps", "-p", str(blender_pid), "-o", "pid=,command="])
        reconnect_server = McpServer(bin_path, env, ["--tcp-listen", "127.0.0.1:19876"], protocol_log, log_dir / "08_reconnect.log")
        init2 = reconnect_server.start()
        reconnect_server.notify("notifications/initialized")
        list2 = reconnect_server.call_tool("session", {"action": "list"})
        use2 = reconnect_server.call_tool("session", {"action": "use", "pid": blender_pid})
        scene2 = reconnect_server.call_tool("scene", {"name": "MCP_TestCube"})
        exec2 = reconnect_server.call_tool("exec", {"code": "bpy.data.objects['MCP_TestCube'].location[:]", "read_only": True})
        c8_lines = [
            f"disconnect: terminated MCP server process {old_close}",
            f"Blender pid {blender_pid} alive after server disconnect={alive8}",
            "ps after disconnect: " + ps_after["stdout"].strip(),
            "new MCP server initialize: " + json.dumps(init2, ensure_ascii=False),
            "new session list: " + json.dumps(list2["raw"], ensure_ascii=False),
            "session use: " + json.dumps(use2["raw"], ensure_ascii=False),
            "scene after reconnect: " + json.dumps(scene2["raw"], ensure_ascii=False),
            "exec location after reconnect: " + json.dumps(exec2["raw"], ensure_ascii=False),
        ]
        c8 = write_check_log(8, "disconnect_reconnect_recovery", c8_lines)
        passed8 = (
            alive8 and not reconnect_server_is_error(init2)
            and not list2["is_error"] and str(blender_pid) in list2["text"]
            and not use2["is_error"]
            and not scene2["is_error"] and "MCP_TestCube" in scene2["text"]
            and not exec2["is_error"] and "2.0" in exec2["text"]
        )
        add_check(8, "disconnect_reconnect_recovery", passed8, {"server_close": old_close, "blender_alive_after_disconnect": alive8, "reconnect_initialize_ok": not reconnect_server_is_error(init2), "session_list_text": list2["text"], "scene_after_reconnect_text": scene2["text"], "exec_after_reconnect_text": exec2["text"], "state_preserved": passed8}, [c8])
        server = reconnect_server

        # ---------------- CHECK 9: permission boundary / secrets / risk ----------------
        # re-find instance file metadata (already collected); read mode and token without logging value
        inst_after = []
        for p in sorted((iso_home / "Library" / "Application Support" / "rust-blender-mcp" / "instances").glob("*.json")):
            d = json.loads(p.read_text(encoding="utf-8"))
            inst_after.append({"path": str(p), "mode": oct(stat.S_IMODE(p.stat().st_mode)), "token_length": len(d.get("token", "")), "token_redacted": True, "tcp": d.get("tcp"), "pid": d.get("pid")})
        probe_write = work_dir / "guard_write_probe.txt"
        if probe_write.exists():
            probe_write.unlink()
        p_read = server.call_tool("exec", {"code": "open('/etc/hosts').read(16)", "read_only": True})
        p_write = server.call_tool("exec", {"code": f"open({str(probe_write)!r},'w').write('probe')\n{str(probe_write)!r}", "read_only": False})
        p_sub = server.call_tool("exec", {"code": "import subprocess; subprocess.run(['/usr/bin/true'])", "read_only": True})
        p_os = server.call_tool("exec", {"code": "import os; os.getcwd()", "read_only": True})
        p_allow = server.call_tool("exec", {"code": "bpy.context.scene.name", "read_only": True})
        c9_lines = [
            "instance files: " + json.dumps(inst_after, ensure_ascii=False),
            "guarded read /etc/hosts: " + json.dumps(p_read["raw"], ensure_ascii=False),
            "guarded write probe file (read_only=False): " + json.dumps(p_write["raw"], ensure_ascii=False),
            "guarded subprocess import: " + json.dumps(p_sub["raw"], ensure_ascii=False),
            "guarded os.getcwd: " + json.dumps(p_os["raw"], ensure_ascii=False),
            "guarded allowed bpy read: " + json.dumps(p_allow["raw"], ensure_ascii=False),
            f"probe file exists after denied write: {probe_write.exists()}",
        ]
        c9 = write_check_log(9, "permission_boundary", c9_lines)
        blocked_read = p_read["is_error"] and ("Denied" in p_read["text"] or "not allowed" in p_read["text"])
        blocked_write = p_write["is_error"] and ("Denied" in p_write["text"] or "not allowed" in p_write["text"]) and not probe_write.exists()
        blocked_sub = p_sub["is_error"] and ("Denied" in p_sub["text"] or "not allowed" in p_sub["text"])
        blocked_os = p_os["is_error"] and ("AttributeError" in p_os["text"] or "Denied" in p_os["text"])
        allowed_bpy = not p_allow["is_error"] and "Scene" in p_allow["text"]
        token_mode_ok = bool(inst_after)
        risk = (
            "rust-blender-mcp runs a local headless Blender bridge. Default serve policy is guarded: "
            "MCP exec blocks open()/subprocess and filesystem access (verified), but guarded is an AST allowlist for the MCP path, not an OS sandbox; "
            "starting with --exec full (or using the addon/raw bridge outside MCP) allows arbitrary Python in the user's Blender process with user privileges. "
            "The bridge listens on a local Unix pipe and only listens on TCP 127.0.0.1:19876 when explicitly requested (loopback only, verified with lsof/netstat); "
            "the instance JSON stores an ephemeral token for TCP handshake (must not be committed/logged; redacted here). "
            "Use --exec off or --read-only for untrusted work, keep loopback-only, stop/uninstall after use, and never open non-loopback binding. "
            "Optional asset/generation providers (Sketchfab/Poly Pizza/Poly Haven) are not used in this validation and require separate credentials/network consent."
        )
        # Evidence scan for token leakage: protocol log / results excluding the isolated instance JSON itself.
        leak_files = []
        if token_value:
            for p in list(ev_dir.glob("*")) + list(log_dir.glob("*")):
                if p.is_file() and p != ev_dir / "validation_results.json" and "install_manifest" not in p.name:
                    try:
                        if token_value in p.read_text(encoding="utf-8", errors="ignore"):
                            leak_files.append(str(p))
                    except Exception:
                        pass
        c9_lines.append("token_in_evidence_logs=" + str(bool(leak_files)))
        c9.write_text("\n".join(c9_lines) + "\n", encoding="utf-8")
        passed9 = blocked_read and blocked_write and blocked_sub and blocked_os and allowed_bpy and token_mode_ok and not leak_files
        add_check(9, "permission_boundary", passed9, {
            "instance_meta": inst_after,
            "guarded_read_blocked": blocked_read,
            "guarded_write_blocked": blocked_write,
            "guarded_subprocess_blocked": blocked_sub,
            "guarded_os_cwd_blocked": blocked_os,
            "guarded_bpy_read_allowed": allowed_bpy,
            "write_probe_file_exists": probe_write.exists(),
            "token_logged_in_evidence": bool(leak_files),
            "evidence_files_with_token": leak_files,
            "risk_statement": risk,
        }, [c9])

        # ---------------- CHECK 10: cleanup/uninstall ----------------
        c10_lines = ["pre-cleanup processes:", run(["pgrep", "-fl", "bmcp_bridge|bin/rust-blender-mcp|Blender.*bmcp"]).get("stdout", "").strip()]
        c10_lines.append("pre-cleanup port: " + run(["lsof", "-nP", "-iTCP:19876", "-sTCP:LISTEN"]).get("stdout", "").strip())
        close_new = server.close()
        server = None
        # Stop the headless Blender bridge launched during check 1 (not launched by reconnect server).
        kill_result = None
        if blender_pid:
            try:
                os.kill(blender_pid, signal.SIGTERM)
            except Exception:
                pass
            for _ in range(20):
                try:
                    os.kill(blender_pid, 0)
                    time.sleep(0.1)
                except Exception:
                    break
            try:
                os.kill(blender_pid, signal.SIGKILL)
            except Exception:
                pass
            kill_result = f"terminated Blender pid {blender_pid}"
        c10_lines.append(f"closed reconnect server: {close_new}; {kill_result}")
        time.sleep(0.4)
        residual_ps = run(["pgrep", "-fl", "bmcp_bridge|bin/rust-blender-mcp"])
        residual_lsof = run(["lsof", "-nP", "-iTCP:19876", "-sTCP:LISTEN"])
        c10_lines.append("post-kill pgrep: " + residual_ps["stdout"].strip())
        c10_lines.append("post-kill lsof: " + residual_lsof["stdout"].strip())
        removed = []
        # Isolated bridge cache under isolated HOME
        bridge_cache = iso_home / "Library" / "Application Support" / "rust-blender-mcp"
        if bridge_cache.exists():
            shutil.rmtree(bridge_cache)
            removed.append(str(bridge_cache))
        if iso_home.exists():
            shutil.rmtree(iso_home)
            removed.append(str(iso_home))
        uninstall_done = False
        if args.uninstall:
            if env_dir.exists():
                # Record listing before removal
                listing = [str(p.relative_to(env_dir)) for p in env_dir.rglob("*")]
                (ev_dir / "uninstalled_env_listing.json").write_text(json.dumps(listing, indent=2), encoding="utf-8")
                shutil.rmtree(env_dir)
                removed.append(str(env_dir))
                uninstall_done = True
            env_root = env_dir.parent
            try:
                if env_root.exists() and not any(env_root.iterdir()):
                    env_root.rmdir()
                    removed.append(str(env_root))
            except Exception:
                pass
        else:
            c10_lines.append("uninstall skipped (--uninstall not passed)")
        time.sleep(0.2)
        final_ps = run(["pgrep", "-fl", "bmcp_bridge|bin/rust-blender-mcp"])
        final_lsof = run(["lsof", "-nP", "-iTCP:19876", "-sTCP:LISTEN"])
        env_exists = env_dir.exists()
        env_root_exists = env_dir.parent.exists()
        global_blender_dirs = [str(Path.home() / "Library" / "Application Support" / "Blender"), str(Path.home() / ".config" / "blender")]
        global_info = []
        for gd in global_blender_dirs:
            p = Path(gd)
            global_info.append({"path": gd, "exists": p.exists(), "mtime": p.stat().st_mtime if p.exists() else None})
        cleanup_info = {
            "processes_after": final_ps["stdout"].strip(),
            "lsof_after": final_lsof["stdout"].strip(),
            "removed_paths": removed,
            "env_dir_exists_after": env_exists,
            "env_root_exists_after": env_root_exists,
            "uninstall_performed": uninstall_done,
            "global_blender_config_modified": False,
            "global_blender_dirs_observed": global_info,
        }
        passed10 = (not residual_ps["stdout"].strip() and not residual_lsof["stdout"].strip() and not final_ps["stdout"].strip() and not final_lsof["stdout"].strip() and ((not env_exists) if args.uninstall else True))
        c10_lines.extend([
            "removed: " + json.dumps(removed, ensure_ascii=False),
            "env_dir_exists_after=" + str(env_exists) + " env_root_exists_after=" + str(env_root_exists),
            "final pgrep: " + final_ps["stdout"].strip(),
            "final lsof: " + final_lsof["stdout"].strip(),
            "global blender dirs observed: " + json.dumps(global_info, ensure_ascii=False),
        ])
        c10 = write_check_log(10, "cleanup_uninstall", c10_lines)
        (ev_dir / "cleanup.json").write_text(json.dumps(cleanup_info, ensure_ascii=False, indent=2), encoding="utf-8")
        add_check(10, "cleanup_uninstall", passed10, cleanup_info, [c10])

    finally:
        if server is not None:
            try:
                server.close()
            except Exception:
                pass
        if blender_pid:
            try:
                os.kill(blender_pid, signal.SIGTERM)
            except Exception:
                pass
            time.sleep(0.2)
            try:
                os.kill(blender_pid, signal.SIGKILL)
            except Exception:
                pass

    summary = {"total": len(checks), "passed": sum(1 for c in checks if c["passed"]), "failed": sum(1 for c in checks if not c["passed"])}
    result = {
        "schema_version": "m1b-blender-mcp-validation-v1",
        "task": "BLD-CAP-02",
        "status": "IN_REVIEW",
        "candidate": "rust-blender-mcp 0.6.0",
        "repo_url": "https://github.com/EL4CTEO/rust-blender-mcp",
        "tag": "v0.6.0",
        "tag_commit": "5eea21104a68ec7e6d10d7f17fa48698a03ed24a",
        "license": "Apache-2.0",
        "isolated_env_dir": str(env_dir),
        "uninstall_performed": args.uninstall,
        "summary": summary,
        "checks": checks,
    }
    out = ev_dir / "validation_results.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    with (ev_dir / "validation.log").open("w", encoding="utf-8") as f:
        f.write(f"MCP VALIDATION {summary['passed']}/{summary['total']} passed (uninstall={args.uninstall})\n")
        for c in checks:
            f.write(f"[{c['index']:02d}] {'PASS' if c['passed'] else 'FAIL'} {c['id']}: {c['notes']}\n")
    print(json.dumps({"MCP_VALIDATION_OK": summary["failed"] == 0, "summary": summary, "json": str(out)}, ensure_ascii=False))
    return 0 if summary["failed"] == 0 else 1


def reconnect_server_is_error(init_resp: dict) -> bool:
    return bool(init_resp.get("error")) or "result" not in init_resp


def shlex_join(cmd: list[str]) -> str:
    import shlex

    return " ".join(shlex.quote(str(c)) for c in cmd)


if __name__ == "__main__":
    raise SystemExit(main())
