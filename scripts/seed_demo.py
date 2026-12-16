from app.bootstrap import seed_demo_data
from app.db import SessionLocal


with SessionLocal() as db:
    result = seed_demo_data(db)
    print(f"Demo data ready: organization={result['organization_id']}")
