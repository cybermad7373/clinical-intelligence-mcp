"""Source HTTP policy, User-Agent and retry helpers (MCP-1.2).

Values come from ``registry/sources.yaml`` when an optional ``http:`` block is
present; otherwise the documented defaults below apply. Nothing here reads
secrets: the NCBI API key stays in the future adapter (MCP-2.1 / MCP-2.3).
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as _distribution_version
from urllib.parse import urlsplit

import httpx

from shared.http_client import RetryPolicy, TimeoutPolicy
from shared.http_client.breaker import BreakerPolicy
from shared.http_client.errors import HttpConfigurationError

PACKAGE_NAME = "clinical-intelligence-mcp"
FALLBACK_VERSION = "0.1.0"

DEFAULT_CONNECT_SECONDS = 5.0
DEFAULT_READ_SECONDS = 30.0
DEFAULT_WRITE_SECONDS = 10.0
DEFAULT_POOL_SECONDS = 5.0

DEFAULT_MAX_ATTEMPTS = 3
DEFAULT_BACKOFF_SECONDS = 0.5
MAX_RETRY_DELAY_SECONDS = 30.0

#: No source may be called without a shared mailbox in the User-Agent (M10, Q7).
CONTACT_PLACEHOLDER = "<CIP_CONTACT_EMAIL>"

_EMAIL_LOCAL_RE = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+$")
_EMAIL_LABEL_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?$")


def _invalid_email() -> HttpConfigurationError:
    return HttpConfigurationError("CIP_CONTACT_EMAIL must be a valid email address")


def package_version() -> str:
    """Return the installed project version, falling back to the POC version."""
    try:
        return _distribution_version(PACKAGE_NAME)
    except PackageNotFoundError:
        return FALLBACK_VERSION


def _validate_contact_email(contact_email: str) -> str:
    value = contact_email.strip()
    if not value or value == CONTACT_PLACEHOLDER:
        raise HttpConfigurationError(
            "CIP_CONTACT_EMAIL is required for the shared User-Agent; "
            "set a shared mailbox before making source calls"
        )
    if any(
        character.isspace() or ord(character) < 32 or ord(character) == 127
        for character in value
    ):
        raise HttpConfigurationError(
            "CIP_CONTACT_EMAIL must not contain whitespace or control characters"
        )
    if len(value) > 254 or value.count("@") != 1:
        raise _invalid_email()

    local, domain = value.split("@")
    if (
        not local
        or len(local) > 64
        or local.startswith(".")
        or local.endswith(".")
        or ".." in local
        or _EMAIL_LOCAL_RE.fullmatch(local) is None
    ):
        raise _invalid_email()

    labels = domain.split(".")
    if len(labels) < 2 or any(
        _EMAIL_LABEL_RE.fullmatch(label) is None for label in labels
    ):
        raise _invalid_email()
    return value


def validate_base_url(source_id: str, base_url: str) -> str:
    """Validate a registry ``base_url`` and return it unchanged."""
    value = base_url
    if not value:
        raise HttpConfigurationError(
            f"source {source_id!r} base_url must be a non-empty string"
        )
    if any(
        character.isspace() or ord(character) < 32 or ord(character) == 127
        for character in value
    ):
        raise HttpConfigurationError(
            f"source {source_id!r} base_url must not contain whitespace "
            "or control characters"
        )
    try:
        parts = urlsplit(value)
        hostname = parts.hostname
        port = parts.port
    except ValueError:
        raise HttpConfigurationError(
            f"source {source_id!r} base_url is not a valid URL"
        ) from None

    if parts.scheme != "https":
        raise HttpConfigurationError(
            f"source {source_id!r} base_url must use https"
        )
    if not hostname:
        raise HttpConfigurationError(
            f"source {source_id!r} base_url must include a host"
        )
    if parts.username is not None or parts.password is not None:
        raise HttpConfigurationError(
            f"source {source_id!r} base_url must not contain credentials"
        )
    if port is not None and not 1 <= port <= 65535:
        raise HttpConfigurationError(
            f"source {source_id!r} base_url port must be between 1 and 65535"
        )
    return value


def build_user_agent(contact_email: str, version: str | None = None) -> str:
    """Return ``CIP/<version> (mailto:<contact>)`` with injection checks."""
    email = _validate_contact_email(contact_email)
    resolved_version = (version or package_version()).strip()
    if not resolved_version or any(character in resolved_version for character in "\r\n"):
        raise HttpConfigurationError("client version must be a non-empty single line")
    return f"CIP/{resolved_version} (mailto:{email})"


def to_httpx_timeout(policy: TimeoutPolicy) -> httpx.Timeout:
    """Translate the registry timeout policy into an ``httpx.Timeout``."""
    return httpx.Timeout(
        connect=policy.connect_seconds,
        read=policy.read_seconds,
        write=policy.write_seconds,
        pool=policy.pool_seconds,
    )


def host_from_url(url: str) -> str:
    """Return the lower-case hostname of a URL, or an empty string."""
    return (urlsplit(url).hostname or "").lower()


def parse_retry_after(value: str | None, *, now: datetime | None = None) -> float | None:
    """Parse ``Retry-After`` seconds or an HTTP-date into a non-negative delay."""
    if value is None:
        return None

    text = value.strip()
    if not text:
        return None

    try:
        seconds = float(text)
    except ValueError:
        seconds = None

    if seconds is not None:
        if not math.isfinite(seconds):
            return None
        return max(0.0, seconds)

    try:
        retry_at = parsedate_to_datetime(text)
    except (TypeError, ValueError):
        return None
    if retry_at is None:
        return None

    reference = now or datetime.now(UTC)
    if retry_at.tzinfo is None:
        retry_at = retry_at.replace(tzinfo=UTC)
    return max(0.0, (retry_at - reference).total_seconds())


def default_timeout_policy() -> TimeoutPolicy:
    return TimeoutPolicy(
        connect_seconds=DEFAULT_CONNECT_SECONDS,
        read_seconds=DEFAULT_READ_SECONDS,
        write_seconds=DEFAULT_WRITE_SECONDS,
        pool_seconds=DEFAULT_POOL_SECONDS,
    )


def default_retry_policy() -> RetryPolicy:
    return RetryPolicy(
        max_attempts=DEFAULT_MAX_ATTEMPTS,
        backoff_seconds=DEFAULT_BACKOFF_SECONDS,
        jitter=True,
        honour_retry_after=True,
        retry_post=False,
    )


@dataclass(frozen=True, slots=True)
class SourceHttpPolicy:
    """Registry-derived HTTP behaviour for one source."""

    source_id: str
    base_url: str
    timeout: TimeoutPolicy = field(default_factory=default_timeout_policy)
    retry: RetryPolicy = field(default_factory=default_retry_policy)
    breaker: BreakerPolicy = field(default_factory=BreakerPolicy)
    status: str = "pending"

    def __post_init__(self) -> None:
        if not self.source_id.strip():
            raise HttpConfigurationError("source_id must be a non-empty string")
        validate_base_url(self.source_id, self.base_url)
        if self.retry.max_attempts < 1:
            raise HttpConfigurationError("retry.max_attempts must be at least 1")
        if self.retry.backoff_seconds < 0:
            raise HttpConfigurationError("retry.backoff_seconds must not be negative")
        if min(
            self.timeout.connect_seconds,
            self.timeout.read_seconds,
            self.timeout.write_seconds,
            self.timeout.pool_seconds,
        ) <= 0:
            raise HttpConfigurationError("timeout values must be greater than 0")


__all__ = [
    "CONTACT_PLACEHOLDER",
    "DEFAULT_BACKOFF_SECONDS",
    "DEFAULT_CONNECT_SECONDS",
    "DEFAULT_MAX_ATTEMPTS",
    "DEFAULT_POOL_SECONDS",
    "DEFAULT_READ_SECONDS",
    "DEFAULT_WRITE_SECONDS",
    "FALLBACK_VERSION",
    "MAX_RETRY_DELAY_SECONDS",
    "PACKAGE_NAME",
    "SourceHttpPolicy",
    "build_user_agent",
    "default_retry_policy",
    "default_timeout_policy",
    "host_from_url",
    "package_version",
    "parse_retry_after",
    "to_httpx_timeout",
    "validate_base_url",
]
