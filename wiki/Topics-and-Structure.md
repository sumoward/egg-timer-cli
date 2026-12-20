# Topics and Structure

`src/egg_exactly/timer.py` contains the immutable `TimerState`, preset and phase transitions, restored-state validation, and the `EggTimer` wrapper. Inject a clock for deterministic tests and round only when formatting the display.

`storage.py` reconciles saved JSON with the current time on read and atomically replaces the file on write. Use `EGG_EXACTLY_STATE_FILE` to isolate a run. Otherwise the path follows `XDG_STATE_HOME`, Windows local application data, or the default `~/.local/state/egg-exactly/state.json` on Unix.

`cli.py` handles interactive keys and scriptable commands; `alerts.py` owns the terminal bell and best-effort OS notifications. `pyproject.toml` registers `egg-exactly` and `egg-timer`; `__main__.py` supports `python -m egg_exactly`.
