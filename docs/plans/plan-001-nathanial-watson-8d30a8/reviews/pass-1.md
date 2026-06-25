# Plan Red-Team: plan-001-nathanial-watson-8d30a8

**Pass:** 1
**Date:** 2026-06-25
**Status:** resolved (all 16 items addressed in plan.md v2 — frozen)

## Verdict: REVISE

The plan is unusually well-grounded — investigations validated the two real
unknowns (NWS contract + geocoding), the data flow matches the findings, and
the success criteria are concrete and testable. But several issues need to be
addressed before approval: a TTL contradiction between plan and findings,
multiple multi-deliverable issues (especially 1.2 and 2.5), a missing
dependency on the configured-units pathway, and a few risk gaps (timezone,
ZIP+4, cache corruption, station-fallback bound) that the plan acknowledges
only implicitly.

## Strengths

- Approach is faithfully derived from the findings — canonical sequence,
  exact JSON paths, server-driven TTLs, station fallback, problem+json
  routing, OSMF policy attribution all show up where they should.
- Capability gate around `identity.contact` is well-targeted: it gates
  exactly the issues that hit NWS / Nominatim with a real UA (3.2, 5.5) and
  has a falsifiable test command.
- Risks table is tied to evidence from exp-001 / exp-002 rather than
  generic platitudes.
- Single JSON cache file keyed by URL with per-entry TTL is the right
  complexity for daily personal use — no sqlite, no eviction tree.
- Success Criteria are concrete and externally checkable (specific inputs,
  <2 s warm cache, four named error modes with non-zero exits and no
  traceback).

## Concerns

### C1 — Plan ↔ findings TTL contradiction on alerts — **high**

exp-001 (line 95) sets the alerts cache to `5 s` from `max-age=5`;
Recommendation 4 (line 205) says `30–60 s` with the explicit guidance "never
aggressive". The plan's Approach §Data Flow and §Caching both use
`30–60 s`. So the plan is consistent with the recommendation, but the
data-flow comment "(cache 30–60 s)" alongside `cache-control` "verbatim"
creates an internal contradiction: if TTLs come from `cache-control` verbatim
then alerts should be 5 s.

**Recommendation:** Edit Approach §Caching to say "TTLs come from server
`cache-control`, with a per-endpoint floor of 30 s for alerts (NWS's
`max-age=5` is too tight for a daily-use CLI)".

### C2 — Issue 1.2 not single-deliverable — **high**

Issue 1.2 creates 7 files (`__init__`, `__main__`, `cli`, `config`,
`identity`, `paths`, `errors`). Several of those (`cli`, `config`, `paths`)
are re-created as deliverables of 1.3, 1.4, 1.5. So 1.2 is either a no-op
or duplicates subsequent issues. `identity.py` and `errors.py` have no
owning issue — `identity.py` in particular owns UA-building logic that 3.2
needs.

**Recommendation:** Replace 1.2 with two issues: (a) "1.2a: package init +
entrypoint" — `__init__.py` (version constant) + `__main__.py`; (b) "1.2b:
`weather/identity.py` — build `User-Agent` from package version +
`config.identity.contact`". Drop the placeholder `errors.py` from 1.2
entirely — it's owned by Issue 4.6. Re-thread 3.2's dep on the new 1.2b.

### C3 — Issue 2.5 multi-deliverable, duplicates 2.1 — **medium**

2.1 already specifies "dispatcher (ZIP regex / "City, State" parser /
`--lat,--lon` short-circuit)". 2.5 then "Wires dispatcher → zip_local →
Nominatim ZIP fallback" plus "dispatcher → Nominatim structured → free-form
fallback". Wiring *is* the dispatcher body. 2.5 is essentially 2.1's
implementation; the split is artificial.

**Recommendation:** Fold 2.5 into 2.1 ("dispatcher with full fallback
chains, ZIP+4 stripping, addresstype allow-list filter"), OR rename 2.5 to
"integration test: dispatcher across all 5 input shapes (bare ZIP, ZIP+4,
City+ST, City+full state, --lat/--lon, unresolvable)".

### C4 — Units-conversion path unowned for forecast endpoints in metric mode — **medium**

Approach §Unit conversion says "Forecast endpoints already return imperial
strings — render them as-is." Correct for `imperial`, wrong for `metric`:
`windSpeed: "7 mph"`, `temperature: 72, temperatureUnit: "F"` need
conversion when `units.preset = "metric"`. The plan offers `--units` and a
config preset but never assigns the forecast-side metric conversion to an
issue. Issue 4.1 says "WMO→imperial / metric helpers" — observations only.

**Recommendation:** Either (a) drop `metric` from the Approach and document
imperial-only (matches NWS native; tight scope; fine for US-only daily
use), OR (b) extend Issue 4.1 to "WMO→imperial/metric + imperial-string→
metric helpers (parse `"7 mph"`, F→C, mph→km/h)" and add a 5.4 test case.

### C5 — Hourly slice has a timezone bug waiting to happen — **medium**

Issue 4.3 says "next 12 hours" but `forecast_hr.properties.periods[0].
startTime` is wall-clock in the grid's tz (e.g. America/Los_Angeles), not
the user's local tz, and not necessarily "now". `periods[0]` could be the
current hour or could be an hour stale if the 1 h cache hasn't rolled. The
plan does not say how "next 12 hours" is computed.

**Recommendation:** Add a one-line spec to Issue 4.3 — "compute `now_in_
grid_tz = datetime.now(tz=ZoneInfo(points.properties.timeZone))`; take the
first 12 `periods` whose `endTime > now_in_grid_tz`. Never trust
`periods[0]` to be the current hour."

### C6 — Station fallback has no loop bound — **medium**

Issue 3.4 says "iterate `stations.features[i]` until non-null core fields".
exp-001 reports 70 stations for Corvallis, 40 for NYC. Worst case (all
stations have `Z`-QC `temperature.value: null`) walks all 70 with a network
hit per station — at 160 ms each, 11 s, blowing the <2 s warm-cache
criterion and poisoning the cache with 70 entries.

**Recommendation:** Cap at 5 stations. If none yield valid temp+wind,
render the best-available with a "(degraded observation)" note rather than
scanning the entire list.

### C7 — Concurrent invocations corrupt the JSON cache — **medium**

Plan §Caching says "Single JSON cache at `…/weather/cache.json`". Two
terminals running `weather` simultaneously will race on read-modify-write.
Daily-use CLI in a multi-terminal workflow is exactly that case. No risk
row mentions this, no issue mentions file locking or atomic replace.

**Recommendation:** Add to Issue 3.1: "atomic write via tempfile +
`os.replace`; tolerate concurrent read of a half-written file by treating
`JSONDecodeError` as cache miss". Add a Risks row: "Concurrent CLI
invocations corrupt cache.json — atomic-replace on write; treat decode
errors as cache miss".

### C8 — Issues 4.4 and 4.5 silently miss their `units.py` dep — **low**

4.4 (7-day) renders `temperature` + `temperatureUnit` from forecast. 4.5
(alerts) renders pure text. Neither lists `depends-on: 4.1`. 4.4 needs 4.1
if metric stays in scope (C4) or if the renderer wants to normalize the
degree-symbol rendering. 4.5 is fine without it.

**Recommendation:** If metric stays in scope (C4 resolution), add
`depends-on: 4.1` to 4.4. If not, leave 4.4 alone and explicitly note 4.5
has no unit dep.

### C9 — Risk table missing ZIP+4 / `00000` foot-gun — **low**

Issue 2.2 says "ZIP+4 stripped" but Risks doesn't track it. The bus-stop
foot-gun from `00000` is in exp-002 but doesn't appear in Risks; mitigated
implicitly by the addresstype allow-list in 2.3 but never named.

**Recommendation:** Add a Risks row: "Malformed ZIP (`00000`, `12345-`,
leading-zero stripped by shell) resolves to a non-place — `pgeocode`
returns NaN; Nominatim filtered by addresstype allow-list; `--lat/--lon`
is the escape hatch."

### C10 — Capability Gate name is non-standard — **low**

"Capability Gate" suggests a vendor capability check; this is really a
"Configuration Gate" or "Identity Gate" — config has `identity.contact`
set. Cosmetic.

**Recommendation:** Rename to "Configuration Gate: identifying contact
configured".

## Missing

### M1 — No live-network gate before Issue 5.5

5.5 calls NWS live; the capability gate covers identity but not
connectivity. Without it, 5.5 can fail in three ways (no UA, no network,
NWS down) and only one is gated.

**Recommendation:** Add a gate "Network reachability" with condition
`curl -sf -H 'User-Agent: smoke-test' https://api.weather.gov/points/
44.5646,-123.262 | jq -e .properties.forecast` blocking 5.5 only.

### M2 — No issue covers `weather config get <key>`

The capability gate's test command requires `weather config get
identity.contact`. Issue 1.5 lists `config set` but not `config get`.

**Recommendation:** Add `config get` to Issue 1.5's stub list.

### M3 — Test fixtures aren't named

Issue 5.4 uses `respx` to mock httpx — but the fixtures
(`points_corvallis.json`, `forecast_corvallis.json`,
`obs_null_temp.json`, `alerts_empty.json`, `alerts_active.json`,
`problem_invalid_point.json`, `pgeocode_nan.json`) aren't enumerated.

**Recommendation:** Add to 5.4 deliverables: "`tests/fixtures/` —
snapshot real JSON responses captured during exp-001."

### M4 — No coverage of `weather --clear-cache`

Risks refers to `--clear-cache` and Issue 1.5 lists it as a global flag.
But no issue implements the cache-clear semantics.

**Recommendation:** Add to Issue 3.1: "`--clear-cache` flag wipes both
`cache.json` and `geocode.json` atomically".

### M5 — No timezone spec for the current observation timestamp

Issue 4.2 lists "observation timestamp + station + staleness" but doesn't
specify whether the timestamp is rendered in user-local, grid-local, or
UTC. exp-001 shows `2026-06-25T21:05:00+00:00` (UTC).

**Recommendation:** One-line spec in 4.2 — "render observation timestamp
in `points.properties.timeZone`; show 'X min ago' relative to `now()`."

## Gate Assessment

- The single Capability Gate is well-scoped and falsifiable; gates the
  right issues (3.2, 5.5). Test command requires the `config get` verb
  that M2 calls out as missing.
- A live-network gate before 5.5 would help (see M1).
- A "cache-layer green" gate before E2E is not necessary — 5.4's
  respx-mocked unit tests cover cache logic and 5.5 is env-gated.

## Upstream Assessment

- Upstream Issues table is empty with the note "no upstream tracker
  configured for this repo." Consistent with a fresh `Documents/playground`
  working directory.
- The `yf-beads-upstream` preflight detect-and-offer would not fire here
  (no `remote.origin.url`), so the empty table is correct rather than a
  gap.
- One latent risk worth a note: if the repo is ever made public, OSMF and
  GeoNames CC-BY 4.0 attribution obligations attach to *distribution*, not
  just runtime. Issue 5.2's README covers runtime; a `LICENSE` +
  third-party-licenses block isn't in the plan. Not blocking — flag for
  the operator.

## Operator Resolutions

| #    | Severity | Concern                                                                | Status   | Resolution |
|:-----|:---------|:-----------------------------------------------------------------------|:---------|:-----------|
| C1   | high     | Plan ↔ findings TTL contradiction on alerts (30–60 s vs 5 s)           | resolved | Approach §Caching now states: TTLs from server `cache-control`, with a 30 s floor on alerts (NWS's `max-age=5` too tight for daily use). Data-flow comment + Issue 3.1 aligned. |
| C2   | high     | Issue 1.2 not single-deliverable (7 files, dups 1.3/1.4/1.5)           | resolved | 1.2 split into 1.2a (`__init__.py` + `__main__.py`) and 1.2b (`identity.py` — UA builder). `errors.py` removed from 1.2; owned by 4.6. 3.2 now depends on 1.2b + 3.1. |
| C3   | medium   | Issue 2.5 duplicates 2.1's dispatcher                                  | resolved | 2.5 renamed to "Integration test for the dispatcher" — covers all 5 input shapes + the `00000` foot-gun. 2.1 absorbed the dispatcher wiring + ZIP+4 stripping + allow-list filter. |
| C4   | medium   | Metric mode unowned for forecast endpoints                             | resolved | Operator chose to **keep metric**. Issue 4.1 extended: "WMO→imperial/metric helpers for observations **and** imperial-string→metric helpers for forecast values (parse `\"7 mph\"`, F→C, mph→km/h)". Success criterion added for metric path. |
| C5   | medium   | Hourly slice timezone bug ("next 12 hours" underspecified)             | resolved | Issue 4.3 now specifies tz-aware filter: `now_grid = datetime.now(tz=ZoneInfo(points.properties.timeZone))`, take first 12 periods with `endTime > now_grid`. Approach §Time-zone handling makes this load-bearing. |
| C6   | medium   | Station fallback has no loop bound (up to 70 stations)                 | resolved | Issue 3.4 capped at 5 stations; if none yield valid temp+wind, render best-available with "(degraded observation)" note. Risks row updated. |
| C7   | medium   | Concurrent CLI invocations corrupt cache.json                          | resolved | Issue 3.1 spec: atomic write via `tempfile.NamedTemporaryFile` + `os.replace`; readers treat `JSONDecodeError` as cache miss. New Risks row + new Success Criterion for the two-terminal test. |
| C8   | low      | 4.4 / 4.5 missing `depends-on: 4.1` (contingent on C4)                 | resolved | Metric is in scope, so 4.4 now `depends-on: 4.1`. 4.5 explicitly noted "no unit dep (pure text)". |
| C9   | low      | Risks table missing ZIP+4 / `00000` foot-gun                           | resolved | New Risks row covers `00000` / `12345-` / shell-stripped leading zeros; mitigation cites `pgeocode` NaN + addresstype allow-list + `--lat/--lon` escape hatch. |
| C10  | low      | "Capability Gate" name is non-standard (cosmetic)                      | resolved | Renamed to **Configuration Gate: identifying contact configured**. Updated references in Risks + Issue 3.2 + Issue 5.5 gating. |
| M1   | missing  | No live-network gate before 5.5                                        | resolved | Added **Network Reachability Gate** (auto, blocks 5.5 only) with a concrete `curl + jq` test against `api.weather.gov/points/...`. |
| M2   | missing  | No `weather config get` verb (gate test command needs it)              | resolved | Issue 1.5 now lists `config get` and `config set`; Issue 1.4 exposes `get(key)` / `set(key, value)` helpers. |
| M3   | missing  | Test fixtures unnamed in 5.4                                           | resolved | Issue 5.4 enumerates 10 named fixtures under `tests/fixtures/` (`points_corvallis.json` … `problem_parameter_error.json`). |
| M4   | missing  | No issue implements `--clear-cache`                                    | resolved | Issue 3.1 now owns `clear()` that empties both `cache.json` + `geocode.json` atomically; Issue 1.5's `--clear-cache` flag delegates to it. |
| M5   | missing  | No timezone spec for observation timestamp in 4.2                      | resolved | Issue 4.2 spec: render in `points.properties.timeZone`, show "X min ago" relative to `now()`. Approach §Time-zone handling makes this load-bearing. |
| U1   | upstream | Distribution-time LICENSE + GeoNames CC-BY attribution not in plan     | resolved | Operator opted in. New Issue 5.6 covers `LICENSE` + `THIRD-PARTY-LICENSES.md` (OSMF ODbL + GeoNames CC-BY 4.0), separate from runtime attribution in 5.2's README. |
