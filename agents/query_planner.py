import asyncio
import json
import os
import re
import requests
from typing import TypedDict
from ollama_manager import ensure_running
from model_selector import OLLAMA_MODEL, GPU_AVAILABLE

VALID_TYPES = {"text", "audio", "video", "vision"}

SYSTEM_PROMPT = """\
You are a query routing agent for a multimodal AI system. Analyze the user query and return ONLY a valid JSON object — no markdown, no extra text.

Available output modalities:
- "text"   : written answers, explanations, stories, code, summaries
- "audio"  : text-to-speech narration, spoken word output
- "video"  : video generation, animation, motion content
- "vision" : image generation, image analysis, visual diagrams

Your job:
1. Choose one or more modalities that best satisfy the request.
2. Rewrite the prompt to be specific, detailed, and optimized for the chosen modality.
3. Explain your choice in one sentence.

Return ONLY this JSON structure:
{
  "output_types": ["text"],
  "enhanced_prompt": "...",
  "reasoning": "..."
}"""


class QueryPlan(TypedDict):
    output_types: list[str]
    enhanced_prompt: str
    reasoning: str


class QueryPlanner:
    OLLAMA_URL = f"{os.getenv('OLLAMA_BASE', 'http://localhost:11434')}/api/generate"
    MODEL = OLLAMA_MODEL

    def _call_ollama(self, user_query: str, history: list | None = None) -> str:
        if not ensure_running():
            raise RuntimeError("Ollama is not available and could not be started")
        context = ""
        if history:
            lines = []
            for turn in history[-3:]:
                lines.append(f"User: {turn.get('prompt', '')}")
                lines.append(f"Assistant: {turn.get('response_summary', '')}")
            context = "\nConversation so far:\n" + "\n".join(lines) + "\n"
        prompt = f"{SYSTEM_PROMPT}{context}\nUser query: {user_query}\n\nJSON:"
        resp = requests.post(
            self.OLLAMA_URL,
            json={"model": self.MODEL, "prompt": prompt, "stream": False},
            timeout=300,
        )
        resp.raise_for_status()
        return resp.json().get("response", "")

    def _parse_response(self, raw: str, original: str) -> QueryPlan:
        match = re.search(r'\{.*\}', raw, re.DOTALL)
        if not match:
            raise ValueError("no JSON object found in LLM response")
        data = json.loads(match.group())
        types = [t for t in data.get("output_types", []) if t in VALID_TYPES]
        if not types:
            types = ["text"]
        enhanced = (data.get("enhanced_prompt") or original).strip()
        reasoning = (data.get("reasoning") or "").strip()
        return QueryPlan(output_types=types, enhanced_prompt=enhanced, reasoning=reasoning)

    _ENHANCE_TEMPLATES = {
        "video": (
            "Create an engaging, descriptive video script or narration about the following topic. "
            "Include vivid scene descriptions and compelling narrative flow: {query}"
        ),
        "audio": (
            "Write clear, expressive spoken content to be narrated aloud. "
            "Use natural pacing and engaging language: {query}"
        ),
        "vision": (
            "Describe in rich visual detail what the following would look like as an image or scene. "
            "Include colors, composition, lighting, and mood: {query}"
        ),
        "text": (
            "{query}"
        ),
    }

    def _keyword_fallback(self, query: str, hint_type: str | None = None) -> QueryPlan:
        """Rule-based fallback — routes by keyword and enhances prompt for the target modality."""
        q = query.lower()
        types: list[str] = []
        # Check in specificity order — first unambiguous match wins.
        # "audio" and "vision" keywords are more specific than "video"/"clip".
        if any(w in q for w in ["audio", "sound", "music", "speak", "voice", "speech", "sing", "narrate", "tts", "say", "recite", "pronounce"]):
            types.append("audio")
        elif any(w in q for w in ["image", "picture", "photo", "draw", "illustrat", "visual", "sketch", "diagram", "render", "paint"]):
            types.append("vision")
        elif any(w in q for w in ["video", "animate", "animation", "motion", "movie", "film", "footage", "reel"]):
            types.append("video")
        if not types:
            types = [hint_type] if hint_type and hint_type in VALID_TYPES else ["text"]

        # Always dispatch exactly one agent — the most specific match.
        # Multi-agent fan-out is reserved for GPU-backed LLM routing where
        # the model can explicitly justify running more than one modality.
        primary = types[0]
        template = self._ENHANCE_TEMPLATES.get(primary, "{query}")
        enhanced = template.format(query=query)
        return QueryPlan(
            output_types=[primary],
            enhanced_prompt=enhanced,
            reasoning=f"Keyword routing → {primary}; prompt enhanced for modality",
        )

    def _plan_sync(self, user_query: str, history: list | None = None,
                   forced_type: str | None = None) -> QueryPlan:
        if forced_type and forced_type in VALID_TYPES:
            return QueryPlan(
                output_types=[forced_type],
                enhanced_prompt=user_query,
                reasoning=f"explicit output_type={forced_type}; prompt used as-is",
            )
        if not GPU_AVAILABLE:
            return self._keyword_fallback(user_query, hint_type=forced_type)
        try:
            raw = self._call_ollama(user_query, history)
            plan = self._parse_response(raw, user_query)
            return plan
        except Exception as e:
            print(f"[QueryPlanner] LLM call failed ({e}), using keyword fallback")
            return self._keyword_fallback(user_query, hint_type=forced_type)

    async def plan(self, user_query: str, conversation_history: list | None = None,
                   forced_type: str | None = None) -> QueryPlan:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            None, self._plan_sync, user_query, conversation_history, forced_type
        )
