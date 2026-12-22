from functools import lru_cache

from app.config import get_settings
from app.messaging.base import BOOKING_CREATED, Message, MessageQueue

__all__ = ["BOOKING_CREATED", "Message", "MessageQueue", "get_queue"]


@lru_cache
def get_queue() -> MessageQueue:
    s = get_settings()
    if s.queue_kind == "sqs":
        if not s.queue_url:
            raise RuntimeError("QUEUE_BACKEND=sqs needs QUEUE_URL (the SQS queue URL)")
        from app.messaging.sqs_queue import SqsQueue
        return SqsQueue(s.queue_url, s.aws_region, s.aws_endpoint_url)
    from app.messaging.postgres_queue import PostgresQueue
    return PostgresQueue(s.queue_visibility_timeout_s, s.queue_max_attempts)
