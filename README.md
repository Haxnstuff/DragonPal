# DragonPal for Android

A floating AI dragon companion for Android. It lives on top of your apps, breathes and roams across the screen, chats with voice output, views what is on screen through any vision model, and remembers your conversation mood and history locally.

## Features

- **Floating overlay companion**: Always-on-top animated dragon that breathes smoothly and optionally wanders around the edges of your screen (`STOP` / `START` toggle directly from Settings).
- **In-app and bubble chat**: Tap the dragon to chat inline or open the full conversation view, with optional Android Text-to-Speech (TTS).
- **Screen vision**: Start/Stop MediaProjection capture from Settings and tap the dragon's eye icon to comment on whatever app is currently visible.
- **Accessibility text reactions**: Opt-in helper that explains, defines, or reacts when you highlight text (automatically ignores password inputs and strings that look like API keys or tokens).
- **Mood and local memory**: Persistent rolling memory and grumpy-dragon mood detection when someone talks about harming dragons until you apologize or explain.
- **Separate vision provider**: Use one model/provider for chat and optionally a different free or paid model for screen vision, with isolated API keys per provider and URL.

## Supported Backends

DragonPal supports free open-weight models, paid API keys, AI subscriptions, and offline/local models:

1. **Free Open-Weight Models ($0)**
   - **OpenRouter Free (`openrouter_free`)**: Free account ($0) supporting `openrouter/free`, Gemma 4 `:free`, NVIDIA Nemotron `:free`, and dynamic `:free` refresh via **Refresh**.
   - **Groq** (`openai/gpt-oss-120b`, `openai/gpt-oss-20b`, `qwen/qwen3.8-27b`) and **Hugging Face Inference Router** (`google/gemma-4-31B-it`, `Qwen/Qwen4-35B-A3B`; includes free monthly credits, while usage beyond free credits may bill).

2. **API Keys**
   - **OpenAI**: Modern `max_completion_tokens` retry and GPT-6 / GPT-4.1 / o4-mini models.
   - **Anthropic Claude**: Native `/v1/messages` chat + vision support.
   - **Google Gemini**: AI Studio OpenAI-compatible endpoint (free tier available).
   - **OpenRouter**: Access free (`FREE`) and paid (`$`) models under one key.
   - **DeepSeek** and **Together AI**.

3. **OpenAI and Claude Subscriptions**
   - **ChatGPT Plus / Pro & Claude Pro / Max Bridge (on Termux or LAN)**: Run [`termux_bridge.py`](termux_bridge.py) in Termux (after `codex login` or `claude auth login`) or on a trusted computer on your LAN:
     ```bash
     # On-device in Termux (localhost only):
     python3 termux_bridge.py

     # Over LAN / Tailscale (token required off-device):
     python3 termux_bridge.py --host 0.0.0.0 --port 8765 --token YOUR_SECRET_TOKEN
     ```
     Then in DragonPal choose **OpenAI Subscription (Bridge / Termux)** (default `http://127.0.0.1:8765/v1`, model `codex`) or **Claude Subscription (Bridge / Termux)** (default `http://127.0.0.1:8765/v1`, model `claude/haiku` or `claude/sonnet`), or set the Base URL to `http://<LAN-IP>:8765/v1` with your bridge token.

4. **Local / Offline Models**
   - **Ollama**: `http://127.0.0.1:11434/v1` (on-device Termux or LAN IP).
   - **PocketPal / LM Studio**: `http://127.0.0.1:1234/v1`.
   - **Local Server**: `http://127.0.0.1:8080/v1` (`llama-server` in Termux, `vLLM`, `LocalAI`, or any OpenAI-compatible endpoint).
   - Private loopback, LAN (`192.168.x.x`, `10.x.x.x`, `172.16-31.x.x`), and Tailscale (`100.64-127.x.x`) URLs work with or without an API key (`android:usesCleartextTraffic="true"`).

## Install and Setup

1. Download [`DragonPal.apk`](DragonPal.apk) (or the build artifact from GitHub Actions) and install it on Android. Note: this v2 APK, older v1 repository APKs (such as commit `2a25843`), and CI workflow artifacts are signed with different keys, so uninstall any existing build first if switching between them.
2. Open **Dragon Pal**, pick your provider, enter an API key/bridge token if required, optionally tap **Refresh**, then **Save** and **Test connection**.
3. Tap **Start dragon overlay** and allow "Display over other apps".
4. Optional toggles and permissions:
   - **Enable screen viewing** (`MediaProjection` toggle) for the dragon's eye capture button.
   - **Enable text helper (accessibility)** plus **React to typed text** if you want reactions on highlighted/typed text.
   - **Speak replies out loud (TTS)** for spoken responses.

## Building the APK from Source

No Gradle is required. You only need JDK 11+, Python 3, Android SDK platform `android-34`, and Android build-tools (`aapt2`, `d8`, `zipalign`, `apksigner`):

```bash
python3 build_apk.py
```

Or on Linux / Termux with `ANDROID_JAR` or `./sdk` configured:

```bash
./build.sh
```

## Running Tests

```bash
# Java catalog, secret-filter, protocol, spend-guard, and key-isolation tests
# (use `;` instead of `:` on Windows)
javac --release 8 -cp "$ANDROID_HOME/platforms/android-34/android.jar:app/src" -d build/test_classes app/src/com/dragonpal/DragonPersona.java app/src/com/dragonpal/ModelCatalog.java app/src/com/dragonpal/AiClient.java app/src/com/dragonpal/MemoryStore.java app/tests/LogicTest.java
java -cp "build/test_classes:$ANDROID_HOME/platforms/android-34/android.jar" LogicTest

# Syntax check standalone Termux bridge
python3 -m py_compile termux_bridge.py
```

## Privacy and Security

- API keys, bridge tokens, mood, and rolling chat memory remain local in Android private `SharedPreferences` (`android:allowBackup="false"`).
- Each provider keeps its own saved API key (`key_id_<provider>`), and separate vision URLs keep separate vision keys.
- Accessibility watchers skip password inputs (`TYPE_TEXT_VARIATION_PASSWORD`) and secret/token patterns (`sk-*`, `Bearer`, `ghp_*`, `AIza*`, etc.), and typed reactions default to off.
