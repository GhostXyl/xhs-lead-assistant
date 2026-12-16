import pytest

from app.errors import DomainError
from app.models import Lead
from app.services.prospecting.service import transition_lead_state


def test_invalid_lead_transition_is_rejected_without_state_change():
    lead = Lead(status="disqualified")

    with pytest.raises(DomainError) as error:
        transition_lead_state(lead, "confirm", "重新确认")

    assert error.value.code == "INVALID_STATE_TRANSITION"
    assert lead.status == "disqualified"


def test_disqualify_requires_reason():
    lead = Lead(status="candidate")

    with pytest.raises(DomainError):
        transition_lead_state(lead, "disqualify", " ")

    assert lead.status == "candidate"
