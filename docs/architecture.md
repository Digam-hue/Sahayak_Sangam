# System Architecture

Sangam Sahayak is implemented as a **modular monolith** backed by PostgreSQL as the single authoritative system of record and IndexedDB (Dexie) as the browser offline store for provisioned staff PWAs.

```mermaid
flowchart TB
    Public["Public Finder Mobile Browser\n(QR Scan, Public Alerts, Tips, Helpdesks)"] --> Proxy["Vite Dev Proxy / Nginx Reverse Proxy"]
    Family["Family Guardian Mobile Browser\n(OTP Auth, Pack Activation, Family Dashboard)"] --> Proxy
    Staff["Staff / Officer / Admin PWA\n(Service Worker + Dexie Outbox)"] --> Proxy

    Proxy --> API["FastAPI Modular Monolith (/api/v1, /ws/events)"]
    API --> Modules["Domain Modules:\nauth · qr_inventory · families · reports · matching\nreunification · helpdesks · sync · notifications · audit · analytics"]
    Modules --> PG[("PostgreSQL 16\nUUID PKs, Partial Unique Indexes, ACID Transactions")]
```

## Module Layout
- **Backend (`backend/app/`)**:
  - `core/` — Pydantic Settings (`config.py`) with startup production guards, structured error envelope (`errors.py`)
  - `db/` — SQLAlchemy 2.x session management (`session.py`), declarative base (`base.py`), demo seeding (`seed.py`)
  - `security/` — Argon2id password hashing (`passwords.py`), JWT access/refresh tokens (`tokens.py`), pluggable OTP (`otp.py`), sliding-window rate limiter (`rate_limit.py`), session/CSRF/RBAC/helpdesk-scope dependencies (`deps.py`)
  - `matching/` — 3-mode explainable deterministic matcher (`engine.py`)
  - `realtime/` — Authenticated WebSocket + SSE pub/sub hub (`hub.py`)
  - `sync/` — Idempotent `/sync/push`, scoped `/sync/pull`, optimistic version conflict detection (`service.py`)
  - `notifications/` — Durable in-app and mock external provider (`service.py`)
  - `audit/` — Append-only scrubbed audit logger (`logger.py`)
  - `services/` & `api/v1/` — Business services and versioned REST/WS endpoints
- **Frontend (`frontend/src/`)**:
  - `api/` — Typed fetch client with CSRF header injection and domain wrappers
  - `offline/` — Dexie IndexedDB store (`db.ts`) and outbox sync client (`syncService.ts`)
  - `i18n/` — `i18next` translations for English (`en`), Telugu (`te`), and Hindi (`hi`)
  - `pages/` & `components/` — Public, Family, Helpdesk Staff, Officer Verification, Analytics, Sync, and Audit routes
