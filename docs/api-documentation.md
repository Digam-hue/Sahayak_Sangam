# API Documentation

Base prefix: `/api/v1`. Interactive OpenAPI schema is served at `/docs` and `/api/v1/openapi.json`.

All errors return a uniform JSON envelope:
```json
{
  "error": {
    "code": "ERROR_CODE",
    "message": "Human readable summary",
    "details": null,
    "request_id": "uuid"
  }
}
```

## Endpoint Groups
- **Health**: `GET /health`
- **Auth**: `POST /auth/guardian/otp/request`, `POST /auth/guardian/otp/verify`, `POST /auth/staff/login`, `POST /auth/refresh`, `POST /auth/logout`, `GET /auth/me`
- **Public Portal**: `GET /public/helpdesks`, `GET /public/tags/{token}`, `POST /public/missing/search`, `POST /public/found-tips`
- **QR & Families**: `POST /admin/qr-batches`, `GET /admin/qr-batches`, `POST /staff/qr-packs/{pack_code}/issue`, `POST /tags/claim`, `POST /tags/replace`, `POST /tags/report-lost`, `POST /staff/registrations`, `GET /staff/tags/lookup`, `GET /families/me`, `PATCH /families/me/{family_id}`, `PATCH /families/me/members/{member_id}`, `POST/DELETE /families/me/{family_id}/contacts`, `POST /families/me/{family_id}/guardians`
- **Reports & Disclosures**: `POST/GET /family/missing-reports`, `POST /family/missing-reports/with-claim`, `POST/GET /staff/missing-reports`, `POST/GET/PATCH /staff/found-reports`, `POST/DELETE /staff/missing-reports/{id}/disclosure`, `GET /staff/public-tips`, `POST /staff/public-tips/{id}/triage`
- **Matching & Cases**: `POST /family/missing/preview-matches`, `POST /family/match-claims`, `GET /family/cases`, `POST /staff/registrations/search`, `GET /staff/matches`, `POST /staff/matches/recompute`, `POST /staff/matches/{id}/review`, `GET/POST /staff/reunification-cases`, `GET /staff/cases/{id}`, `POST /staff/cases/{id}/verify`, `POST /staff/cases/{id}/handover`, `POST /staff/cases/{id}/unlink`, `POST /staff/cases/{id}/escalate`, `POST /staff/cases/{id}/assign`, `GET /staff/cases/{id}/assignments`, `POST /staff/cases/{id}/notes`
- **Sync, Realtime, Notifications & Admin**: `POST /sync/push`, `GET /sync/pull`, `GET /sync/conflicts`, `POST /sync/conflicts/{id}/resolve`, `WS /ws/events`, `GET /events/stream`, `GET /notifications`, `POST /notifications/{id}/read`, `POST /notifications/read-all`, `GET /localization/languages`, `GET /admin/analytics/summary`, `GET /admin/analytics/export`, `GET /admin/audit-logs`, `GET/POST/PATCH /admin/helpdesks`, `GET/POST /admin/users`, `POST /admin/users/{id}/deactivate`, `POST /admin/demo/reset` (non-production only)
