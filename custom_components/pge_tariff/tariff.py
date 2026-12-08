"""PGE tariff tables, time zones and price arithmetic.

No Home Assistant imports, so it can be tested offline (tests/test_tariff.py).

Sources (both approved by the President of URE):
- Energy sales: "Taryfa dla energii elektrycznej PGE Obrót S.A." for 2026,
  decision DRE.WRE.4211.55.10.2025.JTr of 17 Dec 2025 (Biuletyn Branżowy URE
  Energia elektryczna nr 267/2025), point 5 (net prices), point 1.6 (VAT and
  excise are not included and are added on top), changed by decision
  DRE.WRE.4211.38.2026.JTr of 17 Nov 2026 (nr 203/2026), point 5.2 (monthly
  subscription fee, prosumer / other).
- Distribution: "Taryfa dla dystrybucji energii elektrycznej PGE Dystrybucja
  S.A." for 2026, decision DRE.WRE.4211.50.7.2025.JTr of 17 Dec 2025 (nr
  269/2025), points 2.2.6-2.2.8 and 2.2.11 (time zones), 7.9 (G groups), 7.10-7.13
  (quality, OZE, cogeneration and capacity fees).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone

GROUPS = ("G11", "G12", "G12w", "G12n")
ZONE_NAMES = {"S1": "day", "S2": "night"}  # G11 has only S1 (all day)
VAT = 0.23
EXCISE = 0.005  # zł/kWh, akcyza 5 zł/MWh, charged on top of the tariff price
CET = timezone(timedelta(hours=1), "CET")


@dataclass(frozen=True)
class TariffData:
    """Net rates in zł/kWh (per-kWh items) or zł/month (fixed items)."""

    valid_from: date
    valid_until: date
    energy: dict[str, dict[str, float]]
    network_variable: dict[str, dict[str, float]]
    quality: float
    oze: float
    cogeneration: float
    network_fixed: dict[str, tuple[float, float]]  # (1-phase, 3-phase)
    distribution_subscription: dict[int, float]  # billing period in months -> zł/month
    sales_subscription: dict[str, float]  # "prosumer" / "other" -> zł/month
    capacity_fee: dict[str, float]  # annual consumption band -> zł/month
    sources: tuple[str, ...] = field(default=())


TARIFF_2026 = TariffData(
    valid_from=date(2026, 1, 1),
    valid_until=date(2026, 12, 31),
    energy={
        "G11": {"S1": 0.4982},
        "G12": {"S1": 0.5656, "S2": 0.3718},
        "G12w": {"S1": 0.5821, "S2": 0.4235},
        "G12n": {"S1": 0.5511, "S2": 0.3912},
    },
    network_variable={
        "G11": {"S1": 0.3469},
        "G12": {"S1": 0.4014, "S2": 0.0765},
        "G12w": {"S1": 0.4276, "S2": 0.0845},
        "G12n": {"S1": 0.3470, "S2": 0.0347},
    },
    quality=0.0331,
    oze=0.0073,
    cogeneration=0.0030,
    network_fixed={
        "G11": (5.50, 9.98),
        "G12": (8.50, 14.40),
        "G12w": (9.15, 14.98),
        "G12n": (8.50, 14.40),
    },
    distribution_subscription={1: 4.50, 2: 2.25, 6: 0.75},
    sales_subscription={"prosumer": 6.88, "other": 4.59},
    capacity_fee={"below_500": 4.29, "500_1200": 10.31, "1200_2800": 17.18, "above_2800": 24.05},
    sources=(
        "PGE Obrót S.A. tariff 2026, URE DRE.WRE.4211.55.10.2025.JTr (17.12.2025), "
        "change DRE.WRE.4211.38.2026.JTr (17.11.2026)",
        "PGE Dystrybucja S.A. tariff 2026, URE DRE.WRE.4211.50.7.2025.JTr (17.12.2025)",
    ),
)

TARIFFS = (TARIFF_2026,)


def tariff_for(day: date) -> tuple[TariffData, bool]:
    """The tariff in force on `day`, and whether it is outdated (newest one expired)."""
    for tariff in sorted(TARIFFS, key=lambda t: t.valid_from, reverse=True):
        if tariff.valid_from <= day:
            return tariff, day > tariff.valid_until
    return TARIFFS[0], False


# --- statutory holidays (dni ustawowo wolne od pracy) -------------------------


def easter(year: int) -> date:
    """Gregorian Easter Sunday (anonymous algorithm)."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month, day = divmod(h + l - 7 * m + 114, 31)
    return date(year, month, day + 1)


def holidays(year: int) -> set[date]:
    e = easter(year)
    days = {
        date(year, 1, 1), date(year, 1, 6), date(year, 5, 1), date(year, 5, 3),
        date(year, 8, 15), date(year, 11, 1), date(year, 11, 11),
        date(year, 12, 25), date(year, 12, 26),
        e, e + timedelta(days=1), e + timedelta(days=49), e + timedelta(days=60),
    }
    if year >= 2025:
        days.add(date(year, 12, 24))  # Christmas Eve, a public holiday since 2025
    return days


def is_holiday(day: date) -> bool:
    return day in holidays(day.year)


# --- time zones -----------------------------------------------------------------


def zone_clock(moment: datetime, winter_time: bool, local_tz) -> datetime:
    """The time the meter's zone clock shows.

    Tariff point 2.2.11: zone clocks are set to winter time (CET) all year and
    are not moved for summer time, unless the meter switches zones itself.
    """
    return moment.astimezone(CET if winter_time else local_tz)


def zone_at(group: str, clock: datetime) -> str:
    """'S1' (day) or 'S2' (night) for a zone-clock time."""
    if group == "G11":
        return "S1"
    day = clock.date()
    hour = clock.hour
    if group == "G12n":
        if day.weekday() == 6 or is_holiday(day):
            return "S2"
        return "S2" if 1 <= hour < 5 else "S1"
    if group == "G12w" and (day.weekday() >= 5 or is_holiday(day)):
        return "S2"
    # G12 and G12w on working days
    summer = 4 <= day.month <= 9
    afternoon = (15, 17) if summer else (13, 15)
    if hour >= 22 or hour < 6 or afternoon[0] <= hour < afternoon[1]:
        return "S2"
    return "S1"


def next_zone_change(group: str, moment: datetime, winter_time: bool, local_tz) -> tuple[datetime, str] | None:
    """When the zone changes next (zones change on full hours) and to which zone."""
    if group == "G11":
        return None
    current = zone_at(group, zone_clock(moment, winter_time, local_tz))
    step = moment.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
    for _ in range(24 * 8):
        step += timedelta(hours=1)
        zone = zone_at(group, zone_clock(step, winter_time, local_tz))
        if zone != current:
            return step, zone
    return None


# --- prices ------------------------------------------------------------------------


CAPACITY_BANDS = ("below_500", "500_1200", "1200_2800", "above_2800")


@dataclass
class Prices:
    zone: str
    energy: float  # sales price from the tariff, net
    excise: float
    network_variable: float
    quality: float
    oze: float
    cogeneration: float

    @property
    def distribution(self) -> float:
        return self.network_variable + self.quality + self.oze + self.cogeneration

    @property
    def total_net(self) -> float:
        return self.energy + self.excise + self.distribution

    @property
    def total_gross(self) -> float:
        return self.total_net * (1 + VAT)


def prices(tariff: TariffData, group: str, zone: str, energy_override: dict[str, float] | None = None) -> Prices:
    energy = (energy_override or {}).get(zone) or tariff.energy[group][zone]
    return Prices(
        zone=zone,
        energy=energy,
        excise=EXCISE,
        network_variable=tariff.network_variable[group][zone],
        quality=tariff.quality,
        oze=tariff.oze,
        cogeneration=tariff.cogeneration,
    )


def fixed_monthly(tariff: TariffData, group: str, phases: int, billing_months: int, prosumer: bool, capacity_band: str) -> dict[str, float]:
    """Monthly fixed fees, net, zł/month."""
    parts = {
        "network_fixed": tariff.network_fixed[group][0 if phases == 1 else 1],
        "distribution_subscription": tariff.distribution_subscription.get(billing_months, tariff.distribution_subscription[1]),
        "sales_subscription": tariff.sales_subscription["prosumer" if prosumer else "other"],
        "capacity_fee": tariff.capacity_fee.get(capacity_band, tariff.capacity_fee["above_2800"]),
    }
    parts["total_net"] = round(sum(parts.values()), 2)
    parts["total_gross"] = round(parts["total_net"] * (1 + VAT), 2)
    return parts
