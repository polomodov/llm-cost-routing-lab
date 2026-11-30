from decimal import Decimal

from gateway.providers import MockMode


def test_healthz(client):
    assert client.get("/healthz").json() == {"status": "ok"}


def test_completed_request_matches_the_contract(client, valid_request):
    response = client.post("/v1/generate", json=valid_request)
    assert response.status_code == 200

    body = response.json()
    assert body["status"] == "completed"
    assert body["selected_model"] == "mock-strong-v1"
    assert body["output"]["answer"]
    assert body["token_usage"]["input"] > 0
    assert body["token_usage"]["output"] > 0
    assert body["policy_decision"]["policy_version"] == "routing-v0"
    assert len(body["trace_id"]) == 26


def test_cost_is_a_decimal_string_not_a_float(client, valid_request):
    body = client.post("/v1/generate", json=valid_request).json()
    amount = body["cost_estimate"]["amount"]

    assert isinstance(amount, str), "amounts must serialise as strings, never as JSON numbers"
    assert Decimal(amount) > 0


def test_same_request_gets_the_same_trace_id(client, valid_request):
    first = client.post("/v1/generate", json=valid_request).json()
    second = client.post("/v1/generate", json=valid_request).json()

    assert first["trace_id"] == second["trace_id"]


def test_different_idempotency_key_gets_a_different_trace_id(client, valid_request):
    first = client.post("/v1/generate", json=valid_request).json()
    other = dict(valid_request, idempotency_key="a-different-key")
    second = client.post("/v1/generate", json=other).json()

    assert first["trace_id"] != second["trace_id"]


def test_streaming_is_refused_explicitly(client, valid_request):
    body = client.post("/v1/generate", json=dict(valid_request, stream=True)).json()

    assert body["status"] == "refused"
    assert body["policy_decision"]["reason"] == "streaming_not_supported"
    assert body["cost_estimate"]["amount"] == "0.00"
    assert client.gateway.providers["mock-strong-v1"].call_count == 0


def test_timeout_reports_unknown_outcome_and_still_owes_money(client_for, valid_request):
    client = client_for(MockMode.TIMEOUT)
    body = client.post("/v1/generate", json=valid_request).json()

    assert body["status"] == "provider_outcome_unknown"
    assert body["output"] is None
    # The caller got nothing, but money may still be owed: the provider may
    # have done the work. The mock’s billed output fits the estimate. Unlike a
    # confirmed refusal, a timeout leaves the billing outcome unknown.
    assert Decimal(body["cost_estimate"]["amount"]) > 0
    assert client.gateway.providers["mock-strong-v1"].billable_tokens[0] > 0


def test_confirmed_rejection_owes_nothing(client_for, valid_request):
    client = client_for(MockMode.REJECT_BEFORE_ACCEPT)
    body = client.post("/v1/generate", json=valid_request).json()

    assert body["status"] == "provider_unavailable"
    assert body["cost_estimate"]["amount"] == "0.00"
    assert client.gateway.providers["mock-strong-v1"].billable_tokens == (0, 0)


def test_unknown_field_is_a_protocol_error(client, valid_request):
    response = client.post("/v1/generate", json=dict(valid_request, surprise="x"))
    assert response.status_code == 422


def test_bad_enum_value_is_a_protocol_error(client, valid_request):
    response = client.post(
        "/v1/generate", json=dict(valid_request, sensitivity_class="top-secret")
    )
    assert response.status_code == 422


def test_missing_idempotency_key_is_422_like_any_other_shape_error(client, valid_request):
    # ADR 0002: one code for every malformed body. An earlier draft carved out
    # a 400 for this one field; that rule was invented rather than reasoned and
    # has been removed. This test is what keeps code and ADR agreeing.
    missing = {k: v for k, v in valid_request.items() if k != "idempotency_key"}
    assert client.post("/v1/generate", json=missing).status_code == 422

    empty = dict(valid_request, idempotency_key="")
    assert client.post("/v1/generate", json=empty).status_code == 422
