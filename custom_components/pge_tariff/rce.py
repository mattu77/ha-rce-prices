"""Market energy price (RCE) from PSE and the net-billing value of fed-in energy.

No Home Assistant imports (tested offline).

PSE publishes RCE in zł/MWh for each quarter-hour of a business day at
https://api.raporty.pse.pl/api/rce-pln, the next day's prices usually around
14:00. Records carry `dtime_utc`, the UTC end of the quarter-hour.

Net-billing (ustawa o OZE, art. 4b): energy a prosumer feeds in is valued at the
market price and credited to the prosumer deposit. The settlement price is the
hourly RCE (the clock hour average of its four quarter-hours) or, for prosumers
who stayed on monthly settlement, the monthly RCEm. Since the amendment in force
from 28 Dec 2024 the deposit value is multiplied by the correction factor 1.23.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from statistics import fmean

API_URL = "https://api.raporty.pse.pl/api/rce-pln"
QUARTER = timedelta(minutes=15)

MODE_HOURLY = "hourly"
MODE_QUARTER = "quarter_hour"
MODE_MONTHLY = "monthly"
MODES = (MODE_HOURLY, MODE_QUARTER, MODE_MONTHLY)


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


def hour_average(prices: dict[datetime, float], moment: datetime) -> float | None:
    """Average of the four quarter-hours of the clock hour containing `moment`."""
    start = moment.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
    values = [prices[start + QUARTER * i] for i in range(4) if start + QUARTER * i in prices]
    return fmean(values) if len(values) == 4 else None


def settlement_price(prices: dict[datetime, float], moment: datetime, mode: str, monthly: float | None) -> float | None:
    """RCE in zł/MWh that values energy fed in at `moment`."""
    if mode == MODE_MONTHLY:
        return monthly
    if mode == MODE_QUARTER:
        return prices.get(quarter_start(moment))
    return hour_average(prices, moment)


def deposit_value(price_mwh: float | None, coefficient: float, clamp_negative: bool) -> float | None:
    """Value credited to the deposit per fed-in kWh, zł/kWh."""
    if price_mwh is None:
        return None
    if clamp_negative and price_mwh < 0:
        price_mwh = 0.0
    return price_mwh / 1000 * coefficient


def schedule(prices: dict[datetime, float], day_start: datetime, day_end: datetime, mode: str,
             coefficient: float, clamp_negative: bool, monthly: float | None) -> list[dict]:
    """Per-interval deposit values between two instants, for automations and charts."""
    step = QUARTER if mode == MODE_QUARTER else timedelta(hours=1)
    out = []
    moment, end = day_start.astimezone(timezone.utc), day_end.astimezone(timezone.utc)
    while moment < end:
        value = deposit_value(settlement_price(prices, moment, mode, monthly), coefficient, clamp_negative)
        if value is not None:
            out.append({"start": moment.astimezone(day_start.tzinfo).isoformat(), "price": round(value, 4)})
        moment += step
    return out


def month_average(days: dict[date, dict[datetime, float]], year: int, month: int) -> float | None:
    """Arithmetic mean of all RCE quarter-hours of the month published so far."""
    values = [v for d, q in days.items() if d.year == year and d.month == month for v in q.values()]
    return fmean(values) if values else None
