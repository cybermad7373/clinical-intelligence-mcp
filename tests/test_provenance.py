"""Offline unit tests for the MCP-1.3 provenance builders and payload hasher.

Covers the raw-bytes SHA-256 hasher, provenance construction, the universal
envelope, missing-metadata handling and the declared protocols. No network
calls and no cloud services are used.
"""

from __future__ import annotations

import hashlib

import pytest

from shared.provenance import (
    NOT_REPORTED,
    DefaultEnvelopeBuilder,
    DefaultProvenanceBuilder,
    Derivation,
    EnvelopeBuilder,
    PayloadHasher,
    Provenance,
    ProvenanceBuilder,
    Sha256PayloadHasher,
    sha256_hex,
    sha256_parts,
)

SHA256_EMPTY = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
SHA256_ABC = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
SHA256_PARTS_ABC = "c3494ca1a2cf8eeb8a11ded316fb55b83c3bbbedb6313cd50415251e5d09e12f"
SHA256_PARTS_A_BC = "3fafa1cf2f19a7c1129beb20cf0983f73a489a221fc0dd2f16d1be292d089205"
SHA256_PARTS_AB_C = "601d5476e2ccfe2c87a2bba7a322659734a05749d5b5aa781f513e4912db0d5f"


class _StubHasher:
    """Records the payload it receives and returns a fixed digest."""

    def __init__(self, digest: str = "stub-digest") -> None:
        self.digest = digest
        self.seen: list[bytes] = []

    def sha256(self, payload: bytes) -> str:
        self.seen.append(payload)
        return self.digest


def _provenance() -> Provenance:
    return Provenance(
        source_name="eutils",
        source_record_id="12345",
        source_url="https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi",
        retrieved_at="2026-12-12T00:00:00Z",
        source_updated_at=None,
        license_class="public-domain",
        payload_sha256="0" * 64,
    )


def _derivation() -> Derivation:
    return Derivation()


# --- hashing ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        (b"", SHA256_EMPTY),
        (b"abc", SHA256_ABC),
    ],
)
def test_sha256_hex_matches_known_vectors(payload: bytes, expected: str) -> None:
    assert sha256_hex(payload) == expected


def test_sha256_hex_returns_lowercase_64_character_hex() -> None:
    digest = sha256_hex(b"anything")

    assert len(digest) == 64
    assert digest == digest.lower()
    assert set(digest) <= set("0123456789abcdef")


def test_sha256_hex_hashes_raw_bytes_without_canonicalisation() -> None:
    utf8 = "caf\u00e9".encode()
    utf16 = "caf\u00e9".encode("utf-16-le")

    assert sha256_hex(utf8) == hashlib.sha256(utf8).hexdigest()
    assert sha256_hex(utf16) == hashlib.sha256(utf16).hexdigest()
    assert sha256_hex(utf8) != sha256_hex(utf16)


def test_sha256_hex_handles_binary_and_is_deterministic() -> None:
    payload = bytes(range(256))

    assert sha256_hex(payload) == hashlib.sha256(payload).hexdigest()
    assert sha256_hex(payload) == sha256_hex(payload)


def test_sha256_hex_changes_when_payload_changes() -> None:
    assert sha256_hex(b"asthma") != sha256_hex(b"asthma ")


def test_sha256_payload_hasher_delegates_to_helper() -> None:
    assert Sha256PayloadHasher().sha256(b"abc") == SHA256_ABC


@pytest.mark.parametrize(
    ("parts", "expected"),
    [
        ((), SHA256_EMPTY),
        ((b"abc",), SHA256_PARTS_ABC),
        ((b"a", b"bc"), SHA256_PARTS_A_BC),
        ((b"ab", b"c"), SHA256_PARTS_AB_C),
    ],
)
def test_sha256_parts_matches_reference_vectors(
    parts: tuple[bytes, ...], expected: str
) -> None:
    assert sha256_parts(*parts) == expected


def test_sha256_parts_frames_each_part_with_its_length() -> None:
    first, second = b"esearch", b"esummary"
    framed = (
        len(first).to_bytes(8, "big")
        + first
        + len(second).to_bytes(8, "big")
        + second
    )

    assert sha256_parts(first, second) == hashlib.sha256(framed).hexdigest()


def test_sha256_parts_is_order_sensitive_and_differs_from_plain_hash() -> None:
    assert sha256_parts(b"a", b"bc") != sha256_parts(b"bc", b"a")
    assert sha256_parts(b"abc") != sha256_hex(b"abc")


# --- provenance builder ----------------------------------------------------


def test_provenance_builder_populates_fields_and_hashes_payload() -> None:
    payload = b'{"esearchresult": {"count": "1"}}'

    provenance = DefaultProvenanceBuilder().build(
        source_name="eutils",
        source_record_id="12345",
        source_url="https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi",
        retrieved_at="2026-12-12T00:00:00Z",
        source_updated_at="2026-12-11T00:00:00Z",
        license_class="public-domain",
        payload=payload,
    )

    assert isinstance(provenance, Provenance)
    assert provenance.source_name == "eutils"
    assert provenance.source_record_id == "12345"
    assert provenance.source_url.endswith("/esummary.fcgi")
    assert provenance.retrieved_at == "2026-12-12T00:00:00Z"
    assert provenance.source_updated_at == "2026-12-11T00:00:00Z"
    assert provenance.license_class == "public-domain"
    assert provenance.payload_sha256 == hashlib.sha256(payload).hexdigest()


def test_provenance_builder_hashes_an_empty_payload() -> None:
    provenance = DefaultProvenanceBuilder().build(
        source_name="eutils",
        source_record_id="1",
        source_url="https://example.test/1",
        retrieved_at="2026-12-12T00:00:00Z",
        source_updated_at=None,
        license_class="public-domain",
        payload=b"",
    )

    assert provenance.payload_sha256 == SHA256_EMPTY


@pytest.mark.parametrize("blank", ["", " ", "   ", "\t\n"])
def test_provenance_builder_blank_required_metadata_becomes_not_reported(
    blank: str,
) -> None:
    provenance = DefaultProvenanceBuilder().build(
        source_name=blank,
        source_record_id=blank,
        source_url=blank,
        retrieved_at=blank,
        source_updated_at="2026-12-11T00:00:00Z",
        license_class=blank,
        payload=b"payload",
    )

    assert provenance.source_name == NOT_REPORTED
    assert provenance.source_record_id == NOT_REPORTED
    assert provenance.source_url == NOT_REPORTED
    assert provenance.retrieved_at == NOT_REPORTED
    assert provenance.license_class == NOT_REPORTED
    assert provenance.source_updated_at == "2026-12-11T00:00:00Z"


def test_provenance_builder_preserves_none_source_updated_at() -> None:
    provenance = DefaultProvenanceBuilder().build(
        source_name="eutils",
        source_record_id="1",
        source_url="https://example.test/1",
        retrieved_at="2026-12-12T00:00:00Z",
        source_updated_at=None,
        license_class="public-domain",
        payload=b"payload",
    )

    assert provenance.source_updated_at is None


def test_provenance_builder_preserves_none_license_class() -> None:
    provenance = DefaultProvenanceBuilder().build(
        source_name="eutils",
        source_record_id="1",
        source_url="https://example.test/1",
        retrieved_at="2026-12-12T00:00:00Z",
        source_updated_at=None,
        license_class=None,
        payload=b"payload",
    )

    assert provenance.license_class is None


def test_provenance_dataclass_accepts_a_null_license_class() -> None:
    provenance = Provenance(
        source_name="eutils",
        source_record_id="1",
        source_url="https://example.test/1",
        retrieved_at="2026-12-12T00:00:00Z",
        source_updated_at=None,
        license_class=None,
        payload_sha256="0" * 64,
    )

    assert provenance.license_class is None


def test_provenance_builder_blank_source_updated_at_becomes_not_reported() -> None:
    provenance = DefaultProvenanceBuilder().build(
        source_name="eutils",
        source_record_id="1",
        source_url="https://example.test/1",
        retrieved_at="2026-12-12T00:00:00Z",
        source_updated_at="   ",
        license_class="public-domain",
        payload=b"payload",
    )

    assert provenance.source_updated_at == NOT_REPORTED


def test_provenance_builder_preserves_non_blank_values_verbatim() -> None:
    provenance = DefaultProvenanceBuilder().build(
        source_name="  eutils  ",
        source_record_id=" 1 ",
        source_url=" https://example.test/1 ",
        retrieved_at=" 2026-12-12T00:00:00Z ",
        source_updated_at=" 2026-12-11T00:00:00Z ",
        license_class=" public-domain ",
        payload=b"payload",
    )

    assert provenance.source_name == "  eutils  "
    assert provenance.source_record_id == " 1 "
    assert provenance.source_url == " https://example.test/1 "
    assert provenance.retrieved_at == " 2026-12-12T00:00:00Z "
    assert provenance.source_updated_at == " 2026-12-11T00:00:00Z "
    assert provenance.license_class == " public-domain "


def test_provenance_builder_uses_an_injected_hasher() -> None:
    hasher = _StubHasher()

    provenance = DefaultProvenanceBuilder(hasher=hasher).build(
        source_name="eutils",
        source_record_id="1",
        source_url="https://example.test/1",
        retrieved_at="2026-12-12T00:00:00Z",
        source_updated_at=None,
        license_class="public-domain",
        payload=b"raw upstream bytes",
    )

    assert provenance.payload_sha256 == "stub-digest"
    assert hasher.seen == [b"raw upstream bytes"]


def test_provenance_builder_is_deterministic() -> None:
    arguments = dict(
        source_name="eutils",
        source_record_id="1",
        source_url="https://example.test/1",
        retrieved_at="2026-12-12T00:00:00Z",
        source_updated_at=None,
        license_class="public-domain",
        payload=b"same payload",
    )

    builder = DefaultProvenanceBuilder()

    assert builder.build(**arguments) == builder.build(**arguments)


# --- envelope builder ------------------------------------------------------


def test_envelope_builder_assembles_all_sections() -> None:
    provenance = _provenance()
    derivation = _derivation()

    envelope = DefaultEnvelopeBuilder().build(
        data={"pmid": "12345"},
        provenance=provenance,
        derivation=derivation,
        warnings=["partial upstream response"],
        partial=True,
    )

    assert set(envelope) == {"data", "provenance", "derivation", "warnings", "partial"}
    assert envelope["data"] == {"pmid": "12345"}
    assert envelope["provenance"] is provenance
    assert envelope["derivation"] is derivation
    assert envelope["warnings"] == ["partial upstream response"]
    assert envelope["partial"] is True


def test_envelope_builder_defaults_to_no_warnings_and_not_partial() -> None:
    envelope = DefaultEnvelopeBuilder().build(
        data={},
        provenance=_provenance(),
        derivation=_derivation(),
    )

    assert envelope["warnings"] == []
    assert envelope["partial"] is False


def test_envelope_builder_copies_warnings() -> None:
    warnings = ["first"]

    envelope = DefaultEnvelopeBuilder().build(
        data={},
        provenance=_provenance(),
        derivation=_derivation(),
        warnings=warnings,
    )
    warnings.append("second")

    assert envelope["warnings"] == ["first"]
    assert envelope["warnings"] is not warnings


def test_envelope_builder_accepts_an_empty_warning_sequence() -> None:
    envelope = DefaultEnvelopeBuilder().build(
        data=None,
        provenance=_provenance(),
        derivation=_derivation(),
        warnings=(),
    )

    assert envelope["data"] is None
    assert envelope["warnings"] == []


# --- protocols -------------------------------------------------------------


def test_concrete_implementations_satisfy_the_ports() -> None:
    assert isinstance(Sha256PayloadHasher(), PayloadHasher)
    assert isinstance(DefaultProvenanceBuilder(), ProvenanceBuilder)
    assert isinstance(DefaultEnvelopeBuilder(), EnvelopeBuilder)
