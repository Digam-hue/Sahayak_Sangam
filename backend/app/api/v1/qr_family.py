from datetime import datetime, timezone
import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.session import get_db
from app.models.auth import User, UserRole
from app.models.family import (
    EmergencyContact,
    Family,
    FamilyGuardian,
    GuardianRole,
    Member,
)
from app.models.qr import PackStatus, QrBatch, QrPack, QrTag, TagStatus
from app.schemas.qr_family import (
    AssistedRegistrationIn,
    CoGuardianAddIn,
    EmergencyContactIn,
    EmergencyContactOut,
    FamilyGuardianOut,
    FamilyOut,
    FamilyUpdateIn,
    MemberOut,
    MemberUpdateIn,
    MissedPilgrimDetailsOut,
    PublicTagScanOut,
    QrBatchCreateIn,
    QrBatchGeneratedOut,
    QrBatchSummaryOut,
    QrPackSummaryOut,
    TagClaimIn,
    TagClaimOut,
    TagReplaceIn,
    TagReportLostIn,
    TagReportMissingIn,
    TagScanLocationIn,
    TagScanLocationOut,
)
from app.schemas.reports import MissingReportOut
from app.security.deps import get_current_user, get_current_user_optional, require_roles
from app.security.otp import normalize_phone
from app.security.rate_limit import rate_limit
from app.services.embedding_service import compute_image_embedding
from app.services.matching_service import sync_candidates_for_missing_report
from app.services.qr_service import (
    _verify_guardian_family_access,
    build_family_out,
    build_member_out,
    claim_tag_and_register,
    generate_missing_report_from_qr,
    generate_qr_batch,
    get_missed_pilgrim_details_by_token,
    get_or_create_guardian_by_phone,
    record_missed_tag_scan_location,
    replace_member_tag,
    report_tag_lost,
    resolve_tag_scan_view,
)
from app.services.report_service import serialize_missing_report

router = APIRouter(tags=["QR Inventory & Families"])


@router.post("/admin/qr-batches", response_model=QrBatchGeneratedOut, status_code=201)
def admin_create_qr_batch(
    payload: QrBatchCreateIn,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> QrBatchGeneratedOut:
    return generate_qr_batch(
        db,
        event_id=payload.event_id,
        batch_code=payload.batch_code,
        pack_count=payload.pack_count,
        pack_size=payload.pack_size,
        base_url=payload.base_url,
        created_by=current_user,
    )


@router.get("/admin/qr-batches", response_model=list[QrBatchSummaryOut])
def list_qr_batches(
    _: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.REG_OPERATOR)),
    db: Session = Depends(get_db),
) -> list[QrBatchSummaryOut]:
    batches = db.execute(select(QrBatch).order_by(QrBatch.created_at.desc())).scalars().all()
    return [QrBatchSummaryOut.model_validate(b) for b in batches]


@router.get("/admin/qr-batches/{batch_id}/packs", response_model=list[QrPackSummaryOut])
def list_batch_packs(
    batch_id: uuid.UUID,
    _: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.REG_OPERATOR)),
    db: Session = Depends(get_db),
) -> list[QrPackSummaryOut]:
    packs = db.execute(
        select(QrPack).where(QrPack.batch_id == batch_id).order_by(QrPack.pack_code)
    ).scalars().all()
    return [QrPackSummaryOut.model_validate(p) for p in packs]


@router.get("/staff/qr-inventory/summary")
def staff_qr_inventory_summary(
    _: User = Depends(
        require_roles(
            UserRole.REG_OPERATOR,
            UserRole.VOLUNTEER,
            UserRole.HELPDESK_MANAGER,
            UserRole.OFFICER,
            UserRole.SUPER_ADMIN,
        )
    ),
    db: Session = Depends(get_db),
) -> dict:
    from sqlalchemy import func
    from app.models.event import Event

    active_event = db.execute(select(Event).where(Event.is_active.is_(True)).order_by(Event.created_at.desc())).scalars().first()
    counts_rows = db.execute(select(QrTag.status, func.count(QrTag.id)).group_by(QrTag.status)).all()
    counts = {s.value: 0 for s in TagStatus}
    for st, cnt in counts_rows:
        counts[st.value] = cnt

    latest_batch = db.execute(select(QrBatch).order_by(QrBatch.created_at.desc())).scalars().first()
    tags = db.execute(select(QrTag).order_by(QrTag.updated_at.desc(), QrTag.printable_ref.asc()).limit(40)).scalars().all()
    member_ids = [t.active_member_id for t in tags if t.active_member_id is not None]
    members_by_id = {}
    families_by_id = {}
    if member_ids:
        members = db.execute(select(Member).where(Member.id.in_(member_ids))).scalars().all()
        members_by_id = {m.id: m for m in members}
        fam_ids = [m.family_id for m in members]
        if fam_ids:
            fams = db.execute(select(Family).where(Family.id.in_(fam_ids))).scalars().all()
            families_by_id = {f.id: f for f in fams}

    tag_items = []
    for t in tags:
        m = members_by_id.get(t.active_member_id) if t.active_member_id else None
        fam = families_by_id.get(m.family_id) if m else None
        tag_items.append(
            {
                "id": str(t.id),
                "printable_ref": t.printable_ref,
                "status": t.status.value,
                "member_id": str(t.active_member_id) if t.active_member_id else None,
                "member_name": m.full_name if m else None,
                "family_ref": fam.family_ref if fam else None,
                "updated_at": t.updated_at.isoformat(),
            }
        )

    return {
        "event_id": str(active_event.id) if active_event else None,
        "event_name": active_event.name if active_event else "Sangam Gathering",
        "counts": counts,
        "latest_batch": (
            {
                "id": str(latest_batch.id),
                "batch_code": latest_batch.batch_code,
                "tag_count": latest_batch.tag_count,
                "pack_size": latest_batch.pack_size,
                "created_at": latest_batch.created_at.isoformat(),
            }
            if latest_batch
            else None
        ),
        "tags": tag_items,
    }


@router.post("/staff/qr-packs/{pack_code}/issue", response_model=QrPackSummaryOut)
def issue_qr_pack(
    pack_code: str,
    current_user: User = Depends(
        require_roles(
            UserRole.REG_OPERATOR,
            UserRole.HELPDESK_MANAGER,
            UserRole.OFFICER,
            UserRole.SUPER_ADMIN,
        )
    ),
    db: Session = Depends(get_db),
) -> QrPackSummaryOut:
    pack = db.execute(
        select(QrPack).where(QrPack.pack_code == pack_code.strip().upper()).with_for_update()
    ).scalar_one_or_none()
    if pack is None:
        raise AppError("PACK_NOT_FOUND", "QR pack not found", status_code=404)
    if pack.pack_status in (PackStatus.REVOKED, PackStatus.EXHAUSTED):
        raise AppError("PACK_UNAVAILABLE", f"Pack cannot be issued in status {pack.pack_status.value}", status_code=409)
    pack.pack_status = PackStatus.ISSUED
    pack.issued_by_operator_id = current_user.id
    db.commit()
    db.refresh(pack)
    return QrPackSummaryOut.model_validate(pack)


@router.post("/tags/claim", response_model=TagClaimOut, status_code=201)
def claim_tag(
    payload: TagClaimIn,
    current_user: User = Depends(require_roles(UserRole.GUARDIAN, UserRole.REG_OPERATOR, UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> TagClaimOut:
    family, member, tag, pack = claim_tag_and_register(
        db,
        acting_user=current_user,
        guardian_user=current_user,
        token=payload.token,
        printable_ref=payload.printable_ref,
        activation_code=payload.activation_code,
        family_id=payload.family_id,
        preferred_lang=payload.preferred_lang,
        consent_accepted=payload.consent_accepted,
        member_data=payload.member,
        emergency_contact_data=payload.emergency_contact.model_dump() if payload.emergency_contact else None,
    )
    return TagClaimOut(
        family=build_family_out(db, family),
        member=build_member_out(db, member),
        tag_ref=tag.printable_ref,
        pack_code=pack.pack_code,
    )


@router.post("/staff/registrations", response_model=TagClaimOut, status_code=201)
def staff_assisted_registration(
    payload: AssistedRegistrationIn,
    current_user: User = Depends(
        require_roles(
            UserRole.VOLUNTEER,
            UserRole.REG_OPERATOR,
            UserRole.HELPDESK_MANAGER,
            UserRole.OFFICER,
            UserRole.SUPER_ADMIN,
        )
    ),
    db: Session = Depends(get_db),
) -> TagClaimOut:
    guardian_user = get_or_create_guardian_by_phone(
        db,
        phone=payload.guardian_phone,
        full_name=payload.guardian_name,
        preferred_lang=payload.preferred_lang,
    )
    family, member, tag, pack = claim_tag_and_register(
        db,
        acting_user=current_user,
        guardian_user=guardian_user,
        token=payload.token,
        printable_ref=payload.printable_ref,
        activation_code=None,
        family_id=payload.family_id,
        preferred_lang=payload.preferred_lang,
        consent_accepted=payload.consent_accepted,
        member_data=payload.member,
        emergency_contact_data=payload.emergency_contact.model_dump() if payload.emergency_contact else None,
        assisted_by_staff=current_user,
    )
    return TagClaimOut(
        family=build_family_out(db, family),
        member=build_member_out(db, member),
        tag_ref=tag.printable_ref,
        pack_code=pack.pack_code,
    )


@router.post("/tags/replace", response_model=MemberOut)
def replace_tag(
    payload: TagReplaceIn,
    current_user: User = Depends(require_roles(UserRole.GUARDIAN, UserRole.REG_OPERATOR, UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> MemberOut:
    member, _ = replace_member_tag(
        db,
        acting_user=current_user,
        member_id=payload.member_id,
        new_token=payload.new_token,
        new_printable_ref=payload.new_printable_ref,
        activation_code=payload.activation_code,
        reason=payload.reason,
    )
    return build_member_out(db, member)


@router.post("/tags/report-lost")
def mark_tag_lost(
    payload: TagReportLostIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    tag = report_tag_lost(
        db,
        acting_user=current_user,
        tag_id=payload.tag_id,
        member_id=payload.member_id,
        reason=payload.reason,
    )
    return {"id": str(tag.id), "printable_ref": tag.printable_ref, "status": tag.status.value}


@router.get(
    "/public/tags/{token}",
    response_model=PublicTagScanOut,
    dependencies=[Depends(rate_limit("public_tag_scan", max_requests=60, window_seconds=60))],
)
def public_scan_tag(
    token: str,
    viewer: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
) -> PublicTagScanOut:
    return resolve_tag_scan_view(db, raw_token=token, viewer=viewer)


@router.get(
    "/public/tags/{token}/missed-details",
    response_model=MissedPilgrimDetailsOut,
    dependencies=[Depends(rate_limit("public_tag_scan", max_requests=60, window_seconds=60))],
)
def public_get_missed_pilgrim_details(
    token: str,
    viewer: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
) -> MissedPilgrimDetailsOut:
    return get_missed_pilgrim_details_by_token(db, raw_token=token, viewer=viewer)


@router.post(
    "/public/tags/{token}/report-location",
    response_model=TagScanLocationOut,
    dependencies=[Depends(rate_limit("public_tag_scan", max_requests=60, window_seconds=60))],
)
def public_report_missed_scan_location(
    token: str,
    payload: TagScanLocationIn,
    viewer: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
) -> TagScanLocationOut:
    return record_missed_tag_scan_location(db, raw_token=token, viewer=viewer, payload=payload)


@router.post(
    "/public/tags/{token}/report-missing",
    response_model=MissingReportOut,
    status_code=201,
    dependencies=[Depends(rate_limit("public_tag_scan", max_requests=30, window_seconds=60))],
)
def public_generate_missing_report_from_qr(
    token: str,
    payload: TagReportMissingIn,
    viewer: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
) -> MissingReportOut:
    report, created = generate_missing_report_from_qr(
        db, raw_token=token, payload=payload, viewer=viewer
    )
    if created:
        sync_candidates_for_missing_report(db, report)
        db.refresh(report)
    return serialize_missing_report(db, report)


@router.get("/staff/tags/lookup", response_model=PublicTagScanOut)
def staff_lookup_tag(
    ref_or_token: str = Query(..., min_length=3, max_length=256),
    current_user: User = Depends(
        require_roles(
            UserRole.REG_OPERATOR,
            UserRole.VOLUNTEER,
            UserRole.HELPDESK_MANAGER,
            UserRole.OFFICER,
            UserRole.SUPER_ADMIN,
        )
    ),
    db: Session = Depends(get_db),
) -> PublicTagScanOut:
    return resolve_tag_scan_view(db, raw_token=ref_or_token, viewer=current_user)


@router.get("/families/me", response_model=list[FamilyOut])
def get_my_families(
    current_user: User = Depends(require_roles(UserRole.GUARDIAN)),
    db: Session = Depends(get_db),
) -> list[FamilyOut]:
    family_ids = db.execute(
        select(FamilyGuardian.family_id).where(
            FamilyGuardian.user_id == current_user.id,
            FamilyGuardian.is_verified.is_(True),
        )
    ).scalars().all()
    if not family_ids:
        return []
    families = db.execute(select(Family).where(Family.id.in_(family_ids))).scalars().all()
    return [build_family_out(db, f) for f in families]


@router.patch("/families/me/{family_id}", response_model=FamilyOut)
def update_my_family(
    family_id: uuid.UUID,
    payload: FamilyUpdateIn,
    current_user: User = Depends(require_roles(UserRole.GUARDIAN)),
    db: Session = Depends(get_db),
) -> FamilyOut:
    family = _verify_guardian_family_access(db, family_id=family_id, user=current_user, require_manage=True)
    if payload.preferred_lang:
        family.preferred_lang = payload.preferred_lang
        family.version += 1
        db.commit()
        db.refresh(family)
    return build_family_out(db, family)


@router.patch("/families/me/members/{member_id}", response_model=MemberOut)
def update_family_member(
    member_id: uuid.UUID,
    payload: MemberUpdateIn,
    current_user: User = Depends(require_roles(UserRole.GUARDIAN, UserRole.REG_OPERATOR, UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> MemberOut:
    member = db.execute(select(Member).where(Member.id == member_id, Member.deleted_at.is_(None))).scalar_one_or_none()
    if member is None:
        raise AppError("MEMBER_NOT_FOUND", "Member not found", status_code=404)
    _verify_guardian_family_access(db, family_id=member.family_id, user=current_user, require_manage=True)

    update_data = payload.model_dump(exclude_unset=True)
    raw_photo = update_data.pop("photo_base64", None)
    for k, v in update_data.items():
        setattr(member, k, v)
    if raw_photo:
        norm_photo, emb = compute_image_embedding(raw_photo)
        member.photo_base64 = norm_photo
        member.photo_embedding = emb
    member.version += 1
    db.commit()
    db.refresh(member)
    return build_member_out(db, member)


@router.post("/families/me/{family_id}/contacts", response_model=EmergencyContactOut, status_code=201)
def add_emergency_contact(
    family_id: uuid.UUID,
    payload: EmergencyContactIn,
    current_user: User = Depends(require_roles(UserRole.GUARDIAN, UserRole.REG_OPERATOR, UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> EmergencyContactOut:
    _verify_guardian_family_access(db, family_id=family_id, user=current_user, require_manage=True)
    contact = EmergencyContact(
        family_id=family_id,
        name=payload.name.strip(),
        phone_e164=normalize_phone(payload.phone),
        relationship_label=payload.relationship_label.strip(),
        priority=payload.priority,
        notes=payload.notes,
        created_at=datetime.now(timezone.utc),
    )
    db.add(contact)
    db.commit()
    db.refresh(contact)
    return EmergencyContactOut.model_validate(contact)


@router.delete("/families/me/{family_id}/contacts/{contact_id}", status_code=204)
def delete_emergency_contact(
    family_id: uuid.UUID,
    contact_id: uuid.UUID,
    current_user: User = Depends(require_roles(UserRole.GUARDIAN)),
    db: Session = Depends(get_db),
) -> None:
    _verify_guardian_family_access(db, family_id=family_id, user=current_user, require_manage=True)
    contact = db.execute(
        select(EmergencyContact).where(
            EmergencyContact.id == contact_id, EmergencyContact.family_id == family_id
        )
    ).scalar_one_or_none()
    if contact is None:
        raise AppError("CONTACT_NOT_FOUND", "Emergency contact not found", status_code=404)
    db.delete(contact)
    db.commit()


@router.post("/families/me/{family_id}/guardians", response_model=FamilyGuardianOut, status_code=201)
def add_co_guardian(
    family_id: uuid.UUID,
    payload: CoGuardianAddIn,
    current_user: User = Depends(require_roles(UserRole.GUARDIAN)),
    db: Session = Depends(get_db),
) -> FamilyGuardianOut:
    _verify_guardian_family_access(db, family_id=family_id, user=current_user, require_manage=True)
    co_user = get_or_create_guardian_by_phone(
        db,
        phone=payload.phone,
        full_name=payload.full_name,
        preferred_lang="en",
    )
    existing = db.execute(
        select(FamilyGuardian).where(
            FamilyGuardian.family_id == family_id,
            FamilyGuardian.user_id == co_user.id,
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise AppError("CO_GUARDIAN_EXISTS", "This user is already linked to the family", status_code=409)

    fg = FamilyGuardian(
        family_id=family_id,
        user_id=co_user.id,
        guardian_role=GuardianRole.CO_GUARDIAN,
        relationship_label=payload.relationship_label.strip(),
        is_verified=True,
        can_manage=payload.can_manage,
        created_at=datetime.now(timezone.utc),
    )
    db.add(fg)
    db.commit()
    db.refresh(fg)
    return FamilyGuardianOut(
        id=fg.id,
        user_id=co_user.id,
        full_name=co_user.full_name,
        phone_e164=co_user.phone_e164,
        guardian_role=fg.guardian_role,
        relationship_label=fg.relationship_label,
        is_verified=fg.is_verified,
        can_manage=fg.can_manage,
    )
