# RCE Prices for Home Assistant

Polish market energy prices from PSE (Polskie Sieci Elektroenergetyczne), the
prices used for prosumer net-billing:

| Sensor | Meaning |
|---|---|
| 15-minute price | RCE for the current quarter-hour. Attributes `today` and `tomorrow` list all 96 quarter-hours. |
| Hourly price | Average of the four quarter-hours of the current hour. Attributes `today` and `tomorrow` list all hours. |
| Monthly price (RCEm) | The latest official monthly price published by PSE, using the corrected value when there is one. Attributes give its month, publication date and the last 12 months. |
| Average this month | Simple average of this month's RCE so far. It is an indication only: the official RCEm is a weighted average and is published around the 11th of the next month. |

All prices are in PLN/kWh without VAT. The `price_mwh` attribute gives the same
price in PLN/MWh, the unit PSE publishes.

## Updates

- **RCE:** fetched from the PSE API
  (`https://api.raporty.pse.pl/api/rce-pln`) every 30 minutes. Tomorrow's
  prices appear once PSE publishes them, usually around 14:00.
- **States:** recomputed at every quarter-hour.
- **RCEm:** read every 6 hours from the PSE page
  <https://www.pse.pl/oire/rcem-rynkowa-miesieczna-cena-energii-elektrycznej>,
  since PSE has no API for it.

## Installation

Copy `custom_components/rce_prices` to your Home Assistant
`config/custom_components` folder (or add this repository to HACS as a custom
repository), restart, then *Settings → Devices & services → Add integration →
RCE Prices*. There is nothing to configure.

## Tests

`python3 tests/test_prices.py`

## License

GPL-3.0
