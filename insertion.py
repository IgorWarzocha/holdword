import os
import shutil
import subprocess


NATIVE_PASTE_UNAVAILABLE = "Omarchy Universal Paste is unavailable"
NATIVE_PASTE = (
    "eval",
    '(function() local paste = o and o.universal_paste; '
    f'if type(paste) ~= "function" then error("{NATIVE_PASTE_UNAVAILABLE}", 0) end; '
    'paste() end)()',
)


def paste_command() -> tuple[str, ...]:
    shortcut = os.environ.get("HOLDWORD_PASTE_SHORTCUT")
    if shortcut is None and os.environ.get("OMARCHY_PATH"):
        hyprctl = shutil.which("hyprctl")
        if not hyprctl:
            raise RuntimeError("Omarchy Universal Paste requires hyprctl.")
        return (hyprctl, *NATIVE_PASTE)
    return shortcut_command(shortcut if shortcut is not None else "ctrl+shift+v")


def shortcut_command(shortcut: str) -> tuple[str, ...]:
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
        if command[1:] == NATIVE_PASTE:
            result = subprocess.run(command, timeout=5, capture_output=True, text=True)
            reply = result.stdout.strip()
            if result.returncode == 0 and reply == "ok":
                return
            # Older Quattro builds don't export the helper. Only fall back
            # when the guard proves it never sent a shortcut.
            if not result.returncode or reply != f"error: {NATIVE_PASTE_UNAVAILABLE}":
                raise RuntimeError("Paste failed. The transcript is on the clipboard; paste it manually.")
            command = shortcut_command("ctrl+shift+v")
        subprocess.run(command, check=True, timeout=5)
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError("Paste failed. The transcript is on the clipboard; paste it manually.") from exc
