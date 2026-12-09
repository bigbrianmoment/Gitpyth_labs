"""Виділення первинних записів із навчальних HTML-сторінок."""

from bs4 import BeautifulSoup
from bs4.element import Tag

CARD_SELECTOR = "main#measurements article.measurement"
COLUMNS = ["source_file", "card_index", "record_id", "observed_at", "group", "x", "y"]


def _text(card: Tag, selector: str) -> str:
    """Прочитати текст поля картки або повернути порожній рядок."""
    element = card.select_one(selector)
    return element.get_text(" ", strip=True) if element is not None else ""


def parse_page(html: str, source_file: str) -> list[dict]:
    """Перетворити HTML на список первинних записів без очищення чисел."""
    soup = BeautifulSoup(html, "html.parser")
    # Межа пошуку не дозволяє службовим елементам потрапити до таблиці.
    cards = soup.select(CARD_SELECTOR)
    if not cards:
        message = f"{source_file}: відсутній контейнер або картки measurement"
        raise ValueError(message)

    records = []
    for index, card in enumerate(cards, start=1):
        time = card.select_one("time")
        # Беремо атрибути, а не видимий заголовок чи підпис дати.
        records.append(
            {
                "source_file": source_file,
                "card_index": index,
                "record_id": str(card.get("data-id", "")).strip(),
                "observed_at": str(time.get("datetime", "")).strip() if time else "",
                "group": _text(card, ".group"),
                "x": _text(card, ".x"),
                "y": _text(card, ".y"),
            }
        )
    return records
