"""Command-line interface for Egg, exactly."""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections.abc import Callable, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any, TextIO

from egg_exactly import __version__
from egg_exactly.alerts import ring_bell, send_desktop_notification
from egg_exactly.storage import default_state_path, load_state, save_state
from egg_exactly.timer import (
    ICE_BATH_SECONDS,
    PRESETS,
    PresetName,
    TimerState,
    duration_ms,
    format_time,
    initial_state,
    now_ms,
    reconcile,
    remaining_ms,
    transition,
)

_PRESET_CHOICES: tuple[PresetName, ...] = ("soft", "medium", "hard")


def _format_clock(ts_ms: int) -> str:
    return datetime.fromtimestamp(ts_ms / 1000).strftime("%H:%M")


def _state_payload(state: TimerState, current_ms: int) -> dict[str, Any]:
    rem = remaining_ms(state, current_ms)
    preset = PRESETS[state.preset]
    payload: dict[str, Any] = {
        "preset": state.preset,
        "preset_label": preset.label,
        "texture": preset.texture,
        "phase": state.phase,
        "status": state.status,
        "remaining_ms": rem,
        "formatted_remaining": format_time(rem),
        "duration_ms": duration_ms(state),
        "ends_at_ms": state.ends_at_ms,
        "alerting": state.alerting,
        "completed_at_ms": state.completed_at_ms,
    }
    if state.status == "running" and state.ends_at_ms is not None:
        payload["eta"] = _format_clock(state.ends_at_ms)
    if state.status == "done" and state.completed_at_ms is not None:
        overdue_ms = max(0, current_ms - state.completed_at_ms)
        payload["overdue_ms"] = overdue_ms
        if overdue_ms >= 5000:
            payload["ready_since"] = _format_clock(state.completed_at_ms)
    return payload


def _render_status_line(state: TimerState, current_ms: int, *, use_color: bool) -> str:
    rem = remaining_ms(state, current_ms)
    preset = PRESETS[state.preset]
    phase_label = (
        "2-min ice bath" if state.phase == "cool" else f"{preset.label} ({preset.texture})"
    )
    clock_str = format_time(rem)

    bold = "\033[1m" if use_color else ""
    amber = "\033[33m" if use_color else ""
    green = "\033[32m" if use_color else ""
    red = "\033[31m" if use_color else ""
    reset = "\033[0m" if use_color else ""

    if state.status == "idle":
        return f"Egg, exactly — {phase_label} | {bold}{clock_str}{reset} [idle]"
    if state.status == "running":
        total = duration_ms(state)
        done_ratio = 1.0 - (rem / total) if total > 0 else 1.0
        width = 20
        filled = max(0, min(width, int(round(done_ratio * width))))
        bar = "#" * filled + "-" * (width - filled)
        return (
            f"Egg, exactly — {phase_label} | {bold}{amber}{clock_str}{reset} "
            f"[{bar}] running"
        )
    if state.status == "paused":
        return (
            f"Egg, exactly — {phase_label} | {bold}{clock_str}{reset} "
            "[paused — pausing pauses the timer, not the cooking]"
        )

    # done
    ready_note = ""
    if state.completed_at_ms is not None and (current_ms - state.completed_at_ms) >= 5000:
        ready_note = f" (Ready since {_format_clock(state.completed_at_ms)})"

    if state.phase == "cook":
        if state.alerting:
            return (
                f"{bold}{red}ALARM!{reset} {preset.label} eggs are ready{ready_note} — "
                "move to ice water. [Space/Enter: stop alarm | c: start 2-min ice bath]"
            )
        return (
            f"{bold}{green}Cooked!{reset} {preset.label} eggs are ready{ready_note}. "
            "Move to ice water and run `egg-exactly cool` (or press c) for the 2-min ice bath."
        )

    if state.alerting:
        return (
            f"{bold}{red}ALARM!{reset} Ice bath complete{ready_note} — "
            "peel and enjoy. [Space/Enter: stop alarm | r: cook another]"
        )
    return f"{bold}{green}Done!{reset} Ice bath complete{ready_note} — peel and enjoy."


def _print_presets(out: TextIO, *, as_json: bool) -> int:
    if as_json:
        data = {
            "assumptions": (
                "Large, fridge-cold eggs lowered into already-boiling water at a gentle boil, "
                "followed by a user-started 2-minute ice bath."
            ),
            "ice_bath_seconds": ICE_BATH_SECONDS,
            "presets": {
                key: {
                    "label": p.label,
                    "minutes": p.minutes,
                    "seconds": p.seconds,
                    "texture": p.texture,
                }
                for key, p in PRESETS.items()
            },
        }
        out.write(json.dumps(data, indent=2) + "\n")
        return 0

    out.write("Egg, exactly — Cooking Presets\n")
    out.write("Assumptions: large, fridge-cold eggs lowered into already-boiling water.\n\n")
    out.write(f"{'Style':<10}{'Time':<12}{'Seconds':<10}Texture\n")
    out.write(f"{'-' * 9:<10}{'-' * 11:<12}{'-' * 9:<10}{'-' * 20}\n")
    for p in PRESETS.values():
        out.write(f"{p.label:<10}{p.minutes} minutes   {p.seconds:<10}{p.texture}\n")
    out.write(
        f"\nIce bath: {ICE_BATH_SECONDS // 60} minutes ({ICE_BATH_SECONDS} s) — "
        "started manually after cooking finishes.\n"
    )
    return 0


def _read_key_nonblocking(timeout_s: float) -> str | None:
    """Read a single key from stdin without blocking longer than `timeout_s`."""
    if not sys.stdin.isatty():
        time.sleep(timeout_s)
        return None

    if sys.platform == "win32":
        import msvcrt

        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            if msvcrt.kbhit():
                ch = msvcrt.getwch()
                return ch
            time.sleep(0.05)
        return None

    import select

    ready, _, _ = select.select([sys.stdin], [], [], timeout_s)
    if ready:
        return sys.stdin.read(1)
    return None


def _run_interactive(
    state: TimerState,
    state_path: Path,
    *,
    out: TextIO,
    bell: bool,
    notify: bool,
    plain: bool,
    clock: Callable[[], int] = now_ms,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> int:
    """Drive a live terminal countdown until the user acknowledges completion or quits."""
    is_tty = hasattr(out, "isatty") and out.isatty() and not plain
    use_color = is_tty
    stdin_is_tty = hasattr(sys.stdin, "isatty") and sys.stdin.isatty()

    old_termios = None
    if stdin_is_tty and sys.platform != "win32":
        import termios
        import tty

        fd = sys.stdin.fileno()
        old_termios = termios.tcgetattr(fd)
        tty.setcbreak(fd)

    notified_phase: str | None = None
    last_bell_ms = 0
    last_rendered = ""

    if is_tty:
        out.write(
            "Controls: [p] pause/resume  [r] reset  [c] 2-min ice bath  "
            "[space] stop alarm  [q] quit\n"
        )
        out.flush()

    try:
        while True:
            current = clock()
            if state_path.exists():
                disk_state = load_state(state_path, now=current)
                if disk_state != state:
                    if disk_state.phase != state.phase or disk_state.preset != state.preset:
                        notified_phase = None
                    state = disk_state
                    if state.status == "idle":
                        line = _render_status_line(state, current, use_color=use_color)
                        if is_tty:
                            out.write(f"\r\033[2K{line}\n")
                            out.flush()
                        else:
                            out.write(line + "\n")
                            out.flush()
                        return 0
            else:
                state = reconcile(state, current)

            line = _render_status_line(state, current, use_color=use_color)
            if is_tty:
                out.write(f"\r\033[2K{line}")
                out.flush()
            elif line != last_rendered:
                out.write(line + "\n")
                out.flush()
                last_rendered = line

            if state.status == "done" and state.alerting:
                if notify and notified_phase != state.phase:
                    if state.phase == "cook":
                        preset = PRESETS[state.preset]
                        send_desktop_notification(
                            "Egg, exactly — Eggs ready!",
                            f"{preset.label} eggs done. Transfer to ice water for 2 minutes.",
                        )
                    else:
                        send_desktop_notification(
                            "Egg, exactly — Ice bath done!",
                            "Your eggs are cooled and ready to peel.",
                        )
                    notified_phase = state.phase

                if bell and (current - last_bell_ms) >= 2000:
                    ring_bell(out)
                    last_bell_ms = current

                if not stdin_is_tty:
                    # Non-interactive stream: ring once, report done, and exit cleanly.
                    return 0

            if state.status == "done" and not state.alerting and state.phase == "cool":
                if is_tty:
                    out.write("\n")
                    out.flush()
                return 0

            key = _read_key_nonblocking(0.2) if stdin_is_tty else None
            if not stdin_is_tty:
                sleep_fn(0.2)
                continue

            if key is None:
                continue

            lower = key.lower()
            if lower == "q" or key == "\x03":
                if is_tty:
                    out.write("\n")
                    out.flush()
                return 0
            if lower == "p":
                action = "pause" if state.status == "running" else "resume"
                state = transition(state, action, now=clock())
                save_state(state, state_path)
            elif lower == "r":
                state = transition(state, "reset", now=clock())
                state = transition(state, "start", now=clock())
                notified_phase = None
                save_state(state, state_path)
            elif lower == "c" and state.status == "done" and state.phase == "cook":
                state = transition(state, "cool", now=clock())
                notified_phase = None
                save_state(state, state_path)
            elif key in (" ", "\r", "\n") and state.alerting:
                state = transition(state, "acknowledge", now=clock())
                save_state(state, state_path)
                if state.phase == "cool":
                    if is_tty:
                        out.write("\n")
                        out.flush()
                    return 0
    except KeyboardInterrupt:
        if is_tty:
            out.write("\n")
            out.flush()
        return 0
    finally:
        if old_termios is not None:
            import termios

            termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, old_termios)


def build_parser() -> argparse.ArgumentParser:
    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument(
        "--state-file",
        type=Path,
        default=argparse.SUPPRESS,
        help="Path to timer state JSON file (default: XDG state dir or EGG_EXACTLY_STATE_FILE).",
    )
    shared.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        default=argparse.SUPPRESS,
        help="Output JSON.",
    )
    shared.add_argument(
        "--plain",
        action="store_true",
        default=argparse.SUPPRESS,
        help="Disable ANSI colors and redraws.",
    )
    shared.add_argument(
        "--no-bell",
        action="store_true",
        default=argparse.SUPPRESS,
        help="Disable terminal bell alert.",
    )
    shared.add_argument(
        "--no-notify",
        action="store_true",
        default=argparse.SUPPRESS,
        help="Disable desktop notifications.",
    )

    parser = argparse.ArgumentParser(
        prog="egg-exactly",
        parents=[shared],
        description=(
            "Egg, exactly — terminal egg timer & Python library "
            "(Soft 6m, Medium 8m, Hard 11m + 2m ice bath)."
        ),
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")

    sub = parser.add_subparsers(dest="command")

    sub.add_parser("presets", parents=[shared], help="List soft, medium, hard, and ice-bath times.")

    p_start = sub.add_parser(
        "start", parents=[shared], help="Start a cooking timer (soft, medium, or hard)."
    )
    p_start.add_argument("preset", choices=_PRESET_CHOICES)
    p_start.add_argument(
        "-d",
        "--detach",
        action="store_true",
        help="Persist deadline and exit immediately instead of showing live countdown.",
    )

    sub.add_parser("status", parents=[shared], help="Show the current persisted timer status.")
    sub.add_parser("pause", parents=[shared], help="Pause the running timer.")
    sub.add_parser("resume", parents=[shared], help="Resume a paused timer.")

    p_cool = sub.add_parser(
        "cool", parents=[shared], help="Start the 2-minute ice bath after cooking finishes."
    )
    p_cool.add_argument("-d", "--detach", action="store_true", help="Persist and exit immediately.")

    sub.add_parser("stop", parents=[shared], help="Stop/acknowledge a ringing completion alarm.")
    sub.add_parser("reset", parents=[shared], help="Reset the timer back to idle.")

    return parser


_VALUE_FLAGS = frozenset({"--state-file"})
_BOOL_FLAGS = frozenset({"--json", "--plain", "--no-bell", "--no-notify"})


def _normalize_shorthand(argv: Sequence[str]) -> list[str]:
    """Allow `egg-exactly [options] soft` as shorthand for `egg-exactly [options] start soft`."""
    args = list(argv)
    idx = 0
    while idx < len(args):
        token = args[idx]
        if token in _BOOL_FLAGS:
            idx += 1
            continue
        if token in _VALUE_FLAGS:
            idx += 2
            continue
        if any(token.startswith(f"{flag}=") for flag in _VALUE_FLAGS):
            idx += 1
            continue
        if token in _PRESET_CHOICES:
            args.insert(idx, "start")
        break
    return args


def _emit_state(
    state: TimerState,
    current_ms: int,
    out: TextIO,
    *,
    as_json: bool,
    plain: bool,
) -> int:
    if as_json:
        out.write(json.dumps(_state_payload(state, current_ms), indent=2) + "\n")
    else:
        use_color = hasattr(out, "isatty") and out.isatty() and not plain
        out.write(_render_status_line(state, current_ms, use_color=use_color) + "\n")
    return 0


def main(
    argv: Sequence[str] | None = None,
    *,
    out: TextIO | None = None,
    clock: Callable[[], int] = now_ms,
) -> int:
    output = sys.stdout if out is None else out
    raw_argv = sys.argv[1:] if argv is None else list(argv)
    parser = build_parser()
    ns = parser.parse_args(_normalize_shorthand(raw_argv))

    raw_state_file = getattr(ns, "state_file", None)
    state_path = raw_state_file if raw_state_file is not None else default_state_path()
    as_json = bool(getattr(ns, "as_json", False))
    plain = bool(getattr(ns, "plain", False))
    bell = not bool(getattr(ns, "no_bell", False))
    notify = not bool(getattr(ns, "no_notify", False))

    if ns.command is None:
        return _print_presets(output, as_json=as_json)

    if ns.command == "presets":
        return _print_presets(output, as_json=as_json)

    current = clock()
    state = load_state(state_path, now=current)

    if ns.command == "status":
        return _emit_state(state, current, output, as_json=as_json, plain=plain)

    if ns.command == "start":
        preset: PresetName = ns.preset
        if state.status in ("running", "paused"):
            state = transition(state, "reset", now=current)
        state = transition(initial_state(preset), "start", now=current)
        save_state(state, state_path)
        if ns.detach or as_json:
            return _emit_state(state, current, output, as_json=as_json, plain=plain)
        return _run_interactive(
            state,
            state_path,
            out=output,
            bell=bell,
            notify=notify,
            plain=plain,
            clock=clock,
        )

    if ns.command == "pause":
        state = transition(state, "pause", now=current)
        save_state(state, state_path)
        return _emit_state(state, current, output, as_json=as_json, plain=plain)

    if ns.command == "resume":
        state = transition(state, "resume", now=current)
        save_state(state, state_path)
        return _emit_state(state, current, output, as_json=as_json, plain=plain)

    if ns.command == "cool":
        if state.status != "done" or state.phase != "cook":
            if as_json:
                output.write(
                    json.dumps(
                        {
                            "error": "Ice bath can only start after a cooking timer finishes.",
                            "state": _state_payload(state, current),
                        },
                        indent=2,
                    )
                    + "\n"
                )
            else:
                output.write("Ice bath can only start after a cooking timer finishes.\n")
            return 1
        state = transition(state, "cool", now=current)
        save_state(state, state_path)
        if ns.detach or as_json:
            return _emit_state(state, current, output, as_json=as_json, plain=plain)
        return _run_interactive(
            state,
            state_path,
            out=output,
            bell=bell,
            notify=notify,
            plain=plain,
            clock=clock,
        )

    if ns.command == "stop":
        state = transition(state, "acknowledge", now=current)
        save_state(state, state_path)
        return _emit_state(state, current, output, as_json=as_json, plain=plain)

    if ns.command == "reset":
        state = transition(state, "reset", now=current)
        save_state(state, state_path)
        return _emit_state(state, current, output, as_json=as_json, plain=plain)

    parser.print_help(output)
    return 0
