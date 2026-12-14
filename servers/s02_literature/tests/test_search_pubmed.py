"""Offline adapter tests for the MCP-2.1 PubMed ESearch/ESummary slice.

Every HTTP request goes through ``httpx.MockTransport`` and the shared
``HttpxHttpClient``; the rate limiter is a recording stub. No test makes a live
NCBI request, reads credentials or touches the registry.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast
from urllib.parse import unquote_plus

import httpx
import pytest

from servers.s02_literature.adapters.pubmed import (
    MAX_RESULTS,
    MAX_RETMAX,
    MAX_RETSTART,
    PubmedAdapter,
    SearchFilters,
)
from servers.s02_literature.schemas import SearchPubmedEnvelope
from shared.http_client import (
    CircuitBreakerRegistry,
    HostAllowList,
    HttpError,
    HttpxHttpClient,
    SourceHttpPolicy,
)
from shared.provenance import NOT_REPORTED, sha256_parts
from shared.rate_limit import ANONYMOUS_TIER, API_KEY_TIER, KeyTier

FIXTURES = Path(__file__).parent / "fixtures"
BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
CONTACT = "test@example.invalid"
FIXED_NOW = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)
FIXED_TIMESTAMP = "2026-12-13T12:00:00Z"
Handler = Callable[[httpx.Request], httpx.Response]


class _RecordingLimiter:
    """RateLimiter stub that records every key it is asked to acquire."""

    def __init__(self) -> None:
        self.keys: list[KeyTier] = []

    async def acquire(self, key: KeyTier, *, tokens: int = 1) -> None:
        self.keys.append(key)


class _KeyResolver:
    """Maps the eutils source onto the shared ``ncbi`` bucket group."""

    def key_for(self, source_id: str, *, tier: str = ANONYMOUS_TIER) -> KeyTier:
        return KeyTier("ncbi", tier)


def _run(coro: Any) -> Any:
    return asyncio.run(coro)


async def _no_sleep(seconds: float) -> None:
    return None


def _fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def _params(request: httpx.Request) -> dict[str, str]:
    return dict(request.url.params)


def _client(handler: Handler) -> HttpxHttpClient:
    return HttpxHttpClient(
        policy=SourceHttpPolicy(source_id="eutils", base_url=BASE),
        contact_email=CONTACT,
        allow_list=HostAllowList([BASE]),
        breaker=CircuitBreakerRegistry(),
        version="test",
        transport=httpx.MockTransport(handler),
        sleep=_no_sleep,
        random_fn=lambda: 0.5,
    )


def _transport(
    esearch: bytes, esummary: bytes | None = None
) -> tuple[Handler, list[httpx.Request]]:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        headers = {"content-type": "application/json"}
        if request.url.path.endswith("/esearch.fcgi"):
            return httpx.Response(200, content=esearch, headers=headers)
        if esummary is None:
            raise AssertionError("unexpected ESummary request")
        return httpx.Response(200, content=esummary, headers=headers)

    return handler, requests


def _unexpected(request: httpx.Request) -> httpx.Response:
    raise AssertionError(f"no request expected, got {request.url.path}")


def _adapter(
    handler: Handler, *, api_key: str | None = None
) -> tuple[PubmedAdapter, _RecordingLimiter]:
    limiter = _RecordingLimiter()
    adapter = PubmedAdapter(
        http=_client(handler),
        rate_limiter=limiter,
        rate_keys=_KeyResolver(),
        contact_email=CONTACT,
        api_key=api_key,
        clock=lambda: FIXED_NOW,
    )
    return adapter, limiter


def test_search_sends_expected_esearch_and_esummary_parameters() -> None:
    handler, requests = _transport(
        _fixture("esearch_two_results.json"),
        _fixture("esummary_two_results.json"),
    )
    adapter, _ = _adapter(handler)

    envelope: SearchPubmedEnvelope = _run(adapter.search("asthma therapy", retmax=2))

    assert len(requests) == 2
    esearch = _params(requests[0])
    assert esearch["db"] == "pubmed"
    assert esearch["term"] == "asthma therapy"
    assert esearch["retmode"] == "json"
    assert esearch["tool"] == "cip"
    assert esearch["email"] == CONTACT
    assert esearch["retmax"] == "2"
    assert esearch["retstart"] == "0"
    assert "api_key" not in esearch
    assert "sort" not in esearch

    esummary = _params(requests[1])
    assert esummary["db"] == "pubmed"
    assert esummary["id"] == "111,222"
    assert esummary["retmode"] == "json"
    assert esummary["tool"] == "cip"
    assert esummary["email"] == CONTACT
    assert "api_key" not in esummary

    assert envelope.data.total_count == 2
    assert envelope.data.pmids == ["111", "222"]


def test_search_maps_filters_and_api_key_into_the_query() -> None:
    handler, requests = _transport(
        _fixture("esearch_two_results.json"),
        _fixture("esummary_two_results.json"),
    )
    adapter, _ = _adapter(handler, api_key="secret-key")
    filters = SearchFilters(
        publication_types=("Journal Article", "Review"),
        language="eng",
        mesh_terms=("Asthma", "Therapy"),
        date_from="2020",
        date_to="2024/12",
        sort="pub_date",
    )

    _run(adapter.search("asthma", retmax=2, filters=filters))

    esearch = _params(requests[0])
    assert esearch["term"] == (
        '(asthma) AND (("Journal Article"[pt] OR "Review"[pt]) AND "eng"[la] '
        'AND ("Asthma"[MeSH Terms] AND "Therapy"[MeSH Terms]))'
    )
    assert esearch["api_key"] == "secret-key"
    assert esearch["sort"] == "pub date"
    assert esearch["datetype"] == "pdat"
    assert esearch["mindate"] == "2020"
    assert esearch["maxdate"] == "2024/12"
    assert _params(requests[1])["api_key"] == "secret-key"


def test_search_pub_date_sort_is_encoded_as_a_space_on_the_wire() -> None:
    handler, requests = _transport(
        _fixture("esearch_two_results.json"),
        _fixture("esummary_two_results.json"),
    )
    adapter, _ = _adapter(handler)

    _run(adapter.search("asthma", retmax=2, filters=SearchFilters(sort="pub_date")))

    # Inspect the raw encoded query, not the decoded params: ``%2B`` (literal
    # plus) and ``+`` (encoded space) decode identically, so only the raw bytes
    # prove NCBI receives ``sort=pub+date``.
    raw_query = requests[0].url.query
    assert b"sort=pub+date" in raw_query
    assert b"sort=pub%2Bdate" not in raw_query


@pytest.mark.parametrize(
    ("api_key", "expected_tier"),
    [(None, ANONYMOUS_TIER), ("secret-key", API_KEY_TIER)],
)
def test_search_acquires_one_token_per_http_call(
    api_key: str | None, expected_tier: str
) -> None:
    handler, _ = _transport(
        _fixture("esearch_two_results.json"),
        _fixture("esummary_two_results.json"),
    )
    adapter, limiter = _adapter(handler, api_key=api_key)

    _run(adapter.search("asthma", retmax=2))

    assert limiter.keys == [KeyTier("ncbi", expected_tier)] * 2


def test_search_zero_results_skips_esummary() -> None:
    handler, requests = _transport(_fixture("esearch_zero_results.json"))
    adapter, limiter = _adapter(handler)

    envelope: SearchPubmedEnvelope = _run(adapter.search("unlikelyterm"))

    assert len(requests) == 1
    assert len(limiter.keys) == 1
    assert envelope.data.total_count == 0
    assert envelope.data.pmids == []
    assert envelope.data.publications == []
    assert envelope.warnings == []
    assert envelope.partial is False


def test_search_parses_publication_fields_and_sentinels() -> None:
    handler, _ = _transport(
        _fixture("esearch_two_results.json"),
        _fixture("esummary_two_results.json"),
    )
    adapter, _ = _adapter(handler)

    envelope: SearchPubmedEnvelope = _run(adapter.search("asthma", retmax=2))
    first, second = envelope.data.publications

    assert first.pmid == "111"
    assert first.title == "A test article about asthma therapy."
    assert first.authors == ["Smith J", "Doe A"]
    assert first.journal == "Journal of Testing Medicine"
    assert first.publication_date == "2024 Jan 15"
    assert first.publication_types == [
        "Journal Article",
        "Randomized Controlled Trial",
    ]
    assert first.doi == "10.1000/test.111"
    assert first.pmcid == "PMC111"

    assert second.pmid == "222"
    assert second.journal == "Testing Review"
    assert second.authors == ["Roe B"]
    assert second.publication_types == ["Review"]
    assert second.doi == NOT_REPORTED
    assert second.pmcid == NOT_REPORTED


def test_search_partial_esummary_sets_warning_and_partial_flag() -> None:
    handler, _ = _transport(
        _fixture("esearch_two_results.json"),
        _fixture("esummary_partial.json"),
    )
    adapter, _ = _adapter(handler)

    envelope: SearchPubmedEnvelope = _run(adapter.search("asthma", retmax=2))

    assert envelope.partial is True
    assert envelope.warnings == ["PubMed ESummary omitted PMID(s): 222"]
    assert [publication.pmid for publication in envelope.data.publications] == ["111"]
    assert envelope.data.pmids == ["111", "222"]


def test_search_total_esummary_failure_returns_partial_envelope() -> None:
    esearch = _fixture("esearch_two_results.json")
    esummary = b'{"result": {"uids": []}}'
    handler, requests = _transport(esearch, esummary)
    adapter, _ = _adapter(handler)

    envelope: SearchPubmedEnvelope = _run(adapter.search("asthma", retmax=2))

    assert len(requests) == 2
    assert envelope.partial is True
    assert envelope.warnings == [
        "PubMed ESummary returned no usable records; PMIDs returned without summaries."
    ]
    assert envelope.data.pmids == ["111", "222"]
    assert envelope.data.publications == []
    assert envelope.data.total_count == 2
    assert envelope.provenance.payload_sha256 == sha256_parts(esearch, esummary)


def test_search_esearch_error_is_invalid_input() -> None:
    handler, requests = _transport(_fixture("esearch_error.json"))
    adapter, _ = _adapter(handler)

    with pytest.raises(HttpError) as excinfo:
        _run(adapter.search("asthma"))

    assert excinfo.value.kind == "InvalidInput"
    assert len(requests) == 1


def test_search_errorlist_becomes_a_warning() -> None:
    handler, _ = _transport(
        _fixture("esearch_errorlist.json"),
        _fixture("esummary_partial.json"),
    )
    adapter, _ = _adapter(handler)

    envelope: SearchPubmedEnvelope = _run(adapter.search("asthm"))

    assert envelope.partial is False
    assert envelope.warnings == [
        "PubMed ESearch warning (phrasesnotfound): asthm",
    ]


def test_search_count_without_ids_is_partial_and_skips_esummary() -> None:
    body = b'{"esearchresult": {"count": "5", "idlist": [], "querytranslation": "x"}}'
    handler, requests = _transport(body)
    adapter, _ = _adapter(handler)

    envelope: SearchPubmedEnvelope = _run(adapter.search("asthma"))

    assert len(requests) == 1
    assert envelope.partial is True
    assert envelope.warnings == ["PubMed reported 5 match(es) but returned no PMIDs."]


def test_search_page_at_end_of_results_is_not_partial() -> None:
    body = b'{"esearchresult": {"count": "5", "idlist": [], "querytranslation": "x"}}'
    handler, requests = _transport(body)
    adapter, _ = _adapter(handler)

    envelope: SearchPubmedEnvelope = _run(adapter.search("asthma", retstart=5))

    assert len(requests) == 1
    assert envelope.partial is False
    assert envelope.warnings == []
    assert envelope.data.total_count == 5
    assert envelope.data.pmids == []


def test_search_page_past_end_of_results_is_not_partial() -> None:
    body = b'{"esearchresult": {"count": "5", "idlist": [], "querytranslation": "x"}}'
    handler, requests = _transport(body)
    adapter, _ = _adapter(handler)

    envelope: SearchPubmedEnvelope = _run(adapter.search("asthma", retstart=20))

    assert len(requests) == 1
    assert envelope.partial is False
    assert envelope.warnings == []


def test_search_short_page_is_partial_with_a_warning() -> None:
    body = (
        b'{"esearchresult": {"count": "100", "idlist": ["111"], '
        b'"querytranslation": "x"}}'
    )
    handler, _ = _transport(body, _fixture("esummary_partial.json"))
    adapter, _ = _adapter(handler)

    envelope: SearchPubmedEnvelope = _run(adapter.search("asthma", retmax=20))

    assert envelope.partial is True
    assert envelope.warnings == [
        "PubMed reported 100 match(es) from offset 0 "
        "but returned 1 of 20 expected PMID(s)."
    ]
    assert envelope.data.pmids == ["111"]
    assert [publication.pmid for publication in envelope.data.publications] == ["111"]


def test_search_final_short_page_is_not_partial_when_expected_matches() -> None:
    body = b'{"esearchresult": {"count": "3", "idlist": ["111"], "querytranslation": "x"}}'
    handler, _ = _transport(body, _fixture("esummary_partial.json"))
    adapter, _ = _adapter(handler)

    # Last page: 3 total, retstart=2 -> exactly one record is expected.
    envelope: SearchPubmedEnvelope = _run(adapter.search("asthma", retstart=2))

    assert envelope.partial is False
    assert envelope.warnings == []


@pytest.mark.parametrize(
    ("retmax", "retstart"),
    [
        (0, 0),
        (MAX_RETMAX + 1, 0),
        (20, -1),
        (20, MAX_RETSTART + 1),
        (MAX_RETMAX, MAX_RESULTS - MAX_RETMAX + 1),
    ],
)
def test_search_rejects_invalid_paging(retmax: int, retstart: int) -> None:
    adapter, _ = _adapter(_unexpected)

    with pytest.raises(HttpError) as excinfo:
        _run(adapter.search("asthma", retmax=retmax, retstart=retstart))

    assert excinfo.value.kind == "InvalidInput"


@pytest.mark.parametrize(
    "value", ["2020-01", "2020/13", "2020/02/30", "20", "2020/1/1"]
)
def test_search_rejects_invalid_dates(value: str) -> None:
    adapter, _ = _adapter(_unexpected)

    with pytest.raises(HttpError) as excinfo:
        _run(adapter.search("asthma", filters=SearchFilters(date_from=value)))

    assert excinfo.value.kind == "InvalidInput"


@pytest.mark.parametrize("query", ["", "   ", "asthma\n"])
def test_search_rejects_blank_or_control_character_queries(query: str) -> None:
    adapter, _ = _adapter(_unexpected)

    with pytest.raises(HttpError) as excinfo:
        _run(adapter.search(query))

    assert excinfo.value.kind == "InvalidInput"


def test_search_rejects_unknown_sort() -> None:
    adapter, _ = _adapter(_unexpected)
    filters = SearchFilters(sort=cast(Any, "authors"))

    with pytest.raises(HttpError) as excinfo:
        _run(adapter.search("asthma", filters=filters))

    assert excinfo.value.kind == "InvalidInput"


def test_provenance_uses_composite_hash_public_url_and_no_secrets() -> None:
    esearch = _fixture("esearch_two_results.json")
    esummary = _fixture("esummary_two_results.json")
    handler, _ = _transport(esearch, esummary)
    adapter, _ = _adapter(handler, api_key="secret-key")

    envelope: SearchPubmedEnvelope = _run(adapter.search("asthma therapy", retmax=2))
    provenance = envelope.provenance

    assert provenance.payload_sha256 == sha256_parts(esearch, esummary)
    assert provenance.source_name == "PubMed"
    assert provenance.source_record_id == (
        "asthma[All Fields] AND therapy[All Fields]"
    )
    assert provenance.retrieved_at == FIXED_TIMESTAMP
    assert provenance.source_updated_at == NOT_REPORTED
    assert provenance.license_class is None
    assert provenance.source_url.startswith("https://pubmed.ncbi.nlm.nih.gov/?term=")
    assert unquote_plus(provenance.source_url.split("?term=", 1)[1]) == (
        "asthma therapy"
    )
    assert "email" not in provenance.source_url
    assert "api_key" not in provenance.source_url
    assert "secret-key" not in provenance.source_url


def test_provenance_hash_changes_when_an_upstream_payload_changes() -> None:
    first_handler, _ = _transport(
        _fixture("esearch_two_results.json"),
        _fixture("esummary_two_results.json"),
    )
    second_handler, _ = _transport(
        _fixture("esearch_two_results.json"),
        _fixture("esummary_partial.json"),
    )
    first_adapter, _ = _adapter(first_handler)
    second_adapter, _ = _adapter(second_handler)

    first: SearchPubmedEnvelope = _run(first_adapter.search("asthma", retmax=2))
    second: SearchPubmedEnvelope = _run(second_adapter.search("asthma", retmax=2))

    assert first.provenance.payload_sha256 != second.provenance.payload_sha256


def test_search_returns_the_universal_envelope_shape() -> None:
    handler, _ = _transport(
        _fixture("esearch_two_results.json"),
        _fixture("esummary_two_results.json"),
    )
    adapter, _ = _adapter(handler)

    body = _run(adapter.search("asthma", retmax=2)).model_dump()

    assert set(body) == {"data", "provenance", "derivation", "warnings", "partial"}
    assert set(body["provenance"]) == {
        "source_name",
        "source_record_id",
        "source_url",
        "retrieved_at",
        "source_updated_at",
        "license_class",
        "payload_sha256",
    }
    assert body["derivation"] == {
        "method": None,
        "inputs": [],
        "formula_ref": None,
        "confidence": None,
    }
    assert body["partial"] is False


def test_search_envelope_serializes_license_class_as_json_null() -> None:
    handler, _ = _transport(
        _fixture("esearch_two_results.json"),
        _fixture("esummary_two_results.json"),
    )
    adapter, _ = _adapter(handler)

    envelope: SearchPubmedEnvelope = _run(adapter.search("asthma", retmax=2))
    body = json.loads(envelope.model_dump_json())

    # The key must stay present in the envelope; PubMed carries no licence
    # classification, so its value is JSON null rather than a sentinel string.
    assert "license_class" in body["provenance"]
    assert body["provenance"]["license_class"] is None
    assert '"license_class":null' in envelope.model_dump_json().replace(" ", "")
