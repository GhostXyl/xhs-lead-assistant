from app.models import ContactPoint


def test_imported_public_contacts_remain_blocked(db, source, admin_user):
    from app.services.companies.service import resolve_company
    from app.services.inbound.service import create_imported_contact
    from tests.integration.test_company_resolution import evidence

    company = resolve_company(
        db,
        {"legal_name": "公开联系人企业", "country_code": "CN"},
        source,
        None,
        evidence(db, source),
        admin_user.id,
    ).company
    contact = create_imported_contact(db, company, "公开联系人", "public@example.invalid", source, admin_user.id)

    point = db.query(ContactPoint).filter_by(contact_id=contact.id).one()
    assert point.outreach_eligibility == "blocked_pending_review"
