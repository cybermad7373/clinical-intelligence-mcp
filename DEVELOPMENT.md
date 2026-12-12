# DEVELOPMENT.md - clinical-intelligence-mcp

Local setup and workflow for the MCP repository. Read `AGENTS.md` first.

Last updated: 2026-12-12

## 1. Current state

MCP-0.2 scaffold (`e0021c4`) and MCP-1.2 shared HTTP client (PR #4, `2fcd6da`)
are merged on `dev`. MCP-1.3/MCP-1.4 work is on
`feat/MCP-1.3-literature-server`: `shared/http_client` provides the async
`httpx` client, contact User-Agent, registry timeouts and retries, HTTPS
host/port allow-list, typed errors and a per-host circuit breaker;
`shared/provenance` adds a raw-bytes SHA-256 hasher and provenance/envelope
builders. Only `servers/s02_literature/server.py` has a `health` tool; PubMed
ESearch/EFetch is future work. `requirements.txt` is `-e .`; the `s01`, `s03` and
`s08` `server.py` files remain 0 bytes.

MCP-0.2 acceptance (scaffold complete; local validation passed):

- [x] `README.md`, `requirements.txt` (`-e .`) and placeholder `server.py` files
      for s01, s03 and s08; s02 implements `health`
- [x] `shared/` interface-level placeholders for the nine packages from
      `docs/09-shared-library.md` (M22); `shared/telemetry/` excluded
- [x] `servers/s02_literature/` skeleton: `tools/`, `adapters/`, `schemas/`,
      `manifest.yaml`, `tests/`
- [x] `registry/sources.yaml`, `registry/credentials.yaml`
- [x] `scripts/probe_endpoints.py` (registry validation only; `--validate-only`
      exits 0, default exits 3) and `.env.example`
- [x] `pyproject.toml` with runtime and dev dependencies
- [x] A `health` tool that returns the envelope

MCP-1.2 acceptance (implementation complete; local validation passed):

- [x] Async `httpx` client implementing the existing `HttpClient` protocol
- [x] User-Agent `CIP/<version> (mailto:<CIP_CONTACT_EMAIL>)`; missing contact
      fails fast
- [x] Registry-backed timeouts, retries and per-host circuit breaker
- [x] `408`/`429`/`5xx` retries with jitter, maximum 3 attempts, `Retry-After`
      honoured
- [x] HTTPS egress allow-list restricted to registry hosts and ports
- [x] Typed error mapping and redacted query strings; no secrets in messages
- [x] Offline tests with `httpx.MockTransport`; no network calls

MCP-1.3 acceptance (implementation complete; local validation passed):

- [x] `sha256_hex` hashes raw upstream payload bytes; no canonical JSON
- [x] `DefaultProvenanceBuilder` fills the TRD 7.4 provenance block and delegates
      hashing to an injectable `PayloadHasher`
- [x] `DefaultEnvelopeBuilder` assembles `data`, `provenance`, `derivation`,
      `warnings` and `partial`
- [x] Blank required metadata becomes "Not reported"; `source_updated_at=None`
      is preserved
- [x] Existing MCP-0.2 protocols and dataclasses preserved; the pending
      `cip-contracts` models (MCP-1.1) are not redefined (M25)
- [x] Offline unit tests for hashing, envelope construction, missing metadata
      and edge cases

MCP-1.4 acceptance (skeleton delivered by MCP-0.2; verified on this branch):

- [x] FastMCP app, `health` tool and `manifest.yaml` unchanged
- [x] Process-level STDIO start smoke test: initialize, `list_tools` and a
      `health` call
- [x] Existing `health` contract tests unchanged

Local validation on Python 3.13: `ruff check .` passed, `mypy shared servers`
passed (40 source files) and `pytest` passed (147 tests). The CI workflow has
passed for PR #4; this branch has not been pushed yet.

`scripts/build_docs.py` is deferred and is not part of this scaffold. The CI
workflow (`.github/workflows/ci.yml`) exists for pull requests and pushes to
`dev`; MCP-0.3 adds the nightly probe workflow and records the first GitHub run.

## 2. Prerequisites

- Python 3.13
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
| Validate registry | `python scripts\probe_endpoints.py --validate-only` |
| Probe one server | `python scripts\probe_endpoints.py --server s02_literature` (deferred; exits 3) |
| Probe one source | `python scripts\probe_endpoints.py --only <source-id>` (deferred; exits 3) |
| Regenerate docs | `python scripts\build_docs.py` |
| Run s02 over STDIO | `python -m servers.s02_literature.server` |
| Lint | `ruff check .` |
| Types | `mypy shared servers` |
| Tests | `pytest` |
| Contract tests | `pytest servers/s02_literature/tests` |

`probe_endpoints.py` validates registry configuration only and makes no network
requests. `--validate-only` exits 0 on success; without it the script exits 3
because network probing is deferred. `build_docs.py` is deferred. Do not invent
alternatives.

## 5. Environment

Known variables. Add every new name to `.env.example` and the registry.

| Variable | Purpose |
|---|---|
| `CIP_PROFILE` | `p0` or `p1` adapter profile |
| `CIP_MCP_TRANSPORT` | `inproc` (P0) or `http` (P1) |
| `CIP_CONTACT_EMAIL` | Contact in the User-Agent on every call (Q7) |
| `CIP_NCBI_API_KEY` | NCBI E-utilities key (MCP-0.1) |
| `CIP_NCBI_EMAIL` | Contact email for NCBI |
| `CIP_UPSTASH_REDIS_URL` | Future/platform-level (P1): distributed cache and rate-limit counters. Excluded from the current POC scope |
| `CIP_AACT_HOST`, `CIP_AACT_USER`, `CIP_AACT_PASSWORD` | AACT account |
| `CIP_OPENFDA_API_KEY` | openFDA key when used |
| `CIP_OPENALEX_API_KEY` | OpenAlex key when used |
| `CIP_S2_API_KEY` | Semantic Scholar key when used |

Never commit a value. `registry/credentials.yaml` documents how to obtain a key
and which variable receives it, not the key itself.

## 6. Source integration rules

- Async `httpx` only. Never `requests`; PMC returns 403 to it.
- User-Agent: `CIP/<version> (mailto:<CIP_CONTACT_EMAIL>)`.
- Timeouts, retries and breakers from the registry. Retry 408/429/5xx with
  jitter, honour `Retry-After`, maximum 3 attempts.
- Rate limits from the registry; never exceed documented limits.
- Cache TTL from the registry; `no-store` for licensed content.
- Egress allow-list: only hosts and ports in the registry.
- Pagination adapter per source family; no ad-hoc loops in tools.
- Normalise to the canonical schema; missing fields become "Not reported".
- Return the envelope with provenance, SHA-256, warnings and `partial`.
- Map every failure to the error contract.

## 7. Testing

- Unit tests use `httpx.MockTransport` for the shared HTTP client (MCP-1.2),
  pure in-memory tests for provenance (MCP-1.3) and recorded fixtures (`respx`)
  for adapters; no live calls. The S02 start smoke test spawns the local server
  over STDIO; it makes no network calls.
- Contract tests for each manifest and tool schema.
- Formula reference vectors for derived tools; 100% concordance.
- Nightly live probe; record results in `registry/probe_results.json`.
- Cache and rate-limit tests for shared modules.
- Negative cases: 429, 5xx, timeout, malformed payload, unauthorised, terms
  violation.

## 8. CI and deployment

- CI: `.github/workflows/ci.yml` runs ruff, mypy and pytest for pull requests and
  pushes to `dev`; it passed for PR #4, but this branch has not been pushed. The
  nightly probe workflow is still future work.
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
