"""Test-kit ports shared by CIP MCP servers.

Interface-level placeholders for MCP-0.2 (M22). Fixture recording, contract
validation and drift probing are declared as ports only.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class FixtureStore(Protocol):
    """Records and replays recorded upstream payloads."""

    def record(self, name: str, payload: Mapping[str, Any]) -> None: ...

    def replay(self, name: str) -> Mapping[str, Any]: ...


@runtime_checkable
class ContractHarness(Protocol):
    """Validates manifests and response envelopes against their contracts."""

    def validate_manifest(self, manifest: Mapping[str, Any]) -> None: ...

    def validate_envelope(self, envelope: Mapping[str, Any]) -> None: ...


@runtime_checkable
class DriftProbe(Protocol):
    """Checks a source for contract drift without mutating the registry."""

    async def probe(self, source_id: str) -> bool: ...
