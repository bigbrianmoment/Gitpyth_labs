"""Тести вибору оцінки, перевірки даних та правила варіанта 3."""

from copy import deepcopy

import pytest

from labs.lab04.analysis import build_report, extract_record

CVE = "CVE-2099-10001"


def report(payload):
    """Витягти запис та побудувати звіт для третього варіанта."""
    return build_report(extract_record(payload, CVE), CVE, 3)


@pytest.mark.parametrize(
    "score, privileges, expected",
    [
        (6.9, "NONE", "other"),
        (7.0, "NONE", "review"),
        (7.1, "NONE", "review"),
        (9.8, "LOW", "other"),
        (9.8, "HIGH", "other"),
    ],
)
def test_rule_boundary(payload, metric, score, privileges, expected):
    """Перевірити поріг 7.0 включно та різні рівні потрібних привілеїв."""
    # Змінюємо навчальні вхідні дані, не перераховуючи CVSS-вектор.
    metric["cvssData"].update(baseScore=score, privilegesRequired=privileges)
    assert report(payload)["decision"] == expected


def test_not_found():
    """Перевірити порожній результат та відсутність усіх полів запису."""
    result = report({"vulnerabilities": []})
    assert result["decision"] == "not_found"
    assert all(
        result[key] is None
        for key in (
            "description",
            "vuln_status",
            "score",
            "cvss_version",
            "score_source",
            "vector",
            "observed",
        )
    )


def test_rejected(payload, cve):
    """Перевірити, що для відхиленого CVE оцінки не аналізуються."""
    cve["vulnStatus"] = "Rejected"
    cve["metrics"] = None
    result = report(payload)
    assert result["decision"] == "rejected"
    assert result["score"] is None
    assert result["observed"] is None
    assert result["description"] == "Synthetic vulnerability for offline API testing."


def test_missing_status(payload, cve):
    """Перевірити стан insufficient_data за відсутності статусу."""
    del cve["vulnStatus"]
    cve["metrics"] = None
    result = report(payload)
    assert result["decision"] == "insufficient_data"
    assert result["score"] is None


@pytest.mark.parametrize("mode", ["metrics", "version", "empty", "field"])
def test_missing_data(payload, cve, metric, mode):
    """Перевірити відсутність оцінки або потрібного поля без помилки даних."""
    if mode == "metrics":
        del cve["metrics"]
    elif mode == "version":
        del cve["metrics"]["cvssMetricV31"]
    elif mode == "empty":
        cve["metrics"]["cvssMetricV31"] = []
    else:
        del metric["cvssData"]["privilegesRequired"]
    result = report(payload)
    assert result["decision"] == "insufficient_data"
    assert result["observed"] is None
    assert result["score"] == (9.8 if mode == "field" else None)


@pytest.mark.parametrize("value", [None, 1, [], {}, "INVALID", "none"])
def test_invalid_privileges(payload, metric, value):
    """Перевірити відхилення недопустимих значень privilegesRequired."""
    metric["cvssData"]["privilegesRequired"] = value
    record = extract_record(payload, CVE)
    with pytest.raises(ValueError, match="privilegesRequired"):
        build_report(record, CVE, 3)


@pytest.mark.parametrize(
    "score", [True, "9.8", None, -1, 10.1, float("nan"), float("inf")]
)
def test_invalid_score(payload, metric, score):
    """Перевірити відхилення неправильних типів та значень оцінки."""
    metric["cvssData"]["baseScore"] = score
    with pytest.raises(ValueError, match="baseScore"):
        extract_record(payload, CVE)


@pytest.mark.parametrize(
    "first_type, expected", [("Secondary", "review"), ("Primary", "other")]
)
def test_primary_priority(payload, cve, metric, first_type, expected):
    """Перевірити пріоритет першої оцінки типу Primary."""
    # Глибока копія дозволяє змінити іншу оцінку незалежно від початкової.
    first = deepcopy(metric)
    first.update(type=first_type, source="first@example.invalid")
    first["cvssData"].update(baseScore=9.9, privilegesRequired="HIGH")
    cve["metrics"]["cvssMetricV31"].insert(0, first)
    result = report(payload)
    assert result["decision"] == expected
    assert result["score_source"] == (
        "nvd@nist.gov" if first_type == "Secondary" else "first@example.invalid"
    )


def test_fallback_first(payload, cve, metric):
    """За відсутності Primary перевірити вибір першої оцінки."""
    metric.update(type="Secondary", source="first@example.invalid")
    metric["cvssData"]["baseScore"] = 6.9
    second = deepcopy(metric)
    second["cvssData"]["baseScore"] = 9.8
    cve["metrics"]["cvssMetricV31"].append(second)
    result = report(payload)
    assert result["score"] == 6.9
    assert result["decision"] == "other"


@pytest.mark.parametrize(
    "invalid",
    [
        None,
        {},
        {"vulnerabilities": None},
        {"vulnerabilities": [{}, {}]},
        {"vulnerabilities": [None]},
        {"vulnerabilities": [{"cve": {"id": "wrong"}}]},
    ],
)
def test_invalid_structure(invalid):
    """Перевірити відхилення відповідей із некоректною структурою."""
    with pytest.raises(ValueError):
        extract_record(invalid, CVE)


def test_payload_not_modified(payload):
    """Переконатися, що аналіз не змінює початкову відповідь."""
    before = deepcopy(payload)
    assert report(payload)["decision"] == "review"
    assert payload == before


@pytest.mark.parametrize("field, value", [("version", "3.0"), ("vectorString", None)])
def test_invalid_metadata(payload, metric, field, value):
    """Перевірити некоректну версію CVSS або вектор."""
    metric["cvssData"][field] = value
    with pytest.raises(ValueError):
        extract_record(payload, CVE)


@pytest.mark.parametrize("variant", [True, 0, 16, "3", 3.0])
def test_invalid_variant(variant):
    """Перевірити відхилення некоректного номера варіанта."""
    with pytest.raises(ValueError):
        build_report(None, CVE, variant)
