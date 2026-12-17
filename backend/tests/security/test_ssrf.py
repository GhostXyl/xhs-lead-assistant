import pytest

from app.connectors.security import validate_evidence_url
from app.errors import DomainError


@pytest.mark.parametrize(
    "url",
    [
        "http://example.com/evidence",
        "https://127.0.0.1/admin",
        "https://169.254.169.254/latest",
        "https://localhost/internal",
        "https://user:password@example.com/private",
    ],
)
def test_ssrf_rejects_unsafe_targets(url):
    with pytest.raises(DomainError) as error:
        validate_evidence_url(url, {"example.com", "localhost"})

    assert error.value.code == "SSRF_BLOCKED"
