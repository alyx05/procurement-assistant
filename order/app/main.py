import os
import uuid

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI(title="Order Service")

# Defaults work for running locally; Docker Compose overrides them.
SUPPLIER_URL = os.getenv("SUPPLIER_URL", "http://localhost:8001")
BUDGET_URL = os.getenv("BUDGET_URL", "http://localhost:8002")

ORDERS = {}  # in-memory for now, Postgres later


class OrderRequest(BaseModel):
    supplier_id: int
    department: str
    item: str
    quantity: int
    unit_price: float


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/orders", status_code=201)
def create_order(req: OrderRequest):
    total = req.quantity * req.unit_price

    try:
        with httpx.Client(timeout=5.0) as client:
            # 1. Check the supplier
            s = client.get(f"{SUPPLIER_URL}/suppliers/{req.supplier_id}")
            if s.status_code == 404:
                raise HTTPException(400, "Unknown supplier")
            s.raise_for_status()
            supplier = s.json()
            if supplier["blocked"]:
                raise HTTPException(422, f"Supplier {supplier['name']} is blocked")

            # 2. Check the budget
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
        # Crude on purpose. Week 2 replaces this with retries and a circuit breaker.
        raise HTTPException(503, f"Dependency unavailable: {type(e).__name__}")

    order_id = str(uuid.uuid4())
    order = {
        "id": order_id,
        "supplier": supplier["name"],
        "department": req.department,
        "item": req.item,
        "quantity": req.quantity,
        "total": total,
        "status": "created",
    }
    ORDERS[order_id] = order
    return order


@app.get("/orders/{order_id}")
def get_order(order_id: str):
    o = ORDERS.get(order_id)
    if not o:
        raise HTTPException(404, "Order not found")
    return o