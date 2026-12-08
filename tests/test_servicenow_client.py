from unittest.mock import MagicMock
import pytest

from servicenow_client import ServiceNowAPIError, ServiceNowClient


def _mock_response(status_code: int = 200, json_data: dict | None = None, text: str = "{}") -> MagicMock:
    resp = MagicMock()
    resp.status_code = status_code
    resp.text = text
    resp.json.return_value = json_data or {}
    return resp


def test_init_normalizes_instance_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SERVICENOW_INSTANCE", raising=False)
    monkeypatch.delenv("REFRESH_TOKEN", raising=False)
    client = ServiceNowClient(
        instance="https://dev12345.service-now.com/",
        client_id="cid",
        client_secret="csec",
    )
    assert client.instance == "dev12345"
    assert client.base_url == "https://dev12345.service-now.com"


def test_init_requires_instance_and_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SERVICENOW_INSTANCE", raising=False)
    monkeypatch.delenv("CLIENT_ID", raising=False)
    monkeypatch.delenv("CLIENT_SECRET", raising=False)
    with pytest.raises(ValueError):
        ServiceNowClient(instance="", client_id="cid", client_secret="csec")
    with pytest.raises(ValueError):
        ServiceNowClient(instance="dev12345", client_id="", client_secret="")


def test_token_caching_and_refresh_flow() -> None:
    session = MagicMock()
    session.post.return_value = _mock_response(
        200,
        {"access_token": "tok_123", "expires_in": 1800, "refresh_token": "ref_new"},
    )
    client = ServiceNowClient(
        instance="dev12345",
        client_id="cid",
        client_secret="csec",
        refresh_token="ref_old",
        session=session,
    )

    assert client.get_token() == "tok_123"
    assert client.get_token() == "tok_123"
    assert session.post.call_count == 1
    assert client.refresh_token == "ref_new"


def test_request_retries_once_on_401() -> None:
    session = MagicMock()
    session.post.side_effect = [
        _mock_response(200, {"access_token": "tok_1", "expires_in": 1800}),
        _mock_response(200, {"access_token": "tok_2", "expires_in": 1800}),
    ]
    session.request.side_effect = [
        _mock_response(401, text="Unauthorized"),
        _mock_response(200, {"result": [{"number": "INC001"}]}),
    ]
    client = ServiceNowClient(
        instance="dev12345",
        client_id="cid",
        client_secret="csec",
        session=session,
    )

    records = client.get_records("incident", query="active=true", fields=["number"], limit=1)
    assert records == [{"number": "INC001"}]
    assert session.post.call_count == 2
    assert session.request.call_count == 2


def test_request_raises_servicenow_api_error_on_4xx() -> None:
    session = MagicMock()
    session.post.return_value = _mock_response(200, {"access_token": "tok_1", "expires_in": 1800})
    session.request.return_value = _mock_response(403, text="Forbidden")

    client = ServiceNowClient(
        instance="dev12345",
        client_id="cid",
        client_secret="csec",
        session=session,
    )

    with pytest.raises(ServiceNowAPIError) as exc_info:
        client.get_record_by_id("incident", "sys123")
    assert exc_info.value.status_code == 403
