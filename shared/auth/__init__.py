"""Credential and authentication ports shared by CIP MCP servers.

Interface-level placeholders for MCP-0.2 (M22). No vault, KMS, OAuth or other
external authentication/secret-management integration is implemented here.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class OAuth2ClientCredentials:
    """OAuth2 client-credentials configuration; the secret is resolved separately."""

    token_url: str
    client_id: str
    scopes: tuple[str, ...] = ()


@runtime_checkable
class SecretResolver(Protocol):
    """Resolves a secret by variable name. Implementations must never log values."""

    async def get(self, name: str) -> str: ...


@runtime_checkable
class TokenProvider(Protocol):
    """Supplies a current bearer token, refreshing it when needed."""

    async def access_token(self) -> str: ...


@runtime_checkable
class SmartBackendJwtSigner(Protocol):
    """Signs a SMART backend-services JWT for a source."""

    def sign(self, claims: Mapping[str, object]) -> str: ...
