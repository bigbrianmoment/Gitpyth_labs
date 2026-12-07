"""Консольний інтерфейс аналізу вразливостей NVD."""

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from labs.lab04 import analysis, api_client
from shared.student import VARIANT_NUMBER


def load_response(path: str | Path) -> Any:
    """Прочитати локальну JSON-відповідь у кодуванні UTF-8."""
    return json.loads(Path(path).read_text(encoding="utf-8"))


def main(argv: list[str] | None = None) -> int:
    """Прийняти аргументи, отримати дані та вивести JSON-звіт."""
    # --cve обов'язковий; --input перемикає програму на локальний режим.
    parser = argparse.ArgumentParser(description="Аналіз CVE за даними NVD")
    parser.add_argument("--cve", required=True, help="Ідентифікатор CVE")
    parser.add_argument("--input", type=Path, help="Локальна відповідь NVD у JSON")
    args = parser.parse_args(argv)
    # Перевіряємо весь ідентифікатор, а не лише його початок.
    if not re.fullmatch(r"CVE-[0-9]{4}-[0-9]{4,}", args.cve):
        parser.error("Некоректний формат CVE")
    # Номер варіанта імпортується зі спільного файла репозиторію.
    if not analysis.valid_variant(VARIANT_NUMBER):
        print(
            "Помилка: номер варіанта має бути цілим числом від 1 до 15",
            file=sys.stderr,
        )
        return 2
    try:
        # Локальний режим не повинен викликати HTTP-клієнт.
        if args.input is not None:
            payload = load_response(args.input)
        else:
            payload = api_client.fetch_response(args.cve)
        # Отримання даних завершено; далі працюємо лише зі словниками.
        record = analysis.extract_record(payload, args.cve)
        report = analysis.build_report(record, args.cve, VARIANT_NUMBER)
    # Помилки спрямовуємо у stderr, залишаючи stdout для JSON-звіту.
    except api_client.ApiError as error:
        print(f"Помилка: {error}", file=sys.stderr)
        return 1
    except (OSError, UnicodeError):
        print("Помилка: не вдалося прочитати локальний файл", file=sys.stderr)
        return 1
    except json.JSONDecodeError:
        print("Помилка: некоректний JSON у локальному файлі", file=sys.stderr)
        return 1
    except ValueError as error:
        print(f"Помилка даних: {error}", file=sys.stderr)
        return 1
    # ensure_ascii=False зберігає кирилицю, allow_nan=False забороняє NaN.
    print(json.dumps(report, ensure_ascii=False, indent=4, allow_nan=False))
    return 0


# При імпорті модуля програма не запускається.
if __name__ == "__main__":
    raise SystemExit(main())
