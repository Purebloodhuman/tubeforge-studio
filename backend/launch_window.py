"""Wait for the local TubeForge Studio server to respond, then open it in a standalone desktop window."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path


def _find_app_browser() -> str | None:
    """Locate Microsoft Edge or Google Chrome on Windows for frameless --app mode."""
    candidates = [
        shutil.which("msedge"),
        shutil.which("chrome"),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        str(Path(os.environ.get("LOCALAPPDATA", "")) / "Google/Chrome/Application/chrome.exe"),
        str(Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/Edge/Application/msedge.exe"),
    ]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return candidate
    return None


def _wait_until_ready(url: str, timeout_seconds: float = 20.0) -> None:
    health_url = url.rstrip("/") + "/api/health"
    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(health_url, timeout=1.5) as resp:
                if resp.status == 200:
                    return
        except Exception:
            time.sleep(0.35)


def open_studio(url: str, browser_tab: bool = False) -> None:
    _wait_until_ready(url)

    if not browser_tab and os.name == "nt":
        browser_exe = _find_app_browser()
        if browser_exe:
            try:
                subprocess.Popen(
                    [
                        browser_exe,
                        f"--app={url}",
                        "--window-size=1360,860",
                    ],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                return
            except OSError:
                pass

    webbrowser.open(url)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(1)
    target_url = sys.argv[1]
    use_browser_tab = "--browser" in sys.argv[2:]
    open_studio(target_url, browser_tab=use_browser_tab)
