import asyncio
import json
import os
import time
import uuid
from collections import defaultdict, deque
import uvicorn

from fastapi import FastAPI, HTTPException, BackgroundTasks, UploadFile, File, Request, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from typing import Optional

from main import AsyncOrchestrator
from database import db
from event_bus import event_bus
from ollama_manager import is_up as ollama_is_up
from model_selector import OLLAMA_MODEL, GPU_AVAILABLE
from auth import verify_google_token, create_session_jwt, get_current_user

app = FastAPI(title="Command-AI API", version="1.0.0")

APP_ENV = os.getenv("COMMAND_AI_ENV", "development").lower()
CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ALLOW_ORIGINS", "http://localhost:5173").split(",") if o.strip()]
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "25"))
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024
RATE_LIMIT_WINDOW_SECONDS = int(os.getenv("RATE_LIMIT_WINDOW_SECONDS", "60"))
RATE_LIMIT_MAX_REQUESTS = int(os.getenv("RATE_LIMIT_MAX_REQUESTS", "30"))
API_REQUEST_TIMEOUT_SECONDS = int(os.getenv("API_REQUEST_TIMEOUT_SECONDS", "600"))
ALLOWED_UPLOAD_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp",
    ".wav", ".mp3", ".m4a", ".ogg",
    ".mp4", ".mov", ".avi", ".mkv",
    ".pdf", ".txt", ".doc", ".docx",
}

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS if APP_ENV != "development" else CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)

os.makedirs("outputs", exist_ok=True)
os.makedirs("uploads", exist_ok=True)
app.mount("/outputs", StaticFiles(directory="outputs"), name="outputs")

orchestrator = AsyncOrchestrator(mode="local")
_rate_limit_store: defaultdict[str, deque[float]] = defaultdict(deque)
_rate_limit_lock = asyncio.Lock()


@app.on_event("startup")
async def _warmup_ollama():
    """Pre-load the LLM only when a GPU is available (CPU inference is too slow to background-warm)."""
    if not GPU_AVAILABLE:
        print(f"[API] CPU-only mode — skipping Ollama warmup (model: {OLLAMA_MODEL})")
        return
    import requests as _req
    ollama_base = os.getenv("OLLAMA_BASE", "http://localhost:11434")
    url = f"{ollama_base}/api/generate"
    loop = asyncio.get_running_loop()

    def _ping():
        try:
            print(f"[API] Warming up Ollama model {OLLAMA_MODEL}...")
            _req.post(url, json={"model": OLLAMA_MODEL, "prompt": "hi", "stream": False}, timeout=600)
            print("[API] Ollama warm-up complete.")
        except Exception as exc:
            print(f"[API] Ollama warm-up failed (non-fatal): {exc}")

    asyncio.ensure_future(loop.run_in_executor(None, _ping))


# ── Models ────────────────────────────────────────────────────────────────────

class ConversationTurn(BaseModel):
    prompt: str
    response_summary: str


class RequestPayload(BaseModel):
    prompt: str
    output_type: Optional[str] = "auto"
    topic: Optional[str] = None
    mode: Optional[str] = "local"
    conversation_history: Optional[list[ConversationTurn]] = []
    attached_file: Optional[str] = None   # path returned by /upload


class ResponseModel(BaseModel):
    request_id: int
    status: str
    message: str


async def _enforce_rate_limit(request: Request, endpoint_key: str):
    client_ip = request.client.host if request.client else "unknown"
    key = f"{endpoint_key}:{client_ip}"
    now = time.monotonic()

    async with _rate_limit_lock:
        bucket = _rate_limit_store[key]
        while bucket and (now - bucket[0]) > RATE_LIMIT_WINDOW_SECONDS:
            bucket.popleft()
        if len(bucket) >= RATE_LIMIT_MAX_REQUESTS:
            raise HTTPException(
                status_code=429,
                detail="Rate limit exceeded. Please retry in a minute.",
            )
        bucket.append(now)


# ── Health ────────────────────────────────────────────────────────────────────

@app.get("/health")
async def health_check():
    return {"status": "healthy", "service": "command-ai-api"}


@app.get("/health/agents")
async def agent_health():
    """Return up/down status for each backend service."""
    loop = asyncio.get_running_loop()
    ollama_ok = await loop.run_in_executor(None, ollama_is_up)

    try:
        db.redis_client.ping()
        redis_ok = True
    except Exception:
        redis_ok = False

    return {
        "ollama": "up" if ollama_ok else "down",
        "redis":  "up" if redis_ok  else "down",
    }


# ── Auth ──────────────────────────────────────────────────────────────────────

class GoogleAuthRequest(BaseModel):
    credential: str  # Google ID token from @react-oauth/google

@app.post("/auth/google")
async def auth_google(body: GoogleAuthRequest):
    """Exchange a Google ID token for a session JWT."""
    user_info = verify_google_token(body.credential)
    token = create_session_jwt(user_info)
    return {
        "token": token,
        "user": {
            "email":   user_info.get("email", ""),
            "name":    user_info.get("name", ""),
            "picture": user_info.get("picture", ""),
        },
    }

@app.get("/auth/me")
async def auth_me(user: dict = Depends(get_current_user)):
    return user or {"message": "Auth disabled"}


# ── Stats ──────────────────────────────────────────────────────────────────────

@app.get("/stats")
async def get_stats(user: dict = Depends(get_current_user)):
    try:
        return await db.get_stats()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── File upload ───────────────────────────────────────────────────────────────

@app.post("/upload")
async def upload_file(request: Request, file: UploadFile = File(...), user: dict = Depends(get_current_user)):
    """Accept an image/audio/video upload; return the saved path for use in /generate."""
    await _enforce_rate_limit(request, "upload")

    if not file.filename:
        raise HTTPException(status_code=400, detail="Filename is required")

    ext = os.path.splitext(file.filename or "")[1].lower() or ".bin"
    if ext not in ALLOWED_UPLOAD_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(ALLOWED_UPLOAD_EXTENSIONS))}",
        )

    dest = os.path.join("uploads", f"{uuid.uuid4().hex}{ext}")
    loop = asyncio.get_running_loop()
    contents = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(contents) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail=f"File too large. Max upload size is {MAX_UPLOAD_MB} MB.")

    await loop.run_in_executor(None, _write_bytes, dest, contents)
    return {"path": dest, "filename": file.filename, "size": len(contents)}


def _write_bytes(path: str, data: bytes):
    with open(path, "wb") as f:
        f.write(data)


# ── Generate ──────────────────────────────────────────────────────────────────

@app.post("/generate", response_model=ResponseModel)
async def generate_content(payload: RequestPayload, background_tasks: BackgroundTasks, request: Request, user: dict = Depends(get_current_user)):
    await _enforce_rate_limit(request, "generate")

    valid_types = {"auto", "text", "audio", "video", "vision"}
    output_type = (payload.output_type or "auto").lower()
    if output_type not in valid_types:
        raise HTTPException(status_code=400,
            detail=f"Invalid output_type. Must be one of: {', '.join(sorted(valid_types))}")

    topic = payload.topic or output_type
    history = [t.model_dump() for t in (payload.conversation_history or [])]

    # Append attached file reference to prompt so agents can access it
    prompt = payload.prompt
    if payload.attached_file:
        uploads_root = os.path.abspath("uploads")
        attached_abs = os.path.abspath(payload.attached_file)
        if not attached_abs.startswith(f"{uploads_root}{os.sep}"):
            raise HTTPException(status_code=400, detail="Attached file must be inside uploads directory")
        if not os.path.isfile(attached_abs):
            raise HTTPException(status_code=400, detail="Attached file not found")
        prompt = f"{prompt}\n[attached file: {attached_abs}]"

    try:
        request_db_id = await db.create_request(
            task_id=0, request_id=None,
            output_type=output_type, topic=topic,
            prompt=prompt, mode=payload.mode or "local",
        )
        background_tasks.add_task(
            _process_request_with_timeout,
            output_type,
            topic,
            prompt,
            0,
            request_db_id,
            history,
        )
        return ResponseModel(
            request_id=request_db_id,
            status="accepted",
            message=f"Request accepted. ID: {request_db_id}",
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── SSE stream ────────────────────────────────────────────────────────────────

@app.get("/stream/{request_id}")
async def stream_events(request_id: int, user: dict = Depends(get_current_user)):
    """Server-Sent Events endpoint; emits granular pipeline events in real time."""

    async def generator():
        # Send whatever state already exists (handles reconnects / late subscribers)
        snapshot = await db.get_request_details(request_id)
        if snapshot:
            yield _sse({"type": "snapshot", **snapshot})
            if snapshot.get("status") in ("completed", "failed"):
                yield _sse({"type": "done", "status": snapshot["status"],
                            "error": snapshot.get("error_message") or None})
                return

        q = event_bus.subscribe(request_id)
        try:
            while True:
                try:
                    event = await asyncio.wait_for(q.get(), timeout=25)
                    yield _sse(event)
                    if event.get("type") == "done":
                        return
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"   # SSE comment keeps connection alive
        finally:
            event_bus.unsubscribe(request_id, q)

    return StreamingResponse(
        generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def _sse(data: dict) -> str:
    return f"data: {json.dumps(data, default=str)}\n\n"


async def _process_request_with_timeout(
    output_type: str,
    topic: str,
    prompt: str,
    task_id: int,
    request_db_id: int,
    history: list,
):
    try:
        await asyncio.wait_for(
            orchestrator.process_request_async(output_type, topic, prompt, task_id, request_db_id, history),
            timeout=API_REQUEST_TIMEOUT_SECONDS,
        )
    except asyncio.TimeoutError:
        msg = f"Request timed out after {API_REQUEST_TIMEOUT_SECONDS} seconds"
        await db.update_request_status(request_db_id, "failed", msg)
        await event_bus.emit(request_db_id, {"type": "done", "status": "failed", "error": msg})


# ── Request CRUD ──────────────────────────────────────────────────────────────

@app.get("/request/{request_id}")
async def get_request_status(request_id: int, user: dict = Depends(get_current_user)):
    try:
        data = await db.get_request_details(request_id)
        if not data:
            raise HTTPException(status_code=404, detail="Request not found")
        return data
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/requests")
async def list_requests(limit: int = 50, offset: int = 0, user: dict = Depends(get_current_user)):
    try:
        reqs = await db.list_requests(limit=limit, offset=offset)
        return {"requests": reqs, "limit": limit, "offset": offset}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/blob/{response_id}")
async def get_blob(response_id: int, user: dict = Depends(get_current_user)):
    result = await db.get_blob(response_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Blob not found for this response")
    data, mime_type = result
    return Response(content=data, media_type=mime_type)


@app.delete("/request/{request_id}")
async def delete_request(request_id: int, user: dict = Depends(get_current_user)):
    try:
        success = await db.delete_request(request_id)
        if not success:
            raise HTTPException(status_code=404, detail="Request not found")
        return {"message": f"Request {request_id} deleted successfully"}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8080)
