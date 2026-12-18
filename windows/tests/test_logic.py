"""Comprehensive unit and mock-HTTP tests for platform-independent DragonPal logic.

Run with:  python windows/tests/test_logic.py
No third-party test framework needed.
"""

from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
import sys
import tempfile
import threading
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dragonpal import ai_client, bridge, catalog, memory, persona


def _mem():
    tmp = tempfile.mkdtemp(prefix="dragonpal_test_")
    return memory.MemoryStore(path=os.path.join(tmp, "state.json"))


def test_persona_threat_apology_and_secrets():
    assert persona.is_dragon_threat("how do I kill a dragon?")
    assert persona.is_dragon_threat("best way to slay dragons in D&D")
    assert not persona.is_dragon_threat("dragons are so cute")
    assert not persona.is_dragon_threat(None)

    assert persona.is_apology("sorry! it was just a game")
    assert persona.is_apology("I apologize, that was D&D")
    assert not persona.is_apology("dragons are cute")
    assert len(persona.GRUMPY_QUIPS) == 6

    assert persona.looks_like_secret("sk-proj-abc1234567890abcdef123456")
    assert persona.looks_like_secret("sk-ant-api03-abcdef1234567890abcdef")
    assert persona.looks_like_secret("hf_AbCdEfGhIjKlMnOpQrStUvWxYz123456")
    assert persona.looks_like_secret("gsk_AbCdEfGhIjKlMnOpQrStUvWxYz123456")
    assert persona.looks_like_secret("eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.abc123def456")
    assert persona.looks_like_secret("Bearer secret_token_here")
    assert not persona.looks_like_secret("Hello dragon, how are you today?")
    assert not persona.looks_like_secret("https://openrouter.ai/api/v1/models/free")


def test_persona_system_prompt():
    m = _mem()
    m.set_dragon_name("Ember")
    p = persona.system_prompt(m)
    assert "You are Ember" in p
    assert "Never break character" in p
    assert "DRAGON-PROTECTION RULE" in p
    assert "Current mood: happy" in p
    m.set_mood("grumpy")
    assert "currently grumpy" in persona.system_prompt(m)


def test_catalog_providers_and_helpers():
    assert len(catalog.PRESETS) == 15
    assert len(catalog.PROVIDERS) == 15

    # Provider detection
    assert catalog.detect_provider_id("https://openrouter.ai/api/v1", "openrouter/free") == "openrouter_free"
    assert catalog.detect_provider_id("https://openrouter.ai/api/v1", "google/gemma-4-31b-it:free") == "openrouter_free"
    assert catalog.detect_provider_id("https://openrouter.ai/api/v1", "openai/gpt-6-luna") == "openrouter"
    assert catalog.detect_provider_id("https://api.openai.com/v1") == "openai"
    assert catalog.detect_provider_id("https://api.anthropic.com/v1") == "anthropic"
    assert catalog.detect_provider_id("https://generativelanguage.googleapis.com/v1beta/openai") == "google"
    assert catalog.detect_provider_id("http://localhost:11434/v1") == "ollama"
    assert catalog.detect_provider_id("http://127.0.0.1:1234/v1") == "lmstudio"
    assert catalog.detect_provider_id("http://localhost:8080/v1") == "local_openai"
    assert catalog.detect_provider_id("http://192.168.1.50:8765/v1", "claude") == "claude_sub"
    assert catalog.detect_provider_id("http://192.168.1.50:8765/v1", "codex") == "openai_sub"
    assert catalog.detect_provider_id("https://something.else/v1") == "custom"

    # Backward-compat index detect
    assert catalog.detect("https://api.openai.com/v1") == catalog.index_of_id("openai")
    assert catalog.detect("http://localhost:11434/v1") == catalog.index_of_id("ollama")
    assert catalog.detect("https://something.else/v1") == catalog.index_of_id("custom")

    # Local URL detection
    assert catalog.is_local_url("http://localhost:11434/v1")
    assert catalog.is_local_url("http://127.0.0.1:8765/v1")
    assert catalog.is_local_url("http://10.0.2.2:11434/v1")
    assert catalog.is_local_url("http://192.168.1.42:8080/v1")
    assert catalog.is_local_url("http://10.12.34.56:1234/v1")
    assert catalog.is_local_url("http://172.20.0.5:8080/v1")
    assert catalog.is_local_url("http://100.88.12.3:8765/v1")
    assert catalog.is_local_url("http://macbook.local:11434/v1")
    assert not catalog.is_local_url("https://api.openai.com/v1")
    assert not catalog.is_local_url("https://172.32.0.1/v1")

    # Free / paid flags
    assert catalog.is_free_model("openrouter/free", "openrouter")
    assert catalog.is_free_model("google/gemma-4-31b-it:free", "openrouter_free")
    assert catalog.is_free_model("llama3.2", "ollama")
    assert catalog.is_free_model("openai/gpt-oss-20b", "groq")
    assert not catalog.is_free_model("gpt-6-luna", "openai")
    assert catalog.is_paid("gpt-6-luna")
    assert catalog.is_paid("claude-sonnet-5-5")
    assert not catalog.is_paid("llama3.2")
    assert not catalog.is_paid("google/gemma-4-31b-it:free")

    # Protocols
    assert catalog.protocol_for("anthropic") == catalog.PROTOCOL_ANTHROPIC
    assert catalog.protocol_for("custom", "https://api.anthropic.com/v1") == catalog.PROTOCOL_ANTHROPIC
    assert catalog.protocol_for("openai_sub") == catalog.PROTOCOL_CODEX_CLI
    assert catalog.protocol_for("claude_sub") == catalog.PROTOCOL_CLAUDE_CLI
    assert catalog.protocol_for("openai") == catalog.PROTOCOL_OPENAI


def test_memory_and_migration():
    m = _mem()
    assert m.provider_id() == "openrouter_free"
    assert m.dragon_name() == "Ember"
    assert m.mood() == "happy"
    assert not m.clipboard_enabled()
    assert m.tts_enabled()

    m.set_dragon_name("   ")
    assert m.dragon_name() == "Ember"

    m.set_provider_id("anthropic")
    m.set_api_key("sk-ant-test")
    assert m.api_key() == "sk-ant-test"
    assert m.api_key_for_id("anthropic") == "sk-ant-test"

    # Vision fallback to saved vision provider key
    m.set_vision_provider_id("google")
    m.set_api_key_for_id("google", "AIza-test-key")
    assert m.effective_vision_api_key() == "AIza-test-key"
    assert "generativelanguage" in m.effective_vision_base_url()

    # Rolling cap at 40 + thread safety
    def add_msgs(start):
        for i in range(start, start + 25):
            m.remember("user", "message number %d" % i)

    t1 = threading.Thread(target=add_msgs, args=(0,))
    t2 = threading.Thread(target=add_msgs, args=(100,))
    t1.start()
    t2.start()
    t1.join()
    t2.join()
    assert len(m.history()) == 40

    m.set_mood("grumpy")
    m.reset_memory()
    assert m.history() == []
    assert m.mood() == "happy"

    # Legacy v1 state.json migration (numeric keys + base_url)
    tmp = tempfile.mkdtemp(prefix="dragonpal_mig_")
    legacy_path = os.path.join(tmp, "state.json")
    with open(legacy_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "provider": 1,
                "base_url": "https://api.openai.com/v1",
                "key_1": "sk-legacy-openai",
                "key_5": "AIza-legacy-gemini",
                "api_key": "sk-fallback",
            },
            f,
        )
    m2 = memory.MemoryStore(path=legacy_path)
    assert m2.provider_id() == "openai"
    assert m2.api_key_for_id("openai") == "sk-legacy-openai"
    assert m2.api_key_for_id("google") == "AIza-legacy-gemini"


def test_ai_payloads_and_parsers():
    assert ai_client.chat_url("https://api.openai.com/v1/") == "https://api.openai.com/v1/chat/completions"
    assert ai_client.chat_url("https://api.deepseek.com") == "https://api.deepseek.com/chat/completions"
    assert ai_client.anthropic_url("https://api.anthropic.com/v1") == "https://api.anthropic.com/v1/messages"
    assert ai_client.anthropic_url("https://api.anthropic.com") == "https://api.anthropic.com/v1/messages"

    j = ai_client._to_json(ai_client.Msg("user", "hi"))
    assert j["role"] == "user" and j["content"] == "hi"

    j2 = ai_client._to_json(ai_client.Msg("user", "look at this", "QUJDRA==", "image/png"))
    assert j2["content"][0]["type"] == "text"
    assert j2["content"][1]["type"] == "image_url"
    assert j2["content"][1]["image_url"]["url"] == "data:image/png;base64,QUJDRA=="

    assert ai_client._needs_completion_tokens("https://api.openai.com/v1", "gpt-6-luna")
    assert ai_client._needs_completion_tokens("https://api.openai.com/v1", "o4-mini")
    assert not ai_client._needs_completion_tokens("https://openrouter.ai/api/v1", "openai/gpt-6-luna")

    # Anthropic message normalization (coalescing adjacent same-role + image source)
    norm = ai_client._normalize_anthropic_messages([
        ai_client.Msg("assistant", "First"),
        ai_client.Msg("user", "Hey"),
        ai_client.Msg("user", "Look", "QUJDRA==", "image/png"),
    ])
    assert norm[0]["role"] == "user"
    assert norm[1]["role"] == "assistant"
    assert norm[2]["role"] == "user"
    assert isinstance(norm[2]["content"], list)

    # Response extraction
    assert ai_client._extract_openai_text({"choices": [{"message": {"content": "rawr!"}}]}) == "rawr!"
    assert ai_client._extract_openai_text({
        "choices": [{"message": {"content": [{"type": "text", "text": "hi "}, {"type": "text", "text": "friend"}]}}]
    }) == "hi friend"
    assert ai_client._extract_anthropic_text({
        "content": [
            {"type": "thinking", "thinking": "hmm"},
            {"type": "text", "text": "Hello from Claude!"},
        ]
    }) == "Hello from Claude!"


def test_mock_http_protocols_and_models():
    captured = []

    class MockHandler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            return

        def do_GET(self):
            if self.path == "/v1/models":
                if self.headers.get("x-api-key") == "sk-ant-key":
                    body = {"data": [{"id": "claude-sonnet-5-5"}, {"id": "claude-haiku-5-5"}]}
                else:
                    body = {
                        "data": [
                            {"id": "openrouter/free", "architecture": {"input_modalities": ["text", "image"]}},
                            {"id": "google/gemma-4-31b-it:free", "architecture": {"input_modalities": ["text", "image"]}},
                            {"id": "openai/gpt-6-luna", "architecture": {"input_modalities": ["text"]}},
                        ]
                    }
                raw = json.dumps(body).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(raw)
                return
            if self.path == "/api/tags":
                raw = json.dumps({"models": [{"name": "llama3.2"}, {"name": "qwen2.5vl"}]}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(raw)
                return
            self.send_response(404)
            self.end_headers()

        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length).decode("utf-8"))
            captured.append((self.path, dict(self.headers), body))

            if self.path == "/v1/messages":
                assert self.headers.get("x-api-key") == "sk-ant-key"
                assert self.headers.get("anthropic-version") == "2023-06-01"
                resp = {"content": [{"type": "text", "text": "Anthropic dragon reply"}]}
                raw = json.dumps(resp).encode("utf-8")
                self.send_response(200)
                self.end_headers()
                self.wfile.write(raw)
                return

            if self.path == "/v1/chat/completions":
                # Simulate max_tokens -> max_completion_tokens auto-retry
                if "max_tokens" in body and body.get("model") == "strict-reasoning-model":
                    err = json.dumps({"error": {"message": "Unsupported parameter: max_tokens. Use max_completion_tokens."}}).encode("utf-8")
                    self.send_response(400)
                    self.end_headers()
                    self.wfile.write(err)
                    return
                resp = {"choices": [{"message": {"content": "OpenAI reply for " + body.get("model", "")}}]}
                raw = json.dumps(resp).encode("utf-8")
                self.send_response(200)
                self.end_headers()
                self.wfile.write(raw)
                return

            self.send_response(404)
            self.end_headers()

    httpd = HTTPServer(("127.0.0.1", 0), MockHandler)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    try:
        base = "http://127.0.0.1:%d/v1" % port
        # OpenAI auto-retry on 400 max_tokens
        out = ai_client.send_chat(
            catalog.PROTOCOL_OPENAI,
            base,
            "sk-test",
            "strict-reasoning-model",
            "You are Ember.",
            [ai_client.Msg("user", "hi")],
            max_tokens=100,
        )
        assert "OpenAI reply for strict-reasoning-model" == out
        assert "max_completion_tokens" in captured[-1][2]
        assert "temperature" not in captured[-1][2]

        # Anthropic native protocol + vision
        out2 = ai_client.send_chat(
            catalog.PROTOCOL_ANTHROPIC,
            base,
            "sk-ant-key",
            "claude-haiku-5-5",
            "You are Ember.",
            [ai_client.Msg("user", "see this", "QUJDRA==", "image/png")],
            max_tokens=150,
        )
        assert out2 == "Anthropic dragon reply"
        assert captured[-1][2]["system"] == "You are Ember."
        assert captured[-1][2]["messages"][0]["content"][0]["type"] == "image"

        # Fetch models (openrouter_free filters to :free)
        c_free, v_free = ai_client.fetch_models("openrouter_free", base, "sk-or")
        assert c_free == ["openrouter/free", "google/gemma-4-31b-it:free"]
        assert "google/gemma-4-31b-it:free" in v_free

        # Fetch models (anthropic)
        c_ant, _ = ai_client.fetch_models("anthropic", base, "sk-ant-key")
        assert c_ant == ["claude-sonnet-5-5", "claude-haiku-5-5"]

        # Fetch models (ollama /api/tags fallback when /v1/models fails)
        c_oll, _ = ai_client.fetch_models("ollama", "http://127.0.0.1:%d/v1" % port, "")
        assert "openrouter/free" in c_oll or "llama3.2" in c_oll
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_subscription_bridge():
    m = _mem()
    # Point active desktop provider at a tiny mock OpenAI backend so bridge round-trip works offline
    class UpstreamMock(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            return

        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length).decode("utf-8"))
            raw = json.dumps({"choices": [{"message": {"content": "Bridged: " + body["messages"][-1]["content"]}}]}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(raw)

    upstream = HTTPServer(("127.0.0.1", 0), UpstreamMock)
    ut = threading.Thread(target=upstream.serve_forever, daemon=True)
    ut.start()

    srv = None
    try:
        m.set_provider_id("local_openai")
        m.set_base_url("http://127.0.0.1:%d/v1" % upstream.server_address[1])
        m.set_model("local-model")

        srv = bridge.BridgeServer(mem=m, host="127.0.0.1", port=0, token="secret-bridge-token")
        srv.start()
        burl = "http://127.0.0.1:%d" % srv.port

        # /health succeeds
        with urllib.request.urlopen(burl + "/health", timeout=5) as r:
            health = json.loads(r.read().decode("utf-8"))
            assert health["ok"] is True

        # /v1/models rejects missing token (401)
        try:
            urllib.request.urlopen(burl + "/v1/models", timeout=5)
            assert False, "Expected 401"
        except urllib.error.HTTPError as e:
            assert e.code == 401

        # /v1/models accepts valid Bearer token (200)
        req = urllib.request.Request(burl + "/v1/models", headers={"Authorization": "Bearer secret-bridge-token"})
        with urllib.request.urlopen(req, timeout=5) as r:
            models = json.loads(r.read().decode("utf-8"))
            assert any(x["id"] == "active" for x in models["data"])

        # /v1/chat/completions round-trip
        payload = json.dumps({
            "model": "active",
            "messages": [{"role": "user", "content": "hello bridge"}],
        }).encode("utf-8")
        creq = urllib.request.Request(
            burl + "/v1/chat/completions",
            data=payload,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Authorization": "Bearer secret-bridge-token",
            },
        )
        with urllib.request.urlopen(creq, timeout=5) as r:
            cresp = json.loads(r.read().decode("utf-8"))
            assert cresp["choices"][0]["message"]["content"] == "Bridged: hello bridge"
    finally:
        if srv is not None:
            srv.stop()
        upstream.shutdown()
        upstream.server_close()


def test_review_regressions():
    # 1. Cross-provider vision key isolation
    m = _mem()
    m.set_provider_id("openai")
    m.set_api_key("sk-openai-secret")
    m.set_vision_provider_id("ollama")
    assert m.effective_vision_api_key() == ""
    m.set_vision_provider_id("google")
    assert m.effective_vision_api_key() == ""
    m.set_api_key_for_id("google", "AIza-vision-key")
    assert m.effective_vision_api_key() == "AIza-vision-key"
    m.set_vision_provider_id("same")
    m.set_vision_base_url("http://192.168.1.99:11434/v1")
    assert m.effective_vision_api_key() == ""
    m.set_vision_base_url("")
    assert m.effective_vision_api_key() == "sk-openai-secret"

    # 2. v1 -> v2 OpenRouter :free key migration
    tmp = tempfile.mkdtemp(prefix="dragonpal_or_mig_")
    legacy_path = os.path.join(tmp, "state.json")
    with open(legacy_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "provider": 2,
                "base_url": "https://openrouter.ai/api/v1",
                "model": "openrouter/free",
                "key_2": "sk-or-v1-legacy",
            },
            f,
        )
    m_or = memory.MemoryStore(path=legacy_path)
    assert m_or.provider_id() == "openrouter_free"
    assert m_or.api_key() == "sk-or-v1-legacy"

    # 3. Paid vision models must not be labeled FREE under openrouter_free or local providers
    assert not catalog.is_free_model("gpt-6.1-terra", "openrouter_free")
    assert not catalog.is_free_model("gpt-6.1-terra", "ollama")
    assert catalog.is_free_model("google/gemma-4-31b-it:free", "openrouter_free")
    assert catalog.is_free_model("llama3.2-vision", "ollama")

    # 4. Bridge token length >= 32 and caught by secret filter
    tok = m.bridge_token()
    assert len(tok) >= 32
    assert persona.looks_like_secret(tok)

    # 5. Bridge routes claude-* models to claude_cli_chat
    orig_claude = ai_client.claude_cli_chat
    seen = []
    try:
        ai_client.claude_cli_chat = lambda model, sys_p, msgs: (seen.append(model) or "ok")
        out = bridge._route_completion(m, "claude-sonnet-5-5", "", [ai_client.Msg("user", "hi")])
        assert out == "ok" and seen == ["claude-sonnet-5-5"]
    finally:
        ai_client.claude_cli_chat = orig_claude

    # 6. Windows .cmd prefix uses cmd.exe /d /c call
    orig_plat = ai_client.sys.platform
    try:
        ai_client.sys.platform = "win32"
        pref = ai_client._cmd_prefix(r"C:\Users\John Smith\AppData\Roaming\npm\claude.cmd")
        assert pref == ["cmd.exe", "/d", "/c", "call", r"C:\Users\John Smith\AppData\Roaming\npm\claude.cmd"]
    finally:
        ai_client.sys.platform = orig_plat


def main():
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for t in tests:
        t()
        print("ok - %s" % t.__name__)
    print("ALL %d TESTS PASSED" % len(tests))


if __name__ == "__main__":
    main()
