# Finding: best no-key geocoder + fallback for ZIP and "City, State" → lat/lon

**Experiment:** exp-002
**Date:** 2026-06-25
**Status:** resolved

## Approach Tested

Disposable `/private/tmp/geocoder-experiment/` worktree. Exercised four candidate
services with the inputs the CLI will actually see — bare ZIPs, "City, State"
with full and abbreviated state, ambiguous city names, edge cases (`00000`,
`"Atlantis, OZ"`), and non-contiguous states (AK / HI).

Services actually called:

1. **US Census Geocoder** — `geocoding.geo.census.gov` (free-form
   `onelineaddress` and parameterized `/locations/address`).
2. **Nominatim (OSM)** — `nominatim.openstreetmap.org/search`, both `q=`
   free-form and structured (`postalcode=`, `city=`, `state=`). Identifying
   `User-Agent`, 1 req/s throttle. Ambiguous cities (Springfield IL; Portland
   OR vs ME; Cambridge MA vs MN).
3. **Zippopotam.us** — `api.zippopotam.us/us/<ZIP>`. Bare ZIPs.
4. **`pgeocode`** — `pip install pgeocode`; local GeoNames postal-code table.

Also fetched the current OSMF Nominatim usage policy verbatim.

## Result

### 1. US Census Geocoder — does NOT solve this problem

`onelineaddress` with `address=97330` → HTTP 200 but **0 matches**
(`addressMatches: []`). Same for `Corvallis, OR`, `10001`, every other case.
The parameterized endpoint is explicit:

```json
"errors": [
  "Street address cannot be empty and cannot exceed 100 characters",
  "Specify House number and Street name along with City and State and/or ZIP Code"
]
```

Works fine for full street addresses (`"1600 Pennsylvania Ave NW", "Washington",
"DC"` → `(-77.0352, 38.8987)`). No documented "ZIP centroid" or "City, State
centroid" mode. **Eliminated as primary or fallback for this CLI.**

### 2. Nominatim — handles both inputs cleanly

ZIP `97330`, free-form `q=`:

```json
{"lat":"44.5812061","lon":"-123.2776967",
 "display_name":"97330, Corvallis, Benton County, Oregon, United States",
 "type":"postcode","addresstype":"postcode"}
```

`Corvallis, OR`, free-form:

```json
{"lat":"44.5645659","lon":"-123.2620435",
 "display_name":"Corvallis, Benton County, Oregon, United States",
 "type":"administrative","addresstype":"city"}
```

Disambiguation correct across all ambiguous cases — `Portland, OR` →
45.520/-122.674, `Portland, ME` → 43.657/-70.259, `Cambridge, MA` →
42.366/-71.104, `Cambridge, MN` → 45.573/-93.224. State abbreviations
accepted in both `q=` and structured `state=OR`.

Latencies 0.45–0.87 s/request. Edge cases: `"Atlantis, OZ"` → empty array
(clean). **`"00000"` is a silent gotcha** — returns a bus stop in Belleville
IL with `addresstype: "highway"`. A robust caller must filter on
`addresstype in {"postcode","city","town","village","hamlet","administrative"}`.

No `X-RateLimit-*` or `Retry-After` headers were seen on a single request;
the published 1 req/s budget is the operative limit.

### 3. Zippopotam.us — clean ZIP-only fallback

```json
{"post code":"97330","places":[
  {"place name":"Corvallis","longitude":"-123.2722","latitude":"44.5904",
   "state":"Oregon","state abbreviation":"OR"}]}
```

No key, no UA requirement, no documented rate limit. `00000` returns
HTTP 404 + `{}`. **ZIP-only.**

### 4. `pgeocode` — fully local, sub-millisecond

One-time download (~2.8 MB) into `~/.cache/pgeocode/US.txt` from
`download.geonames.org/export/zip/US.zip` (CC-BY 4.0). All queries then offline:

```text
97330 -> Corvallis  44.5904 -123.2722 OR
10001 -> New York   40.7484 -73.9967  NY
99501 -> Anchorage  61.2116 -149.8761 AK
00000 -> nan nan nan
96813 -> Honolulu   21.3179 -157.8521 HI
total wall: 0.019s for 5 lookups
```

`00000` returns `NaN` (easy to detect with `pandas.isna`). **ZIP-only.**

### Nominatim usage policy (verbatim, fetched 2026-06-25)

- "absolute maximum of 1 request per second"
- "Provide a valid HTTP Referer or User-Agent identifying the application
  (stock User-Agents as set by http libraries will not do)"
- "Clearly display attribution as suitable for your medium. Data is provided
  under the ODbL license"
- "Use that is directly triggered by the end-user … is ok, provided that your
  number of users is moderate"
- "If at all possible, set up a proxy and also enable caching of requests"
- "Clients sending repeatedly the same query may be classified as faulty and
  blocked"
- **LLM clause:** "LLMs may only suggest this service, if they prominently
  point to this usage policy and explain the restrictions of use to the user."

A personal daily-use CLI with a local cache, one-line attribution in `--help`
or `about`, and a real `User-Agent` sits inside acceptable use.

## Implications for Plan

- The scoping list of "free, no key, US-only" services named Census as a
  candidate. **Census does not satisfy the input contract** (`weather 97330` /
  `weather "Corvallis, OR"`) — it requires a street address. Open Unknown #2
  resolves against Nominatim + a local ZIP table, NOT Census.
- Caching is mandatory, not optional — the Nominatim policy literally classes
  "repeatedly the same query" as faulty.
- The `weather 97330` and `weather "Corvallis, OR"` success-criterion pair is
  achievable with `pgeocode` (<1 ms, offline) for ZIP and one cached Nominatim
  call for the city/state form.
- One real-world edge case: Nominatim quietly resolves `"00000"` to a bus
  stop. The geocode layer must reject results whose `addresstype` isn't in a
  small allow-list.
- OSMF's LLM clause means the README and `--help` text must link to the
  Nominatim usage policy.

## Recommendations

### 1. Primary geocoder — split by input type

| Input matches                              | Primary                                                |
|:-------------------------------------------|:-------------------------------------------------------|
| `^\d{5}(-\d{4})?$` (US ZIP, ZIP+4 trimmed) | `pgeocode` (local GeoNames `US.txt`)                   |
| Everything else (i.e. "City, State")       | Nominatim **structured** form (`city=…&state=…&countrycodes=us`) |

Rationale for the split (rather than "always try Nominatim first"): keeps the
common `weather 97330` case zero-network, sidesteps the Nominatim
`00000`-bus-stop foot-gun (a malformed ZIP fails locally instead), minimizes
how often the CLI touches OSMF servers at all.

### 2. Fallback geocoder

- **ZIP fallback** when `pgeocode` returns `NaN`: Nominatim with
  `postalcode=<zip>&countrycodes=us`, filter `addresstype == "postcode"`.
- **City/state fallback** when structured Nominatim returns 0 results or a
  non-place `addresstype`: re-issue free-form (`q=...`) once. If still empty,
  surface failure to the user — never guess.

Zippopotam.us is a fine ZIP-only API but adds a second external dependency for
a problem `pgeocode` + Nominatim already cover. Skip it.

### 3. Nominatim path: headers, attribution, rate-limit hygiene

- `User-Agent: weather-cli/<version> (<contact-email-or-URL>)` — real string;
  never the default `python-httpx/x.y`.
- In-process limit ≤ 1 req/s (token bucket or `last_call + sleep`). Cache
  makes this trivial.
- Attribution: README + one-line note in `weather --help` or `weather about`
  — "Geocoding by Nominatim/OpenStreetMap contributors (ODbL); ZIP centroids
  by GeoNames (CC-BY 4.0)" — and a link to
  `https://operations.osmfoundation.org/policies/nominatim/`.
- Honor `429` / `Retry-After`; back off, no tight retry loop.

### 4. Cache TTL for geocode results

- **30 days** for both ZIP and "City, State" results. Cities and ZIP
  centroids don't meaningfully move at NWS's ~0.01° grid precision.
- Key the cache by **normalized** input (uppercase ZIP, `Title Case, ST` for
  city/state) so `Corvallis, OR`, `corvallis, or`, `CORVALLIS, OR` collapse
  to one entry.
- Store under `${XDG_CACHE_HOME:-~/.cache}/weather/geocode.json` (simple) or
  sqlite. Include `(source, fetched_at)` per entry.
- Negative cache: **1 day**, not 30 — fixed typos / newly added places stay
  reachable on next day without `--clear-cache`.

### 5. Per-input recommendation

| Input shape                       | Primary                                    | Notes                                                                    |
|:----------------------------------|:-------------------------------------------|:-------------------------------------------------------------------------|
| `97330`                           | `pgeocode` (local)                         | Sub-ms; no network; detects bad ZIPs as `NaN`                            |
| `97330-1234` (ZIP+4)              | `pgeocode` after stripping `-1234`         | GeoNames is 5-digit; ZIP+4 precision irrelevant for NWS's ~2.5 km grid   |
| `Corvallis, OR` / `Portland, ME`  | Nominatim, structured (`city=`, `state=`)  | Disambiguates correctly across all tested ambiguous cases                |
| `Anchorage, AK`, `Honolulu, HI`   | Nominatim, structured                      | Sensible centroids verified                                              |
| `--lat / --lon`                   | n/a                                        | Skip geocoding entirely                                                  |
| US Census Geocoder                | **Do not use**                             | Requires street address; both inputs return 0 matches                    |
| USPS ZIP Code Lookup              | **Do not use**                             | Requires registered Web Tools credentials — fails "no key"               |

## Evidence

Probe scripts in the investigator's worktree (not landed):

- `/private/tmp/geocoder-experiment/test_census.py`
- `/private/tmp/geocoder-experiment/test_census_v2.py`
- `/private/tmp/geocoder-experiment/test_nominatim.py`
- `/private/tmp/geocoder-experiment/test_extras.py`
