import io
import json
import subprocess
import tempfile
import threading
import unittest
import urllib.error
import wave
from email import policy
from email.parser import BytesParser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

import grok_transcription
from grok_transcription import GrokTranscriber


class GrokTranscriptionTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        # A hostile basename must not escape the multipart headers or be uploaded.
        self.audio_path = Path(directory.name) / 'private"\nfield.wav'
        with wave.open(str(self.audio_path), "wb") as audio:
            audio.setnchannels(1)
            audio.setsampwidth(2)
            audio.setframerate(44_100)
            audio.writeframes(b"\0\0" * 4410)
        self.transcriber = GrokTranscriber()
        self.enterContext(patch.dict("os.environ", {}, clear=True))
        self.build_opener = self.enterContext(patch.object(grok_transcription.urllib.request, "build_opener"))
        self.open = self.build_opener.return_value.open

    def reply(self, payload):
        self.open.return_value = io.BytesIO(json.dumps(payload).encode())

    def test_key_uploads_only_the_documented_fields_and_preserves_transcript(self):
        self.reply({"text": " café\n", "language": "fr"})
        with patch.dict("os.environ", {"XAI_API_KEY": "xai-test"}), patch.object(grok_transcription.subprocess, "run") as pi:
            self.assertEqual(self.transcriber.transcribe(self.audio_path), " café\n")
        pi.assert_not_called()
        request = self.open.call_args.args[0]
        self.assertEqual(request.full_url, "https://api.x.ai/v1/stt")
        self.assertEqual(request.method, "POST")
        self.assertEqual(request.get_header("Authorization"), "Bearer xai-test")
        mime_headers = f"Content-Type: {request.get_header('Content-type')}\r\n\r\n".encode()
        form = BytesParser(policy=policy.default).parsebytes(mime_headers + request.data)
        parts = list(form.iter_parts())
        self.assertEqual([p.get_param("name", header="Content-Disposition") for p in parts], ["model", "file"])
        self.assertEqual(parts[0].get_payload(), "grok-voice-transcribe-2.0")
        self.assertEqual(parts[1].get_filename(), "recording.wav")
        self.assertEqual(parts[1].get_content_type(), "audio/wav")
        self.assertEqual(parts[1].get_payload(decode=True), self.audio_path.read_bytes())
        self.assertEqual(self.open.call_args.kwargs["timeout"], 60)

    def test_uses_pi_oauth_resolver_without_requesting_api_key_or_login(self):
        self.reply({"text": ""})
        with patch.object(grok_transcription.subprocess, "run", return_value=subprocess.CompletedProcess(
            [], 0, stdout=b"pi-oauth.test\n"
        )) as pi:
            self.assertEqual(self.transcriber.transcribe(self.audio_path), "")
        self.assertEqual(self.open.call_args.args[0].get_header("Authorization"), "Bearer pi-oauth.test")
        self.assertEqual(pi.call_args.args[0][:5], ["pi", "auth", "print-bearer-token", "--provider", "xai"])
        self.assertEqual(pi.call_args.kwargs["stdin"], subprocess.DEVNULL)
        self.assertEqual(pi.call_args.kwargs["stderr"], subprocess.DEVNULL)

    def test_invalid_or_failed_auth_does_not_upload_or_report_provider_output(self):
        secret = "fixture-secret"
        for outcome, message in [
            (subprocess.CalledProcessError(1, ["pi"], output=secret), "could not resolve"),
            (subprocess.TimeoutExpired(["pi"], 15, output=secret), "timed out"),
            (FileNotFoundError(secret), "Pi is required"),
            (subprocess.CompletedProcess([], 0, stdout=f"{secret}\nextra\n".encode()), "invalid Grok OAuth"),
        ]:
            failed = isinstance(outcome, Exception)
            with self.subTest(message=message), patch.object(
                grok_transcription.subprocess, "run",
                side_effect=outcome if failed else None, return_value=None if failed else outcome,
            ):
                with self.assertRaisesRegex(RuntimeError, message) as error:
                    self.transcriber.transcribe(self.audio_path)
                self.assertNotIn(secret, str(error.exception))
                self.assertIsNone(error.exception.__cause__)

        with patch.dict("os.environ", {"XAI_API_KEY": f"{secret}\nInjection"}), patch.object(
            grok_transcription.subprocess, "run"
        ) as pi:
            with self.assertRaisesRegex(RuntimeError, "XAI_API_KEY is not a valid") as error:
                self.transcriber.transcribe(self.audio_path)
            self.assertNotIn(secret, str(error.exception))
            pi.assert_not_called()
        self.open.assert_not_called()

    def test_http_errors_report_status_without_body_and_do_not_retry(self):
        with patch.dict("os.environ", {"XAI_API_KEY": "fixture-secret"}):
            for code in (401, 403, 429, 503):
                with self.subTest(code=code):
                    self.open.reset_mock()
                    stream = io.BytesIO(b"fixture-secret")
                    self.open.side_effect = urllib.error.HTTPError(
                        "https://api.x.ai/v1/stt", code, "fixture-secret", {}, stream,
                    )
                    with self.assertRaisesRegex(RuntimeError, f"HTTP {code}") as error:
                        self.transcriber.transcribe(self.audio_path)
                    self.assertNotIn("fixture-secret", str(error.exception))
                    self.assertIsNone(error.exception.__cause__)
                    self.assertTrue(stream.closed)
                    self.open.assert_called_once()

    def test_invalid_responses_do_not_become_transcripts(self):
        with patch.dict("os.environ", {"XAI_API_KEY": "xai-test"}):
            for payload in ([], {}, {"text": None}, {"text": 7}):
                with self.subTest(payload=payload):
                    self.reply(payload)
                    with self.assertRaisesRegex(RuntimeError, "text string"):
                        self.transcriber.transcribe(self.audio_path)
            self.open.return_value = io.BytesIO(b"not JSON")
            with self.assertRaisesRegex(RuntimeError, "invalid JSON"):
                self.transcriber.transcribe(self.audio_path)


class GrokRedirectTests(unittest.TestCase):
    def test_http_redirect_does_not_send_a_second_request(self):
        paths = []

        class Redirector(BaseHTTPRequestHandler):
            def do_POST(self):
                paths.append(self.path)
                self.rfile.read(int(self.headers["Content-Length"]))
                self.send_response(302)
                self.send_header("Location", "/do-not-follow")
                self.end_headers()

            def do_GET(self):
                paths.append(self.path)
                self.send_error(404)

            def log_message(self, *_args):
                pass

        with tempfile.TemporaryDirectory() as directory, HTTPServer(("127.0.0.1", 0), Redirector) as server:
            audio = Path(directory) / "recording.wav"
            audio.write_bytes(b"fixture")
            worker = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
            worker.start()
            try:
                endpoint = f"http://127.0.0.1:{server.server_port}/stt"
                with patch.dict("os.environ", {"XAI_API_KEY": "xai-test"}, clear=True), patch.object(
                    grok_transcription, "TRANSCRIBE_ENDPOINT", endpoint
                ):
                    with self.assertRaisesRegex(RuntimeError, "refused an unexpected redirect"):
                        GrokTranscriber().transcribe(audio)
                self.assertEqual(paths, ["/stt"])
            finally:
                server.shutdown()
                worker.join()


if __name__ == "__main__":
    unittest.main()
