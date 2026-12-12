# PROGRESS.md - clinical-intelligence-mcp

Last updated: 2026-12-12
Owner: Dharshini
Task source of truth: `../clinical-intelligence-project-tracker/data/tasks.json`

## Snapshot

| Item | State |
|---|---|
| Branch | `feat/MCP-1.3-literature-server` (base `dev`) |
| Last merge | PR #4, "MCP-1.2 shared HTTP client" (`2fcd6da`) into `dev` |
| Code | MCP-1.3 provenance builder + SHA-256 hasher; MCP-1.4 S02 process smoke test; s02 `health` tool only |
| Registry | `registry/sources.yaml` (eutils with optional `http:` policy), `registry/credentials.yaml` |
| Probe script | `scripts/probe_endpoints.py` (validation only; `--validate-only` exits 0, default exits 3) |
| CI | `.github/workflows/ci.yml` exists (MCP-0.3); PR #4 run passed; this branch not yet pushed |
| Tests | 147 offline tests; `pytest` passes locally |
| Local validation | Ruff passed; Mypy passed (40 source files); Pytest passed (147 tests) on Python 3.13 |
| Runnable | Server code present; dev dependencies installed in `.venv` (Python 3.13) |

## Task status

| ID | Owner | Task | Tracker | Actual |
|---|---|---|---|---|
| MCP-0.1 | Gopikasri | Register NCBI API key with shared contact email; add to `.env.example` | Not started | Blocked by Q7 |
| MCP-0.2 | Dharshini | Scaffold `shared/`, `servers/`, `registry/` | Merged | PR #3 merged into `dev` (`e0021c4`); locally validated |
| MCP-0.3 | Dharshini | CI: lint, tests, nightly probe | Not started | CI workflow created; PR #4 run passed. Making the check required and the nightly probe remain pending |
| MCP-0.4 | Gopikasri | PubMed esearch/efetch spike with fixtures | Not started | Not started |
| MCP-1.1 | Gopikasri | `cip-contracts` v0.1: Provenance, ToolEnvelope, Publication | Not started | Not started; no package exists. MCP-1.3 uses the MCP-0.2 ports instead (M25) |
| MCP-1.2 | Dharshini | `shared/http_client`: async httpx, UA, timeouts, retries, breaker | Merged | PR #4 merged into `dev` (`2fcd6da`); CI check passed |
| MCP-1.3 | Dharshini | `shared/provenance`: envelope builder + SHA-256 payload hash | In progress | Implemented against the MCP-0.2 ports and locally validated (147 tests); review and commit pending |
| MCP-1.4 | Dharshini | s02_literature skeleton: FastMCP app, health tool, manifest | In progress | Skeleton delivered by MCP-0.2; process-level start smoke test added; locally validated |
| BE-0.3 | Dharshini | Hello-world FastMCP server called from Python | Not started | Not started |

## What exists

```text
README.md
requirements.txt            # -e .
pyproject.toml              # Python 3.13; httpx runtime dep; testpaths = ["tests", "servers"]
.env.example
.gitignore
shared/                     # http_client (MCP-1.2) and provenance (MCP-1.3) implemented; 7 packages interface-only (M22)
  http_client/              # client, policy, breaker, errors, factory, registry
  provenance/               # sha256_hex, hasher, provenance + envelope builders
registry/
  sources.yaml              # eutils only, status: pending, optional http: policy
  credentials.yaml          # env names and steps only
.github/
  workflows/ci.yml          # PR/push CI; PR #4 run passed
scripts/
  probe_endpoints.py        # registry validation; --validate-only exits 0, default exits 3
tests/
  test_shared_interfaces.py     # 4 offline tests
  test_probe_endpoints.py       # 23 offline tests
  test_http_client.py           # 49 offline client tests
  test_http_client_breaker.py   # 11 offline breaker tests
  test_http_client_registry.py  # 31 offline policy/factory tests
  test_provenance.py            # 23 offline provenance/hasher tests
servers/
  s01_trial_registry/server.py       # 0 bytes
  s02_literature/                    # health tool, manifest.yaml, DERIVED.md, dirs
    tests/test_health_contract.py    # 5 offline contract tests
    tests/test_server_start.py       # 1 process-level STDIO start smoke test
  s03_evidence_guidelines/server.py  # 0 bytes
  s08_terminology/server.py          # 0 bytes
```

Only `s02_literature` has a `health` tool; PubMed ESearch/EFetch is future work.
`shared/http_client` makes no requests unless a caller invokes it, and the
provenance builders are pure helpers that hash caller-supplied bytes; there are
no PubMed adapters or tools yet. `scripts/build_docs.py` is deferred. `manifests/`,
`tests/contract/` and `registry/probe_results.json` do not exist yet. The CI
workflow passed for PR #4; this branch has not been pushed.

## Next

1. MCP-1.3/MCP-1.4: review the provenance builder and S02 start smoke test,
   then commit and open the PR with Ruff, Mypy and Pytest evidence.
2. MCP-0.3: make the checks required and add the nightly probe workflow.
3. MCP-0.1: register the NCBI key once Q7 resolves; add the variable name.
4. MCP-2.2: add `shared/rate_limit`; MCP-2.1/MCP-2.3 add the PubMed tools.
5. MCP-0.4: record esearch/esummary/efetch fixtures for PubMed.
6. BE-0.3: hello-world FastMCP server called by the backend MCP client.

## Blockers and risks

| Item | Impact | Mitigation |
|---|---|---|
| CI checks not yet required | The workflow exists and passed for PR #4, but branch protection does not yet require it | Confirm the `checks` job on this branch, then make it a required status check for `dev` |
| Q7 shared contact email | No API registration; no compliant User-Agent | Escalate to programme manager |
| Corporate network blocks NCBI | Local probe fails | Run probe in GitHub Actions |
| `temp/first` merge task | The branch is not visible on `origin` today | Confirm with Dharshini; merge only the registry/docs files needed, never unrelated history |
| MCP-1.1 `cip-contracts` not started | MCP-1.3 builds on the MCP-0.2 dataclasses; the tracker graph still shows MCP-1.1 as a dependency | Integrate/re-export the published contract models when MCP-1.1 lands (M25) |

## Known limitations / follow-ups

MCP-1.2 and MCP-1.3 are implemented and locally validated. The items below are
deferred work from their final reviews; **none of them are fixed by this
branch**.

| Item | Current limitation | Follow-up |
|---|---|---|
| MCP-1.1 contract integration | `shared/provenance` uses the MCP-0.2 dataclasses and protocols; MCP-1.1 `cip-contracts` is not started, so no shared `Provenance`/`ToolEnvelope` package exists. | Re-export or replace the dataclasses with the published models when MCP-1.1 lands, without changing callers (M25). |
| `source_updated_at` semantics | The builder preserves `None` and turns only a blank string into "Not reported"; this distinction is not defined by a published contract. | Confirm against MCP-1.1 / the backend before adapter integration. |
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
