import asyncio
import os
import threading
import requests
import whisper
from transformers import pipeline
from ollama_manager import ensure_running
from model_selector import OLLAMA_MODEL

# threading.Semaphore works across all event loops (including asyncio.run() sub-loops
# created by VideoAgent). Serialises Ollama calls so each HTTP timeout is accurate.
_ollama_lock = threading.Semaphore(1)


class TextAgent:
    # Ollama configuration
    BASE_URL = os.getenv("OLLAMA_BASE", "http://localhost:11434")
    OLLAMA_ROUTES = {
        "text": OLLAMA_MODEL,
        "audio": OLLAMA_MODEL,
        "video": OLLAMA_MODEL,
        "vision": OLLAMA_MODEL,
        "math": OLLAMA_MODEL,
        "science": OLLAMA_MODEL,
        "code": "codellama",
        "programming": "codellama",
        "coding": "codellama",
    }
    OLLAMA_DEFAULT = OLLAMA_MODEL
    
    # HuggingFace models as fallback
    HF_MODELS = {
        "text": "mistralai/Mistral-7B-Instruct-v0.1",
        "code": "codellama/CodeLlama-7b-Instruct-hf",
    }

    def __init__(self):
        self.use_ollama = self._check_ollama()
        if not self.use_ollama:
            try:
                self.hf_pipeline = pipeline("text-generation", 
                                           model=self.HF_MODELS["text"],
                                           device_map="auto")
            except Exception as e:
                print(f"Warning: Could not load HuggingFace pipeline: {e}")
                self.hf_pipeline = None

    def _check_ollama(self) -> bool:
        return ensure_running()

    def route(self, topic: str) -> str:
        return self.OLLAMA_ROUTES.get(topic.lower(), self.OLLAMA_DEFAULT)

    def _ask_ollama(self, prompt: str, model: str) -> str:
        url = f"{self.BASE_URL}/api/generate"
        payload = {"model": model, "prompt": prompt, "stream": False}
        with _ollama_lock:
            response = requests.post(url, json=payload, timeout=300)
        if response.status_code == 200:
            return response.json().get("response", "")
        raise Exception(f"Ollama Error: {response.status_code} - {response.text}")

    def _ask_hf(self, prompt: str) -> str:
        if self.hf_pipeline is None:
            raise RuntimeError("HuggingFace pipeline not initialized")
        results = self.hf_pipeline(prompt, max_length=512, num_return_sequences=1)
        return results[0].get("generated_text", "")

    def _transcribe_sync(self, audio_file_path: str) -> str:
        model = whisper.load_model("base")
        return model.transcribe(audio_file_path)["text"]

    @staticmethod
    def _build_prompt(prompt: str, conversation_history: list | None) -> str:
        """Prepend the last 5 conversation turns so the model has context."""
        if not conversation_history:
            return prompt
        lines = []
        for turn in conversation_history[-5:]:
            lines.append(f"User: {turn.get('prompt', '')}")
            lines.append(f"Assistant: {turn.get('response_summary', '')}")
        lines.append(f"User: {prompt}")
        lines.append("Assistant:")
        return "\n".join(lines)

    async def ask(self, prompt: str, model: str = None,
                  conversation_history: list | None = None) -> str:
        if model is None:
            model = self.OLLAMA_DEFAULT
        full_prompt = self._build_prompt(prompt, conversation_history)
        loop = asyncio.get_running_loop()
        if self.use_ollama:
            return await loop.run_in_executor(None, self._ask_ollama, full_prompt, model)
        else:
            return await loop.run_in_executor(None, self._ask_hf, full_prompt)

    async def transcribe(self, audio_file_path: str) -> str:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, self._transcribe_sync, audio_file_path)

    async def run(self, topic: str, prompt: str,
                  conversation_history: list | None = None) -> str:
        model = self.route(topic)
        return await self.ask(prompt, model=model, conversation_history=conversation_history)
