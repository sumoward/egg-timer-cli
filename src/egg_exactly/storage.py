"""Atomic JSON persistence for Egg, exactly timer state."""

from __future__ import annotations

import contextlib
import json
import os
import tempfile
from pathlib import Path

from egg_exactly.timer import TimerState, initial_state, now_ms, reconcile, restore_state

STATE_ENV_VAR = "EGG_EXACTLY_STATE_FILE"


def default_state_path() -> Path:
    """Return the default path for persisted timer state."""
    override = os.environ.get(STATE_ENV_VAR)
    if override:
        return Path(override).expanduser()

    xdg_state = os.environ.get("XDG_STATE_HOME")
    if xdg_state:
        base = Path(xdg_state).expanduser()
    elif os.name == "nt":
        local_app_data = os.environ.get("LOCALAPPDATA")
        base = Path(local_app_data) if local_app_data else Path.home() / "AppData" / "Local"
    else:
        base = Path.home() / ".local" / "state"

    return base / "egg-exactly" / "state.json"


def load_state(path: Path | str | None = None, *, now: int | None = None) -> TimerState:
    """Load and reconcile timer state from disk, falling back to idle soft on missing/bad files."""
    target = Path(path) if path is not None else default_state_path()
    current = now_ms() if now is None else now
    try:
        raw = target.read_text(encoding="utf-8")
        data = json.loads(raw)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return initial_state()
    return reconcile(restore_state(data), current)


def save_state(state: TimerState, path: Path | str | None = None) -> Path:
    """Atomically write timer state to disk and return the written path."""
    target = Path(path) if path is not None else default_state_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(state.to_dict(), indent=2, sort_keys=True) + "\n"

    fd, tmp_name = tempfile.mkstemp(prefix=".state-", suffix=".tmp", dir=str(target.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, target)
    except BaseException:
        with contextlib.suppress(OSError):
            tmp_path.unlink(missing_ok=True)
        raise
    return target
