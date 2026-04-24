# Command-AI

Command-AI is a multimodal orchestration system that can route requests to text, audio, video, and vision agents, store results in Redis, and stream progress/events over Server-Sent Events (SSE).

## Components
- FastAPI API: `api.py`
- Orchestrator/CLI: `main.py`
- Agents: `agents/`
- Service workers: `services/`
- Frontend (React + Vite): `frontend/`
- Infrastructure: `docker-compose*.yml`, `k8s/`

## Quick Start (Local)
1. Install backend dependencies:
   - `pip install -r requirements.txt`
2. Start Redis (Docker recommended):
   - `docker compose up -d redis`
3. Copy env defaults:
   - `cp .env.example .env` (or manually set env vars)
4. Run API:
   - `uvicorn api:app --host 0.0.0.0 --port 8080 --reload`
5. Run frontend:
   - `cd frontend && npm install && npm run dev`

## API Endpoints
- `GET /health`
- `GET /health/agents`
- `GET /stats`
- `POST /upload`
- `POST /generate`
- `GET /stream/{request_id}`
- `GET /request/{request_id}`
- `GET /requests`
- `GET /blob/{response_id}`
- `DELETE /request/{request_id}`

## Safety/Operations Config
See `.env.example`:
- `CORS_ALLOW_ORIGINS`
- `MAX_UPLOAD_MB`
- `RATE_LIMIT_WINDOW_SECONDS`
- `RATE_LIMIT_MAX_REQUESTS`
- `REQUEST_TIMEOUT_SECONDS`
- `API_REQUEST_TIMEOUT_SECONDS`

## Notes
- Uploads are restricted to image/audio/video extensions and max size.
- Attached files passed to `/generate` must be under the `uploads/` directory.
- Requests are processed asynchronously; use SSE (`/stream/{request_id}`) for live status/events.
