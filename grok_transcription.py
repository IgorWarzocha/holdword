from __future__ import annotations

import http.client
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from credentials import read_api_key
from cursor_transcription import transcribe_build_clip
from grok_build_auth import BuildState, read_build_login
from pi_auth import xai_bearer
from preferences import Provider
from provider_http import read_response


TRANSCRIBE_ENDPOINT = "https://api.x.ai/v1/stt"
TRANSCRIBE_MODEL = "grok-voice-transcribe-2.0"


@dataclass(frozen=True)
class GrokLogin:
    bearer: str = field(repr=False)
    build_clip: bool = False


def _resolve_login() -> GrokLogin:
    api_key = read_api_key(Provider.GROK)
    if api_key is not None:
        return GrokLogin(api_key.value)

    build = read_build_login()
    if build.bearer:
        return GrokLogin(build.bearer, build_clip=build.state is BuildState.CURSOR)
    try:
        return GrokLogin(xai_bearer())
    except RuntimeError:
        pass
    if build.state is BuildState.EXPIRED:
        raise RuntimeError("Grok Build sign-in expired. Sign in again in Grok Build or use Pi.")
    if build.state is BuildState.FOREIGN:
        raise RuntimeError("This Grok Build sign-in isn't supported for dictation. Use Pi or an xAI API key.")
    raise RuntimeError("No usable Grok credential. Sign in to Grok Build, run pi auth login xai, or paste an API key.")


class GrokTranscriber:
    def __init__(self, vocabulary: tuple[str, ...]):
        self.vocabulary = vocabulary

    def transcribe(self, audio_path: Path) -> str:
        try:
            audio = audio_path.read_bytes()
        except OSError:
            raise RuntimeError("Could not read the WAV file for Grok transcription.") from None

        login = _resolve_login()
        if login.build_clip:
            return transcribe_build_clip(audio, login.bearer)
        boundary = f"holdword-{uuid.uuid4().hex}"
        # xAI requires the file to come last. Use a constant name rather than
        # exposing a local filename or trusting it as multipart header data.
        body = b"".join((
            f'--{boundary}\r\nContent-Disposition: form-data; name="model"\r\n\r\n{TRANSCRIBE_MODEL}\r\n'.encode("ascii"),
            *(f'--{boundary}\r\nContent-Disposition: form-data; name="keyterm"\r\n\r\n{term}\r\n'.encode("utf-8")
              for term in self.vocabulary),
            (
                f"--{boundary}\r\n"
                'Content-Disposition: form-data; name="file"; filename="recording.wav"\r\n'
                "Content-Type: audio/wav\r\n\r\n"
            ).encode("ascii"),
            audio,
            f"\r\n--{boundary}--\r\n".encode("ascii"),
        ))
        request = urllib.request.Request(
            TRANSCRIBE_ENDPOINT, data=body, method="POST",
            headers={
                "Accept": "application/json",
                "Content-Type": f"multipart/form-data; boundary={boundary}",
            },
        )
        request.add_unredirected_header("Authorization", f"Bearer {login.bearer}")
        return self._send(request)

    @staticmethod
    def _send(request: urllib.request.Request) -> str:
        try:
            payload = read_response(request)
        except urllib.error.HTTPError as exc:
            with exc:
                status = exc.code
            if status in (401, 403):
                raise RuntimeError(
                    f"Grok denied access (HTTP {status}). Check Voice API access or replace the key in the Holdword popup."
                ) from None
            if 300 <= status < 400:
                raise RuntimeError(f"Grok transcription refused an unexpected redirect (HTTP {status}).") from None
            raise RuntimeError(f"Grok transcription failed with HTTP {status}.") from None
        except (OSError, http.client.HTTPException):
            raise RuntimeError("Network error while contacting Grok transcription.") from None
        except ValueError:
            raise RuntimeError("Grok transcription returned invalid JSON.") from None
        if not isinstance(payload, dict) or not isinstance(payload.get("text"), str):
            raise RuntimeError("Grok transcription response must contain a text string.")
        return payload["text"]
