# HANDOFF.md - clinical-intelligence-mcp

Last updated: 2026-12-04
Owner: Dharshini
Next session: MCP-0.2 scaffold

## Where we are

- The structure merge from PR #1 is on `dev`.
- It contains empty `README.md`, `requirements.txt` and
  `servers/s01|s02|s03|s08/server.py` placeholders. Nothing runs.
- No `shared/`, `registry/`, `manifests/`, `scripts/`, `tests/`, `pyproject.toml`
  or `.env.example` exists yet.
- The backend MCP client and the frontend are waiting on a working s02 server.

## What to do next

1. Complete MCP-0.2: create `pyproject.toml`, `.env.example`, registry YAML
   files, `shared/` interfaces, `scripts/probe_endpoints.py` and the
   `servers/s02_literature/` skeleton with a health tool.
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

If these fail because the files do not exist, complete MCP-0.2 first.

## Gotchas

- The structure merge is placeholder-only. Do not assume a registry or probe
  script exists because a `server.py` filename exists.
- There is no `pyproject.toml` yet; do not add an unrelated build system.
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
