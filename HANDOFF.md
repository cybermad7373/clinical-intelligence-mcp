# HANDOFF.md - clinical-intelligence-mcp

Last updated: 2026-12-09
Owner: Dharshini
Next session: MCP-0.2 validation and PR preparation

## Where we are

- MCP-0.2 scaffold is on `feat/MCP-0.2-mcp-scaffold`; `dev` is the base.
- `servers/s02_literature/server.py` exposes only `health`; PubMed
  ESearch/EFetch is future work. The `s01`, `s03` and `s08` `server.py` files
  remain 0 bytes.
- The nine `shared/` packages are interface-only (M22); telemetry is excluded.
  `registry/`, `scripts/probe_endpoints.py`, `tests/`, `pyproject.toml` and
  `.env.example` exist. `scripts/build_docs.py` is deferred.
- The backend MCP client and the frontend are waiting on a working s02 server.

## What to do next

1. MCP-0.2 validation: run `ruff`, `mypy` and `pytest` under Python 3.13, then
   prepare the MCP-0.2 PR. pytest has not been run yet.
2. MCP-0.3: add CI (ruff, mypy, pytest) and the nightly probe workflow.
3. Gopikasri: MCP-0.1 once Q7 resolves - register the NCBI key and add the
   variable name to `.env.example`.
4. Gopikasri: MCP-0.4 - record esearch/esummary/efetch fixtures.
5. BE-0.3: hello-world FastMCP server called from the backend client.

## Commands

```powershell
cd D:\CIP\clinical-intelligence-mcp
git status
git pull --ff-only
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
python scripts\probe_endpoints.py --server s02_literature
pytest
```

The probe validates the registry only (exit 3); `pytest` and the other dev
tools require a Python 3.13 environment with `pip install -e ".[dev]"`.

## Gotchas

- Only `s02_literature` has a `health` tool; do not assume PubMed tools,
  network probing, auth or provenance implementations exist.
- `build_docs.py` is deferred; do not invent an alternative generator.
- `temp/first` is referenced by task MCP-0.2, but it is not visible on `origin`
  today. Confirm with Dharshini before relying on it; merge only needed files.
- Use `httpx`, never `requests`. Send the User-Agent with contact.
- Q7 (shared mailbox) blocks every API registration.
- Run live probes in GitHub Actions if the corporate network blocks NCBI.
- Product docs go in root `docs/`; do not create a second docs tree here.
- Never put secret values in the registry.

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
