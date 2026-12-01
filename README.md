# Holdword

Hold a key, speak, and release to paste into the focused app. Choose Codex, Gemini, or Grok from the Omarchy bar.

## Install on Omarchy Quattro

The bar widget requires Omarchy Quattro. A standard installation already includes the recording and clipboard tools. You need a microphone and credentials for one transcription provider.

```bash
omarchy plugin add https://github.com/IgorWarzocha/holdword.git --enable
~/.config/omarchy/plugins/io.github.igorwarzocha.holdword/scripts/install-omarchy.sh
```

The second command makes `holdword` available to your hotkey. If you installed an earlier version, rerun that command once after updating. Your hotkey and saved provider stay the same.

## Choose a provider

Click the Holdword microphone in the bar. It shows your selected provider and recording status, and lets you cancel a dictation. You can also switch providers from a terminal. Changing the selection does not send audio or use quota.

| Command | Credentials |
| --- | --- |
| `holdword provider codex` | The default. Uses your Codex CLI sign-in, or Pi's Codex sign-in if the CLI sign-in is missing. No API key needed. Codex uses an internal endpoint that may change. |
| `holdword provider gemini` | Get an [API key from Google AI Studio](https://aistudio.google.com/api-keys). |
| `holdword provider grok` | Use your Grok Build sign-in, Pi's xAI credential, or an [xAI API key](https://console.x.ai/). |

Select Gemini or Grok in the popup, paste the key into the masked field, and click the checkmark. To replace a saved key, click the pencil beside the credential status. The popup checks for local credentials without sending audio. “API key saved” or “Sign-in found” does not guarantee access to the provider's transcription API.

Gemini uses [Gemini 3.5 Transcribe](https://aistudio.google.com/docs/transcribe), which is available on both [free and paid tiers](https://aistudio.google.com/docs/pricing#gemini-3.5-transcribe). Google may use free-tier requests to improve its products.

**To stay on the free tier**, create a separate AI Studio project for dictation and leave billing disabled. Use a key from that project in Holdword. If you [enable billing](https://aistudio.google.com/docs/billing#setup-billing) on that project later, the same key starts using paid rates. It does not use a free allowance first. If prepaid credits run out, requests stop rather than falling back to free. To keep both options, use separate projects and keys for free and paid usage.

Gemini runs in Smart mode: it drops fillers, handles spoken corrections, and formats the text as it transcribes. Spoken editing instructions can change the result.

Without the widget, use `holdword gemini-key` or `holdword grok-key` to paste into a hidden terminal prompt. Add `--remove` to delete a saved key. Saved keys work immediately. A key set in your environment takes precedence and must be updated there. If both Gemini variables are set, `GOOGLE_API_KEY` wins over `GEMINI_API_KEY`.

Grok uses an explicit key if you set one. Otherwise, Holdword prefers a single usable Grok Build sign-in, then falls back to Pi's xAI credential. A unified Grok Build sign-in uses Build's dictation service. Pi, API keys, and xAI-issued Build sign-ins use the [xAI Speech-to-Text API](https://docs.x.ai/developers/model-capabilities/audio/speech-to-text). Grok Build manages its own sign-in and renewal. To sign in through Pi, run `pi auth login xai`.

If you use an environment variable for a key, it must be in the graphical session's environment for the hotkey to see it. A terminal-only export is not enough. On UWSM, you can put the export in a private file such as `~/.config/uwsm/env.d/holdword` with mode `0600`, then log out and back in. Other programs in the session can inherit these variables. Keep keys out of the checkout and binding commands.

## Add vocabulary

Open the Holdword popup, enter one name, word, or phrase per line under **Vocabulary**, then click the checkmark to save. Add spellings such as `Howaboua` or `Omarchy Quattro`. The list can hold 100 terms of up to 50 characters each.

Gemini and Grok's xAI Speech-to-Text API receive the same saved list. It helps them recognise those terms, but does not force them into the transcript. Codex and the unified Grok Build dictation service ignore it. To replace the list from a terminal, run `holdword vocabulary --set < words.txt`.

## Bind hold-to-talk

On Quattro, add this to `~/.config/hypr/bindings.lua`:

```lua
o.bind_hold("CTRL + M", "Start Holdword", "holdword start", "Transcribe Holdword recording", "holdword stop")
```

Use a free chord if `CTRL + M` is already bound. Holdword leaves Omarchy's default dictation settings alone. If you already have a Codex Voice shortcut, replace it rather than binding both to the same key.

Run `hyprctl reload`. If the shortcut doesn't work, check `hyprctl configerrors`.

## Dictate

Focus a text field, hold the hotkey while you speak, then release. Holdword sends the audio to the provider selected at release and pastes the transcript. It leaves the transcript on the clipboard, replacing what was there. If automatic paste fails, paste manually. Set `CODEX_VOICE_PASTE_SHORTCUT=ctrl+v` for apps that need that shortcut.

Recordings are capped at five minutes. Holdword removes temporary audio after dictation or cancellation and keeps no local transcript history.

- `holdword status` shows whether capture is active, ready to transcribe, or already transcribing.
- `holdword cancel` discards the active session. A new recording also supersedes a pending transcript.
- `holdword probe` sends generated silence to check the selected provider. It can use quota or incur charges. Add `--provider gemini` to check Gemini without changing your selection.
- `pactl list sources short` lists mic sources. Set `CODEX_VOICE_AUDIO_SOURCE` to override the default.

## Other Hyprland systems

The command works without the Omarchy widget. You need Hyprland on Wayland, Python 3.11+, PipeWire's `pw-record`, GNU `timeout`, `wtype`, and `wl-copy`. `pactl` and `notify-send` are optional.

```bash
git clone https://github.com/IgorWarzocha/holdword.git
cd holdword
./scripts/install-omarchy.sh
```

Keep the checkout in place and include `~/.local/bin` on your graphical session's PATH. Bind the key press to `holdword start` and its release to `holdword stop`. Use `holdword provider` to see your selection.

## Remove

Cancel any active dictation. To delete saved keys, run `holdword gemini-key --remove` or `holdword grok-key --remove`. Then remove your Holdword hotkey entries and reload Hyprland. If you ran the command installer, remove its wrapper:

```bash
rm ~/.local/bin/holdword
```

If you installed the bar widget:

```bash
omarchy plugin remove io.github.igorwarzocha.holdword
```

Your saved provider and vocabulary stay in `~/.config/holdword/` (or under `$XDG_CONFIG_HOME` if set). Remove the `provider` or `vocabulary` file to reset that preference.

## Credit

Holdword grew out of [Codex Voice](https://github.com/anthnykr/codex-voice), the original macOS dictation app by [Anthony Kroeger](https://github.com/anthnykr). The original work remains in the Git history.

[MIT license](LICENSE)
