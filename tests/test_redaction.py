from codex_session.redaction import redact_mapping, redact_text


def test_redact_text_masks_api_keys_and_authorization_values() -> None:
    text = "Authorization: Bearer abcdef1234567890 and key sk-test-secret1234567890"

    redacted = redact_text(text)

    assert "abcdef1234567890" not in redacted
    assert "sk-test-secret1234567890" not in redacted
    assert "[REDACTED]" in redacted


def test_redact_mapping_masks_sensitive_key_values_recursively() -> None:
    payload = {
        "safe": "visible",
        "api_key": "sk-test-secret1234567890",
        "nested": {"password": "super-secret-password"},
    }

    redacted = redact_mapping(payload)

    assert redacted["safe"] == "visible"
    assert redacted["api_key"] == "[REDACTED]"
    assert redacted["nested"]["password"] == "[REDACTED]"
