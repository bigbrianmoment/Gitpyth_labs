"""Перевірка відповіді NVD та застосування навчального правила CVSS."""

from typing import Any

# Для кожного варіанта: поріг, назва поля CVSS та очікуване значення.
RULES = {
    1: (7.0, "attackVector", "NETWORK"),
    2: (8.0, "attackComplexity", "LOW"),
    3: (7.0, "privilegesRequired", "NONE"),
    4: (8.0, "userInteraction", "NONE"),
    5: (7.0, "confidentialityImpact", "HIGH"),
    6: (7.0, "integrityImpact", "HIGH"),
    7: (7.0, "availabilityImpact", "HIGH"),
    8: (9.0, "scope", "CHANGED"),
    9: (5.0, "attackVector", "LOCAL"),
    10: (6.0, "privilegesRequired", "LOW"),
    11: (6.0, "userInteraction", "REQUIRED"),
    12: (6.0, "confidentialityImpact", "LOW"),
    13: (6.0, "integrityImpact", "LOW"),
    14: (6.0, "availabilityImpact", "LOW"),
    15: (8.0, "attackComplexity", "HIGH"),
}

# Допустимі значення метрик CVSS 3.1, потрібних для правил.
ALLOWED = {
    "attackVector": {"NETWORK", "ADJACENT_NETWORK", "LOCAL", "PHYSICAL"},
    "attackComplexity": {"LOW", "HIGH"},
    "privilegesRequired": {"NONE", "LOW", "HIGH"},
    "userInteraction": {"NONE", "REQUIRED"},
    "scope": {"UNCHANGED", "CHANGED"},
    "confidentialityImpact": {"NONE", "LOW", "HIGH"},
    "integrityImpact": {"NONE", "LOW", "HIGH"},
    "availabilityImpact": {"NONE", "LOW", "HIGH"},
}


def valid_variant(variant: Any) -> bool:
    """Перевірити номер варіанта, не приймаючи bool."""
    # bool є підкласом int, тому його потрібно виключити окремо.
    return (
        isinstance(variant, int) and not isinstance(variant, bool) and variant in RULES
    )


def optional_string(data: dict, field: str) -> str | None:
    """Прочитати необов'язковий непорожній рядок."""
    # Відсутнє поле допустиме, але наявне null або порожній рядок — ні.
    if field not in data:
        return None
    value = data[field]
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Некоректне поле {field}")
    return value


def _require(condition: bool, message: str) -> None:
    """Перевірити виконання умови контракту даних.

    Якщо умова не виконується, підняти ValueError
    відповідно до вимог лабораторної роботи.
    """
    if not condition:
        raise ValueError(message)


def extract_record(payload: Any, cve_id: str) -> dict | None:
    """Повернути None або словник зі статусом, описом і вибраною оцінкою.

    Внутрішній запис містить description, vuln_status, cvss_version,
    score, score_source, vector та cvss_data (копію вибраних метрик).
    Відсутня оцінка представлена None у відповідних полях.
    """
    # Перевірка зовнішньої обгортки: очікується не більше одного запису.
    _require(
        isinstance(payload, dict),
        "Відповідь має бути об'єктом",
    )
    vulnerabilities = payload.get("vulnerabilities")
    if not isinstance(vulnerabilities, list) or len(vulnerabilities) > 1:
        raise ValueError("Некоректний список vulnerabilities")
    if not vulnerabilities:
        return None
    item = vulnerabilities[0]
    _require(
        isinstance(item, dict) and isinstance(item.get("cve"), dict),
        "Некоректний об'єкт cve",
    )
    # Ідентифікатор відповіді має збігатися із запитаним.
    cve = item["cve"]
    if cve.get("id") != cve_id:
        raise ValueError("Ідентифікатор CVE не збігається")
    status = optional_string(cve, "vulnStatus")
    description = None
    # Перевіряємо всі описи, але зберігаємо лише перший непорожній англійський.
    descriptions = cve.get("descriptions", [])
    _require(
        isinstance(descriptions, list),
        "Некоректний список descriptions",
    )
    for entry in descriptions:
        if not isinstance(entry, dict) or not all(
            isinstance(entry.get(key), str) for key in ("lang", "value")
        ):
            raise ValueError("Некоректний елемент descriptions")
        if description is None and entry["lang"] == "en" and entry["value"].strip():
            description = entry["value"]

    # Початковий запис містить None для ще не отриманих метрик.
    record = {
        "description": description,
        "vuln_status": status,
        "cvss_version": None,
        "score": None,
        "score_source": None,
        "vector": None,
        "cvss_data": None,
    }
    # Для відхиленого запису або відсутнього статусу метрики не аналізуємо.
    if status is None or status == "Rejected":
        return record

    # Відсутність оцінки є браком даних, неправильний тип — помилкою.
    metrics = cve.get("metrics", {})
    _require(
        isinstance(metrics, dict),
        "Некоректне поле metrics",
    )
    entries = metrics.get("cvssMetricV31", [])
    if not isinstance(entries, list) or any(not isinstance(e, dict) for e in entries):
        raise ValueError("Некоректний список cvssMetricV31")
    if not entries:
        return record
    # Обираємо першу Primary; якщо її немає, беремо першу оцінку.
    selected = next((e for e in entries if e.get("type") == "Primary"), entries[0])
    data = selected.get("cvssData")
    _require(
        isinstance(data, dict),
        "Некоректне поле cvssData",
    )
    # Число має належати [0, 10]; порівняння також відхиляє NaN та inf.
    score = data.get("baseScore")
    if (
        isinstance(score, bool)
        or not isinstance(score, (int, float))
        or not 0 <= score <= 10
    ):
        raise ValueError("Некоректне поле baseScore")
    # Перевіряємо додаткові поля лише вибраної оцінки CVSS 3.1.
    version = optional_string(data, "version")
    if version is not None and version != "3.1":
        raise ValueError("Очікується CVSS 3.1")
    record.update(
        cvss_version=version,
        score=score,
        score_source=optional_string(selected, "source"),
        vector=optional_string(data, "vectorString"),
        cvss_data=data.copy(),  # Не змінюємо початкові дані відповіді.
    )
    return record


def build_report(record: dict | None, cve_id: str, variant: int) -> dict:
    """Сформувати звіт і застосувати правило до вибраної оцінки."""
    if not valid_variant(variant):
        raise ValueError("Номер варіанта має бути цілим числом від 1 до 15")
    # Параметри правила визначаються номером варіанта.
    threshold, field, expected = RULES[variant]
    report = {
        "cve_id": cve_id,
        "variant": variant,
        "description": None,
        "vuln_status": None,
        "cvss_version": None,
        "score": None,
        "score_source": None,
        "vector": None,
        "rule": {"threshold": threshold, "field": field, "expected": expected},
        "observed": None,
        "decision": "not_found",
    }
    # Для порожнього результату поля даних залишаються None (JSON null).
    if record is None:
        return report
    # Переносимо дані запису в публічний формат звіту.
    for key in (
        "description",
        "vuln_status",
        "cvss_version",
        "score",
        "score_source",
        "vector",
    ):
        report[key] = record[key]
    if record["vuln_status"] == "Rejected":
        report["decision"] = "rejected"
        return report
    # Спочатку перевіряємо достатність даних, потім значення поля.
    data = record["cvss_data"]
    if record["vuln_status"] is None or data is None or field not in data:
        report["decision"] = "insufficient_data"
        return report
    observed = data[field]
    if not isinstance(observed, str) or observed not in ALLOWED[field]:
        raise ValueError(f"Некоректне поле {field}")
    report["observed"] = observed
    # Обидві умови повинні виконуватися для тієї самої оцінки.
    if report["score"] >= threshold and observed == expected:
        report["decision"] = "review"
    else:
        report["decision"] = "other"
    return report
