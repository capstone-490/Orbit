# Substantial AI assistance used.

import json

import pytest

from tests.security.privacy_assertions import (
    PII_FIELDS,
    assert_no_pii,
    find_pii_leaks,
)


def test_accepts_payload_without_client_pii(privacy_clients):
    payload = {
        "messages": [
            {
                "role": "user",
                "content": "Review the outstanding documents.",
            }
        ]
    }

    assert_no_pii(payload, privacy_clients)


@pytest.mark.parametrize("field", PII_FIELDS)
def test_detects_each_client_pii_field(privacy_clients, field):
    client = privacy_clients[0]
    payload = {"messages": [{"content": f"Client information: {client[field]}"}]}

    assert field in find_pii_leaks(payload, privacy_clients)


@pytest.mark.parametrize("field", PII_FIELDS)
def test_leak_failure_names_field_without_exposing_value(
    privacy_clients,
    field,
):
    original = privacy_clients[0][field]

    with pytest.raises(AssertionError, match=field) as exc:
        assert_no_pii(
            {"content": original},
            privacy_clients,
        )

    assert str(original) not in str(exc.value)


def test_detects_pii_inside_serialized_json(privacy_clients):
    payload = {"messages": [{"content": json.dumps({"client": privacy_clients[0]})}]}

    assert find_pii_leaks(payload, privacy_clients) == set(PII_FIELDS)


def test_detects_pii_in_dictionary_keys(privacy_clients):
    payload = {privacy_clients[0]["email"]: "Follow-up required"}

    assert "email" in find_pii_leaks(payload, privacy_clients)


def test_detects_case_insensitive_pii(privacy_clients):
    payload = {"content": privacy_clients[0]["name"].upper()}

    assert "name" in find_pii_leaks(payload, privacy_clients)


def test_detects_reformatted_phone_number(privacy_clients):
    payload = {"content": "Call (438) 555-0101."}

    assert "phone_number" in find_pii_leaks(payload, privacy_clients)


def test_detects_reformatted_sin(privacy_clients):
    payload = {"content": "SIN: 000 000 001"}

    assert "sin" in find_pii_leaks(payload, privacy_clients)


def test_detects_pii_from_multiple_clients(privacy_clients):
    payload = {
        "content": [
            privacy_clients[0]["email"],
            privacy_clients[1]["address"],
        ]
    }

    assert find_pii_leaks(payload, privacy_clients) == {
        "email",
        "address",
    }
