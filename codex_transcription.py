from __future__ import annotations

import http.client
import json
import os
import selectors
import subprocess
import time
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Literal

from pi_auth import oauth_bearer
from provider_http import read_response


APP_VERSION = "0.2.0"
TRANSCRIBE_ENDPOINT = "https://chatgpt.com/backend-api/transcribe"
REFRESH_TIMEOUT_SECONDS = 8.0


@dataclass(frozen=True)
class Credentials:
    access_token: str = field(repr=False)
    account_id: str
    source: Literal["codex", "pi"]


class CodexAuthError(RuntimeError):
    """A local sign-in file exists but could not be used."""


class CodexTranscriber:
    def __init__(self, auth_paths: tuple[Path, ...], codex_cli_path: str | None):
        self.auth_paths = auth_paths
        self.codex_cli_path = codex_cli_path

    def read_credentials(self, selected_source: Literal["codex", "pi"] | None = None) -> Credentials:
        problem: Path | None = None
        for auth_path in self.auth_paths:
            try:
                data = json.loads(auth_path.read_text(encoding="utf-8"))
            except FileNotFoundError:
                continue
            except (OSError, UnicodeError, json.JSONDecodeError):
                problem = auth_path
                continue
            if not isinstance(data, dict):
                problem = auth_path
                continue
            for source, section, token_field, account_field in (
                ("codex", "tokens", "access_token", "account_id"),
                ("pi", "openai-codex", "access", "accountId"),
            ):
                if selected_source is not None and source != selected_source:
                    continue
                tokens = data.get(section)
                if tokens is None:
                    continue
                if not isinstance(tokens, dict):
                    problem = auth_path
                    continue
                access_token, account_id = tokens.get(token_field), tokens.get(account_field)
                if all(isinstance(value, str) and value and all(33 <= ord(char) <= 126 for char in value)
                       for value in (access_token, account_id)):
                    return Credentials(access_token, account_id, source)
                problem = auth_path
        if problem is not None:
            raise CodexAuthError(f"Could not use Codex credentials in {problem}. Run codex login or pi auth login openai-codex.")
        raise RuntimeError("No Codex sign-in. Run codex login or pi auth login openai-codex.")

    def transcribe(self, audio_path: Path) -> str:
        credentials = self.read_credentials()
        try:
            return self._perform_transcription(audio_path, credentials)
        except PermissionError:
            credentials = self._refresh_credentials(credentials)
        try:
            return self._perform_transcription(audio_path, credentials)
        except PermissionError as exc:
            raise RuntimeError("Codex sign-in was rejected. Run codex login or pi auth login openai-codex.") from exc

    def _refresh_credentials(self, credentials: Credentials) -> Credentials:
        if credentials.source == "pi":
            bearer = oauth_bearer("openai-codex")
            return replace(self.read_credentials("pi"), access_token=bearer)
        if not self.codex_cli_path:
            raise RuntimeError("Codex CLI not found for auth refresh.")
        try:
            with subprocess.Popen(
                [self.codex_cli_path, "app-server", "--listen", "stdio://"],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            ) as process:
                try:
                    self._refresh_session(process)
                finally:
                    # The app-server stays alive after it answers the refresh request.
                    process.kill()
                    process.wait()
        except OSError as exc:
            raise RuntimeError(f"Could not refresh Codex auth: {exc}") from exc
        return self.read_credentials()

    @staticmethod
    def _refresh_session(process: subprocess.Popen) -> None:
        assert process.stdin is not None and process.stdout is not None
        initialize = {
            "id": 1, "method": "initialize",
            "params": {
                "clientInfo": {"name": "codex-voice-linux", "version": APP_VERSION},
                "capabilities": {"experimentalApi": True, "optOutNotificationMethods": []},
            },
        }
        deadline = time.monotonic() + REFRESH_TIMEOUT_SECONDS
        pending = (json.dumps(initialize) + "\n").encode()
        output = b""
        expected_id = 1
        with selectors.DefaultSelector() as selector:
            # Nonblocking IO keeps partial responses and stalled writes bounded.
            for stream in (process.stdin, process.stdout):
                os.set_blocking(stream.fileno(), False)
            selector.register(process.stdin, selectors.EVENT_WRITE)
            selector.register(process.stdout, selectors.EVENT_READ)
            while time.monotonic() < deadline:
                for key, _ in selector.select(max(0, deadline - time.monotonic())):
                    if key.fileobj is process.stdin:
                        pending = pending[os.write(key.fd, pending):]
                        if not pending:
                            selector.unregister(process.stdin)
                        continue
                    chunk = os.read(key.fd, 65536)
                    if not chunk:
                        raise RuntimeError("Codex CLI closed before confirming auth refresh.")
                    output += chunk
                    if len(output) > 1_048_576:
                        raise RuntimeError("Codex CLI auth response is too large.")
                    while b"\n" in output:
                        line, output = output.split(b"\n", 1)
                        try:
                            payload = json.loads(line)
                        except (ValueError, UnicodeError):
                            continue
                        if not isinstance(payload, dict) or payload.get("id") != expected_id:
                            continue
                        if "error" in payload or not isinstance(payload.get("result"), dict):
                            raise RuntimeError("Codex CLI rejected auth refresh.")
                        if expected_id == 2:
                            return
                        expected_id = 2
                        pending = (
                            json.dumps({"method": "initialized"}) + "\n"
                            + json.dumps({"id": 2, "method": "account/read", "params": {"refreshToken": True}}) + "\n"
                        ).encode()
                        selector.register(process.stdin, selectors.EVENT_WRITE)
        raise RuntimeError("Codex CLI auth refresh timed out.")

    @staticmethod
    def _perform_transcription(audio_path: Path, credentials: Credentials) -> str:
        boundary = f"holdword-{uuid.uuid4().hex}"
        try:
            audio = audio_path.read_bytes()
        except OSError as exc:
            raise RuntimeError(f"Could not read audio file {audio_path}: {exc}") from exc
        body = (
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="file"; filename="recording.wav"\r\n'
            "Content-Type: audio/wav\r\n\r\n"
        ).encode() + audio + f"\r\n--{boundary}--\r\n".encode()
        request = urllib.request.Request(
            TRANSCRIBE_ENDPOINT, data=body, method="POST",
            headers={
                "originator": "Codex Desktop",
                "User-Agent": f"Codex Voice Linux/{APP_VERSION}",
                "Accept": "application/json",
                "Content-Type": f"multipart/form-data; boundary={boundary}",
            },
        )
        request.add_unredirected_header("Authorization", f"Bearer {credentials.access_token}")
        request.add_unredirected_header("ChatGPT-Account-Id", credentials.account_id)
        try:
            payload = read_response(request)
        except urllib.error.HTTPError as exc:
            with exc:
                status = exc.code
            if status == 401:
                raise PermissionError("unauthorized") from None
            raise RuntimeError(f"Codex transcription failed with HTTP {status}.") from None
        except (OSError, http.client.HTTPException):
            raise RuntimeError("Network error while transcribing with Codex.") from None
        except ValueError:
            raise RuntimeError("Codex transcription returned invalid JSON.") from None
        if not isinstance(payload, dict) or not isinstance(payload.get("text"), str):
            raise RuntimeError("Transcription response must contain a text string.")
        return payload["text"]
