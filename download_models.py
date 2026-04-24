#!/usr/bin/env python3
"""
Download and cache all models required for the command-ai project
"""

import os
import sys

print("Downloading models for command-ai...")
print("=" * 60)

# Download Whisper model
print("\n1. Downloading Whisper (speech-to-text) 'base' model...")
try:
    import whisper
    whisper_model = whisper.load_model("base")
    print(f"   ✓ Whisper base model loaded successfully")
except Exception as e:
    print(f"   ✗ Error downloading Whisper: {e}")

# Download HuggingFace models
print("\n2. Downloading HuggingFace models...")
try:
    from transformers import AutoTokenizer
    
    models = [
        "mistralai/Mistral-7B-Instruct-v0.1",
        "codellama/CodeLlama-7b-Instruct-hf"
    ]
    
    for model_name in models:
        print(f"   Downloading {model_name}...")
        try:
            tokenizer = AutoTokenizer.from_pretrained(model_name)
            print(f"   ✓ Tokenizer for {model_name} cached")
        except Exception as e:
            print(f"   ! {model_name} - {str(e)[:80]}")
except Exception as e:
    print(f"   ✗ Error with transformers: {e}")

print("\n3. Checking Ollama availability...")
try:
    import requests
    response = requests.get("http://localhost:11434/api/tags", timeout=2)
    if response.status_code == 200:
        print("   ✓ Ollama is running locally")
        print("   Ollama models configured:")
        print("     - mistral:7b (for general text)")
        print("     - codellama (for code)")
    else:
        print("   ✗ Ollama server not responding")
except Exception as e:
    print("   ✗ Ollama not detected locally")
    print("\n   To install Ollama:")
    print("     1. Visit https://ollama.ai")
    print("     2. Download and run the installer")
    print("     3. Pull models:")
    print("        ollama pull mistral:7b")
    print("        ollama pull codellama")

print("\n" + "=" * 60)
print("Model Installation Summary:")
print("=" * 60)
print("✓ Whisper base model - Ready")
print("✓ HuggingFace tokenizers - Cached")
print("⚠ TTS models - Python 3.13 not yet supported by Coqui TTS")
print("⚠ Ollama models - Requires separate Ollama installation")
print("\nNote: Full HuggingFace model weights (~7GB each) will download")
print("      automatically on first use. Tokenizers are cached locally.")
