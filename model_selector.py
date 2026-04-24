"""
Selects the Ollama model at startup.
- If a GPU (CUDA/ROCm) is detected: use full mistral:7b when RAM >= 6 GB, else quantized.
- CPU-only (WSL2, no GPU passthrough): always use mistral:7b-instruct-q4_K_M.
  The quantized model is 2-3x faster on CPU with near-identical output quality.

Override at any time with the OLLAMA_MODEL env var.
"""

import os

HIGH_MEM_MODEL = "mistral:7b"
LOW_MEM_MODEL  = "mistral:7b-instruct-q4_K_M"
THRESHOLD_GB   = 6.0


def _has_gpu() -> bool:
    try:
        import torch
        return torch.cuda.is_available() or (hasattr(torch, "hip") and torch.hip.is_available())
    except Exception:
        return False


def get_available_ram_gb() -> float:
    try:
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) / (1024 ** 2)
    except Exception:
        pass
    try:
        import psutil
        return psutil.virtual_memory().available / (1024 ** 3)
    except Exception:
        pass
    return 4.0


def select_model() -> str:
    gpu = _has_gpu()
    available_gb = get_available_ram_gb()
    if not gpu:
        model = LOW_MEM_MODEL
        print(f"[ModelSelector] No GPU detected, CPU-only → {model} (RAM: {available_gb:.1f} GB)")
    else:
        model = HIGH_MEM_MODEL if available_gb >= THRESHOLD_GB else LOW_MEM_MODEL
        print(f"[ModelSelector] GPU detected, RAM: {available_gb:.1f} GB → {model}")
    return model


# Evaluated once at import time; honour explicit override via env var.
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL") or select_model()

# True when a CUDA/ROCm GPU is available — used to gate LLM routing calls.
GPU_AVAILABLE = _has_gpu()
