"""Load and validate source probes from registry/sources.yaml.

MCP-0.2 scope: validate the registry and print the probe plan for the sources
selected by --server / --only. This script makes no network requests, writes no
result file and never edits the registry.

Pass --validate-only to stop after validation and print_plan(), returning
EXIT_OK (0). Without the flag the script still returns EXIT_NOT_IMPLEMENTED (3)
because network probing is deferred.

Actual HTTP probing is deliberately not implemented yet. It must go through
shared.http_client, because AGENTS.md section 4 forbids adapters and scripts
from calling httpx directly. shared.http_client now provides the async client,
registry policy, retries and per-host breaker; implement run_probes() below when
network probing enters scope. The rest of the CLI is already in place.

Documented probe result categories (docs/04-endpoint-test-results.md):
    ok            answered correctly (HTTP 200 with the expected payload)
    auth-needed   401/403: key or login required, as expected
    rate-limited  429 on the anonymous pool
    blocked       host unreachable: DNS, proxy, egress policy or TLS error
    failed        unexpected failure: 5xx after retries, 404, malformed body

The EXIT_* codes are proposed conventions; none of them is documented.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlparse

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REGISTRY_PATH = REPO_ROOT / "registry" / "sources.yaml"

# Documented result categories. The labels are the evidence markers used by
# docs/04-endpoint-test-results.md.
VERDICT_OK = "ok"
VERDICT_AUTH_NEEDED = "auth-needed"
VERDICT_RATE_LIMITED = "rate-limited"
VERDICT_BLOCKED = "blocked"
VERDICT_FAILED = "failed"

VERDICT_LABELS = {
    VERDICT_OK: "answered correctly",
    VERDICT_AUTH_NEEDED: "401/403: key or login needed",
    VERDICT_RATE_LIMITED: "429: rate-limited on the anonymous pool",
    VERDICT_BLOCKED: "unreachable: proxy, egress policy or TLS",
    VERDICT_FAILED: "unexpected failure",
}

# Proposed exit codes. 0 and 1 describe a future real probe run; 2 covers usage
# and registry errors; 3 makes it impossible for MCP-0.2 to look like a green
# probe when no request was sent.
EXIT_OK = 0
EXIT_PROBE_FAILED = 1
EXIT_USAGE = 2
EXIT_NOT_IMPLEMENTED = 3

# Field order from AGENTS.md section 6. Values are documented in
# docs/03-base-urls-and-api-keys.md and docs/04-endpoint-test-results.md.
REQUIRED_SOURCE_FIELDS = (
    "id",
    "server",
    "base_url",
    "docs_url",
    "auth",
    "what",
    "probe",
    "tier",
    "route",
    "rate_limit",
    "cost",
    "status",
    "last_verified_at",
)

# Documented vocabularies. `route` has no closed vocabulary, so it is only
# checked for presence.
AUTH_CLASSES = frozenset(
    {
        "none",
        "key-optional",
        "key-required",
        "oauth2-client-credentials",
        "user-delegated-oauth",
        "licence",
        "customer",
    }
)
TIERS = frozenset({"T1", "T2", "T3", "T4", "X"})
COSTS = frozenset({"free", "paid"})
SUPPORTED_METHODS = frozenset({"GET"})


class RegistryError(Exception):
    """Raised when the registry cannot be read, parsed or validated."""


@dataclass(frozen=True)
class ProbeRequest:
    """A probe command parsed from the registry ``probe`` field."""

    method: str
    url: str
    raw: str


@dataclass(frozen=True)
class Source:
    """A validated row from registry/sources.yaml."""

    id: str
    server: str
    base_url: str
    docs_url: str
    auth: str
    what: str
    probe: ProbeRequest
    tier: str
    route: str
    rate_limit: str
    cost: str
    status: str
    last_verified_at: str | None


def _string_field(
    row: Mapping[str, object], field: str, label: str, errors: list[str]
) -> str:
    if field not in row:
        # Missing fields are reported once by _validate_source.
        return ""
    value = row[field]
    if not isinstance(value, str) or not value.strip():
        errors.append(f"{label}: field '{field}' must be a non-empty string")
        return ""
    return value.strip()


def _validate_url(value: str, field: str, label: str, errors: list[str]) -> None:
    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        errors.append(f"{label}: field '{field}' must be an absolute http(s) URL")


def _parse_probe(raw: str, label: str, errors: list[str]) -> ProbeRequest | None:
    parts = raw.split(maxsplit=1)
    if len(parts) != 2:
        errors.append(f"{label}: field 'probe' must be 'METHOD URL'; got {raw!r}")
        return None

    method = parts[0].upper()
    url = parts[1].strip()
    if method not in SUPPORTED_METHODS:
        supported = ", ".join(sorted(SUPPORTED_METHODS))
        errors.append(f"{label}: probe method {method!r} is not supported; use {supported}")
    _validate_url(url, "probe URL", label, errors)
    return ProbeRequest(method=method, url=url, raw=raw)


def _validate_source(row: object, index: int) -> Source:
    if not isinstance(row, Mapping):
        raise RegistryError(f"sources[{index}]: expected a mapping, got {type(row).__name__}")

    errors: list[str] = []
    label = f"sources[{index}]"
    missing = [field for field in REQUIRED_SOURCE_FIELDS if field not in row]
    if missing:
        errors.append(f"{label}: missing required field(s): {', '.join(missing)}")

    source_id = _string_field(row, "id", label, errors)
    if source_id:
        label = f"sources[{index}] ({source_id})"

    server = _string_field(row, "server", label, errors)
    base_url = _string_field(row, "base_url", label, errors)
    docs_url = _string_field(row, "docs_url", label, errors)
    auth = _string_field(row, "auth", label, errors)
    what = _string_field(row, "what", label, errors)
    tier = _string_field(row, "tier", label, errors)
    route = _string_field(row, "route", label, errors)
    rate_limit = _string_field(row, "rate_limit", label, errors)
    cost = _string_field(row, "cost", label, errors)
    status = _string_field(row, "status", label, errors)

    if base_url:
        _validate_url(base_url, "base_url", label, errors)
    if docs_url:
        _validate_url(docs_url, "docs_url", label, errors)

    probe: ProbeRequest | None = None
    raw_probe = row.get("probe")
    if "probe" in row:
        if not isinstance(raw_probe, str) or not raw_probe.strip():
            errors.append(f"{label}: field 'probe' must be a non-empty 'METHOD URL' string")
        else:
            probe = _parse_probe(raw_probe.strip(), label, errors)

    if auth and auth not in AUTH_CLASSES:
        allowed = ", ".join(sorted(AUTH_CLASSES))
        errors.append(f"{label}: field 'auth' must be one of [{allowed}]; got {auth!r}")
    if tier and tier not in TIERS:
        allowed = ", ".join(sorted(TIERS))
        errors.append(f"{label}: field 'tier' must be one of [{allowed}]; got {tier!r}")
    if cost and cost not in COSTS:
        allowed = ", ".join(sorted(COSTS))
        errors.append(f"{label}: field 'cost' must be one of [{allowed}]; got {cost!r}")

    last_verified_at = row.get("last_verified_at")
    last_verified: str | None = None
    if last_verified_at is not None:
        if isinstance(last_verified_at, datetime):
            last_verified = last_verified_at.isoformat()
        elif isinstance(last_verified_at, date):
            last_verified = last_verified_at.isoformat()
        elif isinstance(last_verified_at, str) and last_verified_at.strip():
            last_verified = last_verified_at.strip()
        else:
            errors.append(
                f"{label}: field 'last_verified_at' must be null or a non-empty ISO-8601 string"
            )

    if errors:
        raise RegistryError("\n".join(errors))

    # Every value above is non-empty here; errors would have raised otherwise.
    assert probe is not None
    return Source(
        id=source_id,
        server=server,
        base_url=base_url,
        docs_url=docs_url,
        auth=auth,
        what=what,
        probe=probe,
        tier=tier,
        route=route,
        rate_limit=rate_limit,
        cost=cost,
        status=status,
        last_verified_at=last_verified,
    )


def load_registry(path: Path = DEFAULT_REGISTRY_PATH) -> list[Source]:
    """Read and validate every row in registry/sources.yaml."""
    if not path.is_file():
        raise RegistryError(f"registry file not found: {path}")

    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise RegistryError(f"cannot read registry file {path}: {exc}") from exc

    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise RegistryError(f"invalid YAML in {path}: {exc}") from exc

    if not isinstance(data, Mapping):
        raise RegistryError(f"{path}: top level must be a mapping with a 'sources' key")

    rows = data.get("sources")
    if not isinstance(rows, list) or not rows:
        raise RegistryError(f"{path}: 'sources' must be a non-empty list")

    sources = [_validate_source(row, index) for index, row in enumerate(rows)]

    seen: dict[str, int] = {}
    for index, source in enumerate(sources):
        if source.id in seen:
            first = seen[source.id]
            raise RegistryError(
                f"sources[{index}]: duplicate id {source.id!r}; already defined at sources[{first}]"
            )
        seen[source.id] = index

    return sources


def select_sources(
    sources: Sequence[Source], server: str | None, only: str | None
) -> list[Source]:
    """Filter sources by server name and/or source id."""
    selected = list(sources)

    if server is not None:
        selected = [source for source in selected if source.server == server]
        if not selected:
            available_servers = ", ".join(sorted({source.server for source in sources}))
            raise RegistryError(
                f"no sources for --server {server!r}; available servers: {available_servers}"
            )

    if only is not None:
        available_ids = sorted(source.id for source in selected)
        selected = [source for source in selected if source.id == only]
        if not selected:
            raise RegistryError(
                f"no source with --only {only!r}; available ids: "
                f"{', '.join(available_ids) or '(none)'}"
            )

    return selected


def print_plan(sources: Sequence[Source]) -> None:
    """Print the selected rows and their configured probes."""
    id_width = max(len(source.id) for source in sources)
    server_width = max(len(source.server) for source in sources)
    status_width = max(len(source.status) for source in sources)
    auth_width = max(len(source.auth) for source in sources)

    print(f"Selected {len(sources)} source(s) from the registry:")
    print()
    print(
        f"  {'id':<{id_width}}  {'server':<{server_width}}  "
        f"{'status':<{status_width}}  {'auth':<{auth_width}}  probe"
    )
    for source in sources:
        print(
            f"  {source.id:<{id_width}}  {source.server:<{server_width}}  "
            f"{source.status:<{status_width}}  {source.auth:<{auth_width}}  "
            f"{source.probe.method} {source.probe.url}"
        )
    print()
    print("Registry status is informational; this run does not update sources.yaml.")


def run_probes(sources: Sequence[Source]) -> int:
    """Execute the selected probes and return an EXIT_* code.

    MCP-0.2 does not implement network probing. AGENTS.md section 4 requires
    every request to go through shared.http_client, which currently exposes no
    interface (shared/http_client/__init__.py is a docstring only). Do not add
    httpx calls here; implement this function once that module defines its API,
    then classify each response into one of the VERDICT_* categories.
    """
    sys.stdout.flush()
    if sources:
        print(
            "Probe execution is not implemented in MCP-0.2: no network requests "
            "were made and registry/probe_results.json was not written.",
            file=sys.stderr,
        )
        print(
            "Next step: implement run_probes() using shared.http_client.",
            file=sys.stderr,
        )
    return EXIT_NOT_IMPLEMENTED


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="probe_endpoints.py",
        description=(
            "Validate registry/sources.yaml and print the probe plan. "
            "MCP-0.2 makes no network requests."
        ),
        epilog=(
            "examples:\n"
            "  python scripts/probe_endpoints.py --validate-only\n"
            "  python scripts/probe_endpoints.py --validate-only --server s02_literature\n"
            "  python scripts/probe_endpoints.py --server s02_literature\n"
            "\n"
            "--validate-only exits 0 when validation succeeds; without it the\n"
            "script exits 3 because network probing is deferred.\n"
            "--server and --only combine when both are given.\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--server",
        metavar="SERVER",
        help="select rows whose 'server' field matches SERVER",
    )
    parser.add_argument(
        "--only",
        metavar="SOURCE_ID",
        help="select the row whose 'id' field matches SOURCE_ID",
    )
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help=(
            "validate the registry and selected rows, then exit 0; "
            "makes no network requests"
        ),
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        sources = load_registry()
        selected = select_sources(sources, server=args.server, only=args.only)
    except RegistryError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_USAGE

    print_plan(selected)
    if args.validate_only:
        print(
            "Registry validation succeeded; no network requests were made.",
            file=sys.stderr,
        )
        return EXIT_OK
    return run_probes(selected)


if __name__ == "__main__":
    raise SystemExit(main())
