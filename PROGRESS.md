# PROGRESS.md - clinical-intelligence-mcp

Last updated: 2026-12-11
Owner: Dharshini
Task source of truth: `../clinical-intelligence-project-tracker/data/tasks.json`

## Snapshot

| Item | State |
|---|---|
| Branch | `feat/MCP-1.2-http-client` (base `dev`) |
| Last merge | PR #3, "MCP-0.2 scaffold" (`e0021c4`) into `dev` |
| Code | MCP-1.2 shared HTTP client; s02 `health` tool only |
| Registry | `registry/sources.yaml` (eutils with optional `http:` policy), `registry/credentials.yaml` |
| Probe script | `scripts/probe_endpoints.py` (validation only; `--validate-only` exits 0, default exits 3) |
| CI | `.github/workflows/ci.yml` exists (MCP-0.3); not yet executed on GitHub |
| Tests | 123 offline tests; `pytest` passes locally |
| Local validation | Ruff passed; Mypy passed (39 source files); Pytest passed (123 tests) on Python 3.13 |
| Runnable | Server code present; dev dependencies installed in `.venv` (Python 3.13) |

## Task status

| ID | Owner | Task | Tracker | Actual |
|---|---|---|---|---|
| MCP-0.1 | Gopikasri | Register NCBI API key with shared contact email; add to `.env.example` | Not started | Blocked by Q7 |
| MCP-0.2 | Dharshini | Scaffold `shared/`, `servers/`, `registry/` | Merged | PR #3 merged into `dev` (`e0021c4`); locally validated |
| MCP-0.3 | Dharshini | CI: lint, tests, nightly probe | Not started | CI workflow created; GitHub execution and nightly probe pending |
| MCP-0.4 | Gopikasri | PubMed esearch/efetch spike with fixtures | Not started | Not started |
| MCP-1.2 | Dharshini | `shared/http_client`: async httpx, UA, timeouts, retries, breaker | In progress | Implemented and locally validated (123 tests); awaiting review |
| BE-0.3 | Dharshini | Hello-world FastMCP server called from Python | Not started | Not started |

## What exists

```text
README.md
requirements.txt            # -e .
pyproject.toml              # Python 3.13; httpx runtime dep; testpaths = ["tests", "servers"]
.env.example
.gitignore
shared/                     # http_client implemented (MCP-1.2); 8 packages interface-only (M22)
  http_client/              # client, policy, breaker, errors, factory, registry
registry/
  sources.yaml              # eutils only, status: pending, optional http: policy
  credentials.yaml          # env names and steps only
.github/
  workflows/ci.yml          # PR/push CI; not yet run on GitHub
scripts/
  probe_endpoints.py        # registry validation; --validate-only exits 0, default exits 3
tests/
  test_shared_interfaces.py     # 4 offline tests
  test_probe_endpoints.py       # 23 offline tests
  test_http_client.py           # 49 offline client tests
  test_http_client_breaker.py   # 11 offline breaker tests
  test_http_client_registry.py  # 31 offline policy/factory tests
servers/
  s01_trial_registry/server.py       # 0 bytes
  s02_literature/                    # health tool, manifest.yaml, DERIVED.md, dirs
    tests/test_health_contract.py    # 5 offline contract tests
  s03_evidence_guidelines/server.py  # 0 bytes
  s08_terminology/server.py          # 0 bytes
```

Only `s02_literature` has a `health` tool; PubMed ESearch/EFetch is future work.
`shared/http_client` makes no requests unless a caller invokes it; there are no
PubMed adapters or tools yet. `scripts/build_docs.py` is deferred. `manifests/`,
`tests/contract/` and `registry/probe_results.json` do not exist yet. The CI
workflow exists but has not run on GitHub.

## Next

1. MCP-1.2: review the shared HTTP client, then open the PR with Ruff, Mypy and
   Pytest evidence.
2. MCP-0.3: record the first GitHub Actions run, make the checks required and
   add the nightly probe workflow.
3. MCP-0.1: register the NCBI key once Q7 resolves; add the variable name.
4. MCP-2.2: add `shared/rate_limit`; MCP-2.1/MCP-2.3 add the PubMed tools.
5. MCP-0.4: record esearch/esummary/efetch fixtures for PubMed.
6. BE-0.3: hello-world FastMCP server called by the backend MCP client.

## Blockers and risks

| Item | Impact | Mitigation |
|---|---|---|
| GitHub CI not yet executed | Workflow exists but has no GitHub run history | Push the branch, confirm the `checks` job, then make it required |
| Q7 shared contact email | No API registration; no compliant User-Agent | Escalate to programme manager |
| Corporate network blocks NCBI | Local probe fails | Run probe in GitHub Actions |
| `temp/first` merge task | The branch is not visible on `origin` today | Confirm with Dharshini; merge only the registry/docs files needed, never unrelated history |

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

## Update protocol

Update this file at the end of every session: snapshot, S0 rows, next actions and
blockers. Then update the tracker.
