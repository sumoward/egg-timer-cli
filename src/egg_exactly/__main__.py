"""Allow running the CLI via `python -m egg_exactly`."""

from __future__ import annotations

import sys

from egg_exactly.cli import main

if __name__ == "__main__":
    sys.exit(main())
