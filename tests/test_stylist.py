import io
import json
from pathlib import Path

import httpx
import pytest
from openai import OpenAI
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

import stylist

PHOTO = Path(__file__).parents[1].joinpath("sample-shirt.png").read_bytes()


def outfit(client, trip="city", photo=PHOTO):
    return client.post("/api/outfits", data={"trip": trip, "photo": (io.BytesIO(photo), "shirt.png")})


def test_demo_trip_filters_and_validation():
    client = stylist.create_app(mode="demo").test_client()
    assert client.get("/healthz").json == {"status": "ok"}
    assert set(client.get("/api/trips").json) == {"city", "coast", "dinner"}
    result = outfit(client, "dinner").json
    assert result["mode"] == "demo"
    assert result["catalog_matches"]
    assert all(x["dress"] == "smart" and x["category"] != "top" for x in result["catalog_matches"])
    assert outfit(client, "invalid").status_code == 400
    assert outfit(client, photo=b"some text").status_code == 400
    assert outfit(client, photo=b"x" * (3 * 1024 * 1024)).status_code == 413


@pytest.mark.parametrize(("trip", "expected_ids"), [
    ("city", ["B1", "S1", "L1"]),
    ("coast", ["B5", "S1"]),
    ("dinner", ["B4", "S3", "L2"]),
])
def test_planner_sample_outfit(trip, expected_ids):
    client = stylist.create_app(mode="demo").test_client()
    page = client.get("/")
    assert page.status_code == 200 and b"Local demo" in page.data
    photo = client.get("/static/oxford.jpg")
    assert photo.status_code == 200 and photo.mimetype == "image/jpeg"
    result = outfit(client, trip, photo.data).get_json()
    assert [piece["id"] for piece in result["outfit_items"]] == expected_ids
    assert all(piece in result["catalog_matches"] for piece in result["outfit_items"])


def test_azure_contract_and_application_monitoring(monkeypatch):
    monkeypatch.setenv("AZURE_OPENAI_DEPLOYMENT", "mock-vision")
    monkeypatch.delenv("APPLICATIONINSIGHTS_CONNECTION_STRING", raising=False)
    exporter = InMemorySpanExporter()
    trace_provider = TracerProvider()
    trace_provider.add_span_processor(SimpleSpanProcessor(exporter))
    reader = InMemoryMetricReader()
    metric_provider = MeterProvider(metric_readers=[reader])
    monkeypatch.setattr(stylist.trace, "get_tracer", trace_provider.get_tracer)
    monkeypatch.setattr(stylist.metrics, "get_meter", metric_provider.get_meter)
    calls = []

    def model_handler(request):
        assert request.url.path == "/openai/v1/responses"
        body = json.loads(request.content)
        calls.append(body)
        assert body["store"] is False
        assert body["model"] == "mock-vision"
        if len(calls) == 1:
            assert body["input"][0]["content"][1]["image_url"].startswith("data:image/png;base64,")
            assert body["tool_choice"]["name"] == "wardrobe_search"
            output = [{
                "id": "fc_1", "type": "function_call", "call_id": "call_1",
                "name": "wardrobe_search", "arguments": '{"anchor_category":"top","palette":"cool"}',
            }]
        else:
            assert body["tool_choice"] == "none"
            assert body["input"][-1]["call_id"] == "call_1"
            catalog = json.loads(body["input"][-1]["output"])
            assert {row["id"] for row in catalog} == {"B1", "S1", "L1"}
            output = [{
                "id": "msg_1", "type": "message", "role": "assistant", "status": "completed",
                "content": [{"type": "output_text", "text": "Pair with the indigo jeans (B1).", "annotations": []}],
            }]
        return httpx.Response(200, json={
            "id": "resp_1", "object": "response", "output": output,
            "usage": {"input_tokens": 15, "output_tokens": 10, "total_tokens": 25},
        })

    http_client = httpx.Client(transport=httpx.MockTransport(model_handler))
    with OpenAI(base_url="https://example.openai.azure.com/openai/v1/", api_key="mock", http_client=http_client) as model:
        client = stylist.create_app(model_client=model, mode="azure").test_client()
        response = outfit(client)
        assert response.status_code == 200
        assert response.json["suggestion"] == "Pair with the indigo jeans (B1)."
        assert len(calls) == 2

    spans = exporter.get_finished_spans()
    assert {span.name for span in spans} == {
        "stylist.recommend", "stylist.model.vision", "stylist.wardrobe_search",
        "stylist.model.recommendation",
    }
    assert len({span.context.trace_id for span in spans}) == 1
    assert not any("base64" in str(span.attributes) for span in spans)
    data = reader.get_metrics_data()
    metric_names = {
        metric.name for resource in data.resource_metrics for scope in resource.scope_metrics
        for metric in scope.metrics
    }
    assert metric_names == {
        "stylist.requests", "stylist.request.duration", "stylist.model.duration",
        "stylist.model.tokens", "stylist.wardrobe.lookups",
    }
    metric_provider.shutdown()
    trace_provider.shutdown()


def test_model_failure_returns_controlled_error(monkeypatch):
    monkeypatch.setenv("AZURE_OPENAI_DEPLOYMENT", "mock-vision")

    def unavailable(_):
        return httpx.Response(503, json={"error": {"message": "mock upstream error"}})

    http_client = httpx.Client(transport=httpx.MockTransport(unavailable))
    with OpenAI(base_url="https://example.openai.azure.com/openai/v1/", api_key="mock", http_client=http_client, max_retries=0) as model:
        client = stylist.create_app(model_client=model, mode="azure").test_client()
        response = outfit(client)
        assert response.status_code == 502
        assert response.json == {"error": "Styling temporarily unavailable"}
