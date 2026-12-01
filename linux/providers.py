from __future__ import annotations

import os
import shutil
import tempfile
from enum import StrEnum
from pathlib import Path
from typing import Protocol

from gemini_transcription import GeminiTranscriber
from grok_transcription import GrokTranscriber
from transcription import Transcriber as CodexTranscriber


class Provider(StrEnum):
    CODEX = "codex"
    GEMINI = "gemini"
    GROK = "grok"


class Transcriber(Protocol):
    def transcribe(self, audio_path: Path) -> str: ...


def provider_path() -> Path:
    config_home = os.environ.get("XDG_CONFIG_HOME")
    root = Path(config_home) if config_home else Path.home() / ".config"
    return root / "holdword" / "provider"


def read_provider() -> Provider:
    path = provider_path()
    try:
        saved = path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return Provider.CODEX
    try:
        return Provider(saved)
    except ValueError as exc:
        raise RuntimeError(f"Invalid provider in {path}. Run holdword provider codex to reset it.") from exc


def save_provider(provider: Provider) -> None:
    path = provider_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as file:
        pending = Path(file.name)
        try:
            file.write(f"{provider}\n")
            file.close()
            pending.replace(path)
        finally:
            pending.unlink(missing_ok=True)


def make_transcriber(provider: Provider) -> Transcriber:
    match provider:
        case Provider.CODEX:
            return CodexTranscriber(
                auth_paths=(Path.home() / ".codex" / "auth.json", Path.home() / ".pi" / "agent" / "auth.json"),
                codex_cli_path=os.environ.get("CODEX_CLI_PATH") or shutil.which("codex"),
            )
        case Provider.GEMINI:
            return GeminiTranscriber()
        case Provider.GROK:
            return GrokTranscriber()
