"""Queue abstraction. The API and worker only depend on this interface, never on a vendor SDK.

Backends:
  sqs       AWS SQS / LocalStack. Publish happens after the DB commit; a reconciler re-publishes
            anything left PENDING, so a lost publish only delays confirmation.
  postgres  A `jobs` table read with FOR UPDATE SKIP LOCKED. The job is inserted in the same
            transaction as the booking (transactional outbox), so a booking can never miss its event.
            Costs nothing extra on Neon/Supabase free tiers.
"""
from dataclasses import dataclass, field
from typing import Any, Protocol

from sqlalchemy.orm import Session

BOOKING_CREATED = "booking.created"


@dataclass
class QueueStats:
    waiting: int                          # not processed yet, including in-flight
    dead: int | None = None               # dead-lettered; None when this backend can't tell
    oldest_waiting_s: float | None = None  # how long the oldest due message has been waiting


@dataclass
class Message:
    id: str
    topic: str
    body: dict[str, Any]
    attempts: int = 1
    receipt: Any = field(default=None, repr=False)


class MessageQueue(Protocol):
    name: str
    # True when publish() joins the caller's DB transaction (outbox semantics).
    transactional: bool

    def publish(self, topic: str, body: dict[str, Any], session: Session | None = None) -> None: ...

    def receive(self, max_messages: int = 10, wait_seconds: int = 10) -> list[Message]: ...

    def ack(self, message: Message) -> None: ...

    def retry(self, message: Message, delay_seconds: int, error: str) -> None: ...

    def ping(self) -> bool: ...

    def stats(self) -> QueueStats: ...
