from datetime import date, datetime, timedelta, timezone
import uuid

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.auth import (
    Helpdesk,
    HelpdeskStatus,
    OtpChallenge,
    SessionRecord,
    StaffAssignment,
    User,
    UserRole,
    UserType,
)
from app.models.case import (
    AuditLog,
    CaseAssignment,
    CaseEvent,
    CaseNote,
    CaseStatus,
    ReunificationCase,
    VerificationOutcome,
    VerificationRecord,
)
from app.models.event import Event
from app.models.family import (
    ConsentRecord,
    EmergencyContact,
    Family,
    FamilyGuardian,
    Member,
)
from app.models.matching import CandidateStatus, MatchCandidate, MatchClaim
from app.models.ops import Notification, SyncOperation
from app.models.qr import QrBatch, QrPack, QrTag, TagAssignmentHistory
from app.models.report import (
    CustodyStatus,
    FoundReport,
    IdentityStatus,
    MissingReport,
    PublicDisclosure,
    PublicFoundTip,
    ReportPriority,
    ReportStatus,
)
from app.schemas.qr_family import MemberCreatePayload
from app.security.passwords import hash_password
from app.services.case_service import (
    complete_handover,
    escalate_case,
    review_match_candidate,
    verify_case,
)
from app.schemas.cases import CaseHandoverIn, CaseVerifyIn, MatchReviewIn
from app.services.matching_service import sync_candidates_for_missing_report
from app.services.qr_service import (
    claim_tag_and_register,
    generate_qr_batch,
    get_or_create_guardian_by_phone,
)
from app.services.report_service import (
    approve_public_disclosure,
    create_family_missing_report,
    create_staff_found_report,
)
from app.schemas.reports import (
    FamilyMissingReportCreateIn,
    FoundReportCreateIn,
    PublicDisclosureCreateIn,
)

DEMO_STAFF_PASSWORD = "DemoStaff2026!"


def reset_and_seed_demo_data(db: Session) -> dict:
    settings = get_settings()
    if settings.ENVIRONMENT == "production":
        raise RuntimeError("Demo seed/reset is strictly prohibited in production!")

    # Clear existing demo tables in safe dependency order
    for model in (
        AuditLog,
        Notification,
        SyncOperation,
        CaseAssignment,
        CaseEvent,
        CaseNote,
        VerificationRecord,
        ReunificationCase,
        MatchClaim,
        MatchCandidate,
        PublicFoundTip,
        PublicDisclosure,
        FoundReport,
        MissingReport,
        TagAssignmentHistory,
        QrTag,
        QrPack,
        QrBatch,
        ConsentRecord,
        Member,
        EmergencyContact,
        FamilyGuardian,
        Family,
        StaffAssignment,
        Helpdesk,
        SessionRecord,
        OtpChallenge,
        User,
        Event,
    ):
        db.execute(delete(model))
    db.commit()

    now = datetime.now(timezone.utc)
    event = Event(
        code="SANGAM-2026",
        name="Maha Sangam Pilgrimage 2026",
        start_date=date(2026, 12, 1),
        end_date=date(2026, 12, 31),
        zones=["Ghat 12", "Main Entrance", "Medical Camp", "Police Control Room"],
        config={"demo_seeded": True},
        is_active=True,
    )
    db.add(event)
    db.flush()

    # 4 Helpdesks
    desks_spec = [
        ("GHAT12", "Ghat 12 Helpdesk", "Ghat 12", "North river steps near Pillar 12", "+91-9000001001"),
        ("MAIN", "Main Entrance Helpdesk", "Main Entrance", "Gate 1 Welcome Plaza", "+91-9000001002"),
        ("MED", "Medical Camp Helpdesk", "Medical Camp", "Sector B First-Aid Pavilion", "+91-9000001003"),
        ("PCR", "Police Control Room", "Police Control Room", "Central Command Booth", "+91-9000001004"),
    ]
    desks: list[Helpdesk] = []
    for code, name, zone, loc, contact in desks_spec:
        d = Helpdesk(
            event_id=event.id,
            code=code,
            name=name,
            zone=zone,
            location_desc=loc,
            public_contact=contact,
            operating_status=HelpdeskStatus.OPEN,
            is_public_listed=True,
        )
        db.add(d)
        desks.append(d)
    db.flush()

    pw_hash = hash_password(DEMO_STAFF_PASSWORD)

    def mk_staff(email: str, name: str, role: UserRole, desk: Helpdesk | None = None) -> User:
        u = User(
            user_type=UserType.STAFF,
            email=email,
            password_hash=pw_hash,
            role=role,
            full_name=name,
            is_active=True,
        )
        db.add(u)
        db.flush()
        if desk is not None:
            db.add(
                StaffAssignment(
                    user_id=u.id,
                    helpdesk_id=desk.id,
                    event_id=event.id,
                    assigned_role=role,
                    is_active=True,
                    assigned_at=now,
                )
            )
        return u

    admin = mk_staff("admin@sangam.org", "Event Super Admin", UserRole.SUPER_ADMIN)
    officer1 = mk_staff("officer1@sangam.org", "Inspector Rao", UserRole.OFFICER, desks[3])
    officer2 = mk_staff("officer2@sangam.org", "Inspector Verma", UserRole.OFFICER, desks[0])

    managers = [
        mk_staff(f"mgr{i+1}@sangam.org", f"Manager Desk {i+1}", UserRole.HELPDESK_MANAGER, desks[i])
        for i in range(4)
    ]
    for i, m in enumerate(managers):
        desks[i].manager_user_id = m.id

    volunteers = [
        mk_staff(f"vol{i+1}@sangam.org", f"Volunteer {i+1}", UserRole.VOLUNTEER, desks[i % 4])
        for i in range(8)
    ]
    operators = [
        mk_staff("op1@sangam.org", "Registration Operator 1", UserRole.REG_OPERATOR, desks[1]),
        mk_staff("op2@sangam.org", "Registration Operator 2", UserRole.REG_OPERATOR, desks[0]),
    ]
    db.commit()

    # Generate 8 packs of 4 tags (32 tags: 20 assigned across 5 families, 12 unused!)
    batch = generate_qr_batch(
        db,
        event_id=event.id,
        batch_code="DEMO26",
        pack_count=8,
        pack_size=4,
        base_url="http://localhost:5173",
        created_by=admin,
    )

    families_data = [
        ("+919800000001", "Ramesh Sharma", "hi", [
            ("Ramesh Sharma", 40, "male", "Self", "White kurta"),
            ("Sunita Sharma", 36, "female", "Spouse", "Blue saree"),
            ("Aarav Sharma", 7, "male", "Son", "Yellow t-shirt and blue shorts"),
            ("Dadi Kamala", 69, "female", "Mother", "Green shawl"),
        ]),
        ("+919800000002", "Lakshmi Reddy", "te", [
            ("Lakshmi Reddy", 35, "female", "Self", "Maroon saree"),
            ("Venkat Reddy", 39, "male", "Spouse", "Checked shirt"),
            ("Ananya Reddy", 8, "female", "Daughter", "Pink frock"),
            ("Raju Reddy", 6, "male", "Son", "Red cap and grey shirt"),
        ]),
        ("+919800000003", "Prakash Patel", "en", [
            ("Prakash Patel", 44, "male", "Self", "Beige jacket"),
            ("Meena Patel", 41, "female", "Spouse", "Orange salwar"),
            ("Kiran Patel", 10, "male", "Son", "Orange kurta"),
            ("Neha Patel", 13, "female", "Daughter", "Purple top"),
        ]),
        ("+919800000004", "Srinivas Rao", "te", [
            ("Srinivas Rao", 50, "male", "Self", "Khaki shirt"),
            ("Padma Rao", 46, "female", "Spouse", "Yellow saree"),
            ("Chintu Rao", 5, "male", "Son", "Blue hoodie"),
            ("Tataiah Rao", 74, "male", "Father", "White dhoti and spectacles"),
        ]),
        ("+919800000005", "Anita Verma", "hi", [
            ("Anita Verma", 32, "female", "Self", "Teal kurti"),
            ("Rajesh Verma", 35, "male", "Spouse", "Grey polo"),
            ("Vivaan Verma", 4, "male", "Son", "Green striped shirt"),
            ("Nani Shanti", 67, "female", "Mother", "Cream saree"),
        ]),
    ]

    created_families = []
    for idx, (phone, g_name, lang, mems) in enumerate(families_data):
        g_user = get_or_create_guardian_by_phone(db, phone=phone, full_name=g_name, preferred_lang=lang)
        pack = batch.packs[idx]
        fam_id = None
        fam_members = []
        for slot, (m_name, age, gender, rel, cloth) in enumerate(mems):
            fam, mem, _, _ = claim_tag_and_register(
                db,
                acting_user=g_user,
                guardian_user=g_user,
                token=pack.tags[slot].raw_token,
                printable_ref=None,
                activation_code=pack.activation_code,
                family_id=fam_id,
                preferred_lang=lang,
                consent_accepted=True,
                member_data=MemberCreatePayload(
                    full_name=m_name,
                    approx_age=age,
                    gender=gender,
                    preferred_lang=lang,
                    relationship_to_guardian=rel,
                    event_clothing=cloth,
                ),
            )
            fam_id = fam.id
            fam_members.append((mem, pack.tags[slot]))
        created_families.append((g_user, fam_members))

    # Case 1 (Open Missing + Approved Public Alert): Aarav Sharma (Family 1, member 2)
    g1, f1_mems = created_families[0]
    mr_open = create_family_missing_report(
        db,
        guardian_user=g1,
        payload=FamilyMissingReportCreateIn(
            member_id=f1_mems[2][0].id,
            last_seen_zone="Ghat 12",
            notes="Separated near Ganga Aarti steps",
            priority=ReportPriority.URGENT,
        ),
    )
    approve_public_disclosure(
        db,
        officer_user=officer1,
        missing_report_id=mr_open.id,
        payload=PublicDisclosureCreateIn(display_name_approved=False),
    )

    # Case 2 (Found First Open Found Report): Unmatched boy in Red cap at Main Entrance
    create_staff_found_report(
        db,
        staff_user=volunteers[1],
        payload=FoundReportCreateIn(
            event_id=event.id,
            receiving_helpdesk_id=desks[1].id,
            approx_age=6,
            gender="male",
            spoken_lang="te",
            found_zone="Main Entrance",
            clothing_desc="Red cap and grey shirt",
            custody_status=CustodyStatus.AT_HELPDESK,
            notes="Brought by pilgrim; safe at Main Entrance desk",
        ),
    )

    # Case 3 (Linked & Escalated Verification Pending): Tataiah Rao (Family 4, member 3)
    g4, f4_mems = created_families[3]
    mr_esc = create_family_missing_report(
        db,
        guardian_user=g4,
        payload=FamilyMissingReportCreateIn(
            member_id=f4_mems[3][0].id,
            last_seen_zone="Medical Camp",
        ),
    )
    fr_esc = create_staff_found_report(
        db,
        staff_user=volunteers[2],
        payload=FoundReportCreateIn(
            event_id=event.id,
            receiving_helpdesk_id=desks[2].id,
            qr_token_or_ref=f4_mems[3][1].printable_ref,
            found_zone="Medical Camp",
            custody_status=CustodyStatus.MEDICAL_CARE,
        ),
    )
    cands_esc = sync_candidates_for_missing_report(db, mr_esc)
    cand_esc = next(c for c in cands_esc if c.found_report_id == fr_esc.id)
    _, esc_case = review_match_candidate(
        db,
        officer_user=officer1,
        candidate_id=cand_esc.id,
        payload=MatchReviewIn(decision="ACCEPT", reason="QR + medical camp match"),
    )
    escalate_case(
        db,
        staff_user=volunteers[2],
        case_id=esc_case.id,
        reason="Elderly diabetic patient requiring priority family escort",
    )

    # Case 4 (Reunited & Closed): Vivaan Verma (Family 5, member 2)
    g5, f5_mems = created_families[4]
    mr_done = create_family_missing_report(
        db,
        guardian_user=g5,
        payload=FamilyMissingReportCreateIn(
            member_id=f5_mems[2][0].id,
            last_seen_zone="Ghat 12",
            last_seen_at=now - timedelta(minutes=35),
        ),
    )
    fr_done = create_staff_found_report(
        db,
        staff_user=volunteers[0],
        payload=FoundReportCreateIn(
            event_id=event.id,
            receiving_helpdesk_id=desks[0].id,
            qr_token_or_ref=f5_mems[2][1].printable_ref,
            found_zone="Ghat 12",
            found_at=now - timedelta(minutes=20),
        ),
    )
    cands_done = sync_candidates_for_missing_report(db, mr_done)
    cand_done = next(c for c in cands_done if c.found_report_id == fr_done.id)
    _, done_case = review_match_candidate(
        db,
        officer_user=officer2,
        candidate_id=cand_done.id,
        payload=MatchReviewIn(decision="ACCEPT"),
    )
    verify_case(
        db,
        officer_user=officer2,
        case_id=done_case.id,
        payload=CaseVerifyIn(
            verification_method="GOVT_ID_AND_FAMILY_QUESTIONS",
            evidence_summary="Verified mother Aadhaar ID and child recognition",
            outcome=VerificationOutcome.APPROVED,
        ),
    )
    complete_handover(
        db,
        officer_user=officer2,
        case_id=done_case.id,
        payload=CaseHandoverIn(
            handover_recipient_name="Anita Verma",
            handover_recipient_rel="Mother",
            close_case=True,
        ),
    )

    return {
        "event_id": str(event.id),
        "event_code": event.code,
        "helpdesks": len(desks),
        "staff_count": 1 + 2 + len(managers) + len(volunteers) + len(operators),
        "families": len(created_families),
        "members": 20,
        "unused_packs": [
            {
                "pack_code": p.pack_code,
                "activation_code": p.activation_code,
                "first_tag_ref": p.tags[0].printable_ref,
                "first_tag_token": p.tags[0].raw_token,
            }
            for p in batch.packs[5:]
        ],
    }
