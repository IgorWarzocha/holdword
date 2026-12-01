from __future__ import annotations

import base64
import binascii
import json
import math
import os
import stat
import time
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from urllib.parse import urlsplit

from credentials import BEARER


XAI_ISSUER = "https://auth.x.ai"
CURSOR_ISSUER = "https://cursor.com"
MAX_CACHE_BYTES = 1_048_576


class BuildState(StrEnum):
    MISSING = "missing"
    READY = "grok-build"
    CURSOR = "grok-build-cursor"
    EXPIRED = "grok-build-expired"
    FOREIGN = "grok-build-foreign"
    UNAVAILABLE = "unavailable"


@dataclass(frozen=True)
class BuildLogin:
    state: BuildState
    bearer: str | None = field(default=None, repr=False)


def read_build_login() -> BuildLogin:
    home = Path(os.environ.get("GROK_HOME") or Path.home() / ".grok")
    try:
        file_descriptor = os.open(home / "auth.json", os.O_RDONLY | os.O_NONBLOCK)
        with os.fdopen(file_descriptor, "rb") as file:
            info = os.fstat(file.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
                return BuildLogin(BuildState.UNAVAILABLE)
            raw = file.read(MAX_CACHE_BYTES + 1)
        if len(raw) > MAX_CACHE_BYTES:
            return BuildLogin(BuildState.UNAVAILABLE)
        entries = json.loads(raw)
    except FileNotFoundError:
        return BuildLogin(BuildState.MISSING)
    except (OSError, ValueError):
        return BuildLogin(BuildState.UNAVAILABLE)
    if not isinstance(entries, dict):
        return BuildLogin(BuildState.UNAVAILABLE)

    # Select only an unambiguous voice-capable login. Build owns refresh/logout.
    before = time.time() + 15
    live: set[BuildLogin] = set()
    states: set[BuildState] = set()
    for entry in entries.values():
        if not isinstance(entry, dict) or entry.get("auth_mode") not in ("oidc", "oauth"):
            continue
        login = _inspect_login(entry, before)
        states.add(login.state)
        if login.bearer:
            live.add(login)
    if len(live) == 1:
        return live.pop()
    if len(live) > 1 or BuildState.UNAVAILABLE in states:
        return BuildLogin(BuildState.UNAVAILABLE)
    for state in (BuildState.EXPIRED, BuildState.FOREIGN):
        if state in states:
            return BuildLogin(state)
    return BuildLogin(BuildState.MISSING)


def _inspect_login(entry: dict, before: float) -> BuildLogin:
    issuer = entry.get("oidc_issuer")
    if not isinstance(issuer, str) or issuer.rstrip("/") not in (XAI_ISSUER, CURSOR_ISSUER):
        return BuildLogin(BuildState.FOREIGN)
    cursor = issuer.rstrip("/") == CURSOR_ISSUER
    bearer = entry.get("key")
    if not isinstance(bearer, str) or len(bearer) > 16_384 or not BEARER.fullmatch(bearer):
        return BuildLogin(BuildState.UNAVAILABLE)
    try:
        header, payload, signature = bearer.split(".")
        if not signature:
            return BuildLogin(BuildState.UNAVAILABLE)
        metadata = _decode_jwt_part(header)
        claims = _decode_jwt_part(payload)
        expiration = claims.get("exp")
        if not _matches_issuer(metadata.get("typ"), claims.get("iss"), cursor):
            return BuildLogin(BuildState.UNAVAILABLE)
        if type(expiration) not in (int, float) or not math.isfinite(expiration):
            return BuildLogin(BuildState.UNAVAILABLE)
        expires_at = entry.get("expires_at")
        if expires_at is not None:
            cached = datetime.fromisoformat(expires_at)
            if cached.utcoffset() is None:
                return BuildLogin(BuildState.UNAVAILABLE)
            expiration = min(expiration, cached.timestamp())
    except (ValueError, TypeError, AttributeError, OverflowError, binascii.Error):
        return BuildLogin(BuildState.UNAVAILABLE)
    if expiration <= before:
        return BuildLogin(BuildState.EXPIRED)
    return BuildLogin(BuildState.CURSOR if cursor else BuildState.READY, bearer)


def _matches_issuer(token_type: object, issuer: object, cursor: bool) -> bool:
    if not isinstance(issuer, str):
        return False
    if not cursor:
        return token_type == "at+jwt" and issuer.rstrip("/") == XAI_ISSUER
    parsed = urlsplit(issuer)
    host = parsed.hostname or ""
    return (token_type == "JWT" and parsed.scheme == "https" and parsed.username is None
            and parsed.port in (None, 443)
            and (host in {"cursor.com", "cursor.sh", "accounts.spacexsi.com"}
                 or host.endswith((".cursor.com", ".cursor.sh"))))


def _decode_jwt_part(part: str) -> dict:
    value = json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))
    if not isinstance(value, dict):
        raise ValueError("Invalid JWT object.")
    return value
