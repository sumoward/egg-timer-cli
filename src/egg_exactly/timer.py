"""Pure egg-timer state machine and high-level EggTimer library class.

Timing assumptions shared across the Egg, exactly collection:
- Large, fridge-cold eggs lowered into already-boiling water at a gentle boil.
- Soft: 6 minutes (360 s) — Runny & golden
- Medium: 8 minutes (480 s) — A jammy centre
- Hard: 11 minutes (660 s) — Firm all the way
- Ice bath: 2 minutes (120 s) — User-started after cooking finishes (not automatic)
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

PresetName = Literal["soft", "medium", "hard"]
Phase = Literal["cook", "cool"]
Status = Literal["idle", "running", "paused", "done"]
Action = Literal["get", "select", "start", "pause", "resume", "reset", "cool", "acknowledge"]

ICE_BATH_SECONDS: int = 120


@dataclass(frozen=True, slots=True)
class EggPreset:
    """Immutable cooking preset metadata."""

    name: PresetName
    label: str
    seconds: int
    texture: str

    @property
    def minutes(self) -> int:
        return self.seconds // 60

    @property
    def duration_ms(self) -> int:
        return self.seconds * 1000


PRESETS: dict[PresetName, EggPreset] = {
    "soft": EggPreset(name="soft", label="Soft", seconds=360, texture="Runny & golden"),
    "medium": EggPreset(name="medium", label="Medium", seconds=480, texture="A jammy centre"),
    "hard": EggPreset(name="hard", label="Hard", seconds=660, texture="Firm all the way"),
}

_VALID_STATUSES = frozenset({"idle", "running", "paused", "done"})
_VALID_PHASES = frozenset({"cook", "cool"})


def now_ms() -> int:
    """Return current Unix wall-clock time in milliseconds."""
    return int(time.time() * 1000)


@dataclass(frozen=True, slots=True)
class TimerState:
    """Immutable persisted timer snapshot."""

    preset: PresetName
    phase: Phase
    status: Status
    remaining_ms: int
    ends_at_ms: int | None
    alerting: bool
    completed_at_ms: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "preset": self.preset,
            "phase": self.phase,
            "status": self.status,
            "remaining_ms": self.remaining_ms,
            "ends_at_ms": self.ends_at_ms,
            "alerting": self.alerting,
            "completed_at_ms": self.completed_at_ms,
        }


def duration_ms(state: TimerState) -> int:
    """Return total duration in milliseconds for the state's active phase."""
    if state.phase == "cool":
        return ICE_BATH_SECONDS * 1000
    return PRESETS[state.preset].duration_ms


def initial_state(preset: PresetName = "soft") -> TimerState:
    """Create a fresh idle cooking state for the given preset."""
    if preset not in PRESETS:
        raise ValueError(f"Choose a valid egg style ({', '.join(PRESETS)}).")
    return TimerState(
        preset=preset,
        phase="cook",
        status="idle",
        remaining_ms=PRESETS[preset].duration_ms,
        ends_at_ms=None,
        alerting=False,
        completed_at_ms=None,
    )


def _is_valid_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def restore_state(value: Any) -> TimerState:
    """Validate and restore a persisted dict into a TimerState, falling back to idle soft."""
    if not isinstance(value, dict):
        return initial_state()

    preset = value.get("preset")
    phase = value.get("phase")
    status = value.get("status")
    rem = value.get("remaining_ms")
    ends_at = value.get("ends_at_ms")
    alerting = value.get("alerting")
    completed_at = value.get("completed_at_ms")

    if (
        not isinstance(preset, str)
        or preset not in PRESETS
        or not isinstance(status, str)
        or status not in _VALID_STATUSES
    ):
        return initial_state()

    resolved_phase: Phase = "cool" if phase == "cool" else "cook"
    max_ms = (ICE_BATH_SECONDS if resolved_phase == "cool" else PRESETS[preset].seconds) * 1000

    if not _is_valid_number(rem) or rem < 0 or rem > max_ms:
        return initial_state()

    if status == "running":
        if not _is_valid_number(ends_at) or ends_at <= 0:
            return initial_state()
        resolved_ends_at: int | None = int(ends_at)
    else:
        resolved_ends_at = None

    resolved_completed_at: int | None = (
        int(completed_at)
        if status == "done" and _is_valid_number(completed_at) and completed_at > 0
        else None
    )

    return TimerState(
        preset=preset,
        phase=resolved_phase,
        status=status,
        remaining_ms=int(rem),
        ends_at_ms=resolved_ends_at,
        alerting=(status == "done" and alerting is True),
        completed_at_ms=resolved_completed_at,
    )


def remaining_ms(state: TimerState, now: int | None = None) -> int:
    """Return remaining milliseconds for a state at wall-clock timestamp `now`."""
    current = now_ms() if now is None else now
    if state.status == "running" and state.ends_at_ms is not None:
        return min(duration_ms(state), max(0, state.ends_at_ms - current))
    return min(duration_ms(state), max(0, state.remaining_ms))


def reconcile(state: TimerState, now: int | None = None) -> TimerState:
    """Advance a running timer to `done` if its absolute deadline has passed."""
    current = now_ms() if now is None else now
    if state.status == "running" and remaining_ms(state, current) == 0:
        return TimerState(
            preset=state.preset,
            phase=state.phase,
            status="done",
            remaining_ms=0,
            ends_at_ms=None,
            alerting=True,
            completed_at_ms=state.ends_at_ms if state.ends_at_ms is not None else current,
        )
    return state


def transition(
    input_state: TimerState,
    action: Action,
    *,
    preset: PresetName | None = None,
    now: int | None = None,
) -> TimerState:
    """Apply a state transition action and return the next immutable TimerState."""
    current = now_ms() if now is None else now
    state = reconcile(input_state, current)

    if action == "get":
        return state

    if action == "select":
        if preset not in PRESETS:
            raise ValueError(f"Choose a valid egg style ({', '.join(PRESETS)}).")
        if state.status in ("running", "paused"):
            return state
        return initial_state(preset)

    if action == "start":
        if state.status != "idle":
            return state
        return TimerState(
            preset=state.preset,
            phase=state.phase,
            status="running",
            remaining_ms=state.remaining_ms,
            ends_at_ms=current + state.remaining_ms,
            alerting=False,
            completed_at_ms=None,
        )

    if action == "pause":
        if state.status != "running":
            return state
        return TimerState(
            preset=state.preset,
            phase=state.phase,
            status="paused",
            remaining_ms=remaining_ms(state, current),
            ends_at_ms=None,
            alerting=False,
            completed_at_ms=None,
        )

    if action == "resume":
        if state.status != "paused":
            return state
        return TimerState(
            preset=state.preset,
            phase=state.phase,
            status="running",
            remaining_ms=state.remaining_ms,
            ends_at_ms=current + state.remaining_ms,
            alerting=False,
            completed_at_ms=None,
        )

    if action == "reset":
        return initial_state(state.preset)

    if action == "cool":
        if state.status == "done" and state.phase == "cook":
            cool_ms = ICE_BATH_SECONDS * 1000
            return TimerState(
                preset=state.preset,
                phase="cool",
                status="running",
                remaining_ms=cool_ms,
                ends_at_ms=current + cool_ms,
                alerting=False,
                completed_at_ms=None,
            )
        return state

    if action == "acknowledge":
        return TimerState(
            preset=state.preset,
            phase=state.phase,
            status=state.status,
            remaining_ms=state.remaining_ms,
            ends_at_ms=state.ends_at_ms,
            alerting=False,
            completed_at_ms=state.completed_at_ms,
        )

    raise ValueError(f"Unknown timer action: {action!r}")


def format_time(ms: int) -> str:
    """Format milliseconds as MM:SS, rounding up partial seconds until zero."""
    seconds = math.ceil(max(0, ms) / 1000)
    minutes, rem_seconds = divmod(seconds, 60)
    return f"{minutes:02d}:{rem_seconds:02d}"


class EggTimer:
    """High-level stateful wrapper around the pure egg timer state machine.

    Accepts an injectable `clock` returning Unix milliseconds for deterministic testing.
    """

    def __init__(
        self,
        preset: PresetName = "soft",
        *,
        state: TimerState | None = None,
        clock: Callable[[], int] = now_ms,
    ) -> None:
        self._clock = clock
        self._state = state if state is not None else initial_state(preset)

    @property
    def state(self) -> TimerState:
        self._state = reconcile(self._state, self._clock())
        return self._state

    @property
    def remaining_ms(self) -> int:
        now = self._clock()
        self._state = reconcile(self._state, now)
        return remaining_ms(self._state, now)

    @property
    def formatted_remaining(self) -> str:
        return format_time(self.remaining_ms)

    @property
    def is_done(self) -> bool:
        return self.state.status == "done"

    @property
    def is_alerting(self) -> bool:
        return self.state.alerting

    @property
    def progress(self) -> float:
        """Completion ratio in [0.0, 1.0] for the current phase."""
        total = duration_ms(self.state)
        if total <= 0:
            return 1.0
        rem = self.remaining_ms
        return max(0.0, min(1.0, 1.0 - (rem / total)))

    def to_dict(self) -> dict[str, Any]:
        return self.state.to_dict()

    @classmethod
    def from_dict(
        cls,
        data: Any,
        *,
        clock: Callable[[], int] = now_ms,
    ) -> EggTimer:
        restored = reconcile(restore_state(data), clock())
        return cls(preset=restored.preset, state=restored, clock=clock)

    def select(self, preset: PresetName) -> TimerState:
        self._state = transition(self._state, "select", preset=preset, now=self._clock())
        return self._state

    def start(self) -> TimerState:
        self._state = transition(self._state, "start", now=self._clock())
        return self._state

    def pause(self) -> TimerState:
        self._state = transition(self._state, "pause", now=self._clock())
        return self._state

    def resume(self) -> TimerState:
        self._state = transition(self._state, "resume", now=self._clock())
        return self._state

    def reset(self) -> TimerState:
        self._state = transition(self._state, "reset", now=self._clock())
        return self._state

    def start_ice_bath(self) -> TimerState:
        self._state = transition(self._state, "cool", now=self._clock())
        return self._state

    def acknowledge(self) -> TimerState:
        self._state = transition(self._state, "acknowledge", now=self._clock())
        return self._state
