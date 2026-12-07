"""Спільні фікстури та ізоляція від мережі."""

import json
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def isolated_environment(monkeypatch):
    """Перед кожним тестом видалити ключ та заблокувати справжні HTTP-запити."""
    # Успадкований ключ не повинен впливати на результат тестів.
    monkeypatch.delenv("NVD_API_KEY", raising=False)
    # Якщо Requests спробує звернутися до мережі, тест завершиться помилкою.
    monkeypatch.delattr("requests.sessions.Session.request")


@pytest.fixture
def payload():
    """Зчитати нову копію синтетичної відповіді для кожного тесту."""
    path = Path(__file__).resolve().parents[1] / "data" / "nvd_sample.json"
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture
def cve(payload):
    """Повернути вкладений запис CVE для зміни тестових даних."""
    return payload["vulnerabilities"][0]["cve"]


@pytest.fixture
def metric(cve):
    """Повернути першу оцінку CVSS 3.1 із синтетичного запису."""
    return cve["metrics"]["cvssMetricV31"][0]
