# Clinical Intelligence Platform - MCP

Source integration layer for the Clinical Intelligence Platform (CIP): 16 domain
MCP servers that give the backend governed, cited access to clinical-trial,
literature, drug, safety, regulatory, biology, terminology, public-health,
provider and dataset sources.

Owner: Dharshini. Reviewer: Gopikasri.

## Status

S0 scaffold started. The `dev` branch has the structure merge (PR #1).
`requirements.txt` and `servers/s01|s02|s03|s08/server.py` are still empty
placeholders. There is no `shared/`, `registry/`, `manifests/`, `scripts/`,
`tests/` or `pyproject.toml` yet, and no runnable code. MCP-0.2 completes the
layout.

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

Python 3.12, official MCP SDK (FastMCP), HTTPX, Pydantic v2, PyYAML, Redis,
SciPy/NumPy/Statsmodels, pytest, respx, ruff, mypy.

## Target layout

```text
shared/
  auth/  cache/  http_client/  math_engine/  pagination/
  provenance/  rate_limit/  schemas/  telemetry/  testing/
servers/
  s01_trial_registry/ ... s16_productivity/
    server.py  tools/  adapters/  schemas/  manifest.yaml  DERIVED.md  tests/
manifests/
tests/contract/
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
python scripts\probe_endpoints.py --server s02_literature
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
