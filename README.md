<div align="center">

# 🪷 SANGAM SAHAYAK

### Every Pilgrim Matters. Every Reunion Counts.

**An Intelligent Missing-Person and Child Reunification Platform for Mass Gatherings**

<img src="frontend/src/assets/godavari-pushkaralu-ghats.jpg" width="100%" alt="Godavari Pushkaralu">

<br>

![React](https://img.shields.io/badge/React-18-149ECA?style=for-the-badge&logo=react&logoColor=white)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?style=for-the-badge&logo=typescript&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-2496ED?style=for-the-badge&logo=docker&logoColor=white)

![AI Matching](https://img.shields.io/badge/AI-Intelligent%20Matching-8B5CF6?style=flat-square)
![PWA](https://img.shields.io/badge/PWA-Offline%20Ready-5A0FC8?style=flat-square)
![Languages](https://img.shields.io/badge/Languages-English%20%7C%20Telugu%20%7C%20Hindi-orange?style=flat-square)

[Overview](#-overview) •
[Features](#-key-features) •
[Workflow](#-how-it-works) •
[Architecture](#-system-architecture) •
[Installation](#-quick-start)

</div>

---

## 🎯 Overview

During large religious gatherings such as Godavari Pushkaralu, 
Kumbh Mela and festivals, thousands of pilgrims travel through 
densely crowded environments.

Children, elderly people and first-time visitors can easily 
become separated from their families. Traditional helpdesks 
often operate independently, making identification and 
reunification difficult.

**Sangam Sahayak** is a unified digital reunification platform 
that connects families, public finders, volunteers, helpdesks 
and verification officers.

Our solution combines QR wristbands, intelligent matching, 
photo-assisted identification, location updates, multilingual 
accessibility and offline-ready helpdesk operations to support 
faster and safer reunification.

---

## 💡 Why Sangam Sahayak?

| Traditional System | Sangam Sahayak |
| :--- | :--- |
| Manual paper registration | Digital QR-based registration |
| Independent helpdesks | Unified helpdesk network |
| Manual missing-person search | Intelligent candidate matching |
| Unknown last location | Scan and sighting-based location updates |
| Language barriers | Multilingual interface and matching |
| Network-dependent reporting | Offline-ready staff PWA |
| Informal handover | Verified reunification workflow |
| Scattered information | Centralized reports and analytics |

---

## 📱 User Experience Preview

<div align="center">

### Guardian Experience

<table>
<tr>
<td width="33%" align="center">
<img src="figma%20ui%20design/Sangam%20Sahayak%20%E2%80%94%20Reunification%20Experience%20(1)/04%20%C2%B7%20My%20family.png" width="100%">
<br><b>Family Dashboard</b>
</td>
<td width="33%" align="center">
<img src="figma%20ui%20design/Sangam%20Sahayak%20%E2%80%94%20Reunification%20Experience%20(1)/07%20%C2%B7%20Missing%20report.png" width="100%">
<br><b>Missing Report</b>
</td>
<td width="33%" align="center">
<img src="figma%20ui%20design/Sangam%20Sahayak%20%E2%80%94%20Reunification%20Experience%20(1)/09%20%C2%B7%20Safe%20meeting%20directions.png" width="100%">
<br><b>Walking Directions</b>
</td>
</tr>
</table>

### Helpdesk Experience

<table>
<tr>
<td width="33%" align="center">
<img src="figma%20ui%20design/Sangam%20Sahayak%20%E2%80%94%20Reunification%20Experience%20(1)/17%20%C2%B7%20Helpdesk%20overview.png" width="100%">
<br><b>Helpdesk Dashboard</b>
</td>
<td width="33%" align="center">
<img src="figma%20ui%20design/Sangam%20Sahayak%20%E2%80%94%20Reunification%20Experience%20(1)/21%20%C2%B7%20Officer%20verification.png" width="100%">
<br><b>Officer Verification</b>
</td>
<td width="33%" align="center">
<img src="figma%20ui%20design/Sangam%20Sahayak%20%E2%80%94%20Reunification%20Experience%20(1)/23%20%C2%B7%20Reunion%20confirmed.png" width="100%">
<br><b>Reunion Confirmation</b>
</td>
</tr>
</table>

<sub>Interface design previews from the project's Figma exports.</sub>

</div>

---

## ✨ Key Features

### 🏷️ 01. Smart QR Wristband Registration

- Pre-generated QR wristbands.
- Secure, randomly generated QR tokens.
- Multiple pilgrim registrations under a single family.
- Guardian authentication using OTP.
- Role-based information access when scanning a wristband.
- Wristband replacement and inventory management.

### 🔍 02. Bidirectional Missing & Found Matching

The system supports both reporting scenarios:

- **Missing-first:** A guardian reports a missing pilgrim, 
  and helpdesk staff search for matching found reports.
- **Found-first:** Staff register a found pilgrim before 
  their guardian submits a missing report.

Both workflows are connected through a shared matching engine.

### 🤖 03. AI-Powered Identification

When a pilgrim loses their QR wristband, the system provides 
alternative identification methods:

- Photo-assisted visual similarity search.
- Physical appearance and clothing-based search.
- Multilingual name matching.
- Age, location and time-based comparison.
- Optional Gemini-assisted visual and descriptive matching.
- Ranked candidate results with supporting evidence.

### 📍 04. Last Known Location & Navigation

- QR scan-based location updates for active missing reports.
- Matched sighting-based location updates.
- Last reported location visible to guardians.
- Interactive OpenStreetMap integration.
- Walking directions to reported locations and helpdesks.
- Location-aware assistance for public finders.

Location information represents the latest reported sighting, 
rather than continuous GPS tracking.

### 📡 05. Offline-Ready Helpdesk Operations

The staff Progressive Web App enables supported operations 
during poor or unavailable network connectivity.

- Service worker-powered application shell.
- Local storage using IndexedDB and Dexie.
- Offline report and case-note queue.
- Automatic synchronization after reconnection.
- Duplicate operation prevention.
- Conflict detection and resolution.

### 🔔 06. Real-Time Coordination

- Authenticated WebSocket connections.
- Server-Sent Events.
- Shared missing and found records.
- In-app notifications.
- Coordinated updates across connected helpdesks.

### 🌐 07. Multilingual Accessibility

Designed for pilgrims from different regions.

| Language | Support |
| :--- | :---: |
| English | ✅ |
| Telugu — తెలుగు | ✅ |
| Hindi — हिन्दी | ✅ |

Multilingual support is integrated into the interface and 
description-based matching workflow.

### 🛡️ 08. Safe & Verified Reunification

- Officer-led identity verification.
- Guardian relationship verification.
- Separate identity verification and physical handover records.
- Role-based access control.
- Approved public missing alerts.
- Traceable case history and audit logs.

### 📊 09. Administrative Intelligence

- Missing and found case analytics.
- Helpdesk management.
- QR inventory monitoring.
- Staff and role management.
- Synchronization monitoring.
- Notifications and audit history.

---

## 🔄 How It Works

```mermaid
flowchart TD
    A["Pilgrim arrives at gathering"] --> B["Family registration"]
    B --> C["Assign QR wristbands"]
    C --> D{"Pilgrim separated?"}

    D -->|Guardian reports missing| E["Missing person report"]
    D -->|Public finder discovers person| F["Scan QR or search by description"]

    F --> G["Submit sighting or found report"]

    E --> H["Centralized case records"]
    G --> H

    H --> I["Intelligent matching engine"]
    I --> J["Rank matching candidates"]
    J --> K["Notify and coordinate with guardian"]
    K --> L["Officer verification"]

    L -->|Verified| M["Safe physical handover"]
    L -->|Further review| I

    M --> N["Successful reunion recorded"]

    classDef start fill:#0D766E,color:#fff,stroke:#0D766E
    classDef process fill:#E8F4F2,color:#164E46,stroke:#0D766E
    classDef success fill:#DCFCE7,color:#166534,stroke:#22C55E

    class A,B,C start
    class E,F,G,H,I,J,K,L process
    class M,N success
```

---

## 👥 Role-Based Platform

| User Role | Responsibilities |
| :--- | :--- |
| 👨‍👩‍👧 Guardian | Register family members, activate wristbands, submit missing reports and view location updates |
| 🤝 Public Finder | Scan QR codes, search alerts, submit sightings and locate helpdesks |
| 🦺 Volunteer | Register found reports, assist pilgrims and review potential matches |
| 🏥 Helpdesk Manager | Manage helpdesk cases, staff and operational activities |
| 👮 Verification Officer | Verify identity, guardian relationships and safe reunification |
| ⚙️ Administrator | Manage QR inventory, staff, analytics and system audits |

---

## 🧠 Intelligent Matching Engine

Instead of relying exclusively on QR identification, 
Sangam Sahayak supports multiple matching approaches.

```mermaid
flowchart TD
    A["Found Pilgrim"] --> B{"Identification Method"}

    B --> C["QR Wristband"]
    B --> D["Physical Description"]
    B --> E["Photo Search"]

    C --> F["Database Lookup"]

    D --> G["Multilingual Normalization"]
    G --> H["Weighted Fuzzy Matching"]

    E --> I["Image Preprocessing"]
    I --> J["128-D Visual Embedding"]
    J --> K["Cosine Similarity"]
    K --> L["Optional Gemini Refinement"]

    F --> M["Ranked Candidates"]
    H --> M
    L --> M

    M --> N["Human Verification"]

    classDef input fill:#DBEAFE,color:#1E40AF,stroke:#3B82F6
    classDef engine fill:#EDE9FE,color:#5B21B6,stroke:#8B5CF6
    classDef output fill:#DCFCE7,color:#166534,stroke:#22C55E

    class C,D,E input
    class G,H,I,J,K,L engine
    class M,N output
```

### Explainable Weighted Matching

The description matching engine compares multiple attributes 
instead of depending on a single feature.

| Matching Parameter | Weight |
| :--- | :--- |
| Clothing & Physical Appearance | 35% |
| Name Similarity | 20% |
| Approximate Age | 15% |
| Location / Zone | 15% |
| Time Plausibility | 10% |
| Preferred Language | 5% |

**RapidFuzz** is used for fuzzy text matching, while multilingual 
normalization helps compare names across different languages.

Conflicting or incomplete evidence affects the candidate 
ranking and can trigger manual review.

### 📷 Photo-Assisted Identification Pipeline

```mermaid
flowchart LR
    A["Uploaded Photo"] --> B["Image Normalization"]
    B --> C["Visual Feature Extraction"]
    C --> D["128-D Embedding"]
    D --> E["Cosine Similarity"]
    F[("Stored Embeddings")] --> E
    E --> G["Ranked Results"]
    G --> H["Verification"]
```

The implemented pipeline uses Pillow and NumPy to extract 
128-dimensional visual embeddings from spatial RGB features, 
color histograms and image gradients.

Cosine similarity compares these embeddings with stored 
records. Optional Gemini visual comparison can further 
assist candidate ranking.

Photo similarity is an identification aid, not definitive 
biometric identity verification.

---

## 🏗️ System Architecture

```mermaid
flowchart TB

    subgraph Users["USER LAYER"]
        A["Guardian"]
        B["Public Finder"]
        C["Helpdesk Staff"]
        D["Administrator"]
    end

    A --> E
    B --> E
    C --> E
    D --> E

    E["React + TypeScript Frontend"]

    E <--> F[("IndexedDB / Dexie")]
    E --> G["Nginx Reverse Proxy"]
    G --> H["FastAPI Backend"]

    subgraph Services["APPLICATION SERVICES"]
        I["Authentication & RBAC"]
        J["QR & Family Management"]
        K["Missing / Found Reports"]
        L["Intelligent Matching"]
        M["Case Verification"]
        N["Notifications & Sync"]
        O["Analytics & Audit"]
    end

    H --> I
    H --> J
    H --> K
    H --> L
    H --> M
    H --> N
    H --> O

    I --> P
    J --> P
    K --> P
    L --> P
    M --> P
    N --> P
    O --> P

    P[("PostgreSQL Database")]

    L -. Optional .-> Q["Gemini API"]

    H <--> R["WebSocket / SSE"]
    R --> E

    classDef frontend fill:#DBEAFE,color:#1E40AF,stroke:#2563EB
    classDef backend fill:#CCFBF1,color:#115E59,stroke:#0D9488
    classDef database fill:#EDE9FE,color:#5B21B6,stroke:#8B5CF6

    class E frontend
    class H backend
    class P,F database
```

---

## 📶 Offline Synchronization Architecture

```mermaid
sequenceDiagram

    participant Staff
    participant PWA as Staff PWA
    participant Local as IndexedDB
    participant API as FastAPI
    participant DB as PostgreSQL

    Note over Staff,Local: Network unavailable

    Staff->>PWA: Submit supported report
    PWA->>Local: Save operation in offline queue
    Local-->>Staff: Report queued

    Note over Staff,DB: Network restored

    Local->>API: Synchronize pending operations
    API->>API: Validate operation ID and version
    API->>DB: Apply eligible operations
    DB-->>API: Sync result
    API-->>Local: Acknowledge or return conflict
    API-->>Staff: Update case information
```

Offline reports remain provisional until synchronized and 
verified. New authentication sessions and cross-helpdesk 
updates require connectivity.

---

## 🛠️ Technology Stack

<div align="center">

### Frontend

![React](https://img.shields.io/badge/React-20232A?style=for-the-badge&logo=react&logoColor=61DAFB)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?style=for-the-badge&logo=typescript&logoColor=white)
![TailwindCSS](https://img.shields.io/badge/Tailwind_CSS-06B6D4?style=for-the-badge&logo=tailwindcss&logoColor=white)
![Vite](https://img.shields.io/badge/Vite-646CFF?style=for-the-badge&logo=vite&logoColor=white)

### Backend & Database

![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)
![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-D71F00?style=for-the-badge)

### AI & Intelligent Matching

![NumPy](https://img.shields.io/badge/NumPy-013243?style=for-the-badge&logo=numpy&logoColor=white)
![Google Gemini](https://img.shields.io/badge/Gemini-4285F4?style=for-the-badge&logo=googlegemini&logoColor=white)
![RapidFuzz](https://img.shields.io/badge/RapidFuzz-Fuzzy_Matching-8B5CF6?style=for-the-badge)

### Mapping, Offline & Deployment

![OpenStreetMap](https://img.shields.io/badge/OpenStreetMap-7EBC6F?style=for-the-badge&logo=openstreetmap&logoColor=white)
![Leaflet](https://img.shields.io/badge/Leaflet-199900?style=for-the-badge&logo=leaflet&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-2496ED?style=for-the-badge&logo=docker&logoColor=white)
![Nginx](https://img.shields.io/badge/Nginx-009639?style=for-the-badge&logo=nginx&logoColor=white)

</div>

| Component | Technology |
| :--- | :--- |
| Frontend | React, TypeScript, Tailwind CSS, Vite |
| Backend | FastAPI, Python, Pydantic, Uvicorn |
| Database | PostgreSQL, SQLAlchemy, Alembic |
| Image Processing | Pillow, NumPy |
| Matching Engine | RapidFuzz, Cosine Similarity, optional Gemini API |
| QR Scanning | html5-qrcode, jsQR |
| Maps & Navigation | Leaflet, OpenStreetMap |
| Offline Storage | IndexedDB, Dexie |
| Progressive Web App | Service Workers, Vite PWA |
| Real-Time Updates | WebSockets, SSE |
| Authentication | JWT, OTP, Argon2id |
| Localization | i18next |
| Deployment | Docker Compose, Nginx |
| Testing | Pytest, Vitest |

---

## 🔐 Security & Privacy

Sangam Sahayak incorporates security into its core workflows.

- Role-Based Access Control (RBAC).
- JWT-based authentication.
- OTP-based guardian verification.
- Cryptographically random QR tokens.
- SHA-256 token hashing.
- Argon2id password hashing.
- Controlled public missing-alert disclosure.
- Append-only audit history.
- Helpdesk-scoped staff access.
- Separate identity and handover verification.
- Production guards against development OTP settings.

---

## 🌍 Potential Applications

Sangam Sahayak is designed for use across various 
large-scale public gatherings:

- 🪷 Godavari Pushkaralu
- 🕉️ Kumbh Mela
- 🛕 Religious pilgrimages
- 🎉 Cultural festivals
- 🏟️ Large public events
- 🎪 Exhibitions and fairs
- 🚉 Crowded transportation hubs

---

## 🚀 Quick Start

### Prerequisites

- Git
- Docker
- Docker Compose

### Clone the Repository

```bash
git clone https://github.com/Digam-hue/Sahayak_Sangam.git

cd Sahayak_Sangam
```

### Run the Application

```bash
docker compose up -d --build
```

### Access the Services

| Service | URL |
| :--- | :--- |
| Frontend | http://localhost:8080 |
| Backend | http://localhost:8000 |
| API Documentation | http://localhost:8000/docs |
| PostgreSQL | localhost:5435 |

Database migrations are applied automatically when the 
backend container starts.

Follow the [deployment guide](docs/deployment.md) for 
production environment variables, strong secrets, real OTP 
configuration and HTTPS.

<details>
<summary><b>⚙️ Manual Development Setup</b></summary>

### Start PostgreSQL

```bash
docker compose up -d postgres
```

### Backend

```bash
cd backend

python -m venv .venv
```

Activate the virtual environment.

Windows PowerShell:

```powershell
.venv\Scripts\Activate.ps1
```

Linux / macOS:

```bash
source .venv/bin/activate
```

Install dependencies and start the server:

```bash
pip install -r requirements.txt

alembic upgrade head

uvicorn app.main:app --reload --port 8000
```

### Frontend

Open another terminal:

```bash
cd frontend

npm install

npm run dev
```

Frontend: http://localhost:5173

For optional Gemini matching, configure `GEMINI_API_KEY` 
and `GEMINI_MODEL` using `.env.example`.

When using Docker, pass these settings into the backend 
container environment.

</details>

<details>
<summary><b>🧪 Demo Data and Testing</b></summary>

From the repository root, with the backend virtual 
environment activated:

```bash
python scripts/seed_demo.py
```

This resets and seeds synthetic demonstration data. 
Use only with a disposable development database.

See the [Demo Guide](docs/demo-guide.md) for accounts 
and demonstration workflows.

### Backend Tests

```bash
cd backend

pytest -v
```

### Frontend Tests

```bash
cd frontend

npm test

npm run build
```

</details>

---

## 📁 Project Structure

```text
Sahayak_Sangam/
│
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── core/
│   │   ├── db/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── services/
│   │   ├── matching/
│   │   ├── security/
│   │   ├── realtime/
│   │   ├── notifications/
│   │   ├── audit/
│   │   └── sync/
│   ├── migrations/
│   ├── tests/
│   ├── requirements.txt
│   └── Dockerfile
│
├── frontend/
│   ├── src/
│   │   ├── api/
│   │   ├── assets/
│   │   ├── components/
│   │   ├── pages/
│   │   ├── offline/
│   │   ├── i18n/
│   │   └── utils/
│   ├── package.json
│   └── Dockerfile
│
├── docs/
├── figma ui design/
├── scripts/
├── .env.example
├── docker-compose.yml
└── README.md
```

---

## 📚 Documentation

| Document | Description |
| :--- | :--- |
| [System Architecture](docs/architecture.md) | Technical architecture |
| [Database Design](docs/database-design.md) | Database structure |
| [API Documentation](docs/api-documentation.md) | Backend API reference |
| [Security & Privacy](docs/security.md) | Security mechanisms |
| [Matching Engine](docs/matching-engine.md) | Intelligent matching logic |
| [Offline Synchronization](docs/offline-sync.md) | Offline PWA and sync |
| [Demo Guide](docs/demo-guide.md) | Demonstration workflows |
| [Deployment Guide](docs/deployment.md) | Application deployment |

---

## 💚 Expected Social Impact

<table>
<tr>
<td align="center" width="25%">

### ⏱️

Faster Reunification

</td>
<td align="center" width="25%">

### 🛡️

Safer Handover

</td>
<td align="center" width="25%">

### 🤝

Connected Helpdesks

</td>
<td align="center" width="25%">

### 🌐

Inclusive Accessibility

</td>
</tr>
</table>

Sangam Sahayak aims to transform fragmented missing-person 
reporting into a coordinated, technology-assisted 
reunification network, helping families reconnect while 
supporting the volunteers and officers who assist them.

---

## 👨‍💻 Contributors

<div align="center">

<a href="https://github.com/Digam-hue/Sahayak_Sangam/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=Digam-hue/Sahayak_Sangam" />
</a>

**Built with technology, teamwork and a human purpose.**

</div>

---

<div align="center">

# 🪷 Sangam Sahayak

### Connecting People. Reuniting Families. Building Safer Gatherings.

Made for a world where no pilgrim is left behind.

[![GitHub](https://img.shields.io/badge/View_Repository-181717?style=for-the-badge&logo=github)](https://github.com/Digam-hue/Sahayak_Sangam)

**⭐ Star this repository if you appreciate our initiative!**

</div>
