# Clinical Intelligence Platform - MCP

Source integration layer for the Clinical Intelligence Platform (CIP): 16 domain
MCP servers that give the backend governed, cited access to clinical-trial,
literature, drug, safety, regulatory, biology, terminology, public-health,
provider and dataset sources.

Owner: Dharshini. Reviewer: Gopikasri.

## Status

MCP-0.2 scaffold and the MCP-1.2 shared HTTP client are merged on `dev`. The
MCP-1.3 provenance builder and MCP-1.4 S02 verification are on
`feat/MCP-1.3-literature-server`.
`servers/s02_literature/server.py` exposes only the `health` tool; PubMed
ESearch/EFetch and the v0.1 tools below are future work. Only the `s01`, `s03`
and `s08` `server.py` files remain empty placeholders.

`shared/http_client` provides an async `httpx` client with the contact
User-Agent, registry timeouts and retries, an HTTPS host/port egress allow-list,
typed errors and a per-host circuit breaker. `shared/provenance` provides a
raw-bytes SHA-256 hasher plus provenance and envelope builders (MCP-1.3). The
other seven `shared/` packages (`auth`, `cache`, `math_engine`, `pagination`,
`rate_limit`, `schemas`, `testing`) still contain interface-level placeholders
only (M22); `shared/telemetry/` is excluded from the POC. `registry/sources.yaml`,
`registry/credentials.yaml`, `scripts/probe_endpoints.py`, `tests/` and
`pyproject.toml` exist.
`scripts/probe_endpoints.py` validates registry configuration only and makes no
network requests. `--validate-only` exits with code 0 on success; without it the
script exits with code 3 because network probing is deferred. `scripts/build_docs.py`
is deferred and is not part of this scaffold. `manifests/` and the nightly live
probe are still future work. A GitHub Actions CI workflow
(`.github/workflows/ci.yml`) runs for pull requests and pushes to `dev` and
passed for PR #4; this branch has not been pushed.

See [PROGRESS.md](PROGRESS.md) and [HANDOFF.md](HANDOFF.md).

## v0.1 scope

A working PubMed slice first: server `s02_literature` with a small set of
task-shaped tools, the shared HTTP client, rate limiting, provenance envelope and
recorded fixtures. No breadth before this path works end to end.

Planned v0.1 tools: `search_pubmed`, `get_publication`, `get_fulltext`,
`convert_ids`, plus the iCite enrichment path. Each tool returns the universal
envelope with provenance, warnings and `partial`.

## Boundaries

- MCP servers own source adapters, source auth, rate limits, caching and
  normalisation to canonical schemas.
- They never call an LLM, never see the raw user prompt, never call each other
  and never persist tenant data.
- No raw HTTP passthrough tools. Tools are task-shaped and typed.
- All network access goes through `shared/http_client`; all secrets come from
  the environment or vault.
- Product documentation lives in the root `../docs/` (D14). This repository holds
  only code and operating files.

Full rules: [AGENTS.md](AGENTS.md), root `../AGENTS.md`, TRD section 1.1 and
section 7.

## Stack

Python 3.13.

- Runtime: official MCP SDK (FastMCP), Pydantic v2, PyYAML, HTTPX.
- Development: pytest, Ruff, Mypy.
- Deferred until the implementing phase: NumPy/SciPy/Statsmodels (derived
  tools) and respx (adapter tests). MCP-1.2 tests use `httpx.MockTransport`.
- Redis is excluded from the current POC scope.

## Target layout

```text
shared/
  auth/  cache/  http_client/  math_engine/  pagination/
  provenance/  rate_limit/  schemas/  telemetry/  testing/
servers/
  s01_trial_registry/ ... s16_productivity/
    server.py  tools/  adapters/  schemas/  manifest.yaml  DERIVED.md  tests/
manifests/
tests/contract/               # planned; contract tests currently live in servers/s02_literature/tests/
scripts/
  probe_endpoints.py
  build_docs.py
registry/
  sources.yaml
  credentials.yaml
  probe_results.json
pyproject.toml
```

See `../docs/01-approach.md` section 6 and `../docs/ARCHITECTURE.md` section 12.5.

## Quick start (after MCP-0.2)

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
Copy-Item .env.example .env
python scripts\probe_endpoints.py --validate-only --server s02_literature
python -m servers.s02_literature.server
```

Local transport is STDIO. P0 deployment runs the tools in-process inside the
backend (`CIP_MCP_TRANSPORT=inproc`); P1 uses streamable HTTP with mTLS.

## Documentation

- MCP approach and shared library: `../clinical-intelligence-project-tracker/docs/01-approach.md`, `09-shared-library.md`
- Source catalogue and API keys: `../clinical-intelligence-project-tracker/docs/03-base-urls-and-api-keys.md`
- Endpoint test results: `../clinical-intelligence-project-tracker/docs/04-endpoint-test-results.md`
- Server pages: `../clinical-intelligence-project-tracker/docs/servers/`
- Deployment profile: `../clinical-intelligence-project-tracker/docs/11-deployment-architecture.md`
- Architecture: `../docs/ARCHITECTURE.md`

Operating files: [AGENTS.md](AGENTS.md), [CLAUDE.md](CLAUDE.md),
[DEVELOPMENT.md](DEVELOPMENT.md), [PROGRESS.md](PROGRESS.md),
[DECISIONS.md](DECISIONS.md), [HANDOFF.md](HANDOFF.md).
