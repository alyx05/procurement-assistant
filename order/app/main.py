import uuid
import redis

from contextlib import asynccontextmanager
from .events import publish_order_created

from fastapi import Depends, FastAPI, HTTPException, Header
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from .db import Base, SessionLocal, engine
from .models import Order
from typing import Literal

from .logging_setup import add_tracing, trace_id_var
from .clients import DependencyError, check_budget, get_supplier

@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield

app = FastAPI(title="Order Service", lifespan=lifespan)
logger = add_tracing(app, "order")

def get_db():
    with SessionLocal() as db:
        yield db

class OrderRequest(BaseModel):
    supplier_id: int
    department: str
    item: str
    quantity: int
    unit_price: float

class StatusUpdate(BaseModel):
    status: Literal["approved", "needs_review", "rejected"]

def order_to_dict(o: Order) -> dict:
    # Same response shape as before
    return {
        "id": o.id,
        "supplier": o.supplier,
        "department": o.department,
        "item": o.item,
        "quantity": o.quantity,
        "total": float(o.total),
        "status": o.status,
    }

@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/orders", status_code=201)
def create_order(
    req: OrderRequest,
    db: Session = Depends(get_db),
    idempotency_key: str | None = Header(default=None),
):
    if idempotency_key:
        existing = (
            db.query(Order).filter(Order.idempotency_key == idempotency_key).first()
        )
        if existing:
            logger.info(
                "idempotent replay",
                extra={"fields": {"order_id": existing.id, "key": idempotency_key}},
            )
            return order_to_dict(existing)
        
    total = req.quantity * req.unit_price

    try:
        s = get_supplier(req.supplier_id)
        if s.status_code == 404:
            raise HTTPException(400, "Unknown supplier")
        supplier = s.json()
        if supplier["blocked"]:
            raise HTTPException(422, f"Supplier {supplier['name']} is blocked")

        b = check_budget(req.department, total)
        if b.status_code == 404:
            raise HTTPException(400, "Unknown department")
        budget = b.json()
        if not budget["approved"]:
            raise HTTPException(
                422,
                f"Over budget: needs {total}, only {budget['remaining']} remaining",
            )
    except DependencyError as e:
        logger.warning("dependency unavailable", extra={"fields": {"error": str(e)}})
        raise HTTPException(503, f"Dependency unavailable: {e}")

    order = Order(
        id=str(uuid.uuid4()),
        supplier=supplier["name"],
        department=req.department,
        item=req.item,
        quantity=req.quantity,
        total=total,
        status="pending",
        idempotency_key=idempotency_key,
    )
    db.add(order)
    try:
        db.commit()
    except IntegrityError:
        # Two identical requests raced past the check above; the unique
        # constraint let only one win. Return the winner.
        db.rollback()
        existing = (
            db.query(Order).filter(Order.idempotency_key == idempotency_key).first()
        )
        if existing:
            return order_to_dict(existing)
        raise
    db.refresh(order)
    try:
        publish_order_created(order.id, total)
    except redis.RedisError as e:
        # The order is saved but the event was not sent. See the note below.
        logger.warning(
            "event publish failed",
            extra={"fields": {"order_id": order.id, "error": type(e).__name__}},
        )
    logger.info("order created", extra={"fields": {"order_id": order.id, "total": total}})
    return order_to_dict(order)

@app.get("/orders/{order_id}")
def get_order(order_id: str, db: Session = Depends(get_db)):
    o = db.get(Order, order_id)
    if not o:
        raise HTTPException(404, "Order not found")
    return order_to_dict(o)

@app.patch("/orders/{order_id}/status")
def update_status(order_id: str, body: StatusUpdate, db: Session = Depends(get_db)):
    o = db.get(Order, order_id)
    if not o:
        raise HTTPException(404, "Order not found")
    o.status = body.status
    db.commit()
    db.refresh(o)
    logger.info(
        "status updated", extra={"fields": {"order_id": o.id, "status": o.status}}
    )
    return order_to_dict(o)