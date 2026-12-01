import base64
import io
import json
import os
import tempfile
import traceback
import unittest
import urllib.error
import wave
from pathlib import Path
from unittest.mock import patch

import gemini_transcription
from gemini_transcription import GeminiTranscriber


def text_response(text):
    return {
        "status": "completed",
        "steps": [{"type": "model_output", "content": [{"type": "text", "text": text}]}],
    }


class GeminiTranscriptionTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.audio = Path(directory.name) / "recording.wav"
        with wave.open(str(self.audio), "wb") as audio:
            audio.setparams((1, 2, 44_100, 0, "NONE", "not compressed"))
            audio.writeframes(b"\x00\x00" * 441)
        self.transcriber = GeminiTranscriber()
        self.enterContext(patch.dict(os.environ, {"GEMINI_API_KEY": "test-secret"}, clear=True))
        self.open_url = self.enterContext(patch.object(gemini_transcription.urllib.request, "urlopen"))

    def respond(self, payload):
        self.open_url.return_value = io.BytesIO(json.dumps(payload).encode("utf-8"))

    def test_unary_transcribe_request_and_raw_rest_response(self):
        self.respond({
            "id": "interactions/abc123xyz",
            "status": "completed",
            "steps": [
                {"type": "thought", "content": [{"type": "text", "text": "not part of the transcript"}]},
                {"type": "model_output", "content": [
                    {"type": "text", "text": " café", "annotations": [{"type": "word_info", "text": "café"}]},
                    {"type": "text", "text": " au lait\n"},
                ]},
            ],
        })
        self.assertEqual(self.transcriber.transcribe(self.audio), " café au lait\n")
        self.open_url.assert_called_once()
        request = self.open_url.call_args.args[0]
        self.assertEqual(request.method, "POST")
        self.assertEqual(request.full_url, "https://generativelanguage.googleapis.com/v1beta/interactions")
        self.assertEqual(request.get_header("Content-type"), "application/json")
        self.assertEqual(request.get_header("X-goog-api-key"), "test-secret")
        # Redirects must not forward the auth header to another host.
        self.assertNotIn("X-goog-api-key", request.headers)
        payload = json.loads(request.data)
        self.assertEqual(payload, {
            "model": "models/gemini-3.5-transcribe",
            "input": [{"type": "audio", "mime_type": "audio/wav",
                       "data": base64.b64encode(self.audio.read_bytes()).decode("ascii")}],
            "store": False,
        })
        self.assertGreater(self.open_url.call_args.kwargs["timeout"], 0)

    def test_key_precedence_fallback_and_explicit_empty_transcript(self):
        for environment, expected in (
            ({"GOOGLE_API_KEY": "google-test"}, "google-test"),
            ({"GOOGLE_API_KEY": "google-test", "GEMINI_API_KEY": "gemini-test"}, "google-test"),
            ({"GOOGLE_API_KEY": " ", "GEMINI_API_KEY": "gemini-test"}, "gemini-test"),
        ):
            with self.subTest(environment=environment), patch.dict(os.environ, environment, clear=True):
                self.respond(text_response(""))
                self.assertEqual(self.transcriber.transcribe(self.audio), "")
                self.assertEqual(self.open_url.call_args.args[0].get_header("X-goog-api-key"), expected)

    def test_missing_and_malformed_keys_do_not_send_audio(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "GEMINI_API_KEY or GOOGLE_API_KEY"):
                self.transcriber.transcribe(self.audio)
        with patch.dict(os.environ, {"GEMINI_API_KEY": "private\r\nInjected: true"}):
            with self.assertRaisesRegex(RuntimeError, "printable ASCII") as caught:
                self.transcriber.transcribe(self.audio)
            self.assertNotIn("private", str(caught.exception))
        self.open_url.assert_not_called()

    def test_unreadable_empty_and_oversized_audio_never_reach_provider(self):
        with patch.object(gemini_transcription, "MAX_INLINE_WAV_BYTES", 10):
            with self.assertRaisesRegex(RuntimeError, "inline audio size limit"):
                self.transcriber.transcribe(self.audio)
        self.audio.write_bytes(b"")
        with self.assertRaisesRegex(RuntimeError, "empty"):
            self.transcriber.transcribe(self.audio)
        self.audio.unlink()
        with self.assertRaisesRegex(RuntimeError, "Could not read audio file"):
            self.transcriber.transcribe(self.audio)
        self.open_url.assert_not_called()

    def test_non_completed_and_malformed_responses_never_become_transcripts(self):
        for payload, message in (
            ({"output_text": "SDK only"}, "missing a status"),
            (dict(text_response("truncated"), status="failed"), "did not complete"),
            (dict(text_response("truncated"), status="requires_continuation"), "did not complete"),
            ({"status": "completed", "steps": []}, "no transcript"),
            ({"status": "completed", "steps": [{"type": "model_output", "content": "bad"}]}, "invalid model output"),
            (text_response({"text": "wrong type"}), "invalid transcript"),
        ):
            with self.subTest(payload=payload):
                self.respond(payload)
                with self.assertRaisesRegex(RuntimeError, message):
                    self.transcriber.transcribe(self.audio)
        for body in (b"not JSON", b"\xff"):
            with self.subTest(body=body):
                self.open_url.return_value = io.BytesIO(body)
                with self.assertRaisesRegex(RuntimeError, "invalid JSON"):
                    self.transcriber.transcribe(self.audio)

    def test_http_and_network_errors_hide_provider_diagnostics(self):
        body = io.BytesIO(b"The request used test-secret")
        for error, expected in (
            (urllib.error.HTTPError("https://example.invalid", 403, "test-secret", {}, body), "HTTP 403"),
            (urllib.error.URLError("test-secret"), "Network error"),
            (TimeoutError("test-secret"), "Network error"),
        ):
            with self.subTest(expected=expected):
                self.open_url.side_effect = error
                with self.assertRaisesRegex(RuntimeError, expected) as caught:
                    self.transcriber.transcribe(self.audio)
                self.assertNotIn("test-secret", "".join(traceback.format_exception(caught.exception)))
        self.assertTrue(body.closed)


if __name__ == "__main__":
    unittest.main()
