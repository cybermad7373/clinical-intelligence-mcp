"""Tests for scripts/probe_endpoints.py registry validation and CLI.

The script is not a package, so load it by path. Every test is offline: the
probe makes no network requests and this suite asserts that stays true.
"""

from __future__ import annotations

import importlib.util
import socket
import sys
from pathlib import Path
from typing import Any

import pytest

SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "probe_endpoints.py"


def _load_probe_module() -> Any:
    spec = importlib.util.spec_from_file_location("probe_endpoints", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # Register before execution: dataclasses with postponed annotations resolve
    # their types through sys.modules[cls.__module__].
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


probe = _load_probe_module()

ROW = """\
  - id: eutils
    server: s02_literature
    base_url: https://eutils.ncbi.nlm.nih.gov/entrez/eutils
    docs_url: https://www.ncbi.nlm.nih.gov/books/NBK25501/
    auth: key-optional
    what: PubMed and Entrez E-utilities
    probe: "GET https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?db=pubmed"
    tier: T1
    route: live-api
    rate_limit: "3 req/s without key; 10 req/s with key"
    cost: free
    status: pending
    last_verified_at: null
"""

VALID_REGISTRY = "sources:\n" + ROW


def _write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "sources.yaml"
    path.write_text(text, encoding="utf-8")
    return path


# --- Registry validation -------------------------------------------------


def test_valid_registry_loads() -> None:
    sources = probe.load_registry(probe.DEFAULT_REGISTRY_PATH)
    assert [source.id for source in sources] == ["eutils", "pmc_idconv"]
    assert {source.server for source in sources} == {"s02_literature"}
    assert {source.status for source in sources} == {"pending"}
    assert {source.probe.method for source in sources} == {"GET"}


def test_registry_eutils_probe_uses_tool_cip_and_omits_email() -> None:
    sources = probe.load_registry(probe.DEFAULT_REGISTRY_PATH)
    by_id = {source.id: source for source in sources}
    assert "eutils" in by_id
    url = by_id["eutils"].probe.url
    assert "tool=cip" in url
    assert "tool=cip-probe" not in url
    assert "email=" not in url
    assert "CIP_CONTACT_EMAIL" not in url


def test_missing_registry_file_raises(tmp_path: Path) -> None:
    with pytest.raises(probe.RegistryError):
        probe.load_registry(tmp_path / "absent.yaml")


def test_malformed_yaml_raises(tmp_path: Path) -> None:
    path = _write(tmp_path, "sources: [unterminated\n")
    with pytest.raises(probe.RegistryError):
        probe.load_registry(path)


def test_missing_required_field_raises(tmp_path: Path) -> None:
    text = VALID_REGISTRY.replace(
        "    base_url: https://eutils.ncbi.nlm.nih.gov/entrez/eutils\n", ""
    )
    path = _write(tmp_path, text)
    with pytest.raises(probe.RegistryError, match="base_url"):
        probe.load_registry(path)


def test_duplicate_ids_raise(tmp_path: Path) -> None:
    path = _write(tmp_path, VALID_REGISTRY + ROW)
    with pytest.raises(probe.RegistryError, match="duplicate id"):
        probe.load_registry(path)


def test_invalid_probe_command_raises(tmp_path: Path) -> None:
    text = VALID_REGISTRY.replace(
        'probe: "GET https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?db=pubmed"',
        'probe: "not-a-valid-probe"',
    )
    path = _write(tmp_path, text)
    with pytest.raises(probe.RegistryError, match="probe"):
        probe.load_registry(path)


# --- Selection -----------------------------------------------------------


def test_select_by_server() -> None:
    sources = probe.load_registry(probe.DEFAULT_REGISTRY_PATH)
    selected = probe.select_sources(sources, server="s02_literature", only=None)
    assert [source.id for source in selected] == ["eutils", "pmc_idconv"]


def test_select_by_only() -> None:
    sources = probe.load_registry(probe.DEFAULT_REGISTRY_PATH)
    selected = probe.select_sources(sources, server=None, only="eutils")
    assert [source.id for source in selected] == ["eutils"]


def test_select_unknown_server_raises() -> None:
    sources = probe.load_registry(probe.DEFAULT_REGISTRY_PATH)
    with pytest.raises(probe.RegistryError, match="available servers"):
        probe.select_sources(sources, server="nope", only=None)


def test_select_unknown_id_raises() -> None:
    sources = probe.load_registry(probe.DEFAULT_REGISTRY_PATH)
    with pytest.raises(probe.RegistryError, match="available ids"):
        probe.select_sources(sources, server=None, only="nope")


# --- CLI exit codes ------------------------------------------------------


def test_validate_only_server_exits_zero(capsys: pytest.CaptureFixture[str]) -> None:
    assert probe.main(["--validate-only", "--server", "s02_literature"]) == 0
    captured = capsys.readouterr()
    assert "Selected 2 source(s)" in captured.out
    assert "Registry validation succeeded" in captured.err


def test_validate_only_all_sources_exits_zero() -> None:
    assert probe.main(["--validate-only"]) == 0


def test_validate_only_only_exits_zero() -> None:
    assert probe.main(["--validate-only", "--only", "eutils"]) == 0


def test_validate_only_unknown_server_exits_two() -> None:
    assert probe.main(["--validate-only", "--server", "nope"]) == 2


def test_validate_only_unknown_id_exits_two() -> None:
    assert probe.main(["--validate-only", "--only", "nope"]) == 2


def test_validate_only_invalid_registry_exits_two(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _fail() -> list[object]:
        raise probe.RegistryError("bad registry")

    monkeypatch.setattr(probe, "load_registry", _fail)
    assert probe.main(["--validate-only"]) == 2


def test_default_invocation_still_exits_three() -> None:
    assert probe.main(["--server", "s02_literature"]) == 3


def test_default_no_args_still_exits_three() -> None:
    assert probe.main([]) == 3


# --- Deferral and no-network guarantees ----------------------------------


def test_validate_only_never_calls_run_probes(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[object] = []

    def _fake_run_probes(sources: object) -> int:
        calls.append(sources)
        return probe.EXIT_NOT_IMPLEMENTED

    monkeypatch.setattr(probe, "run_probes", _fake_run_probes)
    assert probe.main(["--validate-only"]) == 0
    assert calls == []


def test_validate_only_uses_no_sockets(monkeypatch: pytest.MonkeyPatch) -> None:
    def _no_socket(*args: object, **kwargs: object) -> None:
        raise AssertionError("network access attempted")

    monkeypatch.setattr(socket.socket, "connect", _no_socket)
    assert probe.main(["--validate-only"]) == 0


def test_validate_only_writes_no_results_file() -> None:
    assert probe.main(["--validate-only"]) == 0
    assert not (probe.REPO_ROOT / "registry" / "probe_results.json").exists()


# --- CLI surface ---------------------------------------------------------


def test_help_includes_validate_only() -> None:
    assert "--validate-only" in probe.build_parser().format_help()
