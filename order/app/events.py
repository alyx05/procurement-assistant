import os

import redis

from .logging_setup import trace_id_var

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")
STREAM = "orders.events"

# Short timeouts so a dead Redis can't hang order creation
_redis = redis.Redis.from_url(
    REDIS_URL, socket_connect_timeout=1, socket_timeout=1, decode_responses=True
)


def publish_order_created(order_id: str, total: float) -> None:
    _redis.xadd(
        STREAM,
        {
            "type": "order.created",
            "order_id": order_id,
            "total": str(total),
            "trace_id": trace_id_var.get(),
        },
    )