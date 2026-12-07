"""Інтеграційні тести CLI без справжнього HTTP."""

import json
from unittest.mock import Mock

import pytest

from labs.lab04 import main

CVE = "CVE-2099-10001"


def test_local_success(tmp_path, payload, monkeypatch, capsys):
    """Перевірити повний JSON-звіт у локальному режимі без мережі."""
    path = tmp_path / "response.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    # Будь-який виклик клієнта у локальному режимі є помилкою тесту.
    fake_fetch = Mock(side_effect=AssertionError("Мережа заборонена"))
    monkeypatch.setattr(main.api_client, "fetch_response", fake_fetch)
    assert main.main(["--cve", CVE, "--input", str(path)]) == 0
    # Перехоплюємо stdout та stderr окремо.
    captured = capsys.readouterr()
    result = json.loads(captured.out)
    assert result == {
        "cve_id": CVE,
        "variant": 3,
        "description": "Synthetic vulnerability for offline API testing.",
        "vuln_status": "Analyzed",
        "cvss_version": "3.1",
        "score": 9.8,
        "score_source": "nvd@nist.gov",
        "vector": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
        "rule": {"threshold": 7.0, "field": "privilegesRequired", "expected": "NONE"},
        "observed": "NONE",
        "decision": "review",
    }
    assert captured.err == ""
    fake_fetch.assert_not_called()


@pytest.mark.parametrize("mode", ["bad_json", "missing", "bad_structure"])
def test_local_error(tmp_path, capsys, mode):
    """Перевірити код завершення та stderr при помилках локального вводу."""
    path = tmp_path / "response.json"
    if mode == "bad_json":
        path.write_text("{", encoding="utf-8")
    elif mode == "bad_structure":
        path.write_text("{}", encoding="utf-8")
    assert main.main(["--cve", CVE, "--input", str(path)]) == 1
    # Перехоплюємо stdout та stderr окремо.
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "Помилка" in captured.err
    assert "Traceback" not in captured.err


@pytest.mark.parametrize(
    "args", [[], ["--cve", "cve-2099-10001"], ["--cve", "CVE-2099-123"]]
)
def test_invalid_arguments(args, capsys):
    """Перевірити код 2 при неправильних аргументах CLI."""
    with pytest.raises(SystemExit) as exc:
        main.main(args)
    assert exc.value.code == 2
    assert capsys.readouterr().err


@pytest.mark.parametrize("variant", [True, 0, 16, "3"])
def test_invalid_variant(monkeypatch, capsys, variant):
    """Перевірити відхилення неправильного номера варіанта при запуску."""
    monkeypatch.setattr(main, "VARIANT_NUMBER", variant)
    assert main.main(["--cve", CVE]) == 2
    assert "варіанта" in capsys.readouterr().err


def test_online_success(monkeypatch, capsys):
    """Перевірити мережевий режим із підміною клієнта та порожнім результатом."""
    fake_fetch = Mock(return_value={"vulnerabilities": []})
    monkeypatch.setattr(main.api_client, "fetch_response", fake_fetch)
    assert main.main(["--cve", CVE]) == 0
    assert json.loads(capsys.readouterr().out)["decision"] == "not_found"
    fake_fetch.assert_called_once_with(CVE)


def test_online_error(monkeypatch, capsys):
    """Перевірити виведення HTTP-помилки у stderr та код 1."""
    fake_fetch = Mock(side_effect=main.api_client.ApiError("HTTP-помилка NVD: 404"))
    monkeypatch.setattr(main.api_client, "fetch_response", fake_fetch)
    assert main.main(["--cve", CVE]) == 1
    # Перехоплюємо stdout та stderr окремо.
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "404" in captured.err
