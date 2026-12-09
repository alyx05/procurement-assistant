from fastapi import FastAPI, HTTPException

app = FastAPI(title="Budget Service")

# In-memory for now, same approach as Supplier. Postgres comes later.
DEPARTMENTS = {
    "dubai-office": {"department": "dubai-office", "budget": 100000, "spent": 20000},
    "engineering": {"department": "engineering", "budget": 250000, "spent": 240000},
    "marketing": {"department": "marketing", "budget": 50000, "spent": 10000},
}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/budgets/{department}")
def get_budget(department: str):
    d = DEPARTMENTS.get(department)
    if not d:
        raise HTTPException(404, "Department not found")
    return {**d, "remaining": d["budget"] - d["spent"]}


@app.post("/budgets/{department}/check")
def check_budget(department: str, amount: float):
    d = DEPARTMENTS.get(department)
    if not d:
        raise HTTPException(404, "Department not found")
    remaining = d["budget"] - d["spent"]
    return {
        "department": department,
        "amount": amount,
        "remaining": remaining,
        "approved": amount <= remaining,
    }