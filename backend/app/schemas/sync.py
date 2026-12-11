from datetime import datetime
from typing import Any, Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field

from app.models.ops import SyncState


class SyncOperationIn(BaseModel):
    operation_id: uuid.UUID
    client_uuid: uuid.UUID
    device_id: str = Field(..., min_length=2, max_length=128)
    helpdesk_id: uuid.UUID
    operation_type: Literal[
        "CREATE_FOUND_REPORT",
        "UPDATE_FOUND_REPORT",
        "CREATE_MISSING_REPORT",
        "ADD_CASE_NOTE",
    ]
    entity_type: str = Field(..., min_length=2, max_length=64)
    entity_id: uuid.UUID | None = None
    base_version: int | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime | None = None


class SyncPushIn(BaseModel):
    operations: list[SyncOperationIn] = Field(..., min_length=1, max_length=100)


class SyncOperationResultOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    operation_id: uuid.UUID
    operation_type: str
    entity_type: str
    entity_id: uuid.UUID | None = None
    sync_state: SyncState
    server_snapshot: dict[str, Any] | None = None
    conflict_reason: str | None = None
    processed_at: datetime


class SyncPushOut(BaseModel):
    results: list[SyncOperationResultOut]
    applied_count: int
    conflict_count: int
    rejected_count: int


class SyncConflictResolveIn(BaseModel):
    resolution: Literal["KEEP_SERVER", "APPLY_CLIENT_OVERRIDE"]


class SyncPullOut(BaseModel):
    server_time: datetime
    helpdesks: list[dict[str, Any]]
    found_reports: list[dict[str, Any]]
    missing_reports: list[dict[str, Any]]
    cached_tags: list[dict[str, Any]]
