"""Тести справжнього клієнта з підміною requests.get."""

from unittest.mock import Mock

import pytest
import requests

from labs.lab04 import api_client

CVE = "CVE-2099-10001"


@pytest.mark.parametrize("key", [None, "", "  ", " fake-key "])
def test_headers(monkeypatch, key):
    """Перевірити заголовки без ключа та з вигаданим ключем."""
    if key is not None:
        monkeypatch.setenv("NVD_API_KEY", key)
    expected = {"Accept": "application/json"}
    if key == " fake-key ":
        expected["apiKey"] = "fake-key"
    assert api_client.build_headers() == expected


@pytest.mark.parametrize("use_key", [False, True])
def test_fetch_uses_expected_request(monkeypatch, payload, use_key):
    """Перевірити параметри GET-запиту та передавання ключа через заголовок."""
    headers = {"Accept": "application/json"}
    if use_key:
        monkeypatch.setenv("NVD_API_KEY", " fake-key ")
        headers["apiKey"] = "fake-key"
    # Імітуємо HTTP-відповідь, не викликаючи справжній сервер.
    response = Mock(spec=requests.Response)
    response.status_code = 200
    response.json.return_value = payload
    fake_get = Mock(return_value=response)
    monkeypatch.setattr(api_client.requests, "get", fake_get)
    assert api_client.fetch_response(CVE) == payload
    # Перевіряємо саме параметри справжньої функції fetch_response.
    fake_get.assert_called_once_with(
        "https://services.nvd.nist.gov/rest/json/cves/2.0",
        params={"cveId": CVE},
        headers=headers,
        timeout=(3.05, 10),
        allow_redirects=False,
    )
    response.raise_for_status.assert_called_once_with()


@pytest.mark.parametrize(
    "error, message",
    [
        (requests.exceptions.Timeout("fake-secret"), "час очікування"),
        (requests.exceptions.ConnectionError("fake-secret"), "з'єднатися"),
    ],
)
def test_network_error(monkeypatch, error, message):
    """Перевірити обробку мережевих винятків без розкриття секретів."""
    fake_get = Mock(side_effect=error)
    monkeypatch.setattr(api_client.requests, "get", fake_get)
    with pytest.raises(api_client.ApiError, match=message) as exc:
        api_client.fetch_response(CVE)
    assert "fake-secret" not in str(exc.value)
    fake_get.assert_called_once()


@pytest.mark.parametrize("status", [404, 429, 500])
def test_http_error(monkeypatch, status):
    """Перевірити обробку HTTP-помилок і відмову від читання їх тіла."""
    # Імітуємо HTTP-відповідь, не викликаючи справжній сервер.
    response = Mock(spec=requests.Response)
    response.status_code = status
    # Mock не піднімає HTTPError самостійно, задаємо виняток явно.
    response.raise_for_status.side_effect = requests.exceptions.HTTPError(
        "fake-secret",
        response=response,
    )
    monkeypatch.setattr(api_client.requests, "get", Mock(return_value=response))
    with pytest.raises(api_client.ApiError, match=str(status)) as exc:
        api_client.fetch_response(CVE)
    assert "fake-secret" not in str(exc.value)
    response.json.assert_not_called()


@pytest.mark.parametrize("status", [201, 302])
def test_unexpected_status(monkeypatch, status):
    """Перевірити відхилення статусів, відмінних від 200."""
    # Імітуємо HTTP-відповідь, не викликаючи справжній сервер.
    response = Mock(spec=requests.Response)
    response.status_code = status
    monkeypatch.setattr(api_client.requests, "get", Mock(return_value=response))
    with pytest.raises(api_client.ApiError, match=str(status)):
        api_client.fetch_response(CVE)
    response.json.assert_not_called()


def test_invalid_json(monkeypatch):
    """Перевірити обробку помилки декодування JSON."""
    # Імітуємо HTTP-відповідь, не викликаючи справжній сервер.
    response = Mock(spec=requests.Response)
    response.status_code = 200
    response.json.side_effect = requests.exceptions.JSONDecodeError(
        "Invalid JSON", "{", 1
    )
    monkeypatch.setattr(api_client.requests, "get", Mock(return_value=response))
    with pytest.raises(api_client.ApiError, match="JSON"):
        api_client.fetch_response(CVE)
