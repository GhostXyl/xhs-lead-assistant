from app.security import (
    contact_value_hash,
    decrypt_contact_value,
    encrypt_contact_value,
    normalize_email,
    normalize_phone,
)


def test_contact_normalization_and_hash_are_stable():
    assert normalize_email(" Prospect@Example.INVALID ") == "prospect@example.invalid"
    assert normalize_phone(" +86 138-0013-8000 ") == "+8613800138000"
    assert contact_value_hash("email", normalize_email("PROSPECT@example.invalid")) == contact_value_hash(
        "email", "prospect@example.invalid"
    )


def test_contact_value_ciphertext_does_not_contain_plaintext():
    ciphertext = encrypt_contact_value("prospect@example.invalid")

    assert "prospect@example.invalid" not in ciphertext
    assert decrypt_contact_value(ciphertext) == "prospect@example.invalid"
