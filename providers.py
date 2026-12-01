from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Protocol

from codex_transcription import CodexTranscriber
from gemini_transcription import GeminiTranscriber
from grok_transcription import GrokTranscriber
from preferences import Provider, read_vocabulary


class Transcriber(Protocol):
    def transcribe(self, audio_path: Path) -> str: ...


def make_transcriber(provider: Provider) -> Transcriber:
    match provider:
        case Provider.CODEX:
            return CodexTranscriber(
                auth_paths=(Path.home() / ".codex" / "auth.json", Path.home() / ".pi" / "agent" / "auth.json"),
                codex_cli_path=os.environ.get("CODEX_CLI_PATH") or shutil.which("codex"),
            )
        case Provider.GEMINI:
            return GeminiTranscriber(read_vocabulary())
        case Provider.GROK:
            return GrokTranscriber(read_vocabulary())
