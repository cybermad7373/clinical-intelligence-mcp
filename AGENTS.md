# AGENTS.md - clinical-intelligence-mcp

Read the workspace root `../AGENTS.md` first. This file adds MCP-specific rules.
The root wins on boundaries, security and cross-repo sequencing; this file wins
on local commands and source-integration conventions.

Last updated: 2026-12-12

## 1. Mission and ownership

The MCP repository owns source integration: adapters, per-source auth, rate
limiting, caching, pagination, normalisation, provenance and derived tools.
Servers expose typed, task-shaped tools to the backend over the official MCP SDK.

Owner: Dharshini. Reviewer: Gopikasri. Gopikasri co-owns MCP-0.1/0.4 (NCBI key
and fixtures); Dharshini owns MCP-0.2/0.3 (scaffold and CI).

## 2. Current state

- Branch `feat/MCP-1.3-literature-server`; `dev` is the base branch. MCP-0.2
  (`e0021c4`) and MCP-1.2 (PR #4, `2fcd6da`) are merged on `dev`.
- `servers/s02_literature/server.py` implements only the `health` tool. PubMed
  ESearch/EFetch is future work. `requirements.txt` is `-e .`; the `s01`, `s03`
  and `s08` `server.py` files remain 0 bytes. A process-level STDIO start smoke
  test exists alongside the `health` contract tests.
- `shared/http_client` is implemented for MCP-1.2 (async `httpx`, registry
  policy, retries, per-host circuit breaker, HTTPS host/port allow-list and
  typed errors). `shared/provenance` is implemented for MCP-1.3 (raw-bytes
  SHA-256 hasher, provenance and envelope builders; M25). The other seven
  `shared/` packages contain interface-level placeholders only (M22);
  `shared/telemetry/` is excluded from the POC.
- `registry/`, `scripts/probe_endpoints.py`, `tests/`, `pyproject.toml` and
  `.env.example` exist. The probe validates registry configuration only and
  makes no network requests. `--validate-only` exits 0 on success; without it
  the script exits 3 because network probing is deferred. `build_docs.py` is
  deferred. A GitHub Actions CI workflow (`.github/workflows/ci.yml`) runs for
  pull requests and pushes to `dev` and passed for PR #4; this branch is not yet
  pushed. `manifests/` and the nightly live probe are still future work.
- MCP-0.3 makes the CI check required and adds the nightly probe; the workflow's
  first run passed for PR #4. Do not invent alternative paths or a different
  framework. The target layout is in
  `../clinical-intelligence-project-tracker/docs/01-approach.md` section 6.

## 3. Boundaries (hard)

1. MCP servers never call an LLM and never see the raw user prompt.
2. Servers never call each other. Cross-server workflows live in the backend.
3. Servers never persist tenant data.
4. All network access goes through `shared/http_client`; no adapter calls
   `httpx`, `requests` or a vendor SDK directly.
5. No raw HTTP passthrough tools. Every tool is task-shaped and typed.
6. No secrets in code, YAML, logs or telemetry. `registry/credentials.yaml`
   contains steps and variable names, never values.
7. Use `httpx`, never `requests`: PMC returns 403 to `requests`.
8. Never disable TLS verification and never bypass a captcha, robots.txt or
   source terms.
9. Free-only rule: a source is enabled only when its use, including commercial
   use, needs no payment. `cost: paid` means disabled until a decision changes.
10. Product docs stay in root `../docs/`; generated docs are never hand-edited.

## 4. Target layout and tool rules

Each server: `server.py`, `tools/`, `adapters/`, `schemas/`, `manifest.yaml`,
`DERIVED.md`, `tests/`.

- 8-15 LLM-visible tools per server. Prefer extending a tool's parameters over
  adding a tool.
- Manifest fields (TRD 7.3): `name`, `description`, `version`, `class`,
  `input_schema`, `output_schema`, `permission_class`, `scope_requirements`,
  `timeout`, `retry_policy`, `rate_limit`, `cost_class`, `cache_policy`,
  `provenance_profile`, `licence_requirements`, `error_contract`, `ui_hints`.
- Tool classes: P primitive, C composite, D derived, A action. Only class A may
  write, and only behind a backend approval token.
- Every response uses the universal envelope:
  `data`, `provenance` (source, record id, URL, retrieved_at, source_updated_at,
  licence class, payload SHA-256), `derivation`, `warnings`, `partial`.
- Error contract: `SourceUnavailable`, `RateLimited`, `NotFound`, `Unauthorized`,
  `TermsViolation`, `InvalidInput`, `Partial`.
- Missing fields become "Not reported"; a failed source sets `partial: true` and
  a warning.

## 5. Shared library rules

| Module | Rule |
|---|---|
| `http_client/` | Async `httpx`; UA `CIP/<ver> (mailto:<CIP_CONTACT_EMAIL>)`; timeouts from registry; retry 408/429/5xx with jitter (max 3); honour `Retry-After`; breaker per host; host/port egress allow-list from registry |
| `rate_limit/` | Distributed token bucket per source and key tier; never exceed documented limits; in-process fallback when Redis is unset |
| `cache/` | TTL from registry; `no-store` for licensed content; per-tenant namespace for T5 |
| `auth/` | Env or vault; OAuth2 client credentials with refresh; SMART backend JWT; never log secrets |
| `provenance/` | Fill the envelope; SHA-256 of the payload |
| `pagination/` | Cursor (Europe PMC, OpenAlex, Crossref), pageToken (CT.gov), offset (openFDA, NPPES), bulk |
| `schemas/` | Canonical Pydantic v2 models mirrored from `cip-contracts` |
| `math_engine/` | Validated statistics with reference vectors; no LLM arithmetic |
| `telemetry/` | One OTel span per tool call: server, tool, source, latency, status, cache hit, tenant |
| `testing/` | Fixture recorder/replayer, contract harness, drift probe |

The `rate_limit/` Redis fallback and the `telemetry/` row describe the broader
platform target. Both are excluded from the current POC scope (M22):
`shared/telemetry/` is not part of MCP-0.2 and no Redis integration is
implemented.

## 6. Registry rules

- `registry/sources.yaml` and `registry/credentials.yaml` are the source of
  truth. Docs 03/04 and server tables are generated from them (D15).
- One row per source: id, server, base_url, docs_url, auth, what, probe, tier,
  route, rate_limit, cost, status, last_verified_at.
- Optional per-source `http:` block supplies timeout, retry and circuit-breaker
  policy to `shared/http_client`; documented defaults apply when it is absent.
  It does not change `status` or activate a source.
- `status != active` means the source is invisible at runtime.
- No secret values in the registry; only env var names and acquisition steps.
- Every new env var also goes in `.env.example`.

## 7. Commands (after MCP-0.2)

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
python scripts\probe_endpoints.py --validate-only --server s02_literature
python scripts\build_docs.py
python -m servers.s02_literature.server
ruff check .
mypy shared servers
pytest
```

`build_docs.py` is deferred. With `--validate-only` the probe command validates
the registry and exits 0; without the flag it exits 3 because network probing is
deferred. Do not substitute a different entry point.

## 8. Adding a source

Follow `../clinical-intelligence-project-tracker/docs/10-adding-a-source.md`:

1. Terms check first; tier X means stop.
2. Registry rows plus credential steps and `.env.example`.
3. Probe the source.
4. Adapter with paging, error mapping, canonical schema and fixtures.
5. Tools plus manifest.
6. Unit, contract and live probe; `DERIVED.md` for derived tools.
7. Regenerate docs from the registry; set `status: active`.

## 9. Testing and definition of done

- Unit tests use `httpx.MockTransport` for `shared/http_client` (MCP-1.2) and
  recorded fixtures (`respx`) for adapters; no live calls in unit tests.
- Contract tests for manifests and tool schemas.
- Live probe in nightly CI; a failed probe opens an issue or updates the
  registry status.
- Derived tools pass reference vectors and document their method and limits.
- Cache and rate-limit tests for the shared modules.
- `ruff`, `mypy`, `pytest` pass.
- No secrets; no docs inside the repo.

## 10. PR checklist

- [ ] Task ID in the title; branch from `dev`; PR under about 400 lines.
- [ ] Terms and licence checked; `cost: free` only when truly free.
- [ ] Registry row and credential names added; no secret values.
- [ ] Tool is task-shaped; manifest fields complete; envelope returned.
- [ ] Rate limit and cache behaviour defined.
- [ ] Fixtures and tests added; probe result recorded.
- [ ] No LLM, prompt access, server-to-server calls or tenant persistence.
- [ ] Docs regenerated in the root docs; tracker updated.

## 11. Read next

- `../clinical-intelligence-project-tracker/docs/01-approach.md`
- `../clinical-intelligence-project-tracker/docs/09-shared-library.md`
- `../clinical-intelligence-project-tracker/docs/10-adding-a-source.md`
- `../docs/TRD.md` section 7
- `PROGRESS.md`, `HANDOFF.md`, `DECISIONS.md`, `DEVELOPMENT.md`
