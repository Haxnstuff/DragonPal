#!/usr/bin/env python3
"""Standalone OpenAI-compatible subscription bridge for DragonPal Android.

Exposes /health, /v1/models, and /v1/chat/completions over HTTP using only the
Python standard library, routing requests to locally installed `codex` (ChatGPT
Plus/Pro) or `claude` (Claude Pro/Max) CLIs. Designed for Termux on Android or
a trusted LAN host forwarding to DragonPal on Android.
"""

from __future__ import annotations

import argparse
import base64
import hmac
import ipaddress
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Optional, Tuple

MAX_BODY_BYTES = 20 * 1024 * 1024
_SAFE_MODEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$")
DEFAULT_MODELS = [
    "codex",
    "codex/gpt-6.2-sol",
    "codex/gpt-6.1-terra",
    "codex/gpt-6-luna",
    "claude",
    "claude/haiku",
    "claude/sonnet",
    "claude/opus",
    "claude-haiku-5-5",
    "claude-sonnet-5-5",
    "claude-opus-5-5",
]


def _is_loopback_host(host: str) -> bool:
    h = (host or "").strip().lower()
    if h == "localhost":
        return True
    if h.startswith("[") and h.endswith("]"):
        h = h[1:-1]
    try:
        return ipaddress.ip_address(h).is_loopback
    except ValueError:
        return False


def _resolve_cli(name: str, env_override: str) -> Optional[str]:
    override = os.environ.get(env_override, "").strip()
    if override:
        return override
    return shutil.which(name)


def _wrap_command(exe: str, args: list[str]) -> list[str]:
    if sys.platform.startswith("win") and exe.lower().endswith((".cmd", ".bat")):
        return ["cmd.exe", "/d", "/c", "call", exe] + args
    return [exe] + args


def route_model(model: str) -> Tuple[Optional[str], str]:
    """Return (backend, submodel) where backend is 'codex', 'claude', or None."""
    raw = model or ""
    if not raw:
        return "codex", ""
    if any(ch.isspace() for ch in raw):
        return None, raw
    low = raw.lower()
    if low == "codex":
        return "codex", ""
    if low.startswith("codex/"):
        return "codex", raw.split("/", 1)[1]
    if low.startswith("claude/"):
        return "claude", raw.split("/", 1)[1]
    if low == "claude" or low.startswith("claude-") or low in ("sonnet", "haiku", "opus"):
        return "claude", "" if low == "claude" else raw
    return None, raw


def _decode_image_part(url: str, tmp_dir: str, idx: int) -> Optional[str]:
    if not url:
        return None
    ext = ".png"
    b64_data = ""
    if url.startswith("data:"):
        header, _, payload = url.partition(",")
        if ";base64" not in header.lower() or not payload:
            return None
        mime = header[5:].split(";", 1)[0].strip().lower()
        if "jpeg" in mime or "jpg" in mime:
            ext = ".jpg"
        elif "webp" in mime:
            ext = ".webp"
        b64_data = payload.strip()
    else:
        return None
    raw = base64.b64decode(b64_data)
    path = os.path.join(tmp_dir, f"img_{idx}{ext}")
    with open(path, "wb") as fh:
        fh.write(raw)
    return path


def _flatten_messages(messages: list[dict], tmp_dir: str) -> Tuple[str, list[str]]:
    lines: list[str] = []
    images: list[str] = []
    img_idx = 0
    for msg in messages:
        if not isinstance(msg, dict):
            continue
        role = str(msg.get("role", "user")).strip().lower() or "user"
        label = {"system": "SYSTEM", "assistant": "ASSISTANT", "user": "USER"}.get(role, role.upper())
        content = msg.get("content", "")
        text_parts: list[str] = []
        if isinstance(content, str):
            if content:
                text_parts.append(content)
        elif isinstance(content, list):
            for item in content:
                if not isinstance(item, dict):
                    continue
                kind = item.get("type")
                if kind == "text":
                    t = str(item.get("text", ""))
                    if t:
                        text_parts.append(t)
                elif kind == "image_url":
                    url_obj = item.get("image_url")
                    url = url_obj.get("url", "") if isinstance(url_obj, dict) else str(url_obj or "")
                    img_path = _decode_image_part(url, tmp_dir, img_idx)
                    if img_path:
                        images.append(img_path)
                        text_parts.append(f"[Attached image: {img_path}]")
                        img_idx += 1
        joined = "\n".join(text_parts).strip()
        if joined:
            lines.append(f"[{label}]\n{joined}")
    if len(lines) == 1 and lines[0].startswith("[USER]\n"):
        return lines[0][7:], images
    return "\n\n".join(lines), images


if sys.platform.startswith("win"):
    import ctypes
    import ctypes.wintypes as _wt

    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _CREATE_SUSPENDED = 0x00000004
    _TH32CS_SNAPTHREAD = 0x00000004
    _THREAD_SUSPEND_RESUME = 0x0002
    _INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

    class _IO_COUNTERS(ctypes.Structure):
        _fields_ = [
            ("ReadOperationCount", ctypes.c_uint64),
            ("WriteOperationCount", ctypes.c_uint64),
            ("OtherOperationCount", ctypes.c_uint64),
            ("ReadTransferCount", ctypes.c_uint64),
            ("WriteTransferCount", ctypes.c_uint64),
            ("OtherTransferCount", ctypes.c_uint64),
        ]

    class _JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_int64),
            ("PerJobUserTimeLimit", ctypes.c_int64),
            ("LimitFlags", _wt.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", _wt.DWORD),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", _wt.DWORD),
            ("SchedulingClass", _wt.DWORD),
        ]

    class _JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", _JOBOBJECT_BASIC_LIMIT_INFORMATION),
            ("IoInfo", _IO_COUNTERS),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    class _THREADENTRY32(ctypes.Structure):
        _fields_ = [
            ("dwSize", _wt.DWORD),
            ("cntUsage", _wt.DWORD),
            ("th32ThreadID", _wt.DWORD),
            ("th32OwnerProcessID", _wt.DWORD),
            ("tpBasePri", _wt.LONG),
            ("tpDeltaPri", _wt.LONG),
            ("dwFlags", _wt.DWORD),
        ]

    _kernel32.CreateJobObjectW.restype = _wt.HANDLE
    _kernel32.SetInformationJobObject.argtypes = [_wt.HANDLE, ctypes.c_int, ctypes.c_void_p, _wt.DWORD]
    _kernel32.SetInformationJobObject.restype = _wt.BOOL
    _kernel32.AssignProcessToJobObject.argtypes = [_wt.HANDLE, _wt.HANDLE]
    _kernel32.AssignProcessToJobObject.restype = _wt.BOOL
    _kernel32.TerminateJobObject.argtypes = [_wt.HANDLE, _wt.UINT]
    _kernel32.TerminateJobObject.restype = _wt.BOOL
    _kernel32.CloseHandle.argtypes = [_wt.HANDLE]
    _kernel32.CloseHandle.restype = _wt.BOOL
    _kernel32.CreateToolhelp32Snapshot.argtypes = [_wt.DWORD, _wt.DWORD]
    _kernel32.CreateToolhelp32Snapshot.restype = _wt.HANDLE
    _kernel32.Thread32First.argtypes = [_wt.HANDLE, ctypes.POINTER(_THREADENTRY32)]
    _kernel32.Thread32First.restype = _wt.BOOL
    _kernel32.Thread32Next.argtypes = [_wt.HANDLE, ctypes.POINTER(_THREADENTRY32)]
    _kernel32.Thread32Next.restype = _wt.BOOL
    _kernel32.OpenThread.argtypes = [_wt.DWORD, _wt.BOOL, _wt.DWORD]
    _kernel32.OpenThread.restype = _wt.HANDLE
    _kernel32.ResumeThread.argtypes = [_wt.HANDLE]
    _kernel32.ResumeThread.restype = _wt.DWORD


def _create_win_job():
    if not sys.platform.startswith("win"):
        return None
    job = _kernel32.CreateJobObjectW(None, None)
    if not job:
        return None
    info = _JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
    info.BasicLimitInformation.LimitFlags = 0x00002000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not _kernel32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info)):
        _kernel32.CloseHandle(job)
        return None
    return job


def _assign_win_job(job, proc_handle: int) -> bool:
    if not job:
        return False
    return bool(_kernel32.AssignProcessToJobObject(job, proc_handle))


def _resume_win_process(pid: int) -> bool:
    snap = _kernel32.CreateToolhelp32Snapshot(_TH32CS_SNAPTHREAD, 0)
    if not snap or snap == _INVALID_HANDLE_VALUE:
        return False
    resumed = 0
    try:
        te = _THREADENTRY32()
        te.dwSize = ctypes.sizeof(_THREADENTRY32)
        ok = _kernel32.Thread32First(snap, ctypes.byref(te))
        while ok:
            if te.th32OwnerProcessID == pid:
                ht = _kernel32.OpenThread(_THREAD_SUSPEND_RESUME, False, te.th32ThreadID)
                if ht:
                    try:
                        if _kernel32.ResumeThread(ht) != 0xFFFFFFFF:
                            resumed += 1
                    finally:
                        _kernel32.CloseHandle(ht)
            ok = _kernel32.Thread32Next(snap, ctypes.byref(te))
    finally:
        _kernel32.CloseHandle(snap)
    return resumed > 0


def _terminate_win_job(job) -> None:
    if job:
        _kernel32.TerminateJobObject(job, 1)


def _close_win_job(job) -> None:
    if job:
        _kernel32.CloseHandle(job)


def _cleanup_proc_pipes_and_wait(proc) -> None:
    for stream in (proc.stdin, proc.stdout, proc.stderr):
        if stream is not None:
            try:
                stream.close()
            except Exception:
                pass
    try:
        proc.wait(timeout=2)
    except Exception:
        pass


def _run_subprocess(
    cmd: list[str],
    input_text: str,
    timeout: float,
    env: Optional[dict] = None,
) -> Tuple[int, str, str]:
    kwargs: dict = {
        "stdin": subprocess.PIPE,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
    }
    if env is not None:
        kwargs["env"] = env
    is_win = sys.platform.startswith("win")
    job = None
    if is_win:
        job = _create_win_job()
        if job is None:
            raise RuntimeError("Failed to create Windows job object.")
    try:
        if is_win:
            kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP | _CREATE_SUSPENDED
        else:
            kwargs["start_new_session"] = True

        proc = subprocess.Popen(cmd, **kwargs)
        job_assigned = False
        if is_win:
            job_assigned = _assign_win_job(job, int(proc._handle))
            if not job_assigned:
                try:
                    proc.kill()
                except Exception:
                    pass
                _cleanup_proc_pipes_and_wait(proc)
                raise RuntimeError("Failed to assign child process to Windows job object.")
            if not _resume_win_process(proc.pid):
                _terminate_win_job(job)
                _cleanup_proc_pipes_and_wait(proc)
                raise RuntimeError("Failed to resume child process.")

        try:
            stdout, stderr = proc.communicate(input=input_text, timeout=timeout)
            return proc.returncode, stdout or "", stderr or ""
        except subprocess.TimeoutExpired:
            if is_win:
                _terminate_win_job(job)
            else:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass
            _cleanup_proc_pipes_and_wait(proc)
            raise subprocess.TimeoutExpired(cmd, timeout)
    finally:
        if job is not None:
            _close_win_job(job)


def _run_codex(prompt: str, images: list[str], submodel: str, timeout: float) -> str:
    exe = _resolve_cli("codex", "DRAGONPAL_CODEX_BIN")
    if not exe:
        raise RuntimeError("codex CLI not found in PATH. Install it and run `codex login`.")
    with tempfile.TemporaryDirectory(prefix="dragonpal_codex_") as workdir:
        out_path = os.path.join(workdir, "last_message.txt")
        args = [
            "exec",
            "--ephemeral",
            "--skip-git-repo-check",
            "--sandbox",
            "read-only",
            "--color",
            "never",
        ]
        if submodel:
            args.extend(["-m", submodel])
        for img in images:
            args.extend(["-i", img])
        args.extend(["-o", out_path, "-"])
        returncode, stdout, stderr = _run_subprocess(_wrap_command(exe, args), prompt, timeout)
        reply = ""
        if os.path.isfile(out_path):
            with open(out_path, "r", encoding="utf-8", errors="replace") as fh:
                reply = fh.read().strip()
        if not reply:
            reply = stdout.strip()
        if returncode != 0 and not reply:
            err = (stderr or stdout or f"exit {returncode}").strip()
            raise RuntimeError(f"codex failed: {err}")
        return reply


def _extract_claude_text(raw_stdout: str) -> str:
    text = (raw_stdout or "").strip()
    if not text:
        return ""
    try:
        data = json.loads(text)
    except ValueError:
        return text
    if isinstance(data, dict):
        if data.get("is_error"):
            raise RuntimeError(str(data.get("result") or data.get("error") or text))
        if isinstance(data.get("result"), str):
            return data["result"].strip()
        content = data.get("content")
        if isinstance(content, list):
            parts = [str(p.get("text", "")) for p in content if isinstance(p, dict) and p.get("text")]
            if parts:
                return "\n".join(parts).strip()
    return text


def _run_claude(prompt: str, images: list[str], submodel: str, timeout: float) -> str:
    exe = _resolve_cli("claude", "DRAGONPAL_CLAUDE_BIN")
    if not exe:
        raise RuntimeError("claude CLI not found in PATH. Install Claude Code and run `claude auth login`.")
    args = ["-p", "--output-format", "json"]
    if submodel:
        args.extend(["--model", submodel])
    if images:
        args.extend(["--tools", "Read", "--allowedTools", "Read"])
        refs = "\n".join(f"- Use the Read tool to inspect image file: {p}" for p in images)
        prompt = f"{prompt}\n\n{refs}".strip()
    else:
        args.extend(["--tools", ""])

    env = os.environ.copy()
    env.pop("ANTHROPIC_API_KEY", None)
    returncode, stdout, stderr = _run_subprocess(_wrap_command(exe, args), prompt, timeout, env=env)
    reply = _extract_claude_text(stdout)
    if returncode != 0 and not reply:
        err = (stderr or stdout or f"exit {returncode}").strip()
        raise RuntimeError(f"claude failed: {err}")
    return reply


def execute_chat(model: str, messages: list[dict], timeout: float) -> str:
    if model and any(ch.isspace() for ch in model):
        raise ValueError("Invalid bridge model identifier.")
    backend, submodel = route_model(model)
    if backend is None:
        raise ValueError(f"Unknown bridge model '{model}'. Use codex, codex/<model>, claude, or claude/<model>.")
    if submodel and not _SAFE_MODEL_RE.match(submodel):
        raise ValueError("Invalid bridge model identifier.")
    with tempfile.TemporaryDirectory(prefix="dragonpal_bridge_") as tmp_dir:
        prompt, images = _flatten_messages(messages, tmp_dir)
        if not prompt.strip():
            raise ValueError("Empty prompt after parsing messages.")
        if backend == "codex":
            return _run_codex(prompt, images, submodel, timeout)
        return _run_claude(prompt, images, submodel, timeout)


class BridgeServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, server_address, handler_cls, token: str, timeout: int):
        self.bridge_token = token or ""
        self.cli_timeout = timeout
        super().__init__(server_address, handler_cls)


class BridgeHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 30

    def log_message(self, fmt: str, *args) -> None:
        sys.stderr.write(f"[bridge] {self.address_string()} - {fmt % args}\n")

    def _send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=True).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def _send_error_json(self, status: int, message: str, err_type: str = "bridge_error") -> None:
        self._send_json(status, {"error": {"message": message, "type": err_type}})

    def _check_auth(self) -> bool:
        expected = getattr(self.server, "bridge_token", "")
        if not expected:
            return True
        auth = self.headers.get("Authorization", "")
        if not auth.startswith("Bearer "):
            self._send_error_json(401, "Missing Bearer token.", "authentication_error")
            return False
        provided = auth[7:].strip()
        if not hmac.compare_digest(provided, expected):
            self._send_error_json(401, "Invalid Bearer token.", "authentication_error")
            return False
        return True

    def do_GET(self) -> None:
        path = urllib.parse.urlparse(self.path).path.rstrip("/")
        if path == "/health":
            codex_ok = _resolve_cli("codex", "DRAGONPAL_CODEX_BIN") is not None
            claude_ok = _resolve_cli("claude", "DRAGONPAL_CLAUDE_BIN") is not None
            self._send_json(
                200,
                {
                    "ok": True,
                    "codex_available": codex_ok,
                    "claude_available": claude_ok,
                },
            )
            return

        if path == "/v1/models":
            if not self._check_auth():
                return
            now = int(time.time())
            models = [
                {"id": mid, "object": "model", "created": now, "owned_by": "dragonpal-bridge"}
                for mid in DEFAULT_MODELS
            ]
            self._send_json(200, {"object": "list", "data": models})
            return

        self._send_error_json(404, f"Unknown endpoint: {path}", "not_found")

    def do_POST(self) -> None:
        path = urllib.parse.urlparse(self.path).path.rstrip("/")
        if path != "/v1/chat/completions":
            self._send_error_json(404, f"Unknown endpoint: {path}", "not_found")
            return
        if not self._check_auth():
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send_error_json(400, "Invalid Content-Length header.", "invalid_request")
            return
        if length <= 0 or length > MAX_BODY_BYTES:
            code = 413 if length > MAX_BODY_BYTES else 400
            self._send_error_json(code, "Request body empty or exceeds 20 MB limit.", "invalid_request")
            return

        try:
            raw = self.rfile.read(length)
        except (socket.timeout, TimeoutError, OSError):
            self._send_error_json(408, "Timed out reading request body.", "timeout_error")
            return
        if len(raw) != length:
            self._send_error_json(400, "Incomplete request body.", "invalid_request")
            return
        try:
            req = json.loads(raw.decode("utf-8"))
        except Exception:
            self._send_error_json(400, "Malformed JSON payload.", "invalid_request")
            return
        if not isinstance(req, dict):
            self._send_error_json(400, "JSON request body must be an object.", "invalid_request")
            return

        model = str(req.get("model") or "codex")
        messages = req.get("messages")
        if not isinstance(messages, list) or not messages:
            self._send_error_json(400, "Missing non-empty 'messages' list.", "invalid_request")
            return

        timeout = getattr(self.server, "cli_timeout", 80)
        try:
            reply = execute_chat(model, messages, timeout)
        except ValueError as exc:
            self._send_error_json(400, str(exc), "invalid_request")
            return
        except subprocess.TimeoutExpired:
            self._send_error_json(504, f"CLI call timed out after {timeout}s.", "timeout_error")
            return
        except Exception as exc:
            self._send_error_json(502, str(exc), "bridge_error")
            return

        now = int(time.time())
        self._send_json(
            200,
            {
                "id": f"chatcmpl-dp-{now}",
                "object": "chat.completion",
                "created": now,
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


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Standalone DragonPal Android Subscription Bridge")
    parser.add_argument("--host", default="127.0.0.1", help="Bind address (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8765, help="Port to listen on (default: 8765)")
    parser.add_argument("--token", default="", help="Bearer secret required for /v1/* when exposed off-device")
    parser.add_argument("--timeout", type=int, default=80, help="CLI timeout in seconds (default: 80)")
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> int:
    args = parse_args(argv)
    if not _is_loopback_host(args.host) and not args.token.strip():
        sys.stderr.write("ERROR: --token is required when binding to a non-loopback address.\n")
        return 2
    server = BridgeServer((args.host, args.port), BridgeHandler, args.token.strip(), args.timeout)
    print(f"DragonPal Termux Bridge listening on http://{args.host}:{args.port}/v1")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
