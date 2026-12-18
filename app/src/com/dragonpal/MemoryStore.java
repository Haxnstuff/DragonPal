package com.dragonpal;

import android.content.Context;
import android.content.SharedPreferences;
import org.json.JSONArray;
import org.json.JSONObject;

import java.net.URI;
import java.util.HashSet;
import java.util.Locale;
import java.util.Set;

/** Settings, rolling memory, and mood. Thread-safe persistence via SharedPreferences. */
public class MemoryStore {
    public static final String PREFS = "dragon_prefs";
    public static final String MEMORY = "dragon_memory";
    private final SharedPreferences p;

    public MemoryStore(Context c) {
        p = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        migrateIfNeeded();
    }

    private synchronized void migrateIfNeeded() {
        int ver = p.getInt("schema_version", 1);
        if (ver >= 3 && p.contains("provider_id")) return;
        SharedPreferences.Editor ed = p.edit();
        String pid = p.getString("provider_id", "");

        if (ver < 2 || pid.isEmpty()) {
            Set<String> populatedKeys = new HashSet<>();

            for (int oldIdx = 0; oldIdx <= 8; oldIdx++) {
                String legacyKey = p.getString("key_" + oldIdx, "");
                if (!legacyKey.isEmpty()) {
                    String migratedPid = ModelCatalog.legacyIdForIndex(oldIdx);
                    if (p.getString("key_id_" + migratedPid, "").isEmpty()) {
                        ed.putString("key_id_" + migratedPid, legacyKey);
                    }
                    populatedKeys.add(migratedPid);
                    if ("openrouter".equals(migratedPid)) {
                        if (p.getString("key_id_openrouter_free", "").isEmpty()) {
                            ed.putString("key_id_openrouter_free", legacyKey);
                        }
                        populatedKeys.add("openrouter_free");
                    }
                }
            }
            String existingOrKey = p.getString("key_id_openrouter", "");
            if (!existingOrKey.isEmpty()) {
                populatedKeys.add("openrouter");
                if (p.getString("key_id_openrouter_free", "").isEmpty() && !populatedKeys.contains("openrouter_free")) {
                    ed.putString("key_id_openrouter_free", existingOrKey);
                    populatedKeys.add("openrouter_free");
                }
            }

            if (pid.isEmpty()) {
                String savedUrl = p.getString("base_url", "");
                String savedModel = p.getString("model", "");
                int oldIdx = p.getInt("provider", -1);
                if (!savedUrl.isEmpty()) {
                    pid = ModelCatalog.detectProviderId(savedUrl, savedModel);
                    if ("custom".equals(pid) && oldIdx >= 0 && oldIdx <= 8) {
                        pid = ModelCatalog.legacyIdForIndex(oldIdx);
                    }
                } else if (oldIdx >= 1 && oldIdx <= 8) {
                    pid = ModelCatalog.legacyIdForIndex(oldIdx);
                } else {
                    pid = "openrouter_free";
                }
                ed.putString("provider_id", pid);
                ed.putInt("provider", ModelCatalog.indexOfId(pid));
            }

            String singleLegacy = p.getString("api_key", "");
            if (!singleLegacy.isEmpty()) {
                if (!populatedKeys.contains(pid) && p.getString("key_id_" + pid, "").isEmpty()) {
                    ed.putString("key_id_" + pid, singleLegacy);
                }
                ed.remove("api_key");
            }
        }

        if (pid.isEmpty()) {
            pid = p.getString("provider_id", "openrouter_free");
            if (pid.isEmpty()) pid = "openrouter_free";
        }
        if (ver < 3) {
            String vpid = p.getString("vision_provider_id", "same");
            if (vpid == null || vpid.isEmpty()) vpid = "same";
            String effVpid = "same".equals(vpid) ? pid : vpid;
            if (p.contains("model")) {
                String savedModel = p.getString("model", "");
                String migrated = migrateRetiredModel(pid, savedModel, false);
                if (!migrated.equals(savedModel)) {
                    ed.putString("model", migrated);
                }
            }
            if (p.contains("vision_model")) {
                String savedVision = p.getString("vision_model", "");
                String migratedV = migrateRetiredModel(effVpid, savedVision, true);
                if (!migratedV.equals(savedVision)) {
                    ed.putString("vision_model", migratedV);
                }
            }

            String savedChatUrl = p.getString("base_url", "");
            String effChatUrl = savedChatUrl;
            boolean claudeSubChatMigrated = false;
            if ("claude_sub".equals(pid) && ModelCatalog.isAnthropicHost(savedChatUrl)) {
                effChatUrl = migrateLegacyClaudeSubUrl(pid, savedChatUrl, false);
                ed.putString("base_url", effChatUrl);
                String savedModel = p.getString("model", "");
                if (savedModel.isEmpty() || savedModel.startsWith("claude-")) {
                    ed.putString("model", "claude/haiku");
                }
                claudeSubChatMigrated = true;
            } else if (effChatUrl.isEmpty()) {
                effChatUrl = ModelCatalog.byId(pid).baseUrl;
            }

            String savedVUrl = p.getString("vision_base_url", "");
            boolean visionClaudeMigrated = false;
            if ("claude_sub".equals(effVpid) && ModelCatalog.isAnthropicHost(savedVUrl)) {
                String migratedVUrl = migrateLegacyClaudeSubUrl(effVpid, savedVUrl, "same".equals(vpid));
                ed.putString("vision_base_url", migratedVUrl);
                savedVUrl = migratedVUrl;
                String savedVision = p.getString("vision_model", "");
                if (savedVision.isEmpty() || savedVision.startsWith("claude-")) {
                    ed.putString("vision_model", "claude/haiku");
                }
                visionClaudeMigrated = true;
            }
            boolean inheritsChat = visionInheritsChatUrl(vpid, savedVUrl);
            if (!visionClaudeMigrated && claudeSubChatMigrated && inheritsChat) {
                String savedVision = p.getString("vision_model", "");
                if (savedVision.isEmpty() || savedVision.startsWith("claude-")) {
                    ed.putString("vision_model", "claude/haiku");
                }
            }

            String existingVKey = p.getString("vision_api_key", "");
            if (visionClaudeMigrated || (claudeSubChatMigrated && inheritsChat)) {
                if (!existingVKey.isEmpty() || p.contains("vision_key_origin")) {
                    ed.putString("vision_api_key", "");
                    ed.putString("vision_key_origin", "");
                }
            } else if (!existingVKey.isEmpty() && p.getString("vision_key_origin", "").isEmpty()) {
                String effVUrl = computeEffectiveVisionBaseUrl(vpid, savedVUrl, effChatUrl);
                ed.putString("vision_key_origin", extractOrigin(effVUrl));
            }
        }

        ed.putInt("schema_version", 3);
        ed.apply();
    }

    public static boolean visionInheritsChatUrl(String visionProviderId, String visionBaseUrl) {
        String v = visionBaseUrl == null ? "" : visionBaseUrl.trim();
        if (!v.isEmpty()) return false;
        String vpid = (visionProviderId == null || visionProviderId.isEmpty()) ? "same" : visionProviderId;
        return "same".equals(vpid) || ModelCatalog.byId(vpid).baseUrl.isEmpty();
    }

    public static String migrateLegacyClaudeSubUrl(
            String providerId, String savedUrl, boolean isVisionSameProvider) {
        if ("claude_sub".equals(providerId) && ModelCatalog.isAnthropicHost(savedUrl)) {
            return isVisionSameProvider ? "" : "http://127.0.0.1:8765/v1";
        }
        return savedUrl == null ? "" : savedUrl.trim();
    }

    public static String migrateRetiredModel(String providerId, String savedModel, boolean isVision) {
        if (savedModel == null) return "";
        String m = savedModel.trim();
        if ("groq".equals(providerId)
                && ("llama-3.3-70b-versatile".equals(m) || "llama-3.1-8b-instant".equals(m))) {
            return isVision ? "" : "openai/gpt-oss-120b";
        }
        if ("together".equals(providerId) && "Qwen/Qwen2.5-VL-72B-Instruct".equals(m)) {
            return "Qwen/Qwen3.5-9B";
        }
        return m;
    }

    public String providerId() {
        String pid = p.getString("provider_id", "openrouter_free");
        return (pid == null || pid.isEmpty()) ? "openrouter_free" : pid;
    }

    public void setProviderId(String id) {
        String valid = ModelCatalog.byId(id).id;
        p.edit()
                .putString("provider_id", valid)
                .putInt("provider", ModelCatalog.indexOfId(valid))
                .apply();
    }

    public int providerIndex() {
        return ModelCatalog.indexOfId(providerId());
    }

    public void setProviderIndex(int i) {
        setProviderId(ModelCatalog.preset(i).id);
    }

    public String apiKey() { return apiKeyForId(providerId()); }
    public void setApiKey(String v) { setApiKeyForId(providerId(), v); }

    public String apiKeyForId(String pid) {
        return p.getString("key_id_" + pid, "");
    }

    public void setApiKeyForId(String pid, String v) {
        p.edit().putString("key_id_" + pid, v == null ? "" : v.trim()).apply();
    }

    public String apiKeyFor(int provider) {
        return apiKeyForId(ModelCatalog.preset(provider).id);
    }

    public void setApiKeyFor(int provider, String v) {
        setApiKeyForId(ModelCatalog.preset(provider).id, v);
    }

    public void migrateLegacyKey(int provider) {
        String legacy = p.getString("api_key", "");
        String pid = ModelCatalog.preset(provider).id;
        if (!legacy.isEmpty() && apiKeyForId(pid).isEmpty()) {
            p.edit().putString("key_id_" + pid, legacy).remove("api_key").apply();
        }
    }

    public String lastError() { return p.getString("last_error", ""); }
    public void setLastError(String e) { p.edit().putString("last_error", e).apply(); }
    public void clearLastError() { p.edit().remove("last_error").apply(); }

    public String baseUrl() {
        String def = ModelCatalog.byId(providerId()).baseUrl;
        return p.getString("base_url", def);
    }

    public void setBaseUrl(String v) {
        p.edit().putString("base_url", v == null ? "" : v.trim()).apply();
    }

    public String model() {
        String def = ModelCatalog.byId(providerId()).defaultChat;
        if (def.isEmpty()) def = "openrouter/free";
        return p.getString("model", def);
    }

    public void setModel(String v) {
        p.edit().putString("model", v == null ? "" : v.trim()).apply();
    }

    public String visionProviderId() {
        String v = p.getString("vision_provider_id", "same");
        return (v == null || v.isEmpty()) ? "same" : v;
    }

    public void setVisionProviderId(String pid) {
        p.edit().putString("vision_provider_id", (pid == null || pid.isEmpty()) ? "same" : pid).apply();
    }

    public String effectiveVisionProviderId() {
        String v = visionProviderId();
        return "same".equals(v) ? providerId() : v;
    }

    public String visionModel() {
        String def = ModelCatalog.byId(effectiveVisionProviderId()).defaultVision;
        return p.getString("vision_model", def);
    }

    public void setVisionModel(String v) {
        p.edit().putString("vision_model", v == null ? "" : v.trim()).apply();
    }

    public String visionBaseUrl() { return p.getString("vision_base_url", ""); }
    public void setVisionBaseUrl(String v) {
        p.edit().putString("vision_base_url", v == null ? "" : v.trim()).apply();
    }

    public static String computeEffectiveVisionBaseUrl(
            String visionProviderId, String visionBaseUrl, String chatBaseUrl) {
        String v = visionBaseUrl == null ? "" : visionBaseUrl.trim();
        if (!v.isEmpty()) return v;
        String vpid = (visionProviderId == null || visionProviderId.isEmpty()) ? "same" : visionProviderId;
        if (!"same".equals(vpid)) {
            String presetUrl = ModelCatalog.byId(vpid).baseUrl;
            if (!presetUrl.isEmpty()) return presetUrl;
        }
        return chatBaseUrl == null ? "" : chatBaseUrl.trim();
    }

    public String effectiveVisionBaseUrl() {
        return computeEffectiveVisionBaseUrl(visionProviderId(), visionBaseUrl(), baseUrl());
    }

    public String visionApiKey() { return p.getString("vision_api_key", ""); }
    public String visionKeyOrigin() { return p.getString("vision_key_origin", ""); }
    public String effectiveVisionOrigin() { return extractOrigin(effectiveVisionBaseUrl()); }

    public void setVisionApiKey(String v) {
        String clean = v == null ? "" : v.trim();
        String origin = clean.isEmpty() ? "" : effectiveVisionOrigin();
        p.edit()
                .putString("vision_api_key", clean)
                .putString("vision_key_origin", origin)
                .apply();
    }

    public static String resolveVisionApiKey(
            String explicitVisionKey,
            String explicitVisionKeyOrigin,
            String effectiveVisionBaseUrl,
            String visionProviderId,
            String visionBaseUrl,
            String visionPresetBaseUrl,
            String savedVisionProviderKey,
            String chatBaseUrl,
            String chatApiKey) {
        if (explicitVisionKey != null && !explicitVisionKey.isEmpty()) {
            if (explicitVisionKeyOrigin != null && !explicitVisionKeyOrigin.isEmpty()) {
                String effOrigin = extractOrigin(effectiveVisionBaseUrl);
                if (effOrigin.isEmpty() || !effOrigin.equals(explicitVisionKeyOrigin)) {
                    return "";
                }
            }
            return explicitVisionKey;
        }
        String vpid = (visionProviderId == null || visionProviderId.isEmpty()) ? "same" : visionProviderId;
        String vbase = visionBaseUrl == null ? "" : visionBaseUrl.trim();
        if (!"same".equals(vpid)) {
            if (!vbase.isEmpty()) {
                String vorig = extractOrigin(vbase);
                String porig = extractOrigin(visionPresetBaseUrl);
                if (vorig.isEmpty() || porig.isEmpty() || !vorig.equals(porig)) {
                    return "";
                }
            }
            return savedVisionProviderKey == null ? "" : savedVisionProviderKey;
        }
        if (!vbase.isEmpty()) {
            String vorig = extractOrigin(vbase);
            String corig = extractOrigin(chatBaseUrl);
            if (vorig.isEmpty() || corig.isEmpty() || !vorig.equals(corig)) {
                return "";
            }
        }
        return chatApiKey == null ? "" : chatApiKey;
    }

    public String effectiveVisionApiKey() {
        String vpid = visionProviderId();
        String presetBase = "same".equals(vpid) ? "" : ModelCatalog.byId(vpid).baseUrl;
        String savedVKey = "same".equals(vpid) ? "" : apiKeyForId(vpid);
        return resolveVisionApiKey(
                visionApiKey(), visionKeyOrigin(), effectiveVisionBaseUrl(),
                vpid, visionBaseUrl(), presetBase, savedVKey, baseUrl(), apiKey());
    }

    private static String extractOrigin(String rawUrl) {
        if (rawUrl == null || rawUrl.trim().isEmpty()) return "";
        String u = rawUrl.trim();
        if (!u.contains("://")) u = "http://" + u;
        try {
            URI uri = URI.create(u);
            String host = uri.getHost();
            if (host == null || host.isEmpty()) return "";
            String scheme = uri.getScheme() == null ? "http" : uri.getScheme().toLowerCase(Locale.US);
            int port = uri.getPort();
            if (port < 0) {
                if ("https".equals(scheme)) port = 443;
                else if ("http".equals(scheme)) port = 80;
            }
            return scheme + "://" + host.toLowerCase(Locale.US) + ":" + port;
        } catch (Exception e) {
            return "";
        }
    }

    public String dragonName() {
        String n = p.getString("name", "Ember");
        if (n == null) return "Ember";
        String t = n.trim();
        return t.isEmpty() ? "Ember" : t;
    }

    public void setDragonName(String v) {
        String t = v == null ? "" : v.trim();
        p.edit().putString("name", t.isEmpty() ? "Ember" : t).apply();
    }

    public int maxTokens() { return p.getInt("max_tokens", 400); }

    public boolean roaming() { return p.getBoolean("roaming", false); }
    public void setRoaming(boolean v) { p.edit().putBoolean("roaming", v).apply(); }

    public boolean ttsEnabled() { return p.getBoolean("tts_enabled", true); }
    public void setTtsEnabled(boolean v) { p.edit().putBoolean("tts_enabled", v).apply(); }

    public boolean typedReactionsEnabled() { return p.getBoolean("typed_reactions", false); }
    public void setTypedReactionsEnabled(boolean v) { p.edit().putBoolean("typed_reactions", v).apply(); }

    public String mood() { return p.getString("mood", "happy"); }
    public void setMood(String v) { p.edit().putString("mood", v).apply(); }

    public synchronized void remember(String role, String text) {
        try {
            JSONArray a = history();
            JSONObject o = new JSONObject();
            o.put("role", role);
            o.put("text", text);
            a.put(o);
            while (a.length() > 40) a.remove(0);
            p.edit().putString(MEMORY, a.toString()).apply();
        } catch (Exception ignored) {}
    }

    public synchronized JSONArray history() {
        String s = p.getString(MEMORY, "[]");
        try { return new JSONArray(s); } catch (Exception e) { return new JSONArray(); }
    }

    public synchronized String recent(int n) {
        try {
            JSONArray a = history();
            int start = Math.max(0, a.length() - n);
            StringBuilder sb = new StringBuilder();
            for (int i = start; i < a.length(); i++) {
                JSONObject o = a.getJSONObject(i);
                String t = o.getString("text");
                if (t.length() > 160) t = t.substring(0, 160) + "...";
                sb.append(o.getString("role")).append(": ").append(t).append("\n");
            }
            return sb.toString();
        } catch (Exception e) { return ""; }
    }

    public synchronized void resetMemory() {
        p.edit().remove(MEMORY).remove("mood").apply();
    }
}
