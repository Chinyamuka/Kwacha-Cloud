"""HTTP client for external price and FX APIs.

One place for timeout, retry, and User-Agent policy. Every collector
calls `get_json`; no collector calls `httpx` directly. That way the
policy is consistent and the failure-mode tests only need to prove it
once.

Retries are bounded and only apply to transient failures (timeouts,
connection errors, 5xx). A 4xx is not retried: the request is wrong,
and retrying it wastes time without changing the outcome.

Callers receive either the parsed JSON or an `UpstreamError`. They
never have to inspect an `httpx` exception, which means the collector
logic does not depend on the HTTP library.
"""

from __future__ import annotations

import logging
import time
from typing import Any

import httpx

logger = logging.getLogger(__name__)

# Identify the tool to the provider. Some providers throttle or block
# clients that do not send a User-Agent, and a contact string lets them
# reach the maintainer if the collector misbehaves.
USER_AGENT = "KwachaCloud/0.1 (+https://github.com/Chinyamuka/Kwacha-Cloud)"

# Connect and read timeouts, in seconds. Separate values because a slow
# connect usually means a network problem, while a slow read usually
# means the provider is doing work.
DEFAULT_TIMEOUT = httpx.Timeout(connect=5.0, read=20.0, write=10.0, pool=5.0)

# Total attempts, including the first. Three is enough for a scheduled
# job: transient blips rarely last longer than two attempts.
DEFAULT_MAX_ATTEMPTS = 3

# Backoff between attempts, in seconds. Short, because the job runs on a
# schedule and a long backoff just delays the next scheduled run.
DEFAULT_BACKOFF_SECONDS = 1.0


class UpstreamError(Exception):
    """Raised when an external API cannot be reached or returns an error.

    Callers should treat this as "no new data this run" and leave
    existing data untouched.
    """


def get_json(
    url: str,
    *,
    params: dict[str, Any] | None = None,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
    backoff_seconds: float = DEFAULT_BACKOFF_SECONDS,
    client: httpx.Client | None = None,
) -> Any:
    """GET `url` and return parsed JSON, retrying transient failures.

    Raises UpstreamError if all attempts fail or a 4xx is returned.
    A 4xx is not retried: the request is wrong, and retrying it will
    not change the answer.
    """
    owns_client = client is None
    if client is None:
        client = httpx.Client(timeout=DEFAULT_TIMEOUT)

    last_error: Exception | None = None
    try:
        for attempt in range(1, max_attempts + 1):
            try:
                response = client.get(
                    url,
                    params=params,
                    headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
                )
            except httpx.TimeoutException as exc:
                last_error = exc
                logger.warning(
                    "http timeout: host=%s path=%s attempt=%s",
                    _host_of(url), _path_of(url), attempt,
                )
            except httpx.RequestError as exc:
                last_error = exc
                logger.warning(
                    "http request error: host=%s path=%s attempt=%s error=%s",
                    _host_of(url), _path_of(url), attempt, type(exc).__name__,
                )
            else:
                if 400 <= response.status_code < 500:
                    raise UpstreamError(
                        f"client error {response.status_code} from {_host_of(url)}"
                    ) from None
                if 500 <= response.status_code < 600:
                    last_error = UpstreamError(
                        f"server error {response.status_code}"
                    )
                    logger.warning(
                        "http server error: host=%s path=%s attempt=%s status=%s",
                        _host_of(url), _path_of(url), attempt, response.status_code,
                    )
                else:
                    try:
                        return response.json()
                    except ValueError as exc:
                        raise UpstreamError(
                            f"non-JSON response from {_host_of(url)}"
                        ) from exc

            if attempt < max_attempts:
                time.sleep(backoff_seconds * attempt)

        raise UpstreamError(
            f"all {max_attempts} attempts failed for {_host_of(url)}"
        ) from last_error
    finally:
        if owns_client:
            client.close()


def _host_of(url: str) -> str:
    try:
        return httpx.URL(url).host
    except Exception:
        return "<invalid-url>"


def _path_of(url: str) -> str:
    try:
        return httpx.URL(url).path
    except Exception:
        return "<invalid-url>"
