"""Egg, exactly — zero-dependency Python library and CLI for boiling the perfect egg."""

from __future__ import annotations

from egg_exactly.storage import default_state_path, load_state, save_state
from egg_exactly.timer import (
    ICE_BATH_SECONDS,
    PRESETS,
    Action,
    EggPreset,
    EggTimer,
    Phase,
    PresetName,
    Status,
    TimerState,
    duration_ms,
    format_time,
    initial_state,
    now_ms,
    reconcile,
    remaining_ms,
    restore_state,
    transition,
)

__version__ = "0.1.0"

__all__ = [
    "ICE_BATH_SECONDS",
    "PRESETS",
    "Action",
    "EggPreset",
    "EggTimer",
    "Phase",
    "PresetName",
    "Status",
    "TimerState",
    "__version__",
    "default_state_path",
    "duration_ms",
    "format_time",
    "initial_state",
    "load_state",
    "now_ms",
    "reconcile",
    "remaining_ms",
    "restore_state",
    "save_state",
    "transition",
]
