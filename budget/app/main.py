from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy.orm import Session

from .db import Base, SessionLocal, engine
from .models import Department
from .seed import seed

from .logging_setup import add_tracing

@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed(db)
    yield


app = FastAPI(title="Budget Service", lifespan=lifespan)
add_tracing(app, "budget")

def get_db():
    with SessionLocal() as db:
        yield db


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/budgets/{department}")
def get_budget(department: str, db: Session = Depends(get_db)):
    d = db.get(Department, department)
    if not d:
        raise HTTPException(404, "Department not found")
    budget, spent = float(d.budget), float(d.spent)
    return {
        "department": d.name,
        "budget": budget,
        "spent": spent,
        "remaining": budget - spent,
    }


@app.post("/budgets/{department}/check")
def check_budget(department: str, amount: float, db: Session = Depends(get_db)):
    d = db.get(Department, department)
    if not d:
        raise HTTPException(404, "Department not found")
    remaining = float(d.budget) - float(d.spent)
    return {
        "department": department,
        "amount": amount,
        "remaining": remaining,
        "approved": amount <= remaining,
    }