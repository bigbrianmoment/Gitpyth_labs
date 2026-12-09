"""Очищення даних книжкового каталогу та статистичний аналіз."""

import re
from datetime import date

import numpy as np
import pandas as pd
from scipy.stats import pearsonr

GROUPS = {"group-1", "group-2", "group-3", "group-4"}


def _parse_date(value: str) -> date | None:
    """Перевірити точний формат і календарну коректність дати."""
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def _numbers(text: pd.Series) -> pd.Series:
    """Перетворити десяткові коми та числовий текст на числа."""
    normalized = text.str.strip().str.replace(",", ".", regex=False)
    return pd.to_numeric(normalized, errors="coerce").astype(float)


def clean_records(raw: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Відхилити помилкові рядки, прибрати повторення та підрахувати якість."""
    raw = raw.copy().reset_index(drop=True)
    # Залишаємо первинну таблицю незмінною для rejected.csv.
    ids = raw["record_id"].str.strip()
    dates = raw["observed_at"].map(_parse_date)
    groups = raw["group"].str.strip()
    x = _numbers(raw["x"])
    y = _numbers(raw["y"])
    # Дозволений пропуск визначаємо ДО числового перетворення.
    missing_y = raw["y"].str.strip().isin(["", "—"])
    reason = pd.Series("", index=raw.index, dtype="object")

    checks = [
        (ids.eq(""), "Відсутній record_id"),
        (dates.isna(), "Некоректна дата observed_at"),
        (~groups.isin(GROUPS), "Некоректна група"),
        (~np.isfinite(x) | x.lt(0), "Некоректне число x"),
        (~missing_y & (~np.isfinite(y) | y.lt(0)), "Некоректне число y"),
    ]
    # Зберігаємо першу причину згідно з порядком перевірок.
    for invalid, message in checks:
        reason.loc[reason.eq("") & invalid] = message

    valid = reason.eq("")
    rejected = raw.loc[~valid].copy()
    rejected["reason"] = reason.loc[~valid]

    clean = raw.loc[valid].copy()
    clean["record_id"] = ids.loc[valid]
    clean["observed_at"] = dates.loc[valid]
    clean["group"] = groups.loc[valid]
    clean["x"] = x.loc[valid]
    clean["y"] = y.where(~missing_y).loc[valid]
    # Спочатку валідація, потім дублікати: перша ПРИДАТНА поява.
    valid_count = len(clean)
    clean = clean.drop_duplicates(subset="record_id", keep="first").reset_index(
        drop=True
    )
    quality = {
        "raw_count": len(raw),
        "rejected_count": len(rejected),
        "duplicate_count": valid_count - len(clean),
        "clean_count": len(clean),
        "missing_y_count": int(clean["y"].isna().sum()),
    }
    if quality["raw_count"] != sum(
        quality[key] for key in ("rejected_count", "duplicate_count", "clean_count")
    ):
        message = "Порушено баланс кількості записів"
        raise ValueError(message)
    if clean.empty:
        message = "Після очищення немає придатних записів"
        raise ValueError(message)
    return clean, rejected, quality


def group_summary(clean: pd.DataFrame, threshold: float) -> pd.DataFrame:
    """Обчислити кількості, середні, медіани та відбір для кожної групи."""
    # Поріг включний; порівняння з NaN дає False.
    working = clean.assign(above=clean["y"].ge(threshold))
    summary = working.groupby("group", sort=True).agg(
        rows=("y", "size"),
        known_y=("y", "count"),
        mean_y=("y", "mean"),
        median_y=("y", "median"),
        above_count=("above", "sum"),
    )
    summary["missing_y"] = summary["rows"] - summary["known_y"]
    known = summary["known_y"].gt(0)
    if not np.isfinite(summary.loc[known, ["mean_y", "median_y"]].to_numpy()).all():
        message = "Нескінченний або невизначений результат групових обчислень"
        raise ValueError(message)
    return summary.reset_index()[
        ["group", "rows", "known_y", "missing_y", "mean_y", "median_y", "above_count"]
    ]


def numpy_summary(clean: pd.DataFrame) -> dict:
    """Обчислити середнє та стандартне відхилення відомих цін."""
    values = clean["y"].dropna().to_numpy(dtype=float)
    if values.size == 0:
        return {"mean_y": None, "std_y": None}
    if not np.isfinite(values).all():
        message = "Некоректні числа для обчислень NumPy"
        raise ValueError(message)
    # ddof=0 описує розкид у всьому наявному наборі, а не оцінку вибірки.
    with np.errstate(over="ignore", invalid="ignore"):
        mean = float(np.mean(values))
        std = float(np.std(values, ddof=0))
    if not np.isfinite([mean, std]).all():
        message = "Нескінченний або невизначений результат NumPy"
        raise ValueError(message)
    return {"mean_y": mean, "std_y": std}


def correlation(frame: pd.DataFrame) -> dict:
    """Обчислити кореляцію Пірсона тільки за повними парами x та y."""
    # Одна маска зберігає відповідність сторінок і ціни того самого видання.
    pairs = frame.loc[frame["x"].notna() & frame["y"].notna(), ["x", "y"]]
    count = len(pairs)
    if count < 3:
        return {"pairs": count, "r": None, "status": "insufficient_data"}
    if pairs["x"].nunique() == 1 or pairs["y"].nunique() == 1:
        return {"pairs": count, "r": None, "status": "constant_input"}
    x = pairs["x"].to_numpy(dtype=float)
    y = pairs["y"].to_numpy(dtype=float)
    r = float(pearsonr(x, y).statistic)
    if not np.isfinite(r):
        message = "Нескінченний або невизначений коефіцієнт Пірсона"
        raise ValueError(message)
    return {"pairs": count, "r": r, "status": "ok"}


def analyze(
    clean: pd.DataFrame, quality: dict, variant: int, threshold: float
) -> tuple[pd.DataFrame, dict]:
    """Побудувати групове зведення та підсумковий словник для JSON."""
    groups = group_summary(clean, threshold)
    summary = {
        "variant": variant,
        "threshold": threshold,
        "quality": quality,
        "numpy_summary": numpy_summary(clean),
        "correlation": {
            "overall": correlation(clean),
            "by_group": {
                name: correlation(group)
                for name, group in clean.groupby("group", sort=True)
            },
        },
    }
    return groups, summary
