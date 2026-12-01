from __future__ import annotations

import os
import shutil
from enum import StrEnum
from pathlib import Path
from typing import Protocol

from codex_transcription import CodexAuthError, CodexTranscriber
from credentials import InvalidApiKey, read_api_key
from gemini_transcription import GeminiTranscriber
from grok_build_auth import BuildState, read_build_login
from grok_transcription import GrokTranscriber
from pi_auth import xai_credential_type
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
    PI_KEY = "pi-key"
    UNAVAILABLE = "unavailable"


def codex_transcriber() -> CodexTranscriber:
    codex_home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    pi_home = Path(os.environ.get("PI_CODING_AGENT_DIR") or Path.home() / ".pi" / "agent")
    return CodexTranscriber(
        auth_paths=(codex_home / "auth.json", pi_home / "auth.json"),
        codex_cli_path=os.environ.get("CODEX_CLI_PATH") or shutil.which("codex"),
    )


def auth_status(provider: Provider) -> AuthStatus | BuildState:
    if provider is Provider.CODEX:
        try:
            credentials = codex_transcriber().read_credentials()
        except CodexAuthError:
            return AuthStatus.UNAVAILABLE
        except RuntimeError:
            return AuthStatus.MISSING
        return AuthStatus.PI_LOGIN if credentials.source == "pi" else AuthStatus.CODEX_LOGIN
    try:
        key = read_api_key(provider)
    except InvalidApiKey as exc:
        return AuthStatus.INVALID_ENVIRONMENT_KEY if exc.source == "environment" else AuthStatus.INVALID_SAVED_KEY
    except OSError:
        return AuthStatus.UNAVAILABLE
    if key:
        return AuthStatus.ENVIRONMENT_KEY if key.source == "environment" else AuthStatus.SAVED_KEY
    if provider is not Provider.GROK:
        return AuthStatus.MISSING
    build = read_build_login().state
    if build in (BuildState.READY, BuildState.CURSOR):
        return build
    try:
        kind = xai_credential_type()
    except RuntimeError:
        return AuthStatus.UNAVAILABLE if build is BuildState.MISSING else build
    if kind == "oauth":
        return AuthStatus.PI_LOGIN
    return AuthStatus.PI_KEY if kind == "api_key" else build


def make_transcriber(provider: Provider) -> Transcriber:
    match provider:
        case Provider.CODEX:
            return codex_transcriber()
        case Provider.GEMINI:
            return GeminiTranscriber(read_vocabulary())
        case Provider.GROK:
            return GrokTranscriber(read_vocabulary())
