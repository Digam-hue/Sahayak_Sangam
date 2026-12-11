from datetime import datetime, timezone
import json
import secrets
import urllib.request
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.audit.logger import record_audit_log
from app.core.errors import AppError
from app.models.auth import StaffAssignment, User, UserRole, UserType
from app.models.event import Event
from app.models.family import (
    ConsentRecord,
    ConsentType,
    EmergencyContact,
    Family,
    FamilyGuardian,
    GuardianRole,
    Member,
)
from app.models.ops import NotificationPriority
from app.models.qr import (
    PackStatus,
    QrBatch,
    QrPack,
    QrTag,
    TagAssignmentHistory,
    TagStatus,
)
from app.models.report import (
    MissingReport,
    PublicDisclosure,
    PublicFoundTip,
    ReportPriority,
    ReportStatus,
    TipTriageStatus,
)
from app.notifications.service import notify_family_guardians
from app.schemas.qr_family import (
    EmergencyContactOut,
    FamilyGuardianOut,
    FamilyOut,
    GeneratedPackOut,
    GeneratedTagOut,
    MemberCreatePayload,
    MemberOut,
    MissedPilgrimDetailsOut,
    PublicTagScanOut,
    QrBatchGeneratedOut,
    TagReportMissingIn,
    TagScanLocationIn,
    TagScanLocationOut,
)
from app.security.otp import normalize_phone
from app.security.passwords import constant_time_equals, generate_opaque_token, hash_token
from app.services.embedding_service import compute_image_embedding


def generate_qr_batch(
    db: Session,
    *,
    event_id: uuid.UUID,
    batch_code: str,
    pack_count: int,
    pack_size: int,
    base_url: str,
    created_by: User,
) -> QrBatchGeneratedOut:
    event = db.execute(select(Event).where(Event.id == event_id)).scalar_one_or_none()
    if event is None:
        raise AppError("EVENT_NOT_FOUND", "Event not found", status_code=404)

    cleaned_batch = batch_code.strip().upper()
    existing = db.execute(select(QrBatch).where(QrBatch.batch_code == cleaned_batch)).scalar_one_or_none()
    if existing is not None:
        raise AppError("BATCH_EXISTS", "Batch code already exists", status_code=409)

    now = datetime.now(timezone.utc)
    batch = QrBatch(
        event_id=event_id,
        batch_code=cleaned_batch,
        tag_count=pack_count * pack_size,
        pack_size=pack_size,
        created_by_user_id=created_by.id,
        created_at=now,
    )
    db.add(batch)
    db.flush()

    clean_base = base_url.rstrip("/")
    packs_out: list[GeneratedPackOut] = []

    for pack_idx in range(1, pack_count + 1):
        pack_code = f"{cleaned_batch}-P{pack_idx:03d}"
        activation_code = secrets.token_hex(4).upper()
        pack = QrPack(
            batch_id=batch.id,
            event_id=event_id,
            pack_code=pack_code,
            activation_code_hash=hash_token(activation_code),
            pack_status=PackStatus.AVAILABLE,
            max_claims=pack_size,
            created_at=now,
        )
        db.add(pack)
        db.flush()

        tags_out: list[GeneratedTagOut] = []
        for slot_idx in range(1, pack_size + 1):
            raw_token = generate_opaque_token(24)
            printable_ref = (
                f"{cleaned_batch}-{pack_idx:03d}"
                if pack_size == 1
                else f"{pack_code}-{slot_idx}"
            )
            tag = QrTag(
                event_id=event_id,
                batch_id=batch.id,
                pack_id=pack.id,
                token_hash=hash_token(raw_token),
                printable_ref=printable_ref,
                status=TagStatus.UNASSIGNED,
                version=1,
            )
            db.add(tag)
            db.flush()
            tags_out.append(
                GeneratedTagOut(
                    id=tag.id,
                    printable_ref=printable_ref,
                    raw_token=raw_token,
                    qr_url=f"{clean_base}/tag/{raw_token}",
                    status=tag.status,
                )
            )

        packs_out.append(
            GeneratedPackOut(
                id=pack.id,
                pack_code=pack_code,
                activation_code=activation_code,
                max_claims=pack.max_claims,
                pack_status=pack.pack_status,
                tags=tags_out,
            )
        )

    record_audit_log(
        db,
        actor=created_by,
        action="QR_BATCH_GENERATED",
        entity_type="qr_batch",
        entity_id=batch.id,
        metadata={"batch_code": batch.batch_code, "tag_count": batch.tag_count},
    )
    db.commit()
    return QrBatchGeneratedOut(
        id=batch.id,
        event_id=batch.event_id,
        batch_code=batch.batch_code,
        tag_count=batch.tag_count,
        pack_size=batch.pack_size,
        created_at=batch.created_at,
        packs=packs_out,
    )


def _locate_tag_for_update(
    db: Session,
    *,
    token: str | None,
    printable_ref: str | None,
) -> QrTag:
    if not token and not printable_ref:
        raise AppError("TAG_IDENTIFIER_REQUIRED", "Provide either QR token or printable reference", status_code=422)

    stmt = select(QrTag).with_for_update()
    if token:
        stmt = stmt.where(QrTag.token_hash == hash_token(token.strip()))
    else:
        stmt = stmt.where(QrTag.printable_ref == printable_ref.strip().upper())

    tag = db.execute(stmt).scalar_one_or_none()
    if tag is None:
        raise AppError("TAG_NOT_FOUND", "QR tag not found", status_code=404)
    return tag


def _assert_pack_claim_authorized(
    db: Session,
    *,
    pack: QrPack,
    activation_code: str | None,
    acting_user: User,
) -> None:
    if pack.pack_status == PackStatus.REVOKED:
        raise AppError("PACK_REVOKED", "This QR tag has been revoked", status_code=403)
    if pack.pack_status == PackStatus.EXHAUSTED:
        raise AppError("PACK_EXHAUSTED", "This QR tag has already been claimed", status_code=409)
    # Verified guardians and authorized staff can claim unassigned tags directly
    # without entering a separate activation code.
    return


def _refresh_pack_exhaustion(db: Session, pack: QrPack) -> None:
    claimed_count = db.execute(
        select(func.count(QrTag.id)).where(
            QrTag.pack_id == pack.id,
            QrTag.status != TagStatus.UNASSIGNED,
        )
    ).scalar_one()
    if claimed_count >= pack.max_claims:
        pack.pack_status = PackStatus.EXHAUSTED


def _verify_guardian_family_access(
    db: Session,
    *,
    family_id: uuid.UUID,
    user: User,
    require_manage: bool = True,
) -> Family:
    family = db.execute(select(Family).where(Family.id == family_id)).scalar_one_or_none()
    if family is None:
        raise AppError("FAMILY_NOT_FOUND", "Family record not found", status_code=404)

    if user.role in (
        UserRole.REG_OPERATOR,
        UserRole.HELPDESK_MANAGER,
        UserRole.OFFICER,
        UserRole.SUPER_ADMIN,
    ):
        return family

    guardian_link = db.execute(
        select(FamilyGuardian).where(
            FamilyGuardian.family_id == family_id,
            FamilyGuardian.user_id == user.id,
            FamilyGuardian.is_verified.is_(True),
        )
    ).scalar_one_or_none()

    if guardian_link is None or (require_manage and not guardian_link.can_manage):
        raise AppError("FAMILY_ACCESS_DENIED", "You are not authorized to manage this family", status_code=403)
    return family


def build_member_out(db: Session, member: Member) -> MemberOut:
    active_tag = db.execute(
        select(QrTag).where(QrTag.active_member_id == member.id, QrTag.status == TagStatus.ASSIGNED)
    ).scalar_one_or_none()
    return MemberOut(
        id=member.id,
        family_id=member.family_id,
        full_name=member.full_name,
        approx_age=member.approx_age,
        age_band=member.age_band,
        gender=member.gender,
        preferred_lang=member.preferred_lang,
        relationship_to_guardian=member.relationship_to_guardian,
        identifying_desc=member.identifying_desc,
        event_clothing=member.event_clothing,
        has_photo=bool(member.photo_base64 or member.photo_embedding),
        photo_base64=member.photo_base64,
        medical_alert_flag=member.medical_alert_flag,
        version=member.version,
        active_tag_id=active_tag.id if active_tag else None,
        active_tag_ref=active_tag.printable_ref if active_tag else None,
        active_tag_status=active_tag.status if active_tag else None,
    )


def build_family_out(db: Session, family: Family) -> FamilyOut:
    members = db.execute(
        select(Member)
        .where(Member.family_id == family.id, Member.deleted_at.is_(None))
        .order_by(Member.created_at)
    ).scalars().all()
    contacts = db.execute(
        select(EmergencyContact)
        .where(EmergencyContact.family_id == family.id)
        .order_by(EmergencyContact.priority, EmergencyContact.created_at)
    ).scalars().all()
    guardian_rows = db.execute(
        select(FamilyGuardian, User)
        .join(User, FamilyGuardian.user_id == User.id)
        .where(FamilyGuardian.family_id == family.id)
        .order_by(FamilyGuardian.created_at)
    ).all()

    return FamilyOut(
        id=family.id,
        event_id=family.event_id,
        family_ref=family.family_ref,
        primary_phone_e164=family.primary_phone_e164,
        preferred_lang=family.preferred_lang,
        version=family.version,
        members=[build_member_out(db, m) for m in members],
        emergency_contacts=[EmergencyContactOut.model_validate(c) for c in contacts],
        guardians=[
            FamilyGuardianOut(
                id=fg.id,
                user_id=u.id,
                full_name=u.full_name,
                phone_e164=u.phone_e164,
                guardian_role=fg.guardian_role,
                relationship_label=fg.relationship_label,
                is_verified=fg.is_verified,
                can_manage=fg.can_manage,
            )
            for fg, u in guardian_rows
        ],
    )


def claim_tag_and_register(
    db: Session,
    *,
    acting_user: User,
    guardian_user: User,
    token: str | None,
    printable_ref: str | None,
    activation_code: str | None,
    family_id: uuid.UUID | None,
    preferred_lang: str,
    consent_accepted: bool,
    member_data: MemberCreatePayload,
    emergency_contact_data: dict | None = None,
    assisted_by_staff: User | None = None,
) -> tuple[Family, Member, QrTag, QrPack]:
    if not consent_accepted:
        raise AppError("CONSENT_REQUIRED", "Privacy and registration consent must be accepted", status_code=422)

    now = datetime.now(timezone.utc)
    tag = _locate_tag_for_update(db, token=token, printable_ref=printable_ref)
    if tag.status != TagStatus.UNASSIGNED or tag.active_member_id is not None:
        raise AppError("TAG_ALREADY_CLAIMED", "This QR tag is no longer available for claiming", status_code=409)

    pack = db.execute(select(QrPack).where(QrPack.id == tag.pack_id).with_for_update()).scalar_one()
    _assert_pack_claim_authorized(db, pack=pack, activation_code=activation_code, acting_user=acting_user)

    if family_id is not None:
        family = _verify_guardian_family_access(db, family_id=family_id, user=acting_user, require_manage=True)
        if family.event_id != tag.event_id:
            raise AppError("EVENT_MISMATCH", "Tag belongs to a different event", status_code=422)
    else:
        if not guardian_user.phone_e164:
            raise AppError("PHONE_REQUIRED", "Verified mobile number is required to create a family", status_code=422)
        family = Family(
            event_id=tag.event_id,
            family_ref=f"FAM-{secrets.token_hex(3).upper()}",
            primary_phone_e164=guardian_user.phone_e164,
            preferred_lang=preferred_lang,
            created_by_user_id=guardian_user.id,
            assisted_by_staff_id=assisted_by_staff.id if assisted_by_staff else None,
            version=1,
        )
        db.add(family)
        db.flush()

        db.add(
            FamilyGuardian(
                family_id=family.id,
                user_id=guardian_user.id,
                guardian_role=GuardianRole.PRIMARY,
                relationship_label="Primary Guardian",
                is_verified=True,
                can_manage=True,
                created_at=now,
            )
        )

    if emergency_contact_data:
        db.add(
            EmergencyContact(
                family_id=family.id,
                name=emergency_contact_data["name"].strip(),
                phone_e164=normalize_phone(emergency_contact_data["phone"]),
                relationship_label=emergency_contact_data["relationship_label"].strip(),
                priority=emergency_contact_data.get("priority", 1),
                notes=emergency_contact_data.get("notes"),
                created_at=now,
            )
        )

    photo_data_url: str | None = None
    photo_emb: list[float] | None = None
    if getattr(member_data, "photo_base64", None):
        photo_data_url, photo_emb = compute_image_embedding(member_data.photo_base64)

    member = Member(
        family_id=family.id,
        full_name=member_data.full_name.strip(),
        approx_age=member_data.approx_age,
        age_band=member_data.age_band,
        gender=member_data.gender,
        preferred_lang=member_data.preferred_lang,
        relationship_to_guardian=member_data.relationship_to_guardian.strip(),
        identifying_desc=member_data.identifying_desc,
        event_clothing=member_data.event_clothing,
        photo_base64=photo_data_url,
        photo_embedding=photo_emb,
        medical_alert_flag=member_data.medical_alert_flag,
        version=1,
    )
    db.add(member)
    db.flush()

    tag.status = TagStatus.ASSIGNED
    tag.active_member_id = member.id
    tag.version += 1

    db.add(
        TagAssignmentHistory(
            qr_tag_id=tag.id,
            member_id=member.id,
            family_id=family.id,
            assigned_by_user_id=acting_user.id,
            assigned_at=now,
            is_active=True,
        )
    )
    db.add(
        ConsentRecord(
            family_id=family.id,
            member_id=member.id,
            accepted_by_user_id=acting_user.id,
            consent_type=ConsentType.ASSISTED if assisted_by_staff else ConsentType.REGISTRATION,
            consent_version="v1.0",
            channel="STAFF_ASSISTED" if assisted_by_staff else "SELF_SERVICE_WEB",
            accepted_at=now,
        )
    )

    _refresh_pack_exhaustion(db, pack)
    record_audit_log(
        db,
        actor=acting_user,
        action="QR_TAG_CLAIMED",
        entity_type="qr_tag",
        entity_id=tag.id,
        metadata={"printable_ref": tag.printable_ref, "family_ref": family.family_ref},
    )
    db.commit()
    db.refresh(family)
    db.refresh(member)
    db.refresh(tag)
    db.refresh(pack)
    return family, member, tag, pack


def replace_member_tag(
    db: Session,
    *,
    acting_user: User,
    member_id: uuid.UUID,
    new_token: str | None,
    new_printable_ref: str | None,
    activation_code: str | None,
    reason: str,
) -> tuple[Member, QrTag]:
    now = datetime.now(timezone.utc)
    member = db.execute(select(Member).where(Member.id == member_id, Member.deleted_at.is_(None))).scalar_one_or_none()
    if member is None:
        raise AppError("MEMBER_NOT_FOUND", "Family member not found", status_code=404)

    family = _verify_guardian_family_access(db, family_id=member.family_id, user=acting_user, require_manage=True)

    new_tag = _locate_tag_for_update(db, token=new_token, printable_ref=new_printable_ref)
    if new_tag.status != TagStatus.UNASSIGNED or new_tag.active_member_id is not None:
        raise AppError("TAG_ALREADY_CLAIMED", "Replacement QR tag is not available", status_code=409)
    if new_tag.event_id != family.event_id:
        raise AppError("EVENT_MISMATCH", "Replacement tag belongs to a different event", status_code=422)

    new_pack = db.execute(select(QrPack).where(QrPack.id == new_tag.pack_id).with_for_update()).scalar_one()
    _assert_pack_claim_authorized(db, pack=new_pack, activation_code=activation_code, acting_user=acting_user)

    # Revoke any existing active tag for this member
    old_tag = db.execute(
        select(QrTag).where(QrTag.active_member_id == member.id).with_for_update()
    ).scalar_one_or_none()
    if old_tag is not None:
        old_tag.status = TagStatus.REVOKED
        old_tag.active_member_id = None
        old_tag.version += 1

    active_histories = db.execute(
        select(TagAssignmentHistory).where(
            TagAssignmentHistory.member_id == member.id,
            TagAssignmentHistory.is_active.is_(True),
        )
    ).scalars().all()
    for hist in active_histories:
        hist.is_active = False
        hist.revoked_at = now
        hist.revoke_reason = reason.strip()

    db.flush()

    new_tag.status = TagStatus.ASSIGNED
    new_tag.active_member_id = member.id
    new_tag.version += 1

    db.add(
        TagAssignmentHistory(
            qr_tag_id=new_tag.id,
            member_id=member.id,
            family_id=family.id,
            assigned_by_user_id=acting_user.id,
            assigned_at=now,
            is_active=True,
        )
    )
    _refresh_pack_exhaustion(db, new_pack)
    record_audit_log(
        db,
        actor=acting_user,
        action="QR_TAG_REPLACED",
        entity_type="qr_tag",
        entity_id=new_tag.id,
        metadata={"new_ref": new_tag.printable_ref, "reason": reason.strip()},
    )
    db.commit()
    db.refresh(member)
    db.refresh(new_tag)
    return member, new_tag


def report_tag_lost(
    db: Session,
    *,
    acting_user: User,
    tag_id: uuid.UUID | None,
    member_id: uuid.UUID | None,
    reason: str,
) -> QrTag:
    now = datetime.now(timezone.utc)
    if tag_id:
        tag = db.execute(select(QrTag).where(QrTag.id == tag_id).with_for_update()).scalar_one_or_none()
    elif member_id:
        tag = db.execute(select(QrTag).where(QrTag.active_member_id == member_id).with_for_update()).scalar_one_or_none()
    else:
        raise AppError("TAG_OR_MEMBER_REQUIRED", "Provide tag_id or member_id", status_code=422)

    if tag is None:
        raise AppError("TAG_NOT_FOUND", "Active tag not found", status_code=404)

    if tag.active_member_id is not None:
        member = db.execute(select(Member).where(Member.id == tag.active_member_id)).scalar_one_or_none()
        if member is not None:
            if acting_user.role == UserRole.GUARDIAN:
                _verify_guardian_family_access(db, family_id=member.family_id, user=acting_user, require_manage=True)
            elif acting_user.role not in (UserRole.REG_OPERATOR, UserRole.VOLUNTEER, UserRole.HELPDESK_MANAGER, UserRole.OFFICER, UserRole.SUPER_ADMIN):
                raise AppError("FORBIDDEN", "Not authorized to report tag lost", status_code=403)

    tag.status = TagStatus.LOST
    tag.active_member_id = None
    tag.version += 1

    active_histories = db.execute(
        select(TagAssignmentHistory).where(
            TagAssignmentHistory.qr_tag_id == tag.id,
            TagAssignmentHistory.is_active.is_(True),
        )
    ).scalars().all()
    for hist in active_histories:
        hist.is_active = False
        hist.revoked_at = now
        hist.revoke_reason = reason.strip()

    record_audit_log(
        db,
        actor=acting_user,
        action="QR_TAG_REPORTED_LOST",
        entity_type="qr_tag",
        entity_id=tag.id,
        metadata={"printable_ref": tag.printable_ref, "reason": reason.strip()},
    )
    db.commit()
    db.refresh(tag)
    return tag


def get_or_create_guardian_by_phone(
    db: Session,
    *,
    phone: str,
    full_name: str,
    preferred_lang: str,
) -> User:
    phone_e164 = normalize_phone(phone)
    user = db.execute(select(User).where(User.phone_e164 == phone_e164)).scalar_one_or_none()
    if user is None:
        user = User(
            user_type=UserType.GUARDIAN,
            phone_e164=phone_e164,
            role=UserRole.GUARDIAN,
            full_name=full_name.strip(),
            preferred_lang=preferred_lang,
            is_active=True,
        )
        db.add(user)
        db.flush()
    return user


def _find_tag_by_raw_or_ref(db: Session, raw_token: str) -> QrTag | None:
    cleaned = raw_token.strip()
    tag = db.execute(select(QrTag).where(QrTag.token_hash == hash_token(cleaned))).scalar_one_or_none()
    if tag is not None:
        return tag
    return db.execute(select(QrTag).where(QrTag.printable_ref == cleaned.upper())).scalar_one_or_none()


def _reverse_geocode_osm_fallback(lat: float, lng: float) -> str:
    try:
        url = f"https://nominatim.openstreetmap.org/reverse?format=jsonv2&lat={lat}&lon={lng}"
        req = urllib.request.Request(
            url, headers={"User-Agent": "SangamSahayak/1.0 (reunification-desk)"}
        )
        with urllib.request.urlopen(req, timeout=2.5) as resp:
            data = json.loads(resp.read().decode())
            if isinstance(data, dict) and data.get("display_name"):
                parts = [p.strip() for p in str(data["display_name"]).split(",") if p.strip()]
                return ", ".join(parts[:3])[:250]
    except Exception:
        pass
    return f"GPS: {lat:.5f}, {lng:.5f}"


def get_family_contact_context(
    db: Session,
    *,
    family_id: uuid.UUID | None,
    member_id: uuid.UUID | None = None,
) -> dict:
    family = db.execute(select(Family).where(Family.id == family_id)).scalar_one_or_none() if family_id else None
    guardian_name: str | None = None
    guardian_phone: str | None = family.primary_phone_e164 if family else None
    contacts: list[EmergencyContact] = []

    if family is not None:
        primary_row = db.execute(
            select(FamilyGuardian, User)
            .join(User, FamilyGuardian.user_id == User.id)
            .where(FamilyGuardian.family_id == family.id)
            .order_by(FamilyGuardian.created_at)
            .limit(1)
        ).first()
        if primary_row is not None:
            _, guardian_user = primary_row
            guardian_name = guardian_user.full_name
            guardian_phone = guardian_user.phone_e164 or guardian_phone
        contacts = db.execute(
            select(EmergencyContact)
            .where(EmergencyContact.family_id == family.id)
            .order_by(EmergencyContact.priority, EmergencyContact.created_at)
        ).scalars().all()

    qr_tag = (
        db.execute(
            select(QrTag).where(QrTag.active_member_id == member_id, QrTag.status == TagStatus.ASSIGNED)
        ).scalar_one_or_none()
        if member_id
        else None
    )
    return {
        "reg_id": family.family_ref if family else None,
        "qr_tag_ref": qr_tag.printable_ref if qr_tag else None,
        "guardian_name": guardian_name,
        "guardian_phone": guardian_phone,
        "emergency_contacts": contacts,
    }


def _serialize_active_missing(mr: MissingReport) -> dict:
    return {
        "id": str(mr.id),
        "report_ref": mr.report_ref,
        "status": mr.status.value,
        "last_seen_zone": mr.last_seen_zone,
        "last_seen_at": mr.last_seen_at.isoformat(),
        "clothing_desc": mr.clothing_desc,
        "identifying_desc": mr.identifying_desc,
        "notes": mr.notes,
        "last_found_zone": mr.last_found_zone,
        "last_found_lat": mr.last_found_lat,
        "last_found_lng": mr.last_found_lng,
        "last_found_at": mr.last_found_at.isoformat() if mr.last_found_at else None,
    }


def resolve_tag_scan_view(
    db: Session,
    *,
    raw_token: str,
    viewer: User | None,
) -> PublicTagScanOut:
    tag = _find_tag_by_raw_or_ref(db, raw_token)

    if tag is None or tag.status in (TagStatus.LOST, TagStatus.REVOKED):
        return PublicTagScanOut(
            viewer_scope="UNAVAILABLE",
            tag_status=tag.status if tag else None,
            guidance_message=(
                "This QR wristband is inactive, lost, or unrecognized. "
                "Please escort the person to the nearest designated helpdesk or police booth."
            ),
        )

    pack = db.execute(select(QrPack).where(QrPack.id == tag.pack_id)).scalar_one()

    if tag.status == TagStatus.UNASSIGNED:
        return PublicTagScanOut(
            viewer_scope="UNASSIGNED",
            tag_status=TagStatus.UNASSIGNED,
            printable_ref=tag.printable_ref,
            pack_code=pack.pack_code,
            guidance_message=(
                "Unassigned Sangam Sahayak QR tag. Verify your mobile number "
                "to link this tag to a family member."
            ),
        )

    # Assigned tag
    member = None
    family = None
    if tag.active_member_id:
        member = db.execute(
            select(Member).where(Member.id == tag.active_member_id, Member.deleted_at.is_(None))
        ).scalar_one_or_none()
        if member is not None:
            family = db.execute(select(Family).where(Family.id == member.family_id)).scalar_one_or_none()

    if member is None or family is None:
        return PublicTagScanOut(
            viewer_scope="UNAVAILABLE",
            tag_status=tag.status,
            guidance_message="Tag status unavailable. Please contact the nearest staffed helpdesk.",
        )

    active_report = db.execute(
        select(MissingReport).where(
            MissingReport.member_id == member.id,
            MissingReport.status.notin_([ReportStatus.REUNITED, ReportStatus.CLOSED]),
        )
    ).scalar_one_or_none()
    pilgrim_status = "MISSED" if active_report is not None else "SAFE"
    active_report_dict = _serialize_active_missing(active_report) if active_report else None

    if viewer is not None:
        contact_ctx = get_family_contact_context(db, family_id=family.id, member_id=member.id)
        contacts_out = [EmergencyContactOut.model_validate(c) for c in contact_ctx["emergency_contacts"]]
        if viewer.role in (
            UserRole.REG_OPERATOR,
            UserRole.VOLUNTEER,
            UserRole.HELPDESK_MANAGER,
            UserRole.OFFICER,
            UserRole.SUPER_ADMIN,
        ):
            return PublicTagScanOut(
                viewer_scope="STAFF",
                tag_status=tag.status,
                printable_ref=tag.printable_ref,
                pack_code=pack.pack_code,
                reg_id=family.family_ref,
                pilgrim_status=pilgrim_status,
                pilgrim_name=member.full_name,
                guardian_name=contact_ctx["guardian_name"],
                guardian_phone=contact_ctx["guardian_phone"],
                guidance_message="Authorized staff view. Verify identity before any handover.",
                active_missing_report=active_report_dict,
                member=build_member_out(db, member),
                family_ref=family.family_ref,
                emergency_contacts=contacts_out,
            )

        guardian_link = db.execute(
            select(FamilyGuardian).where(
                FamilyGuardian.family_id == family.id,
                FamilyGuardian.user_id == viewer.id,
                FamilyGuardian.is_verified.is_(True),
            )
        ).scalar_one_or_none()
        if guardian_link is not None:
            return PublicTagScanOut(
                viewer_scope="OWN_FAMILY",
                tag_status=tag.status,
                printable_ref=tag.printable_ref,
                pack_code=pack.pack_code,
                reg_id=family.family_ref,
                pilgrim_status=pilgrim_status,
                pilgrim_name=member.full_name,
                guardian_name=contact_ctx["guardian_name"],
                guardian_phone=contact_ctx["guardian_phone"],
                guidance_message="Registered to your family account.",
                active_missing_report=active_report_dict,
                member=build_member_out(db, member),
                family_ref=family.family_ref,
                emergency_contacts=contacts_out,
            )

    # Public finder or unrelated guardian: strictly NO personal details in base scan response!
    approved_summary = None
    approved_display_name = None
    active_missing = db.execute(
        select(MissingReport, PublicDisclosure)
        .join(PublicDisclosure, PublicDisclosure.missing_report_id == MissingReport.id)
        .where(
            MissingReport.member_id == member.id,
            MissingReport.status.notin_([ReportStatus.REUNITED, ReportStatus.CLOSED]),
            PublicDisclosure.is_active.is_(True),
        )
    ).first()
    if active_missing is not None:
        m_rep, disc = active_missing
        approved_display_name = m_rep.subject_name if disc.display_name_approved else None
        approved_summary = {
            "public_disclosure_id": str(disc.id),
            "public_alias": disc.public_alias,
            "display_name": approved_display_name,
            "approx_age_range": disc.approx_age_range,
            "last_seen_zone": disc.last_seen_zone,
            "redacted_summary": disc.redacted_summary,
        }

    return PublicTagScanOut(
        viewer_scope="PUBLIC",
        tag_status=TagStatus.ASSIGNED,
        printable_ref=tag.printable_ref,
        reg_id=family.family_ref,
        pilgrim_status=pilgrim_status,
        pilgrim_name=approved_display_name,
        guidance_message=(
            "This person is wearing an active Sangam Sahayak wristband. For safety and privacy, "
            "personal and guardian details are protected. Please stay in a safe public area, "
            "send a found tip, or escort them to the nearest designated helpdesk."
        ),
        approved_missing_summary=approved_summary,
    )


def verify_parent_handover_credentials(
    db: Session,
    *,
    family_id: uuid.UUID | None,
    missing_member_id: uuid.UUID | None,
    verification_mode: str,
    parent_qr_token: str | None,
    parent_name: str | None,
    parent_phone: str | None,
    recipient_name: str | None,
) -> tuple[str, str, str]:
    """Validate that handover closure is authorized by either a family QR or matching parent name + phone."""
    if verification_mode == "PARENT_QR":
        raw = (parent_qr_token or "").strip()
        if not raw:
            raise AppError("PARENT_QR_REQUIRED", "Scan or enter the parent's QR wristband to close this case.", status_code=422)
        tag = _find_tag_by_raw_or_ref(db, raw)
        if tag is None or tag.status != TagStatus.ASSIGNED or tag.active_member_id is None:
            raise AppError("PARENT_QR_INVALID", "Scanned parent QR is unassigned, inactive, or not found.", status_code=422)
        scanned_member = db.execute(
            select(Member).where(Member.id == tag.active_member_id, Member.deleted_at.is_(None))
        ).scalar_one_or_none()
        if scanned_member is None:
            raise AppError("PARENT_QR_INVALID", "Scanned QR has no linked registered member.", status_code=422)
        if family_id is not None and scanned_member.family_id != family_id:
            raise AppError(
                "PARENT_QR_MISMATCH",
                "Scanned QR belongs to a different family. Verification failed.",
                status_code=422,
            )
        if missing_member_id is not None and scanned_member.id == missing_member_id:
            raise AppError(
                "PARENT_QR_SELF_TAG",
                "Please scan the parent/guardian's own QR wristband (not the lost child's tag), or verify using parent name & phone number.",
                status_code=422,
            )
        resolved_name = (recipient_name or "").strip() or scanned_member.full_name
        return (
            "PARENT_QR_VERIFIED",
            resolved_name,
            f"Verified via same-family QR {tag.printable_ref} ({scanned_member.full_name})",
        )

    # PARENT_DETAILS mode
    cleaned_name = " ".join((parent_name or recipient_name or "").strip().lower().split())
    raw_phone = (parent_phone or "").strip()
    if len(cleaned_name) < 2 or len(raw_phone) < 8:
        raise AppError(
            "PARENT_DETAILS_REQUIRED",
            "Enter the parent/guardian's full name and registered phone number to close this case.",
            status_code=422,
        )
    if family_id is None:
        resolved_name = (parent_name or recipient_name or "").strip()
        return (
            "IN_PERSON_PARENT_DETAILS",
            resolved_name,
            f"Unregistered subject handover verified in person to {resolved_name} ({raw_phone})",
        )

    family = db.execute(select(Family).where(Family.id == family_id)).scalar_one_or_none()
    if family is None:
        raise AppError("FAMILY_NOT_FOUND", "Registered family record not found", status_code=404)

    try:
        norm_phone = normalize_phone(raw_phone)
    except AppError:
        raise AppError("PARENT_VERIFICATION_FAILED", "Entered phone number format is invalid.", status_code=422)

    guardian_rows = db.execute(
        select(FamilyGuardian, User)
        .join(User, FamilyGuardian.user_id == User.id)
        .where(FamilyGuardian.family_id == family.id, FamilyGuardian.is_verified.is_(True))
    ).all()
    contacts = db.execute(
        select(EmergencyContact).where(EmergencyContact.family_id == family.id)
    ).scalars().all()

    phone_matched = normalize_phone(family.primary_phone_e164) == norm_phone
    candidate_names: set[str] = set()
    has_auto_guardian_name = False
    for _, g_user in guardian_rows:
        if g_user.phone_e164 and normalize_phone(g_user.phone_e164) == norm_phone:
            phone_matched = True
            norm_g_name = " ".join(g_user.full_name.strip().lower().split())
            candidate_names.add(norm_g_name)
            if norm_g_name.startswith("guardian "):
                has_auto_guardian_name = True

    for contact in contacts:
        if normalize_phone(contact.phone_e164) == norm_phone:
            phone_matched = True
            candidate_names.add(" ".join(contact.name.strip().lower().split()))

    if has_auto_guardian_name:
        fam_members = db.execute(
            select(Member).where(Member.family_id == family.id, Member.deleted_at.is_(None))
        ).scalars().all()
        for fm in fam_members:
            if missing_member_id is None or fm.id != missing_member_id:
                candidate_names.add(" ".join(fm.full_name.strip().lower().split()))

    name_matched = cleaned_name in candidate_names
    if not (phone_matched and name_matched):
        raise AppError(
            "PARENT_VERIFICATION_FAILED",
            "Entered parent name and phone number do not match the registered guardian record.",
            status_code=422,
        )

    display_name = (parent_name or recipient_name or "").strip()
    return (
        "PARENT_NAME_AND_PHONE_VERIFIED",
        display_name,
        f"Verified guardian {display_name} with phone {norm_phone}",
    )


def get_missed_pilgrim_details_by_token(
    db: Session,
    *,
    raw_token: str,
    viewer: User | None = None,
) -> MissedPilgrimDetailsOut:
    tag = _find_tag_by_raw_or_ref(db, raw_token)
    if tag is None or tag.status != TagStatus.ASSIGNED or tag.active_member_id is None:
        raise AppError("TAG_NOT_FOUND", "Active wristband not found", status_code=404)

    member = db.execute(
        select(Member).where(Member.id == tag.active_member_id, Member.deleted_at.is_(None))
    ).scalar_one_or_none()
    if member is None:
        raise AppError("MEMBER_NOT_FOUND", "Registered pilgrim not found", status_code=404)

    family = db.execute(select(Family).where(Family.id == member.family_id)).scalar_one()
    active_report = db.execute(
        select(MissingReport).where(
            MissingReport.member_id == member.id,
            MissingReport.status.notin_([ReportStatus.REUNITED, ReportStatus.CLOSED]),
        )
    ).scalar_one_or_none()
    if active_report is None:
        raise AppError(
            "PILGRIM_NOT_MISSED",
            "This pilgrim is currently marked SAFE. Detailed profile access is restricted.",
            status_code=404,
        )

    is_privileged = False
    if viewer is not None:
        if viewer.role in (
            UserRole.VOLUNTEER,
            UserRole.HELPDESK_MANAGER,
            UserRole.OFFICER,
            UserRole.SUPER_ADMIN,
        ):
            is_privileged = True
        else:
            own_link = db.execute(
                select(FamilyGuardian.id).where(
                    FamilyGuardian.family_id == family.id,
                    FamilyGuardian.user_id == viewer.id,
                    FamilyGuardian.is_verified.is_(True),
                )
            ).scalar_one_or_none()
            is_privileged = own_link is not None

    contact_ctx = get_family_contact_context(db, family_id=family.id, member_id=member.id)
    return MissedPilgrimDetailsOut(
        printable_ref=tag.printable_ref,
        reg_id=family.family_ref,
        report_ref=active_report.report_ref,
        status=active_report.status.value,
        full_name=member.full_name,
        approx_age=member.approx_age,
        preferred_lang=member.preferred_lang,
        clothing_desc=active_report.clothing_desc or member.event_clothing,
        identifying_desc=(active_report.identifying_desc or member.identifying_desc) if is_privileged else None,
        last_seen_zone=active_report.last_seen_zone,
        last_seen_at=active_report.last_seen_at,
        notes=active_report.notes if is_privileged else None,
        last_found_zone=active_report.last_found_zone,
        last_found_lat=active_report.last_found_lat,
        last_found_lng=active_report.last_found_lng,
        last_found_at=active_report.last_found_at,
        guardian_name=contact_ctx["guardian_name"],
        guardian_phone=contact_ctx["guardian_phone"],
        emergency_contacts=(
            [EmergencyContactOut.model_validate(c) for c in contact_ctx["emergency_contacts"]]
            if is_privileged
            else []
        ),
    )


def generate_missing_report_from_qr(
    db: Session,
    *,
    raw_token: str,
    payload: TagReportMissingIn,
    viewer: User | None = None,
) -> tuple[MissingReport, bool]:
    tag = _find_tag_by_raw_or_ref(db, raw_token)
    if tag is None or tag.status != TagStatus.ASSIGNED or tag.active_member_id is None:
        raise AppError("TAG_NOT_FOUND", "Active wristband not found", status_code=404)

    member = db.execute(
        select(Member).where(Member.id == tag.active_member_id, Member.deleted_at.is_(None))
    ).scalar_one_or_none()
    if member is None:
        raise AppError("MEMBER_NOT_FOUND", "Registered pilgrim not found", status_code=404)

    family = db.execute(select(Family).where(Family.id == member.family_id)).scalar_one()
    existing = db.execute(
        select(MissingReport).where(
            MissingReport.member_id == member.id,
            MissingReport.status.notin_([ReportStatus.REUNITED, ReportStatus.CLOSED]),
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing, False

    now = datetime.now(timezone.utc)
    label = payload.location_label.strip() if payload.location_label and payload.location_label.strip() else None
    if not label and payload.lat is not None and payload.lng is not None:
        label = _reverse_geocode_osm_fallback(payload.lat, payload.lng)
    if not label:
        label = "Reported via QR wristband scan"

    assigned_desk_id = None
    if viewer is not None and viewer.role in (
        UserRole.VOLUNTEER,
        UserRole.HELPDESK_MANAGER,
        UserRole.OFFICER,
        UserRole.SUPER_ADMIN,
    ):
        assigned_desk_id = db.execute(
            select(StaffAssignment.helpdesk_id).where(
                StaffAssignment.user_id == viewer.id,
                StaffAssignment.is_active.is_(True),
            ).limit(1)
        ).scalar_one_or_none()

    actor_label = viewer.role.value if viewer is not None else "PUBLIC finder"
    note_parts = [f"Generated from QR scan ({tag.printable_ref}) by {actor_label} near {label}."]
    if payload.notes and payload.notes.strip():
        note_parts.append(payload.notes.strip())

    report = MissingReport(
        event_id=tag.event_id,
        report_ref=f"MR-{secrets.token_hex(3).upper()}",
        member_id=member.id,
        family_id=family.id,
        reported_by_user_id=viewer.id if viewer is not None else family.created_by_user_id,
        assigned_helpdesk_id=assigned_desk_id,
        subject_name=member.full_name,
        approx_age=member.approx_age,
        gender=member.gender,
        preferred_lang=member.preferred_lang,
        last_seen_zone=label[:120],
        last_seen_at=now,
        last_found_zone=label[:255],
        last_found_lat=payload.lat,
        last_found_lng=payload.lng,
        last_found_at=now,
        clothing_desc=(payload.clothing_desc or member.event_clothing),
        identifying_desc=member.identifying_desc,
        notes=" ".join(note_parts),
        status=ReportStatus.SEARCHING,
        is_escalated=False,
        priority=ReportPriority.HIGH,
        version=1,
    )
    db.add(report)
    db.flush()

    db.add(
        PublicFoundTip(
            event_id=tag.event_id,
            tip_ref=f"TIP-{secrets.token_hex(3).upper()}",
            qr_tag_id=tag.id,
            observed_zone=label[:120],
            observed_at=now,
            description=f"Missing report {report.report_ref} initiated from QR {tag.printable_ref} ({member.full_name}) near {label}.",
            safe_location_note=payload.notes.strip() if payload.notes else None,
            triage_status=TipTriageStatus.NEW,
            created_at=now,
        )
    )
    record_audit_log(
        db,
        actor=viewer,
        helpdesk_id=assigned_desk_id,
        action="MISSING_REPORT_GENERATED_FROM_QR",
        entity_type="missing_report",
        entity_id=report.id,
        metadata={
            "report_ref": report.report_ref,
            "printable_ref": tag.printable_ref,
            "location": label,
            "lat": payload.lat,
            "lng": payload.lng,
            "initiated_by": actor_label,
        },
    )
    notify_family_guardians(
        db,
        family_id=family.id,
        event_id=tag.event_id,
        category="QR_MISSING_GENERATED",
        priority=NotificationPriority.CRITICAL,
        title_key="notif.missing_qr_generated",
        body_params={
            "name": member.full_name,
            "reg_id": family.family_ref,
            "zone": label[:120],
            "report_ref": report.report_ref,
        },
        entity_type="missing_report",
        entity_id=str(report.id),
    )
    db.commit()
    db.refresh(report)
    return report, True


def record_missed_tag_scan_location(
    db: Session,
    *,
    raw_token: str,
    viewer: User | None,
    payload: TagScanLocationIn,
) -> TagScanLocationOut:
    tag = _find_tag_by_raw_or_ref(db, raw_token)
    if tag is None or tag.status != TagStatus.ASSIGNED or tag.active_member_id is None:
        raise AppError("TAG_NOT_FOUND", "Active wristband not found", status_code=404)

    member = db.execute(
        select(Member).where(Member.id == tag.active_member_id, Member.deleted_at.is_(None))
    ).scalar_one_or_none()
    if member is None:
        raise AppError("MEMBER_NOT_FOUND", "Registered pilgrim not found", status_code=404)

    active_report = db.execute(
        select(MissingReport).where(
            MissingReport.member_id == member.id,
            MissingReport.status.notin_([ReportStatus.REUNITED, ReportStatus.CLOSED]),
        )
    ).scalar_one_or_none()
    if active_report is None:
        raise AppError(
            "PILGRIM_NOT_MISSED",
            "This pilgrim is not currently reported missing.",
            status_code=409,
        )

    now = datetime.now(timezone.utc)
    label = payload.location_label.strip() if payload.location_label and payload.location_label.strip() else None
    if not label and payload.lat is not None and payload.lng is not None:
        label = _reverse_geocode_osm_fallback(payload.lat, payload.lng)
    if not label:
        label = "Location shared by scanner"

    active_report.last_found_zone = label[:255]
    if payload.lat is not None:
        active_report.last_found_lat = payload.lat
    if payload.lng is not None:
        active_report.last_found_lng = payload.lng
    active_report.last_found_at = now
    active_report.version += 1

    coord_note = (
        f"Coordinates: {payload.lat:.5f}, {payload.lng:.5f}"
        if payload.lat is not None and payload.lng is not None
        else "Coordinates pending"
    )
    tip_desc = (
        f"Missed pilgrim QR {tag.printable_ref} ({member.full_name}) scanned near {label}. "
        f"{coord_note}."
    )
    if payload.scanner_note and payload.scanner_note.strip():
        tip_desc += f" Note: {payload.scanner_note.strip()}"

    tip = PublicFoundTip(
        event_id=active_report.event_id,
        tip_ref=f"TIP-{secrets.token_hex(3).upper()}",
        qr_tag_id=tag.id,
        observed_zone=label[:120],
        observed_at=now,
        description=tip_desc,
        safe_location_note=payload.scanner_note.strip() if payload.scanner_note else None,
        triage_status=TipTriageStatus.NEW,
        created_at=now,
    )
    db.add(tip)

    record_audit_log(
        db,
        actor=viewer,
        action="MISSED_PILGRIM_QR_SCANNED",
        entity_type="missing_report",
        entity_id=active_report.id,
        metadata={
            "report_ref": active_report.report_ref,
            "printable_ref": tag.printable_ref,
            "last_found_zone": active_report.last_found_zone,
            "lat": payload.lat,
            "lng": payload.lng,
            "scanner_role": viewer.role.value if viewer else "PUBLIC",
        },
    )

    if active_report.family_id is not None:
        family = db.execute(select(Family).where(Family.id == active_report.family_id)).scalar_one_or_none()
        reg_id = family.family_ref if family is not None else tag.printable_ref
        notify_family_guardians(
            db,
            family_id=active_report.family_id,
            event_id=active_report.event_id,
            category="QR_MISSED_SCAN",
            priority=NotificationPriority.CRITICAL,
            title_key="notif.missed_qr_scanned",
            body_params={
                "name": member.full_name,
                "reg_id": reg_id,
                "zone": active_report.last_found_zone,
                "coords": (
                    f"{payload.lat:.5f}, {payload.lng:.5f}"
                    if payload.lat is not None and payload.lng is not None
                    else "Location pinned"
                ),
                "report_ref": active_report.report_ref,
            },
            entity_type="missing_report",
            entity_id=str(active_report.id),
        )

    db.commit()
    db.refresh(active_report)
    return TagScanLocationOut(
        report_ref=active_report.report_ref,
        status=active_report.status.value,
        last_found_zone=active_report.last_found_zone or label,
        last_found_lat=active_report.last_found_lat,
        last_found_lng=active_report.last_found_lng,
        last_found_at=active_report.last_found_at or now,
    )
