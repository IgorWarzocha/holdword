from __future__ import annotations

import json
import os
import shutil
import subprocess
from enum import StrEnum
from pathlib import Path
from typing import Protocol

from codex_transcription import CodexAuthError, CodexTranscriber
from credentials import InvalidApiKey, read_api_key
from gemini_transcription import GeminiTranscriber
from grok_transcription import GrokTranscriber
from preferences import Provider, read_vocabulary


class Transcriber(Protocol):
    def transcribe(self, audio_path: Path) -> str: ...


class AuthStatus(StrEnum):
    MISSING = "missing"
    SAVED_KEY = "saved"
    ENVIRONMENT_KEY = "environment"
    INVALID_SAVED_KEY = "invalid-saved"
    INVALID_ENVIRONMENT_KEY = "invalid-environment"
    CODEX_LOGIN = "codex"
    PI_LOGIN = "pi"
    UNAVAILABLE = "unavailable"


def codex_transcriber() -> CodexTranscriber:
    codex_home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    pi_home = Path(os.environ.get("PI_CODING_AGENT_DIR") or Path.home() / ".pi" / "agent")
    return CodexTranscriber(
        auth_paths=(codex_home / "auth.json", pi_home / "auth.json"),
        codex_cli_path=os.environ.get("CODEX_CLI_PATH") or shutil.which("codex"),
    )


def auth_status(provider: Provider) -> AuthStatus:
    if provider is Provider.CODEX:
        try:
            codex_transcriber().read_credentials()
        except CodexAuthError:
            return AuthStatus.UNAVAILABLE
        except RuntimeError:
            return AuthStatus.MISSING
        return AuthStatus.CODEX_LOGIN
    try:
        key = read_api_key(provider)
    except InvalidApiKey as exc:
        return AuthStatus.INVALID_ENVIRONMENT_KEY if exc.source == "environment" else AuthStatus.INVALID_SAVED_KEY
    except OSError:
        return AuthStatus.UNAVAILABLE
    if key:
        return AuthStatus.ENVIRONMENT_KEY if key.source == "environment" else AuthStatus.SAVED_KEY
    return _pi_grok_status() if provider is Provider.GROK else AuthStatus.MISSING


def _pi_grok_status() -> AuthStatus:
    try:
        result = subprocess.run(
            ["pi", "auth", "check", "--provider", "xai", "--json", "--no-refresh"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=3,
        )
        payload = json.loads(result.stdout)
    except FileNotFoundError:
        return AuthStatus.MISSING
    except (OSError, subprocess.SubprocessError, ValueError):
        return AuthStatus.UNAVAILABLE
    if not isinstance(payload, dict) or payload.get("provider") != "xai":
        return AuthStatus.UNAVAILABLE
    if payload.get("status") == "ready" and payload.get("authType") == "oauth":
        return AuthStatus.PI_LOGIN
    if payload.get("status") in ("ready", "not_ready"):
        return AuthStatus.MISSING  # Pi's bearer command only exports OAuth sign-ins.
    return AuthStatus.UNAVAILABLE


def make_transcriber(provider: Provider) -> Transcriber:
    match provider:
        case Provider.CODEX:
            return codex_transcriber()
        case Provider.GEMINI:
            return GeminiTranscriber(read_vocabulary())
        case Provider.GROK:
            return GrokTranscriber(read_vocabulary())
