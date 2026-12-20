# Testing

`pytest -v` covers preset times, clock injection, precise pause/resume, corrupt or missing storage, an isolated detached lifecycle, and a live loop adopting an externally replaced timer. These tests do not establish that a desktop notification or bell is audible in a particular terminal.

The Ubuntu CI matrix runs Ruff and Pytest on Python 3.10–3.13; Python 3.12 additionally builds the distributions and runs `twine check`. See [PR #2 checks](https://github.com/sumoward/egg-timer-cli/pull/2/checks).

For a manual smoke test, set `EGG_EXACTLY_STATE_FILE` to a fresh path, start a countdown, and exercise pause/resume and terminal bell acknowledgment. Test the desktop notification separately on each target platform. The merged PRs did not record hands-on Windows/macOS notification verification.
