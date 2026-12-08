# PGE Tariff for Home Assistant

Current electricity prices for PGE customers in Poland (PGE Obrót sales tariff
and PGE Dystrybucja distribution tariff, groups G11, G12, G12w, G12n) and the
net-billing value of the energy a prosumer feeds into the grid, based on the
market price RCE published by PSE.

## Sensors

| Sensor | Unit | Meaning |
|---|---|---|
| Tariff zone | `S1` / `S2` | Current zone (S1 day, S2 night; G11 is always S1). Attributes: `next_change`, `next_zone`. |
| Energy price | PLN/kWh | Net energy price from the PGE Obrót tariff for the current zone. |
| Distribution price | PLN/kWh | Net per-kWh distribution charges: variable network rate, quality, OZE and cogeneration fees. |
| Total price net | PLN/kWh | Energy + excise + distribution, without VAT. |
| Total price gross | PLN/kWh | The same with 23 % VAT. Usable as the import price in the Energy dashboard. |
| Fixed monthly fees | PLN | Gross monthly fixed charges (fixed network rate, distribution and sales subscription, capacity fee); net parts in attributes. |
| Net-billing feed-in price | PLN/kWh | Value credited to the prosumer deposit per fed-in kWh: RCE × correction factor. Attributes `today` and `tomorrow` list the price for every hour (or quarter-hour). Usable as the export price in the Energy dashboard. |
| Market price RCE | PLN/kWh | Raw RCE for the current quarter-hour. |

Per-kWh totals (net) on the 2026 tariffs:

| Group | S1 | S2 |
|---|---|---|
| G11 | 0.8935 | – |
| G12 | 1.0154 | 0.4967 |
| G12w | 1.0581 | 0.5564 |
| G12n | 0.9465 | 0.4743 |

## Installation

Copy `custom_components/pge_tariff` to your Home Assistant `config/custom_components`
folder (or add this repository to HACS as a custom repository), restart, then
*Settings → Devices & services → Add integration → PGE Tariff*. You can add the
integration more than once, for example to compare tariff groups. The tariff group
can also be switched from a dashboard with the "Tariff group" select entity.

## Settings

- **Tariff group**: G11, G12, G12w or G12n.
- **Meter phases**, **billing period** and **annual consumption band**: only
  used for the fixed monthly fees.
- **Prosumer**: the PGE Obrót subscription fee differs for prosumers.
- **Zones follow winter time all year**: the distribution tariff (point 2.2.11)
  says meter zone clocks stay on winter time, so in summer every zone starts one
  hour later by the wall clock. Turn this off if your meter switches zones by
  local time.
- **Net-billing settlement price**:
  - hourly RCE (default since July 2024): the average of the hour's four
    quarter-hour prices
  - 15-minute RCE
  - monthly RCEm: estimated as the average of the month's RCE published so far
- **Deposit correction factor**: 1.23 since 28 December 2024.
- **Negative market prices count as 0**.
- **Own energy price S1 / S2**: set it if you buy energy on a market offer
  instead of the PGE Obrót tariff. The distribution part still comes from the
  PGE Dystrybucja tariff.

## Sources

- PGE Obrót S.A. tariff for 2026: URE decision DRE.WRE.4211.55.10.2025.JTr of
  17 December 2025, changed by DRE.WRE.4211.38.2026.JTr of 17 November 2026.
- PGE Dystrybucja S.A. tariff for 2026: URE decision DRE.WRE.4211.50.7.2025.JTr
  of 17 December 2025.
- Market prices: PSE API `https://api.raporty.pse.pl/api/rce-pln`, which the
  integration polls every 30 minutes.

## Limitations

- **The tariff tables are built in and end on 31 December 2026.** After that
  the last known prices are shown, the `tariff_outdated` attribute becomes
  true, and a warning is logged until the integration is updated with the next
  tariff.
- The prices are estimates for automations and the Energy dashboard; your
  invoice is what counts.
- These are not included:
  - G12as and G12e (PGE Obrót has no tariff prices for them)
  - business tariffs
  - the net-metering ("opusty") system
  - the 20–30 % deposit refund limit

## License

GPL-3.0
