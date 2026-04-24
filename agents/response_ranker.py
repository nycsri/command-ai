import asyncio
import json
import os
import re
import requests
from typing import TypedDict
from ollama_manager import ensure_running
from model_selector import OLLAMA_MODEL, GPU_AVAILABLE

MEDIA_TYPES = {"audio", "audio_path", "video", "video_path", "image", "image_path", "vision_path"}

SYSTEM_PROMPT = """\
You are a response quality evaluator for a multimodal AI system.
Given a user query and a set of AI-generated responses (text, audio, video, or image),
score each response 0-100 based on how well it answers the query.

Scoring guide:
- 90-100: Directly and completely answers the query in the ideal modality
- 70-89:  Good answer, mostly addresses the query
- 50-69:  Adequate, partially answers the query
- 0-49:   Poor, missing or irrelevant

Also consider modality fit: if the user asked for an explanation, text scores higher;
if they asked for audio or video, those modalities score higher.

Return ONLY valid JSON, no markdown:
{
  "rankings": [
    {"response_index": 0, "score": 88, "reasoning": "one short sentence"},
    {"response_index": 1, "score": 74, "reasoning": "one short sentence"}
  ]
}"""


class RankedItem(TypedDict):
    index: int
    score: int
    reasoning: str


class ResponseRanker:
    OLLAMA_URL = f"{os.getenv('OLLAMA_BASE', 'http://localhost:11434')}/api/generate"
    MODEL = OLLAMA_MODEL

    def _content_preview(self, r: dict) -> str:
        rtype = r.get("response_type", "")
        content = r.get("content", "")
        if rtype in MEDIA_TYPES:
            return f"[{rtype} file: {content}]"
        return content[:400]

    def _build_prompt(self, query: str, responses: list[dict]) -> str:
        lines = [SYSTEM_PROMPT, f"\nUser query: {query}\n\nResponses:"]
        for i, r in enumerate(responses):
            lines.append(f"\nResponse {i} (type={r.get('response_type', '?')}): {self._content_preview(r)}")
        lines.append("\nJSON:")
        return "\n".join(lines)

    def _rank_sync(self, query: str, responses: list[dict]) -> list[RankedItem]:
        n = len(responses)
        if n == 0:
            return []
        if n == 1:
            return [RankedItem(index=0, score=100, reasoning="Only response available")]

        if not GPU_AVAILABLE:
            return [
                RankedItem(index=i, score=max(0, 100 - i * 15), reasoning="Default rank order (CPU-only)")
                for i in range(n)
            ]

        if not ensure_running():
            print("[ResponseRanker] Ollama unavailable — using default ordering")
            return [
                RankedItem(index=i, score=max(0, 100 - i * 15), reasoning="Default rank order")
                for i in range(n)
            ]

        prompt = self._build_prompt(query, responses)
        try:
            resp = requests.post(
                self.OLLAMA_URL,
                json={"model": self.MODEL, "prompt": prompt, "stream": False},
                timeout=300,
            )
            resp.raise_for_status()
            raw = resp.json().get("response", "")
            match = re.search(r'\{.*\}', raw, re.DOTALL)
            if not match:
                raise ValueError("no JSON in LLM response")
            data = json.loads(match.group())
            items: list[RankedItem] = []
            for r in data.get("rankings", []):
                idx = int(r.get("response_index", -1))
                if 0 <= idx < n:
                    items.append(RankedItem(
                        index=idx,
                        score=max(0, min(100, int(r.get("score", 50)))),
                        reasoning=str(r.get("reasoning", "")).strip(),
                    ))
            # Fill in any missing indices with default score
            ranked_indices = {it["index"] for it in items}
            for i in range(n):
                if i not in ranked_indices:
                    items.append(RankedItem(index=i, score=50, reasoning="Score not provided by ranker"))
            # Sort by score descending
            items.sort(key=lambda x: x["score"], reverse=True)
            return items
        except Exception as e:
            print(f"[ResponseRanker] Failed ({e}), using default ordering")
            return [
                RankedItem(index=i, score=max(0, 100 - i * 15), reasoning="Default rank order")
                for i in range(n)
            ]

    async def rank(self, query: str, responses: list[dict]) -> list[RankedItem]:
        """Return RankedItem list sorted best-first (score descending)."""
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, self._rank_sync, query, responses)
