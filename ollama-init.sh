#!/bin/bash
set -e

ollama serve &
SERVE_PID=$!

echo "[ollama-init] Waiting for Ollama to be ready..."
until bash -c 'echo > /dev/tcp/localhost/11434' 2>/dev/null; do
  sleep 2
done
echo "[ollama-init] Ollama is up."

# Always use the quantized model — CPU inference requires q4_K_M for acceptable speed.
# Switch to mistral:7b here if GPU passthrough is enabled in the future.
MISTRAL_MODEL="mistral:7b-instruct-q4_K_M"
echo "[ollama-init] Using model: ${MISTRAL_MODEL} (CPU-optimised)"

for MODEL in "$MISTRAL_MODEL" codellama; do
  if ollama list | grep -q "^${MODEL}"; then
    echo "[ollama-init] ${MODEL} already present, skipping pull."
  else
    echo "[ollama-init] Pulling ${MODEL}..."
    ollama pull "${MODEL}"
    echo "[ollama-init] ${MODEL} pull complete."
  fi
done

wait $SERVE_PID
