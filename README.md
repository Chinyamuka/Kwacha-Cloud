# Kwacha Cloud

A cloud cost estimation and migration advisory tool for Zambian SMEs,
schools, and clinics. It translates a business profile into a costed,
explained cloud recommendation in kwacha, accounting for latency,
load-shedding, and Data Protection Act obligations.

## Status

Early development. Environment set up; application skeleton in progress.

## Requirements

- Python 3.12
- PostgreSQL 15+ (via Docker)
- Git

## Setup

    python3.12 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt
    cp .env.example .env
    # Edit .env with real values, then:
    # (database setup instructions will be added once Docker Compose exists)

## Development

    uvicorn app.main:app --reload

## Tests

    pytest

## Documentation

- `CONTRIBUTING.md` — contribution rules and definition of done
- `docs/adr/` — architecture decision records
- `PROJECT_LOG.md` — running log of decisions and reasoning
# Kwacha-Cloud
