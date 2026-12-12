"""One-click public HTTPS tunnel manager (zero-install via built-in OpenSSH -> localhost.run)."""
import os
import re
import shutil
import subprocess
import threading
import time
from typing import Callable, Dict, Optional


LHR_URL_RE = re.compile(r"https://[a-zA-Z0-9-]+\.(?:lhr\.life|localhost\.run)")
CF_URL_RE = re.compile(r"https://[a-zA-Z0-9-]+\.trycloudflare\.com")


def find_cloudflared() -> Optional[str]:
    found = shutil.which("cloudflared")
    if found:
        return found
    candidates = [
        r"C:\Program Files (x86)\cloudflared\cloudflared.exe",
        r"C:\Program Files\cloudflared\cloudflared.exe",
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "WinGet", "Links", "cloudflared.exe"),
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "bin", "cloudflared.exe"),
    ]
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return None


class TunnelManager:
    def __init__(
        self,
        on_update: Optional[Callable[[Dict[str, Optional[str]]], None]] = None,
        on_connected: Optional[Callable[[str], None]] = None,
    ):
        self._lock = threading.RLock()
        self._on_update = on_update
        self._on_connected = on_connected
        self._proc: Optional[subprocess.Popen] = None
        self._status: str = "off"  # "off" | "starting" | "connected" | "error"
        self._url: Optional[str] = None
        self._provider: Optional[str] = None
        self._error: Optional[str] = None
        self._manual_url: Optional[str] = None
        self._auto_managed: bool = False

    def get_status(self) -> Dict[str, Optional[str]]:
        with self._lock:
            effective_url = self._manual_url or self._url
            return {
                "status": "manual" if self._manual_url else self._status,
                "url": effective_url,
                "tunnel_url": self._url,
                "manual_url": self._manual_url,
                "provider": "custom" if self._manual_url else self._provider,
                "error": self._error,
                "auto_managed": self._auto_managed,
            }

    def _emit(self) -> None:
        if self._on_update:
            try:
                self._on_update(self.get_status())
            except Exception:
                pass

    def set_manual_url(self, url: Optional[str]) -> Dict[str, Optional[str]]:
        clean = (url or "").strip().rstrip("/")
        if clean and not clean.startswith(("http://", "https://")):
            clean = "https://" + clean
        with self._lock:
            self._manual_url = clean or None
        self._emit()
        return self.get_status()

    def start(self, local_port: int, provider: str = "auto", auto: bool = False) -> Dict[str, Optional[str]]:
        old_proc = None
        with self._lock:
            # If already connected or starting (e.g. host started it manually), reuse it
            if auto and (self._manual_url or self._status in ("starting", "connected")):
                return self.get_status()

            old_proc = self._proc
            self._proc = None
            self._manual_url = None
            self._url = None
            self._error = None
            self._auto_managed = bool(auto)

            cf_bin = find_cloudflared()
            chosen = provider
            if chosen == "auto":
                if cf_bin:
                    chosen = "cloudflared"
                elif shutil.which("ssh"):
                    chosen = "localhost.run"
                else:
                    self._status = "error"
                    self._error = "Neither 'cloudflared' nor 'ssh' found on this machine."
                    self._emit()
                    return self.get_status()

            if chosen == "cloudflared":
                if not cf_bin:
                    self._status = "error"
                    self._error = "cloudflared is not installed."
                    self._emit()
                    return self.get_status()
                cmd = [cf_bin, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{local_port}"]
                url_re = CF_URL_RE
            else:
                chosen = "localhost.run"
                cmd = [
                    "ssh",
                    "-o",
                    "StrictHostKeyChecking=no",
                    "-o",
                    "UserKnownHostsFile=NUL",
                    "-o",
                    "ServerAliveInterval=30",
                    "-o",
                    "ExitOnForwardFailure=yes",
                    "-T",
                    "-R",
                    f"80:127.0.0.1:{local_port}",
                    "nokey@localhost.run",
                ]
                url_re = LHR_URL_RE

            self._provider = chosen
            self._status = "starting"

            try:
                creationflags = 0
                if hasattr(subprocess, "CREATE_NO_WINDOW"):
                    creationflags = subprocess.CREATE_NO_WINDOW
                proc = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    stdin=subprocess.DEVNULL,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    bufsize=1,
                    creationflags=creationflags,
                )
                self._proc = proc
            except Exception as exc:
                self._status = "error"
                self._error = f"Failed to launch {chosen}: {exc}"
                self._emit()
                return self.get_status()

            t = threading.Thread(target=self._watch_output, args=(proc, url_re), daemon=True)
            t.start()

        if old_proc is not None:
            threading.Thread(target=self._terminate_proc, args=(old_proc,), daemon=True).start()
        self._emit()
        return self.get_status()

    def _watch_output(self, proc: subprocess.Popen, url_re: re.Pattern) -> None:
        assert proc.stdout is not None
        last_lines = []
        try:
            for line in proc.stdout:
                stripped = line.strip()
                if stripped:
                    last_lines.append(stripped)
                    last_lines = last_lines[-8:]
                m = url_re.search(line)
                if m:
                    found_url = m.group(0).rstrip("/")
                    became_connected = False
                    with self._lock:
                        if self._proc is proc:
                            became_connected = self._url is None
                            self._url = found_url
                            self._status = "connected"
                            self._error = None
                    print(f"[Tunnel] Public Voting URL active: {found_url}/vote")
                    if became_connected and self._on_connected:
                        try:
                            self._on_connected(found_url)
                        except Exception:
                            pass
                    self._emit()
        except Exception as exc:
            with self._lock:
                if self._proc is proc:
                    self._error = str(exc)
        finally:
            rc = proc.poll()
            with self._lock:
                if self._proc is proc:
                    self._proc = None
                    if self._status != "off":
                        self._status = "error" if self._url is None else "off"
                        if self._url is None and not self._error:
                            hint = last_lines[-1] if last_lines else f"Exited with code {rc}"
                            self._error = f"Tunnel closed before connecting ({hint})"
                        self._url = None
            self._emit()

    @staticmethod
    def _terminate_proc(proc: Optional[subprocess.Popen]) -> None:
        if proc is None:
            return
        try:
            proc.terminate()
            proc.wait(timeout=2)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass

    def stop(self) -> Dict[str, Optional[str]]:
        with self._lock:
            self._status = "off"
            self._url = None
            self._error = None
            self._auto_managed = False
            old_proc = self._proc
            self._proc = None
        if old_proc is not None:
            threading.Thread(target=self._terminate_proc, args=(old_proc,), daemon=True).start()
        self._emit()
        return self.get_status()

    def stop_if_auto(self) -> Dict[str, Optional[str]]:
        with self._lock:
            if not self._auto_managed:
                return self.get_status()
            self._status = "off"
            self._url = None
            self._error = None
            self._auto_managed = False
            old_proc = self._proc
            self._proc = None
        if old_proc is not None:
            threading.Thread(target=self._terminate_proc, args=(old_proc,), daemon=True).start()
        print("[Tunnel] Vote event finished — closed public 4G/5G tunnel.")
        self._emit()
        return self.get_status()
