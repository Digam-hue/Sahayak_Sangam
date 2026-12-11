import asyncio
from datetime import datetime, timezone
import json
import uuid

from fastapi import APIRouter, Depends, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.db.session import get_db
from app.models.auth import SessionRecord, User, UserRole
from app.realtime.hub import realtime_hub
from app.security.deps import get_current_user, get_user_helpdesk_ids
from app.security.tokens import decode_token

router = APIRouter(tags=["Realtime"])


def _channels_for_user(db: Session, user: User) -> list[str]:
    channels = [f"user:{user.id}"]
    if user.role in (UserRole.OFFICER, UserRole.SUPER_ADMIN):
        channels.append("staff:global")
    elif user.role in (UserRole.VOLUNTEER, UserRole.HELPDESK_MANAGER, UserRole.REG_OPERATOR):
        for hid in get_user_helpdesk_ids(db, user.id):
            channels.append(f"desk:{hid}")
        channels.append("staff:global")
    return channels


def _authenticate_ws_token(db: Session, token: str, settings: Settings) -> tuple[User, list[str]] | None:
    try:
        payload = decode_token(token, settings, expected_type="access")
        user_id = uuid.UUID(payload["sub"])
        jti = payload["jti"]
    except (AppError, KeyError, ValueError):
        return None

    now = datetime.now(timezone.utc)
    sess = db.execute(
        select(SessionRecord).where(
            SessionRecord.token_jti == jti,
            SessionRecord.user_id == user_id,
            SessionRecord.revoked_at.is_(None),
            SessionRecord.expires_at > now,
        )
    ).scalar_one_or_none()
    if sess is None:
        return None
    user = db.execute(
        select(User).where(User.id == user_id, User.is_active.is_(True))
    ).scalar_one_or_none()
    if user is None:
        return None
    return user, _channels_for_user(db, user)


@router.websocket("/ws/events")
async def websocket_events(
    websocket: WebSocket,
    token: str | None = Query(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> None:
    raw_token = token or websocket.cookies.get("sangam_access_token")
    if not raw_token:
        await websocket.close(code=1008)
        return

    auth = _authenticate_ws_token(db, raw_token, settings)
    if auth is None:
        await websocket.close(code=1008)
        return

    user, channels = auth
    await websocket.accept()
    await realtime_hub.subscribe_ws(channels, websocket)
    await websocket.send_json(
        {
            "event_type": "connection.ready",
            "payload": {"user_id": str(user.id), "role": user.role.value, "channels": channels},
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    )
    try:
        while True:
            # Keep connection alive; ignore client messages
            await websocket.receive_text()
    except WebSocketDisconnect:
        realtime_hub.unsubscribe_ws(channels, websocket)
    except Exception:
        realtime_hub.unsubscribe_ws(channels, websocket)


@router.get("/events/stream")
async def sse_events_stream(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    channels = _channels_for_user(db, current_user)
    queue = realtime_hub.subscribe_sse(channels)

    async def event_generator():
        try:
            yield f"event: ready\ndata: {json.dumps({'user_id': str(current_user.id)})}\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    msg = await asyncio.wait_for(queue.get(), timeout=15.0)
                    yield f"event: {msg['event_type']}\ndata: {json.dumps(msg)}\n\n"
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            realtime_hub.unsubscribe_sse(channels, queue)

    return StreamingResponse(event_generator(), media_type="text/event-stream")
