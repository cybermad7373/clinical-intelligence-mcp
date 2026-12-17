"""PMC ID Converter adapter for the S02 literature server.

The adapter converts PMID, PMCID, MID and DOI identifiers through the official
PMC ID Converter JSON endpoint. It owns validation, request construction,
response parsing, error mapping, rate-limit acquisition and provenance. All HTTP
traffic goes through the injected :class:`shared.http_client.HttpClient`, so
tests run entirely offline with ``httpx.MockTransport``.

No API key is sent: the official ID Converter API does not document one. The
adapter uses the shared anonymous NCBI bucket and hashes the raw JSON bytes for
provenance without exposing the contact email, echo string or request URL.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from typing import Any, Protocol

from servers.s02_literature.schemas import (
    ConvertIdsData,
    ConvertIdsEnvelope,
    Derivation,
    IdMapping,
    Provenance,
)
from shared.http_client import HttpClient, HttpConfigurationError, HttpError
from shared.provenance import NOT_REPORTED, DefaultProvenanceBuilder, sha256_hex
from shared.rate_limit import ANONYMOUS_TIER, KeyTier, RateLimiter

SOURCE_ID = "pmc_idconv"
PMC_IDCONV_SOURCE_ID = SOURCE_ID
TOOL_NAME = "cip"
MAX_CONVERT_IDS = 200
ID_TYPES = ("auto", "pmid", "pmcid", "mid", "doi")

IDCONV_URL = "https://pmc.ncbi.nlm.nih.gov/tools/idconv/"
PMC_ARTICLE_URL = "https://pmc.ncbi.nlm.nih.gov/articles/"

_PMID_RE = re.compile(r"^[1-9][0-9]*$")
_PMCID_RE = re.compile(r"^PMC[1-9][0-9]*$")
_DOI_RE = re.compile(r"^10\.[0-9]{4,9}/\S+$", re.IGNORECASE)
_MID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9._-]*[0-9][A-Za-z0-9._-]*$")

_INVALID_STATUS_TOKENS = (
    "invalid",
    "malformed",
    "unrecognised",
    "unrecognized",
    "unknown",
    "not found",
)


class RateKeyResolver(Protocol):
    """Resolves the shared bucket key for a source and key tier."""

    def key_for(self, source_id: str, *, tier: str = ANONYMOUS_TIER) -> KeyTier: ...


class PmcIdConverterAdapter:
    """Convert identifier types through the NCBI PMC ID Converter API."""

    ARTICLES_PATH = ""

    def __init__(
        self,
        *,
        http: HttpClient,
        rate_limiter: RateLimiter,
        rate_keys: RateKeyResolver,
        contact_email: str,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._http = http
        self._limiter = rate_limiter
        self._rate_keys = rate_keys
        self._contact_email = _validated_contact(contact_email)
        self._clock = clock or (lambda: datetime.now(UTC))
        self._provenance_builder = DefaultProvenanceBuilder()

    async def convert_ids(
        self,
        ids: str | Sequence[str],
        *,
        idtype: str = "auto",
    ) -> ConvertIdsEnvelope:
        """Map identifiers to PMID, PMCID, DOI and MID values."""
        requested_ids, resolved_idtype = _normalize_ids(ids, idtype)
        params = self._params(requested_ids, resolved_idtype)
        payload, body = await self._get_json(params)

        mappings, warnings, partial = _parse_records(body, requested_ids, resolved_idtype)
        provenance = self._provenance(
            requested_ids=requested_ids,
            mappings=mappings,
            body=body,
            payload=payload,
        )
        data = ConvertIdsData(
            requested_ids=requested_ids,
            idtype=resolved_idtype,
            mappings=mappings,
        )
        return ConvertIdsEnvelope(
            data=data,
            provenance=provenance,
            derivation=Derivation.not_derived(),
            warnings=warnings,
            partial=partial,
        )

    def _params(self, ids: Sequence[str], idtype: str) -> dict[str, Any]:
        params: dict[str, Any] = {
            "ids": ",".join(ids),
            "format": "json",
            "tool": TOOL_NAME,
            "email": self._contact_email,
        }
        if idtype != "auto":
            params["idtype"] = idtype
        return params

    async def _get_json(self, params: Mapping[str, Any]) -> tuple[bytes, Mapping[str, Any]]:
        await self._acquire()
        response = await self._http.get(self.ARTICLES_PATH, params=params)
        payload = response.content
        try:
            body = response.json()
        except ValueError:
            raise HttpError(
                "SourceUnavailable", "PMC ID Converter returned unreadable JSON"
            ) from None
        if not isinstance(body, Mapping):
            raise HttpError(
                "SourceUnavailable",
                "PMC ID Converter returned a non-object JSON payload",
            )
        return payload, body

    async def _acquire(self) -> None:
        # The official API has no documented key parameter, so only the
        # anonymous NCBI tier is used.
        key = self._rate_keys.key_for(SOURCE_ID, tier=ANONYMOUS_TIER)
        await self._limiter.acquire(key)

    def _provenance(
        self,
        *,
        requested_ids: Sequence[str],
        mappings: Sequence[IdMapping],
        body: Mapping[str, Any],
        payload: bytes,
    ) -> Provenance:
        response_date = _text(body.get("response-date"))
        provenance = self._provenance_builder.build(
            source_name="PMC ID Converter",
            source_record_id=",".join(requested_ids),
            source_url=_source_url(mappings),
            retrieved_at=_timestamp(self._clock()),
            source_updated_at=None if response_date == NOT_REPORTED else response_date,
            license_class=None,
            payload=payload,
        )
        return Provenance(
            source_name=provenance.source_name,
            source_record_id=provenance.source_record_id,
            source_url=provenance.source_url,
            retrieved_at=provenance.retrieved_at,
            source_updated_at=provenance.source_updated_at or NOT_REPORTED,
            license_class=provenance.license_class,
            payload_sha256=sha256_hex(payload),
        )


def _validated_contact(value: str) -> str:
    text = value.strip()
    if not text or any(character.isspace() for character in text):
        raise HttpConfigurationError(
            "contact_email must be a non-blank address without whitespace"
        )
    return text


def _normalize_ids(ids: str | Sequence[str], idtype: str) -> tuple[list[str], str]:
    if idtype not in ID_TYPES:
        raise HttpError(
            "InvalidInput",
            "idtype must be auto, pmid, pmcid, mid or doi",
        )

    if isinstance(ids, str):
        raw = [part.strip() for part in ids.split(",")]
    elif isinstance(ids, Sequence) and not isinstance(ids, (bytes, bytearray)):
        raw = [str(part).strip() for part in ids]
    else:
        raise HttpError("InvalidInput", "ids must be a string or sequence of strings")

    normalized: list[str] = []
    seen: set[str] = set()
    detected_types: set[str] = set()
    for value in raw:
        if not value:
            raise HttpError("InvalidInput", "ids must not contain blank values")
        if any(character.isspace() or ord(character) < 32 for character in value):
            raise HttpError("InvalidInput", "ids must not contain whitespace or control characters")
        if "," in value:
            raise HttpError("InvalidInput", "ids must not contain embedded commas")
        if idtype == "auto":
            detected = _detect_type(value)
            if detected is None:
                raise HttpError("InvalidInput", f"unsupported identifier: {value}")
            detected_types.add(detected)
        elif not _matches_type(value, idtype):
            raise HttpError("InvalidInput", f"identifier is not a valid {idtype}: {value}")
        if value not in seen:
            seen.add(value)
            normalized.append(value)

    if not normalized:
        raise HttpError("InvalidInput", "ids must contain at least one identifier")
    if idtype == "auto" and len(detected_types) > 1:
        raise HttpError("InvalidInput", "mixed identifier types require an explicit idtype")
    if len(normalized) > MAX_CONVERT_IDS:
        raise HttpError(
            "InvalidInput", f"ids must not contain more than {MAX_CONVERT_IDS} values"
        )
    return normalized, idtype


def _detect_type(value: str) -> str | None:
    if _PMID_RE.fullmatch(value):
        return "pmid"
    if _PMCID_RE.fullmatch(value):
        return "pmcid"
    if _DOI_RE.fullmatch(value):
        return "doi"
    if _MID_RE.fullmatch(value):
        return "mid"
    return None


def _matches_type(value: str, idtype: str) -> bool:
    if idtype == "pmid":
        return _PMID_RE.fullmatch(value) is not None
    if idtype == "pmcid":
        # Numeric PMCIDs are accepted when the caller declares the type.
        return _PMCID_RE.fullmatch(value) is not None or _PMID_RE.fullmatch(value) is not None
    if idtype == "doi":
        return _DOI_RE.fullmatch(value) is not None
    if idtype == "mid":
        return _MID_RE.fullmatch(value) is not None
    return False


def _parse_records(
    body: Mapping[str, Any],
    requested_ids: Sequence[str],
    idtype: str,
) -> tuple[list[IdMapping], list[str], bool]:
    if _text(body.get("status")) != "ok":
        _raise_status_error(body)

    records = body.get("records")
    if not isinstance(records, list):
        raise HttpError(
            "SourceUnavailable", "PMC ID Converter response is missing records"
        )

    indexed: dict[str, Mapping[str, Any]] = {}
    for entry in records:
        if not isinstance(entry, Mapping):
            continue
        key = _identifier_text(entry.get("requested-id"))
        if key != NOT_REPORTED:
            indexed[key] = entry

    warnings = _request_warnings(body.get("request"))
    missing: list[str] = []
    mappings: list[IdMapping] = []
    for requested_id in requested_ids:
        record = _lookup_record(indexed, requested_id, idtype)
        if record is None:
            missing.append(requested_id)
            mappings.append(
                IdMapping(
                    requested_id=requested_id,
                    pmid=NOT_REPORTED,
                    pmcid=NOT_REPORTED,
                    doi=NOT_REPORTED,
                    mid=NOT_REPORTED,
                )
            )
            continue

        mappings.append(
            IdMapping(
                requested_id=requested_id,
                pmid=_identifier_text(record.get("pmid")),
                pmcid=_identifier_text(record.get("pmcid")),
                doi=_identifier_text(record.get("doi")),
                mid=_identifier_text(record.get("mid")),
            )
        )
        if not _is_live(record):
            warnings.append(
                f"PMC ID Converter reported a non-live record for ID {requested_id}"
            )

    if missing:
        warnings.append(f"PMC ID Converter omitted ID(s): {', '.join(missing)}")
    return mappings, warnings, bool(missing)


def _lookup_record(
    indexed: Mapping[str, Mapping[str, Any]],
    requested_id: str,
    idtype: str,
) -> Mapping[str, Any] | None:
    candidates = [requested_id]
    if idtype == "pmcid" and _PMID_RE.fullmatch(requested_id):
        candidates.append(f"PMC{requested_id}")
    for candidate in candidates:
        if candidate in indexed:
            return indexed[candidate]
    return None


def _raise_status_error(body: Mapping[str, Any]) -> None:
    status = _text(body.get("status"))
    details: list[str] = []
    error = _text(body.get("error"))
    if error != NOT_REPORTED:
        details.append(error)
    request = body.get("request")
    if isinstance(request, Mapping):
        details.extend(_warning_texts(request.get("warnings")))
    detail = " ".join(details)[:200] or "no detail reported"
    lowered = detail.lower()
    if any(token in lowered for token in _INVALID_STATUS_TOKENS):
        raise HttpError(
            "InvalidInput", f"PMC ID Converter rejected the request: {detail}"
        )
    raise HttpError(
        "SourceUnavailable", f"PMC ID Converter returned status {status}: {detail}"
    )


def _request_warnings(value: Any) -> list[str]:
    if not isinstance(value, Mapping):
        return []
    return [
        f"PMC ID Converter warning: {warning}"
        for warning in _warning_texts(value.get("warnings"))
    ]


def _warning_texts(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value.strip()] if value.strip() else []
    if isinstance(value, Sequence) and not isinstance(value, bytes):
        return [str(entry).strip() for entry in value if str(entry).strip()]
    return []


def _identifier_text(value: Any) -> str:
    if isinstance(value, bool):
        return NOT_REPORTED
    if isinstance(value, int):
        return str(value)
    if isinstance(value, str) and value.strip():
        return value.strip()
    return NOT_REPORTED


def _text(value: Any) -> str:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return NOT_REPORTED


def _is_live(record: Mapping[str, Any]) -> bool:
    live = record.get("live")
    if isinstance(live, bool):
        return live
    if isinstance(live, str):
        return live.strip().lower() not in {"false", "no", "0"}
    return True


def _source_url(mappings: Sequence[IdMapping]) -> str:
    if len(mappings) == 1 and mappings[0].pmcid != NOT_REPORTED:
        return f"{PMC_ARTICLE_URL}{mappings[0].pmcid}/"
    return IDCONV_URL


def _timestamp(moment: datetime) -> str:
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(UTC).isoformat().replace("+00:00", "Z")


__all__ = [
    "ID_TYPES",
    "MAX_CONVERT_IDS",
    "PMC_IDCONV_SOURCE_ID",
    "SOURCE_ID",
    "PmcIdConverterAdapter",
    "RateKeyResolver",
]
