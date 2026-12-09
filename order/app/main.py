import os
import uuid
from contextlib import asynccontextmanager

import httpx
from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .db import Base, SessionLocal, engine
from .models import Order

from .logging_setup import add_tracing, trace_id_var

SUPPLIER_URL = os.getenv("SUPPLIER_URL", "http://localhost:8001")
BUDGET_URL = os.getenv("BUDGET_URL", "http://localhost:8002")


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
def create_order(req: OrderRequest, db: Session = Depends(get_db)):
    total = req.quantity * req.unit_price

    try:
        with httpx.Client(timeout=5.0, headers={"X-Trace-ID": trace_id_var.get()}) as client:
            s = client.get(f"{SUPPLIER_URL}/suppliers/{req.supplier_id}")
            if s.status_code == 404:
                raise HTTPException(400, "Unknown supplier")
            s.raise_for_status()
            supplier = s.json()
            if supplier["blocked"]:
                raise HTTPException(422, f"Supplier {supplier['name']} is blocked")

            b = client.post(
                f"{BUDGET_URL}/budgets/{req.department}/check",
                params={"amount": total},
            )
            if b.status_code == 404:
                raise HTTPException(400, "Unknown department")
            b.raise_for_status()
            budget = b.json()
            if not budget["approved"]:
                raise HTTPException(
                    422,
                    f"Over budget: needs {total}, only {budget['remaining']} remaining",
                )
    except httpx.RequestError as e:
        raise HTTPException(503, f"Dependency unavailable: {type(e).__name__}")

    order = Order(
        id=str(uuid.uuid4()),
        supplier=supplier["name"],
        department=req.department,
        item=req.item,
        quantity=req.quantity,
        total=total,
        status="created",
    )
    db.add(order)
    db.commit()
    db.refresh(order)
    logger.info("order created", extra={"fields": {"order_id": order.id, "total": total}})
    return order_to_dict(order)


@app.get("/orders/{order_id}")
def get_order(order_id: str, db: Session = Depends(get_db)):
    o = db.get(Order, order_id)
    if not o:
        raise HTTPException(404, "Order not found")
    return order_to_dict(o)