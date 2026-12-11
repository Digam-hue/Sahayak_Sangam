from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.auth import User, UserRole
from app.models.matching import CandidateStatus
from app.schemas.matching import (
    AiMatchRequestIn,
    AiMatchResponseOut,
    FamilyFoundCandidateSummary,
    FamilyMissingReportWithClaimIn,
    FamilyPreviewMatchesIn,
    MatchClaimCreateIn,
    MatchClaimOut,
    PublicAiSearchIn,
    PublicAiSearchResponseOut,
    PublicFaceScanIn,
    PublicSearchIn,
    PublicSearchResponse,
    StaffMatchCandidateOut,
    StaffRegistrationCandidateOut,
    StaffRegistrationSearchIn,
)
from app.security.deps import require_roles
from app.security.rate_limit import rate_limit
from app.services.gemini_match_service import (
    ai_identify_missing_reports,
    public_ai_search_missing,
    public_face_scan_missing,
)
from app.services.matching_service import (
    create_family_match_claim,
    create_family_missing_with_optional_claim,
    family_preview_found_candidates,
    list_staff_match_candidates,
    public_search_disclosed_missing,
    recompute_all_candidates,
    staff_search_registrations,
)
from app.services.report_service import serialize_missing_report

router = APIRouter(tags=["Matching & Search"])


@router.post(
    "/public/missing/search",
    response_model=PublicSearchResponse,
    dependencies=[Depends(rate_limit("public_missing_search", max_requests=30, window_seconds=60))],
)
def public_search_missing(
    payload: PublicSearchIn,
    db: Session = Depends(get_db),
) -> PublicSearchResponse:
    return public_search_disclosed_missing(db, payload)


@router.post(
    "/public/missing/ai-search",
    response_model=PublicAiSearchResponseOut,
    dependencies=[Depends(rate_limit("public_ai_search", max_requests=25, window_seconds=60))],
)
def public_ai_search(
    payload: PublicAiSearchIn,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> PublicAiSearchResponseOut:
    return public_ai_search_missing(db, payload=payload, settings=settings)


@router.post(
    "/public/missing/face-scan",
    response_model=PublicAiSearchResponseOut,
    dependencies=[Depends(rate_limit("public_face_scan", max_requests=20, window_seconds=60))],
)
def public_face_scan(
    payload: PublicFaceScanIn,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> PublicAiSearchResponseOut:
    return public_face_scan_missing(db, payload=payload, settings=settings)


@router.post("/family/missing/preview-matches", response_model=list[FamilyFoundCandidateSummary])
def family_preview_matches(
    payload: FamilyPreviewMatchesIn,
    current_user: User = Depends(require_roles(UserRole.GUARDIAN)),
    db: Session = Depends(get_db),
) -> list[FamilyFoundCandidateSummary]:
    return family_preview_found_candidates(db, guardian_user=current_user, payload=payload)


@router.post("/family/missing-reports/with-claim", status_code=201)
def family_create_missing_with_claim(
    payload: FamilyMissingReportWithClaimIn,
    current_user: User = Depends(require_roles(UserRole.GUARDIAN)),
    db: Session = Depends(get_db),
) -> dict:
    mr, claim = create_family_missing_with_optional_claim(
        db, guardian_user=current_user, payload=payload
    )
    return {
        "missing_report": serialize_missing_report(db, mr),
        "claim": MatchClaimOut.model_validate(claim) if claim else None,
    }


@router.post("/family/match-claims", response_model=MatchClaimOut, status_code=201)
def family_submit_claim(
    payload: MatchClaimCreateIn,
    current_user: User = Depends(require_roles(UserRole.GUARDIAN)),
    db: Session = Depends(get_db),
) -> MatchClaimOut:
    claim = create_family_match_claim(
        db,
        guardian_user=current_user,
        missing_report_id=payload.missing_report_id,
        found_report_id=payload.found_report_id,
        claim_notes=payload.claim_notes,
    )
    return MatchClaimOut.model_validate(claim)


@router.post("/staff/registrations/search", response_model=list[StaffRegistrationCandidateOut])
def staff_search_registered_members(
    payload: StaffRegistrationSearchIn,
    _: User = Depends(
        require_roles(
            UserRole.VOLUNTEER,
            UserRole.HELPDESK_MANAGER,
            UserRole.OFFICER,
            UserRole.SUPER_ADMIN,
        )
    ),
    db: Session = Depends(get_db),
) -> list[StaffRegistrationCandidateOut]:
    return staff_search_registrations(db, payload)


@router.get("/staff/matches", response_model=list[StaffMatchCandidateOut])
def staff_list_matches(
    status: CandidateStatus | None = Query(default=None),
    _: User = Depends(
        require_roles(
            UserRole.VOLUNTEER,
            UserRole.HELPDESK_MANAGER,
            UserRole.OFFICER,
            UserRole.SUPER_ADMIN,
        )
    ),
    db: Session = Depends(get_db),
) -> list[StaffMatchCandidateOut]:
    return list_staff_match_candidates(db, status=status)


@router.post("/staff/matches/recompute")
def staff_recompute_matches(
    _: User = Depends(
        require_roles(
            UserRole.VOLUNTEER,
            UserRole.HELPDESK_MANAGER,
            UserRole.OFFICER,
            UserRole.SUPER_ADMIN,
        )
    ),
    db: Session = Depends(get_db),
) -> dict:
    processed = recompute_all_candidates(db)
    return {"candidates_evaluated": processed}


@router.post("/staff/matches/ai-identify", response_model=AiMatchResponseOut)
def staff_ai_identify_missing(
    payload: AiMatchRequestIn,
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
    settings: Settings = Depends(get_settings),
) -> AiMatchResponseOut:
    return ai_identify_missing_reports(
        db,
        acting_user=current_user,
        payload=payload,
        settings=settings,
    )
