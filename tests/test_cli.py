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
