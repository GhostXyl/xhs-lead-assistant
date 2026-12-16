from app.bootstrap import seed_demo_data
from app.models import DataSource, Organization, User


def test_seed_demo_is_idempotent(db):
    first = seed_demo_data(db)
    second = seed_demo_data(db)

    assert first["organization_id"] == second["organization_id"]
    assert db.query(Organization).count() == 1
    assert db.query(User).count() == 5
    assert db.query(DataSource).count() == 1
