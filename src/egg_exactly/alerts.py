"""Terminal bell and best-effort cross-platform desktop notifications."""

from __future__ import annotations

import shutil
import subprocess
import sys
from typing import TextIO


def ring_bell(stream: TextIO | None = None) -> None:
    """Emit a terminal bell character to `stream` (defaults to stdout)."""
    out = sys.stdout if stream is None else stream
    try:
        out.write("\a")
        out.flush()
    except OSError:
        pass


def send_desktop_notification(title: str, message: str) -> bool:
    """Send a best-effort native OS desktop notification. Never raises on failure."""
    try:
        if sys.platform == "darwin" and shutil.which("osascript"):
            esc_title = title.replace("\\", "\\\\").replace('"', '\\"')
            esc_msg = message.replace("\\", "\\\\").replace('"', '\\"')
            script = f'display notification "{esc_msg}" with title "{esc_title}"'
            res = subprocess.run(
                ["osascript", "-e", script],
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=3,
            )
            return res.returncode == 0

        if sys.platform.startswith("linux") and shutil.which("notify-send"):
            res = subprocess.run(
                ["notify-send", "-u", "critical", "--", title, message],
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=3,
            )
            return res.returncode == 0

        if sys.platform == "win32":
            pwsh = shutil.which("pwsh") or shutil.which("powershell")
            if pwsh:
                esc_title = title.replace("'", "''")
                esc_msg = message.replace("'", "''")
                ps = (
                    "Add-Type -AssemblyName System.Windows.Forms; "
                    "$n = New-Object System.Windows.Forms.NotifyIcon; "
                    "$n.Icon = [System.Drawing.SystemIcons]::Information; "
                    "$n.Visible = $true; "
                    f"$n.ShowBalloonTip(5000, '{esc_title}', '{esc_msg}', "
                    "[System.Windows.Forms.ToolTipIcon]::Info)"
                )
                res = subprocess.run(
                    [pwsh, "-NoProfile", "-Command", ps],
                    check=False,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=5,
                )
                return res.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False

    return False
