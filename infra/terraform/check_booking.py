"""Makes one booking, then follows it. tf.sh runs this inside the API container.

confirmed:   wait until the worker has confirmed it.
dead-letter: wait until SQS has moved its message to the dead-letter queue.
"""
import json
import os
import sys
import time
import urllib.request
import uuid

import boto3

API = "http://localhost:8000/api/v1"
QUEUE = os.environ["QUEUE_URL"]


TOKEN = None


def call(path, body=None):
    headers = {"Content-Type": "application/json", "Idempotency-Key": str(uuid.uuid4())}
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    data = json.dumps(body).encode() if body else None
    with urllib.request.urlopen(urllib.request.Request(API + path, data, headers), timeout=10) as r:
        return json.load(r)


def wait_for(done, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if done():
            return
        time.sleep(1)
    sys.exit(f"FAILED: nothing after {seconds} s. See: docker compose -p mounttrave logs worker")


sqs = boto3.client("sqs", region_name=os.environ["AWS_REGION"], endpoint_url=os.environ["AWS_ENDPOINT_URL"])
print("Queue:", QUEUE)

account = {"name": "Terraform Test", "email": f"tf-{uuid.uuid4().hex}@example.com", "password": uuid.uuid4().hex}
TOKEN = call("/auth/register", account)["access_token"]
slug, departure = next((t["slug"], d["id"]) for t in call("/treks")["items"] for d in t["departures"] if d["seats_left"])
booking = call("/bookings", {"journey_slug": slug, "departure_id": departure, "guests": 1, "lead_name": "Terraform Test",
                             "email": "test@example.com", "phone": "+91 98765 43210"})["id"]
start = time.monotonic()
print("Booking:", booking, "PENDING")

if sys.argv[1] == "confirmed":
    wait_for(lambda: call(f"/bookings/{booking}")["status"] == "CONFIRMED", 30)
    print(f"Booking: {booking} CONFIRMED after {time.monotonic() - start:.0f} s")
else:
    def in_dead_letter_queue():
        found = sqs.receive_message(QueueUrl=f"{QUEUE}-dlq", MaxNumberOfMessages=10, VisibilityTimeout=1, WaitTimeSeconds=1)
        return any(json.loads(m["Body"]).get("booking_id") == booking for m in found.get("Messages", []))

    wait_for(in_dead_letter_queue, 180)
    print(f"Its message is in the dead-letter queue after {time.monotonic() - start:.0f} s and 5 failed attempts")
    print("The booking itself is safe in the database. Once the worker is repaired, it is published again and confirmed.")
