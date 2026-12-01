# Holdword

Hold a key, speak, and release to paste into the focused app. Holdword is built for Omarchy and Hyprland on Wayland. Choose Codex, Gemini, or Grok for transcription.

## Install on Omarchy Quattro

```bash
omarchy plugin add https://github.com/IgorWarzocha/holdword.git --enable
```

Click the Holdword microphone in the bar to switch transcription providers, see recording status, or cancel the current dictation. The picker saves your default without contacting the provider. Dictation uses that default when you release the hotkey.

To put the command on your PATH for the hotkey:

```bash
~/.config/omarchy/plugins/io.github.igorwarzocha.holdword/scripts/install-omarchy.sh
```

### Use without the bar widget

On Hyprland, you can also clone this repository and run the installer from that checkout:

```bash
./scripts/install-omarchy.sh
```

The installer writes `holdword` to `~/.local/bin`, which must be on your graphical session's PATH. Keep the source checkout in place. The installer does not edit your bindings, select a provider, or make a network request.

Recording and pasting require Python 3.11+, `pw-record`, GNU `timeout`, `wtype`, and `wl-copy`. `pactl` identifies the default microphone, and `notify-send` shows status and errors when available.

### Choose a provider

Choose from the bar or use `holdword provider` in a terminal. Configure credentials separately before dictating.

| Command | Credentials |
| --- | --- |
| `holdword provider codex` | The default. Uses your local Codex sign-in, then Pi's OpenAI Codex auth. Keep the Codex CLI installed for token refresh. Codex uses an internal endpoint that may change. |
| `holdword provider gemini` | Set `GEMINI_API_KEY` or `GOOGLE_API_KEY` in the environment. If both are set, `GOOGLE_API_KEY` wins. |
| `holdword provider grok` | Set `XAI_API_KEY`, or leave it unset to use Pi's xAI sign-in. Holdword asks Pi to resolve and refresh the bearer. |

Gemini uses [Gemini 3.5 Transcribe](https://aistudio.google.com/docs/transcribe). The same setup works on [free and paid tiers](https://ai.google.dev/gemini-api/docs/pricing/). Your key's Google project determines its quota and billing. Google may use free-tier requests to improve its products.

Grok uses the [xAI Speech-to-Text API](https://docs.x.ai/developers/model-capabilities/audio/speech-to-text). For Pi OAuth, run `pi auth login xai` if you are not signed in or refresh fails. A working sign-in does not establish Voice API access. If the request is denied, check access or use an xAI API key.

For hotkeys, set any API key in the graphical session's environment. A terminal-only export will not reach Hyprland. On UWSM, you can use a private file such as `~/.config/uwsm/env.d/holdword` with mode `0600` containing an `export` for the key, then log out and back in. Other programs in that session can inherit these variables. Keep keys out of the checkout and binding commands.

To check an endpoint before setting up the binding:

```bash
holdword probe
```

This sends generated silence to the selected provider. It can use quota or incur charges. Use `holdword probe --provider gemini` to test Gemini without changing your default.

### Bind hold-to-talk

On Omarchy Quattro, add this to `~/.config/hypr/bindings.lua`:

```lua
o.bind_hold("CTRL + M", "Start Holdword", "holdword start", "Transcribe Holdword recording", "holdword stop")
```

Use a free chord if `CTRL + M` is already bound. If migrating from Codex Voice, replace the old binding instead of leaving both active. Earlier installs wrote `~/.config/hypr/conf.d/codex-voice.conf`; remove its source and bindings if your config still loads it. After switching your bindings, the old `~/.local/bin/codex-voice` wrapper can be removed.

Reload with `hyprctl reload` and check `hyprctl configerrors`. On other Hyprland setups, map the key press to `holdword start` and the release to `holdword stop` using your version's binding syntax. No Omarchy shell plugin is required.

### Use and troubleshoot

Focus a text field, hold the key while you speak, then release. Holdword sends the recording to your selected provider. It pastes with `Ctrl+Shift+V` and leaves the transcript on the clipboard, replacing its previous contents. If automatic paste fails, paste manually. Set `CODEX_VOICE_PASTE_SHORTCUT=ctrl+v` for apps that need that shortcut.

- `holdword status` shows whether capture is active, ready to transcribe, or already transcribing.
- `holdword cancel` discards the active session. A new recording also supersedes a pending transcript.
- `holdword transcribe-file recording.wav` prints the transcript without pasting.
- `pactl list sources short` lists mic sources. Set `CODEX_VOICE_AUDIO_SOURCE` to override the default.

Recording is capped at five minutes. Holdword removes temporary audio after completion or cancellation and does not keep local transcript history.

### Remove

Cancel any active dictation, then remove your Holdword hotkey entries and reload Hyprland. If you ran the command installer, remove its wrapper:

```bash
rm ~/.local/bin/holdword
```

If you installed the bar widget:

```bash
omarchy plugin remove io.github.igorwarzocha.holdword
```

Your saved provider stays in `~/.config/holdword/provider` (or under `$XDG_CONFIG_HOME` if set). Remove that file if you want to reset the choice. Holdword does not manage provider credentials.

## macOS

The original menu bar app is still included and uses Codex only. It requires macOS 14+, Xcode, and a local Codex sign-in.

```bash
./scripts/install-local-app.sh
```

Open `~/Applications/CodexVoice.app` and grant Microphone and Accessibility access. Hold `Control+M` in a focused text field. The displayed app name is Holdword. The bundle identity and install path are unchanged so existing permissions can carry over.

[Original macOS demo](https://github.com/user-attachments/assets/ed182fc9-6cc2-4ef0-a2d8-344461a5719e)

## Tests

```bash
python3 -m unittest discover -s linux
```

The Linux tests do not contact providers, record from the microphone, or paste into running applications.

## Credit

Holdword grew out of [Codex Voice](https://github.com/anthnykr/codex-voice), the original macOS dictation app by [Anthony Kroeger](https://github.com/anthnykr). The original work remains in the Git history.

[MIT license](LICENSE)
