from __future__ import annotations

import http.client
import json
import os
import re
import subprocess
import urllib.error
import urllib.request
import uuid
from pathlib import Path


TRANSCRIBE_ENDPOINT = "https://api.x.ai/v1/stt"
TRANSCRIBE_MODEL = "grok-voice-transcribe-2.0"
_BEARER = re.compile(rb"[A-Za-z0-9._~+/-]+=*")


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Neither the credential nor the upload should leave the fixed endpoint.
        return None


def _resolve_bearer() -> str:
    api_key = os.environ.get("XAI_API_KEY")
    if api_key is not None:
        if not api_key.isascii() or not _BEARER.fullmatch(api_key.encode("ascii")):
            raise RuntimeError("XAI_API_KEY is not a valid bearer token.")
        return api_key

    try:
        result = subprocess.run(
            ["pi", "auth", "print-bearer-token", "--provider", "xai", "--min-expiry", "2m"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            check=True, timeout=15,
        )
    except FileNotFoundError:
        raise RuntimeError("Pi is required for Grok OAuth. Install Pi or set XAI_API_KEY.") from None
    except subprocess.TimeoutExpired:
        raise RuntimeError("Pi timed out resolving Grok credentials.") from None
    except (OSError, subprocess.CalledProcessError):
        raise RuntimeError(
            "Pi could not resolve Grok OAuth. Sign in again with the xAI provider in Pi, "
            "or set XAI_API_KEY."
        ) from None

    bearer = result.stdout.removesuffix(b"\n").removesuffix(b"\r")
    if not _BEARER.fullmatch(bearer):
        raise RuntimeError("Pi returned an invalid Grok OAuth bearer.")
    return bearer.decode("ascii")


class GrokTranscriber:
    def transcribe(self, audio_path: Path) -> str:
        try:
            audio = audio_path.read_bytes()
        except OSError:
            raise RuntimeError("Could not read the WAV file for Grok transcription.") from None

        bearer = _resolve_bearer()
        boundary = f"codex-voice-{uuid.uuid4().hex}"
        # xAI requires the file to come last. Use a constant name rather than
        # exposing a local filename or trusting it as multipart header data.
        body = b"".join((
            (
                f"--{boundary}\r\n"
                'Content-Disposition: form-data; name="model"\r\n\r\n'
                f"{TRANSCRIBE_MODEL}\r\n"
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
        request.add_unredirected_header("Authorization", f"Bearer {bearer}")
        return self._send(request)

    @staticmethod
    def _send(request: urllib.request.Request) -> str:
        try:
            opener = urllib.request.build_opener(_NoRedirects())
            with opener.open(request, timeout=60) as response:
                payload = json.loads(response.read())
        except urllib.error.HTTPError as exc:
            with exc:
                status = exc.code
            if status in (401, 403):
                raise RuntimeError(
                    f"Grok transcription was denied (HTTP {status}). Check xAI credentials and Voice API access."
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
