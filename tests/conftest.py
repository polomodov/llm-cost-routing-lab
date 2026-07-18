import pytest
from fastapi.testclient import TestClient

from gateway.app import app, get_gateway
from gateway.providers import MockMode, MockProvider
from gateway.service import Gateway, default_models


def build_gateway(mode: MockMode = MockMode.OK) -> Gateway:
    models = default_models()
    providers = {
        name: MockProvider(
            name,
            mode=mode,
            price_in_per_million=card.price_in_per_million,
            price_out_per_million=card.price_out_per_million,
        )
        for name, card in models.items()
    }
    return Gateway(providers=providers, models=models)


@pytest.fixture
def valid_request() -> dict:
    return {
        "scenario": "support_diagnostics",
        "tenant_id": "demo",
        "user_id": "user-42",
        "sensitivity_class": "internal",
        "latency_class": "interactive",
        "budget_tier": "standard",
        "prompt_template_id": "support-v1",
        "context_references": ["kb://article/123"],
        "desired_output_schema": "support-answer-v1",
        "stream": False,
        "idempotency_key": "9ecb04f4-cc3e-43b7-981a-9fd0ece7859c",
    }


@pytest.fixture
def client_for():
    """Build a TestClient whose provider is in the requested failure mode."""
    created: list[TestClient] = []

    def _factory(mode: MockMode = MockMode.OK) -> TestClient:
        gateway = build_gateway(mode)
        app.dependency_overrides[get_gateway] = lambda: gateway
        client = TestClient(app)
        client.gateway = gateway  # type: ignore[attr-defined]
        created.append(client)
        return client

    yield _factory
    app.dependency_overrides.clear()
    for client in created:
        client.close()


@pytest.fixture
def client(client_for) -> TestClient:
    return client_for(MockMode.OK)
