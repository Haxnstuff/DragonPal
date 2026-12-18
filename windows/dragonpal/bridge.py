"""Local/LAN OpenAI-compatible Subscription Bridge for DragonPal.

Exposes Codex CLI (OpenAI subscription) and Claude Code CLI (Claude subscription)
over HTTP (/v1/models and /v1/chat/completions) so Android or other local clients
can talk to DragonPal Desktop's active CLI subscriptions.
"""

import argparse
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import re
import socket
import threading
import time
import uuid

import dragonpal.ai_client as ai_client
import dragonpal.catalog as catalog


_DATA_URI_RE = re.compile(r"^data:([^;]+);base64,(.+)$", re.DOTALL)
_MAX_BODY_BYTES = 16 * 1024 * 1024


def get_lan_ip():
    """Return the host's primary LAN IPv4 address, or 127.0.0.1 if unavailable."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        return sock.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        sock.close()


def _parse_openai_messages(raw_messages):
    system_parts = []
    msgs = []
    for item in raw_messages or []:
        if not isinstance(item, dict):
            continue
        role = str(item.get("role", "user")).strip().lower()
        content = item.get("content")
        text_parts = []
        img_b64 = None
        img_media = "image/png"

        if isinstance(content, list):
            for part in content:
                if not isinstance(part, dict):
                    continue
                ptype = part.get("type")
                if ptype in ("text", "input_text"):
                    text_parts.append(str(part.get("text", "")))
                elif ptype == "image_url":
                    iu = part.get("image_url") or {}
                    url = iu.get("url", "") if isinstance(iu, dict) else str(iu)
                    m = _DATA_URI_RE.match(url.strip())
                    if m:
                        img_media = m.group(1)
                        img_b64 = m.group(2)
        elif content is not None:
            text_parts.append(str(content))

        joined = "\n".join(p for p in text_parts if p).strip()
        if role in ("system", "developer"):
            if joined:
                system_parts.append(joined)
        else:
            norm_role = "assistant" if role == "assistant" else "user"
            msgs.append(ai_client.Msg(norm_role, joined, img_b64, img_media))

    return "\n\n".join(system_parts), msgs


def _available_backends():
    backends = []
    if ai_client.find_cli("codex"):
        backends.append("codex")
    if ai_client.find_cli("claude"):
        backends.append("claude")
    return backends


def _route_completion(mem, model, system_prompt, msgs):
    m = (model or "").strip()
    m_low = m.lower()
    if m_low == "codex" or m_low.startswith("codex/"):
        return ai_client.codex_cli_chat(m, system_prompt, msgs)
    if m_low == "claude" or m_low.startswith(("claude/", "claude-")) or m_low in ("sonnet", "haiku", "opus"):
        return ai_client.claude_cli_chat(m, system_prompt, msgs)
    if mem is None:
        raise ai_client.AiError("Requested model '%s' requires 'codex/*' or 'claude/*' on standalone bridge." % m)

    pid = mem.provider_id()
    base = mem.base_url()
    key = mem.api_key()
    proto = catalog.protocol_for(pid, base)
    target_model = mem.model() if m_low in ("", "active", "default") else m
    return ai_client.send_chat(
        proto,
        base,
        key,
        target_model,
        system_prompt,
        msgs,
        max_tokens=mem.max_tokens(),
        temperature=0.8,
    )


class _BridgeHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


class _BridgeHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        return

    def _send_json(self, code, obj):
        raw = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _check_auth(self):
        token = self.server.bridge_token
        if not token:
            return True
        auth = self.headers.get("Authorization", "")
        if not auth.startswith("Bearer "):
            self._send_json(401, {"error": {"message": "Missing Bearer token"}})
            return False
        provided = auth[7:].strip()
        if not hmac.compare_digest(provided, token):
            self._send_json(401, {"error": {"message": "Invalid Bearer token"}})
            return False
        return True

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/health":
            self._send_json(
                200,
                {
                    "ok": True,
                    "backends": _available_backends(),
                    "active_provider": self.server.mem.provider_id() if self.server.mem else None,
                },
            )
            return
        if path == "/v1/models":
            if not self._check_auth():
                return
            ids = _available_backends() + ["active"]
            data = [{"id": mid, "object": "model", "owned_by": "dragonpal-bridge"} for mid in ids]
            self._send_json(200, {"object": "list", "data": data})
            return
        self._send_json(404, {"error": {"message": "Not found"}})

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        if path != "/v1/chat/completions":
            self._send_json(404, {"error": {"message": "Not found"}})
            return
        if not self._check_auth():
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send_json(400, {"error": {"message": "Invalid Content-Length"}})
            return
        if length <= 0 or length > _MAX_BODY_BYTES:
            self._send_json(400, {"error": {"message": "Invalid payload size"}})
            return
        raw = self.rfile.read(length)
        try:
            body = json.loads(raw.decode("utf-8"))
        except ValueError:
            self._send_json(400, {"error": {"message": "Invalid JSON body"}})
            return
        if not isinstance(body, dict):
            self._send_json(400, {"error": {"message": "JSON body must be an object"}})
            return

        model = str(body.get("model", "active") or "active")
        system_prompt, msgs = _parse_openai_messages(body.get("messages"))
        if not msgs:
            self._send_json(400, {"error": {"message": "messages array cannot be empty"}})
            return

        try:
            reply = _route_completion(self.server.mem, model, system_prompt, msgs)
        except Exception as e:
            self._send_json(502, {"error": {"message": str(e)}})
            return

        self._send_json(
            200,
            {
                "id": "chatcmpl-dragonpal-" + uuid.uuid4().hex[:12],
                "object": "chat.completion",
                "created": int(time.time()),
                "model": model,
                "choices": [
                    {
                        "index": 0,
                        "message": {"role": "assistant", "content": reply},
                        "finish_reason": "stop",
                    }
                ],
            },
        )


class BridgeServer:
    """Lifecycle controller for the DragonPal Subscription Bridge."""

    def __init__(self, mem=None, host="127.0.0.1", port=8765, token=""):
        self.mem = mem
        self.host = host
        self.port = int(port)
        self.token = token
        self._httpd = None
        self._thread = None

    @property
    def running(self):
        return self._httpd is not None

    def start(self):
        if self._httpd is not None:
            return
        if self.host != "127.0.0.1" and not self.token:
            raise ValueError("Refusing to bind bridge to %s without an auth token." % self.host)
        httpd = _BridgeHTTPServer((self.host, self.port), _BridgeHandler)
        httpd.mem = self.mem
        httpd.bridge_token = self.token
        self.port = httpd.server_address[1]
        self._httpd = httpd
        self._thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        self._thread.start()

    def stop(self):
        httpd = self._httpd
        self._httpd = None
        if httpd is not None:
            try:
                httpd.shutdown()
            except Exception:
                pass
            try:
                httpd.server_close()
            except Exception:
                pass
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=2)
        self._thread = None

    def display_url(self):
        host = get_lan_ip() if self.host == "0.0.0.0" else self.host
        return "http://%s:%d/v1" % (host, self.port)


def main():
    parser = argparse.ArgumentParser(description="DragonPal Desktop Subscription Bridge")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (use 0.0.0.0 for LAN/Android)")
    parser.add_argument("--port", type=int, default=8765, help="Bind port (default 8765)")
    parser.add_argument("--token", default="", help="Bearer auth token")
    parser.add_argument("--no-auth", action="store_true", help="Disable Bearer auth (localhost only)")
    args = parser.parse_args()

    token = "" if args.no_auth else args.token
    if args.host != "127.0.0.1" and not token:
        raise SystemExit("Error: --token is required when binding to " + args.host)

    srv = BridgeServer(mem=None, host=args.host, port=args.port, token=token)
    srv.start()
    print("DragonPal Subscription Bridge listening on %s (backends: %s)" % (srv.display_url(), ", ".join(_available_backends()) or "none"))
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        srv.stop()


if __name__ == "__main__":
    main()
