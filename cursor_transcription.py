from __future__ import annotations

import http.client
import urllib.error
import urllib.request

from provider_http import open_response


TRANSCRIBE_ENDPOINT = "https://api2.cursor.sh/aiserver.v1.AiService/TranscribeAudio"
MAX_RESPONSE_BYTES = 256 * 1024


def transcribe_build_clip(audio: bytes, bearer: str) -> str:
    # TranscribeAudioRequest: field 1, length-delimited WAV bytes.
    request = urllib.request.Request(
        TRANSCRIBE_ENDPOINT, data=b"\x0a" + _varint(len(audio)) + audio, method="POST",
        headers={
            "Content-Type": "application/proto",
            "Connect-Protocol-Version": "1",
            "X-Cursor-Client-Type": "cli",
        },
    )
    request.add_unredirected_header("Authorization", f"Bearer {bearer}")
    try:
        with open_response(request) as response:
            if response.headers.get_content_type() != "application/proto":
                raise RuntimeError("Grok Build returned an unexpected response format.")
            payload = response.read(MAX_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as exc:
        with exc:
            status = exc.code
        if status == 401:
            raise RuntimeError("Grok Build rejected its sign-in. Sign in again in Grok Build.") from None
        if status == 403:
            raise RuntimeError("Grok Build denied dictation for this account or team.") from None
        raise RuntimeError(f"Grok Build transcription failed with HTTP {status}.") from None
    except (OSError, http.client.HTTPException):
        raise RuntimeError("Network error while contacting Grok Build dictation.") from None

    if len(payload) > MAX_RESPONSE_BYTES:
        raise RuntimeError("Grok Build returned a transcript that is too large.")
    try:
        return _transcript(payload)
    except ValueError:
        raise RuntimeError("Grok Build returned a malformed transcript.") from None


def _varint(number: int) -> bytes:
    encoded = bytearray()
    while number >= 128:
        encoded.append((number & 127) | 128)
        number >>= 7
    encoded.append(number)
    return bytes(encoded)


def _read_varint(data: bytes, offset: int) -> tuple[int, int]:
    value = 0
    for shift in range(0, 64, 7):
        if offset == len(data):
            break
        byte = data[offset]
        offset += 1
        if shift == 63 and byte > 1:
            break
        value |= (byte & 127) << shift
        if byte < 128:
            return value, offset
    raise ValueError("Invalid protobuf varint.")


def _transcript(data: bytes) -> str:
    # Response field 1 is text. Skip timing and other fields without exposing them.
    text = ""
    offset = 0
    while offset < len(data):
        tag, offset = _read_varint(data, offset)
        field, wire = tag >> 3, tag & 7
        if field == 0 or (field == 1 and wire != 2):
            raise ValueError("Invalid protobuf field.")
        if wire == 0:
            _, offset = _read_varint(data, offset)
        elif wire in (1, 5):
            offset += 8 if wire == 1 else 4
        elif wire == 2:
            size, offset = _read_varint(data, offset)
            end = offset + size
            if end > len(data):
                raise ValueError("Truncated protobuf field.")
            if field == 1:
                text = data[offset:end].decode("utf-8")
            offset = end
        else:
            raise ValueError("Unsupported protobuf wire type.")
    if offset != len(data):
        raise ValueError("Truncated protobuf field.")
    return text
