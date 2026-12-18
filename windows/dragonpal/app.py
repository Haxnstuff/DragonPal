"""DragonPal Desktop (Windows & Linux).

A floating desktop dragon you can drag around, click to chat with, let look at
your screen, or connect to free open-weight, API-key, subscription CLI, and
local models. Includes an optional Subscription Bridge for DragonPal Android.

Run with:  python -m dragonpal.app   (from the windows/ directory)
"""

import io
import math
import os
import queue
import random
import tempfile
import threading
import tkinter as tk
from tkinter import ttk

import dragonpal.ai_client as ai
import dragonpal.bridge as bridge
import dragonpal.catalog as catalog
import dragonpal.memory as memory
import dragonpal.persona as persona

try:
    import pyttsx3
except Exception:
    pyttsx3 = None


MAGENTA = "#ff00ff"
FALLBACK_BG = "#1a1a2e"
GREEN = "#3fb950"
GREEN_DARK = "#1f7a33"
WING = "#8be09b"
BUBBLE_BG = "#eafaf1"


def _grab_screen():
    """Return a PIL Image of the whole screen, or None if capture fails.

    Tries mss first (cross-platform), then Pillow ImageGrab (Windows/macOS),
    then a Linux subprocess fallback (ImageMagick import or scrot).
    """
    try:
        import mss
        with mss.mss() as sct:
            monitor = sct.monitors[0]
            shot = sct.grab(monitor)
            from PIL import Image
            return Image.frombytes("RGB", shot.size, shot.rgb)
    except Exception:
        pass
    try:
        from PIL import ImageGrab
        img = ImageGrab.grab()
        if img is not None:
            return img
    except Exception:
        pass
    tmp_path = None
    try:
        import subprocess
        from PIL import Image
        fd, tmp_path = tempfile.mkstemp(prefix="dragonpal_shot_", suffix=".png")
        os.close(fd)
        for cmd in (["import", "-window", "root", tmp_path], ["scrot", tmp_path]):
            try:
                r = subprocess.run(cmd, capture_output=True, timeout=10)
                if r.returncode == 0 and os.path.exists(tmp_path) and os.path.getsize(tmp_path) > 0:
                    img = Image.open(tmp_path)
                    img.load()
                    return img
            except Exception:
                continue
    except Exception:
        pass
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass
    return None


class DragonPal:
    """Owns the Tk root, settings window, floating dragon, TTS, and bridge."""

    def __init__(self):
        self.mem = memory.MemoryStore()
        self.root = tk.Tk()
        self.root.title("Dragon Pal")
        self.root.geometry("640x700")
        self.root.minsize(560, 560)
        self.root.resizable(True, True)

        self.overlay = None
        self.chat_win = None
        self.bridge_server = None
        self._current_provider_id = self.mem.provider_id()
        self._closing = False

        self._tts_queue = queue.Queue(maxsize=4)
        self._tts_thread = None
        self._last_clipboard = self._read_clipboard()

        self._build_settings()
        self._start_tts_worker()
        if self.mem.bridge_enabled():
            self._sync_bridge()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.after(1500, self._watch_clipboard)

    # ---------- TTS (single dedicated worker thread for COM safety) ----------

    def _start_tts_worker(self):
        if pyttsx3 is None:
            return

        def worker():
            com_mod = None
            try:
                import pythoncom as _pc
                com_mod = _pc
                com_mod.CoInitialize()
            except Exception:
                try:
                    import comtypes as _ct
                    com_mod = _ct
                    com_mod.CoInitialize()
                except Exception:
                    com_mod = None

            engine = None
            try:
                engine = pyttsx3.init()
                engine.setProperty("rate", 170)
            except Exception:
                engine = None

            try:
                while True:
                    text = self._tts_queue.get()
                    if text is None:
                        break
                    if engine is None:
                        continue
                    try:
                        engine.say(text)
                        engine.runAndWait()
                    except Exception:
                        pass
            finally:
                if com_mod is not None:
                    try:
                        com_mod.CoUninitialize()
                    except Exception:
                        pass

        self._tts_thread = threading.Thread(target=worker, daemon=True)
        self._tts_thread.start()

    def speak(self, text):
        if pyttsx3 is None or not text or not self.mem.tts_enabled() or self._closing:
            return
        while self._tts_queue.full():
            try:
                self._tts_queue.get_nowait()
            except queue.Empty:
                break
        try:
            self._tts_queue.put_nowait(text)
        except queue.Full:
            pass

    # ---------- settings window ----------

    def _row(self, parent, label):
        ttk.Label(parent, text=label, width=16, anchor="e").grid(
            row=parent._r, column=0, sticky="e", padx=(6, 6), pady=3
        )
        entry = ttk.Entry(parent)
        entry.grid(row=parent._r, column=1, sticky="we", padx=(0, 6), pady=3)
        parent._r += 1
        return entry

    def _combo_row(self, parent, label, readonly=False):
        ttk.Label(parent, text=label, width=16, anchor="e").grid(
            row=parent._r, column=0, sticky="e", padx=(6, 6), pady=3
        )
        cb = ttk.Combobox(parent, state="readonly" if readonly else "normal")
        cb.grid(row=parent._r, column=1, sticky="we", padx=(0, 6), pady=3)
        parent._r += 1
        return cb

    def _build_settings(self):
        outer = ttk.Frame(self.root)
        outer.pack(fill="both", expand=True)

        canvas = tk.Canvas(outer, highlightthickness=0)
        vbar = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=vbar.set)
        vbar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)

        f = ttk.Frame(canvas, padding=10)
        win_id = canvas.create_window((0, 0), window=f, anchor="nw")
        f.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(win_id, width=e.width))

        def _on_mousewheel(e):
            if self._closing or not canvas.winfo_exists():
                return
            w = getattr(e, "widget", None)
            if not hasattr(w, "winfo_toplevel") or w.winfo_toplevel() is not self.root:
                return
            num = getattr(e, "num", None)
            if num == 4:
                canvas.yview_scroll(-1, "units")
            elif num == 5:
                canvas.yview_scroll(1, "units")
            else:
                delta = getattr(e, "delta", 0)
                if delta:
                    step = int(-1 * (delta / 120))
                    if step == 0:
                        step = -1 if delta > 0 else 1
                    canvas.yview_scroll(step, "units")

        self.root.bind_all("<MouseWheel>", _on_mousewheel)
        self.root.bind_all("<Button-4>", _on_mousewheel)
        self.root.bind_all("<Button-5>", _on_mousewheel)

        f._r = 0
        f.columnconfigure(1, weight=1)

        self.name = self._row(f, "Dragon name")

        self.provider = self._combo_row(f, "Provider", readonly=True)
        self.provider.configure(values=catalog.PROVIDERS)

        self.provider_hint = ttk.Label(f, text="", foreground="#4b5563", wraplength=440, justify="left")
        self.provider_hint.grid(row=f._r, column=1, sticky="w", padx=(0, 6), pady=(0, 4))
        f._r += 1

        self.baseurl = self._row(f, "Base URL")
        self.apikey = self._row(f, "API key")
        self.apikey.configure(show="*")

        key_opts = ttk.Frame(f)
        key_opts.grid(row=f._r, column=1, sticky="we", padx=(0, 6), pady=(0, 4))
        f._r += 1
        self.show_keys_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(key_opts, text="Show keys", variable=self.show_keys_var, command=self._toggle_show_keys).pack(
            side="left"
        )
        self.cli_btn = ttk.Button(key_opts, text="Check CLI login", command=self.check_cli)
        self.cli_btn.pack(side="right")

        ttk.Label(f, text="Model", width=16, anchor="e").grid(row=f._r, column=0, sticky="e", padx=(6, 6), pady=3)
        model_row = ttk.Frame(f)
        model_row.grid(row=f._r, column=1, sticky="we", padx=(0, 6), pady=3)
        model_row.columnconfigure(0, weight=1)
        f._r += 1
        self.model = ttk.Combobox(model_row)
        self.model.grid(row=0, column=0, sticky="we")
        self.refresh_btn = ttk.Button(model_row, text="Refresh models", command=self.refresh_models)
        self.refresh_btn.grid(row=0, column=1, padx=(6, 0))

        ttk.Separator(f, orient="horizontal").grid(row=f._r, column=0, columnspan=2, sticky="we", pady=8)
        f._r += 1

        self.visionprovider = self._combo_row(f, "Vision provider", readonly=True)
        self.visionprovider.configure(values=["Same as chat provider"] + catalog.PROVIDERS)
        self.visionmodel = self._combo_row(f, "Vision model")
        self.visionmodel.configure(values=catalog.VISION_MODELS)
        self.visionbaseurl = self._combo_row(f, "Vision URL")
        self.visionbaseurl.configure(values=catalog.BASE_URLS)
        self.visionkey = self._row(f, "Vision key")
        self.visionkey.configure(show="*")

        checks = ttk.Frame(f)
        checks.grid(row=f._r, column=1, sticky="w", pady=(4, 4))
        f._r += 1
        self.roaming = tk.BooleanVar()
        self.tts_enabled = tk.BooleanVar()
        self.clipboard_enabled = tk.BooleanVar()
        ttk.Checkbutton(checks, text="Roam on its own", variable=self.roaming).pack(anchor="w")
        ttk.Checkbutton(checks, text="Speak replies out loud (TTS)", variable=self.tts_enabled).pack(anchor="w")
        ttk.Checkbutton(checks, text="React to copied text (clipboard)", variable=self.clipboard_enabled).pack(anchor="w")

        btns = ttk.Frame(f)
        btns.grid(row=f._r, column=0, columnspan=2, sticky="we", pady=(8, 4))
        f._r += 1
        ttk.Button(btns, text="Test connection", command=self.test_connection).pack(side="left", padx=3)
        ttk.Button(btns, text="Save", command=self.save).pack(side="left", padx=3)
        self.start_btn = ttk.Button(btns, text="Start dragon", command=self.toggle_dragon)
        self.start_btn.pack(side="left", padx=3)
        ttk.Button(btns, text="Open chat", command=self.open_chat).pack(side="left", padx=3)
        ttk.Button(btns, text="Reset memory", command=self.reset_memory).pack(side="left", padx=3)

        self.status = ttk.Label(f, text="", foreground="#374151", wraplength=580, justify="left")
        self.status.grid(row=f._r, column=0, columnspan=2, sticky="w", pady=(6, 8))
        f._r += 1

        # Subscription bridge frame (for Android & local apps)
        bf = ttk.LabelFrame(f, text="Subscription Bridge (for Android / LAN)", padding=8)
        bf.grid(row=f._r, column=0, columnspan=2, sticky="we", pady=(2, 6))
        bf.columnconfigure(1, weight=1)
        f._r += 1

        self.bridge_enabled_var = tk.BooleanVar(value=self.mem.bridge_enabled())
        self.bridge_lan_var = tk.BooleanVar(value=self.mem.bridge_lan())
        self.bridge_port_var = tk.StringVar(value=str(self.mem.bridge_port()))
        self.bridge_url_var = tk.StringVar(value="")
        self.bridge_token_var = tk.StringVar(value=self.mem.bridge_token())

        top_b = ttk.Frame(bf)
        top_b.grid(row=0, column=0, columnspan=3, sticky="we", pady=(0, 4))
        ttk.Checkbutton(top_b, text="Enable bridge", variable=self.bridge_enabled_var, command=self._on_bridge_toggle).pack(
            side="left", padx=(0, 10)
        )
        ttk.Checkbutton(top_b, text="Allow LAN (for Android)", variable=self.bridge_lan_var, command=self._on_bridge_toggle).pack(
            side="left", padx=(0, 10)
        )
        ttk.Label(top_b, text="Port:").pack(side="left")
        ttk.Entry(top_b, textvariable=self.bridge_port_var, width=7).pack(side="left", padx=(4, 0))

        ttk.Label(bf, text="Bridge URL:").grid(row=1, column=0, sticky="e", padx=(0, 6), pady=2)
        ttk.Entry(bf, textvariable=self.bridge_url_var, state="readonly").grid(row=1, column=1, sticky="we", pady=2)
        ttk.Button(bf, text="Copy", command=lambda: self._copy_text(self.bridge_url_var.get(), "Bridge URL")).grid(
            row=1, column=2, padx=(6, 0), pady=2
        )

        ttk.Label(bf, text="Bridge token:").grid(row=2, column=0, sticky="e", padx=(0, 6), pady=2)
        self.bridge_token_entry = ttk.Entry(bf, textvariable=self.bridge_token_var, state="readonly", show="*")
        self.bridge_token_entry.grid(row=2, column=1, sticky="we", pady=2)
        tok_btns = ttk.Frame(bf)
        tok_btns.grid(row=2, column=2, padx=(6, 0), pady=2)
        ttk.Button(tok_btns, text="Copy", command=lambda: self._copy_text(self.bridge_token_var.get(), "Bridge token")).pack(
            side="left"
        )
        ttk.Button(tok_btns, text="New", command=self._regen_bridge_token).pack(side="left", padx=(4, 0))

        self.bridge_status = ttk.Label(bf, text="Bridge stopped", foreground="#4b5563")
        self.bridge_status.grid(row=3, column=0, columnspan=3, sticky="w", pady=(4, 0))

        # Load current saved state
        self.name.insert(0, self.mem.dragon_name())
        self.baseurl.insert(0, self.mem.base_url())
        self.model.set(self.mem.model())
        self.visionmodel.set(self.mem.vision_model())
        self.visionbaseurl.set(self.mem.vision_base_url())
        self.visionkey.insert(0, self.mem.vision_api_key())
        self.roaming.set(self.mem.roaming())
        self.tts_enabled.set(self.mem.tts_enabled())
        self.clipboard_enabled.set(self.mem.clipboard_enabled())

        pid = self.mem.provider_id()
        self._current_provider_id = pid
        idx = catalog.index_of_id(pid)
        self.provider.current(idx)
        self.apikey.insert(0, self.mem.api_key_for_id(pid))
        self._set_chat_models(pid)
        self._update_provider_controls(pid)

        vpid = self.mem.vision_provider_id()
        vidx = 0 if vpid == "same" else catalog.index_of_id(vpid) + 1
        self.visionprovider.current(vidx)

        self.provider.bind("<<ComboboxSelected>>", self._on_provider_changed)
        self.visionprovider.bind("<<ComboboxSelected>>", self._on_vision_provider_changed)

        self._update_bridge_display()
        self.refresh_status()

    def _toggle_show_keys(self):
        ch = "" if self.show_keys_var.get() else "*"
        self.apikey.configure(show=ch)
        self.visionkey.configure(show=ch)
        self.bridge_token_entry.configure(show=ch)

    def _ui(self, fn):
        if self._closing:
            return

        def run():
            if self._closing:
                return
            try:
                fn()
            except (tk.TclError, RuntimeError):
                pass

        try:
            self.root.after(0, run)
        except (tk.TclError, RuntimeError):
            pass

    def _copy_text(self, value, label):
        if not value:
            return
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(value)
            self._last_clipboard = value
            self.status.configure(text="%s copied to clipboard." % label)
        except Exception:
            pass

    def _regen_bridge_token(self):
        tok = self.mem.regenerate_bridge_token()
        self.bridge_token_var.set(tok)
        if self.bridge_server is not None and self.bridge_server.running:
            self._sync_bridge()
        self.status.configure(text="Generated new bridge token.")

    def _on_bridge_toggle(self):
        self.mem.set_bridge_enabled(self.bridge_enabled_var.get())
        self.mem.set_bridge_lan(self.bridge_lan_var.get())
        self.mem.set_bridge_port(self.bridge_port_var.get())
        self._sync_bridge()

    def _sync_bridge(self):
        if self.bridge_server is not None:
            self.bridge_server.stop()
            self.bridge_server = None
        if not self.mem.bridge_enabled():
            self._update_bridge_display()
            return
        host = "0.0.0.0" if self.mem.bridge_lan() else "127.0.0.1"
        port = self.mem.bridge_port()
        token = self.mem.bridge_token()
        self.bridge_token_var.set(token)
        try:
            srv = bridge.BridgeServer(mem=self.mem, host=host, port=port, token=token)
            srv.start()
            self.bridge_server = srv
            self._update_bridge_display()
        except Exception as e:
            err = str(e)
            self.bridge_status.configure(text="Bridge error: " + err)
            self.status.configure(text="Bridge failed to start: " + err)

    def _update_bridge_display(self):
        if self.bridge_server is not None and self.bridge_server.running:
            url = self.bridge_server.display_url()
            self.bridge_url_var.set(url)
            self.bridge_status.configure(text="Listening at " + url)
        else:
            host = bridge.get_lan_ip() if self.mem.bridge_lan() else "127.0.0.1"
            self.bridge_url_var.set("http://%s:%d/v1" % (host, self.mem.bridge_port()))
            self.bridge_status.configure(text="Bridge stopped")

    def _set_chat_models(self, pid, models=None):
        vals = models if models is not None else catalog.chat_models(pid)
        self.model.configure(values=vals)

    def _update_provider_controls(self, pid):
        p = catalog.by_id(pid)
        self.provider_hint.configure(text=p.hint)
        is_cli = p.protocol in (catalog.PROTOCOL_CODEX_CLI, catalog.PROTOCOL_CLAUDE_CLI)
        if is_cli:
            self.baseurl.configure(state="disabled")
            self.apikey.configure(state="disabled")
            self.cli_btn.configure(state="normal")
        else:
            self.baseurl.configure(state="normal")
            self.apikey.configure(state="normal")
            self.cli_btn.configure(state="disabled")

    def _on_provider_changed(self, event=None):
        self.save_key_for_current()
        idx = self.provider.current()
        p = catalog.preset(idx)
        self._current_provider_id = p.id
        self.mem.set_provider_id(p.id)
        self._set_chat_models(p.id)
        self._update_provider_controls(p.id)

        self.apikey.configure(state="normal")
        self.apikey.delete(0, "end")
        self.apikey.insert(0, self.mem.api_key_for_id(p.id))

        if p.id != "custom":
            self.baseurl.configure(state="normal")
            self.baseurl.delete(0, "end")
            self.baseurl.insert(0, p.base_url)
            self.mem.set_base_url(p.base_url)
            self.model.set(p.default_chat)
            self.mem.set_model(p.default_chat)
            if self.visionprovider.current() == 0:
                self.visionbaseurl.set("")
                self.visionmodel.set(p.default_vision)
                self.mem.set_vision_base_url("")
                self.mem.set_vision_model(p.default_vision)

        self._update_provider_controls(p.id)
        self.refresh_status()

    def _on_vision_provider_changed(self, event=None):
        vidx = self.visionprovider.current()
        if vidx <= 0:
            self.visionbaseurl.set("")
            p = catalog.by_id(self._current_provider_id)
            self.visionmodel.set(p.default_vision)
            return
        vp = catalog.preset(vidx - 1)
        if vp.id != "custom":
            self.visionbaseurl.set(vp.base_url)
            self.visionmodel.set(vp.default_vision)

    def save_key_for_current(self):
        if str(self.apikey.cget("state")) == "disabled":
            return
        self.mem.set_api_key_for_id(self._current_provider_id, self.apikey.get().strip())

    def save(self):
        idx = self.provider.current()
        p = catalog.preset(idx)
        self._current_provider_id = p.id
        self.mem.set_provider_id(p.id)
        if p.protocol not in (catalog.PROTOCOL_CODEX_CLI, catalog.PROTOCOL_CLAUDE_CLI):
            self.mem.set_api_key_for_id(p.id, self.apikey.get().strip())
        self.mem.set_dragon_name(self.name.get().strip() or "Ember")
        self.mem.set_base_url(self.baseurl.get().strip())
        self.mem.set_model(self.model.get().strip())

        vidx = self.visionprovider.current()
        vpid = "same" if vidx <= 0 else catalog.preset(vidx - 1).id
        self.mem.set_vision_provider_id(vpid)
        self.mem.set_vision_model(self.visionmodel.get().strip())
        self.mem.set_vision_base_url(self.visionbaseurl.get().strip())
        self.mem.set_vision_api_key(self.visionkey.get().strip())

        roam_on = self.roaming.get()
        self.mem.set_roaming(roam_on)
        self.mem.set_tts_enabled(self.tts_enabled.get())
        self.mem.set_clipboard_enabled(self.clipboard_enabled.get())
        self.mem.set_bridge_enabled(self.bridge_enabled_var.get())
        self.mem.set_bridge_lan(self.bridge_lan_var.get())
        self.mem.set_bridge_port(self.bridge_port_var.get())
        self._sync_bridge()

        if self.overlay is not None and self.overlay.alive():
            self.overlay.set_roaming(roam_on)

        self.status.configure(text="Saved")

    def _provider_ready(self):
        pid = self.mem.provider_id()
        p = catalog.by_id(pid)
        if p.protocol in (catalog.PROTOCOL_CODEX_CLI, catalog.PROTOCOL_CLAUDE_CLI):
            return True, ""
        base = self.mem.base_url()
        if not base:
            return False, "Enter a Base URL first."
        if p.requires_key and not self.mem.api_key() and not catalog.is_local_url(base):
            return False, "Add your API key for %s first." % p.label
        return True, ""

    def check_cli(self):
        pid = catalog.preset(self.provider.current()).id
        cli = "codex" if pid == "openai_sub" else "claude"
        self.status.configure(text="Checking %s CLI login status..." % cli)

        def work():
            installed, logged_in, detail = ai.check_cli_auth(cli)
            if not installed:
                msg = detail
            elif logged_in:
                msg = "%s CLI is ready (%s)." % (cli, detail)
            else:
                login_cmd = "codex login" if cli == "codex" else "claude auth login"
                msg = "%s CLI not signed in (%s). Run '%s' in a terminal." % (cli, detail, login_cmd)
            self._ui(lambda m=msg: self.status.configure(text=m))

        threading.Thread(target=work, daemon=True).start()

    def refresh_models(self):
        self.save()
        pid = self.mem.provider_id()
        base = self.mem.base_url()
        key = self.mem.api_key()
        self.status.configure(text="Fetching models...")

        def work():
            try:
                chat_m, vision_m = ai.fetch_models(pid, base, key)

                def apply_lists():
                    self.model.configure(values=chat_m)
                    if chat_m and not self.model.get().strip():
                        self.model.set(chat_m[0])
                    if self.visionprovider.current() == 0 and vision_m:
                        self.visionmodel.configure(values=vision_m)
                    self.status.configure(text="Loaded %d models for %s." % (len(chat_m), catalog.by_id(pid).label))

                self._ui(apply_lists)
            except Exception as e:
                err = str(e)
                self._ui(lambda msg=err: self.status.configure(text="Model refresh failed: " + msg))

        threading.Thread(target=work, daemon=True).start()

    def test_connection(self):
        self.save()
        ok, why = self._provider_ready()
        if not ok:
            self.status.configure(text=why)
            return
        self.status.configure(text="Testing connection...")
        model_label = self.mem.model() or "default"

        def work():
            try:
                ai.test(self.mem)
                self._ui(lambda m=model_label: self.status.configure(text="Connected. Model: " + m))
            except Exception as e:
                err = str(e)
                self._ui(lambda msg=err: self.status.configure(text="Connection failed: " + msg))

        threading.Thread(target=work, daemon=True).start()

    def toggle_dragon(self):
        if self.overlay is not None and self.overlay.alive():
            self.stop_dragon()
        else:
            self.start_dragon()

    def start_dragon(self):
        self.save()
        ok, why = self._provider_ready()
        if not ok:
            self.status.configure(text=why)
            return
        if self.overlay is not None and self.overlay.alive():
            self.status.configure(text="Dragon is already roaming.")
            return
        self.overlay = DragonOverlay(self)
        self.start_btn.configure(text="Stop dragon")
        self.status.configure(text="Left-click dragon to chat, click the eye to look, right-click for menu.")

    def stop_dragon(self):
        if self.overlay is not None:
            self.overlay.close()
            self.overlay = None
        self.start_btn.configure(text="Start dragon")
        self.status.configure(text="Dragon tucked away.")

    def open_chat(self):
        if self.chat_win is None or not self.chat_win.alive():
            self.chat_win = ChatWindow(self)
        self.chat_win.win.deiconify()
        self.chat_win.win.lift()

    def reset_memory(self):
        self.mem.reset_memory()
        if self.overlay is not None and self.overlay.alive():
            self.overlay.refresh_mood()
        if self.chat_win is not None and self.chat_win.alive():
            self.chat_win.session.clear()
            self.chat_win._update_header()
            self.chat_win.add("--- Memory reset ---")
        self.status.configure(text="Memory reset. Dragon forgot everything.")

    def refresh_status(self):
        pid = self.mem.provider_id()
        p = catalog.by_id(pid)
        if p.protocol in (catalog.PROTOCOL_CODEX_CLI, catalog.PROTOCOL_CLAUDE_CLI):
            self.status.configure(text=p.label + " selected (click Check CLI login or Test connection).")
        elif not p.requires_key or catalog.is_local_url(self.mem.base_url()):
            self.status.configure(text=p.label + " selected (no API key needed).")
        elif self.mem.api_key():
            self.status.configure(text=p.label + " | API key set")
        else:
            self.status.configure(text=p.label + " | add your API key")

    # ---------- vision ----------

    def look_at_screen(self):
        vpid = self.mem.effective_vision_provider_id()
        vp = catalog.by_id(vpid)
        vbase = self.mem.effective_vision_base_url()
        vkey = self.mem.effective_vision_api_key()
        vmodel = self.mem.vision_model()
        if not vmodel:
            self.post_to_dragon("No vision model is set, so I can't see the screen.")
            return
        if vp.protocol not in (catalog.PROTOCOL_CODEX_CLI, catalog.PROTOCOL_CLAUDE_CLI):
            if not vbase:
                self.post_to_dragon("No vision Base URL is configured.")
                return
            if vp.requires_key and not vkey and not catalog.is_local_url(vbase):
                self.post_to_dragon("Add an API key for your vision provider (%s) first." % vp.label)
                return
        self.post_to_dragon("Let me take a look...")
        threading.Thread(target=self._do_vision, daemon=True).start()

    def _do_vision(self):
        try:
            img = _grab_screen()
            if img is None:
                self.post_to_dragon(
                    "Couldn't grab the screen. Screen viewing needs pillow and mss (pip install pillow mss), and an X11 session on Linux."
                )
                return
            max_w = 1280
            if img.width > max_w:
                img = img.resize((max_w, int(img.height * max_w / img.width)))
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            prompt = (
                "You are looking at the user's screen right now. In your dragon voice, "
                "react to what's on screen: briefly say what you see and give ONE short, "
                "helpful or fun suggestion or comment. 1-2 sentences max."
            )
            text = ai.vision(self.mem, buf.getvalue(), prompt)
            self.post_to_dragon(text)
        except Exception as e:
            self.post_to_dragon("Screen view error: " + str(e))

    # ---------- clipboard reactions ----------

    def _read_clipboard(self):
        try:
            return self.root.clipboard_get()
        except Exception:
            return ""

    def _watch_clipboard(self):
        if self._closing:
            return
        try:
            txt = self._read_clipboard()
            if txt and txt != self._last_clipboard:
                self._last_clipboard = txt
                if self.mem.clipboard_enabled() and 2 <= len(txt) <= 500:
                    if not persona.looks_like_secret(txt):
                        ok, _ = self._provider_ready()
                        if ok:
                            self.react_to_text(txt)
        except Exception:
            pass
        self.root.after(1500, self._watch_clipboard)

    def react_to_text(self, text):
        if persona.is_dragon_threat(text):
            self.mem.set_mood("grumpy")
            self._ui(lambda: self.overlay.refresh_mood() if self.overlay is not None and self.overlay.alive() else None)
            self.post_to_dragon(random.choice(persona.GRUMPY_QUIPS))
        prompt = (
            'The user selected or copied this text: "%s". As the dragon, react helpfully: '
            "give a SHORT explanation, definition, or a rewrite suggestion (pick whichever "
            "fits). 1-2 sentences. Keep your personality." % text
        )

        def work():
            try:
                out = ai.chat(self.mem, [ai.Msg("user", prompt)])
                self.mem.remember("assistant", "re: " + text + " -> " + out)
                self.post_to_dragon(out)
            except Exception as e:
                self.post_to_dragon("Error: " + str(e))

        threading.Thread(target=work, daemon=True).start()

    def post_to_dragon(self, text):
        """Route a message to the floating dragon bubble, chat window, and TTS."""
        def show():
            if self.overlay is not None and self.overlay.alive():
                self.overlay.show_bubble(text)
            if self.chat_win is not None and self.chat_win.alive():
                self.chat_win.append(self.mem.dragon_name() + ": " + text)

        self._ui(show)
        self.speak(text)

    def _on_close(self):
        self._closing = True
        if self.bridge_server is not None:
            self.bridge_server.stop()
            self.bridge_server = None
        if self.overlay is not None:
            self.overlay.close()
            self.overlay = None
        try:
            self._tts_queue.put_nowait(None)
        except Exception:
            pass
        self.root.destroy()

    def run(self):
        self.root.mainloop()


class BubbleWindow:
    """Separate borderless topmost speech bubble anchored near the dragon."""

    def __init__(self, parent_win):
        self.parent_win = parent_win
        self.win = tk.Toplevel(parent_win)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.withdraw()

        self.frame = tk.Frame(self.win, bg=BUBBLE_BG, highlightbackground=GREEN_DARK, highlightthickness=2)
        self.frame.pack(fill="both", expand=True)
        self.label = tk.Label(
            self.frame,
            text="",
            bg=BUBBLE_BG,
            fg="#1a1a2e",
            font=("TkDefaultFont", 10),
            justify="left",
            wraplength=260,
            padx=10,
            pady=8,
        )
        self.label.pack()
        self.label.bind("<Button-1>", lambda e: self.hide())
        self.frame.bind("<Button-1>", lambda e: self.hide())
        self._hide_after = None

    def alive(self):
        try:
            return self.win.winfo_exists()
        except Exception:
            return False

    def show(self, text):
        if not self.alive():
            return
        if not text:
            self.hide()
            return
        self.label.configure(text=text)
        self.win.update_idletasks()
        self.sync_position()
        self.win.deiconify()
        self.win.lift()
        if self._hide_after is not None:
            try:
                self.win.after_cancel(self._hide_after)
            except Exception:
                pass
        self._hide_after = self.win.after(10000, self.hide)

    def sync_position(self):
        if not self.alive():
            return
        try:
            px = self.parent_win.winfo_x()
            py = self.parent_win.winfo_y()
            pw = self.parent_win.winfo_width() or 180
            bw = self.win.winfo_reqwidth()
            bh = self.win.winfo_reqheight()
            sw = self.win.winfo_screenwidth()
            sh = self.win.winfo_screenheight()
            bx = max(8, min(sw - bw - 8, px + (pw - bw) // 2))
            by = py - bh - 6
            if by < 8:
                by = min(sh - bh - 8, py + 150)
            self.win.geometry("+%d+%d" % (bx, by))
        except Exception:
            pass

    def hide(self):
        if not self.alive():
            return
        if self._hide_after is not None:
            try:
                self.win.after_cancel(self._hide_after)
            except Exception:
                pass
            self._hide_after = None
        self.win.withdraw()

    def close(self):
        self.hide()
        if self.alive():
            try:
                self.win.destroy()
            except Exception:
                pass


class DragonOverlay:
    """The floating, draggable, breathing dragon window."""

    def __init__(self, app):
        self.app = app
        self.mem = app.mem
        self.win = tk.Toplevel(app.root)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.geometry("+%d+%d" % (60, 140))

        bg_color = MAGENTA
        try:
            self.win.attributes("-transparentcolor", MAGENTA)
        except tk.TclError:
            bg_color = FALLBACK_BG

        self.canvas = tk.Canvas(self.win, width=180, height=160, bg=bg_color, highlightthickness=0)
        self.canvas.pack()

        self.bubble = BubbleWindow(self.win)
        self._phase = 0.0
        self._dragging = False
        self._moved = False
        self._down = (0, 0)
        self._start = (0, 0)
        self._on_eye = False
        self._roaming = self.mem.roaming()
        self._breathe_after = None
        self._wander_after = None
        self._slide_after = None

        self.menu = tk.Menu(self.win, tearoff=0)
        self.menu.add_command(label="Open Chat", command=self.app.open_chat)
        self.menu.add_command(label="Look at Screen", command=self.app.look_at_screen)
        self.menu.add_command(label="Toggle Roaming", command=self._menu_toggle_roam)
        self.menu.add_command(label="Toggle Voice", command=self._menu_toggle_tts)
        self.menu.add_separator()
        self.menu.add_command(label="Show Settings", command=self._show_settings)
        self.menu.add_command(label="Hide Dragon", command=self.app.stop_dragon)

        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_move)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<Button-3>", self._on_right_click)
        self.canvas.bind("<Button-2>", self._on_right_click)

        self._draw()
        self._breathe()
        if self._roaming:
            self._schedule_wander()

    def alive(self):
        try:
            return self.win.winfo_exists()
        except Exception:
            return False

    def refresh_mood(self):
        if self.alive():
            self._draw()

    def _menu_toggle_roam(self):
        new_val = not self._roaming
        self.mem.set_roaming(new_val)
        self.app.roaming.set(new_val)
        self.set_roaming(new_val)

    def _menu_toggle_tts(self):
        new_val = not self.mem.tts_enabled()
        self.mem.set_tts_enabled(new_val)
        self.app.tts_enabled.set(new_val)

    def _show_settings(self):
        self.app.root.deiconify()
        self.app.root.lift()

    def _on_right_click(self, e):
        try:
            self.menu.tk_popup(e.x_root, e.y_root)
        finally:
            self.menu.grab_release()

    def set_roaming(self, enabled):
        enabled = bool(enabled)
        if enabled == self._roaming:
            return
        self._roaming = enabled
        if enabled:
            self._schedule_wander()
        else:
            if self._wander_after is not None:
                try:
                    self.win.after_cancel(self._wander_after)
                except Exception:
                    pass
                self._wander_after = None
            if self._slide_after is not None:
                try:
                    self.win.after_cancel(self._slide_after)
                except Exception:
                    pass
                self._slide_after = None

    def _draw(self):
        c = self.canvas
        c.delete("dragon")
        c.delete("eye")
        r = 34 + 3 * math.sin(self._phase)
        cx, cy = 90, 92
        grumpy = self.mem.mood() == "grumpy"
        body_color = "#68a347" if grumpy else GREEN

        # tail
        c.create_polygon(
            cx - r, cy + 4, cx - r - 22, cy + 16, cx - r - 6, cy - 8,
            fill=body_color, outline=GREEN_DARK, tags=("dragon",),
        )
        # wings
        c.create_oval(cx - r - 16, cy - 34, cx - r + 8, cy - 2, fill=WING, outline=GREEN_DARK, tags=("dragon",))
        c.create_oval(cx + r - 8, cy - 34, cx + r + 16, cy - 2, fill=WING, outline=GREEN_DARK, tags=("dragon",))
        # body
        c.create_oval(
            cx - r, cy - r, cx + r, cy + r,
            fill=body_color, outline=GREEN_DARK, width=2, tags=("dragon",),
        )
        # eyes
        c.create_oval(cx - 16, cy - 18, cx - 2, cy - 4, fill="white", outline=GREEN_DARK, tags=("dragon",))
        c.create_oval(cx + 2, cy - 18, cx + 16, cy - 4, fill="white", outline=GREEN_DARK, tags=("dragon",))
        c.create_oval(cx - 11, cy - 13, cx - 6, cy - 8, fill="black", tags=("dragon",))
        c.create_oval(cx + 6, cy - 13, cx + 11, cy - 8, fill="black", tags=("dragon",))

        if grumpy:
            # furrowed eyebrows and pouty frown
            c.create_line(cx - 17, cy - 21, cx - 3, cy - 16, fill=GREEN_DARK, width=2, tags=("dragon",))
            c.create_line(cx + 3, cy - 16, cx + 17, cy - 21, fill=GREEN_DARK, width=2, tags=("dragon",))
            c.create_arc(
                cx - 9, cy + 6, cx + 9, cy + 18, start=20, extent=140,
                style="arc", outline=GREEN_DARK, width=2, tags=("dragon",),
            )
        else:
            c.create_arc(
                cx - 10, cy + 2, cx + 10, cy + 16, start=200, extent=140,
                style="arc", outline=GREEN_DARK, width=2, tags=("dragon",),
            )

        # eye button (top-right): click to capture & react to screen
        ex, ey = cx + r - 4, cy - r + 6
        c.create_oval(ex - 10, ey - 10, ex + 10, ey + 10, fill="white", outline=GREEN_DARK, width=2, tags=("eye",))
        c.create_oval(ex - 4, ey - 4, ex + 4, ey + 4, fill="black", tags=("eye",))

    def _breathe(self):
        if not self.alive():
            return
        self._phase += 0.15
        self._draw()
        self._breathe_after = self.win.after(70, self._breathe)

    def _schedule_wander(self):
        if not self.alive() or not self._roaming:
            return
        if not self._dragging:
            sw = self.win.winfo_screenwidth()
            sh = self.win.winfo_screenheight()
            tx = random.randint(0, max(1, sw - 190))
            ty = random.randint(40, max(41, sh - 180))
            self._slide_to(tx, ty)
        self._wander_after = self.win.after(3500, self._schedule_wander)

    def _slide_to(self, tx, ty):
        x = self.win.winfo_x()
        y = self.win.winfo_y()
        steps = 12
        dx = (tx - x) / steps
        dy = (ty - y) / steps

        def step(i):
            if not self.alive() or self._dragging or not self._roaming:
                return
            if i >= steps:
                return
            self.win.geometry("+%d+%d" % (int(x + dx * (i + 1)), int(y + dy * (i + 1))))
            self.bubble.sync_position()
            self._slide_after = self.win.after(40, lambda idx=i + 1: step(idx))

        step(0)

    def _on_press(self, e):
        self._dragging = True
        self._moved = False
        self._down = (e.x_root, e.y_root)
        self._start = (self.win.winfo_x(), self.win.winfo_y())
        cur = self.canvas.find_withtag("current")
        self._on_eye = bool(cur) and "eye" in self.canvas.gettags(cur[0])

    def _on_move(self, e):
        dx = e.x_root - self._down[0]
        dy = e.y_root - self._down[1]
        if abs(dx) > 6 or abs(dy) > 6:
            self._moved = True
        self.win.geometry("+%d+%d" % (self._start[0] + dx, self._start[1] + dy))
        self.bubble.sync_position()

    def _on_release(self, e):
        self._dragging = False
        if self._moved:
            return
        if self._on_eye:
            self.app.look_at_screen()
        else:
            self.app.open_chat()

    def show_bubble(self, text):
        if self.alive():
            self.bubble.show(text)

    def close(self):
        self._roaming = False
        for aid in (self._breathe_after, self._wander_after, self._slide_after):
            if aid is not None:
                try:
                    self.win.after_cancel(aid)
                except Exception:
                    pass
        self._breathe_after = None
        self._wander_after = None
        self._slide_after = None
        self.bubble.close()
        if self.alive():
            try:
                self.win.destroy()
            except Exception:
                pass


class ChatWindow:
    """Thread-safe chat dialog linked to DragonPal memory and overlay."""

    def __init__(self, app):
        self.app = app
        self.mem = app.mem
        self.session = []
        self.win = tk.Toplevel(app.root)
        self.win.title("Dragon chat")
        self.win.geometry("460x520")

        self.header = ttk.Label(self.win, text="")
        self.header.pack(fill="x", padx=6, pady=(6, 0))
        self._update_header()

        self.log = tk.Text(self.win, state="disabled", wrap="word", height=20)
        self.log.pack(fill="both", expand=True, padx=6, pady=6)

        bar = ttk.Frame(self.win)
        bar.pack(fill="x", padx=6, pady=(0, 6))
        self.entry = ttk.Entry(bar)
        self.entry.pack(side="left", fill="x", expand=True)
        ttk.Button(bar, text="Look", command=self.app.look_at_screen).pack(side="left", padx=(4, 0))
        ttk.Button(bar, text="Send", command=self._on_send).pack(side="left", padx=(4, 0))
        self.entry.bind("<Return>", lambda e: self._on_send())

        self.lines = []
        self.add("Say hi to %s!" % self.mem.dragon_name())

    def alive(self):
        try:
            return self.win.winfo_exists()
        except Exception:
            return False

    def _update_header(self):
        if not self.alive():
            return
        self.header.configure(text=self.mem.dragon_name() + (" (grumpy)" if self.mem.mood() == "grumpy" else ""))

    def add(self, text):
        self.lines.append(text)
        self._render()

    def append(self, text):
        self.add(text)

    def _render(self):
        if not self.alive():
            return
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        if self.lines:
            self.log.insert("1.0", "\n".join(self.lines) + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _on_send(self):
        text = self.entry.get().strip()
        if not text:
            return
        self.entry.delete(0, "end")
        self.add("You: " + text)

        ok, why = self.app._provider_ready()
        if not ok:
            self.add(self.mem.dragon_name() + ": " + why)
            return

        if persona.is_dragon_threat(text):
            self.mem.set_mood("grumpy")
        elif persona.is_apology(text) and self.mem.mood() == "grumpy":
            self.mem.set_mood("happy")
        self._update_header()
        if self.app.overlay is not None and self.app.overlay.alive():
            self.app.overlay.refresh_mood()
        self.mem.remember("user", text)

        self.session.append(ai.Msg("user", text))
        if len(self.session) > 20:
            self.session = self.session[-20:]
        snapshot = list(self.session)

        self.add(self.mem.dragon_name() + " is thinking...")
        thinking_idx = len(self.lines) - 1

        def work():
            try:
                out = ai.chat(self.mem, snapshot)

                def on_ok(reply=out):
                    self.mem.remember("assistant", reply)
                    if self.alive():
                        self.session.append(ai.Msg("assistant", reply))
                        if len(self.session) > 20:
                            self.session = self.session[-20:]
                        if thinking_idx < len(self.lines):
                            self.lines[thinking_idx] = self.mem.dragon_name() + ": " + reply
                        else:
                            self.lines.append(self.mem.dragon_name() + ": " + reply)
                        self._render()
                    if self.app.overlay is not None and self.app.overlay.alive():
                        self.app.overlay.show_bubble(reply)

                self.app._ui(on_ok)
                self.app.speak(out)
            except Exception as e:
                err = str(e)

                def on_err(msg=err):
                    if self.alive():
                        if thinking_idx < len(self.lines):
                            self.lines[thinking_idx] = self.mem.dragon_name() + ": (error: " + msg + ")"
                        else:
                            self.lines.append(self.mem.dragon_name() + ": (error: " + msg + ")")
                        self._render()

                self.app._ui(on_err)

        threading.Thread(target=work, daemon=True).start()


def main():
    DragonPal().run()


if __name__ == "__main__":
    main()
