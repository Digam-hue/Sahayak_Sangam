# Database Design & State Machines

PostgreSQL 16 is authoritative. All primary keys use `UUID`. Human-readable identifiers (`family_ref`, `report_ref`, `case_ref`, `printable_ref`) are separate indexed columns.

## Entity-Relationship Diagram

```mermaid
erDiagram
    events ||--o{ helpdesks : "hosts"
    events ||--o{ qr_batches : "issues"
    events ||--o{ families : "registers"
    events ||--o{ missing_reports : "tracks"
    events ||--o{ found_reports : "tracks"
    events ||--o{ reunification_cases : "tracks"

    users ||--o{ sessions : "holds"
    users ||--o{ staff_assignments : "assigned_to"
    helpdesks ||--o{ staff_assignments : "staffed_by"
    families ||--o{ family_guardians : "managed_by"
    families ||--o{ emergency_contacts : "lists"
    families ||--o{ members : "contains"
    qr_batches ||--o{ qr_packs : "groups"
    qr_packs ||--o{ qr_tags : "contains"
    members ||--o{ tag_assignment_history : "assigned"
    qr_tags ||--o{ tag_assignment_history : "history"

    missing_reports ||--o| public_disclosures : "optionally_disclosed"
    missing_reports ||--o{ match_candidates : "candidate"
    found_reports ||--o{ match_candidates : "candidate"
    reunification_cases ||--o{ verification_records : "verified_by"
    reunification_cases ||--o{ case_notes : "notes"
    reunification_cases ||--o{ case_events : "timeline"
    reunification_cases ||--o{ case_assignments : "assignments"
```

## Key Integrity Constraints
- **One active tag per member**: Partial unique indexes `uq_qr_tag_active_member` on `qr_tags(active_member_id) WHERE active_member_id IS NOT NULL` and `uq_active_member_history` on `tag_assignment_history(member_id) WHERE is_active = true`.
- **No duplicate active missing reports**: Partial unique index `uq_active_missing_report_member` on `missing_reports(member_id) WHERE member_id IS NOT NULL AND status NOT IN ('REUNITED', 'CLOSED')`.
- **Unique candidate pairs**: `uq_match_candidate_pair` on `match_candidates(missing_report_id, found_report_id)`.
- **At most one active case link per report**: Partial unique indexes `uq_active_case_missing_report` and `uq_active_case_found_report` (`WHERE status != 'CANCELLED'`), preserving cancelled/historical records.
- **Sync idempotency**: `sync_operations.operation_id` is `UNIQUE`.

## Lifecycle State Machines
- **QR Tag**: `UNASSIGNED -> ASSIGNED -> REVOKED | LOST`
- **Missing / Found Report**: `OPEN -> SEARCHING -> POTENTIAL_MATCH -> VERIFICATION_PENDING -> CLOSED` (escalation tracked via `is_escalated` boolean)
- **Match Candidate**: `SUGGESTED | CLAIMED -> ACCEPTED | REJECTED`
- **Reunification Case**: `VERIFICATION_PENDING -> APPROVED -> REUNITED | CLOSED` (or `VERIFICATION_PENDING | APPROVED -> CANCELLED` on rejection/unlink, restoring reports to `SEARCHING`)
