import io
import json
import os
import tempfile
import time
import unittest
import wave
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

import codex_voice
from providers import Provider, provider_path
from recording import Recording, Recordings, process_identity


class DictationTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.store = Recordings(Path(directory.name))
        self.audio = self.store.directory / f"recording-{'a' * 32}.wav"
        with wave.open(str(self.audio), "wb") as audio:
            audio.setnchannels(1)
            audio.setsampwidth(2)
            audio.setframerate(16000)
            audio.writeframes(b"\x00\x00" * 16000)
        self.session = Recording("recording", 99999999, "1", str(self.audio), "test", time.time() - 1)
        with self.store.locked():
            self.store._save(self.session)
        self.transcriber = Mock()
        notifications = patch.object(codex_voice, "notify")
        self.notify = notifications.start()
        self.addCleanup(notifications.stop)

    @patch.object(codex_voice, "insert_text")
    def test_success_delivers_once_and_removes_audio_and_state(self, insert):
        self.transcriber.transcribe.return_value = " Correct café. "
        self.assertEqual(codex_voice.stop_recording(self.store, self.transcriber), 0)
        self.assertEqual(codex_voice.stop_recording(self.store, self.transcriber), 0)
        insert.assert_called_once_with("Correct café.")
        self.assertFalse(self.audio.exists())
        self.assertFalse(self.store.state_path.exists())

    @patch.object(codex_voice, "report_error")
    def test_network_failure_still_cleans_up(self, report):
        error = RuntimeError("network unavailable")
        self.transcriber.transcribe.side_effect = error
        self.assertEqual(codex_voice.stop_recording(self.store, self.transcriber), 1)
        report.assert_called_once_with(error)
        self.assertFalse(self.audio.exists())
        self.assertFalse(self.store.state_path.exists())

    @patch.object(codex_voice, "report_error")
    def test_invalid_audio_still_cleans_up_without_network(self, report):
        self.audio.write_bytes(b"broken WAV")
        self.assertEqual(codex_voice.stop_recording(self.store, self.transcriber), 1)
        report.assert_called_once()
        self.transcriber.transcribe.assert_not_called()
        self.assertFalse(self.audio.exists())
        self.assertFalse(self.store.state_path.exists())

    @patch.object(codex_voice, "insert_text")
    @patch.object(codex_voice, "make_transcriber")
    def test_stop_routes_audio_to_saved_provider(self, make_transcriber, insert):
        make_transcriber.return_value = self.transcriber
        self.transcriber.transcribe.return_value = "From Gemini"
        with patch.dict(os.environ, {
            "XDG_CONFIG_HOME": str(self.store.directory / "config"),
            "XDG_RUNTIME_DIR": str(self.store.directory.parent),
        }), patch.object(codex_voice, "Recordings", return_value=self.store), redirect_stdout(io.StringIO()):
            self.assertEqual(codex_voice.main(["provider", "gemini"]), 0)
            self.assertEqual(codex_voice.main(["stop"]), 0)
        make_transcriber.assert_called_once_with(Provider.GEMINI)
        self.transcriber.transcribe.assert_called_once_with(self.audio)
        insert.assert_called_once_with("From Gemini")

    @patch.object(codex_voice, "report_error")
    def test_bad_saved_provider_cleans_up_recording_without_fallback(self, report):
        with patch.dict(os.environ, {"XDG_CONFIG_HOME": str(self.store.directory / "config")}):
            path = provider_path()
            path.parent.mkdir(parents=True)
            path.write_text("unknown\n")
            self.assertEqual(codex_voice.stop_recording(self.store), 1)
            self.assertFalse(self.audio.exists())
            self.assertFalse(self.store.state_path.exists())
        self.assertIn("holdword provider codex", str(report.call_args.args[0]))

    @patch.object(codex_voice, "report_error")
    @patch.object(codex_voice, "insert_text")
    def test_cancel_during_request_drops_late_result_or_error_without_erasing_new_session(self, insert, report):
        new_audio = self.store.directory / f"recording-{'b' * 32}.wav"
        new_session = Recording("recording", os.getpid(), process_identity(os.getpid()), str(new_audio), "test", time.time())

        def cancelled_request(path):
            self.store.cancel()
            new_audio.write_bytes(b"new recording")
            with self.store.locked():
                self.store._save(new_session)
            if fail:
                raise RuntimeError("late ASR error")
            return "late transcript"

        for fail in (False, True):
            with self.subTest(fail=fail):
                with self.store.locked():
                    self.store._save(self.session)
                # The WAV was removed by the preceding iteration's finalizer.
                with wave.open(str(self.audio), "wb") as audio:
                    audio.setnchannels(1)
                    audio.setsampwidth(2)
                    audio.setframerate(16000)
                    audio.writeframes(b"\x00\x00" * 16000)
                self.transcriber.transcribe.side_effect = cancelled_request
                self.assertEqual(codex_voice.stop_recording(self.store, self.transcriber), 0)
                self.assertEqual(self.store.status(), new_session)
                self.assertEqual(new_audio.read_bytes(), b"new recording")
        insert.assert_not_called()
        report.assert_not_called()


class ProviderCommandTests(unittest.TestCase):
    @patch.object(codex_voice, "make_transcriber")
    def test_file_override_does_not_change_persistent_default(self, make_transcriber):
        make_transcriber.return_value.transcribe.return_value = "Test text"
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {"XDG_CONFIG_HOME": directory}):
            with redirect_stdout(io.StringIO()) as output:
                self.assertEqual(codex_voice.main(["provider"]), 0)
                self.assertEqual(codex_voice.main(["provider", "gemini"]), 0)
                self.assertEqual(codex_voice.main(["transcribe-file", "--provider", "grok", "sample.wav"]), 0)
                self.assertEqual(codex_voice.main(["provider"]), 0)
        self.assertEqual(output.getvalue().splitlines(), ["codex", "gemini", "Test text", "gemini"])
        make_transcriber.assert_called_once_with(Provider.GROK)
        make_transcriber.return_value.transcribe.assert_called_once_with(Path("sample.wav"))


class PanelStatusTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        environment = patch.dict(os.environ, {
            "XDG_CONFIG_HOME": self.directory.name,
            "XDG_RUNTIME_DIR": self.directory.name,
        })
        environment.start()
        self.addCleanup(environment.stop)

    def run_command(self, *args):
        with redirect_stdout(io.StringIO()) as output:
            self.assertEqual(codex_voice.main(list(args)), 0)
        return output.getvalue()

    def test_panel_and_cli_share_one_provider_preference(self):
        first = json.loads(self.run_command("status", "--panel"))
        self.assertEqual(first, {"status": "idle", "provider": "codex"})
        self.run_command("provider", "gemini")
        second = json.loads(self.run_command("status", "--panel"))
        self.assertEqual(second, {"status": "idle", "provider": "gemini"})
        self.assertEqual(json.loads(self.run_command("status")), {"status": "idle"})

    def test_panel_reports_bad_provider_without_disabling_recording_status(self):
        provider_path().parent.mkdir()
        provider_path().write_text("invalid\n")
        snapshot = json.loads(self.run_command("status", "--panel"))
        self.assertEqual(snapshot["status"], "idle")
        self.assertIsNone(snapshot["provider"])
        self.assertIn("Invalid provider", snapshot["provider_error"])
        self.run_command("provider", "grok")
        self.assertEqual(json.loads(self.run_command("status", "--panel")), {"status": "idle", "provider": "grok"})

    @patch.object(codex_voice, "notify")
    def test_failed_panel_poll_does_not_send_a_desktop_notification(self, notify):
        record_dir = Path(self.directory.name) / "codex-voice"
        record_dir.mkdir()
        (record_dir / "state.json").write_text("broken")
        with patch("sys.stderr", new_callable=io.StringIO) as errors:
            self.assertEqual(codex_voice.main(["status", "--panel"]), 1)
        self.assertIn("Invalid recording state", errors.getvalue())
        notify.assert_not_called()


if __name__ == "__main__":
    unittest.main()
