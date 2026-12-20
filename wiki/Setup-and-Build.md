# Setup and Build

Use Python 3.10 or later. Install the released distribution with `pip install egg-exactly`, or work in a virtual environment in the cloned repository:

```sh
python -m pip install -e ".[dev]"
ruff check src tests
pytest -v
python -m build
twine check dist/*
```

Hatchling builds the wheel and source distribution. `release.yml` attaches both to tagged GitHub releases; `publish.yml` uses the `pypi` environment for PyPI Trusted Publishing. Building locally does not publish anything.
