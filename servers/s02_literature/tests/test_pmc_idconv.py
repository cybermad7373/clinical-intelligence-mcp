"""Offline adapter tests for the MCP-2.3 PMC ID Converter slice.

Every HTTP request goes through ``httpx.MockTransport`` and the shared
``HttpxHttpClient``; the rate limiter is a recording stub. No test makes a live
NCBI request, reads credentials, accesses .env or mutates the registry.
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

from servers.s02_literature.adapters.pmc_idconv import (
    MAX_CONVERT_IDS,
    PmcIdConverterAdapter,
)
from servers.s02_literature.schemas import ConvertIdsEnvelope, IdMapping
from shared.http_client import (
    CircuitBreakerRegistry,
    HostAllowList,
    HttpError,
    HttpxHttpClient,
    RetryPolicy,
    SourceHttpPolicy,
)
from shared.provenance import NOT_REPORTED, sha256_hex
from shared.rate_limit import ANONYMOUS_TIER, KeyTier

FIXTURES = Path(__file__).parent / "fixtures"
BASE = "https://pmc.ncbi.nlm.nih.gov/tools/idconv/api/v1/articles/"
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
    """Maps pmc_idconv onto the shared anonymous NCBI bucket."""

    def key_for(self, source_id: str, *, tier: str = ANONYMOUS_TIER) -> KeyTier:
        return KeyTier("ncbi", tier)


def _run(coro: Any) -> Any:
    return asyncio.run(coro)


def _fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def _params(request: httpx.Request) -> dict[str, str]:
    return dict(request.url.params)


def _adapter(handler: Handler) -> tuple[PmcIdConverterAdapter, RecordingLimiter]:
    limiter = RecordingLimiter()
    http = HttpxHttpClient(
        policy=SourceHttpPolicy(
            source_id="pmc_idconv",
            base_url=BASE,
            retry=RetryPolicy(max_attempts=1),
        ),
        contact_email=CONTACT,
        allow_list=HostAllowList([BASE]),
        breaker=CircuitBreakerRegistry(),
        transport=httpx.MockTransport(handler),
    )
    adapter = PmcIdConverterAdapter(
        http=http,
        rate_limiter=limiter,
        rate_keys=StubRateKeys(),
        contact_email=CONTACT,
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


def test_convert_ids_single_pmcid_success() -> None:
    payload = _fixture("idconv_success.json")
    handler, requests = _transport(payload)
    adapter, limiter = _adapter(handler)

    envelope = _run(adapter.convert_ids("PMC7611378", idtype="pmcid"))

    assert isinstance(envelope, ConvertIdsEnvelope)
    assert [request.url.path for request in requests] == [
        "/tools/idconv/api/v1/articles/"
    ]
    params = _params(requests[0])
    assert params["ids"] == "PMC7611378"
    assert params["idtype"] == "pmcid"
    assert params["format"] == "json"
    assert params["tool"] == "cip"
    assert params["email"] == CONTACT
    assert "api_key" not in params

    data = envelope.data
    assert data.requested_ids == ["PMC7611378"]
    assert data.idtype == "pmcid"
    assert len(data.mappings) == 1
    mapping = data.mappings[0]
    assert mapping.requested_id == "PMC7611378"
    assert mapping.pmid == "27102758"
    assert mapping.pmcid == "PMC7611378"
    assert mapping.doi == "10.1136/archdischild-2015-309789"
    assert mapping.mid == NOT_REPORTED

    assert envelope.warnings == []
    assert envelope.partial is False
    assert envelope.derivation.method is None
    assert limiter.calls == [KeyTier("ncbi", ANONYMOUS_TIER)]

    provenance = envelope.provenance
    assert provenance.source_name == "PMC ID Converter"
    assert provenance.source_record_id == "PMC7611378"
    assert provenance.source_url == "https://pmc.ncbi.nlm.nih.gov/articles/PMC7611378/"
    assert provenance.retrieved_at == FIXED_RETRIEVED_AT
    assert provenance.source_updated_at == "2026-12-13 11:59:00"
    assert provenance.license_class is None
    assert provenance.payload_sha256 == sha256_hex(payload)

    serialized = provenance.model_dump_json()
    assert CONTACT not in serialized
    assert "echo" not in serialized
    assert "api_key" not in serialized


def test_convert_ids_batch_trims_dedupes_and_preserves_caller_order() -> None:
    handler, requests = _transport(_fixture("idconv_batch.json"))
    adapter, limiter = _adapter(handler)

    envelope = _run(
        adapter.convert_ids(
            ["12345678", " 87654321 ", "12345678", "99999999"]
        )
    )

    params = _params(requests[0])
    assert params["ids"] == "12345678,87654321,99999999"
    assert "idtype" not in params
    assert len(requests) == 1
    assert limiter.calls == [KeyTier("ncbi", ANONYMOUS_TIER)]

    assert envelope.data.requested_ids == ["12345678", "87654321", "99999999"]
    assert [item.requested_id for item in envelope.data.mappings] == [
        "12345678",
        "87654321",
        "99999999",
    ]
    assert [item.pmcid for item in envelope.data.mappings] == [
        "PMC1111111",
        "PMC2222222",
        "PMC3333333",
    ]
    assert envelope.partial is False
    assert envelope.warnings == []


def test_convert_ids_accepts_numeric_pmcid_with_explicit_idtype() -> None:
    payload = _fixture("idconv_success.json")
    handler, requests = _transport(payload)
    adapter, _ = _adapter(handler)

    envelope = _run(adapter.convert_ids("7611378", idtype="pmcid"))

    params = _params(requests[0])
    assert params["ids"] == "7611378"
    assert params["idtype"] == "pmcid"
    assert envelope.data.mappings[0].requested_id == "7611378"
    assert envelope.data.mappings[0].pmid == "27102758"
    assert envelope.partial is False


@pytest.mark.parametrize(
    ("value", "idtype", "expected_pmcid"),
    [
        ("10.1136/archdischild-2015-309789", "doi", "PMC7611378"),
        ("NIHMS236863", "mid", "PMC5555555"),
    ],
)
def test_convert_ids_supports_explicit_doi_and_mid(
    value: str, idtype: str, expected_pmcid: str
) -> None:
    handler, requests = _transport(_fixture("idconv_doi_mid.json"))
    adapter, _ = _adapter(handler)

    envelope = _run(adapter.convert_ids(value, idtype=idtype))

    assert _params(requests[0])["idtype"] == idtype
    assert envelope.data.mappings[0].pmcid == expected_pmcid
    assert envelope.partial is False
    assert envelope.warnings == []


def test_convert_ids_partial_marks_missing_id_and_keeps_returned_mapping() -> None:
    handler, _ = _transport(_fixture("idconv_partial.json"))
    adapter, _ = _adapter(handler)

    envelope = _run(adapter.convert_ids(["12345678", "87654321"]))

    assert envelope.partial is True
    assert envelope.warnings == ["PMC ID Converter omitted ID(s): 87654321"]
    assert [item.requested_id for item in envelope.data.mappings] == [
        "12345678",
        "87654321",
    ]
    assert envelope.data.mappings[0].pmcid == "PMC1111111"
    missing = envelope.data.mappings[1]
    assert missing.pmid == NOT_REPORTED
    assert missing.pmcid == NOT_REPORTED
    assert missing.doi == NOT_REPORTED
    assert missing.mid == NOT_REPORTED


def test_convert_ids_fully_unmapped_returns_not_reported_mappings() -> None:
    handler, _ = _transport(_fixture("idconv_unmapped.json"))
    adapter, _ = _adapter(handler)

    envelope = _run(adapter.convert_ids("12345678"))

    assert envelope.partial is True
    assert envelope.warnings == ["PMC ID Converter omitted ID(s): 12345678"]
    assert envelope.data.mappings == [
        IdMapping(
            requested_id="12345678",
            pmid=NOT_REPORTED,
            pmcid=NOT_REPORTED,
            doi=NOT_REPORTED,
            mid=NOT_REPORTED,
        )
    ]


def test_convert_ids_propagates_upstream_warnings_without_partial() -> None:
    handler, _ = _transport(_fixture("idconv_warnings.json"))
    adapter, _ = _adapter(handler)

    envelope = _run(adapter.convert_ids("12345678"))

    assert envelope.warnings == ["PMC ID Converter warning: ID 12345678 is not in PMC"]
    assert envelope.partial is False


def test_convert_ids_warns_about_non_live_record() -> None:
    handler, _ = _transport(_fixture("idconv_embargo.json"))
    adapter, _ = _adapter(handler)

    envelope = _run(adapter.convert_ids("12345678"))

    assert envelope.warnings == [
        "PMC ID Converter reported a non-live record for ID 12345678"
    ]
    assert envelope.partial is False
    assert envelope.data.mappings[0].pmcid == "PMC1111111"


def test_convert_ids_status_error_maps_invalid_input() -> None:
    handler, requests = _transport(_fixture("idconv_status_error.json"))
    adapter, _ = _adapter(handler)

    with pytest.raises(HttpError) as error:
        _run(adapter.convert_ids("12345678"))

    assert error.value.kind == "InvalidInput"
    assert "invalid ids requested" in str(error.value)
    assert len(requests) == 1


@pytest.mark.parametrize("payload", [b"{not json", b"[]"])
def test_convert_ids_unreadable_payload_maps_source_unavailable(payload: bytes) -> None:
    handler, _ = _transport(payload)
    adapter, _ = _adapter(handler)

    with pytest.raises(HttpError) as error:
        _run(adapter.convert_ids("12345678"))

    assert error.value.kind == "SourceUnavailable"


def test_convert_ids_http_error_maps_typed_error() -> None:
    handler, _ = _transport(httpx.Response(503, content=b"down"))
    adapter, _ = _adapter(handler)

    with pytest.raises(HttpError) as error:
        _run(adapter.convert_ids("12345678"))

    assert error.value.kind == "SourceUnavailable"
    assert error.value.status_code == 503


@pytest.mark.parametrize(
    ("ids", "idtype"),
    [
        ("", "auto"),
        ("   ", "auto"),
        ([], "auto"),
        (["", "12345678"], "auto"),
        (["12345678", "PMC7611378"], "auto"),
        ("123\n45678", "auto"),
        ("not-an-id", "auto"),
        ("12345678", "doi"),
        ("10.1000/example", "pmid"),
        ("12345678", "unknown"),
    ],
)
def test_convert_ids_rejects_invalid_input_without_http_or_rate_call(
    ids: Any, idtype: str
) -> None:
    handler, requests = _transport(_fixture("idconv_success.json"))
    adapter, limiter = _adapter(handler)

    with pytest.raises(HttpError) as error:
        _run(adapter.convert_ids(ids, idtype=idtype))

    assert error.value.kind == "InvalidInput"
    assert requests == []
    assert limiter.calls == []


def test_convert_ids_rejects_over_limit_without_http_or_rate_call() -> None:
    handler, requests = _transport(_fixture("idconv_success.json"))
    adapter, limiter = _adapter(handler)
    ids = [str(value) for value in range(1, MAX_CONVERT_IDS + 2)]

    with pytest.raises(HttpError) as error:
        _run(adapter.convert_ids(ids))

    assert error.value.kind == "InvalidInput"
    assert str(MAX_CONVERT_IDS) in str(error.value)
    assert requests == []
    assert limiter.calls == []


def test_convert_ids_envelope_serializes_license_class_as_json_null() -> None:
    handler, _ = _transport(_fixture("idconv_success.json"))
    adapter, _ = _adapter(handler)

    envelope = _run(adapter.convert_ids("PMC7611378", idtype="pmcid"))
    body = json.loads(envelope.model_dump_json())

    assert "license_class" in body["provenance"]
    assert body["provenance"]["license_class"] is None
