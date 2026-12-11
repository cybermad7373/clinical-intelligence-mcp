"""Canonical Pydantic v2 model shells shared by CIP MCP servers.

The nine model names are fixed by docs/09. Their domain fields are not yet
published: ``cip-contracts`` does not exist and the backend mirror
(``app/clinical/``) has not been created. To avoid inventing contracts, these
MCP-0.2 placeholders (M22) accept extra fields so interim payloads can be used.
Replace the shells with the mirrored ``cip-contracts`` definitions when released.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class CanonicalModel(BaseModel):
    """Base for canonical models; extra fields are accepted until contracts land."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)


class TrialRecord(CanonicalModel):
    """Source-agnostic clinical trial record."""


class Publication(CanonicalModel):
    """Source-agnostic literature record."""


class DrugLabel(CanonicalModel):
    """Source-agnostic drug label."""


class DrugIdentity(CanonicalModel):
    """Source-agnostic drug identity."""


class SafetyCount(CanonicalModel):
    """Source-agnostic safety event count."""


class Concept(CanonicalModel):
    """Source-agnostic clinical or terminology concept."""


class Indicator(CanonicalModel):
    """Source-agnostic public-health or analytics indicator."""


class Provider(CanonicalModel):
    """Source-agnostic provider or organisation."""


class Dataset(CanonicalModel):
    """Source-agnostic scientific dataset."""
