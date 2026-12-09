"""Командний інтерфейс лабораторної роботи №5, варіант 3."""

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

from labs.lab05.analysis import analyze, clean_records
from labs.lab05.parsing import COLUMNS, parse_page
from shared.student import VARIANT_NUMBER

THRESHOLD = 500


def load_pages(input_dir: Path) -> pd.DataFrame:
    """Прочитати рівно дві сторінки UTF-8 у визначеному порядку."""
    records = []
    for name in ("page_1.html", "page_2.html"):
        path = input_dir / name
        try:
            html = path.read_text(encoding="utf-8")
            records.extend(parse_page(html, name))
        except (OSError, UnicodeError, ValueError) as exc:
            message = f"{path}: {exc}"
            raise ValueError(message) from exc
    return pd.DataFrame(records, columns=COLUMNS)


def write_results(
    output_dir: Path,
    clean: pd.DataFrame,
    rejected: pd.DataFrame,
    groups: pd.DataFrame,
    summary: dict,
) -> None:
    """Записати чотири файли лише до нового або порожнього каталогу."""
    # Серіалізуємо JSON до запису, щоб не зберегти NaN чи нескінченність.
    serialized = json.dumps(summary, ensure_ascii=False, indent=4, allow_nan=False)
    if output_dir.exists() and (not output_dir.is_dir() or any(output_dir.iterdir())):
        message = f"Каталог результатів не порожній або не є каталогом: {output_dir}"
        raise ValueError(message)
    path = output_dir
    try:
        output_dir.mkdir(parents=True, exist_ok=True)
        for name, table in (
            ("clean.csv", clean),
            ("rejected.csv", rejected),
            ("group_summary.csv", groups),
        ):
            path = output_dir / name
            # Режим x додатково захищає вже наявні файли від перезапису.
            table.to_csv(path, index=False, encoding="utf-8", mode="x", na_rep="")
        path = output_dir / "summary.json"
        with path.open("x", encoding="utf-8") as file:
            file.write(serialized + "\n")
    except (OSError, ValueError) as exc:
        message = f"Не вдалося записати {path}: {exc}. Результат неповний."
        raise ValueError(message) from exc


def main(argv: list[str] | None = None) -> int:
    """Обробити аргументи, виконати аналіз і повернути код завершення."""
    parser = argparse.ArgumentParser(description="Аналіз книжкового каталогу")
    parser.add_argument("--input-dir", required=True, type=Path, help="Каталог HTML")
    parser.add_argument(
        "--output-dir", required=True, type=Path, help="Каталог результатів"
    )
    args = parser.parse_args(argv)
    if (
        not isinstance(VARIANT_NUMBER, int)
        or isinstance(VARIANT_NUMBER, bool)
        or VARIANT_NUMBER != 3
    ):
        parser.error("Ця лабораторна реалізує лише варіант 3")
    try:
        # Спочатку весь аналіз, лише після успіху створюємо вихідні файли.
        raw = load_pages(args.input_dir)
        clean, rejected, quality = clean_records(raw)
        groups, summary = analyze(clean, quality, VARIANT_NUMBER, THRESHOLD)
    except (OSError, ValueError, ArithmeticError) as exc:
        print(f"Помилка обробки {args.input_dir}: {exc}", file=sys.stderr)
        return 1
    try:
        write_results(args.output_dir, clean, rejected, groups, summary)
    except (OSError, ValueError) as exc:
        print(f"Помилка запису {args.output_dir}: {exc}", file=sys.stderr)
        return 1
    print(f"Результати збережено: {args.output_dir}")
    print(json.dumps(quality, ensure_ascii=False, indent=4))
    return 0


if __name__ == "__main__":
    sys.exit(main())
