from __future__ import annotations

import os
import tempfile
from enum import StrEnum
from pathlib import Path


class Provider(StrEnum):
    CODEX = "codex"
    GEMINI = "gemini"
    GROK = "grok"


MAX_VOCABULARY_BYTES = 32_768
MAX_API_KEY_BYTES = 512


def preference_path(name: str) -> Path:
    config_home = os.environ.get("XDG_CONFIG_HOME")
    root = Path(config_home) if config_home else Path.home() / ".config"
    return root / "holdword" / name


def write_preference(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as file:
        pending = Path(file.name)
        try:
            file.write(text)
            file.close()
            pending.replace(path)
        finally:
            pending.unlink(missing_ok=True)


def read_provider() -> Provider:
    path = preference_path("provider")
    try:
        saved = path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return Provider.CODEX
    try:
        return Provider(saved)
    except ValueError as exc:
        raise RuntimeError(f"Invalid provider in {path}. Run holdword provider codex to reset it.") from exc


def save_provider(provider: Provider) -> None:
    write_preference(preference_path("provider"), f"{provider}\n")


def validate_gemini_key(value: str) -> str:
    key = value.strip()
    if not key or len(key) > MAX_API_KEY_BYTES or any(not 33 <= ord(char) <= 126 for char in key):
        raise ValueError("Enter a Gemini API key using printable ASCII without spaces.")
    return key


def read_gemini_key() -> str:
    environment = os.environ.get("GOOGLE_API_KEY", "").strip() or os.environ.get("GEMINI_API_KEY", "").strip()
    if environment:
        return validate_gemini_key(environment)
    try:
        with preference_path("gemini-api-key").open("rb") as file:
            key = file.read(MAX_API_KEY_BYTES + 2)
    except FileNotFoundError:
        raise RuntimeError("Set up Gemini with holdword gemini-key.") from None
    return validate_gemini_key(key.decode("ascii"))


def save_gemini_key(value: str) -> None:
    write_preference(preference_path("gemini-api-key"), validate_gemini_key(value) + "\n")


def remove_gemini_key() -> None:
    preference_path("gemini-api-key").unlink(missing_ok=True)


def parse_vocabulary(data: bytes) -> tuple[str, ...]:
    if len(data) > MAX_VOCABULARY_BYTES:
        raise ValueError("Vocabulary is too large.")
    terms: dict[str, None] = {}
    for line, raw in enumerate(data.decode("utf-8").split("\n"), 1):
        term = raw.strip()
        if not term:
            continue
        if len(term) > 50:
            raise ValueError(f"Vocabulary line {line} exceeds 50 characters.")
        if any(ord(character) < 32 or 127 <= ord(character) < 160 for character in term):
            raise ValueError(f"Vocabulary line {line} contains a control character.")
        terms[term] = None
    if len(terms) > 100:
        raise ValueError("Vocabulary can contain up to 100 different terms.")
    return tuple(terms)


def read_vocabulary() -> tuple[str, ...]:
    try:
        with preference_path("vocabulary").open("rb") as file:
            return parse_vocabulary(file.read(MAX_VOCABULARY_BYTES + 1))
    except FileNotFoundError:
        return ()


def save_vocabulary(data: bytes) -> tuple[str, ...]:
    terms = parse_vocabulary(data)
    write_preference(preference_path("vocabulary"), "".join(f"{term}\n" for term in terms))
    return terms
