# weather

Interactive command-line weather, backed by the
[US National Weather Service API](https://api.weather.gov).

- No API key. NWS is free and public-domain.
- US only (NWS does not cover ex-US locations).
- Cache-first; warm runs are sub-second.
- Stale-serves cached data when the network is down.

## Install

The tool is a `uv` console script.

```bash
uv tool install .
```

The console script is named `weather`. Confirm install:

```bash
weather --help
weather about
```

To upgrade later:

```bash
uv tool upgrade weather
```

## First run

The first invocation prompts for two values and writes them to
`~/.config/weather/config.toml` (XDG-respecting; macOS uses
`~/Library/Application Support/weather`):

1. A default **home** location (`97330`, `Corvallis, OR`, or `lat,lon`).
2. An identifying **contact** (email or URL).

The contact is **required**: NWS returns `403` on an empty `User-Agent`, and
Nominatim's usage policy explicitly bans stock library UAs. The contact is
used to identify the client to both upstream services.

## Usage

```bash
# Default home, full output (current → hourly → 7-day → alerts)
weather

# Explicit location, several input shapes:
weather 97330
weather "Corvallis, OR"
weather --lat 44.5646 --lon -123.262

# Single section
weather --current
weather --hourly
weather --7day
weather --alerts

# Units (override config preset for one run)
weather --units metric "Corvallis, OR"

# Machine-readable
weather -j

# Reset caches (URL cache + geocode cache)
weather --clear-cache

# Config helpers
weather config get identity.contact
weather config set units.preset metric
```

## Configuration

`~/.config/weather/config.toml`:

```toml
[home]
input = "97330"          # ZIP, "City, ST", or {lat=44.5646, lon=-123.262}

[identity]
contact = "you@example.com"   # REQUIRED — used as User-Agent

[units]
preset = "imperial"      # imperial | metric
```

## Caching

- URL cache: `~/.cache/weather/cache.json` (XDG).
  - TTL comes from each response's `cache-control: max-age` at write time.
  - Alerts endpoint is floored at 30s (NWS sends `max-age=5`, too tight for
    a daily-use CLI).
  - Writes are atomic via `tempfile` + `os.replace`. Concurrent invocations
    cannot corrupt the cache; readers tolerate `JSONDecodeError` as a miss.
  - When the network is unreachable, stale data is served with a "(cached
    N min ago, network unreachable)" footer rather than failing.
- Geocode cache: `~/.cache/weather/geocode.json`.
  - 30-day positive TTL, 1-day negative TTL.

## Attribution

Run `weather about` for the runtime attribution block. The redistribution
notice lives in [THIRD-PARTY-LICENSES.md](THIRD-PARTY-LICENSES.md).

- **US National Weather Service** — `api.weather.gov` (public domain).
- **OpenStreetMap / Nominatim** — © OpenStreetMap contributors (ODbL).
  Nominatim
  [usage policy](https://operations.osmfoundation.org/policies/nominatim/)
  is observed (identifying UA, ≤ 1 req/s in-process throttle, aggressive
  cache). This tool is not affiliated with the OSMF.
- **GeoNames** — bundled US postal data (CC-BY 4.0) via `pgeocode`.

## Known limitations

- **US only.** NWS doesn't cover ex-US points; the CLI surfaces NWS's
  `InvalidPoint` as a friendly message.
- **Hourly slice is tz-aware.** The CLI computes "now" in the grid's
  timezone and filters periods by `endTime > now_grid`, so the table never
  shows hours that have already passed in the grid's tz even when the 1-hour
  cache is still warm.
- **`00000` and other malformed ZIPs.** `pgeocode` returns NaN; the
  Nominatim fallback filters by `addresstype ∈ {postcode, city, town,
  village, hamlet, administrative}` so a bus stop never lands as a hit.
  When in doubt, use `--lat,--lon`.

## License

MIT. See [LICENSE](LICENSE). Third-party notices in
[THIRD-PARTY-LICENSES.md](THIRD-PARTY-LICENSES.md).
