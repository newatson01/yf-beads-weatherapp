# Finding: NWS API contract for a Python CLI weather app

**Experiment:** exp-001
**Date:** 2026-06-25
**Status:** resolved

## Approach Tested

1. PEP 723 `httpx` probe walked the canonical sequence
   (`/points/{lat,lon}` → `properties.forecast` → `forecastHourly` →
   `observationStations` → `/stations/{id}/observations/latest` →
   `/alerts/active?point=lat,lon`) for two US points: Corvallis OR
   (44.5646, -123.2620) and NYC (40.7128, -74.0060).
2. A second probe captured cache/expires/correlation response headers,
   exercised User-Agent enforcement (with-identifier / default httpx /
   empty / stripped), and ran a 20-call burst for rate-limit signals.
3. Edge cases probed: non-US point (London), malformed coords, bogus
   station ID, Alaska (Fairbanks) as a coverage stress.

No API key used anywhere — `api.weather.gov` accepts unauthenticated requests.

## Result — canonical sequence (both points worked identically)

```
GET /points/44.5646,-123.262              200  435 ms
GET /gridpoints/PQR/85,64/forecast        200  248 ms   (14 periods, 7-day)
GET /gridpoints/PQR/85,64/forecast/hourly 200  284 ms   (156 hourly periods, ~6.5 d)
GET /gridpoints/PQR/85,64/stations        200  657 ms   (70 stations, KCVO first)
GET /stations/KCVO/observations/latest    200  160 ms
GET /alerts/active?point=44.5646,-123.262 200  376 ms
```

NYC ran the same sequence (gridId `OKX`, 40 stations, first = `KNYC`) in ~80–340 ms per call.

### `/points/{lat,lon}` returns the URLs verbatim — do not synthesize

```json
{
  "gridId": "PQR", "gridX": 85, "gridY": 64,
  "forecast":            "https://api.weather.gov/gridpoints/PQR/85,64/forecast",
  "forecastHourly":      "https://api.weather.gov/gridpoints/PQR/85,64/forecast/hourly",
  "observationStations": "https://api.weather.gov/gridpoints/PQR/85,64/stations",
  "timeZone":            "America/Los_Angeles",
  "relativeLocation": { "properties": { "city": "Corvallis", "state": "OR" } }
}
```

### 7-day forecast — `properties.periods[]` (14 entries, day+night)

Each period: `name` ("This Afternoon", "Tonight", "Friday", …), `startTime`/`endTime`
(ISO 8601 with tz offset), `isDaytime`, `temperature` (int) + `temperatureUnit` ("F"),
`probabilityOfPrecipitation: {value, unitCode}`, `windSpeed` (string e.g. `"7 mph"`
or `"5 to 8 mph"`), `windDirection`, `icon`, `shortForecast`, `detailedForecast`.

### Hourly forecast — `properties.periods[]` (~156 entries ≈ 6.5 d)

Same shape **plus** structured `dewpoint`/`relativeHumidity` ({value, unitCode});
`name` is empty, `detailedForecast` is empty. For ~12 h CLI view, slice `[:12]`.

### Current conditions — `/stations/{id}/observations/latest.properties`

WMO unit codes — Celsius, m/s as `km_h-1`, Pa, m. **The CLI must convert units for
observations.** Forecast endpoints already return imperial strings.

```json
{"timestamp":"2026-06-25T21:05:00+00:00","textDescription":"Cloudy",
 "temperature":         {"unitCode":"wmoUnit:degC","value":19,"qualityControl":"V"},
 "dewpoint":            {"unitCode":"wmoUnit:degC","value":12,"qualityControl":"V"},
 "windSpeed":           {"unitCode":"wmoUnit:km_h-1","value":16.668,"qualityControl":"V"},
 "windDirection":       {"unitCode":"wmoUnit:degree_(angle)","value":320,"qualityControl":"V"},
 "barometricPressure":  {"unitCode":"wmoUnit:Pa","value":101253.02,"qualityControl":"V"},
 "relativeHumidity":    {"unitCode":"wmoUnit:percent","value":63.85,"qualityControl":"V"},
 "visibility":          {"unitCode":"wmoUnit:m","value":16093.44,"qualityControl":"C"},
 "icon":"https://api.weather.gov/icons/land/day/ovc?size=medium"}
```

`qualityControl` codes: `V` valid, `Z` no value, `C` coarse. Any field may be `null`
on a 200 (NYC's `windSpeed.value` was `null` while QC was `Z` in the test).

### Alerts — `/alerts/active?point=lat,lon`

`features[]` GeoJSON, each `properties` has `event`, `severity`, `certainty`,
`urgency`, `headline`, `effective`, `expires`, `areaDesc`, `description`,
`instruction`. Both test points returned `features: []` at test time. The
point-filtered endpoint is more precise than zone/county because NWS computes
point-in-polygon server-side on the active alert geometries.

### Headers — caching is the headline finding

| Endpoint                            | `cache-control`                    | Effective TTL                |
|:------------------------------------|:-----------------------------------|:-----------------------------|
| `/points/{lat,lon}`                 | `public, max-age=86372`            | **24 h** (grid stable)       |
| `/gridpoints/.../forecast` (7-day)  | `public, max-age=3568`             | ~1 h                         |
| `/gridpoints/.../forecast/hourly`   | `public, max-age=3569`             | ~1 h                         |
| `/stations/.../observations/latest` | `public, max-age=268`              | ~5 min                       |
| `/alerts/active?point=...`          | `public, max-age=5`                | **5 s** (don't aggressively cache) |

### User-Agent — required, with a twist

A *missing* UA still gets through on `httpx` (default `python-httpx/0.28.1`),
but an **empty or stripped** UA returns 403 Access Denied with a plain-HTML body
(not problem+json):

```
empty-UA   status=403   body='<HTML><HEAD><TITLE>Access Denied</TITLE>...'
stripped-UA status=403  body='<HTML><HEAD><TITLE>Access Denied</TITLE>...'
no-UA      status=200   UA-sent='python-httpx/0.28.1'
```

Practical rule: **always send a non-empty identifying `User-Agent`**, per NWS
convention (e.g. `nws-cli/0.1 (you@example.com)`). `Accept: application/geo+json`
is recommended; all endpoints respond with that content-type regardless.

### Rate limits

20 sequential `/points/...` calls in tight succession all returned 200; **no
`X-RateLimit-*` and no `Retry-After` headers appeared**, no 429. NWS does not
publish a hard quota; the soft rule is "be reasonable" — honoring the
server-supplied `cache-control` is sufficient.

### Error modes observed (all 404, `application/problem+json` RFC 7807)

| Input                                  | Body                                                                                        |
|:---------------------------------------|:--------------------------------------------------------------------------------------------|
| `/points/51.5074,-0.1278` (London)     | `type=...InvalidPoint`, `title=Data Unavailable For Requested Point`, `correlationId=…`     |
| `/points/not,coords`                   | `parameterErrors=[{parameter:"path.latitude", message:"String value found, but a number…"}]` |
| `/stations/ZZZZ/observations/latest`   | `type=...NotFound`                                                                          |

Fairbanks AK worked (Alaska in coverage). Every error body carries `correlationId`
(also `x-correlation-id` header) useful for debugging.

## Implications for Plan

- Open Unknown #1 (NWS API flow & headers) — **resolved**.
- Open Unknown #3 (alerts shape) — **resolved**: `/alerts/active?point=lat,lon`
  is the right endpoint; no separate zone fetch needed.
- Open Unknown #5 (caching TTLs) — **resolved by the server itself**; use the
  `cache-control` values verbatim.
- 14-period 7-day shape and 156-period hourly shape cover the plan's outputs
  without paging.
- WMO units in observations require a small unit-conversion layer
  (degC→degF, km/h→mph, Pa→inHg/mbar, m→mi). Forecast endpoints already imperial.
- Per-field `null` on a 200 — render as `—` placeholder; never crash.
- 24 h `/points/...` TTL + stable grid means home-location lookups are
  effectively free after first run → satisfies the <2 s warm-cache criterion.

## Recommendations

### 1. Canonical call sequence (no key, US lat/lon in)

```python
H = {"User-Agent": "nws-cli/0.1 (watson@eigenvector.com)",
     "Accept":     "application/geo+json"}

# 1: lat/lon → grid + URLs (cache 24 h by (lat,lon) rounded to 4 dp)
points = GET f"https://api.weather.gov/points/{lat:.4f},{lon:.4f}"
p = points["properties"]

# 2-4: fetch in parallel (asyncio.gather)
forecast_7d = GET p["forecast"]            # cache ~1 h
forecast_hr = GET p["forecastHourly"]      # cache ~1 h
stations    = GET p["observationStations"] # cache 24 h

station_id  = stations["features"][0]["properties"]["stationIdentifier"]
current     = GET f".../stations/{station_id}/observations/latest"  # cache 5 min
alerts      = GET f".../alerts/active?point={lat:.4f},{lon:.4f}"    # cache 5 s
```

If the first station's latest observation has too many null/`Z` fields,
fall back to `stations["features"][1]`, etc. (list is nearest-first).

### 2. Exact JSON paths

| CLI field                                 | JSON path                                                                                       |
|:------------------------------------------|:------------------------------------------------------------------------------------------------|
| Location label                            | `points.properties.relativeLocation.properties.{city, state}`                                   |
| Timezone                                  | `points.properties.timeZone`                                                                    |
| Grid identity (cache key / debug)         | `points.properties.{gridId, gridX, gridY}`                                                      |
| Current temp / dewpoint / humidity / wind / pressure / visibility / icon / text | `current.properties.{temperature, dewpoint, relativeHumidity, windSpeed, windDirection, barometricPressure, visibility, icon, textDescription}.value` + `.unitCode`; `.timestamp` for staleness |
| Hourly (slice `[:12]`)                    | `forecast_hr.properties.periods[i].{startTime, temperature, temperatureUnit, probabilityOfPrecipitation.value, dewpoint.value, relativeHumidity.value, windSpeed, windDirection, shortForecast, icon}` |
| 7-day                                     | `forecast_7d.properties.periods[i].{name, startTime, isDaytime, temperature, temperatureUnit, probabilityOfPrecipitation.value, windSpeed, windDirection, shortForecast, detailedForecast, icon}` |
| Alerts                                    | `alerts.features[i].properties.{event, severity, certainty, urgency, headline, effective, expires, areaDesc, description, instruction}` |

### 3. Required headers

```python
{
    "User-Agent": "nws-cli/<version> (<contact-email-or-url>)",  # MUST be non-empty
    "Accept":     "application/geo+json",
    "Accept-Encoding": "gzip",  # default in httpx/requests
}
```

Read the contact from the user's config so it's identifying (per NWS convention).

### 4. Caching TTLs

| Resource                                  | Recommended TTL | Source                              |
|:------------------------------------------|:---------------:|:------------------------------------|
| `/points/{lat,lon}` (grid + URLs)         | **24 h**        | Server `max-age=86372`              |
| `/gridpoints/.../stations`                | **24 h**        | Station list stable                 |
| `/gridpoints/.../forecast` (7-day)        | **1 h**         | Server `max-age=3568`               |
| `/gridpoints/.../forecast/hourly`         | **1 h**         | Server `max-age=3569`               |
| `/stations/.../observations/latest`       | **5 min**       | Server `max-age=268`                |
| `/alerts/active?point=...`                | **30–60 s**     | Server `max-age=5`; never aggressive |

Simple on-disk JSON cache keyed by URL with `(url, fetched_at, ttl)`. In steady
state only `observations/latest` + `alerts` hit the network.

### 5. Error modes to handle

| Mode                                  | Detection                                    | Handling                                                                 |
|:--------------------------------------|:---------------------------------------------|:-------------------------------------------------------------------------|
| Non-US lat/lon                        | 404 + `type=…InvalidPoint`                   | Print "NWS does not cover this location (US only)", exit non-zero        |
| Malformed coords                      | 404 + `parameterErrors[]`                    | Surface the offending field from `parameterErrors[i].parameter`          |
| 403 Access Denied (HTML body)         | non-JSON content-type on 403                 | UA empty/missing — fail with clear "User-Agent header missing" (CLI bug) |
| 5xx upstream                          | status ≥ 500                                 | Exponential backoff (3 tries: 0.5 s, 2 s, 8 s); honor `Retry-After`      |
| Network timeout / DNS                 | `httpx.TimeoutException` / `ConnectError`    | "could not reach api.weather.gov"; serve stale-cached data if available  |
| Station has stale/null obs            | `temperature.value is None` or QC `Z`        | Fall back to next station in `features[i]` (nearest-first)               |
| No active alerts                      | `alerts.features == []`                      | Render "No active alerts" or suppress entirely                           |
| Per-field nulls in current obs        | live observed                                | Render `—`; never assume fields present                                  |
| Problem+JSON body                     | `content-type: application/problem+json` 4xx | Surface `title` / `detail` / `correlationId` for debugging               |

## Evidence

Probes were run in the investigator's worktree at `/tmp/nws-investigation/`
(not in the main repo per the experiment's read-only constraint):

- `nws_probe.py` — PEP 723 `httpx` probe of the full sequence
- `headers_probe.py` — UA enforcement + cache-header + burst probe
- `results.json` — captured JSON shapes (both points + error cases)
- `probe.log`, `headers.log` — run transcripts
