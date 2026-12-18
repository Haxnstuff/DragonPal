package com.dragonpal;

import java.net.URI;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

/** Provider presets, protocol metadata, and model lists with free/paid indicators. */
public final class ModelCatalog {

    public static final String PROTOCOL_OPENAI = "openai";
    public static final String PROTOCOL_ANTHROPIC = "anthropic";

    public static final class Preset {
        public final String id;
        public final String label;
        public final String protocol;
        public final String baseUrl;
        public final String defaultChat;
        public final String defaultVision;
        public final boolean requiresKey;
        public final boolean freeOnlyRefresh;
        public final String hint;
        public final List<String> chatModels;

        Preset(
                String id,
                String label,
                String protocol,
                String baseUrl,
                String defaultChat,
                String defaultVision,
                boolean requiresKey,
                boolean freeOnlyRefresh,
                String hint,
                String... chatModels) {
            this.id = id;
            this.label = label;
            this.protocol = protocol;
            this.baseUrl = baseUrl;
            this.defaultChat = defaultChat;
            this.defaultVision = defaultVision;
            this.requiresKey = requiresKey;
            this.freeOnlyRefresh = freeOnlyRefresh;
            this.hint = hint;
            this.chatModels = Arrays.asList(chatModels);
        }
    }

    public static final Preset[] PRESETS = {
        new Preset(
                "openrouter_free",
                "Free Open-Weight (OpenRouter)",
                PROTOCOL_OPENAI,
                "https://openrouter.ai/api/v1",
                "openrouter/free",
                "google/gemma-4-31b-it:free",
                true,
                true,
                "Free OpenRouter account ($0) for open-weight :free models. Tap Refresh models for the live list.",
                "openrouter/free",
                "google/gemma-4-31b-it:free",
                "google/gemma-4-26b-a4b-it:free",
                "nvidia/nemotron-3.5-super-vl:free",
                "nvidia/nemotron-3-ultra-550b-a55b:free",
                "nvidia/nemotron-3.5-lightning:free",
                "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
                "z-ai/glm-5.3:free"),
        new Preset(
                "groq",
                "Groq (Free Tier Open-Weight)",
                PROTOCOL_OPENAI,
                "https://api.groq.com/openai/v1",
                "openai/gpt-oss-120b",
                "",
                true,
                false,
                "Fast free-tier open-weight models (Groq API key). Tap Refresh for current models; use a vision provider below for screen viewing.",
                "openai/gpt-oss-120b",
                "openai/gpt-oss-20b",
                "qwen/qwen3.8-27b"),
        new Preset(
                "huggingface",
                "Hugging Face (Inference Router)",
                PROTOCOL_OPENAI,
                "https://router.huggingface.co/v1",
                "google/gemma-4-31B-it",
                "google/gemma-4-31B-it",
                true,
                false,
                "Hugging Face token (hf_...) via HF Inference Router (includes free monthly credits; usage beyond free credits may bill).",
                "google/gemma-4-31B-it",
                "google/gemma-4-26B-A4B-it",
                "Qwen/Qwen4-35B-A3B",
                "Qwen/Qwen3.8-27B",
                "deepseek-ai/DeepSeek-V4.1-Flash",
                "openai/gpt-oss-120b",
                "openai/gpt-oss-20b",
                "zai-org/GLM-5.3",
                "meta-llama/Llama-3.1-8B-Instruct"),
        new Preset(
                "openai",
                "OpenAI (API Key)",
                PROTOCOL_OPENAI,
                "https://api.openai.com/v1",
                "gpt-6-luna",
                "gpt-6.1-terra",
                true,
                false,
                "OpenAI API key (sk-...). Supports modern max_completion_tokens and reasoning models.",
                "gpt-6-luna",
                "gpt-6.1-terra",
                "gpt-6.2-sol",
                "gpt-6.3-astra",
                "gpt-4.1-mini",
                "gpt-4.1",
                "gpt-4o-mini",
                "gpt-4o",
                "o4-mini"),
        new Preset(
                "anthropic",
                "Anthropic Claude (API Key)",
                PROTOCOL_ANTHROPIC,
                "https://api.anthropic.com/v1",
                "claude-haiku-5-5",
                "claude-haiku-5-5",
                true,
                false,
                "Anthropic API key (sk-ant-...) using native Claude Messages API (chat + vision).",
                "claude-haiku-5-5",
                "claude-sonnet-5-5",
                "claude-opus-5-5",
                "claude-haiku-4-5",
                "claude-sonnet-4-6",
                "claude-opus-4-6"),
        new Preset(
                "google",
                "Google Gemini (API Key)",
                PROTOCOL_OPENAI,
                "https://generativelanguage.googleapis.com/v1beta/openai",
                "gemini-3.8-flash",
                "gemini-3.8-flash",
                true,
                false,
                "Google AI Studio API key (free tier available) for Gemini chat + vision.",
                "gemini-3.8-flash",
                "gemini-3.5-flash-lite",
                "gemini-4-neon",
                "gemini-4-hydrogen",
                "gemini-4-carbon",
                "gemini-2.5-flash",
                "gemini-2.5-pro"),
        new Preset(
                "openrouter",
                "OpenRouter (API Key)",
                PROTOCOL_OPENAI,
                "https://openrouter.ai/api/v1",
                "openrouter/free",
                "google/gemma-4-31b-it:free",
                true,
                false,
                "One OpenRouter API key for free open-weight and flagship OpenAI/Claude/Gemini/DeepSeek models.",
                "openrouter/free",
                "google/gemma-4-31b-it:free",
                "nvidia/nemotron-3.5-super-vl:free",
                "openai/gpt-6-luna",
                "openai/gpt-6.2-sol",
                "anthropic/claude-haiku-5.5",
                "anthropic/claude-sonnet-5.5",
                "google/gemini-3.8-flash",
                "google/gemini-4-hydrogen",
                "deepseek/deepseek-v4.1-flash",
                "qwen/qwen4-35b-a3b",
                "meta-llama/llama-3.3-70b-instruct"),
        new Preset(
                "openai_sub",
                "OpenAI Subscription (Bridge / Termux)",
                PROTOCOL_OPENAI,
                "http://127.0.0.1:8765/v1",
                "codex",
                "codex",
                false,
                false,
                "Uses your ChatGPT Plus/Pro subscription via Termux or LAN bridge (python termux_bridge.py) after codex login.",
                "codex",
                "codex/gpt-6.2-sol",
                "codex/gpt-6.1-terra",
                "codex/gpt-6-luna"),
        new Preset(
                "claude_sub",
                "Claude Subscription (Bridge / Termux)",
                PROTOCOL_OPENAI,
                "http://127.0.0.1:8765/v1",
                "claude/haiku",
                "claude/haiku",
                false,
                false,
                "Uses your Claude Pro/Max subscription via Termux or LAN bridge (python3 termux_bridge.py) after claude auth login.",
                "claude/haiku",
                "claude/sonnet",
                "claude/opus",
                "claude",
                "claude-haiku-5-5",
                "claude-sonnet-5-5",
                "claude-opus-5-5"),
        new Preset(
                "ollama",
                "Ollama (Local)",
                PROTOCOL_OPENAI,
                "http://127.0.0.1:11434/v1",
                "llama3.2",
                "llama3.2-vision",
                false,
                false,
                "Runs locally via Ollama on Android/Termux (127.0.0.1:11434) or LAN IP (no API key). Tap Refresh models to list pulled models.",
                "llama3.2",
                "gemma4",
                "qwen3",
                "llama3.1",
                "mistral",
                "phi4",
                "llama3.2-vision",
                "qwen2.5vl",
                "llava"),
        new Preset(
                "lmstudio",
                "LM Studio / PocketPal (Local)",
                PROTOCOL_OPENAI,
                "http://127.0.0.1:1234/v1",
                "local-model",
                "",
                false,
                false,
                "Runs locally via PocketPal or LM Studio server on LAN/localhost port 1234 (no API key). Tap Refresh models to load models.",
                "local-model"),
        new Preset(
                "local_openai",
                "Local Server (Termux llama.cpp / vLLM)",
                PROTOCOL_OPENAI,
                "http://127.0.0.1:8080/v1",
                "local-model",
                "",
                false,
                false,
                "Any local or LAN OpenAI-compatible server on Android/Termux or LAN (llama-server, vLLM, PocketPal, LocalAI).",
                "local-model"),
        new Preset(
                "deepseek",
                "DeepSeek (API Key)",
                PROTOCOL_OPENAI,
                "https://api.deepseek.com",
                "deepseek-flash",
                "deepseek-flash",
                true,
                false,
                "DeepSeek API key (deepseek-flash supports text + vision; deepseek-v4-pro for deep reasoning).",
                "deepseek-flash",
                "deepseek-v4-pro",
                "deepseek-chat",
                "deepseek-reasoner"),
        new Preset(
                "together",
                "Together AI (API Key)",
                PROTOCOL_OPENAI,
                "https://api.together.xyz/v1",
                "meta-llama/Llama-3.3-70B-Instruct-Turbo",
                "Qwen/Qwen3.5-9B",
                true,
                false,
                "Together AI hosted open-weight models.",
                "meta-llama/Llama-3.3-70B-Instruct-Turbo",
                "Qwen/Qwen3.5-9B",
                "moonshotai/Kimi-K3.1-Pro",
                "openai/gpt-oss-120b",
                "Qwen/Qwen3.8-27B",
                "deepseek-ai/DeepSeek-V4.1-Flash"),
        new Preset(
                "custom",
                "Custom / Manual",
                PROTOCOL_OPENAI,
                "",
                "",
                "",
                false,
                false,
                "Enter any OpenAI-compatible or Anthropic-compatible Base URL and model ID.")
    };

    public static final String[] PROVIDERS = buildLabels();
    public static final String[] BASE_URLS = buildBaseUrls();
    private static final Map<String, Preset> BY_ID = buildById();
    private static final Map<String, Integer> INDEX_BY_ID = buildIndexById();
    private static final List<String> ALL_CHAT_MODELS = buildAll();

    public static final String[] VISION_MODELS = {
        "google/gemma-4-31b-it:free",
        "nvidia/nemotron-3.5-super-vl:free",
        "google/gemma-4-26b-a4b-it:free",
        "google/gemma-4-31B-it",
        "gpt-6.1-terra",
        "gpt-6.2-sol",
        "gpt-4.1-mini",
        "gpt-4o-mini",
        "gpt-4o",
        "claude-haiku-5-5",
        "claude-sonnet-5-5",
        "claude-sonnet-4-6",
        "gemini-3.8-flash",
        "gemini-4-hydrogen",
        "gemini-2.5-flash",
        "openai/gpt-6.1-terra",
        "anthropic/claude-sonnet-5.5",
        "google/gemini-3.8-flash",
        "deepseek-flash",
        "Qwen/Qwen3.5-9B",
        "llama3.2-vision",
        "qwen2.5vl",
        "llava"
    };

    private static final Set<String> PAID = new HashSet<>(Arrays.asList(
            "gpt-6-luna", "gpt-6.1-terra", "gpt-6.2-sol", "gpt-6.3-astra",
            "gpt-5", "gpt-5-mini", "gpt-5-nano",
            "gpt-4o-mini", "gpt-4o", "gpt-4.1", "gpt-4.1-mini", "gpt-4.1-nano",
            "gpt-4-turbo", "gpt-4", "o1", "o1-mini", "o3", "o3-mini", "o4-mini",
            "claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5", "claude-fable-5-2",
            "claude-haiku-4-5", "claude-sonnet-4-6", "claude-opus-4-6",
            "openai/gpt-6-luna", "openai/gpt-6.1-terra", "openai/gpt-6.2-sol", "openai/gpt-6.3-astra",
            "openai/gpt-4o-mini", "openai/gpt-4o", "openai/gpt-4.1",
            "anthropic/claude-haiku-5.5", "anthropic/claude-sonnet-5.5", "anthropic/claude-opus-5.5",
            "anthropic/claude-3.7-sonnet", "anthropic/claude-3.5-sonnet",
            "anthropic/claude-3.5-haiku", "anthropic/claude-3-opus",
            "google/gemini-3.8-flash", "google/gemini-4-hydrogen", "google/gemini-4-carbon",
            "deepseek/deepseek-v4.1-flash", "deepseek/deepseek-v4-pro",
            "deepseek-flash", "deepseek-v4-flash", "deepseek-v4-pro", "deepseek-chat", "deepseek-reasoner"
    ));

    private ModelCatalog() {}

    private static String[] buildLabels() {
        String[] out = new String[PRESETS.length];
        for (int i = 0; i < PRESETS.length; i++) out[i] = PRESETS[i].label;
        return out;
    }

    private static String[] buildBaseUrls() {
        List<String> urls = new ArrayList<>();
        for (Preset p : PRESETS) {
            if (!p.baseUrl.isEmpty() && !urls.contains(p.baseUrl)) urls.add(p.baseUrl);
        }
        return urls.toArray(new String[0]);
    }

    private static Map<String, Preset> buildById() {
        Map<String, Preset> m = new HashMap<>();
        for (Preset p : PRESETS) m.put(p.id, p);
        return m;
    }

    private static Map<String, Integer> buildIndexById() {
        Map<String, Integer> m = new HashMap<>();
        for (int i = 0; i < PRESETS.length; i++) m.put(PRESETS[i].id, i);
        return m;
    }

    private static List<String> buildAll() {
        LinkedHashSet<String> s = new LinkedHashSet<>();
        for (Preset p : PRESETS) s.addAll(p.chatModels);
        return new ArrayList<>(s);
    }

    public static String[] visionProviderLabels() {
        String[] out = new String[PRESETS.length + 1];
        out[0] = "Same as chat provider";
        for (int i = 0; i < PRESETS.length; i++) out[i + 1] = PRESETS[i].label;
        return out;
    }

    public static Preset preset(int index) {
        if (index < 0 || index >= PRESETS.length) return BY_ID.get("custom");
        return PRESETS[index];
    }

    public static Preset byId(String id) {
        Preset p = BY_ID.get(id);
        return p != null ? p : BY_ID.get("custom");
    }

    public static int indexOfId(String id) {
        Integer idx = INDEX_BY_ID.get(id);
        return idx != null ? idx : INDEX_BY_ID.get("custom");
    }

    public static String legacyIdForIndex(int oldIdx) {
        switch (oldIdx) {
            case 1: return "openai";
            case 2: return "openrouter";
            case 3: return "groq";
            case 4: return "together";
            case 5: return "google";
            case 6: return "deepseek";
            case 7: return "huggingface";
            case 8: return "ollama";
            default: return "custom";
        }
    }

    private static String extractHost(String rawUrl) {
        if (rawUrl == null || rawUrl.trim().isEmpty()) return "";
        String u = rawUrl.trim();
        if (!u.contains("://")) u = "http://" + u;
        try {
            URI uri = URI.create(u);
            String host = uri.getHost();
            return host == null ? "" : host.toLowerCase(Locale.US);
        } catch (Exception e) {
            return "";
        }
    }

    public static boolean isAnthropicHost(String rawUrl) {
        String host = extractHost(rawUrl);
        return "anthropic.com".equals(host) || host.endsWith(".anthropic.com");
    }

    public static String protocolFor(String providerId, String baseUrl) {
        Preset p = BY_ID.get(providerId);
        if (p != null && !"custom".equals(p.id)) return p.protocol;
        if (isAnthropicHost(baseUrl)) {
            return PROTOCOL_ANTHROPIC;
        }
        return PROTOCOL_OPENAI;
    }

    public static boolean isLocalUrl(String url) {
        String u = url == null ? "" : url.trim();
        if (u.isEmpty()) return false;
        if (!u.contains("://")) u = "http://" + u;
        String host = null;
        try {
            URI uri = URI.create(u);
            host = uri.getHost();
        } catch (Exception ignored) {}
        if (host == null || host.isEmpty()) return false;
        host = host.toLowerCase(Locale.US);
        if (host.startsWith("[") && host.endsWith("]")) {
            host = host.substring(1, host.length() - 1);
        }
        if ("localhost".equals(host) || "127.0.0.1".equals(host)
                || "::1".equals(host) || "0.0.0.0".equals(host) || "10.0.2.2".equals(host)) {
            return true;
        }
        if (host.endsWith(".local") || host.endsWith(".lan") || host.endsWith(".home.arpa")) {
            return true;
        }
        String[] parts = host.split("\\.");
        if (parts.length == 4) {
            try {
                int a = Integer.parseInt(parts[0]);
                int b = Integer.parseInt(parts[1]);
                int c = Integer.parseInt(parts[2]);
                int d = Integer.parseInt(parts[3]);
                if (a < 0 || a > 255 || b < 0 || b > 255 || c < 0 || c > 255 || d < 0 || d > 255) {
                    return false;
                }
                if (a == 10 || a == 127) return true;
                if (a == 192 && b == 168) return true;
                if (a == 172 && b >= 16 && b <= 31) return true;
                if (a == 169 && b == 254) return true;
                if (a == 100 && b >= 64 && b <= 127) return true;
            } catch (NumberFormatException ignored) {}
        }
        return false;
    }

    public static String detectProviderId(String baseUrl, String model) {
        String u = baseUrl == null ? "" : baseUrl.trim().toLowerCase(Locale.US);
        String m = model == null ? "" : model.trim().toLowerCase(Locale.US);
        if (u.isEmpty()) return "custom";
        if (u.contains("openrouter")) {
            if ("openrouter/free".equals(m) || m.endsWith(":free")) return "openrouter_free";
            return "openrouter";
        }
        if (u.contains("anthropic.com")) return "anthropic";
        if (u.contains("groq")) return "groq";
        if (u.contains("together")) return "together";
        if (u.contains("generativelanguage")) return "google";
        if (u.contains("deepseek")) return "deepseek";
        if (u.contains("huggingface")) return "huggingface";
        if (u.contains("api.openai.com")) return "openai";

        int port = -1;
        try {
            URI uri = URI.create(u.contains("://") ? u : "http://" + u);
            port = uri.getPort();
        } catch (Exception ignored) {}
        if (port == 11434) return "ollama";
        if (port == 1234) return "lmstudio";
        if (port == 8080) return "local_openai";
        if (port == 8765) {
            if (m.startsWith("claude") || "sonnet".equals(m) || "haiku".equals(m) || "opus".equals(m)) {
                return "claude_sub";
            }
            return "openai_sub";
        }
        if (isLocalUrl(u)) return "local_openai";
        return "custom";
    }

    public static int detect(String url) {
        return indexOfId(detectProviderId(url, ""));
    }

    public static List<String> chatModels(int providerIndex) {
        return chatModels(preset(providerIndex).id);
    }

    public static List<String> chatModels(String providerId) {
        List<String> list = byId(providerId).chatModels;
        return list.isEmpty() ? new ArrayList<>(ALL_CHAT_MODELS) : new ArrayList<>(list);
    }

    public static boolean isFreeModel(String modelId, String providerId) {
        String m = modelId == null ? "" : modelId.trim();
        if ("openrouter/free".equals(m) || m.endsWith(":free")) return true;
        if (("ollama".equals(providerId) || "lmstudio".equals(providerId) || "local_openai".equals(providerId))
                && !isPaid(m)) {
            return true;
        }
        return false;
    }

    public static boolean isPaid(String modelId) {
        if (modelId == null) return false;
        String m = modelId.trim();
        if (m.isEmpty() || "openrouter/free".equals(m) || m.endsWith(":free")) return false;
        return PAID.contains(m);
    }
}
