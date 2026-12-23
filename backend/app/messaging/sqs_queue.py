import json
from typing import Any

import boto3
from botocore.config import Config
from sqlalchemy.orm import Session

from app.messaging.base import Message, QueueStats


class SqsQueue:
    name = "sqs"
    transactional = False

    def __init__(self, queue_url: str, region: str, endpoint_url: str | None = None) -> None:
        self.queue_url = queue_url
        self.client = boto3.client(
            "sqs", region_name=region, endpoint_url=endpoint_url,
            config=Config(retries={"max_attempts": 3, "mode": "standard"}, connect_timeout=3, read_timeout=25),
        )

    def publish(self, topic: str, body: dict[str, Any], session: Session | None = None) -> None:
        self.client.send_message(
            QueueUrl=self.queue_url,
            MessageBody=json.dumps(body),
            MessageAttributes={"topic": {"DataType": "String", "StringValue": topic}},
        )

    def receive(self, max_messages: int = 10, wait_seconds: int = 10) -> list[Message]:
        resp = self.client.receive_message(
            QueueUrl=self.queue_url, MaxNumberOfMessages=min(max_messages, 10), WaitTimeSeconds=min(wait_seconds, 20),
            MessageAttributeNames=["All"], MessageSystemAttributeNames=["ApproximateReceiveCount"],
        )
        out = []
        for m in resp.get("Messages", []):
            topic = m.get("MessageAttributes", {}).get("topic", {}).get("StringValue", "")
            out.append(Message(
                id=m["MessageId"], topic=topic, body=json.loads(m["Body"]),
                attempts=int(m.get("Attributes", {}).get("ApproximateReceiveCount", 1)), receipt=m["ReceiptHandle"],
            ))
        return out

    def ack(self, message: Message) -> None:
        self.client.delete_message(QueueUrl=self.queue_url, ReceiptHandle=message.receipt)

    def retry(self, message: Message, delay_seconds: int, error: str) -> None:
        # Make it visible again after the backoff. The queue's redrive policy moves it to the DLQ
        # after maxReceiveCount attempts (see scripts/localstack-init.sh / Terraform later).
        self.client.change_message_visibility(
            QueueUrl=self.queue_url, ReceiptHandle=message.receipt, VisibilityTimeout=min(delay_seconds, 43200)
        )

    def ping(self) -> bool:
        self.client.get_queue_attributes(QueueUrl=self.queue_url, AttributeNames=["QueueArn"])
        return True

    def stats(self) -> QueueStats:
        names = ["ApproximateNumberOfMessages", "ApproximateNumberOfMessagesNotVisible"]
        attrs = self.client.get_queue_attributes(QueueUrl=self.queue_url, AttributeNames=names)["Attributes"]
        return QueueStats(waiting=sum(int(attrs.get(n, 0)) for n in names))
