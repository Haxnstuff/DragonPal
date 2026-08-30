# DragonPal

A little AI dragon that lives on your screen.

## What it can do

- Roams your screen: floats on top of everything, breathes, and wanders around on its own if you let it.
- Talks: you tap it and it opens a chat, then speaks its replies out loud.
- Sees your screen: it can take a look at what you're doing and comment on it (needs a vision model).
- Reacts to text you highlight or copy: it explains, defines, or rewrites it.
- Has a mood: say something about killing dragons (even in a game or D&D) and it gets all offended and pouty until you apologize.
- Remembers you: rolling memory plus mood, so it feels like a companion.


### Install

1. Download `DragonPal.apk` from this repo to your phone.
2. Tap it. Android asks you to allow "install unknown apps" the first time.
3. Open Dragon Pal.

### Setup

1. Pick an AI provider: OpenAI, OpenRouter, Groq, Together, Gemini, DeepSeek, Hugging Face, or Ollama (local, free).
2. Paste your API key.
3. (Optional) rename the dragon. Default is Ember.
4. Save, then Test connection.
5. Tap Start Dragon and grant the overlay permission.

### Permissions

- Overlay: so it can float. Asked when you press Start Dragon.
- Notifications: so it can run in the background.
- Accessibility: optional, for the highlight-text reactions. Button: "Enable Accessibility".
- Screen capture: optional, for the "see your screen" thing. Button: "Enable screen viewing", then the eye icon on the dragon.

### Using it

- Tap the dragon to chat.
- Drag it to move it.
- Roam toggle: it wanders on its own.
- Highlight any text: it explains it in a bubble (needs Accessibility).
- Share text: pick Dragon Pal from the share sheet.
- Eye button: it looks at your screen (needs screen viewing and a vision model).
- Reset memory: it forgets everything.

### Build from source

No Gradle. I build it on Android/Termux:

```bash
pkg install aapt2 d8 apksigner openjdk-21 python
```

You also need `android.jar` from Android 34 (SDK cmdline-tools, `sdkmanager "platforms;android-34"`). Put an SDK in `./sdk` or export `ANDROID_JAR=/path/to/android.jar`, then:

```bash
./build.sh
```
## Notes

- Your API key never leaves your machine. It's stored locally, and the app talks straight to whatever provider you picked.
- For a totally free setup, run Ollama locally and pick "Ollama (local)".
- DeepSeek's hosted API doesn't take images, so screen viewing needs a vision model from OpenAI, Gemini, Groq, or similar instead.
