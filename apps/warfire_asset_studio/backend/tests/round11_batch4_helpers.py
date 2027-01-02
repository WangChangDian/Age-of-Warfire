"""Shared black-box setup for the R11-B4.1 confirmed pre-bind flow in tests.

Production requires every unskinned rig job to reference a server-validated,
human-confirmed calibration draft.  Existing integration tests that exercise
unrelated downstream behavior use these helpers to perform that explicit flow
instead of bypassing the gate.
"""
from __future__ import annotations

from typing import Any, Iterable, Mapping

from fastapi.testclient import TestClient


def create_calibration_draft(
    client: TestClient,
    asset_id: str,
    *,
    headers: Mapping[str, str],
    version_name: str = "v0001",
    template_id: str = "standard_humanoid_18",
    auto_ground: bool = True,
    target_height: float | None = None,
) -> dict[str, Any]:
    response = client.post(
        f"/api/assets/{asset_id}/rig-calibration",
        headers=dict(headers),
        json={
            "version_name": version_name,
            "template_id": template_id,
            "auto_ground": bool(auto_ground),
            "target_height": target_height,
        },
    )
    if response.status_code != 200:
        raise AssertionError(f"create calibration draft failed: {response.status_code} {response.text}")
    return response.json()


def confirm_calibration_draft(
    client: TestClient,
    asset_id: str,
    draft: Mapping[str, Any],
    *,
    headers: Mapping[str, str],
    markers: dict[str, Any] | None = None,
    views_reviewed: Iterable[str] = ("front", "side"),
    user_confirmed: bool = True,
) -> dict[str, Any]:
    response = client.put(
        f"/api/assets/{asset_id}/rig-calibration/{draft['id']}",
        headers=dict(headers),
        json={
            "markers": markers if markers is not None else draft.get("markers"),
            "views_reviewed": list(views_reviewed),
            "user_confirmed": bool(user_confirmed),
            "revision": draft["revision"],
        },
    )
    if response.status_code != 200:
        raise AssertionError(f"confirm calibration draft failed: {response.status_code} {response.text}")
    return response.json()


def create_confirmed_draft(
    client: TestClient,
    asset_id: str,
    *,
    headers: Mapping[str, str],
    version_name: str = "v0001",
    template_id: str = "standard_humanoid_18",
    auto_ground: bool = True,
    target_height: float | None = None,
    markers: dict[str, Any] | None = None,
    views_reviewed: Iterable[str] = ("front", "side"),
    user_confirmed: bool = True,
) -> dict[str, Any]:
    draft = create_calibration_draft(
        client, asset_id, headers=headers, version_name=version_name,
        template_id=template_id, auto_ground=auto_ground, target_height=target_height,
    )
    return confirm_calibration_draft(
        client, asset_id, draft, headers=headers, markers=markers,
        views_reviewed=views_reviewed, user_confirmed=user_confirmed,
    )


def rig_params(draft: Mapping[str, Any], **params: Any) -> dict[str, Any]:
    """Build rig job params from the confirmed draft and optional legacy knobs."""
    result = dict(params)
    result["template_id"] = str(draft.get("template_id") or result.get("template_id") or "standard_humanoid_18")
    result["calibration_draft_id"] = str(draft["id"])
    options = draft.get("options") if isinstance(draft.get("options"), dict) else {}
    if "auto_ground" in options:
        result["auto_ground"] = bool(options["auto_ground"])
    if options.get("target_height") is not None:
        result["target_height"] = options["target_height"]
    return result
