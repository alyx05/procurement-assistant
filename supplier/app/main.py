from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy.orm import Session

from .db import Base, SessionLocal, engine
from .models import Supplier
from .seed import seed

from .logging_setup import add_tracing

@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed(db)
    yield


app = FastAPI(title="Supplier Service", lifespan=lifespan)
add_tracing(app, "supplier")

def get_db():
    with SessionLocal() as db:
        yield db


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/suppliers/{supplier_id}")
def get_supplier(supplier_id: int, db: Session = Depends(get_db)):
    s = db.get(Supplier, supplier_id)
    if not s:
        raise HTTPException(404, "Supplier not found")
    # Same response shape as before, so Order doesn't need any changes
    return {"id": s.id, "name": s.name, "risk": s.risk, "blocked": s.blocked}