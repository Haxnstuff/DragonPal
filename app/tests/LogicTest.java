import com.dragonpal.AiClient;
import com.dragonpal.DragonPersona;
import com.dragonpal.MemoryStore;
import com.dragonpal.ModelCatalog;

import java.util.List;

/** Pure-Java logic tests for DragonPal Android (no Android runtime needed). */
public class LogicTest {

    private static void check(boolean cond, String msg) {
        if (!cond) throw new AssertionError("FAILED: " + msg);
    }

    public static void main(String[] args) {
        // Persona threat, apology, secret detection
        check(DragonPersona.isDragonThreat("how do I kill a dragon?"), "threat kill");
        check(DragonPersona.isDragonThreat("best way to slay dragons in D&D"), "threat slay");
        check(!DragonPersona.isDragonThreat("dragons are so cute"), "non-threat");
        check(!DragonPersona.isDragonThreat(null), "null threat");

        check(DragonPersona.isApology("sorry! it was just a game"), "apology sorry");
        check(DragonPersona.isApology("I apologize, that was D&D"), "apology dnd");
        check(!DragonPersona.isApology("dragons are cute"), "non-apology");
        check(DragonPersona.GRUMPY_QUIPS.length == 6, "quips count");

        check(DragonPersona.looksLikeSecret("sk-proj-abc1234567890abcdef123456"), "openai key secret");
        check(DragonPersona.looksLikeSecret("sk-ant-api03-abcdef1234567890abcdef"), "anthropic key secret");
        check(DragonPersona.looksLikeSecret("hf_AbCdEfGhIjKlMnOpQrStUvWxYz123456"), "hf secret");
        check(DragonPersona.looksLikeSecret("gsk_AbCdEfGhIjKlMnOpQrStUvWxYz123456"), "groq secret");
        check(DragonPersona.looksLikeSecret("Bearer my_secret_token_value"), "bearer secret");
        check(!DragonPersona.looksLikeSecret("Hello dragon, explain quantum mechanics."), "normal text not secret");
        check(!DragonPersona.looksLikeSecret("https://openrouter.ai/api/v1/models/free"), "url not secret");

        // Catalog providers & detection
        check(ModelCatalog.PRESETS.length == 15, "15 presets");
        check(ModelCatalog.PROVIDERS.length == 15, "15 labels");
        check("openrouter_free".equals(ModelCatalog.detectProviderId("https://openrouter.ai/api/v1", "openrouter/free")), "detect openrouter_free");
        check("openrouter_free".equals(ModelCatalog.detectProviderId("https://openrouter.ai/api/v1", "google/gemma-4-31b-it:free")), "detect :free");
        check("openrouter".equals(ModelCatalog.detectProviderId("https://openrouter.ai/api/v1", "openai/gpt-6-luna")), "detect openrouter paid");
        check("openai".equals(ModelCatalog.detectProviderId("https://api.openai.com/v1", "")), "detect openai");
        check("anthropic".equals(ModelCatalog.detectProviderId("https://api.anthropic.com/v1", "")), "detect anthropic");
        check("google".equals(ModelCatalog.detectProviderId("https://generativelanguage.googleapis.com/v1beta/openai", "")), "detect google");
        check("ollama".equals(ModelCatalog.detectProviderId("http://localhost:11434/v1", "")), "detect ollama");
        check("lmstudio".equals(ModelCatalog.detectProviderId("http://127.0.0.1:1234/v1", "")), "detect lmstudio");
        check("local_openai".equals(ModelCatalog.detectProviderId("http://localhost:8080/v1", "")), "detect local_openai");
        check("claude_sub".equals(ModelCatalog.detectProviderId("http://192.168.1.25:8765/v1", "claude")), "detect claude bridge");
        check("openai_sub".equals(ModelCatalog.detectProviderId("http://192.168.1.25:8765/v1", "codex")), "detect codex bridge");
        check("custom".equals(ModelCatalog.detectProviderId("https://example.org/v1", "")), "detect custom");

        // Local URL detection
        check(ModelCatalog.isLocalUrl("http://localhost:11434/v1"), "localhost");
        check(ModelCatalog.isLocalUrl("http://127.0.0.1:8765/v1"), "loopback");
        check(ModelCatalog.isLocalUrl("http://10.0.2.2:11434/v1"), "emulator host");
        check(ModelCatalog.isLocalUrl("http://192.168.1.42:8080/v1"), "192.168 LAN");
        check(ModelCatalog.isLocalUrl("http://10.5.0.8:1234/v1"), "10.x LAN");
        check(ModelCatalog.isLocalUrl("http://172.20.1.5:8080/v1"), "172.16-31 LAN");
        check(ModelCatalog.isLocalUrl("http://100.88.12.3:8765/v1"), "Tailscale CGNAT");
        check(ModelCatalog.isLocalUrl("http://desktop.local:8765/v1"), "mDNS .local");
        check(!ModelCatalog.isLocalUrl("https://api.openai.com/v1"), "public openai not local");
        check(!ModelCatalog.isLocalUrl("https://172.32.0.1/v1"), "172.32 not local");

        // Free / paid / protocol helpers
        check(ModelCatalog.isFreeModel("openrouter/free", "openrouter"), "openrouter/free is free");
        check(ModelCatalog.isFreeModel("google/gemma-4-31b-it:free", "openrouter_free"), ":free is free");
        check(ModelCatalog.isFreeModel("llama3.2", "ollama"), "ollama is free");
        check(!ModelCatalog.isFreeModel("openai/gpt-oss-20b", "groq"), "groq not badged guaranteed FREE");
        check(!ModelCatalog.isFreeModel("google/gemma-4-31B-it", "huggingface"), "huggingface not badged guaranteed FREE");
        check(!ModelCatalog.isFreeModel("gpt-6-luna", "openai"), "gpt-6-luna not free");
        check(ModelCatalog.isPaid("gpt-6-luna"), "gpt-6-luna paid");
        check(ModelCatalog.isPaid("claude-sonnet-5-5"), "claude-sonnet-5-5 paid");
        check(!ModelCatalog.isPaid("google/gemma-4-31b-it:free"), ":free not paid");
        check(!ModelCatalog.isFreeModel("gpt-6.1-terra", "openrouter_free"), "paid vision not free under openrouter_free");
        check(!ModelCatalog.isFreeModel("gpt-6.1-terra", "ollama"), "paid vision not free under ollama");

        check(ModelCatalog.PROTOCOL_ANTHROPIC.equals(ModelCatalog.protocolFor("anthropic", "")), "anthropic proto");
        check(ModelCatalog.PROTOCOL_ANTHROPIC.equals(ModelCatalog.protocolFor("anthropic", "http://192.168.1.50:4000/v1")), "anthropic LAN proto");
        check(ModelCatalog.PROTOCOL_OPENAI.equals(ModelCatalog.protocolFor("claude_sub", "")), "claude_sub default proto");
        check(ModelCatalog.PROTOCOL_OPENAI.equals(ModelCatalog.protocolFor("claude_sub", "http://127.0.0.1:8765/v1")), "claude_sub local bridge proto");
        check(ModelCatalog.PROTOCOL_OPENAI.equals(ModelCatalog.protocolFor("claude_sub", "http://192.168.1.25:8765/v1")), "claude_sub LAN bridge proto");
        check(ModelCatalog.PROTOCOL_OPENAI.equals(ModelCatalog.protocolFor("claude_sub", "https://bridge.example.ts.net/v1")), "claude_sub HTTPS bridge proto");
        check(ModelCatalog.PROTOCOL_OPENAI.equals(ModelCatalog.protocolFor("claude_sub", "https://proxy.example.com/anthropic.com/v1")), "claude_sub proxy path containing anthropic.com stays OpenAI");
        check(ModelCatalog.PROTOCOL_OPENAI.equals(ModelCatalog.protocolFor("custom", "https://proxy.example.com/anthropic.com/v1")), "custom proxy path containing anthropic.com stays OpenAI");
        check(ModelCatalog.PROTOCOL_ANTHROPIC.equals(ModelCatalog.protocolFor("custom", "https://api.anthropic.com/v1")), "custom anthropic.com host uses Anthropic");
        check("http://127.0.0.1:11434/v1".equals(ModelCatalog.byId("ollama").baseUrl), "ollama loopback url");
        check("http://127.0.0.1:1234/v1".equals(ModelCatalog.byId("lmstudio").baseUrl), "lmstudio loopback url");
        check("http://127.0.0.1:8080/v1".equals(ModelCatalog.byId("local_openai").baseUrl), "local_openai loopback url");
        check("http://127.0.0.1:8765/v1".equals(ModelCatalog.byId("claude_sub").baseUrl), "claude_sub bridge url");
        check("openai/gpt-oss-120b".equals(ModelCatalog.byId("groq").defaultChat), "groq updated default");
        check("Qwen/Qwen3.5-9B".equals(ModelCatalog.byId("together").defaultVision), "together updated vision default");

        check(ModelCatalog.isAnthropicHost("https://api.anthropic.com/v1"), "isAnthropicHost true for api.anthropic.com");
        check(!ModelCatalog.isAnthropicHost("https://proxy.example.com/anthropic.com/v1"), "isAnthropicHost false for proxy path");
        check("http://127.0.0.1:8765/v1".equals(MemoryStore.migrateLegacyClaudeSubUrl("claude_sub", "https://api.anthropic.com/v1", false)), "migrate legacy claude_sub chat url");
        check("".equals(MemoryStore.migrateLegacyClaudeSubUrl("claude_sub", "https://api.anthropic.com/v1", true)), "migrate legacy claude_sub same-vision url");
        check("http://127.0.0.1:8765/v1".equals(MemoryStore.migrateLegacyClaudeSubUrl("claude_sub", "https://api.anthropic.com/v1", false)), "migrate legacy claude_sub sep-vision url");
        check("https://proxy.example.com/anthropic.com/v1".equals(MemoryStore.migrateLegacyClaudeSubUrl("claude_sub", "https://proxy.example.com/anthropic.com/v1", false)), "preserve claude_sub proxy url with anthropic.com path");
        check("https://openrouter.ai/api/v1".equals(MemoryStore.computeEffectiveVisionBaseUrl("custom", "", "https://openrouter.ai/api/v1")), "custom blank vision url falls back to chat url");
        check("https://api.openai.com/v1".equals(MemoryStore.computeEffectiveVisionBaseUrl("openai", "", "https://openrouter.ai/api/v1")), "separate provider uses preset url");
        check(MemoryStore.visionInheritsChatUrl("same", ""), "same inherits chat url");
        check(MemoryStore.visionInheritsChatUrl("custom", ""), "custom blank inherits chat url");
        check(!MemoryStore.visionInheritsChatUrl("custom", "https://x.example/v1"), "custom explicit does not inherit chat url");
        check(!MemoryStore.visionInheritsChatUrl("openai", ""), "openai preset does not inherit chat url");

        // Free-tier enforcement, vision key origin isolation, and retired model migration
        check(AiClient.validateProviderModel("openrouter_free", "openai/gpt-6-luna") != null, "openrouter_free blocks paid model");
        check(AiClient.validateProviderModel("openrouter_free", "openrouter/free") == null, "openrouter_free allows openrouter/free");
        check(AiClient.validateProviderModel("openrouter_free", "google/gemma-4-31b-it:free") == null, "openrouter_free allows :free");

        check("vkey".equals(MemoryStore.resolveVisionApiKey("vkey", "https://openrouter.ai:443", "https://openrouter.ai/api/v1", "openai", "https://api.openai.com/v1", "https://api.openai.com/v1", "saved", "https://openrouter.ai/api/v1", "chat")), "explicit vision key matching origin wins");
        check("".equals(MemoryStore.resolveVisionApiKey("vkey", "https://openrouter.ai:443", "https://other.example/v1", "same", "", "", "", "https://other.example/v1", "chat")), "explicit vision key blocked on changed chat url");
        check("".equals(MemoryStore.resolveVisionApiKey("vkey", "https://openrouter.ai:443", "http://openrouter.ai/api/v1", "same", "", "", "", "http://openrouter.ai/api/v1", "chat")), "explicit vision key blocked on https->http downgrade");
        check("saved".equals(MemoryStore.resolveVisionApiKey("", "", "https://api.openai.com/v1", "openai", "https://api.openai.com/v1", "https://api.openai.com/v1", "saved", "https://openrouter.ai/api/v1", "chat")), "separate provider matching origin reuses key");
        check("".equals(MemoryStore.resolveVisionApiKey("", "", "http://api.openai.com/v1", "openai", "http://api.openai.com/v1", "https://api.openai.com/v1", "saved", "https://openrouter.ai/api/v1", "chat")), "separate provider https->http downgrade blocked");
        check("".equals(MemoryStore.resolveVisionApiKey("", "", "http://127.0.0.1:8080/v1", "openai", "http://127.0.0.1:8080/v1", "https://api.openai.com/v1", "saved", "https://openrouter.ai/api/v1", "chat")), "separate provider override host does not leak key");
        check("".equals(MemoryStore.resolveVisionApiKey("", "", "http://127.0.0.1:8080/v1", "custom", "http://127.0.0.1:8080/v1", "", "saved", "https://openrouter.ai/api/v1", "chat")), "custom vision provider does not leak saved key");
        check("chat".equals(MemoryStore.resolveVisionApiKey("", "", "https://openrouter.ai/api/v1", "same", "", "", "", "https://openrouter.ai/api/v1", "chat")), "same provider empty vision url reuses chat key");
        check("chat".equals(MemoryStore.resolveVisionApiKey("", "", "https://openrouter.ai/api/v1", "same", "https://openrouter.ai/api/v1", "", "", "https://openrouter.ai/api/v1", "chat")), "same provider matching origin reuses chat key");
        check("".equals(MemoryStore.resolveVisionApiKey("", "", "http://openrouter.ai/api/v1", "same", "http://openrouter.ai/api/v1", "", "", "https://openrouter.ai/api/v1", "chat")), "same provider https->http downgrade blocked");
        check("".equals(MemoryStore.resolveVisionApiKey("", "", "https://api.openai.com/v1", "same", "https://api.openai.com/v1", "", "", "https://openrouter.ai/api/v1", "chat")), "same provider override host does not leak chat key");

        check("openai/gpt-oss-120b".equals(MemoryStore.migrateRetiredModel("groq", "llama-3.3-70b-versatile", false)), "migrate retired groq 70b chat");
        check("openai/gpt-oss-120b".equals(MemoryStore.migrateRetiredModel("groq", "llama-3.1-8b-instant", false)), "migrate retired groq 8b chat");
        check("".equals(MemoryStore.migrateRetiredModel("groq", "llama-3.3-70b-versatile", true)), "migrate retired groq vision");
        check("Qwen/Qwen3.5-9B".equals(MemoryStore.migrateRetiredModel("together", "Qwen/Qwen2.5-VL-72B-Instruct", true)), "migrate retired together vision");
        check("gpt-6-luna".equals(MemoryStore.migrateRetiredModel("openai", "gpt-6-luna", false)), "active model preserved");

        // Legacy index migration
        check("openai".equals(ModelCatalog.legacyIdForIndex(1)), "legacy 1");
        check("ollama".equals(ModelCatalog.legacyIdForIndex(8)), "legacy 8");

        List<String> openAiModels = ModelCatalog.chatModels("openai");
        check(openAiModels.contains("gpt-6-luna"), "openai models updated");

        System.out.println("ALL ANDROID LOGIC TESTS PASSED");
    }
}
