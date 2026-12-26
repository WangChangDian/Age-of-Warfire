from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path


def default_repo_root() -> Path:
    """Resolve the repository root from this module without relying on cwd."""
    configured = os.environ.get("WARFIRE_ASSET_STUDIO_REPO_ROOT", "").strip()
    if configured:
        return Path(configured).expanduser().resolve()
    # apps/warfire_asset_studio/backend/warfire_asset_studio/config.py
    return Path(__file__).resolve().parents[4]


def _find_binary(env_key: str, candidates: list[str]) -> str:
    explicit = os.environ.get(env_key, "").strip()
    if explicit:
        return explicit
    for candidate in candidates:
        path = Path(candidate)
        if path.is_file() and os.access(path, os.X_OK):
            return str(path)
    for name in candidates:
        if "/" not in name:
            found = shutil.which(name)
            if found:
                return found
    return candidates[0] if candidates else ""


@dataclass(frozen=True)
class Settings:
    repo_root: Path
    workspace_root: Path
    db_path: Path
    blender_path: str
    godot_path: str
    api_token: str
    allowed_origins: tuple[str, ...] = field(default_factory=tuple)
    max_upload_bytes: int = 256 * 1024 * 1024
    startup_timeout_seconds: float = 10.0
    generation_runner_enabled: bool = True

    @property
    def app_root(self) -> Path:
        return self.repo_root / "apps" / "warfire_asset_studio"

    @property
    def handoff_root(self) -> Path:
        return self.repo_root / "WarfireAssetStudio"

    @property
    def templates_path(self) -> Path:
        return self.app_root / "resources" / "templates.json"


def load_settings(
    *,
    repo_root: Path | None = None,
    workspace_root: Path | None = None,
    db_path: Path | None = None,
    api_token: str | None = None,
    blender_path: str | None = None,
    godot_path: str | None = None,
) -> Settings:
    root = (repo_root or default_repo_root()).expanduser().resolve()
    workspace = (workspace_root or (root / "build" / "warfire_asset_studio_workspace")).expanduser().resolve()
    database = (db_path or (workspace / "was.sqlite3")).expanduser().resolve()
    token = (api_token if api_token is not None else os.environ.get("WAS_API_TOKEN", "")).strip()
    origins_raw = os.environ.get(
        "WAS_ALLOWED_ORIGINS",
        "http://127.0.0.1:1420,http://localhost:1420,tauri://localhost,http://tauri.localhost,https://tauri.localhost,http://127.0.0.1:4173,http://localhost:4173",
    )
    origins = tuple(item.strip().rstrip("/") for item in origins_raw.split(",") if item.strip())
    blender = blender_path or _find_binary(
        "WAS_BLENDER_PATH",
        ["/Applications/Blender.app/Contents/MacOS/Blender", "blender"],
    )
    godot = godot_path or _find_binary(
        "WAS_GODOT_PATH",
        ["/Applications/Godot.app/Contents/MacOS/Godot", "godot"],
    )
    return Settings(
        repo_root=root,
        workspace_root=workspace,
        db_path=database,
        blender_path=blender,
        godot_path=godot,
        api_token=token,
        allowed_origins=origins,
        generation_runner_enabled=os.environ.get("WAS_DISABLE_GENERATION_RUNNER", "") != "1",
    )


def ensure_workspace(settings: Settings) -> None:
    for child in ("assets", "versions", "jobs", "published", "logs", "tmp"):
        (settings.workspace_root / child).mkdir(parents=True, exist_ok=True)
    settings.db_path.parent.mkdir(parents=True, exist_ok=True)
