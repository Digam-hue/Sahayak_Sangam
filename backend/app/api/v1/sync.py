from datetime import datetime
import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.auth import User, UserRole
from app.models.ops import SyncOperation, SyncState
from app.schemas.sync import (
    SyncConflictResolveIn,
    SyncOperationResultOut,
    SyncPullOut,
    SyncPushIn,
    SyncPushOut,
)
from app.security.deps import require_roles
from app.sync.service import (
    process_sync_push,
    pull_scoped_offline_bundle,
    resolve_sync_conflict,
)

router = APIRouter(prefix="/sync", tags=["Offline Sync"])

_STAFF_SYNC_ROLES = (
    UserRole.REG_OPERATOR,
    UserRole.VOLUNTEER,
    UserRole.HELPDESK_MANAGER,
    UserRole.OFFICER,
    UserRole.SUPER_ADMIN,
)


@router.post("/push", response_model=SyncPushOut)
def sync_push(
    payload: SyncPushIn,
    current_user: User = Depends(require_roles(*_STAFF_SYNC_ROLES)),
    db: Session = Depends(get_db),
) -> SyncPushOut:
    return process_sync_push(db, staff_user=current_user, operations=payload.operations)


@router.get("/pull", response_model=SyncPullOut)
def sync_pull(
    since: datetime | None = Query(default=None),
    _: User = Depends(require_roles(*_STAFF_SYNC_ROLES)),
    db: Session = Depends(get_db),
) -> SyncPullOut:
    return pull_scoped_offline_bundle(db, since=since)


@router.get("/conflicts", response_model=list[SyncOperationResultOut])
def sync_list_conflicts(
    current_user: User = Depends(require_roles(*_STAFF_SYNC_ROLES)),
    db: Session = Depends(get_db),
) -> list[SyncOperationResultOut]:
    stmt = select(SyncOperation).where(SyncOperation.sync_state == SyncState.CONFLICT).order_by(SyncOperation.processed_at.desc())
    if current_user.role not in (UserRole.OFFICER, UserRole.SUPER_ADMIN):
        stmt = stmt.where(SyncOperation.user_id == current_user.id)
    rows = db.execute(stmt).scalars().all()
    return [SyncOperationResultOut.model_validate(r) for r in rows]


@router.post("/conflicts/{sync_op_id}/resolve", response_model=SyncOperationResultOut)
def sync_resolve_conflict(
    sync_op_id: uuid.UUID,
    payload: SyncConflictResolveIn,
    current_user: User = Depends(require_roles(*_STAFF_SYNC_ROLES)),
    db: Session = Depends(get_db),
) -> SyncOperationResultOut:
    op = resolve_sync_conflict(
        db, staff_user=current_user, sync_op_id=sync_op_id, resolution=payload.resolution
    )
    return SyncOperationResultOut.model_validate(op)
