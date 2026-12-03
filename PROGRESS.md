# PROGRESS.md - clinical-intelligence-mcp

Last updated: 2026-12-04
Owner: Dharshini
Task source of truth: `../clinical-intelligence-project-tracker/data/tasks.json`

## Snapshot

| Item | State |
|---|---|
| Branch | `dev` |
| Last merge | PR #1, "Created initial MCP Project structure" (`807314a`) |
| Code | Empty placeholder files only |
| Registry | None |
| Probe script | None |
| CI | None |
| Tests | None |
| Runnable | No |

## S0 tasks

| ID | Owner | Task | Tracker | Actual |
|---|---|---|---|---|
| MCP-0.1 | Gopikasri | Register NCBI API key with shared contact email; add to `.env.example` | Not started | Blocked by Q7 |
| MCP-0.2 | Dharshini | Scaffold `shared/`, `servers/`, `registry/` | Not started | Structure merged (empty files); `shared/`, `registry/`, probe and pyproject still missing |
| MCP-0.3 | Dharshini | CI: lint, tests, nightly probe | Not started | Blocked by MCP-0.2 |
| MCP-0.4 | Gopikasri | PubMed esearch/efetch spike with fixtures | Not started | Not started |
| BE-0.3 | Dharshini | Hello-world FastMCP server called from Python | Not started | Not started |

## What exists

```text
README.md
requirements.txt
servers/
  s01_trial_registry/server.py
  s02_literature/server.py
  s03_evidence_guidelines/server.py
  s08_terminology/server.py
```

`README.md` is this document. `requirements.txt` and the four `server.py` files
are 0 bytes. The directories `manifests/`, `scripts/`, `shared/` and `tests/`
exist locally but are empty and untracked. There is no registry, dependency
manifest, probe or test.

## Next

1. MCP-0.2 completion: `pyproject.toml`, `.env.example`, `shared/` interfaces,
   `registry/sources.yaml`, `registry/credentials.yaml`, `scripts/probe_endpoints.py`
   and the s02 skeleton with a health tool.
2. MCP-0.3: CI with ruff, mypy and pytest; nightly probe workflow.
3. MCP-0.1: register the NCBI key once Q7 resolves; add the variable name.
4. MCP-0.4: record esearch/esummary/efetch fixtures for PubMed.
5. BE-0.3: hello-world FastMCP server called by the backend MCP client.

## Blockers and risks

| Item | Impact | Mitigation |
|---|---|---|
| Placeholder-only scaffold | PubMed slice cannot start | Complete MCP-0.2 |
| Q7 shared contact email | No API registration; no compliant User-Agent | Escalate to programme manager |
| Corporate network blocks NCBI | Local probe fails | Run probe in GitHub Actions |
| `temp/first` merge task | The branch is not visible on `origin` today | Confirm with Dharshini; merge only the registry/docs files needed, never unrelated history |

## Update protocol

Update this file at the end of every session: snapshot, S0 rows, next actions and
blockers. Then update the tracker.
