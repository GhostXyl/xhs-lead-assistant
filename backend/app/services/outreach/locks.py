from sqlalchemy import text


def acquire_send_locks(db, org_id, lead_id, contact_point_id) -> list[str]:
    if db.bind.dialect.name != "postgresql":
        return []
    keys = [f"org-rate:{org_id}", f"lead:{lead_id}", f"contact:{contact_point_id}"]
    for key in keys:
        db.execute(text("SELECT pg_advisory_lock(hashtextextended(:key, 0))"), {"key": key})
    return keys


def lock_lead_for_update(db, lead_id) -> None:
    if db.bind.dialect.name == "postgresql":
        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
            {"key": f"lead:{lead_id}"},
        )


def release_send_locks(db, keys: list[str]) -> None:
    if db.bind.dialect.name != "postgresql":
        return
    for key in reversed(keys):
        db.execute(text("SELECT pg_advisory_unlock(hashtextextended(:key, 0))"), {"key": key})


def lock_contact_for_suppression(db, contact_point_id) -> None:
    if db.bind.dialect.name == "postgresql":
        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
            {"key": f"contact:{contact_point_id}"},
        )
