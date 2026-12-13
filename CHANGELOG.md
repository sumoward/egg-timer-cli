# Changelog

All notable changes to `egg-exactly` are documented here.

## [0.1.0] - 2026-12-13

### Added
- Zero-dependency Python library (`egg_exactly`) with shared 6 / 8 / 11 minute presets (Soft, Medium, Hard) and explicit 2-minute ice-bath phase.
- Wall-clock deadline state machine (`TimerState`, `EggTimer`, `transition`, `reconcile`, `restore_state`, `format_time`) resilient to process pauses and machine sleep.
- `EggTimer.progress` completion ratio and `EggTimer.to_dict()` / `EggTimer.from_dict()` serialization helpers.
- Atomic JSON state persistence (`load_state`, `save_state`) with `EGG_EXACTLY_STATE_FILE` override and resilient fallback on missing, corrupt, non-UTF-8, or malformed JSON files.
- Terminal CLI (`egg-exactly`, `egg-timer`, `python -m egg_exactly`) with live interactive countdown, detached commands, shorthand presets with leading or trailing options, JSON output (including `eta` while running), terminal bell, and best-effort desktop notifications.
- GitHub Actions CI (Python 3.10–3.13) and PyPI Trusted Publishing workflow.
