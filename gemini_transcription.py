from __future__ import annotations

import base64
import http.client
import json
import urllib.error
import urllib.request
from pathlib import Path

from credentials import read_api_key
from preferences import Provider
from provider_http import read_response


INTERACTIONS_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/interactions"
TRANSCRIBE_MODEL = "models/gemini-3.5-transcribe"
# The inline payload limit is 100 MB; leave room for base64 and the JSON envelope.
MAX_INLINE_WAV_BYTES = 74_000_000


class GeminiTranscriber:
    def __init__(self, vocabulary: tuple[str, ...]):
        self.vocabulary = vocabulary

    def transcribe(self, audio_path: Path) -> str:
        api_key = read_api_key(Provider.GEMINI)
        if api_key is None:
            raise RuntimeError("No Gemini API key. Paste one in the Holdword popup or run holdword gemini-key.")

        try:
            with audio_path.open("rb") as audio_file:
                audio = audio_file.read(MAX_INLINE_WAV_BYTES + 1)
        except OSError as exc:
            raise RuntimeError(f"Could not read audio file {audio_path}: {exc.strerror}") from exc
        if len(audio) > MAX_INLINE_WAV_BYTES:
            raise RuntimeError("WAV exceeds Gemini's inline audio size limit.")
        if not audio:
            raise RuntimeError("Audio file is empty.")

        transcription_config = {
            "mode": "smart",
            **({"custom_vocabulary": self.vocabulary} if self.vocabulary else {}),
        }
        body = json.dumps({
            "model": TRANSCRIBE_MODEL,
            "input": [{"type": "audio", "mime_type": "audio/wav", "data": base64.b64encode(audio).decode("ascii")}],
            "generation_config": {"transcription_config": transcription_config},
            "store": False,
        }).encode("utf-8")
        request = urllib.request.Request(
            INTERACTIONS_ENDPOINT, data=body, method="POST",
            headers={"Content-Type": "application/json", "Accept": "application/json"},
        )
        request.add_unredirected_header("X-goog-api-key", api_key.value)
        try:
            payload = read_response(request)
        except urllib.error.HTTPError as exc:
            # Google error bodies can include submitted data. Report only the status.
            with exc:
                status = exc.code
                invalid_key = status == 400 and _api_key_error(exc)
            if status in (401, 403) or invalid_key:
                raise RuntimeError(f"Gemini denied access (HTTP {status}). Check or replace the key in the Holdword popup.") from None
            raise RuntimeError(f"Gemini transcription failed with HTTP {status}.") from None
        except (OSError, http.client.HTTPException):
            raise RuntimeError("Network error while transcribing with Gemini.") from None
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise RuntimeError("Gemini transcription returned invalid JSON.") from None

        return _transcript_text(payload)


def _api_key_error(response: urllib.error.HTTPError) -> bool:
    try:
        payload = json.loads(response.read(64 * 1024))
    except (OSError, ValueError, http.client.HTTPException):
        return False
    error = payload.get("error") if isinstance(payload, dict) else None
    details = error.get("details") if isinstance(error, dict) else None
    return isinstance(details, list) and any(
        isinstance(item, dict) and str(item.get("reason", "")).startswith("API_KEY_") for item in details
    )


def _transcript_text(payload: object) -> str:
    # output_text is an SDK accessor, not a field in the Interactions REST response.
    if not isinstance(payload, dict) or not isinstance(payload.get("status"), str):
        raise RuntimeError("Gemini transcription response is missing a status.")
    if payload["status"] != "completed":
        raise RuntimeError("Gemini transcription did not complete.")
    steps = payload.get("steps")
    if not isinstance(steps, list):
        raise RuntimeError("Gemini transcription response is missing its steps.")

    parts: list[str] = []
    for step in steps:
        if not isinstance(step, dict) or not isinstance(step.get("type"), str):
            raise RuntimeError("Gemini transcription returned an invalid step.")
        if step["type"] != "model_output":
            continue
        content = step.get("content")
        if not isinstance(content, list):
            raise RuntimeError("Gemini transcription returned invalid model output.")
        for part in content:
            if not isinstance(part, dict) or not isinstance(part.get("type"), str):
                raise RuntimeError("Gemini transcription returned invalid model output.")
            if part["type"] == "text":
                value = part.get("text")
                if not isinstance(value, str):
                    raise RuntimeError("Gemini transcription returned an invalid transcript.")
                parts.append(value)
    if not parts:
        raise RuntimeError("Gemini transcription response has no transcript.")
    return "".join(parts)
