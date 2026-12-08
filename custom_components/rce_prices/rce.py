"""Market energy price RCE from the PSE API.

No Home Assistant imports (tested offline).

PSE publishes RCE in zł/MWh for each quarter-hour of a business day at
https://api.raporty.pse.pl/api/rce-pln, the next day's prices usually around
14:00. Records carry `dtime_utc`, the UTC end of the quarter-hour.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from statistics import fmean

API_URL = "https://api.raporty.pse.pl/api/rce-pln"
QUARTER = timedelta(minutes=15)
HOUR = timedelta(hours=1)


def day_query(day: date) -> dict[str, str]:
    return {"$filter": f"business_date eq '{day.isoformat()}'"}


def parse(payload: dict) -> dict[datetime, float]:
    """{UTC start of quarter-hour: zł/MWh} from one API response."""
    out: dict[datetime, float] = {}
    for rec in payload.get("value", []):
        try:
            end = datetime.strptime(rec["dtime_utc"][:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
            out[end - QUARTER] = float(rec["rce_pln"])
        except (KeyError, TypeError, ValueError):
            continue
    return out


def complete(quarters: dict[datetime, float]) -> bool:
    """A full business day (92 / 96 / 100 quarter-hours around DST changes)."""
    return len(quarters) >= 92


def quarter_start(moment: datetime) -> datetime:
    moment = moment.astimezone(timezone.utc)
    return moment.replace(minute=moment.minute - moment.minute % 15, second=0, microsecond=0)


def hour_start(moment: datetime) -> datetime:
    return moment.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)


def hour_average(prices: dict[datetime, float], moment: datetime) -> float | None:
    """Average of the four quarter-hours of the clock hour containing `moment`."""
    start = hour_start(moment)
    values = [prices.get(start + QUARTER * i) for i in range(4)]
    return None if None in values else fmean(values)


def schedule(prices: dict[datetime, float], start: datetime, end: datetime, hourly: bool) -> list[dict]:
    """Prices between two instants (local midnights), in zł/kWh, for automations and charts."""
    step = HOUR if hourly else QUARTER
    tz = start.tzinfo
    out = []
    moment, end = start.astimezone(timezone.utc), end.astimezone(timezone.utc)
    while moment < end:
        mwh = hour_average(prices, moment) if hourly else prices.get(moment)
        if mwh is not None:
            out.append({"start": moment.astimezone(tz).isoformat(), "price": round(mwh / 1000, 5)})
        moment += step
    return out


def month_average(days: dict[date, dict[datetime, float]], year: int, month: int) -> tuple[float | None, int]:
    """Arithmetic mean of the month's published quarter-hours, and the number of days."""
    selected = [q for d, q in days.items() if d.year == year and d.month == month and q]
    values = [v for q in selected for v in q.values()]
    return (fmean(values) if values else None), len(selected)
