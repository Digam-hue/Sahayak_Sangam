# SANGAM SAHAYAK

Intelligent missing-person and child reunification network for mass gatherings, pilgrimages, and festivals.

## Key Capabilities
- **Pre-generated Opaque QR Wristbands**: Cryptographically random URL tokens (SHA-256 hashed at rest), sealed pack activation codes, atomic 4+ member family registration, and role-aware scan routing (`UNASSIGNED`, `PUBLIC`, `OWN_FAMILY`, `STAFF`, `UNAVAILABLE`).
- **Privacy-First Public Portal**: Neutral public QR guidance, approved-only public missing alerts (zero existence leakage for non-missing/undisclosed registrations), unverified public found tips, and helpdesk directory.
- **Bidirectional Reporting & Explainable Matching**: Supports both Missing-First and Found-First workflows, unregistered visitors, multilingual (`en`/`te`/`hi`) transliteration + RapidFuzz weighted scoring, conflict flags, and one-transaction parent claims.
- **Verified Safe Reunification**: Officer identity/relationship verification separate from physical handover, unlinking/rejection preserving full history, and append-only scrubbed audit logs.
- **Multi-Helpdesk Real-Time & Offline PWA**: Authenticated WebSocket + SSE updates, Dexie IndexedDB outbox with exact-once idempotency, version conflict resolution, `en`/`te`/`hi` localization, durable notifications, and live PostgreSQL analytics.

## Local Development Setup
1. **Start PostgreSQL**:
   ```bash
   docker compose up -d postgres
   ```
2. **Backend Migrations, Seed & API**:
   ```bash
   cd backend
   .venv/bin/alembic upgrade head
   ../backend/.venv/bin/python ../scripts/seed_demo.py
   .venv/bin/uvicorn app.main:app --reload --port 8000
   ```
3. **Frontend Dev Server**:
   ```bash
   cd frontend
   npm run dev
   ```
   Open `http://localhost:5173`. API docs at `http://localhost:8000/docs`.

## Running Tests
- **Backend (`pytest`)**:
  ```bash
  cd backend && .venv/bin/pytest -v
  ```
- **Frontend (`vitest` & production build)**:
  ```bash
  cd frontend && npm test && npm run build
  ```

## Documentation
- [Architecture](docs/architecture.md)
- [Database Design](docs/database-design.md)
- [API Documentation](docs/api-documentation.md)
- [Security & Privacy](docs/security.md)
- [Offline Sync](docs/offline-sync.md)
- [Matching Engine](docs/matching-engine.md)
- [Demo Guide & Accounts](docs/demo-guide.md)
- [Deployment](docs/deployment.md)

## Known Limitations
- Hackathon MVP built for future production hardening; not a certified public-safety deployment.
- Demo OTP (`123456`) and mock external notification delivery are strictly development/test conveniences blocked when `ENVIRONMENT=production`.
- First-time public visits, OTP login, and cross-desk sync require network connectivity; offline lookups are provisional only.
