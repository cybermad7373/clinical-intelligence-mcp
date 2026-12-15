"""Offline adapter tests for the MCP-2.3 PubMed EFetch get_publication slice.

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
from typing import Any

import httpx
import pytest

from servers.s02_literature.adapters.pubmed import MAX_PMIDS, PubmedAdapter
from servers.s02_literature.schemas import GetPublicationEnvelope
from shared.http_client import (
    CircuitBreakerRegistry,
    HostAllowList,
    HttpError,
    HttpxHttpClient,
    SourceHttpPolicy,
)
from shared.provenance import NOT_REPORTED, sha256_hex
from shared.rate_limit import ANONYMOUS_TIER, API_KEY_TIER, KeyTier

FIXTURES = Path(__file__).parent / "fixtures"
BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
CONTACT = "test@example.invalid"
FIXED_NOW = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)
FIXED_RETRIEVED_AT = "2026-12-13T12:00:00Z"
Handler = Callable[[httpx.Request], httpx.Response]


class RecordingLimiter:
    def __init__(self) -> None:
        self.calls: list[KeyTier] = []

    async def acquire(self, key: KeyTier, *, tokens: int = 1) -> None:
        self.calls.append(key)


class StubRateKeys:
    def key_for(self, source_id: str, *, tier: str = ANONYMOUS_TIER) -> KeyTier:
        return KeyTier(source_id, tier)


def _run(coro):  # type: ignore[no-untyped-def]
    return asyncio.run(coro)


def _fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def _params(request: httpx.Request) -> dict[str, str]:
    return dict(request.url.params)


def _adapter(
    handler: Handler,
    *,
    api_key: str | None = None,
) -> tuple[PubmedAdapter, RecordingLimiter]:
    limiter = RecordingLimiter()
    http = HttpxHttpClient(
        policy=SourceHttpPolicy(source_id="eutils", base_url=BASE),
        contact_email=CONTACT,
        allow_list=HostAllowList([BASE]),
        breaker=CircuitBreakerRegistry(),
        transport=httpx.MockTransport(handler),
    )
    adapter = PubmedAdapter(
        http=http,
        rate_limiter=limiter,
        rate_keys=StubRateKeys(),
        contact_email=CONTACT,
        api_key=api_key,
        clock=lambda: FIXED_NOW,
    )
    return adapter, limiter


def _transport(*responses: bytes | httpx.Response) -> tuple[Handler, list[httpx.Request]]:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        value = responses[min(len(requests) - 1, len(responses) - 1)]
        if isinstance(value, httpx.Response):
            return value
        return httpx.Response(200, content=value)

    return handler, requests


def test_get_publication_single_pmid_success() -> None:
    xml = _fixture("efetch_missing_fields.xml")
    handler, requests = _transport(xml)
    adapter, limiter = _adapter(handler)

    envelope = _run(adapter.get_publication("12345678"))

    assert isinstance(envelope, GetPublicationEnvelope)
    assert [request.url.path for request in requests] == ["/entrez/eutils/efetch.fcgi"]
    params = _params(requests[0])
    assert params["db"] == "pubmed"
    assert params["id"] == "12345678"
    assert params["retmode"] == "xml"
    assert params["tool"] == "cip"
    assert params["email"] == CONTACT
    assert "api_key" not in params

    data = envelope.data
    assert data.requested_pmids == ["12345678"]
    assert len(data.publications) == 1
    pub = data.publications[0]
    assert pub.pmid == "12345678"
    assert pub.title == "Minimal record"
    assert pub.abstract == NOT_REPORTED
    assert pub.authors == []
    assert pub.journal == "Journal of Sparse Data"
    assert pub.publication_date == "2024"
    assert pub.publication_types == []
    assert pub.doi == NOT_REPORTED
    assert pub.pmcid == NOT_REPORTED
    assert pub.mesh_terms == []
    assert pub.keywords == []

    assert envelope.partial is False
    assert envelope.warnings == []
    assert envelope.derivation.method is None
    assert limiter.calls == [KeyTier("eutils", ANONYMOUS_TIER)]

    provenance = envelope.provenance
    assert provenance.source_name == "PubMed"
    assert provenance.source_record_id == "12345678"
    assert provenance.source_url == "https://pubmed.ncbi.nlm.nih.gov/12345678/"
    assert provenance.retrieved_at == FIXED_RETRIEVED_AT
    assert provenance.source_updated_at == NOT_REPORTED
    assert provenance.license_class is None
    assert provenance.payload_sha256 == sha256_hex(xml)


def test_get_publication_multiple_pmids_maps_fields_and_normalizes_ids() -> None:
    xml = _fixture("efetch_two_results.xml")
    handler, requests = _transport(xml)
    adapter, limiter = _adapter(handler, api_key="secret-key")

    envelope = _run(adapter.get_publication(["12345678", " 87654321 ", "12345678"]))

    params = _params(requests[0])
    assert params["id"] == "12345678,87654321"
    assert params["api_key"] == "secret-key"
    assert limiter.calls == [KeyTier("eutils", API_KEY_TIER)]

    assert envelope.data.requested_pmids == ["12345678", "87654321"]
    assert [p.pmid for p in envelope.data.publications] == ["12345678", "87654321"]
    first = envelope.data.publications[0]
    assert first.abstract == "BACKGROUND: Background text.\nCONCLUSIONS: Conclusion text."
    assert first.authors == ["Smith Alice", "Jones B"]
    assert first.publication_date == "2024 Mar 15"
    assert first.publication_types == ["Journal Article", "Clinical Trial"]
    assert first.doi == "10.1000/example.one"
    assert first.pmcid == "PMC1111111"
    assert first.mesh_terms == ["Asthma", "Humans"]
    assert first.keywords == ["inhaler", "control"]
    second = envelope.data.publications[1]
    assert second.authors == ["Asthma Study Group"]
    assert second.publication_date == "2023 Summer"
    assert second.pmcid == NOT_REPORTED
    assert envelope.partial is False
    assert envelope.warnings == []
    assert envelope.provenance.source_record_id == "12345678,87654321"
    assert envelope.provenance.source_url == "https://pubmed.ncbi.nlm.nih.gov/?term=12345678%2C87654321%5Buid%5D"


def test_get_publication_partial_missing_requested_pmid() -> None:
    handler, requests = _transport(_fixture("efetch_partial.xml"))
    adapter, _ = _adapter(handler)

    envelope = _run(adapter.get_publication(["12345678", "87654321"]))

    assert [p.pmid for p in envelope.data.publications] == ["12345678"]
    assert envelope.partial is True
    assert envelope.warnings == ["PubMed EFetch omitted PMID(s): 87654321"]
    assert len(requests) == 1


@pytest.mark.parametrize("pmids", ["", "   ", [], ["", "123"], ["abc"], ["1", "2", "bad"]])
def test_get_publication_rejects_invalid_pmids_without_http_call(pmids: Any) -> None:
    handler, requests = _transport(_fixture("efetch_missing_fields.xml"))
    adapter, limiter = _adapter(handler)

    with pytest.raises(HttpError) as error:
        _run(adapter.get_publication(pmids))

    assert error.value.kind == "InvalidInput"
    assert requests == []
    assert limiter.calls == []


def test_get_publication_rejects_over_limit_without_http_call() -> None:
    handler, requests = _transport(_fixture("efetch_missing_fields.xml"))
    adapter, limiter = _adapter(handler)
    pmids = [str(i) for i in range(1, MAX_PMIDS + 2)]

    with pytest.raises(HttpError) as error:
        _run(adapter.get_publication(pmids))

    assert error.value.kind == "InvalidInput"
    assert "200" in str(error.value)
    assert requests == []
    assert limiter.calls == []


def test_get_publication_malformed_xml_maps_to_source_unavailable() -> None:
    handler, _ = _transport(b"<PubmedArticleSet><broken>")
    adapter, _ = _adapter(handler)

    with pytest.raises(HttpError) as error:
        _run(adapter.get_publication("12345678"))

    assert error.value.kind == "SourceUnavailable"


def test_get_publication_http_error_maps_typed_error() -> None:
    handler, _ = _transport(httpx.Response(503, content=b"down"))
    adapter, _ = _adapter(handler)

    with pytest.raises(HttpError) as error:
        _run(adapter.get_publication("12345678"))

    assert error.value.kind == "SourceUnavailable"
    assert error.value.status_code == 503


def test_get_publication_upstream_error_maps_invalid_input() -> None:
    handler, _ = _transport(_fixture("efetch_error.xml"))
    adapter, _ = _adapter(handler)

    with pytest.raises(HttpError) as error:
        _run(adapter.get_publication("12345678"))

    assert error.value.kind == "InvalidInput"
    assert "ID list is empty" in str(error.value)


def test_get_publication_provenance_has_no_secrets() -> None:
    handler, requests = _transport(_fixture("efetch_missing_fields.xml"))
    adapter, _ = _adapter(handler, api_key="secret-key")

    envelope = _run(adapter.get_publication("12345678"))

    assert "secret-key" not in envelope.provenance.source_url
    assert "api_key" not in envelope.provenance.source_url
    assert "email" not in envelope.provenance.source_url
    request_url = str(requests[0].url)
    assert "secret-key" in request_url  # sent to source, not in provenance


def test_get_publication_envelope_serializes_license_class_as_json_null() -> None:
    handler, _ = _transport(_fixture("efetch_missing_fields.xml"))
    adapter, _ = _adapter(handler)

    envelope = _run(adapter.get_publication("12345678"))
    body = json.loads(envelope.model_dump_json())

    assert "license_class" in body["provenance"]
    assert body["provenance"]["license_class"] is None
