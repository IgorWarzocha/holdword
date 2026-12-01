import os
import shutil
import subprocess


UNIVERSAL_PASTE = ("dispatch", "o.universal_paste")


def paste_command() -> tuple[str, ...]:
    shortcut = os.environ.get("HOLDWORD_PASTE_SHORTCUT")
    if shortcut is None and os.environ.get("OMARCHY_PATH"):
        hyprctl = shutil.which("hyprctl")
        if not hyprctl:
            raise RuntimeError("Omarchy Universal Paste requires hyprctl.")
        return (hyprctl, *UNIVERSAL_PASTE)
    if shortcut is None:
        shortcut = "ctrl+shift+v"
    if shortcut not in {"ctrl+shift+v", "ctrl+v"}:
        raise RuntimeError("HOLDWORD_PASTE_SHORTCUT must be ctrl+shift+v or ctrl+v.")
    wtype = shutil.which("wtype")
    if not wtype:
        raise RuntimeError("The paste shortcut requires wtype.")
    modifiers = shortcut.split("+")[:-1]
    command = [wtype]
    for modifier in modifiers:
        command.extend(["-M", modifier])
    command.extend(["-k", "v"])
    for modifier in reversed(modifiers):
        command.extend(["-m", modifier])
    return tuple(command)


def insert_text(text: str) -> None:
    # Never type the transcript as key events: compositor bindings can consume
    # individual letters even when wtype reports success.
    wl_copy = shutil.which("wl-copy")
    if not wl_copy:
        raise RuntimeError("Transcript insertion requires wl-copy.")
    command = paste_command()

    try:
        subprocess.run(
            [wl_copy, "--type", "text/plain;charset=utf-8"],
            input=text.encode("utf-8"), check=True, timeout=5,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError("Could not copy transcript to the clipboard; nothing was pasted.") from exc

    # Leave the transcript available. Timed restoration races asynchronous paste
    # requests and can replace the transcript before the receiving app reads it.
    try:
        result = subprocess.run(command, check=True, timeout=5, capture_output=True, text=True)
        if command[1:] == UNIVERSAL_PASTE and result.stdout.strip() != "ok":
            raise RuntimeError("Paste failed. The transcript is on the clipboard; paste it manually.")
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError("Paste failed. The transcript is on the clipboard; paste it manually.") from exc
