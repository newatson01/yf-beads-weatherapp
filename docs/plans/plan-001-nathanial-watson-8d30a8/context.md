# Project Environment Context

_Snapshot taken at plan-authoring time. Cold readers: verify these values
against the current environment before acting. The snapshot header below
records the machine and date of capture._

## Project environment

`/Users/nathanialwatson/Documents/playground` is a personal scratch / playground
git repo. It has no remote (`git remote -v` is empty) and no upstream issue
tracker. The repo is a host for one-off projects and exploratory work; this
plan is the first concrete project tracked here.

The plan builds a Python CLI (`weather`) inside this repo. There is no
pre-existing application stack to integrate with — the plan creates the
Python package, `pyproject.toml`, and tests from scratch under the repo root.
`bd` is initialized local-only (no Dolt remote, no upstream tracker
configured) as of 2026-06-25 — see the prior `yf doctor --repair --local-only`
in the session log.

The operator's wider conventions: organizational repos live under
`~/github/` and dev documentation generally lands in
`~/EVRIvaultNW/`. This playground repo is intentionally outside both
trees, so documentation (this plan, findings, reviews) stays in-repo
under `docs/plans/`.

## Tool inventory

<!-- snapshot: host=Nathanials-MacBook-Air.local date=2026-06-25 -->

- `bd`: bd version 1.0.5 (Homebrew)
- `git`: git version 2.51.2
- `uv`: uv 0.11.14 (3fdfdc7d4 2026-05-12 aarch64-apple-darwin)
- `python`: Python 3.13.11
- `gh`: gh version 2.92.0 (2026-04-28)
- `glab`: not present
- `claude`: not present

## Paths

- Repo root: `/Users/nathanialwatson/Documents/playground`
- Working directory at plan creation: `/Users/nathanialwatson/Documents/playground`
- Plan directory: `docs/plans/plan-001-nathanial-watson-8d30a8`

## Operator identity

- Git user: `nathanial-watson`
- Contact (per `~/CLAUDE.md`): `watson@eigenvector.com`
- Role: sole operator of this playground repo; full authority over plan
  scope, approval, and execution. No reviewers / approvers other than the
  operator themselves.
- This contact email is also the **identifying string the CLI itself
  needs** for its `User-Agent` (NWS + Nominatim) — first-run prompt will
  capture it into `~/.config/weather/config.toml`'s `identity.contact`.

## Runtime assumptions

- **OS / shell.** macOS 15.x (Darwin 25.5.0), zsh. The plan does not assume
  Linux-specific tooling; `platformdirs` handles the XDG-vs-macOS cache /
  config path divergence.
- **Python.** 3.11+ available via `uv` (the operator's `uv` resolves
  Python 3.13.11 by default per the tool inventory).
- **Network access.**
  - Outbound HTTPS to `https://api.weather.gov` (no API key).
  - Outbound HTTPS to `https://nominatim.openstreetmap.org`, ≤ 1 req/s,
    with a real identifying `User-Agent` and ODbL attribution (see exp-002
    `Recommendations §3`).
  - One-time `https://download.geonames.org/export/zip/US.zip` download
    (~2.8 MB) when `pgeocode` first runs; cached under
    `~/.cache/pgeocode/US.txt`.
- **Credentials.** None — no API keys, no auth tokens. The CLI requires a
  real contact email in config (identifying UA), but that is not a secret.
- **Side-effect permissions.**
  - Read/write under `${XDG_CONFIG_HOME:-~/.config}/weather/` and
    `${XDG_CACHE_HOME:-~/.cache}/weather/`.
  - `uv tool install .` writes the `weather` console script into the
    user-level `uv` tools directory (already on PATH per the operator's
    setup); no `sudo` involved.
- **Time.** The CLI reads the local clock and the grid's `points.properties.
  timeZone`. Plan assumes the host clock is reasonably accurate (NTP-synced)
  — an hour of clock skew would mis-window the "next 12 hours" hourly
  slice.
- **Beads / git.** `bd` is initialized local-only at the repo root (no Dolt
  remote, no upstream tracker). Plan execution writes beads to the
  embedded Dolt DB and code to the working tree; nothing is pushed
  upstream by default (yf-plan's conservative push policy).

## Adjacent-concept glossary

_Optional._ Terms, acronyms, or project-specific jargon the plan uses.

## Additional context

_Optional._ Anything else a cold reader needs that does not fit above.
