#!/usr/bin/env python3

from __future__ import annotations

import argparse
import getpass
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import wave
import warnings
from dataclasses import asdict
from pathlib import Path

from credentials import MAX_API_KEY_BYTES, decode_api_key, remove_api_key, save_api_key
from insertion import insert_text, paste_command
from preferences import (
    MAX_VOCABULARY_BYTES, Provider, read_provider, read_vocabulary, save_provider, save_vocabulary,
)
from providers import auth_status, make_transcriber
from recording import CHANNELS, MAX_RECORDING_SECONDS, MIN_RECORDING_SECONDS, SAMPLE_RATE, Recordings, audio_duration


APP_NAME = "Holdword"


def notify(body: str, urgency: str = "low") -> None:
    command = shutil.which("notify-send")
    if command:
        try:
            subprocess.run([command, "-a", APP_NAME, "-u", urgency, APP_NAME, body],
                           check=True, timeout=3, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError) as exc:
            print(f"warning: notification unavailable: {exc}", file=sys.stderr)


def report_error(error: Exception) -> None:
    notify(str(error), urgency="critical")
    print(f"error: {error}", file=sys.stderr)


def recording_status(recordings: Recordings, panel: bool = False) -> dict:
    recording = recordings.status()
    state = recording.status if recording else "idle"
    if recording and state == "recording" and not recording.capture_alive:
        state = "ready"
    if not panel:
        return {**(asdict(recording) if recording else {}), "status": state}
    snapshot = {"status": state}
    try:
        snapshot["provider"] = read_provider()
    except (RuntimeError, OSError, ValueError) as exc:
        # A bad preference must not hide the cancel control or prevent repair.
        snapshot.update(provider=None, provider_error=str(exc))
    try:
        snapshot["vocabulary"] = "\n".join(read_vocabulary())
    except (OSError, ValueError) as exc:
        snapshot.update(vocabulary="", vocabulary_error=str(exc))
    return snapshot


def default_audio_source() -> str:
    override = os.environ.get("HOLDWORD_AUDIO_SOURCE")
    if override:
        return override
    pactl = shutil.which("pactl")
    if pactl:
        result = subprocess.run([pactl, "get-default-source"], capture_output=True, text=True, check=True, timeout=3)
        if result.stdout.strip():
            return result.stdout.strip()
    return "default"


def stop_recording(recordings: Recordings) -> int:
    recording = recordings.begin_transcription()
    if recording is None:
        return 0
    audio_path = Path(recording.audio_path)
    try:
        if not audio_path.exists():
            raise RuntimeError("The recorder produced no audio. Check your microphone source.")
        if audio_duration(audio_path) < MIN_RECORDING_SECONDS:
            recordings.deliver(recording, lambda: notify("Recording too short", urgency="normal"))
            return 0
        provider = read_provider()
        message = f"Transcribing with {provider.capitalize()}"
        if time.time() - recording.started_at >= MAX_RECORDING_SECONDS:
            message = f"Recording reached the five-minute limit. {message}"
        if not recordings.deliver(recording, lambda: notify(message)):
            return 0
        transcript = make_transcriber(provider).transcribe(audio_path).strip()
        if transcript:
            recordings.deliver(recording, lambda: insert_text(transcript))
        else:
            recordings.deliver(recording, lambda: notify(f"No speech detected by {provider.capitalize()}", urgency="normal"))
        return 0
    except (RuntimeError, OSError, ValueError, EOFError, wave.Error, subprocess.SubprocessError) as exc:
        # Cancellation also suppresses a late error from the abandoned request.
        return 1 if recordings.deliver(recording, lambda: report_error(exc)) else 0
    finally:
        recordings.finish(recording)


def probe(provider: Provider) -> int:
    required = ["pw-record", "timeout", "wl-copy"]
    dependencies = {name: bool(shutil.which(name)) for name in [*required, "hyprctl", "wtype", "codex", "notify-send", "pactl"]}
    print(json.dumps({
        "provider": provider, "dependencies": dependencies, "audio_source": default_audio_source(),
    }, indent=2))
    if not all(dependencies[name] for name in required):
        raise RuntimeError("One or more required dependencies are missing.")
    paste_command()
    transcriber = make_transcriber(provider)
    with tempfile.TemporaryDirectory(prefix="holdword-probe-") as directory:
        path = Path(directory) / "silence.wav"
        with wave.open(str(path), "wb") as audio:
            audio.setnchannels(CHANNELS)
            audio.setsampwidth(2)
            audio.setframerate(SAMPLE_RATE)
            audio.writeframes(b"\x00\x00" * int(SAMPLE_RATE * 0.3))
        transcript = transcriber.transcribe(path)
        print(json.dumps({"transcribe_probe": "ok", "probe_text_length": len(transcript)}, indent=2))
    return 0


def configure_api_key(provider: Provider, args: argparse.Namespace) -> int:
    label = provider.capitalize()
    if args.remove:
        remove_api_key(provider)
        print(f"Saved {label} API key removed.")
        return 0
    if args.stdin:
        if sys.stdin.isatty():
            raise RuntimeError(f"Run holdword {provider}-key to enter a key without echo.")
        key = decode_api_key(provider, sys.stdin.buffer.read(MAX_API_KEY_BYTES + 3))
    else:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", getpass.GetPassWarning)
                key = getpass.getpass(f"{label} API key: ")
        except (getpass.GetPassWarning, EOFError):
            raise RuntimeError(f"Run holdword {provider}-key in a terminal to enter a key without echo.") from None
        except KeyboardInterrupt:
            print(file=sys.stderr)
            return 130
    save_api_key(provider, key)
    print(f"{label} API key saved.")
    return 0


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="holdword", description="Push-to-talk dictation for Omarchy and Hyprland")
    subparsers = parser.add_subparsers(dest="command", required=True)
    for command in ("start", "stop", "cancel"):
        subparsers.add_parser(command)
    status_parser = subparsers.add_parser("status")
    status_parser.add_argument("--panel", action="store_true", help=argparse.SUPPRESS)
    provider_parser = subparsers.add_parser("provider", help="Show or change the default transcription provider")
    provider_parser.add_argument("name", type=Provider, choices=list(Provider), nargs="?")
    vocabulary_parser = subparsers.add_parser("vocabulary", help="Show or replace shared transcription vocabulary")
    vocabulary_parser.add_argument("--set", action="store_true", help="Replace vocabulary with UTF-8 text from standard input")
    for provider in (Provider.GEMINI, Provider.GROK):
        key_parser = subparsers.add_parser(f"{provider}-key", help=f"Save a {provider.capitalize()} API key without displaying it")
        key_input = key_parser.add_mutually_exclusive_group()
        key_input.add_argument("--stdin", action="store_true", help="Read the key from a pipe")
        key_input.add_argument("--remove", action="store_true", help="Remove the saved key")
        key_parser.set_defaults(key_provider=provider)
    auth_parser = subparsers.add_parser("auth-status", help="Check local provider credentials without sending audio")
    auth_parser.add_argument("name", type=Provider, choices=list(Provider))
    probe_parser = subparsers.add_parser("probe")
    transcribe_parser = subparsers.add_parser("transcribe-file")
    transcribe_parser.add_argument("path", type=Path)
    for subparser in (probe_parser, transcribe_parser):
        subparser.add_argument("--provider", type=Provider, choices=list(Provider), help="Override the saved provider")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        if args.command == "provider":
            if args.name is not None:
                save_provider(args.name)
            print(args.name or read_provider())
            return 0
        if args.command == "vocabulary":
            terms = save_vocabulary(sys.stdin.buffer.read(MAX_VOCABULARY_BYTES + 1)) if args.set else read_vocabulary()
            sys.stdout.buffer.write("".join(f"{term}\n" for term in terms).encode("utf-8"))
            return 0
        if args.command in {"gemini-key", "grok-key"}:
            return configure_api_key(args.key_provider, args)
        if args.command == "auth-status":
            print(auth_status(args.name))
            return 0
        if args.command == "probe":
            return probe(args.provider or read_provider())
        if args.command == "transcribe-file":
            transcriber = make_transcriber(args.provider or read_provider())
            print(transcriber.transcribe(args.path))
            return 0
        recordings = Recordings.for_session()
        if args.command == "start":
            if recordings.start(default_audio_source()):
                notify("Listening... release the hotkey to transcribe")
        elif args.command == "stop":
            return stop_recording(recordings)
        elif args.command == "cancel":
            if recordings.cancel():
                notify("Cancelled")
        elif args.command == "status":
            print(json.dumps(recording_status(recordings, args.panel), indent=2))
        return 0
    except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as exc:
        if (args.command == "status" and args.panel) or args.command in {"vocabulary", "gemini-key", "grok-key", "auth-status"}:
            print(f"error: {exc}", file=sys.stderr)
        else:
            report_error(exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
