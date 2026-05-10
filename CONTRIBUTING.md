# Contributing

Thanks for taking the time to contribute.

## Development setup

```bash
git clone https://github.com/holger1411/unofficialMCP4Vaillant.git
cd unofficialMCP4Vaillant
python3.12 -m venv .venv          # any of 3.10–3.13 works (myPyllant does not yet support 3.14)
source .venv/bin/activate
pip install -e '.[dev]' || pip install -r requirements-dev.txt
```

## Running tests

```bash
pytest                            # unit tests only
pytest -m integration             # live API tests; requires a real .env
ruff check .
mypy
```

## Capturing new fixtures

Live data shape can drift as Vaillant updates the API. To refresh fixtures:

```bash
cp .env.example .env              # fill in your credentials
python scripts/probe.py > tests/fixtures/system_$(date +%Y%m%d).json
```

Strip personal identifiers (serial numbers, address, system_id, device_uuid) before committing.

## Code style

`ruff` for lint/format, `mypy --strict`. All new code must include type hints
and tests. Comments and docstrings in English.
