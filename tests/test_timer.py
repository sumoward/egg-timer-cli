from __future__ import annotations

import pytest

from egg_exactly import (
    ICE_BATH_SECONDS,
    PRESETS,
    EggTimer,
    duration_ms,
    format_time,
    initial_state,
    reconcile,
    remaining_ms,
    restore_state,
    transition,
)


def test_shared_presets_match_collection() -> None:
    assert PRESETS["soft"].seconds == 360
    assert PRESETS["medium"].seconds == 480
    assert PRESETS["hard"].seconds == 660
    assert ICE_BATH_SECONDS == 120


def test_countdown_follows_elapsed_wall_time() -> None:
    state = transition(initial_state("soft"), "start", now=10_000)
    assert state.status == "running"
    assert state.ends_at_ms == 370_000
    assert remaining_ms(state, now=15_500) == 354_500
    assert format_time(354_500) == "05:55"


def test_pause_retains_partial_seconds_and_resume_excludes_paused_time() -> None:
    started = transition(initial_state("medium"), "start", now=1_000)
    paused = transition(started, "pause", now=2_350)
    assert paused.status == "paused"
    assert paused.remaining_ms == 478_650
    assert paused.ends_at_ms is None

    resumed = transition(paused, "resume", now=60_000)
    assert resumed.status == "running"
    assert resumed.ends_at_ms == 538_650
    assert remaining_ms(resumed, now=60_000) == 478_650


def test_repeated_start_or_resume_cannot_extend_running_timer() -> None:
    started = transition(initial_state("soft"), "start", now=5_000)
    assert transition(started, "start", now=9_000) == started
    assert transition(started, "resume", now=9_000) == started


def test_preset_selection_is_locked_until_reset() -> None:
    running = transition(initial_state("soft"), "start", now=1_000)
    assert transition(running, "select", preset="hard", now=2_000).preset == "soft"

    paused = transition(running, "pause", now=3_000)
    assert transition(paused, "select", preset="hard", now=4_000).preset == "soft"

    reset = transition(paused, "reset", now=5_000)
    assert transition(reset, "select", preset="hard", now=6_000).preset == "hard"


def test_expiration_takes_priority_over_pause_and_never_goes_negative() -> None:
    started = transition(initial_state("soft"), "start", now=1_000)
    after_deadline = 1_000 + 360_000 + 15_000
    assert remaining_ms(started, now=after_deadline) == 0

    paused = transition(started, "pause", now=after_deadline)
    assert paused.status == "done"
    assert paused.alerting is True
    assert paused.completed_at_ms == 361_000


def test_acknowledge_stops_alarm_but_preserves_done_state() -> None:
    started = transition(initial_state("soft"), "start", now=1_000)
    done = reconcile(started, now=400_000)
    assert done.status == "done"
    assert done.alerting is True

    acked = transition(done, "acknowledge", now=401_000)
    assert acked.status == "done"
    assert acked.alerting is False
    assert acked.completed_at_ms == 361_000


def test_ice_bath_starts_only_after_cook_completes_and_cannot_restart() -> None:
    idle = initial_state("soft")
    assert transition(idle, "cool", now=1_000) == idle

    started = transition(idle, "start", now=1_000)
    assert transition(started, "cool", now=2_000) == started

    done_cook = reconcile(started, now=361_000)
    cooling = transition(done_cook, "cool", now=370_000)
    assert cooling.phase == "cool"
    assert cooling.status == "running"
    assert cooling.remaining_ms == 120_000
    assert cooling.ends_at_ms == 490_000
    assert cooling.alerting is False
    assert duration_ms(cooling) == 120_000

    done_cool = reconcile(cooling, now=490_000)
    assert done_cool.status == "done"
    assert done_cool.phase == "cool"
    assert done_cool.alerting is True
    # Cannot start a second ice bath directly from done cool
    assert transition(done_cool, "cool", now=495_000) == done_cool


def test_restore_state_survives_valid_and_discards_malformed() -> None:
    running = transition(initial_state("hard"), "start", now=10_000)
    restored = restore_state(running.to_dict())
    assert restored == running

    assert restore_state(None) == initial_state("soft")
    bad_preset = {"preset": "poached", "status": "idle", "remaining_ms": 0}
    assert restore_state(bad_preset) == initial_state()
    bad_running = {
        "preset": "soft",
        "status": "running",
        "remaining_ms": 1000,
        "ends_at_ms": None,
    }
    assert restore_state(bad_running) == initial_state()
    bad_remaining = {"preset": "soft", "status": "idle", "remaining_ms": 999_999}
    assert restore_state(bad_remaining) == initial_state()


def test_format_time_rounds_up_until_zero() -> None:
    assert format_time(0) == "00:00"
    assert format_time(-500) == "00:00"
    assert format_time(1) == "00:01"
    assert format_time(1000) == "00:01"
    assert format_time(1001) == "00:02"
    assert format_time(360_000) == "06:00"


def test_invalid_preset_raises() -> None:
    with pytest.raises(ValueError):
        initial_state("poached")  # type: ignore[arg-type]


def test_egg_timer_class_lifecycle() -> None:
    current = [100_000]
    timer = EggTimer("soft", clock=lambda: current[0])

    assert timer.formatted_remaining == "06:00"
    timer.start()
    current[0] += 60_000
    assert timer.formatted_remaining == "05:00"

    timer.pause()
    current[0] += 30_000
    assert timer.formatted_remaining == "05:00"

    timer.resume()
    current[0] += 300_000
    assert timer.is_done is True
    assert timer.is_alerting is True

    timer.acknowledge()
    assert timer.is_alerting is False

    timer.start_ice_bath()
    assert timer.state.phase == "cool"
    assert timer.formatted_remaining == "02:00"
    current[0] += 120_000
    assert timer.is_done is True
    assert timer.is_alerting is True


def test_clock_rollback_clamps_paused_remaining_for_restore() -> None:
    running = transition(initial_state("soft"), "start", now=100_000)
    # System clock rolls back before timer started
    paused = transition(running, "pause", now=50_000)
    assert paused.remaining_ms == 360_000
    assert restore_state(paused.to_dict()) == paused


def test_restore_state_handles_unhashable_fields() -> None:
    bad_preset = {"preset": ["soft"], "status": "idle", "remaining_ms": 0}
    bad_status = {"preset": "soft", "status": {"s": 1}, "remaining_ms": 0}
    assert restore_state(bad_preset) == initial_state()
    assert restore_state(bad_status) == initial_state()


def test_egg_timer_progress_and_serialization() -> None:
    current = [10_000]
    timer = EggTimer("soft", clock=lambda: current[0])
    assert timer.progress == 0.0

    timer.start()
    current[0] += 180_000
    assert timer.progress == pytest.approx(0.5)

    restored = EggTimer.from_dict(timer.to_dict(), clock=lambda: current[0])
    assert restored.formatted_remaining == "03:00"
    assert restored.progress == pytest.approx(0.5)
