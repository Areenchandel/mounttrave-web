import asyncio
import logging
import re
from typing import Literal

from fastapi import APIRouter, WebSocket
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.concurrency import run_in_threadpool
from starlette.websockets import WebSocketDisconnect

from app.config import get_settings
from app.db import SessionLocal
from app.live import Connection, hub
from app.models import User
from app.ratelimit import client_address
from app.security import read_access_token
from app.services.bookings import get_booking

router = APIRouter()
log = logging.getLogger("mounttrave.live")

MAX_MESSAGES = 50   # one socket needs a message per booking; each one costs a database query
POLICY, TRY_LATER = 1008, 1013


class Watch(BaseModel):
    """The only message a browser sends. The token travels in here because URLs end up in logs."""
    model_config = ConfigDict(extra="forbid")
    type: Literal["watch"]
    booking_id: str = Field(max_length=16)
    token: str | None = Field(None, max_length=2000)


def origin_allowed(origin: str | None) -> bool:
    """Browsers don't apply CORS to WebSockets, so the server has to check. Same list as CORS."""
    s = get_settings()
    return bool(origin) and (origin in s.cors_origin_list
                             or bool(s.cors_origin_regex and re.fullmatch(s.cors_origin_regex, origin)))


def _status(booking_id: str, token: str | None) -> str | None:
    """The booking's status if this visitor may see it: the rule of GET /bookings/{id}."""
    with SessionLocal() as db:
        user_id = read_access_token(token) if token and get_settings().auth_ready else None
        user = db.get(User, user_id) if user_id else None
        booking = get_booking(db, booking_id, user) if user else None
        return booking.status if booking else None


async def _send(ws: WebSocket, c: Connection) -> None:
    while True:
        await ws.send_text(await c.outbox.get())


async def _receive(ws: WebSocket, c: Connection) -> None:
    for _ in range(MAX_MESSAGES):
        message = await ws.receive()
        if message["type"] == "websocket.disconnect":
            return
        try:
            watch = Watch.model_validate_json(message.get("text") or "")
        except ValidationError:
            break
        c.checking[watch.booking_id] = None   # from here on news about it is kept, so none falls in the gap
        try:
            status = await run_in_threadpool(_status, watch.booking_id, watch.token)
            if status is not None:   # else unknown or someone else's: the answer is silence in both cases
                hub.watch(c, watch.booking_id, status)
        except Exception as e:  # noqa: BLE001 - database trouble: the site also asks over HTTP
            log.warning("live updates: booking lookup failed", extra={"error": type(e).__name__})
        finally:
            c.checking.pop(watch.booking_id, None)
    await ws.close(POLICY)


@router.websocket("/ws/treks")
async def live(ws: WebSocket):
    """Server to browser: seats, booking (only watched ones), resync (load again), ping. See API_CONTRACT.md."""
    if not origin_allowed(ws.headers.get("origin")):
        log.info("live updates: origin refused")
        return await ws.close(POLICY)   # before accept, so the browser gets a 403
    c = hub.join(client_address(ws.scope))
    if c is None:
        log.info("live updates: too many connections", extra={"open": len(hub.connections)})
        return await ws.close(TRY_LATER)
    tasks: list[asyncio.Task] = []
    try:
        await ws.accept()
        tasks = [asyncio.create_task(t) for t in (_send(ws, c), _receive(ws, c), c.kicked.wait())]
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        if c.kicked.is_set():
            await asyncio.wait_for(ws.close(TRY_LATER), 5)
    except (WebSocketDisconnect, RuntimeError, TimeoutError):
        pass   # the visitor left
    finally:
        hub.leave(c)
        for t in tasks:
            t.cancel()
            t.add_done_callback(lambda t: t.cancelled() or t.exception())   # "the visitor left" is not worth a log entry
        if tasks:
            # Not gather(): cancelled itself, it loses track of who cancelled it, and the server sees a crash.
            await asyncio.wait(tasks)
