# Holdword

Hold a key, speak, and release to paste. Pick Codex, Gemini, or Grok from the Omarchy bar.

<img src="preview.png" width="100%" alt="Holdword's provider picker and vocabulary field in the Omarchy bar">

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

**Mouse setup we recommend:** one thumb button for hold-to-talk and another for `Enter`. Dictate and send without taking your hand off the mouse.

## Providers

| Provider | Credentials |
| --- | --- |
| Codex | Codex CLI sign-in, then Pi's Codex sign-in. No API key needed. |
| Gemini | [Google AI Studio API key](https://aistudio.google.com/api-keys). |
| Grok | An explicit [xAI API key](https://console.x.ai/) takes precedence. Otherwise Holdword uses Grok Build, then Pi's xAI credential (`pi auth login xai`). |

Paste Gemini and xAI keys into the popup. Use the pencil to replace a saved key.

[Codex ships dictation](https://learn.chatgpt.com/docs/changelog?type=chatgpt-desktop-app). Holdword reuses it with your Codex sign-in, but the endpoint isn't a public API. Grok Build hasn't published support for third-party use of its dictation endpoint. Use that route with caution.

**Gemini billing:** Our free-tier limit is **25 requests per day**, one per recording. [Check your project's quota](https://aistudio.google.com/rate-limit). Paid Gemini 3.5 Transcribe is [about $0.005 per minute of audio](https://aistudio.google.com/docs/pricing#gemini-3.5-transcribe), or $0.30 per hour.

The Google AI Pro and Ultra plans that include Antigravity also offer eligible subscribers [Gemini API credits in AI Studio](https://aistudio.google.com/docs/google-ai-plans#claim-api-credits): $10/month on Pro, $40 or $100/month on Ultra, depending on the plan. New Prepay accounts require a $5 deposit to use the credits.

[Enabling billing](https://aistudio.google.com/docs/billing#setup-billing) moves the same key to paid rates with no free allowance or automatic fallback. Use separate projects and keys if you want both options. Google may use free-tier requests to improve its products.

## Dictation

Gemini Smart mode removes filler words and follows spoken corrections. For names or jargon, add one term per line under **Vocabulary**. Gemini and Grok’s xAI transcription route use the list. Unified Grok Build and Codex do not.

Audio goes to the provider selected at release. Recordings are capped at five minutes. Holdword clears temporary audio and keeps no local transcript history. The transcript replaces the clipboard.

On Quattro, Holdword uses Omarchy’s Universal Paste: `Ctrl+V` in apps and `Ctrl+Shift+V` in terminals. Other Hyprland systems default to `Ctrl+Shift+V`. Set `HOLDWORD_PASTE_SHORTCUT` to `ctrl+v` or `ctrl+shift+v` to force a shortcut.

## Other Hyprland systems

No widget required. Install Python 3.11+, PipeWire’s `pw-record`, GNU `timeout`, `wtype`, and `wl-copy`. `pactl` and `notify-send` are optional.

```bash
git clone https://github.com/IgorWarzocha/holdword.git
cd holdword
./scripts/install-omarchy.sh
```

Bind press to `holdword start` and release to `holdword stop`. The command in `~/.local/bin` uses that checkout. For API keys, set `GOOGLE_API_KEY` or `GEMINI_API_KEY` for Gemini, or `XAI_API_KEY` for Grok, in your session.

## Remove

Remove your hotkey and reload Hyprland. Saved settings and keys are in `~/.config/holdword/`. On Quattro, also remove the widget:

```bash
rm ~/.local/bin/holdword
omarchy plugin remove io.github.igorwarzocha.holdword
```

## Credit

Based on [Codex Voice](https://github.com/anthnykr/codex-voice) by [Anthony Kroeger](https://github.com/anthnykr). [MIT license](LICENSE)
