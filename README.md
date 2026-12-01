# Holdword

Hold a key, speak, and release to paste. Pick Codex, Gemini, or Grok from the Omarchy bar.

## Install

The widget requires Omarchy Quattro. Its standard install includes the recording and clipboard tools.

```bash
omarchy plugin add https://github.com/IgorWarzocha/holdword.git --enable
~/.config/omarchy/plugins/io.github.igorwarzocha.holdword/scripts/install-omarchy.sh
```

Add a hold binding to `~/.config/hypr/bindings.lua` and run `hyprctl reload`:

```lua
o.bind_hold("CTRL + M", "Start Holdword", "holdword start", "Transcribe Holdword recording", "holdword stop")
```

## Providers

| Provider | Credentials |
| --- | --- |
| Codex | Codex CLI sign-in, then Pi's Codex sign-in. No API key needed. |
| Gemini | [Google AI Studio API key](https://aistudio.google.com/api-keys). |
| Grok | An explicit [xAI API key](https://console.x.ai/) takes precedence. Otherwise Holdword uses Grok Build, then Pi's xAI credential (`pi auth login xai`). |

Paste Gemini and xAI keys into the popup. Use the pencil to replace a saved key. Without the widget, use `holdword gemini-key` or `holdword grok-key`. Session keys override saved keys: `GOOGLE_API_KEY` before `GEMINI_API_KEY` for Gemini, `XAI_API_KEY` for Grok.

**Gemini billing:** Keep a dedicated AI Studio project with billing off to stay on the [free tier](https://aistudio.google.com/docs/pricing#gemini-3.5-transcribe). [Enabling billing](https://aistudio.google.com/docs/billing#setup-billing) moves the same key to paid rates. There’s no free allowance first or automatic fallback when credits run out. Use separate projects and keys if you want both options. Google may use free-tier requests to improve its products.

## Dictation

Gemini Smart mode removes filler words and follows spoken corrections. For names or jargon, add one term per line under **Vocabulary**. Gemini and Grok’s xAI transcription route use the list. Unified Grok Build and Codex do not.

Audio goes to the provider selected at release. Recordings are capped at five minutes. Holdword clears temporary audio and keeps no local transcript history. The transcript replaces the clipboard. Set `CODEX_VOICE_PASTE_SHORTCUT=ctrl+v` if your app needs that paste shortcut.

## Other Hyprland systems

No widget required. Install Python 3.11+, PipeWire’s `pw-record`, GNU `timeout`, `wtype`, and `wl-copy`. `pactl` and `notify-send` are optional.

```bash
git clone https://github.com/IgorWarzocha/holdword.git
cd holdword
./scripts/install-omarchy.sh
```

Bind press to `holdword start` and release to `holdword stop`. The command in `~/.local/bin` uses that checkout.

## Remove

Remove your hotkey and reload Hyprland. To delete saved keys, run `holdword gemini-key --remove` or `holdword grok-key --remove` before deleting the command. On Quattro, also remove the widget:

```bash
rm ~/.local/bin/holdword
omarchy plugin remove io.github.igorwarzocha.holdword
```

## Credit

Based on [Codex Voice](https://github.com/anthnykr/codex-voice) by [Anthony Kroeger](https://github.com/anthnykr). [MIT license](LICENSE)
