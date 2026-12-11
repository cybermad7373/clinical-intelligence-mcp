"""Typed upstream failures for the shared HTTP client.

Every failure maps to one of the error classes in the CIP error contract.
Messages never include query strings, because source API keys may be sent as
query parameters.
"""

from __future__ import annotations

from typing import Literal
from urllib.parse import urlsplit

ErrorKind = Literal[
    "SourceUnavailable",
    "RateLimited",
    "NotFound",
    "Unauthorized",
    "TermsViolation",
    "InvalidInput",
]


def redact_url(url: str) -> str:
    """Return scheme, host and path only, dropping userinfo, query and fragment."""
    try:
        parts = urlsplit(url)
        hostname = parts.hostname
    except ValueError:
        return "<redacted-url>"
    if not parts.scheme or not hostname:
        return "<redacted-url>"

    # Rebuild the authority from the parsed hostname rather than echoing
    # ``netloc``: malformed URLs can retain credential-like ``user:pass`` text
    # there even when there is no ``@`` delimiter.
    try:
        port = parts.port
    except ValueError:
        port = None

    hostinfo = f"[{hostname}]" if ":" in hostname else hostname
    if port is not None:
        hostinfo = f"{hostinfo}:{port}"
    return f"{parts.scheme}://{hostinfo}{parts.path}"


class HttpError(Exception):
    """A source failure mapped to the documented CIP error contract."""

    def __init__(
        self,
        kind: ErrorKind,
        message: str,
        *,
        status_code: int | None = None,
        retry_after: float | None = None,
    ) -> None:
        super().__init__(message)
        self.kind = kind
        self.status_code = status_code
        self.retry_after = retry_after

    def __str__(self) -> str:
        return f"{self.kind}: {super().__str__()}"


class HttpConfigurationError(HttpError):
    """Invalid HTTP client or registry configuration."""

    def __init__(self, message: str) -> None:
        super().__init__("InvalidInput", message)


__all__ = [
    "ErrorKind",
    "HttpConfigurationError",
    "HttpError",
    "redact_url",
]
