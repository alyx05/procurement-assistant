import contextvars
import json
import logging
import os
import time

import httpx
import redis

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")
ORDER_URL = os.getenv("ORDER_URL", "http://localhost:8003")
STREAM = "orders.events"
GROUP = "approvers"
CONSUMER = os.getenv("CONSUMER_NAME", "worker-1")
APPROVAL_LIMIT = 60000  # above this, a human has to look at it

trace_id_var = contextvars.ContextVar("trace_id", default="-")


class JsonFormatter(logging.Formatter):
    def format(self, record):
        entry = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"),
            "level": record.levelname,
            "service": "worker",
            "trace_id": trace_id_var.get(),
            "msg": record.getMessage(),
        }
        entry.update(getattr(record, "fields", {}))
        return json.dumps(entry)


log = logging.getLogger("worker")
_handler = logging.StreamHandler()
_handler.setFormatter(JsonFormatter())
log.addHandler(_handler)
log.setLevel(logging.INFO)
log.propagate = False


def handle(fields: dict) -> None:
    trace_id = fields.get("trace_id", "-")
    trace_id_var.set(trace_id)
    order_id = fields["order_id"]
    total = float(fields["total"])

    decision = "approved" if total <= APPROVAL_LIMIT else "needs_review"

    resp = httpx.patch(
        f"{ORDER_URL}/orders/{order_id}/status",
        json={"status": decision},
        headers={"X-Trace-ID": trace_id},
        timeout=3.0,
    )
    if resp.status_code == 404:
        # Retrying will never fix a missing order, so log it and move on
        log.error("order not found", extra={"fields": {"order_id": order_id}})
        return
    resp.raise_for_status()
    log.info("decision made", extra={"fields": {"order_id": order_id, "decision": decision}})


def main() -> None:
    r = redis.Redis.from_url(
        REDIS_URL, decode_responses=True, socket_timeout=15, socket_connect_timeout=5
    )

    while True:
        try:
            try:
                r.xgroup_create(STREAM, GROUP, id="0", mkstream=True)
            except redis.ResponseError as e:
                if "BUSYGROUP" not in str(e):
                    raise  # BUSYGROUP just means the group already exists
            log.info("worker started")

            while True:
                # "0" = my delivered-but-unacknowledged messages (retries after a crash)
                # ">" = brand new messages, waiting up to 5 seconds
                for start, block in (("0", None), (">", 5000)):
                    resp = r.xreadgroup(
                        GROUP, CONSUMER, {STREAM: start}, count=10, block=block
                    )
                    for _stream, messages in resp or []:
                        for msg_id, fields in messages:
                            try:
                                handle(fields)
                                r.xack(STREAM, GROUP, msg_id)  # only after success
                            except Exception as e:
                                log.warning(
                                    "processing failed, will retry",
                                    extra={"fields": {"msg_id": msg_id, "error": type(e).__name__}},
                                )
                                time.sleep(2)
        except (redis.ConnectionError, redis.TimeoutError):
            log.warning("redis unavailable, retrying")
            time.sleep(2)


if __name__ == "__main__":
    main()