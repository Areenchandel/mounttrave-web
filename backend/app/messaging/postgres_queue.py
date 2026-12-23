import threading
import time
from typing import Any

from sqlalchemy import event, text
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.messaging.base import Message, QueueStats
from app.models import Job

_CLAIM = text("""
    UPDATE jobs SET locked_until = now() + make_interval(secs => :vis), attempts = attempts + 1
    WHERE id IN (
        SELECT id FROM jobs
        WHERE status = 'queued' AND run_after <= now()
          AND (locked_until IS NULL OR locked_until < now())
        ORDER BY id
        FOR UPDATE SKIP LOCKED
        LIMIT :n
    )
    RETURNING id, topic, payload, attempts
""")


_STATS = text("""
    SELECT count(*) FILTER (WHERE status = 'queued') AS waiting,
           count(*) FILTER (WHERE status = 'dead') AS dead,
           extract(epoch FROM now() - min(run_after) FILTER (WHERE status = 'queued' AND run_after <= now())) AS oldest
    FROM jobs
""")


class PostgresQueue:
    name = "postgres"
    transactional = True

    def __init__(self, visibility_timeout_s: int = 30, max_attempts: int = 5) -> None:
        self.visibility = visibility_timeout_s
        self.max_attempts = max_attempts
        self._published = threading.Event()   # set when this process commits a new job

    def wait_for_publish(self, timeout: float) -> bool:
        """Sleep without touching the database until this process publishes a job, or timeout."""
        return self._published.wait(timeout)

    def wake(self) -> None:
        self._published.set()

    def publish(self, topic: str, body: dict[str, Any], session: Session | None = None) -> None:
        if session is not None:          # joins the caller's transaction; committed with the booking
            session.add(Job(topic=topic, payload=body))
            event.listen(session, "after_commit", lambda _: self.wake(), once=True)
            return
        with SessionLocal.begin() as s:
            s.add(Job(topic=topic, payload=body))
        self.wake()

    def receive(self, max_messages: int = 10, wait_seconds: int = 10) -> list[Message]:
        # Short poll with a capped wait: cheap on serverless Postgres, and the worker backs off when idle.
        self._published.clear()   # before the query, so a publish that lands after it still wakes us
        deadline = time.monotonic() + wait_seconds
        while True:
            with SessionLocal.begin() as s:
                rows = s.execute(_CLAIM, {"vis": self.visibility, "n": max_messages}).all()
            if rows or time.monotonic() >= deadline:
                return [Message(id=str(r.id), topic=r.topic, body=r.payload, attempts=r.attempts, receipt=r.id)
                        for r in rows]
            time.sleep(min(1.0, max(0.0, deadline - time.monotonic())))

    def ack(self, message: Message) -> None:
        with SessionLocal.begin() as s:
            s.execute(text("DELETE FROM jobs WHERE id = :id"), {"id": message.receipt})

    def retry(self, message: Message, delay_seconds: int, error: str) -> None:
        dead = message.attempts >= self.max_attempts   # dead-letter: kept in the table for inspection
        with SessionLocal.begin() as s:
            s.execute(
                text("""UPDATE jobs SET status = :st, locked_until = NULL, last_error = :err,
                        run_after = now() + make_interval(secs => :d) WHERE id = :id"""),
                {"st": "dead" if dead else "queued", "err": error[:2000], "d": delay_seconds, "id": message.receipt},
            )

    def ping(self) -> bool:
        with SessionLocal() as s:
            s.execute(text("SELECT 1 FROM jobs LIMIT 1"))
        return True

    def stats(self) -> QueueStats:
        with SessionLocal() as s:
            r = s.execute(_STATS).one()
        return QueueStats(waiting=r.waiting, dead=r.dead,
                          oldest_waiting_s=None if r.oldest is None else float(r.oldest))
