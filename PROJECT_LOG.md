# Project Log

## Environment baseline

- WSL2 on Windows, Ubuntu (resolute)
- Python 3.12.16 (via deadsnakes PPA, in `.venv`)
- Docker 29.9.3, Compose v5.7.0
- PostgreSQL: via Docker (not yet started)
- Network note: WSL2 to GitHub/PPA is slow and intermittent;
  DNS overridden to 1.1.1.1 / 8.8.8.8 in `/etc/resolv.conf`.
  pyenv was attempted and abandoned; deadsnakes PPA used instead.
  `pyenv-runtime` was installed by accident and is unused.

## Reasoning gates

### Gate 1 — Project rules
- What: `.gitignore`, `.env.example`, `README.md`, `CONTRIBUTING.md`, `PROJECT_LOG.md`
- Why: define the rules of the project before any code exists
- How verified: `git status` shows exactly these five files; `.env` is ignored

### Gate 2 — Application skeleton (next)
- What: `app/` package with `main.py`, `core/config.py`, `core/logging.py`, `/health` endpoint
- Why: prove FastAPI + uvicorn + config work together before adding logic
- How verified: `curl /health` returns `{"status":"ok"}`; one passing test

## Decisions

- **Name:** Kwacha Cloud. Reason: the kwacha-pricing angle is the tool's
  strongest differentiator; the name carries it into every conversation.
- **Python 3.12 via deadsnakes, not pyenv.** Reason: GitHub clone was unstable
  in this WSL2 environment; apt is more tolerant of intermittent connections.
- **Working directory `~/projects/kwacha-cloud`, not `/mnt/d/...`.**
  Reason: native WSL filesystem is 10–50× faster and supports reliable
  hot-reload.
- **Database via Docker, not apt-installed PostgreSQL.** Reason:
  reproducibility, isolation, clean teardown, and it demonstrates a
  production-relevant skill.

## Cosmetic issues (fix later, not now)

- Shell prompt shows double parentheses `((.venv) )`. Cosmetic only.
  Likely a duplicate PS1 rule in `~/.bashrc`. Do not touch until project
  is stable.

## Open questions

- (none yet)

## Known warnings (dependency, not our code)

- `StarletteDeprecationWarning: Using httpx with starlette.testclient is
  deprecated; install httpx2 instead` (reported by pytest).
  Action: accepted and logged. `httpx2` is a future package; installing it
  now would break the working `httpx`. Revisit when Starlette publishes a
  stable migration path. Do not pin to silence it.

### Gate 2 — Application skeleton (completed)
- What: `app/` package, `core/config.py`, `core/logging.py`, `main.py`,
  `tests/test_health.py`, `.env`
- Why: prove FastAPI + uvicorn + typed config work together before adding logic
- How verified: test client returns `{"status":"ok","environment":"dev"}`;
  `pytest -q` reports 1 passed; `.env` confirmed ignored via `git check-ignore`
