"""
Ensures the local Ollama server is running.
Call `ensure_running()` (sync) or `ensure_running_async()` (async) before any Ollama request.
A threading.Lock prevents concurrent start attempts; subsequent callers wait for the first to finish.
"""

import subprocess
import sys
import threading
import time
import os

import requests

OLLAMA_BASE = os.getenv("OLLAMA_BASE", "http://localhost:11434")
_lock = threading.Lock()
_proc: subprocess.Popen | None = None


def is_up(timeout: float = 2.0) -> bool:
    try:
        r = requests.get(f"{OLLAMA_BASE}/api/tags", timeout=timeout)
        return r.status_code == 200
    except Exception:
        return False


def ensure_running(timeout: int = 30) -> bool:
    """
    Return True if Ollama is (or becomes) available.
    Starts `ollama serve` in the background if it isn't already running.
    """
    if is_up():
        return True

    with _lock:
        # Re-check after acquiring lock — another thread may have started it.
        if is_up():
            return True
        return _start_and_wait(timeout)


def _start_and_wait(timeout: int) -> bool:
    global _proc
    print("[OllamaManager] Ollama not detected — starting 'ollama serve'...")

    kwargs: dict = {
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
    }
    if sys.platform == "win32":
        # Detach from the current console so the process survives terminal close
        kwargs["creationflags"] = (
            subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS
        )

    try:
        _proc = subprocess.Popen(["ollama", "serve"], **kwargs)
    except FileNotFoundError:
        print("[OllamaManager] 'ollama' executable not found in PATH — cannot auto-start.")
        return False
    except Exception as exc:
        print(f"[OllamaManager] Failed to launch process: {exc}")
        return False

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if is_up():
            print("[OllamaManager] Ollama is ready.")
            return True
        time.sleep(1)

    print(f"[OllamaManager] Ollama did not become ready within {timeout}s.")
    return False


async def ensure_running_async(timeout: int = 30) -> bool:
    """Async wrapper — runs the blocking check/start in a thread-pool executor."""
    import asyncio
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, ensure_running, timeout)
