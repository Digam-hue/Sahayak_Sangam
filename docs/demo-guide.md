# Demo & Acceptance Walkthrough Guide

## Seeding Synthetic Data (Development Only)
```bash
cd /home/user/Sangam
backend/.venv/bin/python scripts/seed_demo.py
```
This provisions 4 helpdesks (`Ghat 12`, `Main Entrance`, `Medical Camp`, `Police Control Room`), 17 staff accounts, 5 families (20 members), 3 unused sealed 4-tag packs, and open/escalated/reunited cases.

## Development Demo Credentials
- **Staff Password (all demo staff)**: `DemoStaff2026!`
  - Super Admin: `admin@sangam.org`
  - Helpdesk Managers: `mgr1@sangam.org` .. `mgr4@sangam.org`
  - Volunteers: `vol1@sangam.org` .. `vol8@sangam.org`
  
- **Guardian Demo OTP**: `123456` (development/test only when `ALLOW_DEMO_OTP=true`)
  - Demo Guardians: `+919800000001` .. `+919800000005`

## 8 Acceptance Scenarios
1. **4-Tag Family Registration**: Open an unused pack token from `seed_demo.py` output at `/tag/<token>`, verify mobile OTP (`123456`), enter the pack `activation_code`, register Member 1, then use **+ Scan & Add Family Member** in `/family` to attach 3 more members under the same Family ID.
2. **Role-Aware QR Scan**: Scan an assigned tag while logged out (`PUBLIC` neutral screen), as owning guardian (`OWN_FAMILY`), and as staff (`STAFF`); verify unauthorized activation fails.
3. **Missing-First Across 2 Desks**: Parent reports child missing in `/family`; Desk 2 volunteer records `FoundReport` via `/staff/reports` with QR ref; Officer links in `/staff/matches`, verifies identity and completes handover in `/staff/cases`.
4. **Lost-QR Public Matching**: On `/found-someone`, search approved alerts (`Yellow t-shirt`, `Ghat 12`) to see redacted `Alert MR-...` (non-missing children never appear), then submit a found tip.
5. **Found-First Flow**: Create `FoundReport` without QR at `/staff/reports`; parent opens Report Missing in `/family`, clicks **Check Existing Found Reports**, selects candidate and submits missing + pending claim in one transaction; Officer links and verifies.
6. **Wrong Match Rejection & Unregistered Reunion**: Officer rejects/unlinks a mismatch with a reason (both reports return to `SEARCHING`); staff initiates a case directly from an unregistered `FoundReport` and completes handover.
7. **Offline Staff & Conflict**: Open `/staff/sync`, toggle offline mode in DevTools, queue a Found Report, reconnect, click **Sync Now**, and verify idempotent delivery & conflict detection on stale updates.
8. **Multilingual, Notifications, Analytics & Audit**: Switch `EN / తెలుగు / हिन्दी` in header; inspect `/notifications`, `/staff/analytics`, and `/staff/audit`.
