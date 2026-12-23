"""Booking notification worker: `python -m app.worker`.

For each booking.created event it "renders the itinerary PDF and sends the email" (simulated for now),
then marks the booking CONFIRMED. Processing is idempotent, so at-least-once delivery is safe.
Failures are retried with exponential backoff; after QUEUE_MAX_ATTEMPTS they go to the dead-letter
queue (SQS redrive policy, or status='dead' in the jobs table).
"""
import logging
import random
import signal
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Literal

from sqlalchemy import select

from app.config import get_settings
from app.db import SessionLocal
from app.logging_setup import setup_logging
from app.messaging import BOOKING_CREATED, Message, MessageQueue, get_queue
from app.messaging.postgres_queue import PostgresQueue
from app.models import Booking
from app.services.bookings import confirm_booking

log = logging.getLogger("mounttrave.worker")


class Worker:
    def __init__(self, queue: MessageQueue | None = None, embedded: bool = False) -> None:
        self.settings = get_settings()
        self.queue = queue or get_queue()
        self._stop = threading.Event()
        self._last_reconcile = 0.0
        self.state: Literal["starting", "polling", "idle", "failing", "stopped"] = "starting"  # read by /status
        # Only safe when the API publishes from this same process: a separate worker can't hear it.
        self._can_go_quiet = embedded and isinstance(self.queue, PostgresQueue)

    # ---- message handling -------------------------------------------------
    def handle(self, msg: Message) -> None:
        if msg.topic not in (BOOKING_CREATED, ""):
            log.warning("unknown topic, dropping", extra={"topic": msg.topic, "message_id": msg.id})
            self.queue.ack(msg)
            return
        booking_id = msg.body.get("booking_id")
        start = time.perf_counter()
        try:
            if random.random() < self.settings.worker_failure_rate:
                raise RuntimeError("injected failure (WORKER_FAILURE_RATE)")
            self._render_and_notify(booking_id)
            with SessionLocal() as db:
                outcome = confirm_booking(db, booking_id)
            self.queue.ack(msg)
            log.info("booking processed", extra={"booking_id": booking_id, "outcome": outcome,
                                                 "attempt": msg.attempts,
                                                 "ms": round((time.perf_counter() - start) * 1000, 1)})
        except Exception as e:  # noqa: BLE001
            delay = min(2 ** msg.attempts, 300)
            log.warning("booking processing failed", extra={"booking_id": booking_id, "attempt": msg.attempts,
                                                            "retry_in_s": delay, "error": str(e)})
            self.queue.retry(msg, delay, repr(e))

    def _render_and_notify(self, booking_id: str) -> None:
        # Placeholder for the itinerary PDF + transactional email (e.g. Resend/Brevo free tier).
        if self.settings.confirm_delay_s:
            time.sleep(self.settings.confirm_delay_s)

    # ---- safety net for non-transactional queues ---------------------------
    def reconcile(self) -> int:
        """Re-publish bookings stuck in PENDING (e.g. the API crashed between commit and publish)."""
        if self.queue.transactional:
            return 0
        cutoff = datetime.now(timezone.utc) - timedelta(seconds=self.settings.reconcile_after_s)
        with SessionLocal() as db:
            ids = list(db.scalars(select(Booking.id).where(Booking.status == "PENDING", Booking.created_at < cutoff)
                                  .order_by(Booking.created_at).limit(100)))
        for bid in ids:
            self.queue.publish(BOOKING_CREATED, {"booking_id": bid})
        if ids:
            log.info("reconciler re-published stale bookings", extra={"count": len(ids)})
        return len(ids)

    # ---- main loop ----------------------------------------------------------
    def run_once(self, wait_seconds: int | None = None) -> int:
        msgs = self.queue.receive(10, self.settings.worker_poll_wait_s if wait_seconds is None else wait_seconds)
        if msgs:
            with ThreadPoolExecutor(max_workers=self.settings.worker_concurrency) as pool:
                list(pool.map(self.handle, msgs))
        return len(msgs)

    def run(self) -> None:
        log.info("worker started", extra={"queue": self.queue.name})
        idle = 0
        last_job = time.monotonic()
        while not self._stop.is_set():
            try:
                if time.monotonic() - self._last_reconcile > self.settings.reconcile_after_s:
                    self._last_reconcile = time.monotonic()
                    self.reconcile()
                n = self.run_once()
                self.state = "polling"
                idle = 0 if n else idle + 1
                if n:
                    last_job = time.monotonic()
                elif self._can_go_quiet and time.monotonic() - last_job > self.settings.worker_quiet_after_s:
                    self.state = "idle"   # healthy: asleep until the next booking
                    if self.queue.wait_for_publish(self.settings.worker_quiet_poll_s):
                        last_job = time.monotonic()
            except Exception:  # noqa: BLE001 - keep the loop alive through DB/queue blips
                self.state = "failing"
                log.exception("worker loop error")
                idle += 1
                self._stop.wait(min(2 ** idle, 30))
        self.state = "stopped"
        log.info("worker stopped")

    def stop(self, *_: object) -> None:
        self._stop.set()
        if self._can_go_quiet:
            self.queue.wake()


def main() -> None:
    setup_logging(get_settings().log_level)
    worker = Worker()
    signal.signal(signal.SIGTERM, worker.stop)
    signal.signal(signal.SIGINT, worker.stop)
    worker.run()


if __name__ == "__main__":
    main()
