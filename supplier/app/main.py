from fastapi import FastAPI, HTTPException

app = FastAPI(title="Supplier Service")

# Replace with Postgres + SQLAlchemy once the flow works end to end
SUPPLIERS = {
    1: {"id": 1, "name": "TechSource LLC", "risk": "low", "blocked": False},
    2: {"id": 2, "name": "QuickParts FZE", "risk": "high", "blocked": True},
}

@app.get("/health")
def health():
    return {"status": "ok"}

@app.get("/suppliers/{supplier_id}")
def get_supplier(supplier_id: int):
    s = SUPPLIERS.get(supplier_id)
    if not s:
        raise HTTPException(404, "Supplier not found")
    return s