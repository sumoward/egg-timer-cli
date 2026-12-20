# Egg, exactly — Python Library & CLI (`egg-exactly`)

[![CI](https://github.com/sumoward/egg-timer-cli/actions/workflows/ci.yml/badge.svg)](https://github.com/sumoward/egg-timer-cli/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/egg-exactly.svg)](https://pypi.org/project/egg-exactly/)
[![License: MIT](https://img.shields.io/badge/License-MIT-1f7a4c.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776ab.svg)](pyproject.toml)
[![Zero Dependencies](https://img.shields.io/badge/Dependencies-0-1f7a4c.svg)](pyproject.toml)

A zero-dependency Python library and terminal egg timer. Part of the **[Egg, exactly](https://sumoward.github.io/egg-timer-site/)** multi-platform collection.

## Consistent cooking times

| Style | Time | Seconds | Texture |
| --- | --- | --- | --- |
| Soft | 6 minutes | 360 | Runny & golden |
| Medium | 8 minutes | 480 | A jammy centre |
| Hard | 11 minutes | 660 | Firm all the way |

Assumes **large, fridge-cold eggs lowered into already-boiling water** at a gentle boil, followed by a user-started **2-minute (120 s) ice bath**.

## Install

```sh
pip install egg-exactly
```

Or from source:

```sh
git clone https://github.com/sumoward/egg-timer-cli.git
cd egg-timer-cli
pip install -e ".[dev]"
```

## CLI usage

Both `egg-exactly` and `egg-timer` (and `python -m egg_exactly`) are installed as entry points.

```sh
# Start an interactive terminal countdown
egg-exactly soft
egg-exactly medium
egg-exactly hard

# Show cooking presets (or machine-readable JSON)
egg-exactly presets
egg-exactly presets --json

# Scriptable / detached workflow (wall-clock deadline persisted to disk)
egg-exactly start soft --detach
egg-exactly status
egg-exactly pause
egg-exactly resume
egg-exactly stop       # acknowledge completion alarm
egg-exactly cool       # start the 2-minute ice bath after cooking finishes
egg-exactly reset
```

Interactive keyboard controls:
- `p` — pause / resume (note: pausing pauses the timer, not the cooking)
- `r` — reset and restart
- `c` — start the 2-minute ice bath after cooking finishes
- `Space` / `Enter` — stop the completion alarm
- `q` — quit (running deadline stays persisted on disk)

## Python library API

### High-level `EggTimer`

```python
from egg_exactly import EggTimer, PRESETS, ICE_BATH_SECONDS

timer = EggTimer("medium")
timer.start()
print(timer.formatted_remaining)  # "08:00"

timer.pause()
timer.resume()

# After cooking finishes:
if timer.is_done:
    timer.acknowledge()
    timer.start_ice_bath()  # 2-minute (120s) cooling phase
```

### Pure immutable state machine

```python
from egg_exactly import initial_state, transition, remaining_ms, format_time

state = initial_state("soft")
state = transition(state, "start", now=1_000_000)
print(format_time(remaining_ms(state, now=1_060_000)))  # "05:00"
```

### Persistence helpers

```python
from egg_exactly import load_state, save_state

state = load_state()   # reads ~/.local/state/egg-exactly/state.json and reconciles deadline
save_state(state)      # atomic write
```

## Publishing to PyPI

### Option 1: GitHub Actions Trusted Publishing (recommended)

Version 0.1.0 is already available on [PyPI](https://pypi.org/project/egg-exactly/). Do not upload it again.

1. In this [project's publishing settings](https://pypi.org/manage/project/egg-exactly/settings/publishing/), confirm or add a **Trusted Publisher** for:
   - PyPI project name: `egg-exactly`
   - Owner: `sumoward`
   - Repository: `egg-timer-cli`
   - Workflow name: `publish.yml`
   - Environment name: `pypi`
2. Bump the version, then tag and push the matching `vX.Y.Z` tag. The tag creates the GitHub Release; it does not upload to PyPI.
3. When ready to publish, run `gh workflow run publish.yml --ref vX.Y.Z` once. Approve the `pypi` environment deployment if it has a required reviewer.

### Option 2: Manual upload with Twine

Use this instead of Trusted Publishing, not in addition to it.

```sh
python -m build
twine check dist/*
twine upload dist/*
```

## Development

```sh
ruff check src tests
pytest -v
python -m build && twine check dist/*
```

MIT licensed.

## Documentation

- [Wiki](https://github.com/sumoward/egg-timer-cli/wiki) — project notes and AI lessons learned. In-repo seed pages are under [`wiki/`](wiki/Home.md) until published to the GitHub wiki.
- [Contributing](CONTRIBUTING.md)
- [Security](SECURITY.md)
- [Code of Conduct](CODE_OF_CONDUCT.md)
- Licence: MIT — see [`LICENSE`](LICENSE).
