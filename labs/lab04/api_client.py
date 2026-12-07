"""Клієнт NVD CVE API 2.0."""

import os
from typing import Any

import requests

# Фіксована адреса API: користувач не може підмінити її аргументом CLI.
API_URL = "https://services.nvd.nist.gov/rest/json/cves/2.0"


class ApiError(RuntimeError):
    """Безпечне повідомлення про помилку отримання даних."""


def build_headers() -> dict[str, str]:
    """Підготувати заголовки, прочитавши необов'язковий ключ."""
    headers = {"Accept": "application/json"}
    # Читаємо змінну під час виклику, а не при імпорті модуля.
    key = os.getenv("NVD_API_KEY", "").strip()
    # Порожній ключ не додаємо до HTTP-заголовків.
    if key:
        headers["apiKey"] = key
    return headers


def fetch_response(cve_id: str) -> Any:
    """Виконати один GET-запит і декодувати JSON-відповідь."""
    # Один GET-запит без автоматичних повторів і перенаправлень.
    try:
        response = requests.get(
            API_URL,
            params={"cveId": cve_id},
            headers=build_headers(),
            timeout=(3.05, 10),  # Таймаути з'єднання та читання.
            allow_redirects=False,
        )
        response.raise_for_status()  # HTTP 4xx та 5xx породжують виняток.
    # Не виводимо оригінальні винятки, які можуть містити конфіденційні дані.
    except requests.exceptions.Timeout:
        raise ApiError("Перевищено час очікування NVD") from None
    except requests.exceptions.ConnectionError:
        raise ApiError("Не вдалося з'єднатися з NVD") from None
    except requests.exceptions.HTTPError as error:
        status = (
            error.response.status_code if error.response is not None else "невідомий"
        )
        raise ApiError(f"HTTP-помилка NVD: {status}") from None
    except requests.exceptions.RequestException:
        raise ApiError("Помилка мережевого запиту до NVD") from None

    # raise_for_status не відхиляє всі статуси, зокрема 3xx.
    if response.status_code != 200:
        raise ApiError(f"Неочікуваний HTTP-статус: {response.status_code}")
    # Декодування JSON окреме від перевірки його структури.
    try:
        return response.json()
    except ValueError:
        raise ApiError("NVD повернула некоректний JSON") from None
