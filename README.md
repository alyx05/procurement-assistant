# procurement-assistant

A multi-service procurement system: three FastAPI microservices, each with
its own Postgres database, running in Docker Compose.

# architecture

```mermaid
flowchart LR
    Client --> Order
    Order -->|REST| Supplier
    Order -->|REST| Budget
    Order --- OrderDB[(order-db)]
    Supplier --- SupplierDB[(supplier-db)]
    Budget --- BudgetDB[(budget-db)]
```

# services

| Service  | Port | Responsibility                          |
|----------|------|-----------------------------------------|
| Supplier | 8001 | Supplier lookup, risk rating, blocklist |
| Budget   | 8002 | Department budgets and spend checks     |
| Order    | 8003 | Creates and tracks purchase requests    |

# run-it

```bash
docker compose up --build
```

Then open the Order API docs at `http://localhost:8003/docs`
(in Codespaces, use the forwarded URL for port 8003).

# design-decisions

- **One database per service:** each service owns its data, so they can
  change and scale independently. The cost is no cross-service joins or
  transactions, so Order must call the other services over the network.