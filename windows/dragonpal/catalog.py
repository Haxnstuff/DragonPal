"""Provider presets, protocol metadata, and model lists for DragonPal."""

import ipaddress
from urllib.parse import urlparse


PROTOCOL_OPENAI = "openai"
PROTOCOL_ANTHROPIC = "anthropic"
PROTOCOL_CODEX_CLI = "codex_cli"
PROTOCOL_CLAUDE_CLI = "claude_cli"


class Preset:
    """Metadata and model list for a configured AI provider."""

    def __init__(
        self,
        id,
        label,
        protocol,
        base_url,
        default_chat,
        default_vision,
        requires_key,
        free_only_refresh,
        hint,
        chat_models,
    ):
        self.id = id
        self.label = label
        self.protocol = protocol
        self.base_url = base_url
        self.default_chat = default_chat
        self.default_vision = default_vision
        self.requires_key = requires_key
        self.free_only_refresh = free_only_refresh
        self.hint = hint
        self.chat_models = list(chat_models)


def _p(
    pid,
    label,
    protocol,
    base_url,
    default_chat,
    default_vision,
    requires_key,
    free_only_refresh,
    hint,
    *models,
):
    return Preset(
        pid,
        label,
        protocol,
        base_url,
        default_chat,
        default_vision,
        requires_key,
        free_only_refresh,
        hint,
        models,
    )


PRESETS = [
    _p(
        "openrouter_free",
        "Free Open-Weight (OpenRouter)",
        PROTOCOL_OPENAI,
        "https://openrouter.ai/api/v1",
        "openrouter/free",
        "google/gemma-4-31b-it:free",
        True,
        True,
        "Free OpenRouter account ($0) for open-weight :free models. Use Refresh models for the live list.",
        "openrouter/free",
        "google/gemma-4-31b-it:free",
        "google/gemma-4-26b-a4b-it:free",
        "nvidia/nemotron-3.5-super-vl:free",
        "nvidia/nemotron-3-ultra-550b-a55b:free",
        "nvidia/nemotron-3.5-lightning:free",
        "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
        "z-ai/glm-5.3:free",
    ),
    _p(
        "groq",
        "Groq (Free Open-Weight)",
        PROTOCOL_OPENAI,
        "https://api.groq.com/openai/v1",
        "llama-3.3-70b-versatile",
        "",
        True,
        False,
        "Fast free-tier open-weight models (Groq API key). Use a vision provider below for screen viewing.",
        "llama-3.3-70b-versatile",
        "llama-3.1-8b-instant",
        "openai/gpt-oss-120b",
        "openai/gpt-oss-20b",
        "qwen/qwen3.8-27b",
    ),
    _p(
        "huggingface",
        "Hugging Face (Free Open-Weight)",
        PROTOCOL_OPENAI,
        "https://router.huggingface.co/v1",
        "google/gemma-4-31B-it",
        "google/gemma-4-31B-it",
        True,
        False,
        "Free Hugging Face token (hf_...) via HF Inference Router for open-weight models.",
        "google/gemma-4-31B-it",
        "google/gemma-4-26B-A4B-it",
        "Qwen/Qwen4-35B-A3B",
        "Qwen/Qwen3.8-27B",
        "deepseek-ai/DeepSeek-V4.1-Flash",
        "openai/gpt-oss-120b",
        "openai/gpt-oss-20b",
        "zai-org/GLM-5.3",
        "meta-llama/Llama-3.1-8B-Instruct",
    ),
    _p(
        "openai",
        "OpenAI (API Key)",
        PROTOCOL_OPENAI,
        "https://api.openai.com/v1",
        "gpt-6-luna",
        "gpt-6.1-terra",
        True,
        False,
        "OpenAI API key (sk-...). Supports modern max_completion_tokens and reasoning models.",
        "gpt-6-luna",
        "gpt-6.1-terra",
        "gpt-6.2-sol",
        "gpt-6.3-astra",
        "gpt-4.1-mini",
        "gpt-4.1",
        "gpt-4o-mini",
        "gpt-4o",
        "o4-mini",
    ),
    _p(
        "anthropic",
        "Anthropic Claude (API Key)",
        PROTOCOL_ANTHROPIC,
        "https://api.anthropic.com/v1",
        "claude-haiku-5-5",
        "claude-haiku-5-5",
        True,
        False,
        "Anthropic API key (sk-ant-...) using native Claude Messages API (chat + vision).",
        "claude-haiku-5-5",
        "claude-sonnet-5-5",
        "claude-opus-5-5",
        "claude-haiku-4-5",
        "claude-sonnet-4-6",
        "claude-opus-4-6",
    ),
    _p(
        "google",
        "Google Gemini (API Key)",
        PROTOCOL_OPENAI,
        "https://generativelanguage.googleapis.com/v1beta/openai",
        "gemini-3.8-flash",
        "gemini-3.8-flash",
        True,
        False,
        "Google AI Studio API key (free tier available) for Gemini chat + vision.",
        "gemini-3.8-flash",
        "gemini-3.5-flash-lite",
        "gemini-4-neon",
        "gemini-4-hydrogen",
        "gemini-4-carbon",
        "gemini-2.5-flash",
        "gemini-2.5-pro",
    ),
    _p(
        "openrouter",
        "OpenRouter (API Key)",
        PROTOCOL_OPENAI,
        "https://openrouter.ai/api/v1",
        "openrouter/free",
        "google/gemma-4-31b-it:free",
        True,
        False,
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
        "meta-llama/llama-3.3-70b-instruct",
    ),
    _p(
        "openai_sub",
        "OpenAI Subscription (Codex CLI)",
        PROTOCOL_CODEX_CLI,
        "",
        "default",
        "default",
        False,
        False,
        "Uses your ChatGPT Plus/Pro subscription via installed Codex CLI (run 'codex login'). No API key needed.",
        "default",
        "gpt-6.3-astra",
        "gpt-6.2-sol",
        "gpt-6.1-terra",
        "gpt-6-luna",
        "o4-mini",
    ),
    _p(
        "claude_sub",
        "Claude Subscription (Claude Code CLI)",
        PROTOCOL_CLAUDE_CLI,
        "",
        "default",
        "default",
        False,
        False,
        "Uses your Claude Pro/Max subscription via installed Claude Code CLI (run 'claude auth login'). No API key needed.",
        "default",
        "sonnet",
        "haiku",
        "opus",
        "claude-sonnet-5-5",
        "claude-haiku-5-5",
        "claude-opus-5-5",
    ),
    _p(
        "ollama",
        "Ollama (Local)",
        PROTOCOL_OPENAI,
        "http://localhost:11434/v1",
        "llama3.2",
        "llama3.2-vision",
        False,
        False,
        "Runs 100% locally via Ollama (no API key). Click Refresh models to list pulled models.",
        "llama3.2",
        "gemma4",
        "qwen3",
        "llama3.1",
        "mistral",
        "phi4",
        "llama3.2-vision",
        "qwen2.5vl",
        "llava",
    ),
    _p(
        "lmstudio",
        "LM Studio (Local)",
        PROTOCOL_OPENAI,
        "http://localhost:1234/v1",
        "local-model",
        "",
        False,
        False,
        "Runs locally via LM Studio server (port 1234, no API key). Click Refresh models to load active models.",
        "local-model",
    ),
    _p(
        "local_openai",
        "Local Server (llama.cpp / vLLM)",
        PROTOCOL_OPENAI,
        "http://localhost:8080/v1",
        "local-model",
        "",
        False,
        False,
        "Any local/LAN OpenAI-compatible server (llama.cpp, vLLM, Jan, KoboldCpp, LocalAI).",
        "local-model",
    ),
    _p(
        "deepseek",
        "DeepSeek (API Key)",
        PROTOCOL_OPENAI,
        "https://api.deepseek.com",
        "deepseek-flash",
        "deepseek-flash",
        True,
        False,
        "DeepSeek API key (deepseek-flash supports text + vision; deepseek-v4-pro for deep reasoning).",
        "deepseek-flash",
        "deepseek-v4-pro",
        "deepseek-chat",
        "deepseek-reasoner",
    ),
    _p(
        "together",
        "Together AI (API Key)",
        PROTOCOL_OPENAI,
        "https://api.together.xyz/v1",
        "meta-llama/Llama-3.3-70B-Instruct-Turbo",
        "Qwen/Qwen2.5-VL-72B-Instruct",
        True,
        False,
        "Together AI hosted open-weight models.",
        "meta-llama/Llama-3.3-70B-Instruct-Turbo",
        "openai/gpt-oss-120b",
        "Qwen/Qwen3.8-27B",
        "deepseek-ai/DeepSeek-V4.1-Flash",
    ),
    _p(
        "custom",
        "Custom / Manual",
        PROTOCOL_OPENAI,
        "",
        "",
        "",
        False,
        False,
        "Enter any OpenAI-compatible or Anthropic-compatible Base URL and model ID.",
    ),
]

PROVIDERS = [p.label for p in PRESETS]
PROVIDER_IDS = [p.id for p in PRESETS]
_BY_ID = {p.id: p for p in PRESETS}
_INDEX_BY_ID = {p.id: idx for idx, p in enumerate(PRESETS)}

LEGACY_INDEX_TO_ID = {
    0: "custom",
    1: "openai",
    2: "openrouter",
    3: "groq",
    4: "together",
    5: "google",
    6: "deepseek",
    7: "huggingface",
    8: "ollama",
}

VISION_MODELS = [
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
    "llama3.2-vision",
    "qwen2.5vl",
    "llava",
]

PAID = {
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
    "deepseek-flash", "deepseek-v4-flash", "deepseek-v4-pro", "deepseek-chat", "deepseek-reasoner",
}

BASE_URLS = [p.base_url for p in PRESETS if p.base_url]

_CGNAT_NET = ipaddress.IPv4Network("100.64.0.0/10")
_ALL = None


def preset(index):
    """Return the Preset at the given index, defaulting to custom."""
    if index < 0 or index >= len(PRESETS):
        return _BY_ID["custom"]
    return PRESETS[index]


def by_id(provider_id):
    """Return the Preset matching provider_id, defaulting to custom."""
    return _BY_ID.get(provider_id, _BY_ID["custom"])


def index_of_id(provider_id):
    """Return the dropdown index of provider_id, defaulting to custom."""
    return _INDEX_BY_ID.get(provider_id, _INDEX_BY_ID["custom"])


def is_local_url(url):
    """Return True if url targets loopback, link-local, .local, RFC1918 LAN, or Tailscale CGNAT."""
    u = (url or "").strip()
    if not u:
        return False
    if "://" not in u:
        u = "http://" + u
    try:
        parsed = urlparse(u)
        host = (parsed.hostname or "").strip().lower().strip("[]")
    except ValueError:
        return False
    if not host:
        return False
    if host in ("localhost", "127.0.0.1", "::1", "0.0.0.0", "10.0.2.2"):
        return True
    if host.endswith(".local") or host.endswith(".lan") or host.endswith(".home.arpa"):
        return True
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_loopback or ip.is_private or ip.is_link_local:
            return True
        if isinstance(ip, ipaddress.IPv4Address) and ip in _CGNAT_NET:
            return True
    except ValueError:
        pass
    return False


def protocol_for(provider_id, base_url=""):
    """Determine transport protocol ('openai', 'anthropic', 'codex_cli', 'claude_cli')."""
    p = _BY_ID.get(provider_id)
    if p is not None and p.id != "custom":
        return p.protocol
    u = (base_url or "").lower()
    if "anthropic.com" in u:
        return PROTOCOL_ANTHROPIC
    return PROTOCOL_OPENAI


def detect_provider_id(base_url, model=""):
    """Detect the best-matching provider ID from a base URL and optional model ID."""
    u = (base_url or "").strip().lower()
    m = (model or "").strip().lower()
    if not u:
        return "custom"
    if "openrouter" in u:
        if m == "openrouter/free" or m.endswith(":free"):
            return "openrouter_free"
        return "openrouter"
    if "anthropic.com" in u:
        return "anthropic"
    if "groq" in u:
        return "groq"
    if "together" in u:
        return "together"
    if "generativelanguage" in u:
        return "google"
    if "deepseek" in u:
        return "deepseek"
    if "huggingface" in u:
        return "huggingface"
    if "api.openai.com" in u:
        return "openai"

    parsed = urlparse(u if "://" in u else "http://" + u)
    try:
        port = parsed.port
    except ValueError:
        port = None
    if port == 11434:
        return "ollama"
    if port == 1234:
        return "lmstudio"
    if port == 8080:
        return "local_openai"
    if port == 8765:
        if m.startswith("claude") or m in ("sonnet", "haiku", "opus"):
            return "claude_sub"
        return "openai_sub"
    if is_local_url(u):
        return "local_openai"
    return "custom"


def detect(url):
    """Backward-compatible wrapper returning the preset index for url."""
    return index_of_id(detect_provider_id(url))


def chat_models(provider_or_index):
    """Return curated chat models for a provider ID or index."""
    if isinstance(provider_or_index, int):
        p = preset(provider_or_index)
    else:
        p = by_id(provider_or_index)
    return list(p.chat_models) if p.chat_models else list(_all_chat_models())


def is_free_model(model_id, provider_id=None):
    """Return True if the model is free or local."""
    m = (model_id or "").strip()
    if m == "openrouter/free" or m.endswith(":free"):
        return True
    if provider_id in ("ollama", "lmstudio", "local_openai", "groq", "huggingface") and not is_paid(m):
        return True
    return False


def is_paid(model_id):
    """Return True if model_id is a known paid-only endpoint model."""
    m = (model_id or "").strip()
    if not m or m == "openrouter/free" or m.endswith(":free"):
        return False
    return m in PAID


def _all_chat_models():
    global _ALL
    if _ALL is None:
        seen = []
        for p in PRESETS:
            for m in p.chat_models:
                if m not in seen:
                    seen.append(m)
        _ALL = seen
    return _ALL
