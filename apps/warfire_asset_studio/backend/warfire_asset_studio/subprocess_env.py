"""Minimal, non-secret environment for local Blender/Godot subprocesses."""
from __future__ import annotations

import os
from pathlib import Path

# Only runtime plumbing is forwarded. Service tokens, API keys, proxy settings
# and arbitrary developer-shell variables are deliberately dropped.
_PASSTHROUGH = (
    "PATH",
    "TMPDIR",
    "TMP",
    "TEMP",
    "LANG",
    "LC_ALL",
    "LC_CTYPE",
    "TZ",
    "SYSTEMROOT",
    "WINDIR",
    "COMSPEC",
)


def clean_subprocess_env(
    *,
    temp_dir: Path | None = None,
    extra: dict[str, str] | None = None,
) -> dict[str, str]:
    env = {key: os.environ[key] for key in _PASSTHROUGH if os.environ.get(key)}
    env["PYTHONNOUSERSITE"] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    if temp_dir is not None:
        temp_dir.mkdir(parents=True, exist_ok=True)
        env["TMPDIR"] = str(temp_dir.resolve())
        env["TMP"] = str(temp_dir.resolve())
        env["TEMP"] = str(temp_dir.resolve())
    if extra:
        for key, value in extra.items():
            # Never allow callers to accidentally reintroduce secret-bearing
            # variables through an extra map.
            upper = str(key).upper()
            if (
                upper.startswith("VITE_")
                or upper.endswith("_KEY")
                or upper.endswith("_TOKEN")
            ):
                continue
            env[str(key)] = str(value)
    return env
