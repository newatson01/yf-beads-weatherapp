# Third-Party Notices

This software depends on, redistributes, or consumes data from the following
third-party works. Each is acknowledged below per its respective licensing
terms. The runtime attribution shown by `weather about` is a UX convenience;
this file is the authoritative redistribution notice.

## OpenStreetMap / Nominatim — © OpenStreetMap contributors

Forward and reverse geocoding for non-ZIP inputs (`"City, ST"`, free-form)
queries `https://nominatim.openstreetmap.org`. Map data is published under
the Open Database License (ODbL):

- License: https://opendatacommons.org/licenses/odbl/
- Attribution policy: https://www.openstreetmap.org/copyright
- Usage policy: https://operations.osmfoundation.org/policies/nominatim/

This project honors the Nominatim usage policy (identifying User-Agent,
≤ 1 req/s in-process throttle, aggressive 30-day positive / 1-day negative
caching, attribution in `README.md` and `weather about`).

## GeoNames postal data — CC-BY 4.0

ZIP-to-(lat,lon) lookups use the `pgeocode` library, which bundles a
processed subset of the GeoNames US postal data.

- License: https://creativecommons.org/licenses/by/4.0/
- Source: https://www.geonames.org

## US National Weather Service — `api.weather.gov`

All forecast, hourly, observation, and alerts data come from NWS, a US
federal agency. Works produced by US federal government employees in the
scope of their duties are in the public domain in the US (17 U.S.C. § 105).
No license attaches. Attribution is provided as a courtesy and to make the
data lineage auditable.

- Endpoint: https://api.weather.gov
- Terms of use: https://www.weather.gov/disclaimer

## Python dependencies

- `httpx`             — BSD-3-Clause
- `click`             — BSD-3-Clause
- `rich`              — MIT
- `pgeocode`          — MIT (bundles GeoNames data under CC-BY 4.0)
- `platformdirs`      — MIT
- `tomli-w`           — MIT
