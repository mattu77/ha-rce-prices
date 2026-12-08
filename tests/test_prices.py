"""Offline tests of the RCE and RCEm parsing.

Run with:  python3 tests/test_prices.py
"""
import importlib.util
import pathlib
import sys
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

ROOT = pathlib.Path(__file__).resolve().parent
PKG = ROOT.parent / "custom_components" / "rce_prices"
WAW = ZoneInfo("Europe/Warsaw")


def load(name):
    spec = importlib.util.spec_from_file_location(name, PKG / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


rce = load("rce")
rcem = load("rcem")


def payload(day, base=100.0):
    start = datetime(day.year, day.month, day.day, tzinfo=WAW).astimezone(timezone.utc)
    return {"value": [
        {"dtime_utc": (start + timedelta(minutes=15 * (i + 1))).strftime("%Y-%m-%d %H:%M:%S"),
         "rce_pln": base + i, "business_date": day.isoformat()}
        for i in range(96)
    ]}


def test_rce():
    day = date(2026, 12, 8)
    q = rce.parse(payload(day))
    assert rce.complete(q)
    assert q[datetime(2026, 12, 8, tzinfo=WAW).astimezone(timezone.utc)] == 100.0
    moment = datetime(2026, 12, 8, 0, 40, tzinfo=WAW)
    assert q[rce.quarter_start(moment)] == 102.0
    assert rce.hour_average(q, moment) == 101.5
    assert rce.hour_average(q, datetime(2026, 12, 9, 0, 10, tzinfo=WAW)) is None
    bounds = (datetime(2026, 12, 8, tzinfo=WAW), datetime(2026, 12, 9, tzinfo=WAW))
    hourly = rce.schedule(q, *bounds, hourly=True)
    assert len(hourly) == 24 and hourly[0] == {"start": "2026-12-08T00:00:00+01:00", "price": 0.1015}
    assert len(rce.schedule(q, *bounds, hourly=False)) == 96
    avg, days = rce.month_average({day: q, date(2026, 11, 30): {}}, 2026, 12)
    assert avg == 100 + 95 / 2 and days == 1


def test_dst_day():
    # 25 Oct 2026: 25 hours; schedule must cover them all
    start, end = datetime(2026, 10, 25, tzinfo=WAW), datetime(2026, 10, 26, tzinfo=WAW)
    q, t = {}, start.astimezone(timezone.utc)
    while t < end.astimezone(timezone.utc):
        q[t] = 1.0
        t += rce.QUARTER
    assert len(q) == 100 and rce.complete(q)
    assert len(rce.schedule(q, start, end, hourly=True)) == 25


def test_rcem():
    months = rcem.parse((ROOT / "rcem_fixture.html").read_text(encoding="utf-8"))
    by = {m.key: m for m in months}
    assert by["2026-01"].price == 551.96 and not by["2026-01"].corrected
    feb = by["2026-02"]
    assert feb.corrected and feb.price == 331.39 and feb.original_price == 339.01
    assert feb.published == date(2026, 6, 11)
    assert by["2025-10"].price == 330.27  # second correction wins
    assert months[-1].key == "2026-10" and months[-1].price == 439.78
    assert months == sorted(months, key=lambda m: (m.year, m.month))


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
