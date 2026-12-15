"""Lazy adapter bootstrap for the S02 Literature tools.

The server imports this module without touching environment variables or the
registry. Adapters are built only when a source tool is called, which keeps
``health`` and the STDIO handshake available while both NCBI sources remain
``pending`` in the registry (M3).
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from servers.s02_literature.adapters import (
    PMC_IDCONV_SOURCE_ID,
    SOURCE_ID,
    PmcIdConverterAdapter,
    PubmedAdapter,
)
from shared.http_client import RegistryHttpClientFactory
from shared.rate_limit import (
    InProcessRateLimiter,
    RateLimiter,
    RegistryRateLimitPolicy,
    load_rate_limit_policies,
)

NCBI_API_KEY_ENV = "CIP_NCBI_API_KEY"


@dataclass(frozen=True, slots=True)
class S02Dependencies:
    """Adapters and their shared NCBI rate-limit dependencies."""

    pubmed: PubmedAdapter
    idconv: PmcIdConverterAdapter
    rate_limiter: RateLimiter
    rate_policy: RegistryRateLimitPolicy


def build_adapters(
    *,
    registry_path: Path | str | None = None,
    env: Mapping[str, str] | None = None,
) -> S02Dependencies:
    """Build both adapters from registry policy and an explicit environment.

    ``env`` is injectable so tests use fake values and never read ``.env``. One
    limiter and one policy instance are shared so ``eutils`` and ``pmc_idconv``
    consume the same ``ncbi`` anonymous bucket.
    """
    environment = os.environ if env is None else env
    factory = RegistryHttpClientFactory.from_env(
        registry_path,
        env=environment,
    )
    rate_policy = load_rate_limit_policies(registry_path)
    rate_limiter = InProcessRateLimiter(rate_policy)
    contact_email = environment.get("CIP_CONTACT_EMAIL", "").strip()

    pubmed = PubmedAdapter(
        http=factory.for_source(SOURCE_ID),
        rate_limiter=rate_limiter,
        rate_keys=rate_policy,
        contact_email=contact_email,
        api_key=environment.get(NCBI_API_KEY_ENV),
    )
    idconv = PmcIdConverterAdapter(
        http=factory.for_source(PMC_IDCONV_SOURCE_ID),
        rate_limiter=rate_limiter,
        rate_keys=rate_policy,
        contact_email=contact_email,
    )
    return S02Dependencies(
        pubmed=pubmed,
        idconv=idconv,
        rate_limiter=rate_limiter,
        rate_policy=rate_policy,
    )


@lru_cache(maxsize=1)
def get_dependencies() -> S02Dependencies:
    """Return the process-wide adapters, creating them on first use."""
    return build_adapters()
