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

BLENDER_NO_BYTECODE_EXPR = "import sys; sys.dont_write_bytecode=True"


def blender_script_command(
    blender_path: str | Path,
    script_path: str | Path,
    *script_args: str,
) -> list[str]:
    """Build a Blender adapter command without writing bundle bytecode.

    Blender's embedded Python ignores PYTHONDONTWRITEBYTECODE and
    PYTHONPYCACHEPREFIX.  The expression runs before the adapter script and
    keeps signed .app resources immutable even when local modules are imported.
    """
    return [
        str(blender_path),
        "--background",
        "--factory-startup",
        "--python-expr",
        BLENDER_NO_BYTECODE_EXPR,
        "--python",
        str(script_path),
        *[str(arg) for arg in script_args],
    ]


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
