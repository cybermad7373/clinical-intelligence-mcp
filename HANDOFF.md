# HANDOFF.md - clinical-intelligence-mcp

Last updated: 2026-12-11
Owner: Dharshini
Next session: review the MCP-1.2 shared HTTP client and open its PR

## Where we are

- MCP-0.2 scaffold is merged on `dev` (`e0021c4`). MCP-1.2 is implemented on
  `feat/MCP-1.2-http-client`; `dev` remains the base.
- `servers/s02_literature/server.py` exposes only `health`; PubMed
  ESearch/EFetch is future work. The `s01`, `s03` and `s08` `server.py` files
  remain 0 bytes.
- `shared/http_client` now provides async `httpx`, the contact User-Agent,
  registry timeouts/retries, an HTTPS host/port egress allow-list, typed errors
  and a per-host circuit breaker. The other eight `shared/` packages remain
  interface-only (M22); telemetry is excluded.
  `registry/`, `scripts/probe_endpoints.py`, `tests/`, `pyproject.toml`,
  `.env.example` and `.github/workflows/ci.yml` exist. `scripts/build_docs.py` is
  deferred.
- The backend MCP client and the frontend are waiting on a working s02 server.

## What to do next

1. MCP-1.2: review the shared HTTP client. Local validation is complete (Ruff
   passed; Mypy passed, 39 source files; Pytest passed, 123 tests, on Python
   3.13). Open the PR with that evidence.
2. MCP-0.3: the CI workflow (`.github/workflows/ci.yml`) is created but has not
   run on GitHub; record the first run and add the nightly probe workflow.
3. Gopikasri: MCP-0.1 once Q7 resolves - register the NCBI key and add the
   variable name to `.env.example`.
4. MCP-2.2: add `shared/rate_limit`; MCP-2.1/MCP-2.3 add the PubMed tools.
5. Gopikasri: MCP-0.4 - record esearch/esummary/efetch fixtures.
6. BE-0.3: hello-world FastMCP server called from the backend client.

## Commands

```powershell
cd D:\CIP\clinical-intelligence-mcp
git status
git pull --ff-only
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
python scripts\probe_endpoints.py --validate-only --server s02_literature
pytest
```

The probe validates the registry only and makes no network requests.
`--validate-only` exits 0 on success; without the flag it exits 3 because network
probing is deferred. `pytest` and the other dev tools require a Python 3.13
environment with `pip install -e ".[dev]"`.

## Gotchas

- Only `s02_literature` has a `health` tool; do not assume PubMed tools,
  network probing, rate limiting or provenance implementations exist.
- `shared/http_client` is implemented, but `registry/sources.yaml` keeps
  `eutils` at `status: pending`, so `RegistryHttpClientFactory.for_source`
  raises until a live probe passes.
- `build_docs.py` is deferred; do not invent an alternative generator.
- `temp/first` is referenced by task MCP-0.2, but it is not visible on `origin`
  today. Confirm with Dharshini before relying on it; merge only needed files.
- Use `httpx`, never `requests`. Send the User-Agent with contact.
- Q7 (shared mailbox) blocks every API registration.
- Run live probes in GitHub Actions if the corporate network blocks NCBI.
- Product docs go in root `docs/`; do not create a second docs tree here.
- Never put secret values in the registry.

## Known limitations / follow-ups

MCP-1.2 is implemented and locally validated. The items below are deferred work
from the final review; **none of them are fixed by MCP-1.2**.

| Item | Current limitation | Follow-up |
|---|---|---|
| M3 - shared allow-list | The factory allow-list is the union of all registry hosts, including `pending`/inactive sources, so a client for an active source can reach a pending host. | Scope the allow-list per source, or to `status: active` rows only, before any adapter integration. |
| Retry-After cap | A 30-second maximum delay is enforced; this deliberate cap is not documented and silently truncates a longer `Retry-After`. | Document the cap and its rationale (or revisit the limit) in `DEVELOPMENT.md`/`AGENTS.md`. |
| Factory lifecycle | `aclose()` clears its client registry before closing, so a partial close failure leaves clients unclosed; `for_source()` recreates clients after `aclose()`. | Close each client safely and track a closed state. |
| Injected `httpx.AsyncClient` | A caller-injected client is closed by `aclose()` and keeps its own `trust_env`/redirect settings. | Document ownership and required secure defaults, or validate injected clients. |
| Circuit breaker thread safety | Breaker state assumes single-event-loop use; no lock protects it across threads or event loops. | Document the single-loop assumption; add a lock only if multi-threaded use is needed. |
| Registry I/O | `OSError` and `UnicodeDecodeError` from the registry loader are not wrapped as typed configuration errors. | Wrap them and raise `HttpConfigurationError`. |
| N2 - base URL query/fragment | `validate_base_url` accepts `?query` and `#fragment`, which can produce malformed joined URLs. | Reject query and fragment in `validate_base_url()`. |

## Open questions

| ID | Question | Owner | Needed by |
|---|---|---|---|
| Q1 | WHO ICTRP licence | Sponsor | End of Wave 0 |
| Q2 | SNOMED CT licence | Data governance | Wave 0 |
| Q3 | MedDRA licence | PV lead | Before Wave 4 |
| Q7 | Shared contact email | Programme manager | Week 1 |
| Q9 | InfoSec approval and data classes | IT / CISO | Before Wave 2 |

## Session log

| Date | Session | Result |
|---|---|---|
| 2026-12-04 | Agent operating files | Added README/AGENTS/CLAUDE/DEVELOPMENT/PROGRESS/DECISIONS/HANDOFF and the PR template; repository still has no code |
| 2026-12-09 | MCP-0.2 scaffold | Added pyproject, .env.example, registry, probe (validation only, exit 3), shared interface placeholders (M22), s02 health tool/manifest/DERIVED and offline tests; no commits yet |
| 2026-12-10 | MCP-0.2 remediation | Typed health contract and `--validate-only` probe; credential entries; Python 3.13 docs; CI workflow added. Local Ruff/Mypy/Pytest pass; CI not yet run on GitHub |
| 2026-12-11 | MCP-1.2 HTTP client | Added async httpx client, registry `http:` policy, retries, per-host circuit breaker, HTTPS host/port allow-list and typed errors; 91 new offline tests. Ruff/Mypy/Pytest pass; no commit yet |
