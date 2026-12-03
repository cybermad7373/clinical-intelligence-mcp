# DEVELOPMENT.md - clinical-intelligence-mcp

Local setup and workflow for the MCP repository. Read `AGENTS.md` first.

Last updated: 2026-12-04

## 1. Current state

The structure merge (PR #1) introduced placeholder files. `requirements.txt` and
`servers/s01|s02|s03|s08/server.py` are still empty. There is no working code,
`shared/`, `registry/`, `manifests/`, `scripts/`, `tests/`, `pyproject.toml` or
`.env.example`. Complete MCP-0.2 before running anything.

MCP-0.2 acceptance (partially done - only the structure merge exists):

- [x] A top-level `README.md`, `requirements.txt` and placeholder `server.py`
      files for s01, s02, s03 and s08 (all empty)
- [ ] `shared/` modules with the interfaces from `docs/09-shared-library.md`
- [ ] `servers/s02_literature/` skeleton: `tools/`, `adapters/`, `schemas/`,
      `manifest.yaml`, `tests/`
- [ ] `registry/sources.yaml`, `registry/credentials.yaml`
- [ ] `scripts/probe_endpoints.py` and `.env.example`
- [ ] `pyproject.toml` with runtime and dev dependencies
- [ ] A health tool that returns the envelope

MCP-0.3 adds CI (ruff, mypy, pytest) and the nightly probe workflow.

## 2. Prerequisites

- Python 3.12
- Git
- Corporate CA bundle for pip and TLS
- Network access to `eutils.ncbi.nlm.nih.gov` (or run the probe in GitHub Actions)
- NCBI API key and contact email (MCP-0.1, blocked by Q7)

## 3. Setup

```powershell
cd D:\CIP\clinical-intelligence-mcp
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
Copy-Item .env.example .env
```

## 4. Commands

| Purpose | Command |
|---|---|
| Install | `pip install -e ".[dev]"` |
| Probe one server | `python scripts\probe_endpoints.py --server s02_literature` |
| Probe one source | `python scripts\probe_endpoints.py --only <source-id>` |
| Regenerate docs | `python scripts\build_docs.py` |
| Run s02 over STDIO | `python -m servers.s02_literature.server` |
| Lint | `ruff check .` |
| Types | `mypy shared servers` |
| Tests | `pytest` |
| Contract tests | `pytest tests/contract` |

The probe and docs generator are created by MCP-0.2. Until then these commands
fail; do not invent alternatives.

## 5. Environment

Known variables. Add every new name to `.env.example` and the registry.

| Variable | Purpose |
|---|---|
| `CIP_PROFILE` | `p0` or `p1` adapter profile |
| `CIP_MCP_TRANSPORT` | `inproc` (P0) or `http` (P1) |
| `CIP_CONTACT_EMAIL` | Contact in the User-Agent on every call (Q7) |
| `CIP_NCBI_API_KEY` | NCBI E-utilities key (MCP-0.1) |
| `CIP_NCBI_EMAIL` | Contact email for NCBI |
| `CIP_UPSTASH_REDIS_URL` | Distributed cache and rate-limit counters |
| `CIP_AACT_HOST`, `CIP_AACT_USER`, `CIP_AACT_PASSWORD` | AACT account |
| `CIP_OPENFDA_API_KEY` | openFDA key when used |
| `CIP_OPENALEX_API_KEY` | OpenAlex key when used |
| `CIP_S2_API_KEY` | Semantic Scholar key when used |

Never commit a value. `registry/credentials.yaml` documents how to obtain a key
and which variable receives it, not the key itself.

## 6. Source integration rules

- Async `httpx` only. Never `requests`; PMC returns 403 to it.
- User-Agent: `CIP/<version> (mailto:<CIP_CONTACT_EMAIL>)`.
- Timeouts, retries and breakers from the registry. Retry 429/5xx with jitter,
  honour `Retry-After`, maximum 3 attempts.
- Rate limits from the registry; never exceed documented limits.
- Cache TTL from the registry; `no-store` for licensed content.
- Egress allow-list: only hosts in the registry.
- Pagination adapter per source family; no ad-hoc loops in tools.
- Normalise to the canonical schema; missing fields become "Not reported".
- Return the envelope with provenance, SHA-256, warnings and `partial`.
- Map every failure to the error contract.

## 7. Testing

- Unit tests with recorded fixtures (`respx`); no live calls.
- Contract tests for each manifest and tool schema.
- Formula reference vectors for derived tools; 100% concordance.
- Nightly live probe; record results in `registry/probe_results.json`.
- Cache and rate-limit tests for shared modules.
- Negative cases: 429, 5xx, timeout, malformed payload, unauthorised, terms
  violation.

## 8. CI and deployment

- CI: ruff, mypy, pytest on every PR; nightly probe workflow.
- P0: tools run in-process inside the backend; the package is installed from a
  pinned tag.
- P1: streamable HTTP with mTLS, tool allow-lists, origin validation.
- No inbound internet to MCP servers; egress only to allow-listed hosts.
- Heavy loads and probes run in GitHub Actions (D20).

## 9. Troubleshooting

| Symptom | Cause | Action |
|---|---|---|
| Probe status 0/000 | Corporate network blocked | Run in GitHub Actions; not a source verdict |
| PMC returns 403 | `requests` or missing UA contact | Use `httpx`; send UA with contact and `tool`/`email` |
| 429 from Semantic Scholar | Shared pool | Add key and backoff; respect `Retry-After` |
| TLS error | Corporate CA | Configure the CA; never disable verification |
| Docs generator overwrites a file | Generated output | Never hand-edit generated docs |
| Registry row invisible | `status != active` | Set `status: active` after the probe passes |

## 10. Definition of done

- Registry row active, with tier, cost, rate limit and last verification.
- Manifest complete; tool task-shaped; envelope returned.
- Fixtures and contract tests pass; live probe green.
- `DERIVED.md` and reference vectors for derived tools.
- Cache and rate limits enforced.
- Docs regenerated in root docs; tracker updated.
- No secrets, no LLM calls, no server-to-server calls.
