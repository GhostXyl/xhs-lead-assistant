from app.security import generate_token, hash_password, token_digest, verify_password


def test_password_hash_uses_dedicated_one_way_hash():
    encoded = hash_password("correct horse battery staple")

    assert encoded != "correct horse battery staple"
    assert encoded.startswith("$argon2")
    assert verify_password("correct horse battery staple", encoded)
    assert not verify_password("wrong password", encoded)


def test_generated_session_credentials_store_only_digest():
    token, digest = generate_token()

    assert len(token) >= 40
    assert digest != token
    assert digest == token_digest(token)
    assert len(digest) == 64
