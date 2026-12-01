from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import Literal

from preferences import Provider, preference_path, write_preference


MAX_API_KEY_BYTES = 512
BEARER = re.compile(r"[A-Za-z0-9._~+/-]+=*", re.ASCII)
KeySource = Literal["environment", "saved"]
KEY_ENV = {
    Provider.GEMINI: ("GOOGLE_API_KEY", "GEMINI_API_KEY"),
    Provider.GROK: ("XAI_API_KEY",),
}


@dataclass(frozen=True)
class ApiKey:
    source: KeySource
    value: str = field(repr=False)


class InvalidApiKey(ValueError):
    def __init__(self, provider: Provider, source: KeySource):
        self.source = source
        super().__init__(f"The {provider.capitalize()} API key is invalid.")


def validate_api_key(provider: Provider, value: str, source: KeySource) -> str:
    key = value.strip()
    if (not key or len(key) > MAX_API_KEY_BYTES
            or any(not 33 <= ord(char) <= 126 for char in key)
            or (provider is Provider.GROK and not BEARER.fullmatch(key))):
        raise InvalidApiKey(provider, source)
    return key


def read_api_key(provider: Provider) -> ApiKey | None:
    for name in KEY_ENV[provider]:
        value = os.environ.get(name, "").strip()
        if value:
            return ApiKey("environment", validate_api_key(provider, value, "environment"))
    try:
        with preference_path(f"{provider}-api-key").open("rb") as file:
            raw = file.read(MAX_API_KEY_BYTES + 3)
    except FileNotFoundError:
        return None
    return ApiKey("saved", decode_api_key(provider, raw))


def decode_api_key(provider: Provider, raw: bytes) -> str:
    if len(raw) > MAX_API_KEY_BYTES + 2:
        raise InvalidApiKey(provider, "saved")
    try:
        return validate_api_key(provider, raw.decode("ascii"), "saved")
    except UnicodeDecodeError:
        raise InvalidApiKey(provider, "saved") from None


def save_api_key(provider: Provider, key: str) -> None:
    write_preference(preference_path(f"{provider}-api-key"), validate_api_key(provider, key, "saved") + "\n")


def remove_api_key(provider: Provider) -> None:
    preference_path(f"{provider}-api-key").unlink(missing_ok=True)
