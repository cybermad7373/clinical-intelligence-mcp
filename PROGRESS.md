# PROGRESS.md - clinical-intelligence-mcp

Last updated: 2026-12-10
Owner: Dharshini
Task source of truth: `../clinical-intelligence-project-tracker/data/tasks.json`

## Snapshot

| Item | State |
|---|---|
| Branch | `feat/MCP-0.2-mcp-scaffold` (base `dev`) |
| Last merge | PR #1, "Created initial MCP Project structure" (`807314a`) |
| Code | MCP-0.2 scaffold; s02 `health` tool only |
| Registry | `registry/sources.yaml`, `registry/credentials.yaml` |
| Probe script | `scripts/probe_endpoints.py` (validation only; `--validate-only` exits 0, default exits 3) |
| CI | `.github/workflows/ci.yml` exists (MCP-0.3); not yet executed on GitHub |
| Tests | 32 offline tests; `pytest` passes locally |
| Local validation | Ruff passed; Mypy passed (33 source files); Pytest passed (32 tests) on Python 3.13 |
| Runnable | Server code present; dev dependencies installed in `.venv` (Python 3.13) |

## S0 tasks

| ID | Owner | Task | Tracker | Actual |
|---|---|---|---|---|
| MCP-0.1 | Gopikasri | Register NCBI API key with shared contact email; add to `.env.example` | Not started | Blocked by Q7 |
| MCP-0.2 | Dharshini | Scaffold `shared/`, `servers/`, `registry/` | In progress | Scaffold implemented and locally validated (ruff, mypy, pytest); next is the PR #3 update and review |
| MCP-0.3 | Dharshini | CI: lint, tests, nightly probe | Not started | CI workflow created; GitHub execution and nightly probe pending |
| MCP-0.4 | Gopikasri | PubMed esearch/efetch spike with fixtures | Not started | Not started |
| BE-0.3 | Dharshini | Hello-world FastMCP server called from Python | Not started | Not started |

## What exists

```text
README.md
requirements.txt            # -e .
pyproject.toml              # Python 3.13; testpaths = ["tests", "servers"]
.env.example
.gitignore
shared/                     # 9 interface-only packages (M22); telemetry excluded
registry/
  sources.yaml              # eutils only, status: pending
  credentials.yaml          # env names and steps only
.github/
  workflows/ci.yml          # PR/push CI; not yet run on GitHub
scripts/
  probe_endpoints.py        # registry validation; --validate-only exits 0, default exits 3
tests/
  test_shared_interfaces.py # 4 offline tests
  test_probe_endpoints.py   # 23 offline tests
servers/
  s01_trial_registry/server.py       # 0 bytes
  s02_literature/                    # health tool, manifest.yaml, DERIVED.md, dirs
    tests/test_health_contract.py    # 5 offline contract tests
  s03_evidence_guidelines/server.py  # 0 bytes
  s08_terminology/server.py          # 0 bytes
```

Only `s02_literature` has a `health` tool; PubMed ESearch/EFetch is future work.
`scripts/build_docs.py` is deferred. `manifests/`, `tests/contract/` and
`registry/probe_results.json` do not exist yet. The CI workflow exists but has
not run on GitHub.

## Next

1. MCP-0.2: update PR #3 with the locally validated changes and attach the
   Ruff, Mypy and Pytest evidence.
2. MCP-0.3: record the first GitHub Actions run, make the checks required and
   add the nightly probe workflow.
3. MCP-0.1: register the NCBI key once Q7 resolves; add the variable name.
4. MCP-0.4: record esearch/esummary/efetch fixtures for PubMed.
5. BE-0.3: hello-world FastMCP server called by the backend MCP client.

## Blockers and risks

| Item | Impact | Mitigation |
|---|---|---|
| GitHub CI not yet executed | Workflow exists but has no GitHub run history | Push the branch, confirm the `checks` job, then make it required |
| Q7 shared contact email | No API registration; no compliant User-Agent | Escalate to programme manager |
| Corporate network blocks NCBI | Local probe fails | Run probe in GitHub Actions |
| `temp/first` merge task | The branch is not visible on `origin` today | Confirm with Dharshini; merge only the registry/docs files needed, never unrelated history |

## Update protocol

Update this file at the end of every session: snapshot, S0 rows, next actions and
blockers. Then update the tracker.
