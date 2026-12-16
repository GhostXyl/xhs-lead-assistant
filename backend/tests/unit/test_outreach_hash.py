from uuid import uuid4

from app.services.outreach.service import compute_content_hash


def test_content_hash_binds_all_approval_fields():
    point = uuid4()
    original = compute_content_hash("Subject", "Body", point, "requested_followup")

    assert original != compute_content_hash("Changed", "Body", point, "requested_followup")
    assert original != compute_content_hash("Subject", "Changed", point, "requested_followup")
    assert original != compute_content_hash("Subject", "Body", uuid4(), "requested_followup")
    assert original != compute_content_hash("Subject", "Body", point, "marketing_updates")
