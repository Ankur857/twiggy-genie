# Twiggy Genie — Deployment Guide

> **Deployment Status:** The live frontend, backend, and MCP endpoint are verified.

## Verified Live URLs

- Frontend: https://twiggy-genie-lemon-zeta.vercel.app
- Backend API: https://twiggy-genie-backend-i7z5.onrender.com
- MCP endpoint: https://twiggy-genie-backend-i7z5.onrender.com/mcp

Verified on 2026-12-27:
- Frontend HTTP `200`
- Backend `GET /health` HTTP `200`
- MCP endpoint without a Bearer token HTTP `401`

## Included Deployment Artifacts
- `backend/Dockerfile` — Python 3.12-slim production image running `alembic upgrade head && python seed.py && uvicorn main:app`
- `frontend/Dockerfile` — Multi-stage Node 22 Alpine production image running `next build` and `next start`
- `docker-compose.yml` — Full local stack (PostgreSQL 16 + FastAPI backend + Next.js frontend) with healthchecks
- `.github/workflows/ci.yml` — GitHub Actions CI running pytest, 40-intent evaluation, and Next.js build

## Local Docker Deployment

```bash
docker compose up --build
```
- Frontend: `http://localhost:3000`
- Backend API: `http://localhost:8000`
- MCP Endpoint: `http://localhost:8000/mcp`

## Production Cloud Deployment Checklist

### 1. Managed PostgreSQL
Provision PostgreSQL 15/16 (Neon, Supabase, Render, Railway, or AWS RDS) with persistent storage and TLS.

### 2. Backend Service (Render / Railway / Fly.io / Cloud Run)
- Build using `backend/Dockerfile` (repo root context) or start command:
  ```bash
  cd backend && alembic upgrade head && python seed.py && uvicorn main:app --host 0.0.0.0 --port $PORT
  ```
- Required environment variables (HTTPS URLs only in prod!):
  - `ENVIRONMENT=production`
  - `DATABASE_URL=postgresql+psycopg://...`
  - `JWT_SECRET_KEY=<>=32 random chars>`
  - `EVAL_AUTH_ENABLED=true`
  - `EVAL_API_KEY=<strong random key>`
  - `EVAL_ALLOW_UNAUTHENTICATED_LOCAL=false`
  - `CORS_ORIGINS=https://your-frontend.example.com`
  - `PUBLIC_API_URL=https://your-backend.example.com`
  - `PUBLIC_FRONTEND_URL=https://your-frontend.example.com`
  - Optional: `GEMINI_API_KEY` / `GROQ_API_KEY` / `OPENAI_API_KEY`
- Verify `GET /health` and `GET /ready` return `200`.

### 3. Frontend Service (Vercel / Render / Netlify)
- Root directory: `frontend`
- Build command: `npm run build`
- Environment variable: `NEXT_PUBLIC_API_URL=https://your-backend.example.com`

### 4. Verify Deployed MCP Endpoint
Point external MCP clients to `https://twiggy-genie-backend-i7z5.onrender.com/mcp`
with `Authorization: Bearer <token>`.
