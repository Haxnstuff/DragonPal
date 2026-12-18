"""Multi-protocol AI client (OpenAI, Anthropic, Codex CLI, Claude CLI) using stdlib only."""

import base64
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from urllib.parse import urlparse

import dragonpal.catalog as catalog
import dragonpal.persona as persona


USER_AGENT = "DragonPal/2.0"
_ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


class AiError(Exception):
    """Error raised when an AI provider or local subscription CLI fails."""


class Msg:
    """Single conversation message with optional base64-encoded image."""

    def __init__(self, role, content, image_base64=None, image_media_type="image/png"):
        self.role = role
        self.content = content
        self.image_base64 = image_base64
        self.image_media_type = image_media_type or "image/png"


def _strip_ansi(text):
    return _ANSI_RE.sub("", text or "")


def _to_json(m):
    if m.image_base64 is not None:
        media = m.image_media_type or "image/png"
        return {
            "role": m.role,
            "content": [
                {"type": "text", "text": m.content},
                {
                    "type": "image_url",
                    "image_url": {"url": "data:%s;base64,%s" % (media, m.image_base64)},
                },
            ],
        }
    return {"role": m.role, "content": m.content}


def chat_url(base):
    """Build OpenAI chat completions URL from a base URL."""
    return (base or "").rstrip("/") + "/chat/completions"


def anthropic_url(base):
    """Build Anthropic Messages API URL from a base URL."""
    b = (base or "https://api.anthropic.com/v1").strip().rstrip("/")
    if b.endswith("/messages"):
        return b
    if b.endswith("/v1"):
        return b + "/messages"
    return b + "/v1/messages"


def anthropic_models_url(base):
    """Build Anthropic Models API URL from a base URL."""
    b = (base or "https://api.anthropic.com/v1").strip().rstrip("/")
    if b.endswith("/models"):
        return b
    if b.endswith("/v1"):
        return b + "/models"
    return b + "/v1/models"


def _needs_completion_tokens(base, model):
    b = (base or "").lower()
    m = (model or "").strip().lower()
    if "api.openai.com" not in b:
        return False
    return m.startswith(("o1", "o3", "o4", "gpt-5", "gpt-6"))


def _openai_headers(base, key):
    headers = {
        "Content-Type": "application/json",
        "User-Agent": USER_AGENT,
    }
    if key:
        headers["Authorization"] = "Bearer " + key
    if "openrouter.ai" in (base or "").lower():
        headers["HTTP-Referer"] = "https://github.com/haxnstuff/dragonpal"
        headers["X-Title"] = "DragonPal"
    return headers


def _anthropic_headers(key):
    headers = {
        "Content-Type": "application/json",
        "User-Agent": USER_AGENT,
        "anthropic-version": "2023-06-01",
    }
    if key:
        if key.startswith("sk-ant-oat"):
            headers["Authorization"] = "Bearer " + key
            headers["anthropic-beta"] = "oauth-2025-04-20"
        else:
            headers["x-api-key"] = key
    return headers


def _http_json(url, method="GET", headers=None, body=None, timeout=90):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    for k, v in (headers or {"User-Agent": USER_AGENT}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", "replace")
        raise AiError("API error %d: %s" % (e.code, err_body[:300]))
    except Exception as e:
        raise AiError(str(e))
    try:
        return json.loads(payload)
    except ValueError as e:
        raise AiError("Bad API response: " + str(e))


def _extract_openai_text(obj, allow_empty=False):
    try:
        choices = obj["choices"]
        if not choices:
            raise AiError("API returned no choices.")
        choice = choices[0]
        msg = choice["message"]
        content = msg.get("content")
        if isinstance(content, list):
            parts = []
            for item in content:
                if isinstance(item, dict):
                    if item.get("type") in (None, "text", "output_text"):
                        parts.append(str(item.get("text", "")))
                elif isinstance(item, str):
                    parts.append(item)
            text = "".join(parts).strip()
        elif content is None:
            text = ""
        else:
            text = str(content).strip()
        if not text:
            if allow_empty:
                return ""
            if choice.get("finish_reason") == "length":
                raise AiError("Model spent token budget on reasoning; try increasing max tokens or another model.")
            raise AiError("Model returned an empty response.")
        return text
    except AiError:
        raise
    except (KeyError, IndexError, TypeError) as e:
        raise AiError("Bad API response: " + str(e))


def _post_openai(base, key, body, allow_empty=False):
    if not (base or "").strip():
        raise AiError("Base URL is empty. Pick a provider or enter a Base URL.")
    url = chat_url(base)
    headers = _openai_headers(base, key)
    try:
        obj = _http_json(url, method="POST", headers=headers, body=body)
    except AiError as e:
        msg = str(e)
        lower = msg.lower()
        retry_needed = (
            "api error 400" in lower
            and ("max_completion_tokens" in lower or "max_tokens" in lower or "temperature" in lower)
            and ("max_tokens" in body or "temperature" in body)
        )
        if not retry_needed:
            raise
        fallback = dict(body)
        if "max_tokens" in fallback:
            fallback["max_completion_tokens"] = fallback.pop("max_tokens")
        fallback.pop("temperature", None)
        obj = _http_json(url, method="POST", headers=headers, body=fallback)
    return _extract_openai_text(obj, allow_empty=allow_empty)


def _normalize_anthropic_messages(messages):
    """Build strictly alternating user/assistant messages for Anthropic Messages API."""
    merged = []
    for m in messages:
        role = "assistant" if m.role == "assistant" else "user"
        if m.image_base64 is not None:
            content = [
                {
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": m.image_media_type or "image/png",
                        "data": m.image_base64,
                    },
                },
                {"type": "text", "text": m.content or ""},
            ]
        else:
            content = m.content or ""

        if merged and merged[-1]["role"] == role:
            prev = merged[-1]["content"]
            prev_list = prev if isinstance(prev, list) else [{"type": "text", "text": prev}]
            cur_list = content if isinstance(content, list) else [{"type": "text", "text": content}]
            merged[-1]["content"] = prev_list + cur_list
        else:
            merged.append({"role": role, "content": content})

    if not merged:
        return [{"role": "user", "content": "Hello"}]
    if merged[0]["role"] != "user":
        merged.insert(0, {"role": "user", "content": "(continued)"})
    return merged


def _extract_anthropic_text(obj):
    content = obj.get("content")
    if not isinstance(content, list):
        raise AiError("Bad Anthropic API response: missing content array")
    parts = []
    for block in content:
        if isinstance(block, dict) and block.get("type") == "text":
            parts.append(str(block.get("text", "")))
    text = "\n".join(p for p in parts if p).strip()
    if not text:
        raise AiError("Claude returned an empty response.")
    return text


def _post_anthropic(base, key, model, system_prompt, messages, max_tokens=400, temperature=None):
    url = anthropic_url(base)
    headers = _anthropic_headers(key)
    body = {
        "model": model,
        "max_tokens": int(max_tokens),
        "messages": _normalize_anthropic_messages(messages),
    }
    if system_prompt:
        body["system"] = system_prompt
    if temperature is not None:
        body["temperature"] = temperature
    obj = _http_json(url, method="POST", headers=headers, body=body)
    return _extract_anthropic_text(obj)


# ---------- Subscription CLIs (Codex CLI & Claude Code CLI) ----------


def find_cli(name):
    """Locate an installed CLI binary/wrapper on PATH or standard install locations."""
    found = shutil.which(name)
    if found:
        return found
    home = os.path.expanduser("~")
    candidates = []
    if sys.platform.startswith("win"):
        appdata = os.environ.get("APPDATA", "")
        localappdata = os.environ.get("LOCALAPPDATA", "")
        if appdata:
            candidates.extend([
                os.path.join(appdata, "npm", name + ".cmd"),
                os.path.join(appdata, "npm", name + ".exe"),
            ])
        if localappdata:
            candidates.extend([
                os.path.join(localappdata, "Programs", name, name + ".exe"),
                os.path.join(localappdata, "Microsoft", "WinGet", "Links", name + ".exe"),
            ])
        candidates.append(os.path.join(home, ".local", "bin", name + ".exe"))
    else:
        candidates.extend([
            os.path.join(home, ".local", "bin", name),
            os.path.join(home, ".npm-global", "bin", name),
            os.path.join("/usr/local/bin", name),
            os.path.join("/opt/homebrew/bin", name),
        ])
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    return None


def _cmd_prefix(exe):
    if sys.platform.startswith("win") and exe.lower().endswith((".cmd", ".bat")):
        return ["cmd.exe", "/d", "/c", "call", exe]
    return [exe]


def _subprocess_kwargs():
    kwargs = {}
    if sys.platform.startswith("win") and hasattr(subprocess, "CREATE_NO_WINDOW"):
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    return kwargs


def _claude_env():
    env = os.environ.copy()
    env.pop("ANTHROPIC_API_KEY", None)
    return env


def check_cli_auth(cli_name):
    """Check whether a subscription CLI is installed and authenticated.

    Returns (installed: bool, logged_in: bool, detail: str).
    """
    exe = find_cli(cli_name)
    if not exe:
        return False, False, "%s CLI not found on PATH." % cli_name
    try:
        if cli_name == "codex":
            r = subprocess.run(
                _cmd_prefix(exe) + ["login", "status"],
                capture_output=True,
                text=True,
                timeout=15,
                **_subprocess_kwargs(),
            )
            combined = _strip_ansi((r.stdout or "") + "\n" + (r.stderr or "")).strip()
            low = combined.lower()
            logged_in = r.returncode == 0 and ("logged in" in low or "chatgpt" in low)
            return True, logged_in, combined or ("exit %d" % r.returncode)
        if cli_name == "claude":
            r = subprocess.run(
                _cmd_prefix(exe) + ["auth", "status"],
                capture_output=True,
                text=True,
                timeout=15,
                env=_claude_env(),
                **_subprocess_kwargs(),
            )
            combined = _strip_ansi((r.stdout or "") + "\n" + (r.stderr or "")).strip()
            logged_in = False
            try:
                parsed = json.loads(r.stdout or "{}")
                logged_in = bool(parsed.get("loggedIn"))
            except ValueError:
                low = combined.lower()
                logged_in = r.returncode == 0 and "not logged" not in low and "logged out" not in low
            return True, logged_in, combined or ("exit %d" % r.returncode)
    except Exception as e:
        return True, False, str(e)
    return False, False, "Unknown CLI: " + cli_name


def _format_cli_prompt(system_prompt, messages):
    lines = []
    if system_prompt:
        lines.append("System instructions:\n" + system_prompt.strip())
    lines.append("Conversation:")
    for m in messages:
        role_label = "User" if m.role != "assistant" else "Dragon"
        content = m.content or ""
        if m.image_base64 is not None:
            content = "[Screen image attached] " + content
        lines.append("%s: %s" % (role_label, content))
    if system_prompt:
        lines.append("Reply only as the dragon character with your next message.")
    return "\n\n".join(lines)


def _image_ext(media_type):
    mt = (media_type or "").lower()
    if "jpeg" in mt or "jpg" in mt:
        return ".jpg"
    if "webp" in mt:
        return ".webp"
    return ".png"


def _write_temp_images(messages):
    paths = []
    for m in messages:
        if m.image_base64 is not None:
            raw = base64.b64decode(m.image_base64)
            fd, path = tempfile.mkstemp(prefix="dragonpal_img_", suffix=_image_ext(m.image_media_type))
            with os.fdopen(fd, "wb") as f:
                f.write(raw)
            paths.append(path)
    return paths


def codex_cli_chat(model, system_prompt, messages, timeout=90):
    """Run a chat or vision prompt via Codex CLI using the user's ChatGPT subscription."""
    exe = find_cli("codex")
    if not exe:
        raise AiError("Codex CLI not found. Install Codex CLI and run 'codex login' to use your OpenAI subscription.")

    clean_model = (model or "").strip()
    if clean_model.startswith("codex/"):
        clean_model = clean_model[len("codex/"):]
    if clean_model.lower() in ("", "default", "codex"):
        clean_model = ""

    img_paths = []
    out_path = None
    try:
        img_paths = _write_temp_images(messages)
        fd, out_path = tempfile.mkstemp(prefix="dragonpal_codex_", suffix=".txt")
        os.close(fd)

        cmd = _cmd_prefix(exe) + [
            "exec",
            "--ephemeral",
            "--skip-git-repo-check",
            "--sandbox",
            "read-only",
            "--color",
            "never",
            "-o",
            out_path,
        ]
        if clean_model:
            cmd.extend(["-m", clean_model])
        for p in img_paths:
            cmd.extend(["-i", p])
        cmd.append("-")

        prompt_text = _format_cli_prompt(system_prompt, messages)
        r = subprocess.run(
            cmd,
            input=prompt_text,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=timeout,
            **_subprocess_kwargs(),
        )
        out_text = ""
        if out_path and os.path.exists(out_path):
            with open(out_path, "r", encoding="utf-8", errors="replace") as f:
                out_text = f.read().strip()
        if not out_text and r.stdout:
            out_text = _strip_ansi(r.stdout).strip()
        if r.returncode != 0 and not out_text:
            err = _strip_ansi(r.stderr or r.stdout).strip()
            raise AiError("Codex CLI error: " + (err[:300] or "exit %d" % r.returncode))
        if not out_text:
            raise AiError("Codex CLI returned an empty response.")
        return out_text
    except subprocess.TimeoutExpired:
        raise AiError("Codex CLI timed out after %ds." % timeout)
    except AiError:
        raise
    except Exception as e:
        raise AiError("Codex CLI failed: " + str(e))
    finally:
        for p in img_paths + ([out_path] if out_path else []):
            if p and os.path.exists(p):
                try:
                    os.remove(p)
                except OSError:
                    pass


def claude_cli_chat(model, system_prompt, messages, timeout=90):
    """Run a chat or vision prompt via Claude Code CLI using the user's Claude subscription."""
    exe = find_cli("claude")
    if not exe:
        raise AiError("Claude Code CLI not found. Install Claude Code and run 'claude auth login' to use your Claude subscription.")

    clean_model = (model or "").strip()
    if clean_model.startswith("claude/"):
        clean_model = clean_model[len("claude/"):]
    if clean_model.lower() in ("", "default", "claude"):
        clean_model = ""

    img_paths = []
    try:
        img_paths = _write_temp_images(messages)
        cmd = _cmd_prefix(exe) + [
            "-p",
            "--output-format",
            "json",
        ]
        if system_prompt:
            cmd.extend([
                "--append-system-prompt",
                "Stay in character as the user's tiny screen dragon companion. Keep replies short (1-3 sentences) and playful.",
            ])
        if clean_model:
            cmd.extend(["--model", clean_model])

        prompt_text = _format_cli_prompt(system_prompt, messages)
        if img_paths:
            cmd.extend(["--tools", "Read", "--allowedTools", "Read"])
            file_list = ", ".join(img_paths)
            prompt_text += "\n\nUse the Read tool to view the image file(s) at: " + file_list
        else:
            cmd.extend(["--tools", ""])

        r = subprocess.run(
            cmd,
            input=prompt_text,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=timeout,
            env=_claude_env(),
            **_subprocess_kwargs(),
        )
        raw_out = _strip_ansi(r.stdout or "").strip()
        if r.returncode != 0 and not raw_out:
            err = _strip_ansi(r.stderr or "").strip()
            raise AiError("Claude CLI error: " + (err[:300] or "exit %d" % r.returncode))

        text = ""
        if raw_out:
            try:
                parsed = json.loads(raw_out)
                if isinstance(parsed, dict):
                    if parsed.get("is_error"):
                        raise AiError("Claude CLI error: " + str(parsed.get("result", "unknown error")))
                    text = str(parsed.get("result", "")).strip()
            except ValueError:
                text = raw_out
        if not text:
            err = _strip_ansi(r.stderr or "").strip()
            raise AiError(err[:300] if err else "Claude CLI returned an empty response.")
        return text
    except subprocess.TimeoutExpired:
        raise AiError("Claude CLI timed out after %ds." % timeout)
    except AiError:
        raise
    except Exception as e:
        raise AiError("Claude CLI failed: " + str(e))
    finally:
        for p in img_paths:
            if p and os.path.exists(p):
                try:
                    os.remove(p)
                except OSError:
                    pass


# ---------- Unified High-Level Entrypoints ----------


def send_chat(
    protocol,
    base_url,
    api_key,
    model,
    system_prompt,
    messages,
    max_tokens=400,
    temperature=0.8,
    allow_empty_content=False,
):
    """Send a chat or vision request using the selected protocol."""
    if protocol == catalog.PROTOCOL_CODEX_CLI:
        return codex_cli_chat(model, system_prompt, messages)
    if protocol == catalog.PROTOCOL_CLAUDE_CLI:
        return claude_cli_chat(model, system_prompt, messages)
    if protocol == catalog.PROTOCOL_ANTHROPIC:
        return _post_anthropic(
            base_url,
            api_key,
            model,
            system_prompt,
            messages,
            max_tokens=max_tokens,
            temperature=temperature,
        )

    arr = []
    if system_prompt:
        arr.append({"role": "system", "content": system_prompt})
    for m in messages:
        arr.append(_to_json(m))

    body = {"model": model, "messages": arr}
    if _needs_completion_tokens(base_url, model):
        body["max_completion_tokens"] = max(int(max_tokens), 256)
    else:
        body["max_tokens"] = int(max_tokens)
        if temperature is not None:
            body["temperature"] = temperature
    return _post_openai(base_url, api_key, body, allow_empty=allow_empty_content)


def chat(mem, messages, model_override=None):
    """Send a conversational chat request using MemoryStore settings."""
    pid = mem.provider_id()
    base = mem.base_url()
    key = mem.api_key()
    proto = catalog.protocol_for(pid, base)
    model = model_override or mem.model()
    return send_chat(
        proto,
        base,
        key,
        model,
        persona.system_prompt(mem),
        messages,
        max_tokens=mem.max_tokens(),
        temperature=0.8,
    )


def test(mem):
    """Verify the currently selected provider connection and model."""
    pid = mem.provider_id()
    base = mem.base_url()
    key = mem.api_key()
    proto = catalog.protocol_for(pid, base)
    model = mem.model()
    if proto in (catalog.PROTOCOL_CODEX_CLI, catalog.PROTOCOL_CLAUDE_CLI):
        return send_chat(
            proto,
            base,
            key,
            model,
            "",
            [Msg("user", "Reply with only the word pong.")],
            max_tokens=32,
            temperature=None,
        )
    return send_chat(
        proto,
        base,
        key,
        model,
        "",
        [Msg("user", "ping")],
        max_tokens=64,
        temperature=None,
        allow_empty_content=True,
    )


def vision(mem, png_bytes, prompt):
    """Send a screen capture PNG to the configured vision provider/model."""
    b64 = base64.b64encode(png_bytes).decode("ascii")
    vpid = mem.effective_vision_provider_id()
    vbase = mem.effective_vision_base_url()
    vkey = mem.effective_vision_api_key()
    vproto = catalog.protocol_for(vpid, vbase)
    return send_chat(
        vproto,
        vbase,
        vkey,
        mem.vision_model(),
        persona.system_prompt(mem),
        [Msg("user", prompt, b64, "image/png")],
        max_tokens=300,
        temperature=0.7,
    )


def _looks_vision_model(model_id, obj=None):
    if isinstance(obj, dict):
        arch = obj.get("architecture")
        if isinstance(arch, dict):
            mods = arch.get("input_modalities") or []
            if isinstance(mods, list) and "image" in mods:
                return True
    low = (model_id or "").lower()
    return any(
        k in low
        for k in ("vision", "-vl", "vl-", "gemma-4", "gemini", "claude", "gpt-4o", "gpt-4.1", "gpt-6", "llava", "omni")
    )


def fetch_models(provider_id, base_url, api_key):
    """Fetch live available chat and vision model IDs from the provider.

    Returns (chat_models: list[str], vision_models: list[str]).
    """
    proto = catalog.protocol_for(provider_id, base_url)
    if proto in (catalog.PROTOCOL_CODEX_CLI, catalog.PROTOCOL_CLAUDE_CLI):
        preset = catalog.by_id(provider_id)
        return list(preset.chat_models), list(preset.chat_models)

    if proto == catalog.PROTOCOL_ANTHROPIC:
        obj = _http_json(
            anthropic_models_url(base_url),
            method="GET",
            headers=_anthropic_headers(api_key),
            timeout=20,
        )
        items = obj.get("data") or []
        ids = [str(it.get("id", "")).strip() for it in items if isinstance(it, dict) and it.get("id")]
        return ids, list(ids)

    base = (base_url or "").strip().rstrip("/")
    if not base:
        return list(catalog.chat_models(provider_id)), list(catalog.VISION_MODELS)

    headers = _openai_headers(base, api_key)
    items = []
    try:
        obj = _http_json(base + "/models", method="GET", headers=headers, timeout=20)
        raw = obj.get("data")
        if isinstance(raw, list):
            items = raw
    except AiError:
        if provider_id == "ollama" or ":11434" in base:
            items = []
        else:
            raise

    if not items and (provider_id == "ollama" or ":11434" in base):
        parsed = urlparse(base if "://" in base else "http://" + base)
        tags_url = "%s://%s/api/tags" % (parsed.scheme or "http", parsed.netloc)
        tags_obj = _http_json(tags_url, method="GET", headers={"User-Agent": USER_AGENT}, timeout=15)
        for m in tags_obj.get("models") or []:
            if isinstance(m, dict) and m.get("name"):
                items.append({"id": m["name"]})

    chat_ids = []
    vision_ids = []
    free_first = []
    paid_rest = []

    for it in items:
        if not isinstance(it, dict):
            continue
        mid = str(it.get("id", "")).strip()
        if not mid:
            continue
        if provider_id == "openrouter_free":
            if mid != "openrouter/free" and not mid.endswith(":free"):
                continue
        elif provider_id == "openrouter":
            if mid.endswith((":batch", ":tee")):
                continue
        if _looks_vision_model(mid, it) and mid not in vision_ids:
            vision_ids.append(mid)
        if mid == "openrouter/free" or mid.endswith(":free"):
            if mid not in free_first:
                free_first.append(mid)
        else:
            if mid not in paid_rest:
                paid_rest.append(mid)

    chat_ids = free_first + paid_rest
    if not chat_ids:
        chat_ids = list(catalog.chat_models(provider_id))
    if not vision_ids:
        vision_ids = list(catalog.VISION_MODELS)
    return chat_ids, vision_ids
