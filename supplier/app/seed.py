from .models import Supplier

# (id, name, risk, blocked). IDs 1 and 2 match what you tested before.
SUPPLIERS = [
    (1, "TechSource LLC", "low", False),
    (2, "QuickParts FZE", "high", True),
    (3, "Gulf Office Supplies", "low", False),
    (4, "Emirates IT Solutions", "low", False),
    (5, "Desert Hardware Trading", "medium", False),
    (6, "Al Noor Electronics", "medium", False),
    (7, "Pearl Logistics", "low", False),
    (8, "Falcon Networks", "low", False),
    (9, "Oasis Furniture", "medium", False),
    (10, "Sahara Printing Co", "low", False),
    (11, "Skyline Devices", "high", False),
    (12, "Marina Tech Distribution", "low", False),
    (13, "Zenith Components", "high", True),
    (14, "BlueWave Systems", "low", False),
    (15, "Horizon Stationery", "low", False),
    (16, "Crescent Cables", "medium", False),
    (17, "Summit Computing", "low", False),
    (18, "Nomad Supplies", "high", False),
    (19, "Atlas Equipment", "medium", False),
    (20, "Prime Peripherals", "low", False),
]


def seed(db):
    # Only seed an empty table, so restarts don't duplicate or overwrite data
    if db.query(Supplier).count() > 0:
        return
    db.add_all(
        Supplier(id=i, name=n, risk=r, blocked=b) for i, n, r, b in SUPPLIERS
    )
    db.commit()