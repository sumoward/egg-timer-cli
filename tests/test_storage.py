from __future__ import annotations

from pathlib import Path

import pytest

from egg_exactly.storage import STATE_ENV_VAR, default_state_path, load_state, save_state
from egg_exactly.timer import initial_state, transition


def test_save_and_load_roundtrip_and_overdue_reconcile(tmp_path: Path) -> None:
    state_file = tmp_path / "state.json"
    running = transition(initial_state("medium"), "start", now=10_000)
    save_state(running, state_file)

    loaded_mid = load_state(state_file, now=20_000)
    assert loaded_mid == running

    loaded_overdue = load_state(state_file, now=10_000 + 480_000 + 5_000)
    assert loaded_overdue.status == "done"
    assert loaded_overdue.alerting is True
    assert loaded_overdue.completed_at_ms == 490_000


def test_corrupt_or_missing_state_returns_idle_soft(tmp_path: Path) -> None:
    missing = tmp_path / "does-not-exist.json"
    assert load_state(missing) == initial_state("soft")

    corrupt = tmp_path / "corrupt.json"
    corrupt.write_text("{not valid json", encoding="utf-8")
    assert load_state(corrupt) == initial_state("soft")

    bad_utf8 = tmp_path / "bad-utf8.json"
    bad_utf8.write_bytes(b"\xff\xfe\x00\x80")
    assert load_state(bad_utf8) == initial_state("soft")

    unhashable = tmp_path / "unhashable.json"
    unhashable.write_text('{"preset": [], "status": {}, "remaining_ms": 0}', encoding="utf-8")
    assert load_state(unhashable) == initial_state("soft")


def test_env_var_overrides_default_state_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    custom = tmp_path / "custom-egg.json"
    monkeypatch.setenv(STATE_ENV_VAR, str(custom))
    assert default_state_path() == custom
