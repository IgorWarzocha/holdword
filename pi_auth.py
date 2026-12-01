from __future__ import annotations

import json
import subprocess
from typing import Literal

from credentials import BEARER


CredentialType = Literal["api_key", "oauth"]


def xai_credential_type() -> CredentialType | None:
    try:
        result = subprocess.run(
            ["pi", "auth", "check", "--provider", "xai", "--json", "--no-refresh"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=3,
        )
        payload = json.loads(result.stdout)
    except FileNotFoundError:
        return None
    except (OSError, subprocess.SubprocessError, ValueError):
        raise RuntimeError("Could not check Pi's xAI credentials.") from None
    if isinstance(payload, dict) and payload.get("provider") == "xai":
        kind = payload.get("authType")
        if payload.get("status") == "ready" and kind in ("api_key", "oauth"):
            return kind
        if payload.get("status") == "not_ready":
            return None
    raise RuntimeError("Could not check Pi's xAI credentials.")


def xai_bearer() -> str:
    kind = xai_credential_type()
    if kind == "oauth":
        return oauth_bearer("xai")
    if kind == "api_key":
        return _read_pi_secret("xai", ["print-api-key", "--provider", "xai"])
    raise RuntimeError("No xAI credential is configured in Pi.")


def oauth_bearer(provider: Literal["openai-codex", "xai"]) -> str:
    return _read_pi_secret(provider, ["print-bearer-token", "--provider", provider, "--min-expiry", "2m"])


def _read_pi_secret(provider: str, args: list[str]) -> str:
    try:
        result = subprocess.run(
            ["pi", "auth", *args],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            check=True, timeout=15,
        )
    except (OSError, subprocess.SubprocessError):
        raise RuntimeError(f"Pi sign-in unavailable. Run pi auth login {provider}.") from None
    bearer = result.stdout.decode("ascii", errors="replace").removesuffix("\n").removesuffix("\r")
    if not BEARER.fullmatch(bearer):
        raise RuntimeError(f"Pi returned an invalid credential. Run pi auth login {provider}.")
    return bearer
