from fastapi.testclient import TestClient
from prometheus_client.parser import text_string_to_metric_families
from unittest.mock import Mock
from main import app

client = TestClient(app)

def test_health_check():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "task_service"}


def _sample_value(text, name, **labels):
    return sum(
        sample.value
        for family in text_string_to_metric_families(text)
        for sample in family.samples
        if sample.name == name
        and all(sample.labels.get(key) == value for key, value in labels.items())
    )


def test_http_metrics_and_probe_exclusion(monkeypatch):
    collection = Mock()
    collection.find.return_value = []
    monkeypatch.setattr("main.collection", collection)
    before = client.get("/metrics")
    assert before.status_code == 200
    assert before.headers["content-type"].startswith("text/plain")
    assert "/metrics" not in app.openapi()["paths"]

    assert client.get("/tasks/").status_code == 200
    assert client.post("/tasks/", json={}).status_code == 422
    assert client.get("/health").status_code == 200
    after = client.get("/metrics").text

    for method, status in (("GET", "2xx"), ("POST", "4xx")):
        labels = {"handler": "/tasks/", "method": method, "status": status}
        assert _sample_value(after, "http_requests_total", **labels) == (
            _sample_value(before.text, "http_requests_total", **labels) + 1
        )
    labels = {"handler": "/tasks/", "method": "GET"}
    assert _sample_value(after, "http_request_duration_seconds_count", **labels) == (
        _sample_value(before.text, "http_request_duration_seconds_count", **labels)
        + 1
    )
    assert 'handler="/health"' not in after
    assert 'handler="/metrics"' not in after
