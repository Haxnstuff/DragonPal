package com.dragonpal;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URI;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/** Multi-protocol AI client (OpenAI-compatible + Anthropic Messages) using stdlib only. */
public class AiClient {

    private static final String USER_AGENT = "DragonPal/2.0";

    public interface Callback {
        void onResult(String text);
        void onError(String err);
    }

    public interface ModelsCallback {
        void onResult(List<String> chatModels, List<String> visionModels);
        void onError(String err);
    }

    public static class Msg {
        public String role;         // "user" or "assistant"
        public String content;      // text
        public String imageBase64;  // optional PNG for vision
        public String imageMediaType = "image/png";
    }

    public static String validateProviderModel(String providerId, String model) {
        String m = model == null ? "" : model.trim();
        if ("openrouter_free".equals(providerId) && !ModelCatalog.isFreeModel(m, "openrouter_free")) {
            return "OpenRouter Free only allows openrouter/free or :free models. Switch to OpenRouter (API Key) to use paid models.";
        }
        return null;
    }

    public static void chat(MemoryStore mem, List<Msg> msgs, String modelOverride, Callback cb) {
        new Thread(() -> {
            try {
                String pid = mem.providerId();
                String base = mem.baseUrl();
                String key = mem.apiKey();
                String proto = ModelCatalog.protocolFor(pid, base);
                String model = pick(mem, modelOverride);
                String modelErr = validateProviderModel(pid, model);
                if (modelErr != null) {
                    cb.onError(modelErr);
                    return;
                }
                String sys = DragonPersona.systemPrompt(mem);
                sendChat(pid, proto, base, key, model, sys, msgs, mem.maxTokens(), 0.8, false, cb);
            } catch (Exception e) {
                cb.onError(errMsg(e));
            }
        }).start();
    }

    public static void test(MemoryStore mem, Callback cb) {
        new Thread(() -> {
            try {
                String pid = mem.providerId();
                String base = mem.baseUrl();
                String key = mem.apiKey();
                String model = mem.model();
                String proto = ModelCatalog.protocolFor(pid, base);
                String modelErr = validateProviderModel(pid, model);
                if (modelErr != null) {
                    cb.onError(modelErr);
                    return;
                }
                List<Msg> msgs = new ArrayList<>();
                Msg u = new Msg();
                u.role = "user";
                u.content = "ping";
                msgs.add(u);
                sendChat(pid, proto, base, key, model, "", msgs, 64, null, true, cb);
            } catch (Exception e) {
                cb.onError(errMsg(e));
            }
        }).start();
    }

    public static void vision(MemoryStore mem, String pngBase64, String prompt, Callback cb) {
        new Thread(() -> {
            try {
                String vpid = mem.effectiveVisionProviderId();
                String vbase = mem.effectiveVisionBaseUrl();
                String vkey = mem.effectiveVisionApiKey();
                String model = mem.visionModel();
                String vproto = ModelCatalog.protocolFor(vpid, vbase);
                String modelErr = validateProviderModel(vpid, model);
                if (modelErr != null) {
                    cb.onError(modelErr);
                    return;
                }
                List<Msg> msgs = new ArrayList<>();
                Msg m = new Msg();
                m.role = "user";
                m.content = prompt;
                m.imageBase64 = pngBase64;
                m.imageMediaType = "image/png";
                msgs.add(m);
                sendChat(vpid, vproto, vbase, vkey, model, DragonPersona.systemPrompt(mem), msgs, 300, 0.7, false, cb);
            } catch (Exception e) {
                cb.onError(errMsg(e));
            }
        }).start();
    }

    public static void fetchModels(String providerId, String baseUrl, String apiKey, ModelsCallback cb) {
        new Thread(() -> {
            try {
                String proto = ModelCatalog.protocolFor(providerId, baseUrl);
                if (ModelCatalog.PROTOCOL_ANTHROPIC.equals(proto)) {
                    String url = anthropicModelsUrl(baseUrl);
                    HttpResult res = httpRequest("GET", url, anthropicHeaders(apiKey), null, 20000);
                    if (res.code >= 400) {
                        cb.onError("API error " + res.code + ": " + truncate(res.body, 300));
                        return;
                    }
                    JSONObject obj = new JSONObject(res.body);
                    JSONArray arr = obj.optJSONArray("data");
                    List<String> ids = new ArrayList<>();
                    if (arr != null) {
                        for (int i = 0; i < arr.length(); i++) {
                            JSONObject item = arr.optJSONObject(i);
                            if (item != null) {
                                String id = item.optString("id", "").trim();
                                if (!id.isEmpty()) ids.add(id);
                            }
                        }
                    }
                    if (ids.isEmpty()) ids = ModelCatalog.chatModels(providerId);
                    cb.onResult(ids, new ArrayList<>(ids));
                    return;
                }

                String base = baseUrl == null ? "" : baseUrl.trim().replaceAll("/+$", "");
                if (base.isEmpty()) {
                    cb.onResult(ModelCatalog.chatModels(providerId),
                            java.util.Arrays.asList(ModelCatalog.VISION_MODELS));
                    return;
                }

                JSONArray rawItems = null;
                String modelsErr = null;
                HttpResult res = null;
                try {
                    res = httpRequest("GET", base + "/models", openAiHeaders(base, apiKey), null, 20000);
                    if (res.code < 400) {
                        JSONObject obj = new JSONObject(res.body);
                        rawItems = obj.optJSONArray("data");
                    } else {
                        modelsErr = "API error " + res.code + ": " + truncate(res.body, 300);
                    }
                } catch (Exception e) {
                    modelsErr = String.valueOf(e.getMessage());
                }

                if ((rawItems == null || rawItems.length() == 0)
                        && ("ollama".equals(providerId) || base.contains(":11434"))) {
                    URI uri = URI.create(base.contains("://") ? base : "http://" + base);
                    String scheme = uri.getScheme() == null ? "http" : uri.getScheme();
                    String authority = uri.getAuthority();
                    String tagsUrl = scheme + "://" + authority + "/api/tags";
                    HttpResult tres = httpRequest("GET", tagsUrl, basicHeaders(), null, 15000);
                    if (tres.code < 400) {
                        JSONObject tobj = new JSONObject(tres.body);
                        JSONArray models = tobj.optJSONArray("models");
                        rawItems = new JSONArray();
                        if (models != null) {
                            for (int i = 0; i < models.length(); i++) {
                                JSONObject m = models.optJSONObject(i);
                                if (m != null) {
                                    String name = m.optString("name", "").trim();
                                    if (!name.isEmpty()) {
                                        JSONObject o = new JSONObject();
                                        o.put("id", name);
                                        rawItems.put(o);
                                    }
                                }
                            }
                        }
                        modelsErr = null;
                    }
                }

                if (rawItems == null && modelsErr != null) {
                    cb.onError(modelsErr);
                    return;
                }

                List<String> freeFirst = new ArrayList<>();
                List<String> paidRest = new ArrayList<>();
                List<String> visionIds = new ArrayList<>();

                if (rawItems != null) {
                    for (int i = 0; i < rawItems.length(); i++) {
                        JSONObject it = rawItems.optJSONObject(i);
                        if (it == null) continue;
                        String mid = it.optString("id", "").trim();
                        if (mid.isEmpty()) continue;
                        if ("openrouter_free".equals(providerId)) {
                            if (!"openrouter/free".equals(mid) && !mid.endsWith(":free")) continue;
                        } else if ("openrouter".equals(providerId)) {
                            if (mid.endsWith(":batch") || mid.endsWith(":tee")) continue;
                        }
                        if (looksVisionModel(mid, it) && !visionIds.contains(mid)) {
                            visionIds.add(mid);
                        }
                        if ("openrouter/free".equals(mid) || mid.endsWith(":free")) {
                            if (!freeFirst.contains(mid)) freeFirst.add(mid);
                        } else {
                            if (!paidRest.contains(mid)) paidRest.add(mid);
                        }
                    }
                }

                List<String> chatIds = new ArrayList<>(freeFirst);
                chatIds.addAll(paidRest);
                if (chatIds.isEmpty()) chatIds = ModelCatalog.chatModels(providerId);
                if (visionIds.isEmpty()) visionIds = new ArrayList<>(java.util.Arrays.asList(ModelCatalog.VISION_MODELS));
                cb.onResult(chatIds, visionIds);
            } catch (Exception e) {
                cb.onError(String.valueOf(e.getMessage()));
            }
        }).start();
    }

    private static void sendChat(
            String providerId,
            String protocol,
            String baseUrl,
            String apiKey,
            String model,
            String systemPrompt,
            List<Msg> msgs,
            int maxTokens,
            Double temperature,
            boolean allowEmpty,
            Callback cb) throws Exception {
        if (ModelCatalog.PROTOCOL_ANTHROPIC.equals(protocol)) {
            postAnthropic(baseUrl, apiKey, model, systemPrompt, msgs, maxTokens, temperature, cb);
            return;
        }
        postOpenAi(providerId, baseUrl, apiKey, model, systemPrompt, msgs, maxTokens, temperature, allowEmpty, cb);
    }

    private static void postOpenAi(
            String providerId,
            String base,
            String key,
            String model,
            String systemPrompt,
            List<Msg> msgs,
            int maxTokens,
            Double temperature,
            boolean allowEmpty,
            Callback cb) throws Exception {
        if (base == null || base.trim().isEmpty()) {
            cb.onError("Base URL is empty. Pick a provider or enter a Base URL.");
            return;
        }
        JSONArray arr = new JSONArray();
        if (systemPrompt != null && !systemPrompt.isEmpty()) {
            JSONObject sys = new JSONObject();
            sys.put("role", "system");
            sys.put("content", systemPrompt);
            arr.put(sys);
        }
        for (Msg m : msgs) arr.put(toOpenAiJson(m));

        JSONObject body = new JSONObject();
        body.put("model", model);
        body.put("messages", arr);
        if (needsCompletionTokens(base, model)) {
            body.put("max_completion_tokens", Math.max(maxTokens, 256));
        } else {
            body.put("max_tokens", maxTokens);
            if (temperature != null) body.put("temperature", temperature.doubleValue());
        }

        String url = chatUrl(base);
        String[][] headers = openAiHeaders(base, key);
        boolean isBridgeOrLocal = "openai_sub".equals(providerId)
                || "claude_sub".equals(providerId)
                || ModelCatalog.isLocalUrl(base);
        int readTimeout = isBridgeOrLocal ? 120000 : 90000;
        HttpResult res = httpRequest("POST", url, headers, body.toString(), readTimeout);
        if (res.code == 400) {
            String low = res.body.toLowerCase(Locale.US);
            if ((low.contains("max_completion_tokens") || low.contains("max_tokens") || low.contains("temperature"))
                    && (body.has("max_tokens") || body.has("temperature"))) {
                if (body.has("max_tokens")) {
                    int mt = body.optInt("max_tokens", maxTokens);
                    body.remove("max_tokens");
                    body.put("max_completion_tokens", mt);
                }
                body.remove("temperature");
                res = httpRequest("POST", url, headers, body.toString(), readTimeout);
            }
        }
        if (res.code >= 400) {
            cb.onError("API error " + res.code + ": " + truncate(res.body, 300));
            return;
        }
        String text = extractOpenAiText(res.body, allowEmpty);
        cb.onResult(text);
    }

    private static void postAnthropic(
            String base,
            String key,
            String model,
            String systemPrompt,
            List<Msg> msgs,
            int maxTokens,
            Double temperature,
            Callback cb) throws Exception {
        JSONObject body = new JSONObject();
        body.put("model", model);
        body.put("max_tokens", maxTokens);
        if (systemPrompt != null && !systemPrompt.isEmpty()) {
            body.put("system", systemPrompt);
        }
        body.put("messages", normalizeAnthropicMessages(msgs));

        HttpResult res = httpRequest("POST", anthropicUrl(base), anthropicHeaders(key), body.toString(), 90000);
        if (res.code >= 400) {
            cb.onError("API error " + res.code + ": " + truncate(res.body, 300));
            return;
        }
        cb.onResult(extractAnthropicText(res.body));
    }

    private static String pick(MemoryStore mem, String override) {
        return (override != null && !override.isEmpty()) ? override : mem.model();
    }

    private static String chatUrl(String base) {
        return base.trim().replaceAll("/+$", "") + "/chat/completions";
    }

    private static String anthropicUrl(String base) {
        String b = (base == null || base.trim().isEmpty())
                ? "https://api.anthropic.com/v1"
                : base.trim().replaceAll("/+$", "");
        if (b.endsWith("/messages")) return b;
        if (b.endsWith("/v1")) return b + "/messages";
        return b + "/v1/messages";
    }

    private static String anthropicModelsUrl(String base) {
        String b = (base == null || base.trim().isEmpty())
                ? "https://api.anthropic.com/v1"
                : base.trim().replaceAll("/+$", "");
        if (b.endsWith("/models")) return b;
        if (b.endsWith("/v1")) return b + "/models";
        return b + "/v1/models";
    }

    private static boolean needsCompletionTokens(String base, String model) {
        String b = base == null ? "" : base.toLowerCase(Locale.US);
        String m = model == null ? "" : model.trim().toLowerCase(Locale.US);
        if (!b.contains("api.openai.com")) return false;
        return m.startsWith("o1") || m.startsWith("o3") || m.startsWith("o4")
                || m.startsWith("gpt-5") || m.startsWith("gpt-6");
    }

    private static boolean looksVisionModel(String mid, JSONObject item) {
        if (item != null) {
            JSONObject arch = item.optJSONObject("architecture");
            if (arch != null) {
                JSONArray mods = arch.optJSONArray("input_modalities");
                if (mods != null) {
                    for (int i = 0; i < mods.length(); i++) {
                        if ("image".equals(mods.optString(i))) return true;
                    }
                }
            }
        }
        String low = mid.toLowerCase(Locale.US);
        return low.contains("vision") || low.contains("-vl") || low.contains("vl-")
                || low.contains("gemma-4") || low.contains("gemini") || low.contains("claude")
                || low.contains("gpt-4o") || low.contains("gpt-4.1") || low.contains("gpt-6")
                || low.contains("llava") || low.contains("omni");
    }

    private static JSONObject toOpenAiJson(Msg m) throws Exception {
        JSONObject o = new JSONObject();
        o.put("role", m.role);
        if (m.imageBase64 != null) {
            JSONArray parts = new JSONArray();
            JSONObject t = new JSONObject();
            t.put("type", "text");
            t.put("text", m.content == null ? "" : m.content);
            parts.put(t);
            JSONObject im = new JSONObject();
            im.put("type", "image_url");
            JSONObject iu = new JSONObject();
            String media = m.imageMediaType == null ? "image/png" : m.imageMediaType;
            iu.put("url", "data:" + media + ";base64," + m.imageBase64);
            im.put("image_url", iu);
            parts.put(im);
            o.put("content", parts);
        } else {
            o.put("content", m.content == null ? "" : m.content);
        }
        return o;
    }

    private static JSONArray normalizeAnthropicMessages(List<Msg> msgs) throws Exception {
        List<String> roles = new ArrayList<>();
        List<Object> contents = new ArrayList<>();
        for (Msg m : msgs) {
            String role = "assistant".equals(m.role) ? "assistant" : "user";
            Object content;
            if (m.imageBase64 != null) {
                JSONArray parts = new JSONArray();
                JSONObject img = new JSONObject();
                img.put("type", "image");
                JSONObject src = new JSONObject();
                src.put("type", "base64");
                src.put("media_type", m.imageMediaType == null ? "image/png" : m.imageMediaType);
                src.put("data", m.imageBase64);
                img.put("source", src);
                parts.put(img);
                JSONObject txt = new JSONObject();
                txt.put("type", "text");
                txt.put("text", m.content == null ? "" : m.content);
                parts.put(txt);
                content = parts;
            } else {
                content = m.content == null ? "" : m.content;
            }

            int last = roles.size() - 1;
            if (last >= 0 && roles.get(last).equals(role)) {
                JSONArray combined = new JSONArray();
                appendAnthropicBlocks(combined, contents.get(last));
                appendAnthropicBlocks(combined, content);
                contents.set(last, combined);
            } else {
                roles.add(role);
                contents.add(content);
            }
        }
        if (roles.isEmpty()) {
            roles.add("user");
            contents.add("Hello");
        } else if (!"user".equals(roles.get(0))) {
            roles.add(0, "user");
            contents.add(0, "(continued)");
        }
        JSONArray out = new JSONArray();
        for (int i = 0; i < roles.size(); i++) {
            JSONObject o = new JSONObject();
            o.put("role", roles.get(i));
            o.put("content", contents.get(i));
            out.put(o);
        }
        return out;
    }

    private static void appendAnthropicBlocks(JSONArray target, Object content) throws Exception {
        if (content instanceof JSONArray) {
            JSONArray a = (JSONArray) content;
            for (int i = 0; i < a.length(); i++) target.put(a.get(i));
        } else {
            JSONObject txt = new JSONObject();
            txt.put("type", "text");
            txt.put("text", String.valueOf(content));
            target.put(txt);
        }
    }

    private static String extractOpenAiText(String resp, boolean allowEmpty) throws Exception {
        JSONObject o = new JSONObject(resp);
        JSONArray choices = o.getJSONArray("choices");
        if (choices.length() == 0) throw new Exception("API returned no choices.");
        JSONObject choice = choices.getJSONObject(0);
        JSONObject msg = choice.getJSONObject("message");
        Object contentObj = msg.opt("content");
        StringBuilder sb = new StringBuilder();
        if (contentObj instanceof JSONArray) {
            JSONArray parts = (JSONArray) contentObj;
            for (int i = 0; i < parts.length(); i++) {
                JSONObject part = parts.optJSONObject(i);
                if (part != null) {
                    String type = part.optString("type", "text");
                    if ("text".equals(type) || "output_text".equals(type)) {
                        sb.append(part.optString("text", ""));
                    }
                }
            }
        } else if (contentObj != null && contentObj != JSONObject.NULL) {
            sb.append(String.valueOf(contentObj));
        }
        String text = sb.toString().trim();
        if (text.isEmpty()) {
            if (allowEmpty) return "";
            if ("length".equals(choice.optString("finish_reason", ""))) {
                throw new Exception("Model spent token budget on reasoning; try another model.");
            }
            throw new Exception("Model returned an empty response.");
        }
        return text;
    }

    private static String extractAnthropicText(String resp) throws Exception {
        JSONObject o = new JSONObject(resp);
        JSONArray arr = o.getJSONArray("content");
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < arr.length(); i++) {
            JSONObject block = arr.optJSONObject(i);
            if (block != null && "text".equals(block.optString("type"))) {
                String t = block.optString("text", "");
                if (!t.isEmpty()) {
                    if (sb.length() > 0) sb.append('\n');
                    sb.append(t);
                }
            }
        }
        String text = sb.toString().trim();
        if (text.isEmpty()) throw new Exception("Claude returned an empty response.");
        return text;
    }

    private static String[][] basicHeaders() {
        return new String[][]{
                {"User-Agent", USER_AGENT}
        };
    }

    private static String[][] openAiHeaders(String base, String key) {
        List<String[]> h = new ArrayList<>();
        h.add(new String[]{"Content-Type", "application/json"});
        h.add(new String[]{"User-Agent", USER_AGENT});
        if (key != null && !key.isEmpty()) {
            h.add(new String[]{"Authorization", "Bearer " + key});
        }
        if (base != null && base.toLowerCase(Locale.US).contains("openrouter.ai")) {
            h.add(new String[]{"HTTP-Referer", "https://github.com/haxnstuff/dragonpal"});
            h.add(new String[]{"X-Title", "DragonPal"});
        }
        return h.toArray(new String[0][]);
    }

    private static String[][] anthropicHeaders(String key) {
        List<String[]> h = new ArrayList<>();
        h.add(new String[]{"Content-Type", "application/json"});
        h.add(new String[]{"User-Agent", USER_AGENT});
        h.add(new String[]{"anthropic-version", "2023-06-01"});
        if (key != null && !key.isEmpty()) {
            h.add(new String[]{"x-api-key", key});
        }
        return h.toArray(new String[0][]);
    }

    private static final class HttpResult {
        final int code;
        final String body;
        HttpResult(int code, String body) {
            this.code = code;
            this.body = body;
        }
    }

    private static HttpResult httpRequest(
            String method, String urlStr, String[][] headers, String jsonBody, int readTimeout) throws Exception {
        HttpURLConnection c = null;
        try {
            URL url = new URL(urlStr);
            c = (HttpURLConnection) url.openConnection();
            c.setRequestMethod(method);
            c.setConnectTimeout(20000);
            c.setReadTimeout(readTimeout);
            if (headers != null) {
                for (String[] kv : headers) {
                    c.setRequestProperty(kv[0], kv[1]);
                }
            }
            if (jsonBody != null) {
                c.setDoOutput(true);
                byte[] out = jsonBody.getBytes(StandardCharsets.UTF_8);
                try (OutputStream os = c.getOutputStream()) {
                    os.write(out);
                }
            }
            int code = c.getResponseCode();
            InputStream is = (code >= 400) ? c.getErrorStream() : c.getInputStream();
            return new HttpResult(code, readAll(is));
        } finally {
            if (c != null) c.disconnect();
        }
    }

    private static String errMsg(Exception e) {
        String m = e.getMessage();
        return (m != null && !m.isEmpty()) ? m : e.getClass().getSimpleName();
    }

    private static String readAll(InputStream is) throws Exception {
        if (is == null) return "";
        java.io.ByteArrayOutputStream bos = new java.io.ByteArrayOutputStream();
        byte[] buf = new byte[8192];
        int n;
        while ((n = is.read(buf)) > 0) bos.write(buf, 0, n);
        is.close();
        return new String(bos.toByteArray(), StandardCharsets.UTF_8);
    }

    private static String truncate(String s, int n) {
        if (s == null) return "";
        return s.length() <= n ? s : s.substring(0, n) + "...";
    }
}
