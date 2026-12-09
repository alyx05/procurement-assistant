from .models import Department

# (name, budget, spent). The first three match what you tested before.
DEPARTMENTS = [
    ("dubai-office", 100000, 20000),
    ("engineering", 250000, 240000),
    ("marketing", 50000, 10000),
    ("operations", 150000, 60000),
    ("hr", 40000, 5000),
]


def seed(db):
    if db.query(Department).count() > 0:
        return
    db.add_all(Department(name=n, budget=b, spent=s) for n, b, s in DEPARTMENTS)
    db.commit()