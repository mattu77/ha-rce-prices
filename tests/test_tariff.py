"""Offline tests of the tariff tables, zones and net-billing math.

Run with:  python3 tests/test_tariff.py
"""
import importlib.util
import pathlib
import sys
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

PKG = pathlib.Path(__file__).resolve().parent.parent / "custom_components" / "pge_tariff"


def load(name):
    spec = importlib.util.spec_from_file_location(name, PKG / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


tf = load("tariff")
rce = load("rce")
WAW = ZoneInfo("Europe/Warsaw")


def zone(group, local, winter=True):
    moment = local.replace(tzinfo=WAW)
    return tf.zone_at(group, tf.zone_clock(moment, winter, WAW))


def test_easter_and_holidays():
    assert tf.easter(2026) == date(2026, 4, 5)
    assert tf.easter(2027) == date(2027, 3, 28)
    h = tf.holidays(2026)
    assert date(2026, 4, 6) in h  # Easter Monday
    assert date(2026, 6, 4) in h  # Corpus Christi
    assert date(2026, 5, 24) in h  # Pentecost
    assert date(2026, 12, 24) in h
    assert date(2026, 12, 8) not in h


def test_g12_winter():
    # Tuesday 8 Dec 2026, winter: night 13-15 and 22-6
    assert zone("G12", datetime(2026, 12, 8, 12, 59)) == "S1"
    assert zone("G12", datetime(2026, 12, 8, 13, 0)) == "S2"
    assert zone("G12", datetime(2026, 12, 8, 15, 0)) == "S1"
    assert zone("G12", datetime(2026, 12, 8, 21, 59)) == "S1"
    assert zone("G12", datetime(2026, 12, 8, 22, 0)) == "S2"
    assert zone("G12", datetime(2026, 12, 8, 5, 59)) == "S2"
    assert zone("G12", datetime(2026, 12, 8, 6, 0)) == "S1"
    assert zone("G12", datetime(2026, 12, 12, 10, 0)) == "S1"  # Saturday: G12 has no weekend zone


def test_g12_summer_winter_clock():
    # July, CEST = CET + 1 h; zone clock on CET: night 15-17 CET = 16-18 local
    assert zone("G12", datetime(2026, 7, 7, 15, 30)) == "S1"
    assert zone("G12", datetime(2026, 7, 7, 16, 30)) == "S2"
    assert zone("G12", datetime(2026, 7, 7, 17, 30)) == "S2"
    assert zone("G12", datetime(2026, 7, 7, 18, 0)) == "S1"
    assert zone("G12", datetime(2026, 7, 7, 22, 30)) == "S1"  # 21:30 CET
    assert zone("G12", datetime(2026, 7, 7, 23, 0)) == "S2"
    assert zone("G12", datetime(2026, 7, 7, 6, 30)) == "S2"  # 5:30 CET
    # Meter that follows summer time
    assert zone("G12", datetime(2026, 7, 7, 15, 30), winter=False) == "S2"
    assert zone("G12", datetime(2026, 7, 7, 17, 30), winter=False) == "S1"


def test_g12w_g12n():
    assert zone("G12w", datetime(2026, 12, 12, 10, 0)) == "S2"  # Saturday
    assert zone("G12w", datetime(2026, 12, 13, 10, 0)) == "S2"  # Sunday
    assert zone("G12w", datetime(2026, 12, 25, 10, 0)) == "S2"  # Christmas (Friday)
    assert zone("G12w", datetime(2026, 12, 8, 10, 0)) == "S1"
    assert zone("G12w", datetime(2026, 12, 8, 14, 0)) == "S2"
    assert zone("G12n", datetime(2026, 12, 12, 14, 0)) == "S1"  # Saturday is a working-day schedule
    assert zone("G12n", datetime(2026, 12, 12, 2, 0)) == "S2"
    assert zone("G12n", datetime(2026, 12, 13, 14, 0)) == "S2"  # Sunday
    assert zone("G12n", datetime(2026, 12, 8, 4, 59)) == "S2"
    assert zone("G12n", datetime(2026, 12, 8, 5, 0)) == "S1"
    assert zone("G12n", datetime(2026, 12, 8, 0, 30)) == "S1"
    assert zone("G11", datetime(2026, 12, 8, 3, 0)) == "S1"


def test_next_change():
    moment = datetime(2026, 12, 8, 12, 10, tzinfo=WAW)
    when, to = tf.next_zone_change("G12", moment, True, WAW)
    assert when == datetime(2026, 12, 8, 13, 0, tzinfo=WAW) and to == "S2"
    when, to = tf.next_zone_change("G12w", datetime(2026, 12, 11, 23, 0, tzinfo=WAW), True, WAW)
    assert when == datetime(2026, 12, 14, 6, 0, tzinfo=WAW) and to == "S1"  # Friday night -> Monday
    assert tf.next_zone_change("G11", moment, True, WAW) is None


def test_prices():
    t, outdated = tf.tariff_for(date(2026, 12, 8))
    assert not outdated
    p = tf.prices(t, "G11", "S1")
    assert round(p.total_net, 4) == round(0.4982 + 0.005 + 0.3469 + 0.0331 + 0.0073 + 0.0030, 4)
    assert round((p.energy + p.excise) * 1.23, 4) == 0.6189  # PGE's published gross G11 energy price
    p = tf.prices(t, "G12", "S2")
    assert round(p.distribution, 4) == 0.1199
    p = tf.prices(t, "G12", "S1", {"S1": 0.6})
    assert p.energy == 0.6
    fixed = tf.fixed_monthly(t, "G12", 3, 2, True, "above_2800")
    assert fixed["total_net"] == round(14.40 + 2.25 + 6.88 + 24.05, 2)
    assert tf.tariff_for(date(2027, 1, 2))[1]


def payload(day, start_price=100.0):
    start = datetime(day.year, day.month, day.day, tzinfo=WAW).astimezone(timezone.utc)
    out = []
    for i in range(96):
        end = start + timedelta(minutes=15 * (i + 1))
        out.append({"dtime_utc": end.strftime("%Y-%m-%d %H:%M:%S"), "rce_pln": start_price + i,
                    "business_date": day.isoformat()})
    return {"value": out}


def test_rce():
    day = date(2026, 12, 8)
    q = rce.parse(payload(day))
    assert rce.complete(q)
    first = datetime(2026, 12, 8, 0, 0, tzinfo=WAW).astimezone(timezone.utc)
    assert q[first] == 100.0
    moment = datetime(2026, 12, 8, 0, 40, tzinfo=WAW)
    assert rce.settlement_price(q, moment, rce.MODE_QUARTER, None) == 102.0
    assert rce.settlement_price(q, moment, rce.MODE_HOURLY, None) == 101.5
    assert round(rce.deposit_value(101.5, 1.23, True), 6) == round(0.1015 * 1.23, 6)
    assert rce.deposit_value(-50, 1.23, True) == 0
    assert rce.deposit_value(-50, 1.0, False) == -0.05
    sched = rce.schedule(q, datetime(2026, 12, 8, tzinfo=WAW), datetime(2026, 12, 9, tzinfo=WAW),
                         rce.MODE_HOURLY, 1.0, True, None)
    assert len(sched) == 24 and sched[0]["start"].startswith("2026-12-08T00:00:00+01:00")
    assert rce.month_average({day: q}, 2026, 12) == 100 + 95 / 2


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
