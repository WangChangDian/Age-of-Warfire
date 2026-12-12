#!/usr/bin/env python3
"""Create a Warfire development join ticket for server/network smoke tests."""
from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import time
import uuid


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--secret", required=True)
    parser.add_argument("--match-id", required=True)
    parser.add_argument("--player-id", required=True)
    parser.add_argument("--team-id", type=int, required=True, choices=(1, 2))
    parser.add_argument("--role", default="PLAYER", choices=("PLAYER", "SPECTATOR"))
    parser.add_argument("--content-catalog-hash", required=True)
    parser.add_argument("--ttl-seconds", type=int, default=120)
    parser.add_argument("--expires-at", type=int)
    parser.add_argument("--nonce", default=None)
    args = parser.parse_args()

    if len(args.secret) < 24:
        raise SystemExit("secret must contain at least 24 characters")
    for name in ("match_id", "content_catalog_hash"):
        value = getattr(args, name)
        if any(char in value for char in "|\r\n"):
            raise SystemExit(f"{name} contains an invalid character")

    expires_at = args.expires_at if args.expires_at is not None else int(time.time()) + args.ttl_seconds
    nonce = args.nonce or str(uuid.uuid4())
    payload = "|".join(
        [
            "v1",
            "1",
            args.match_id,
            args.player_id,
            str(args.team_id),
            args.role,
            str(expires_at),
            nonce,
            args.content_catalog_hash,
        ]
    ).encode("utf-8")
    signature = hmac.new(args.secret.encode("utf-8"), payload, hashlib.sha256).digest()
    print(b64url(payload) + "." + b64url(signature))


if __name__ == "__main__":
    main()
