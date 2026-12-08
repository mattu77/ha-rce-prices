"""Official monthly market price RCEm, read from the PSE web page.

No Home Assistant imports (tested offline).

PSE has no API for RCEm; it publishes it in a table on
https://www.pse.pl/oire/rcem-rynkowa-miesieczna-cena-energii-elektrycznej
around the 11th of the following month, sometimes followed by corrected values
("skorygowana RCEm"). The table has a header row per year, a row per month name,
then an "RCEm" row and a "skorygowana RCEm*" row (price, publication date).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from html.parser import HTMLParser
import re

RCEM_URL = "https://www.pse.pl/oire/rcem-rynkowa-miesieczna-cena-energii-elektrycznej"
MONTHS = {
    "styczeń": 1, "luty": 2, "marzec": 3, "kwiecień": 4, "maj": 5, "czerwiec": 6,
    "lipiec": 7, "sierpień": 8, "wrzesień": 9, "październik": 10, "listopad": 11, "grudzień": 12,
}


@dataclass
class Rcem:
    year: int
    month: int
    price: float  # zł/MWh, the corrected value when there is one
    published: date | None
    original_price: float
    corrected: bool

    @property
    def key(self) -> str:
        return f"{self.year}-{self.month:02d}"


class _Rows(HTMLParser):
    """Collects table rows as lists of cell texts."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[list[str]] = []
        self._row: list[str] | None = None
        self._cell: list[str] | None = None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = []

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._row is not None and self._cell is not None:
            self._row.append(re.sub(r"\s+", " ", "".join(self._cell)).strip())
            self._cell = None
        elif tag == "tr" and self._row is not None:
            self.rows.append(self._row)
            self._row = None

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)


def _number(text: str) -> float | None:
    text = text.replace("\xa0", "").replace(" ", "").replace(",", ".")
    try:
        return float(text)
    except ValueError:
        return None


def _date(text: str) -> date | None:
    m = re.search(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", text)
    return date(int(m[3]), int(m[2]), int(m[1])) if m else None


def parse(html: str) -> list[Rcem]:
    """All published months, oldest first."""
    parser = _Rows()
    parser.feed(html)
    found: dict[tuple[int, int], Rcem] = {}
    year = month = None
    for row in parser.rows:
        cells = [c for c in row if c]
        if not cells:
            continue
        first = cells[0].lower().rstrip("*").strip()
        if len(cells) == 1 and re.fullmatch(r"20\d\d", cells[0]):
            year, month = int(cells[0]), None
        elif len(cells) == 1 and first.rstrip("*").strip() in MONTHS:
            month = MONTHS[first.rstrip("*").strip()]
        elif year and month and len(cells) >= 2:
            price = _number(cells[1])
            if price is None:
                continue
            published = _date(cells[2]) if len(cells) > 2 else None
            if first == "rcem":
                found[(year, month)] = Rcem(year, month, price, published, price, False)
            elif first.startswith("skorygowana") and (year, month) in found:
                entry = found[(year, month)]
                entry.price, entry.published, entry.corrected = price, published, True
    return [found[k] for k in sorted(found)]
