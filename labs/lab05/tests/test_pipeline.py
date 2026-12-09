"""Автоматизовані перевірки парсингу, очищення, статистик та CLI."""

import json
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

from labs.lab05 import analysis, main
from labs.lab05.parsing import COLUMNS, parse_page

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "variant_03"


def record(index: int, **changes) -> dict:
    """Створити один первинний рядок із можливістю заміни полів."""
    row = {
        "source_file": "page_1.html",
        "card_index": index,
        "record_id": f"demo-{index}",
        "observed_at": "2026-10-19",
        "group": "group-1",
        "x": str(index),
        "y": "30",
    }
    row.update(changes)
    return row


def clean_rows(*rows: dict):
    """Передати первинні записи на справжнє очищення."""
    return analysis.clean_records(pd.DataFrame(rows, columns=COLUMNS))


def test_parse_page():
    """Знайти лише картки контейнера та зберегти первинний текст."""
    html = """
    <article class="measurement" data-id="outside"><span class="y">999</span></article>
    <main id="measurements">
      <article class="measurement featured" data-id="demo">
        <time datetime="2026-10-19">Інший текст</time>
        <span class="group">group-1</span><span class="x">12,5</span>
      </article>
      <article class="measurement"><span class="y"> — </span></article>
    </main>
    """
    rows = parse_page(html, "page_1.html")
    assert rows == [
        {
            "source_file": "page_1.html",
            "card_index": 1,
            "record_id": "demo",
            "observed_at": "2026-10-19",
            "group": "group-1",
            "x": "12,5",
            "y": "",
        },
        {
            "source_file": "page_1.html",
            "card_index": 2,
            "record_id": "",
            "observed_at": "",
            "group": "",
            "x": "",
            "y": "—",
        },
    ]


@pytest.mark.parametrize("html", ["<p>Текст</p>", '<main id="measurements"></main>'])
def test_missing_cards(html):
    """Відхилити сторінку без потрібної структури."""
    with pytest.raises(ValueError, match="картки"):
        parse_page(html, "page_1.html")


def test_cleaning():
    """Розрізнити десяткову кому, нуль, дозволений пропуск та помилку."""
    clean, rejected, quality = clean_rows(
        record(1, x="0", y="12,5"),
        record(2, y="—"),
        record(3, y=""),
        record(4, y="abc"),
        record(5, y="0"),
    )
    assert clean["record_id"].tolist() == ["demo-1", "demo-2", "demo-3", "demo-5"]
    assert clean["x"].iloc[0] == 0
    assert clean["y"].iloc[0] == 12.5
    assert clean["y"].iloc[-1] == 0
    assert clean["y"].isna().sum() == 2
    assert rejected["reason"].tolist() == ["Некоректне число y"]
    assert rejected["y"].tolist() == ["abc"]
    assert quality == {
        "raw_count": 5,
        "rejected_count": 1,
        "duplicate_count": 0,
        "clean_count": 4,
        "missing_y_count": 2,
    }


@pytest.mark.parametrize(
    ("field", "value", "reason"),
    [
        ("record_id", " ", "record_id"),
        ("observed_at", "2026-02-30", "observed_at"),
        ("observed_at", "2026-1-01", "observed_at"),
        ("group", "group-5", "група"),
        ("x", "", "число x"),
        ("x", "-1", "число x"),
        ("x", "NaN", "число x"),
        ("x", "inf", "число x"),
        ("y", "-1", "число y"),
        ("y", "NaN", "число y"),
        ("y", "inf", "число y"),
    ],
)
def test_invalid_fields(field, value, reason):
    """Перевірити відхилення некоректних обов'язкових полів і чисел."""
    clean, rejected, quality = clean_rows(record(1), record(2, **{field: value}))
    assert len(clean) == 1
    assert reason in rejected["reason"].iloc[0]
    assert quality["rejected_count"] == 1


def test_duplicates():
    """Зберегти першу придатну появу, а не перший помилковий рядок."""
    clean, rejected, quality = clean_rows(
        record(1, record_id="same", y="abc"),
        record(2, record_id="same", y="500"),
        record(3, record_id="same", y="900", source_file="page_2.html"),
    )
    assert clean["card_index"].tolist() == [2]
    assert clean["y"].tolist() == [500.0]
    assert len(rejected) == 1
    assert quality["duplicate_count"] == 1
    assert quality["raw_count"] == 3


def test_control_example():
    """Відтворити контрольний приклад методички з порогом 30."""
    clean, rejected, quality = clean_rows(
        record(1, y="10"), record(2, y=""), record(3, y="30")
    )
    groups, summary = analysis.analyze(clean, quality, 3, 30)
    assert rejected.empty
    assert groups.iloc[0].to_dict() == {
        "group": "group-1",
        "rows": 3,
        "known_y": 2,
        "missing_y": 1,
        "mean_y": 20.0,
        "median_y": 20.0,
        "above_count": 1,
    }
    assert summary["numpy_summary"] == {"mean_y": 20.0, "std_y": 10.0}
    expected = {"pairs": 2, "r": None, "status": "insufficient_data"}
    assert summary["correlation"] == {
        "overall": expected,
        "by_group": {"group-1": expected},
    }


def test_negative_correlation():
    """Перевірити повністю обернений лінійний зв'язок."""
    clean, _, _ = clean_rows(record(1, y="3"), record(2, y="2"), record(3, y="1"))
    result = analysis.correlation(clean)
    assert result["pairs"] == 3
    assert result["status"] == "ok"
    assert result["r"] == pytest.approx(-1)


def test_pair_alignment():
    """Пропуск ціни не повинен зміщувати відповідність x та y."""
    clean, _, _ = clean_rows(
        record(1, y="3"), record(2, y=""), record(3, y="2"), record(5, y="1")
    )
    assert analysis.correlation(clean)["r"] == pytest.approx(-1)


@pytest.mark.parametrize("field", ["x", "y"])
def test_constant_input(field):
    """Не обчислювати кореляцію для сталого стовпця."""
    rows = [
        record(i, y=str(i), **({"x": "1"} if field == "x" else {})) for i in (1, 2, 3)
    ]
    if field == "y":
        for row in rows:
            row["y"] = "1"
    clean, _, _ = clean_rows(*rows)
    assert analysis.correlation(clean) == {
        "pairs": 3,
        "r": None,
        "status": "constant_input",
    }


def test_all_missing():
    """Зберегти групу навіть за відсутності всіх цін."""
    clean, _, quality = clean_rows(record(1, y=""), record(2, y="—"))
    groups, summary = analysis.analyze(clean, quality, 3, 500)
    assert groups["known_y"].tolist() == [0]
    assert groups["above_count"].tolist() == [0]
    assert groups["mean_y"].isna().all()
    assert groups["median_y"].isna().all()
    assert summary["numpy_summary"] == {"mean_y": None, "std_y": None}
    assert summary["correlation"]["overall"] == {
        "pairs": 0,
        "r": None,
        "status": "insufficient_data",
    }


def test_no_valid_rows():
    """Завершити очищення помилкою, якщо всі записи непридатні."""
    with pytest.raises(ValueError, match="немає придатних"):
        clean_rows(record(1, x="-1"))


def test_numpy_overflow():
    """Не дозволяти нескінченні результати статистичних обчислень."""
    clean, _, _ = clean_rows(record(1, y="1e308"), record(2, y="1e308"))
    with pytest.raises(ValueError, match="NumPy"):
        analysis.numpy_summary(clean)


def test_nonfinite_correlation(monkeypatch):
    """Відхилити некоректний результат бібліотеки SciPy."""
    clean, _, _ = clean_rows(record(1, y="1"), record(2, y="2"), record(3, y="3"))
    monkeypatch.setattr(
        analysis, "pearsonr", lambda *_: SimpleNamespace(statistic=float("nan"))
    )
    with pytest.raises(ValueError, match="Пірсона"):
        analysis.correlation(clean)


def test_full_run(tmp_path):
    """Перевірити фактичні HTML варіанта 3 і чотири вихідні файли."""
    output = tmp_path / "results"
    assert main.main(["--input-dir", str(DATA_DIR), "--output-dir", str(output)]) == 0
    assert {p.name for p in output.iterdir()} == {
        "clean.csv",
        "rejected.csv",
        "group_summary.csv",
        "summary.json",
    }
    summary = json.loads((output / "summary.json").read_text(encoding="utf-8"))
    assert summary["variant"] == 3
    assert summary["threshold"] == 500
    assert summary["quality"] == {
        "raw_count": 40,
        "rejected_count": 4,
        "duplicate_count": 2,
        "clean_count": 34,
        "missing_y_count": 2,
    }
    assert summary["numpy_summary"]["mean_y"] == pytest.approx(490.625)
    assert summary["numpy_summary"]["std_y"] == pytest.approx(230.2978709736588)
    assert summary["correlation"]["overall"]["r"] == pytest.approx(-0.7972356251287593)
    assert summary["correlation"]["by_group"]["group-4"] == {
        "pairs": 8,
        "r": None,
        "status": "constant_input",
    }
    groups = pd.read_csv(output / "group_summary.csv")
    assert groups["rows"].tolist() == [9, 9, 8, 8]
    assert groups["known_y"].tolist() == [8, 8, 8, 8]
    assert groups["above_count"].tolist() == [4, 4, 4, 5]
    clean = pd.read_csv(output / "clean.csv")
    assert len(clean) == 34
    assert clean["record_id"].is_unique
    assert clean["y"].isna().sum() == 2
    assert clean.loc[clean["record_id"].eq("V03-001"), "source_file"].tolist() == [
        "page_1.html"
    ]


def test_nonempty_output(tmp_path, capsys):
    """Захистити наявні файли результатів від перезапису."""
    output = tmp_path / "results"
    output.mkdir()
    marker = output / "clean.csv"
    marker.write_text("previous", encoding="utf-8")
    assert main.main(["--input-dir", str(DATA_DIR), "--output-dir", str(output)]) == 1
    assert marker.read_text(encoding="utf-8") == "previous"
    assert "не порожній" in capsys.readouterr().err


@pytest.mark.parametrize("bad_content", [None, b"\xff", b"<html></html>"])
def test_bad_input(tmp_path, capsys, bad_content):
    """Не створювати результати за відсутньої або пошкодженої сторінки."""
    input_dir = tmp_path / "input"
    input_dir.mkdir()
    (input_dir / "page_1.html").write_bytes((DATA_DIR / "page_1.html").read_bytes())
    if bad_content is not None:
        (input_dir / "page_2.html").write_bytes(bad_content)
    output = tmp_path / "output"
    assert main.main(["--input-dir", str(input_dir), "--output-dir", str(output)]) == 1
    assert not output.exists()
    assert "page_2.html" in capsys.readouterr().err


def test_failed_write(tmp_path, monkeypatch, capsys):
    """Повідомити про неповний результат, якщо запис одного файла не вдався."""
    original = pd.DataFrame.to_csv

    def fail_second(self, path, **kwargs):
        if Path(path).name == "rejected.csv":
            message = "Тестова помилка запису"
            raise OSError(message)
        return original(self, path, **kwargs)

    monkeypatch.setattr(pd.DataFrame, "to_csv", fail_second)
    output = tmp_path / "output"
    assert main.main(["--input-dir", str(DATA_DIR), "--output-dir", str(output)]) == 1
    captured = capsys.readouterr()
    assert "Результат неповний" in captured.err
    assert "rejected.csv" in captured.err
    assert "Результати збережено" not in captured.out
