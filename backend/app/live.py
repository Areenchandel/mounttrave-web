"""Live updates over a WebSocket: seat counts for everyone, booking status for the person who booked.

    booking, cancellation, admin change, worker  ->  publish()  ->  Redis Pub/Sub  ->  every API container
                                                                 ->  its own open sockets

* Redis Pub/Sub, because a visitor's socket is open in one container while the change happens in another one,
  or in the worker. Each container has one subscription, however many visitors it serves.
* publish() also hands the event to this process directly, so with a single container live updates work
  without Redis. An event that arrives twice does no harm.
* Pub/Sub keeps nothing: a message sent while someone is disconnected is gone. So a socket is only a faster way
  to hear news. Postgres stays the truth, and the site keeps asking the API, just less often.
* Two bookings can be published in the opposite order to their commits. Seat events therefore carry the
  departure's `seats_version`, which goes up under the row lock, and the browser ignores an older one.
* Seat counts are public. A booking's status goes only to sockets that asked for that booking and passed the
  same check as GET /bookings/{id}. Events hold no names, emails or phone numbers.
* Nothing here polls Postgres, so Neon can sleep while visitors are connected.
"""
import asyncio
import json
import logging
import random
import uuid

import redis.asyncio as aioredis
from redis.exceptions import RedisError

from app.cache import get_cache
from app.config import get_settings
from app.models import Booking, Departure

log = logging.getLogger("mounttrave.live")

CHANNEL = "mounttrave:live"
INSTANCE = uuid.uuid4().hex   # marks this process's own events when they come back from Redis
HEARTBEAT_S = 25              # below the 60 s after which an AWS load balancer cuts a silent connection
REDIS_PING_S = 30             # pings notice a dead connection; Upstash doesn't bill them
REDIS_RETRY_MAX_S = 60
OUTBOX = 32                   # messages waiting for one slow visitor before the socket is dropped


class Connection:
    def __init__(self, address: str) -> None:
        self.address = address
        self.outbox: asyncio.Queue[str] = asyncio.Queue(OUTBOX)
        self.kicked = asyncio.Event()
        self.watching: dict[str, str] = {}          # booking id -> last status sent
        self.checking: dict[str, str | None] = {}   # asked for, permission not checked yet -> news held back

    def send(self, text: str) -> None:
        try:
            self.outbox.put_nowait(text)
        except asyncio.QueueFull:
            self.kicked.set()   # too slow to follow: the browser reconnects and loads fresh numbers


class Hub:
    """The open sockets of this process. Everything except `deliver_from_thread` runs on the event loop."""

    def __init__(self) -> None:
        self.connections: set[Connection] = set()
        self.redis_state = "off"   # off | down | ok, for /status
        self._loop: asyncio.AbstractEventLoop | None = None
        self._tasks: list[asyncio.Task] = []

    # ---- lifecycle ----------------------------------------------------------
    def start(self) -> None:
        self._loop = asyncio.get_running_loop()
        self._tasks = [asyncio.create_task(self._heartbeat())]
        if url := get_settings().redis_url:
            try:
                client = aioredis.Redis.from_url(url, socket_connect_timeout=5, max_connections=1)
            except ValueError:   # app.cache logs the reason
                return
            self.redis_state = "down"
            self._tasks.append(asyncio.create_task(self._listen(client)))

    async def stop(self) -> None:
        self._loop = None
        for t in self._tasks:
            t.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks, self.redis_state = [], "off"

    # ---- sockets ------------------------------------------------------------
    def join(self, address: str) -> Connection | None:
        """None when the server, or this visitor's address, has enough connections already."""
        s = get_settings()
        same = sum(c.address == address for c in self.connections)
        if len(self.connections) >= s.ws_max_connections or same >= s.ws_max_per_client:
            return None
        c = Connection(address)
        self.connections.add(c)
        return c

    def leave(self, c: Connection) -> None:
        self.connections.discard(c)

    def watch(self, c: Connection, booking_id: str, status: str) -> None:
        """The visitor may see this booking. Sends the status, or a newer one that came in during the check."""
        status = c.checking.pop(booking_id, None) or status
        c.watching[booking_id] = status
        c.send(json.dumps({"type": "booking", "id": booking_id, "status": status}))

    # ---- events -------------------------------------------------------------
    def deliver(self, event: dict) -> None:
        text = json.dumps(event)
        if event["type"] != "booking":
            for c in self.connections:
                c.send(text)
            return
        booking_id, status = event["id"], event["status"]
        for c in self.connections:
            if booking_id in c.checking:
                c.checking[booking_id] = status
            elif c.watching.get(booking_id, status) != status:
                c.watching[booking_id] = status
                c.send(text)

    def deliver_from_thread(self, event: dict) -> None:
        if (loop := self._loop) is not None:   # None in the separate worker, which has no sockets
            try:
                loop.call_soon_threadsafe(self.deliver, event)
            except RuntimeError:   # the loop closed: the process is stopping
                pass

    async def _heartbeat(self) -> None:
        # A browser can't see protocol pings. With this it can tell a quiet server from a dead connection.
        while True:
            await asyncio.sleep(HEARTBEAT_S)
            self.deliver({"type": "ping"})

    # ---- Redis --------------------------------------------------------------
    async def _listen(self, client: aioredis.Redis) -> None:
        failures, subscribed_before = 0, False
        while True:
            try:
                async with client.pubsub() as sub:
                    await sub.subscribe(CHANNEL)
                    waiting = True   # for an answer: to the subscribe now, to a ping later
                    while True:
                        message = await sub.get_message(timeout=REDIS_PING_S)
                        if message is None:
                            if waiting:
                                raise RedisError("no answer")
                            await sub.ping()
                            waiting = True
                            continue
                        waiting = False
                        if message["type"] == "subscribe":
                            self.redis_state, failures = "ok", 0
                            if subscribed_before:   # events were missed in between
                                self.deliver({"type": "resync"})
                            subscribed_before = True
                        elif message["type"] == "message":
                            self._from_redis(message["data"])
            except Exception as e:  # noqa: BLE001 - whatever happened, keep trying
                self.redis_state = "down"
                failures += 1
                log.warning("live updates: redis connection lost", extra={"error": type(e).__name__})
                await asyncio.sleep(min(2 ** failures, REDIS_RETRY_MAX_S) * random.uniform(0.5, 1))

    def _from_redis(self, data: bytes) -> None:
        try:
            message = json.loads(data)
            if message["from"] != INSTANCE:
                self.deliver(message["event"])
        except (ValueError, KeyError, TypeError):   # another release's format must not end the subscription
            log.warning("live updates: message not understood")


hub = Hub()


def publish(event: dict) -> None:
    """Call after the commit, from any thread. Never raises: the change is saved, this only spreads the news."""
    hub.deliver_from_thread(event)
    if (cache := get_cache()) is not None:
        cache.publish(CHANNEL, json.dumps({"from": INSTANCE, "event": event}))


def seats_changed(d: Departure) -> None:
    publish({"type": "seats", "slug": d.journey_slug, "departure_id": d.id, "seats_left": d.seats_left,
             "seats_total": d.seats_total, "seats_version": d.seats_version})


def booking_changed(b: Booking) -> None:
    publish({"type": "booking", "id": b.id, "status": b.status})
