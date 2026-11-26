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

## Incident: postgres container `exec format error` (resolved)

- Symptom: `docker compose up -d` started the container, but it entered a
  restart loop with `exec /usr/local/bin/docker-entrypoint.sh: exec format error`.
- Diagnosis: Docker pulled an image variant incompatible with the host CPU.
  The `exec format error` occurs when the binary inside the image cannot be
  executed by the host's architecture.
- Resolution: added `platform: linux/amd64` to the `db` service in
  `compose.yaml`, then `docker pull --platform linux/amd64 postgres:16-alpine`
  and `docker compose up -d`.
- Decision: pin the platform explicitly so the image variant is deterministic
  and the error cannot recur on this machine.
- Verification: `docker compose ps` shows `(healthy)`; `psql SELECT
  current_database(), current_user;` returns `kwacha_cloud_db | kwacha_dev`.

## Port 5432 incident (resolved via port 5433)

- Symptom: Docker could not bind host port 5432.
- Diagnosis: host PostgreSQL 18 (service `postgresql-x64-18`) was listening;
  stopped and set to Manual. After that, Docker still failed, and 5432 was
  not in any Windows excluded range. The `winnat` fix could not be applied
  (no admin rights) and would not have helped.
- Resolution: changed host mapping to 5433 via `${POSTGRES_PORT}` in `.env`.
  Container still listens on 5432 internally.
- Decision: host port is arbitrary; 5433 avoids the conflict without admin
  rights or reboot. Documented in `.env` and `README` (to be updated).
