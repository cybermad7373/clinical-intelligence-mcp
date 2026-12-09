"""Pagination ports shared by CIP MCP servers.

Interface-level placeholders for MCP-0.2 (M22). Strategies cover cursor,
page-token, offset and bulk paging from docs/09; no source logic lives here.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Protocol, runtime_checkable


class PaginationStrategy(StrEnum):
    """Paging styles documented in docs/09."""

    CURSOR = "cursor"
    PAGE_TOKEN = "page_token"
    OFFSET = "offset"
    BULK = "bulk"


@dataclass(frozen=True, slots=True)
class Page:
    """One page of normalised items plus the cursor for the next page."""

    items: Sequence[Any]
    next_cursor: str | int | None = None


@runtime_checkable
class Paginator(Protocol):
    """Adapts one source family's paging to a common interface."""

    strategy: PaginationStrategy

    def first_request(self) -> Mapping[str, Any]: ...

    def next_request(self, cursor: str | int) -> Mapping[str, Any]: ...

    def read_cursor(self, response: Mapping[str, Any]) -> str | int | None: ...
