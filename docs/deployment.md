# Deployment Guide

## Docker Compose Stack
1. Copy `.env.example` to `.env` and configure production secrets:
   - Set `ENVIRONMENT=production`
   - Set `ALLOW_DEMO_OTP=false` and configure a non-mock `OTP_PROVIDER`
   - Generate strong `JWT_SECRET_KEY` (>= 32 bytes) and `CSRF_SECRET_KEY`
   - Configure `CORS_ORIGINS` to your HTTPS origin
2. Launch all services:
   ```bash
   docker compose up -d --build
   ```
   - `postgres`: PostgreSQL 16 with persistent volume `sangam_pgdata`
   - `backend`: Runs `alembic upgrade head` then `uvicorn app.main:app` on port `8000`
   - `frontend`: Nginx serving the built React PWA on port `80` (mapped to `8080`), proxying `/api/` and `/ws/` to `backend`

## TLS / HTTPS Requirement
Camera-based QR scanning (`getUserMedia`) and PWA Service Workers require HTTPS in browsers (except `localhost` during local development). Terminate TLS in front of Nginx/reverse proxy with valid certificates before field deployment.
