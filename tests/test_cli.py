from __future__ import annotations

import io
import json
from pathlib import Path

from egg_exactly.cli import main


def test_presets_text_and_json() -> None:
    buf = io.StringIO()
    assert main(["presets"], out=buf) == 0
    text = buf.getvalue()
    assert "Soft" in text and "360" in text
    assert "Medium" in text and "480" in text
    assert "Hard" in text and "660" in text
    assert "120" in text

    jbuf = io.StringIO()
    assert main(["presets", "--json"], out=jbuf) == 0
    payload = json.loads(jbuf.getvalue())
    assert payload["ice_bath_seconds"] == 120
    assert payload["presets"]["soft"]["seconds"] == 360
    assert payload["presets"]["medium"]["seconds"] == 480
    assert payload["presets"]["hard"]["seconds"] == 660


def test_detached_full_lifecycle_via_cli(tmp_path: Path) -> None:
    state_file = tmp_path / "state.json"
    current = [1_700_000_000_000]
    clock = lambda: current[0]  # noqa: E731

    # Shorthand start detached
    buf = io.StringIO()
    rc = main(
        ["--state-file", str(state_file), "start", "soft", "--detach", "--json"],
        out=buf,
        clock=clock,
    )
    assert rc == 0
    data = json.loads(buf.getvalue())
    assert data["preset"] == "soft"
    assert data["status"] == "running"
    assert data["formatted_remaining"] == "06:00"

    # Pause after 90s
    current[0] += 90_000
    buf = io.StringIO()
    assert main(["--state-file", str(state_file), "pause", "--json"], out=buf, clock=clock) == 0
    data = json.loads(buf.getvalue())
    assert data["status"] == "paused"
    assert data["formatted_remaining"] == "04:30"

    # Resume after 60s paused (remaining should still be 04:30)
    current[0] += 60_000
    buf = io.StringIO()
    assert main(["--state-file", str(state_file), "resume", "--json"], out=buf, clock=clock) == 0
    data = json.loads(buf.getvalue())
    assert data["status"] == "running"
    assert data["formatted_remaining"] == "04:30"

    # Cool before done should fail with exit code 1
    buf = io.StringIO()
    assert main(["--state-file", str(state_file), "cool", "--json"], out=buf, clock=clock) == 1

    # Advance past deadline by 10 seconds -> overdue Ready since
    current[0] += 280_000
    buf = io.StringIO()
    assert main(["--state-file", str(state_file), "status", "--json"], out=buf, clock=clock) == 0
    data = json.loads(buf.getvalue())
    assert data["status"] == "done"
    assert data["alerting"] is True
    assert "ready_since" in data

    # Stop alarm
    buf = io.StringIO()
    assert main(["--state-file", str(state_file), "stop", "--json"], out=buf, clock=clock) == 0
    assert json.loads(buf.getvalue())["alerting"] is False

    # Start 2-minute ice bath detached
    buf = io.StringIO()
    assert (
        main(["--state-file", str(state_file), "cool", "--detach", "--json"], out=buf, clock=clock)
        == 0
    )
    data = json.loads(buf.getvalue())
    assert data["phase"] == "cool"
    assert data["status"] == "running"
    assert data["formatted_remaining"] == "02:00"

    # Reset back to idle
    buf = io.StringIO()
    assert main(["--state-file", str(state_file), "reset", "--json"], out=buf, clock=clock) == 0
    data = json.loads(buf.getvalue())
    assert data["status"] == "idle"
    assert data["phase"] == "cook"


def test_shorthand_preset_with_detach(tmp_path: Path) -> None:
    state_file = tmp_path / "state.json"
    buf = io.StringIO()
    rc = main(["hard", "--detach", "--json", "--state-file", str(state_file)], out=buf)
    assert rc == 0
    data = json.loads(buf.getvalue())
    assert data["preset"] == "hard"
    assert data["formatted_remaining"] == "11:00"
    assert "eta" in data


def test_leading_options_with_preset_shorthand(tmp_path: Path) -> None:
    state_file = tmp_path / "state.json"
    buf = io.StringIO()
    rc = main(["--plain", "--state-file", str(state_file), "soft", "--detach", "--json"], out=buf)
    assert rc == 0
    data = json.loads(buf.getvalue())
    assert data["preset"] == "soft"
    assert data["status"] == "running"


def test_status_is_read_only(tmp_path: Path) -> None:
    state_file = tmp_path / "state.json"
    current = [1_700_000_000_000]
    clock = lambda: current[0]  # noqa: E731

    buf = io.StringIO()
    assert main(["--state-file", str(state_file), "soft", "--detach"], out=buf, clock=clock) == 0
    before_bytes = state_file.read_bytes()

    current[0] += 5_000
    buf = io.StringIO()
    assert main(["--state-file", str(state_file), "status", "--json"], out=buf, clock=clock) == 0
    assert state_file.read_bytes() == before_bytes


def test_interactive_respects_external_replacement_timer(tmp_path: Path) -> None:
    from egg_exactly.cli import _run_interactive
    from egg_exactly.storage import load_state, save_state
    from egg_exactly.timer import initial_state, transition

    state_file = tmp_path / "state.json"
    current = [1_700_000_000_000]
    clock = lambda: current[0]  # noqa: E731

    soft_running = transition(initial_state("soft"), "start", now=current[0])
    save_state(soft_running, state_file)

    # Another invocation replaces it with a hard timer before the soft timer expires
    hard_running = transition(initial_state("hard"), "start", now=current[0] + 10_000)
    save_state(hard_running, state_file)

    # Advance past the original soft deadline (360s), while hard (660s) is still running,
    # then advance past hard deadline so _run_interactive exits cleanly (non-tty).
    ticks = [0]

    def fake_sleep(_s: float) -> None:
        ticks[0] += 1
        if ticks[0] == 1:
            current[0] += 400_000
        else:
            current[0] += 400_000

    buf = io.StringIO()
    rc = _run_interactive(
        soft_running,
        state_file,
        out=buf,
        bell=False,
        notify=False,
        plain=True,
        clock=clock,
        sleep_fn=fake_sleep,
    )
    assert rc == 0
    # The replacement hard timer must NOT have been overwritten by the stale soft timer
    final = load_state(state_file, now=current[0])
    assert final.preset == "hard"
