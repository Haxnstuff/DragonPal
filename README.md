# DragonPal

A little AI dragon that lives on your screen (Android, Windows, and Linux).

## What it can do

- Roams your screen: floats on top of everything, breathes, and wanders around on its own if you let it.
- Talks: tap or click the dragon to chat, and optionally hear replies spoken out loud.
- Sees your screen: look at what is on screen and comment on it using any vision model.
- Reacts to text you highlight or copy: explains, defines, or rewrites selected text (skips passwords and secret tokens).
- Has a mood: talk about harming dragons (even in D&D or a game) and it turns grumpy until you apologize or explain.
- Remembers you: rolling memory plus mood persisted locally.

## Supported AI backends

DragonPal works with whichever backend you prefer:

1. **Free open-weight models (no paid plan needed)**
   - **OpenRouter (`openrouter_free`)**: free account ($0) with `openrouter/free`, Gemma 4 `:free`, NVIDIA Nemotron `:free`, and more. Click **Refresh models** for the live `:free` list.
   - **Groq** and **Hugging Face Inference Router**: fast free-tier open-weight models (`llama-3.3-70b-versatile`, `openai/gpt-oss-120b`, `google/gemma-4-31B-it`, `Qwen/Qwen4-35B-A3B`).
2. **API keys**
   - **OpenAI** (modern `max_completion_tokens` + reasoning/GPT-6 models)
   - **Anthropic Claude** (native `/v1/messages` chat + vision)
   - **Google Gemini** (OpenAI-compatible AI Studio endpoint, free tier available)
   - **OpenRouter** (all models with `$` / `FREE` indicators)
   - **DeepSeek** (`deepseek-flash` supports text + vision; `deepseek-v4-pro`) and **Together AI**
3. **OpenAI & Claude Subscriptions (Desktop CLI + Android Bridge)**
   - **On Windows / Linux**: pick **OpenAI Subscription (Codex CLI)** (`codex login`) or **Claude Subscription (Claude Code CLI)** (`claude auth login`). DragonPal uses your logged-in ChatGPT Plus/Pro or Claude Pro/Max subscription directly with zero API key.
   - **On Android**: enable the **Subscription Bridge** inside DragonPal Desktop (check **Allow LAN (for Android)**), then point Android's **OpenAI Subscription (Bridge / Termux)** or **Claude Subscription (Bridge / Token)** to the displayed `http://<PC-IP>:8765/v1` URL and paste the bridge token into API key. Or run the standalone bridge:
     ```bash
     cd windows
     python -m dragonpal.bridge --host 0.0.0.0 --port 8765 --token YOUR_SECRET_TOKEN
     ```
4. **Local models (100% offline / private)**
   - **Ollama** (`http://localhost:11434/v1`), **LM Studio** (`http://localhost:1234/v1`), and **Local Server** (`llama.cpp`, `vLLM`, `LocalAI`, or Termux servers). Private LAN and Tailscale URLs require no API key.

## Android Install & Setup

1. Download `DragonPal.apk` from this repo (or GitHub Actions artifacts) onto your Android device and install it.
2. Open **Dragon Pal**, pick a provider, enter an API key (if required for cloud providers), optionally tap **Refresh**, then **Save** and **Test connection**.
3. Tap **Start dragon overlay** and grant the overlay permission.
4. Optional permissions: **Enable screen viewing** (for the dragon eye button) and **Enable text helper (accessibility)** (for highlight reactions).

## Desktop (Windows & Linux)

Run from source with Python 3.10+ (requires Tkinter; optional `pillow`, `mss`, and `pyttsx3`):

```bash
cd windows
pip install -r requirements.txt
python run.py
```

Or build a Windows executable with `windows\build_exe.bat`.

## Build Android APK from source

No Gradle required. Install Android SDK platform 34 and build-tools (`aapt2`, `d8`, `zipalign`, `apksigner`), plus JDK 8+ and Python 3:

```bash
python build_apk.py
```

Or on Linux/Termux with `ANDROID_JAR` or `./sdk` configured:

```bash
./build.sh
```

## Testing

```bash
python windows/tests/test_logic.py
```

## Privacy & Security

- Keys, tokens, and conversation memory are stored locally on your machine/device (`~/.dragonpal/state.json` on desktop, private `SharedPreferences` with `allowBackup="false"` on Android).
- Clipboard and accessibility watchers skip password fields and API-key/token-looking strings, and opt-in clipboard/typed reactions default to off.
