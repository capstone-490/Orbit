# 50% or more AI-generated
import re

import pytest
from fastapi.testclient import TestClient
from prometheus_client import REGISTRY, generate_latest

from app.auth import create_access_token
from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client


def count(route, status="200", method="GET", variant="none"):
    return (
        REGISTRY.get_sample_value(
            "api_requests_total",
            {
                "method": method,
                "route": route,
                "status_code": status,
                "variant": variant,
            },
        )
        or 0
    )


def test_request_counter_increments_by_n(client):
    n = 5
    before = count("/health")
    for _ in range(n):
        client.get("/health")
    after = count("/health")
    assert after - before == n


def api_metrics_text():
    lines = generate_latest().decode().splitlines()
    return "\n".join(ln for ln in lines if ln.startswith("api_"))


def test_no_pii_in_labels(client):
    access_token = create_access_token(123456)
    response = client.get(
        "/api/v1/meetings/123456?email=secret@example.com",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    text = api_metrics_text()
    assert response.status_code == 200
    assert 'route="/api/v1/meetings/{advisor_id}"' in text
    labels = re.findall(r"\{([^}]*)\}", text)
    assert all("123456" not in label for label in labels)
    assert all("secret@example.com" not in label for label in labels)


def test_ab_route_has_variant_label(client):
    response = client.get("/api/v2/feature-flags/demo-ab")
    assert response.status_code == 200

    variant = response.json()["variant"]
    assert variant in ("A", "B")

    assert count("/api/v2/feature-flags/{name}", variant=variant) >= 1


def test_metrics_endpoint_is_not_counted(client):
    response = client.get("/metrics")
    assert response.status_code == 200
    assert 'route="/api/v1/metrics"' not in api_metrics_text()
    assert 'route="/api/v2/metrics"' not in api_metrics_text()


def test_latency_histogram_records_requests(client):
    labels = {"method": "GET", "route": "/health", "variant": "none"}
    before = REGISTRY.get_sample_value("api_latency_seconds_count", labels) or 0
    client.get("/health")
    after = REGISTRY.get_sample_value("api_latency_seconds_count", labels) or 0
    assert after - before == 1


def test_unknown_routes_count_as_error(client):
    labels = {
        "method": "GET",
        "route": "unmatched",
        "status_code": "404",
        "variant": "none",
    }
    before = REGISTRY.get_sample_value("api_errors_total", labels) or 0
    client.get("/does-not-exist-123456")
    after = REGISTRY.get_sample_value("api_errors_total", labels) or 0
    assert after - before == 1
    assert "does-not-exist-123456" not in api_metrics_text()


def test_metrics_endpoint_exposes_api_metrics(client):
    response = client.get("/metrics")

    assert response.status_code == 200
    assert "api_requests_total" in response.text
