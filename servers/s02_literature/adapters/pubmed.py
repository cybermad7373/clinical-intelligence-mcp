"""PubMed ESearch and ESummary adapter for the S02 literature server (MCP-2.1).

The adapter owns request construction, validation, response parsing, error
mapping, rate-limit acquisition and provenance. It never talks to NCBI directly:
all HTTP traffic goes through an injected :class:`shared.http_client.HttpClient`,
so tests run entirely offline with ``httpx.MockTransport``.

Provenance covers both raw ESearch and ESummary payloads with the length-prefixed
composite digest from :func:`shared.provenance.sha256_parts` (DECISIONS.md M27).
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any, Literal, Protocol
from urllib.parse import urlencode

from servers.s02_literature.schemas import (
    Derivation,
    Provenance,
    PublicationSummary,
    SearchPubmedData,
    SearchPubmedEnvelope,
)
from shared.http_client import HttpClient, HttpConfigurationError, HttpError
from shared.provenance import NOT_REPORTED, DefaultProvenanceBuilder, sha256_parts
from shared.rate_limit import ANONYMOUS_TIER, API_KEY_TIER, KeyTier, RateLimiter

SOURCE_ID = "eutils"
TOOL_NAME = "cip"
PUBMED_URL = "https://pubmed.ncbi.nlm.nih.gov/"
MAX_RESULTS = 10_000
MAX_RETMAX = 200
MAX_RETSTART = 9_999

# NCBI expects a space (encoded as ``+`` by form/query encoding), not a literal
# ``+``. Sending ``pub+date`` makes httpx escape the plus as ``%2B``, which is a
# different value on the wire, so keep the raw value here and let httpx encode it.
_SORT_VALUES: dict[str, str] = {"relevance": "relevance", "pub_date": "pub date"}
_DATE_RE = re.compile(r"^(?P<year>\d{4})(?:/(?P<month>\d{2})(?:/(?P<day>\d{2}))?)?$")


class RateKeyResolver(Protocol):
    """Resolves the shared bucket key for a source and key tier."""

    def key_for(self, source_id: str, *, tier: str = ANONYMOUS_TIER) -> KeyTier: ...


@dataclass(frozen=True, slots=True)
class SearchFilters:
    """Optional PubMed filters applied to the ESearch term."""

    publication_types: tuple[str, ...] = ()
    language: str | None = None
    mesh_terms: tuple[str, ...] = ()
    date_from: str | None = None
    date_to: str | None = None
    sort: Literal["relevance", "pub_date"] | None = None


class PubmedAdapter:
    """Search PubMed through ESearch and hydrate PMIDs through ESummary."""

    ESEARCH_PATH = "esearch.fcgi"
    ESUMMARY_PATH = "esummary.fcgi"

    def __init__(
        self,
        *,
        http: HttpClient,
        rate_limiter: RateLimiter,
        rate_keys: RateKeyResolver,
        contact_email: str,
        api_key: str | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._http = http
        self._limiter = rate_limiter
        self._rate_keys = rate_keys
        self._contact_email = _validated_contact(contact_email)
        self._api_key = _validated_api_key(api_key)
        self._clock = clock or (lambda: datetime.now(UTC))
        self._provenance_builder = DefaultProvenanceBuilder()

    async def search(
        self,
        query: str,
        *,
        retmax: int = 20,
        retstart: int = 0,
        filters: SearchFilters | None = None,
    ) -> SearchPubmedEnvelope:
        """Run one ESearch call and, when it has PMIDs, one ESummary call."""
        active_filters = _validate_filters(filters or SearchFilters())
        term = _build_term(query, active_filters)
        _validate_paging(retmax, retstart)

        esearch_params = self._esearch_params(term, retmax, retstart, active_filters)
        esearch_bytes, esearch_body = await self._get_json(
            self.ESEARCH_PATH, esearch_params, "ESearch"
        )
        esearch_result, warnings = _parse_esearch(esearch_body)

        count = _search_count(esearch_result)
        pmids = _search_ids(esearch_result)
        normalized_query = _query_translation(esearch_result, term)
        partial = False

        # A page is only short when fewer PMIDs came back than the slice of the
        # result set starting at ``retstart`` should contain. When ``retstart``
        # is at or past ``count`` the expected page is empty, so an empty
        # ``idlist`` is the normal end of results, not a partial response.
        expected = min(retmax, max(count - retstart, 0))
        missing = expected - len(pmids)
        if missing > 0:
            if not pmids:
                warnings.append(
                    f"PubMed reported {count} match(es) but returned no PMIDs."
                )
            else:
                warnings.append(
                    f"PubMed reported {count} match(es) from offset {retstart} "
                    f"but returned {len(pmids)} of {expected} expected PMID(s)."
                )
            partial = True

        publications: list[PublicationSummary] = []
        payload_parts: list[bytes] = [esearch_bytes]

        if pmids:
            esummary_params = self._esummary_params(pmids)
            esummary_bytes, esummary_body = await self._get_json(
                self.ESUMMARY_PATH, esummary_params, "ESummary"
            )
            payload_parts.append(esummary_bytes)
            publications, summary_warnings, summary_partial = _parse_esummary(
                esummary_body, pmids
            )
            warnings.extend(summary_warnings)
            partial = partial or summary_partial

        provenance = self._provenance(
            term=term,
            normalized_query=normalized_query,
            payload_parts=payload_parts,
        )
        data = SearchPubmedData(
            query=query.strip(),
            normalized_query=normalized_query,
            total_count=count,
            retstart=retstart,
            retmax=retmax,
            pmids=pmids,
            publications=publications,
        )
        return SearchPubmedEnvelope(
            data=data,
            provenance=provenance,
            derivation=Derivation.not_derived(),
            warnings=warnings,
            partial=partial,
        )

    def _esearch_params(
        self,
        term: str,
        retmax: int,
        retstart: int,
        filters: SearchFilters,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {
            "db": "pubmed",
            "term": term,
            "retmode": "json",
            "tool": TOOL_NAME,
            "email": self._contact_email,
            "retmax": retmax,
            "retstart": retstart,
        }
        if self._api_key is not None:
            params["api_key"] = self._api_key
        if filters.sort is not None:
            params["sort"] = _SORT_VALUES[filters.sort]
        if filters.date_from or filters.date_to:
            params["datetype"] = "pdat"
            params["mindate"] = filters.date_from or "1800"
            params["maxdate"] = filters.date_to or "3000"
        return params

    def _esummary_params(self, pmids: Sequence[str]) -> dict[str, Any]:
        params: dict[str, Any] = {
            "db": "pubmed",
            "id": ",".join(pmids),
            "retmode": "json",
            "tool": TOOL_NAME,
            "email": self._contact_email,
        }
        if self._api_key is not None:
            params["api_key"] = self._api_key
        return params

    async def _get_json(
        self, path: str, params: Mapping[str, Any], label: str
    ) -> tuple[bytes, Mapping[str, Any]]:
        await self._acquire()
        response = await self._http.get(path, params=params)
        payload = response.content
        try:
            body = response.json()
        except ValueError:
            raise HttpError(
                "SourceUnavailable", f"PubMed {label} returned unreadable JSON"
            ) from None
        if not isinstance(body, Mapping):
            raise HttpError(
                "SourceUnavailable",
                f"PubMed {label} returned a non-object JSON payload",
            )
        return payload, body

    async def _acquire(self) -> None:
        tier = API_KEY_TIER if self._api_key is not None else ANONYMOUS_TIER
        key = self._rate_keys.key_for(SOURCE_ID, tier=tier)
        await self._limiter.acquire(key)

    def _provenance(
        self, *, term: str, normalized_query: str, payload_parts: Sequence[bytes]
    ) -> Provenance:
        # The builder normalises metadata; its single-payload digest is replaced
        # by the length-framed composite digest over every raw response (M27).
        provenance = self._provenance_builder.build(
            source_name="PubMed",
            source_record_id=normalized_query,
            source_url=f"{PUBMED_URL}?{urlencode({'term': term})}",
            retrieved_at=_timestamp(self._clock()),
            source_updated_at=NOT_REPORTED,
            license_class=None,
            payload=b"",
        )
        return Provenance(
            source_name=provenance.source_name,
            source_record_id=provenance.source_record_id,
            source_url=provenance.source_url,
            retrieved_at=provenance.retrieved_at,
            source_updated_at=provenance.source_updated_at or NOT_REPORTED,
            license_class=provenance.license_class,
            payload_sha256=sha256_parts(*payload_parts),
        )


def _validated_contact(value: str) -> str:
    text = value.strip()
    if not text or any(character.isspace() for character in text):
        raise HttpConfigurationError(
            "contact_email must be a non-blank address without whitespace"
        )
    return text


def _validated_api_key(value: str | None) -> str | None:
    if value is None:
        return None
    key = value.strip()
    if not key:
        return None
    if any(character.isspace() or ord(character) < 32 for character in key):
        raise HttpConfigurationError(
            "api_key must not contain whitespace or control characters"
        )
    return key


def _validate_filters(filters: SearchFilters) -> SearchFilters:
    if filters.sort not in (None, "relevance", "pub_date"):
        raise HttpError("InvalidInput", "sort must be 'relevance' or 'pub_date'")
    return SearchFilters(
        publication_types=tuple(value.strip() for value in filters.publication_types),
        language=filters.language.strip() if filters.language else None,
        mesh_terms=tuple(value.strip() for value in filters.mesh_terms),
        date_from=_validate_date(filters.date_from, "date_from"),
        date_to=_validate_date(filters.date_to, "date_to"),
        sort=filters.sort,
    )


def _build_term(query: str, filters: SearchFilters) -> str:
    if any(ord(character) < 32 for character in query):
        raise HttpError("InvalidInput", "query must not contain control characters")
    base = query.strip()
    if not base:
        raise HttpError("InvalidInput", "query must not be blank")

    clauses: list[str] = []
    if filters.publication_types:
        quoted = [
            _filter_value(value, "publication_types")
            for value in filters.publication_types
        ]
        clauses.append("(" + " OR ".join(f"{value}[pt]" for value in quoted) + ")")
    if filters.language:
        clauses.append(f"{_filter_value(filters.language, 'language')}[la]")
    if filters.mesh_terms:
        quoted = [
            _filter_value(value, "mesh_terms") for value in filters.mesh_terms
        ]
        clauses.append(
            "(" + " AND ".join(f"{value}[MeSH Terms]" for value in quoted) + ")"
        )
    if not clauses:
        return base
    return f"({base}) AND ({' AND '.join(clauses)})"


def _filter_value(value: str, label: str) -> str:
    text = value.strip()
    if (
        not text
        or any(character in text for character in '"[]')
        or any(ord(character) < 32 for character in text)
    ):
        raise HttpError("InvalidInput", f"{label} contains an unsupported value")
    return f'"{text}"'


def _validate_paging(retmax: int, retstart: int) -> None:
    if (
        isinstance(retmax, bool)
        or not isinstance(retmax, int)
        or not 1 <= retmax <= MAX_RETMAX
    ):
        raise HttpError(
            "InvalidInput", f"retmax must be an integer between 1 and {MAX_RETMAX}"
        )
    if (
        isinstance(retstart, bool)
        or not isinstance(retstart, int)
        or not 0 <= retstart <= MAX_RETSTART
    ):
        raise HttpError(
            "InvalidInput",
            f"retstart must be an integer between 0 and {MAX_RETSTART}",
        )
    if retstart + retmax > MAX_RESULTS:
        raise HttpError(
            "InvalidInput", f"retstart + retmax must not exceed {MAX_RESULTS}"
        )


def _validate_date(value: str | None, label: str) -> str | None:
    if value is None:
        return None
    text = value.strip()
    if not text:
        return None
    match = _DATE_RE.fullmatch(text)
    if match is None:
        raise HttpError(
            "InvalidInput", f"{label} must be YYYY, YYYY/MM or YYYY/MM/DD"
        )
    year = int(match.group("year"))
    if not 1 <= year <= 9999:
        raise HttpError("InvalidInput", f"{label} has an unsupported year")
    month = match.group("month")
    day = match.group("day")
    if month is not None and not 1 <= int(month) <= 12:
        raise HttpError("InvalidInput", f"{label} has an unsupported month")
    if day is not None:
        try:
            date(year, int(month or "0"), int(day))
        except ValueError:
            raise HttpError("InvalidInput", f"{label} is not a real date") from None
    return text


def _parse_esearch(
    body: Mapping[str, Any],
) -> tuple[Mapping[str, Any], list[str]]:
    _raise_source_error(body, "ESearch")
    result = body.get("esearchresult")
    if not isinstance(result, Mapping):
        raise HttpError(
            "SourceUnavailable", "PubMed ESearch response is missing esearchresult"
        )
    _raise_source_error(result, "ESearch")
    return result, _errorlist_warnings(result.get("errorlist"))


def _search_count(result: Mapping[str, Any]) -> int:
    raw = result.get("count")
    if isinstance(raw, bool) or not isinstance(raw, str | int):
        raise HttpError(
            "SourceUnavailable", "PubMed ESearch response has no valid count"
        )
    try:
        count = int(raw)
    except (TypeError, ValueError):
        raise HttpError(
            "SourceUnavailable", "PubMed ESearch response has no valid count"
        ) from None
    if count < 0:
        raise HttpError("SourceUnavailable", "PubMed ESearch returned a negative count")
    return count


def _search_ids(result: Mapping[str, Any]) -> list[str]:
    raw = result.get("idlist")
    if not isinstance(raw, list):
        raise HttpError(
            "SourceUnavailable", "PubMed ESearch response has no idlist"
        )
    return [str(value).strip() for value in raw if str(value).strip()]


def _query_translation(result: Mapping[str, Any], fallback: str) -> str:
    raw = result.get("querytranslation")
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    return fallback


def _errorlist_warnings(value: Any) -> list[str]:
    if not isinstance(value, Mapping):
        return []
    warnings: list[str] = []
    for key, entries in value.items():
        if isinstance(entries, str):
            texts = [entries.strip()] if entries.strip() else []
        elif isinstance(entries, Sequence) and not isinstance(entries, bytes):
            texts = [str(entry).strip() for entry in entries if str(entry).strip()]
        else:
            texts = []
        if texts:
            warnings.append(
                f"PubMed ESearch warning ({key}): {', '.join(texts)}"
            )
    return warnings


def _parse_esummary(
    body: Mapping[str, Any], pmids: Sequence[str]
) -> tuple[list[PublicationSummary], list[str], bool]:
    _raise_source_error(body, "ESummary")
    result = body.get("result")
    if not isinstance(result, Mapping):
        raise HttpError(
            "SourceUnavailable", "PubMed ESummary response is missing result"
        )

    publications: list[PublicationSummary] = []
    missing: list[str] = []
    for pmid in pmids:
        record = result.get(pmid)
        if not isinstance(record, Mapping) or not record or _record_error(record):
            missing.append(pmid)
            continue
        publications.append(_publication(pmid, record))

    if not publications:
        # ESearch succeeded and the PMID list is known, so preserve the IDs and
        # degrade only the summary hydration. Transport/parse errors still raise.
        return (
            [],
            [
                "PubMed ESummary returned no usable records; PMIDs returned without summaries."
            ],
            True,
        )

    warnings = (
        [f"PubMed ESummary omitted PMID(s): {', '.join(missing)}"] if missing else []
    )
    return publications, warnings, bool(missing)


def _record_error(record: Mapping[str, Any]) -> bool:
    error = record.get("error")
    return isinstance(error, str) and bool(error.strip())


def _publication(pmid: str, record: Mapping[str, Any]) -> PublicationSummary:
    return PublicationSummary(
        pmid=pmid,
        title=_text(record.get("title")),
        authors=_author_names(record.get("authors")),
        journal=_first_text(record.get("fulljournalname"), record.get("source")),
        publication_date=_text(record.get("pubdate")),
        publication_types=_text_list(record.get("pubtype")),
        doi=_article_id(record, "doi"),
        pmcid=_article_id(record, "pmc"),
    )


def _text(value: Any) -> str:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return NOT_REPORTED


def _first_text(*values: Any) -> str:
    for value in values:
        text = _text(value)
        if text != NOT_REPORTED:
            return text
    return NOT_REPORTED


def _text_list(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value.strip()] if value.strip() else []
    if isinstance(value, Sequence) and not isinstance(value, bytes):
        return [str(entry).strip() for entry in value if str(entry).strip()]
    return []


def _author_names(value: Any) -> list[str]:
    if not isinstance(value, Sequence) or isinstance(value, bytes):
        return []
    names: list[str] = []
    for author in value:
        if isinstance(author, Mapping):
            name = author.get("name")
            if isinstance(name, str) and name.strip():
                names.append(name.strip())
    return names


def _article_id(record: Mapping[str, Any], idtype: str) -> str:
    identifiers = record.get("articleids")
    if isinstance(identifiers, Sequence) and not isinstance(identifiers, bytes):
        for entry in identifiers:
            if not isinstance(entry, Mapping) or entry.get("idtype") != idtype:
                continue
            value = entry.get("value")
            if isinstance(value, str) and value.strip():
                return value.strip()
    return NOT_REPORTED


def _raise_source_error(body: Mapping[str, Any], label: str) -> None:
    error = body.get("error") or body.get("ERROR")
    if not isinstance(error, str) or not error.strip():
        return
    message = " ".join(error.split())[:200]
    raise HttpError("InvalidInput", f"PubMed rejected the {label} request: {message}")


def _timestamp(moment: datetime) -> str:
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(UTC).isoformat().replace("+00:00", "Z")


__all__ = [
    "MAX_RESULTS",
    "MAX_RETMAX",
    "MAX_RETSTART",
    "SOURCE_ID",
    "PubmedAdapter",
    "RateKeyResolver",
    "SearchFilters",
]
