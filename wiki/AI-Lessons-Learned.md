# AI Lessons Learned — Egg, exactly — Python Library and CLI

## Green package checks did not cover every saved-state transition

[PR #2](https://github.com/sumoward/egg-timer-cli/pull/2) added state sync and corrupt-file recovery; its Ubuntu Python 3.10–3.13 checks passed. Devin Review still flagged three edge cases: an unacknowledged completion could revert to running after a clock rollback, replacing a timer with the same preset and phase could suppress the next desktop notification, and an out-of-range saved deadline could crash ETA formatting in `status --json`. These findings were left for triage; the successful check was not proof that they were fixed.

## Platform notification behavior was not part of the matrix

Atomic writes keep a reader from seeing half a JSON file but do not make two snapshots represent the same timer. The review showed why timer identity matters alongside phase and preset. Native alerts are also best-effort: the Linux path needs `notify-send` and a notification service, and the macOS and Windows paths are separate. The PRs do not establish native alert coverage on those systems.
