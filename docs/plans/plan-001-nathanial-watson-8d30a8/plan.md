# Plan: interactive weather app

**ID:** plan-001-nathanial-watson-8d30a8
**Author:** nathanial-watson
**Created:** 2026-06-25
**Status:** reconciling
**Epic:** playground-mol-9sx
**Phase log:**
- 2026-06-25 scoping: initial scope captured
- 2026-06-25 investigating: 2 experiments identified: NWS API contract, no-key geocoding
- 2026-06-25 drafting: synthesizing plan v1 from exp-001 + exp-002
- 2026-06-25 review: plan v1 presented
- 2026-06-25 approved: operator approved
- 2026-06-25 intake: epic playground-mol-9sx poured
- 2026-06-25 executing: start gate resolved
- 2026-06-25 executing: drained unblocked work (19/27 task beads closed); 8 NWS-call beads paused on Configuration Gate
- 2026-06-25 reconciling: post-execution reconciliation

## Objective

Build an interactive command-line weather app for daily personal use, backed by
the US National Weather Service (NWS) API, written in Python.

## Motivation

The operator wants a polished, daily-use terminal tool for checking US weather
without depending on a third-party paid API or an API key. NWS is the
authoritative US data source and is free / no-key, so a CLI on top of it is the
right shape: fast, scriptable, fits an existing terminal workflow.

## Upstream Issues

| Issue | Title | Disposition | Notes | Resolved By |
|:------|:------|:------------|:------|:------------|

_None — no upstream tracker configured for this repo._

## Scoping Decisions

| Axis          | Decision                                                          |
|:--------------|:------------------------------------------------------------------|
| Platform      | CLI (terminal)                                                    |
| Language      | Python 3.11+                                                      |
| Data source   | NWS (`api.weather.gov`) — no API key, US-only                     |
| Intent        | Personal tool, daily-use — UX matters (output, caching, defaults) |
| Inputs        | US ZIP, `"City, State"`, `--lat <x> --lon <y>`                    |
| Default input | A saved "home" location read from config when no args are passed  |
| Outputs       | Current conditions, hourly (~12h), 7-day forecast, active alerts  |
| Units         | `imperial` (default) or `metric`; covers both observation and forecast endpoints |
| Coverage      | US only (NWS does not cover ex-US locations)                      |

## Investigation Findings

- **exp-001 — NWS API contract** (resolved). See
  [findings/exp-001-nws-api.md](findings/exp-001-nws-api.md). Canonical call
  sequence pinned (`/points/{lat,lon}` → returned URLs for forecast / hourly /
  stations → `/stations/{id}/observations/latest` and
  `/alerts/active?point=lat,lon`). No API key needed; `User-Agent` MUST be
  non-empty (empty UA → 403 HTML). Caching TTLs come from the server's own
  `cache-control` with a per-endpoint floor for alerts (see Approach §Caching).
  Forecast endpoints return imperial strings; observations use WMO units. Both
  paths need conversion when the user opts into metric. Per-field `null` on
  200 must be tolerated.
- **exp-002 — No-key geocoding** (resolved). See
  [findings/exp-002-geocoding.md](findings/exp-002-geocoding.md). US Census
  Geocoder is **out** (requires a street address; both ZIP and "City, State"
  return 0 matches). Split strategy wins: `pgeocode` (local GeoNames `US.txt`,
  sub-ms, offline) for ZIPs; Nominatim **structured form** (`city=&state=&
  countrycodes=us`) for "City, State", with Nominatim ZIP as a fallback when
  pgeocode returns `NaN`. Nominatim requires identifying `User-Agent`, ≤ 1
  req/s, attribution in README + `--help`, and aggressive caching. Filter
  results on `addresstype ∈ {postcode, city, town, village, hamlet,
  administrative}` to avoid the silent `00000` → bus-stop foot-gun.

## Approach

**Stack.** Python 3.11+, managed by `uv`. Single console-script entrypoint
`weather`, installable via `uv tool install .`. Sync HTTP via `httpx`
(`asyncio.gather` is unnecessary at this volume — 3 parallel calls via
`httpx`'s thread executor). CLI via `click`. Rendering via `rich` (panels
for current, tables for hourly / 7-day, colored banners for alerts).

**Data flow** (warm path is mostly cache-only):

```
$ weather [location]
   │
   ├── 1. Resolve location → (lat, lon)
   │      ├── arg is "--lat/--lon"            → use directly
   │      ├── arg matches ^\d{5}(-\d{4})?$    → pgeocode (offline)
   │      │                                     fallback: Nominatim postalcode=
   │      ├── arg matches "City, ST"          → Nominatim structured form
   │      └── no arg                          → config "home" location
   │
   ├── 2. NWS /points/{lat,lon}  (cache 24 h, server max-age)
   │      └── extract forecast / forecastHourly / observationStations URLs +
   │           timeZone for hourly-slice tz-aware filtering
   │
   ├── 3. Parallel-ish fetch (httpx thread executor):
   │      ├── 7-day forecast      (cache 1 h, server max-age)
   │      ├── hourly forecast     (cache 1 h, server max-age)
   │      ├── stations list       (cache 24 h)
   │      ├── /alerts/active?point=lat,lon  (cache 30 s, floor over max-age=5)
   │      └── stations[0]/observations/latest  (cache 5 min)
   │            ↳ if temp/wind null/Z → try next station, capped at 5 total
   │
   └── 4. Render: current panel → hourly table (12 tz-aware) → 7-day → alerts
```

**Caching.** Single JSON cache at
`${XDG_CACHE_HOME:-~/.cache}/weather/cache.json`, keyed by URL with
`{fetched_at, ttl, body}` entries. **TTLs are read from the response's
`cache-control: max-age` at write time**, except for the alerts endpoint
which is clamped to a **30 s floor** (NWS's `max-age=5` is too tight for a
daily-use CLI). Geocode results live in a separate `geocode.json` with
30 d positive / 1 d negative TTL.

**Cache safety.** Writes are atomic via `tempfile.NamedTemporaryFile` +
`os.replace` to survive concurrent CLI invocations (two terminals running
`weather` simultaneously is the daily-use case). Readers tolerate a
half-written or corrupt file by treating `JSONDecodeError` as a cache miss
and re-fetching. `--clear-cache` deletes and recreates both
`cache.json` and `geocode.json` atomically.

**Stale-serve.** On network error, serve stale cached data with a
"(cached N min ago, network unreachable)" footer rather than failing —
daily-use weather check should still show *something* when offline.

**Config.** TOML file at `${XDG_CONFIG_HOME:-~/.config}/weather/config.toml`:

```toml
[home]
input = "97330"     # or "Corvallis, OR" or {lat=44.5646, lon=-123.262}

[identity]
# Used as the NWS + Nominatim User-Agent. NWS will 403 on empty UA;
# Nominatim explicitly bans stock library UAs.
contact = "you@example.com"

[units]
preset = "imperial"  # imperial | metric
```

On first run with no config: interactive prompts for home location + contact;
write config; then proceed.

**Output design.** Default invocation shows all four panels in this order:
current → hourly → 7-day → alerts. Flags trim the surface:

- `weather --current` / `--hourly` / `--7day` / `--alerts` — single section
- `weather -j / --json` — emit machine-readable JSON (no rich rendering),
  useful for scripting
- `weather --units imperial|metric` — override config preset for one run
- `weather --clear-cache` — wipe `cache.json` + `geocode.json`
- `weather config set <key> <value>` / `weather config get <key>` — manage
  config (the `get` verb backs the Configuration Gate's test command)
- `weather about` — version + attribution block (NWS / OSM / GeoNames + link
  to the Nominatim usage policy, per the OSMF LLM clause)

**Unit conversion.** Both observation and forecast paths run through
`weather/units.py`:

- **Observations.** WMO unit codes (`degC`, `km_h-1`, `Pa`, `m`) → imperial
  by default, or kept metric / converted as needed.
- **Forecast.** NWS returns imperial strings (`"7 mph"`, `temperature: 72,
  temperatureUnit: "F"`). When `units.preset = "metric"` (or `--units
  metric`), parse the imperial string / numeric pair into a number, convert
  (F→C, mph→km/h), and re-format for display.

**Time-zone handling.** All forecast `startTime`/`endTime` values are
ISO 8601 with offset in the *grid's* timezone (e.g.
`America/Los_Angeles`), surfaced by NWS at
`points.properties.timeZone`. The CLI:

- Hourly slice: compute
  `now_grid = datetime.now(tz=ZoneInfo(points.properties.timeZone))`; take
  the first 12 `forecast_hr.properties.periods` whose
  `endTime > now_grid`. Never trust `periods[0]` to be the current hour
  (cache may be up to 1 h stale).
- Observation timestamp: render in the grid's `timeZone` and show
  "X min ago" relative to `now()`, so staleness is intuitive.

**Identity.** Both the NWS and Nominatim `User-Agent` headers are built by
`weather/identity.py` as
`weather-cli/<pkg-version> (<config.identity.contact>)`. NWS returns 403
with HTML on an empty UA; Nominatim treats stock library UAs as policy
violations. The contact is required config — first-run prompt blocks on it.

**Rate-limit hygiene.** A simple in-process token-bucket / `last_call +
sleep` caps Nominatim to ≤ 1 req/s. NWS has no published quota — honoring
the server's `cache-control` is sufficient. The cache makes both trivially
satisfiable in steady state.

## Epics

### Epic 1: Foundations

Project scaffold and CLI skeleton.

- Issue 1.1: `pyproject.toml` (Python 3.11+, uv-managed, `weather` console
  script, deps: `httpx`, `click`, `rich`, `pgeocode`, `platformdirs`;
  stdlib `tomllib` for read, `tomli-w` for write).
- Issue 1.2a: Package init + entrypoint — `weather/__init__.py` (version
  constant) and `weather/__main__.py` (`from .cli import main; main()`).
- Issue 1.2b: `weather/identity.py` — `user_agent()` builds
  `weather-cli/<pkg-version> (<contact>)` from `__init__.__version__` and
  `config.identity.contact`. Raises if contact is empty.
  - depends-on: 1.2a, 1.4
- Issue 1.3: `weather/paths.py` — XDG resolution via `platformdirs`
  (`user_config_dir("weather")`, `user_cache_dir("weather")`).
  - depends-on: 1.2a
- Issue 1.4: `weather/config.py` — TOML load/save + schema; first-run
  prompts for `home.input` and `identity.contact`. Exposes `get(key)` and
  `set(key, value)` helpers.
  - depends-on: 1.3
- Issue 1.5: `weather/cli.py` — `click` skeleton with global flags
  (`--config`, `--clear-cache`, `--units`, `-j/--json`) and subcommands
  (`config set`, `config get`, `about`). `config get` is the gate-test
  surface; `--clear-cache` delegates to the cache layer (Issue 3.1).
  - depends-on: 1.4

### Epic 2: Geocoding layer

Implements the split strategy from exp-002. Output is `(lat, lon, label)`.

- Issue 2.1: `weather/geocode/__init__.py` — `resolve(input) -> Location`
  dispatcher with full fallback chains: `--lat,--lon` short-circuit; ZIP
  regex (with ZIP+4 stripping) → `zip_local` → Nominatim `postalcode=`
  fallback; "City, ST" → Nominatim structured → free-form `q=` fallback.
  Applies the `addresstype` allow-list filter (`postcode`, `city`, `town`,
  `village`, `hamlet`, `administrative`). Returns `None` on unresolvable
  input.
  - depends-on: 1.2a
- Issue 2.2: `weather/geocode/zip_local.py` — `pgeocode` wrapper, ZIP+4
  stripped before lookup, returns `None` on `NaN`.
  - depends-on: 2.1
- Issue 2.3: `weather/geocode/nominatim.py` — structured form + free-form
  `q=` fallback, identifying UA from `identity.user_agent()`, 1 req/s
  in-process throttle, response filter by `addresstype` allow-list, honors
  `429` / `Retry-After`.
  - depends-on: 2.1, 1.2b
- Issue 2.4: `weather/geocode/cache.py` — separate `geocode.json` cache
  under XDG cache dir; normalized-input keying (uppercase ZIP,
  `Title Case, ST` for city/state); 30 d positive TTL, 1 d negative TTL;
  atomic-replace writes.
  - depends-on: 2.1, 1.3
- Issue 2.5: Integration test for the dispatcher — covers all 5 input
  shapes (bare ZIP, ZIP+4, City+ST, City+full state, `--lat/--lon`,
  unresolvable) plus the `00000` foot-gun (must NOT return a bus stop).
  - depends-on: 2.2, 2.3, 2.4

### Epic 3: NWS client + cache

Per-URL JSON cache with TTLs lifted from response `cache-control`, parallel
fetch, bounded station fallback, problem+json error parsing.

- Issue 3.1: `weather/cache.py` — generic URL-keyed JSON cache with
  `get_or_fetch(url, headers, default_ttl)`. Reads response `cache-control:
  max-age`; floors the alerts endpoint at 30 s. Atomic writes
  (`tempfile.NamedTemporaryFile` + `os.replace`); readers treat
  `JSONDecodeError` as a cache miss. Stale-serve on network error.
  `clear()` empties both `cache.json` and `geocode.json` atomically (backs
  the `--clear-cache` flag).
  - depends-on: 1.3, 2.4
- Issue 3.2: `weather/nws/client.py` — `httpx.Client` with mandatory UA
  from `identity.user_agent()` and `Accept: application/geo+json`. Routes
  4xx `application/problem+json` into typed errors
  (`InvalidPointError`, `NotFoundError`, malformed-coord
  `ParameterError`). Gated behind the Configuration Gate.
  - depends-on: 1.2b, 3.1
- Issue 3.3: `weather/nws/endpoints.py` — `points(lat, lon)`,
  `forecast(points)`, `forecast_hourly(points)`, `stations(points)`,
  `observations_latest(station_id)`, `alerts_active(lat, lon)`.
  - depends-on: 3.2
- Issue 3.4: Bounded station fallback — iterate `stations.features[i]`
  until an observation has non-null core fields (temp + wind), **capped
  at 5 stations**. If none yield valid temp+wind in those 5, render the
  best-available with a "(degraded observation)" note.
  - depends-on: 3.3
- Issue 3.5: `weather/nws/fetch.py` — `fetch_bundle(lat, lon)`
  orchestrator: one `points()` call, then `httpx`'s thread executor for
  the 4 parallel follow-ups. Returns a typed `WeatherBundle` dataclass
  containing the grid timezone for downstream tz-aware rendering.
  - depends-on: 3.3, 3.4

### Epic 4: Rendering & UX

`rich`-based rendering for the four output sections plus unit conversion,
tz-aware timestamps, and friendly error messages.

- Issue 4.1: `weather/units.py` — WMO → imperial / metric helpers for
  observation values **and** imperial-string → metric helpers for forecast
  values (parse `"7 mph"` and `"5 to 8 mph"` ranges, F → C, mph → km/h).
  Per-field null handling; `qualityControl` flag handling (`V` / `Z` /
  `C`).
  - depends-on: 1.4
- Issue 4.2: `weather/render/current.py` — `rich.Panel` with location
  header, `textDescription`, temp / feels-like, dewpoint, humidity, wind,
  pressure, visibility, station ID. Observation timestamp rendered in
  `points.properties.timeZone` with an "X min ago" relative offset for
  staleness intuition.
  - depends-on: 4.1
- Issue 4.3: `weather/render/hourly.py` — `rich.Table` for the next 12
  hours. Compute `now_grid = datetime.now(tz=ZoneInfo(points.properties.
  timeZone))` and take the first 12 `forecast_hr.properties.periods`
  whose `endTime > now_grid`. Columns: time, temp, pop, wind, short
  forecast.
  - depends-on: 4.1
- Issue 4.4: `weather/render/forecast.py` — `rich.Table` for 7-day
  forecast, day+night rows, color by `isDaytime`; uses 4.1 for
  imperial-string → metric conversion when `units.preset = "metric"`.
  - depends-on: 4.1
- Issue 4.5: `weather/render/alerts.py` — colored banner (severity-mapped),
  one panel per active alert; suppress entirely when `features == []`.
  No unit dep (pure text).
- Issue 4.6: `weather/errors.py` + CLI error formatter — friendly
  messages for `InvalidPointError` (non-US), `ParameterError` (malformed
  coords), network unreachable, UA missing (CLI bug), and ambiguous
  "City, State". All exit non-zero, never with a traceback.
  - depends-on: 3.2
- Issue 4.7: JSON output mode (`-j/--json`) — bypass rich, emit one
  bundle-shaped JSON document.
  - depends-on: 3.5, 4.1

### Epic 5: Packaging, attribution, tests

Make the tool installable and verifiable.

- Issue 5.1: `weather about` subcommand — version + attribution block
  (NWS, OSM/Nominatim with policy link, GeoNames CC-BY 4.0).
  - depends-on: 1.5
- Issue 5.2: `README.md` — install, usage, configuration, attribution
  block, the Nominatim usage policy link (per OSMF LLM clause), known
  limitations (US-only).
- Issue 5.3: `uv tool install .` workflow — verify `weather` is on PATH
  after install in a clean uv tool env; document the upgrade path.
  - depends-on: 1.1
- Issue 5.4: Unit tests using `respx` for httpx mocks. Named fixtures
  under `tests/fixtures/`: `points_corvallis.json`,
  `forecast_corvallis.json`, `forecast_hourly_corvallis.json`,
  `obs_corvallis.json`, `obs_null_temp.json`, `alerts_empty.json`,
  `alerts_active.json`, `problem_invalid_point.json`,
  `problem_parameter_error.json`, `nominatim_corvallis.json`. Coverage:
  geocode dispatcher (all 5 input shapes + `00000`), cache TTL eviction
  and atomic-write, station fallback within and beyond the 5-cap,
  problem+json error routing, unit conversion edge cases (null, QC `Z`,
  imperial-string → metric), tz-aware hourly slice.
  - depends-on: 2.5, 3.5, 4.1
- Issue 5.5: End-to-end smoke test — `weather 97330` (live call) prints
  current/hourly/7-day/alerts and exits 0; gated behind an env flag
  (`WEATHER_E2E=1`) so it doesn't run by default. Gated behind both the
  Configuration Gate and the Network Reachability Gate.
  - depends-on: 3.5, 4.2, 4.3, 4.4, 4.5
- Issue 5.6: `LICENSE` + `THIRD-PARTY-LICENSES.md` — pick a project
  license; attribute OSMF / OpenStreetMap (ODbL) and GeoNames (CC-BY
  4.0) at distribution time, separate from the runtime attribution in
  Issue 5.2's README. Latent until first publish, but the file pair
  belongs in the repo from day one.

## Gates

### Start Gate (mandatory)

- Type: human
- Approvers: operator

### Configuration Gate: identifying contact configured

- Type: human
- Condition: A real identifying email or contact URL is configured in
  `~/.config/weather/config.toml`'s `identity.contact`. NWS will 403 the
  CLI on an empty `User-Agent`; Nominatim's policy explicitly bans stock
  library UAs.
- Test: `weather config get identity.contact` returns a non-empty value
  that is not the default placeholder.
- Blocks: 3.2, 5.5 (anything that actually calls NWS or Nominatim with a
  real UA).
- Instructions: Run `weather` once and complete the first-run prompt, or
  hand-edit the config.

### Network Reachability Gate

- Type: auto
- Condition: The machine can reach `api.weather.gov` and gets a 200 on a
  trivial probe.
- Test: `curl -sf -H 'User-Agent: smoke-test (gate)' https://api.weather.
  gov/points/44.5646,-123.262 | jq -e .properties.forecast >/dev/null`
- Blocks: 5.5 only.
- Instructions: Live-call gate, run by the executor immediately before
  5.5. A failure means the operator is offline or NWS is down — the gate
  surfaces both without changing the plan.

## Risks & Mitigations

| Risk                                              | Mitigation                                                                                                                       |
|:--------------------------------------------------|:---------------------------------------------------------------------------------------------------------------------------------|
| NWS rejects with 403 on missing UA                 | Hard-fail at first NWS call if `identity.contact` is empty; first-run prompt blocks on it; Configuration Gate blocks Issue 3.2.  |
| Nominatim blocks the IP for policy abuse           | Strict ≤ 1 req/s throttle, 30 d positive / 1 d negative cache, identifying UA, README attribution + policy link.                 |
| Observation station has stale/null fields          | Iterate `stations.features[i]` capped at 5; render best-available with "(degraded observation)" note if all 5 are bad.            |
| User runs `weather <ex-US>`                        | NWS 404 `InvalidPoint` → friendly "NWS does not cover this location (US only)"; exit non-zero.                                   |
| Malformed ZIP (`00000`, `12345-`, leading-zero stripped by shell) | `pgeocode` returns NaN; Nominatim filtered by `addresstype` allow-list (no bus stops); `--lat/--lon` is the escape hatch. |
| Local `pgeocode` table goes stale (new ZIPs)       | 30 d cache TTL; `weather --clear-cache` to force refresh; Nominatim ZIP fallback covers the gap.                                 |
| Network down — daily use is "check weather"        | Stale-serve cached data with footer noting age + "network unreachable".                                                          |
| User input ambiguous ("Springfield")               | If `state` missing from "City, State" input, reject with a usage hint; require state for non-ZIP inputs.                         |
| Hourly slice rendered against wrong tz / stale cache | Compute `now_grid` from `points.properties.timeZone` and filter periods by `endTime > now_grid`; never trust `periods[0]`.     |
| Concurrent CLI invocations corrupt `cache.json`    | Atomic write via `tempfile` + `os.replace`; readers treat `JSONDecodeError` as cache miss and re-fetch.                          |
| Tool installed via `uv tool install` then upgraded | Document `uv tool upgrade weather` in README; cache + config live outside the tool env so survive upgrades.                      |

## Success Criteria

- `weather` (no args) prints current + hourly + 7-day for the saved home
  location in well under 2 s on a warm cache.
- `weather 97330` and `weather "Corvallis, OR"` both resolve and render the
  same content.
- `weather --units metric "Corvallis, OR"` shows temperatures in °C and
  wind in km/h on both the current panel and the 7-day table.
- Hourly table never shows hours that have already passed in the grid's
  timezone, even when the 1 h cache is still warm.
- Active alerts surface visibly (color / banner) when present, and are
  silently absent when there are none.
- Tool installs in one command (`uv tool install .` or equivalent) and
  runs with no API keys configured.
- All five error modes — non-US point, malformed coords, network down, no
  `identity.contact` configured, malformed ZIP — produce a friendly
  message and a non-zero exit, never a Python traceback.
- Two concurrent invocations of `weather` from separate terminals never
  leave `cache.json` corrupt (test by running two `weather` commands in
  parallel under load and re-running `weather` to confirm the cache still
  parses).
- Unit tests cover the geocode dispatcher (including `00000`), cache TTL
  eviction and atomic-write, the 5-station fallback bound, problem+json
  routing, imperial-string → metric conversion, and tz-aware hourly slice.
