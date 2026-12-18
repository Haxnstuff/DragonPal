"""Settings, rolling memory, and mood persisted atomically to a JSON file."""

import json
import os
import secrets
import tempfile
import threading
from urllib.parse import urlparse

import dragonpal.catalog as catalog


class MemoryStore:
    """Thread-safe persistent store for DragonPal settings and chat history."""

    def __init__(self, path=None):
        if path is None:
            path = os.path.join(os.path.expanduser("~"), ".dragonpal", "state.json")
        self.path = path
        self._lock = threading.RLock()
        self.data = self._load()
        self._migrate_if_needed()

    def _load(self):
        if os.path.exists(self.path):
            try:
                with open(self.path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                return data if isinstance(data, dict) else {}
            except (ValueError, OSError):
                return {}
        return {}

    def _save(self):
        with self._lock:
            parent = os.path.dirname(os.path.abspath(self.path))
            tmp_path = None
            try:
                os.makedirs(parent, exist_ok=True)
                fd, tmp_path = tempfile.mkstemp(prefix=".state_", suffix=".tmp", dir=parent)
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    json.dump(self.data, f, ensure_ascii=False, indent=2)
                os.replace(tmp_path, self.path)
                tmp_path = None
            except OSError:
                pass
            finally:
                if tmp_path and os.path.exists(tmp_path):
                    try:
                        os.remove(tmp_path)
                    except OSError:
                        pass

    def _migrate_if_needed(self):
        with self._lock:
            if self.data.get("schema_version") == 2 and "provider_id" in self.data:
                return
            changed = False
            # Migrate old numeric key_0..key_8 slots into key_id_<id>
            for old_idx, pid in catalog.LEGACY_INDEX_TO_ID.items():
                old_key_field = "key_" + str(old_idx)
                new_key_field = "key_id_" + pid
                old_val = self.data.get(old_key_field, "")
                if old_val and not self.data.get(new_key_field):
                    self.data[new_key_field] = old_val
                    changed = True

            # Also share migrated OpenRouter key with openrouter_free slot
            if self.data.get("key_id_openrouter") and not self.data.get("key_id_openrouter_free"):
                self.data["key_id_openrouter_free"] = self.data["key_id_openrouter"]
                changed = True

            if "provider_id" not in self.data:
                saved_url = str(self.data.get("base_url", "") or "").strip()
                saved_model = str(self.data.get("model", "") or "").strip()
                old_idx = self.data.get("provider", None)
                if saved_url:
                    pid = catalog.detect_provider_id(saved_url, saved_model)
                    if pid == "custom" and isinstance(old_idx, int) and old_idx in catalog.LEGACY_INDEX_TO_ID:
                        pid = catalog.LEGACY_INDEX_TO_ID[old_idx]
                elif isinstance(old_idx, int) and old_idx in catalog.LEGACY_INDEX_TO_ID and old_idx != 0:
                    pid = catalog.LEGACY_INDEX_TO_ID[old_idx]
                else:
                    pid = "openrouter_free"
                self.data["provider_id"] = pid
                changed = True

            legacy_single = self.data.get("api_key", "")
            if legacy_single:
                pid = self.data.get("provider_id", "openrouter_free")
                new_key_field = "key_id_" + pid
                if not self.data.get(new_key_field):
                    self.data[new_key_field] = legacy_single
                self.data.pop("api_key", None)
                changed = True

            if self.data.get("schema_version") != 2:
                self.data["schema_version"] = 2
                changed = True

            if changed and self.data and os.path.exists(self.path):
                self._save()

    def _get(self, key, default):
        with self._lock:
            return self.data.get(key, default)

    def _set(self, key, value):
        with self._lock:
            self.data[key] = value
            self._save()

    # provider
    def provider_id(self):
        return str(self._get("provider_id", "openrouter_free") or "openrouter_free")

    def set_provider_id(self, pid):
        valid = pid if pid in catalog.PROVIDER_IDS else "custom"
        with self._lock:
            self.data["provider_id"] = valid
            self.data["provider"] = catalog.index_of_id(valid)
            self._save()

    def provider_index(self):
        return catalog.index_of_id(self.provider_id())

    def set_provider_index(self, i):
        self.set_provider_id(catalog.preset(i).id)

    # api keys (per stable provider ID, with numeric index compatibility)
    def api_key(self):
        return self.api_key_for_id(self.provider_id())

    def set_api_key(self, v):
        self.set_api_key_for_id(self.provider_id(), v)

    def api_key_for_id(self, pid):
        return str(self._get("key_id_" + str(pid), "") or "")

    def set_api_key_for_id(self, pid, v):
        self._set("key_id_" + str(pid), (v or "").strip())

    def api_key_for(self, provider):
        pid = provider if isinstance(provider, str) else catalog.preset(provider).id
        return self.api_key_for_id(pid)

    def set_api_key_for(self, provider, v):
        pid = provider if isinstance(provider, str) else catalog.preset(provider).id
        self.set_api_key_for_id(pid, v)

    def migrate_legacy_key(self, provider):
        with self._lock:
            legacy = self.data.get("api_key", "")
            pid = provider if isinstance(provider, str) else catalog.preset(provider).id
            if legacy and not self.api_key_for_id(pid):
                self.data["key_id_" + pid] = legacy
                self.data.pop("api_key", None)
                self._save()

    # last error
    def last_error(self):
        return str(self._get("last_error", "") or "")

    def set_last_error(self, e):
        self._set("last_error", e)

    def clear_last_error(self):
        with self._lock:
            self.data.pop("last_error", None)
            self._save()

    # base url / model / vision
    def base_url(self):
        default = catalog.by_id(self.provider_id()).base_url
        return str(self._get("base_url", default) or "")

    def set_base_url(self, v):
        self._set("base_url", (v or "").strip())

    def model(self):
        default = catalog.by_id(self.provider_id()).default_chat or "openrouter/free"
        return str(self._get("model", default) or "")

    def set_model(self, v):
        self._set("model", (v or "").strip())

    def vision_provider_id(self):
        return str(self._get("vision_provider_id", "same") or "same")

    def set_vision_provider_id(self, pid):
        self._set("vision_provider_id", pid or "same")

    def effective_vision_provider_id(self):
        vpid = self.vision_provider_id()
        if not vpid or vpid == "same":
            return self.provider_id()
        return vpid

    def vision_model(self):
        default = catalog.by_id(self.effective_vision_provider_id()).default_vision
        return str(self._get("vision_model", default) or "")

    def set_vision_model(self, v):
        self._set("vision_model", (v or "").strip())

    def vision_base_url(self):
        return str(self._get("vision_base_url", "") or "")

    def set_vision_base_url(self, v):
        self._set("vision_base_url", (v or "").strip())

    def effective_vision_base_url(self):
        explicit = self.vision_base_url()
        if explicit:
            return explicit
        vpid = self.vision_provider_id()
        if vpid and vpid != "same":
            preset_url = catalog.by_id(vpid).base_url
            if preset_url:
                return preset_url
        return self.base_url()

    def vision_api_key(self):
        return str(self._get("vision_api_key", "") or "")

    def set_vision_api_key(self, v):
        self._set("vision_api_key", (v or "").strip())

    def effective_vision_api_key(self):
        explicit = self.vision_api_key()
        if explicit:
            return explicit
        vpid = self.vision_provider_id()
        if vpid and vpid != "same":
            return self.api_key_for_id(vpid)
        vbase = self.vision_base_url()
        if vbase:
            vhost = urlparse(vbase if "://" in vbase else "http://" + vbase).netloc.lower()
            chost = urlparse(self.base_url() if "://" in self.base_url() else "http://" + self.base_url()).netloc.lower()
            if vhost and vhost != chost:
                return ""
        return self.api_key()

    # dragon behavior / voice / clipboard / bridge
    def dragon_name(self):
        raw = str(self._get("name", "Ember") or "").strip()
        return raw if raw else "Ember"

    def set_dragon_name(self, v):
        cleaned = (v or "").strip()
        self._set("name", cleaned if cleaned else "Ember")

    def max_tokens(self):
        try:
            return int(self._get("max_tokens", 400))
        except (TypeError, ValueError):
            return 400

    def roaming(self):
        return bool(self._get("roaming", False))

    def set_roaming(self, v):
        self._set("roaming", bool(v))

    def tts_enabled(self):
        return bool(self._get("tts_enabled", True))

    def set_tts_enabled(self, v):
        self._set("tts_enabled", bool(v))

    def clipboard_enabled(self):
        return bool(self._get("clipboard_enabled", False))

    def set_clipboard_enabled(self, v):
        self._set("clipboard_enabled", bool(v))

    def bridge_enabled(self):
        return bool(self._get("bridge_enabled", False))

    def set_bridge_enabled(self, v):
        self._set("bridge_enabled", bool(v))

    def bridge_lan(self):
        return bool(self._get("bridge_lan", False))

    def set_bridge_lan(self, v):
        self._set("bridge_lan", bool(v))

    def bridge_port(self):
        try:
            p = int(self._get("bridge_port", 8765))
            return p if 1024 <= p <= 65535 else 8765
        except (TypeError, ValueError):
            return 8765

    def set_bridge_port(self, port):
        try:
            p = int(port)
            if 1024 <= p <= 65535:
                self._set("bridge_port", p)
        except (TypeError, ValueError):
            pass

    def bridge_token(self):
        with self._lock:
            tok = str(self.data.get("bridge_token", "") or "").strip()
            if not tok:
                tok = secrets.token_urlsafe(24)
                self.data["bridge_token"] = tok
                self._save()
            return tok

    def regenerate_bridge_token(self):
        tok = secrets.token_urlsafe(24)
        self._set("bridge_token", tok)
        return tok

    def mood(self):
        return str(self._get("mood", "happy") or "happy")

    def set_mood(self, v):
        self._set("mood", v)

    # rolling memory
    def remember(self, role, text):
        with self._lock:
            a = list(self.data.get("memory", []))
            a.append({"role": role, "text": text})
            if len(a) > 40:
                a = a[-40:]
            self.data["memory"] = a
            self._save()

    def history(self):
        with self._lock:
            return list(self.data.get("memory", []))

    def recent(self, n):
        a = self.history()
        start = max(0, len(a) - n)
        lines = []
        for item in a[start:]:
            t = str(item.get("text", ""))
            if len(t) > 160:
                t = t[:160] + "..."
            lines.append(str(item.get("role", "")) + ": " + t)
        if not lines:
            return ""
        return "\n".join(lines) + "\n"

    def reset_memory(self):
        with self._lock:
            self.data.pop("memory", None)
            self.data.pop("mood", None)
            self._save()
