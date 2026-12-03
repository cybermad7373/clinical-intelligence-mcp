# DECISIONS.md - clinical-intelligence-mcp

MCP-specific decisions. Platform decisions are in the root `DECISIONS.md`. Add a
row; never rewrite history. Statuses: Accepted, Superseded, Proposed.

## Local decisions

| ID | Date | Decision | Status | Rationale |
|---|---|---|---|---|
| M1 | 2026-12-04 | Python 3.12 + official MCP SDK (FastMCP) | Accepted | Platform standard; typed tools and STDIO/HTTP transports |
| M2 | 2026-12-04 | Async HTTPX only; never `requests` | Accepted | PMC returns 403 to `requests` |
| M3 | 2026-12-04 | `registry/sources.yaml` and `credentials.yaml` are the single source of truth | Accepted | D15; generated docs cannot drift |
| M4 | 2026-12-04 | STDIO locally; in-process in P0; streamable HTTP with mTLS in P1 | Accepted | D19; free-tier capacity |
| M5 | 2026-12-04 | Every tool returns the universal envelope with provenance and SHA-256 | Accepted | TRD 7.4; citations and trust |
| M6 | 2026-12-04 | Product documentation stays in root `docs/`; this repo holds code and operating files only | Accepted | D14 and A5 |
| M7 | 2026-12-04 | Build `s02_literature` first; no breadth before the PubMed slice works | Accepted | v0.1 milestone |
| M8 | 2026-12-04 | Tools are task-shaped, 8-15 per server; no raw HTTP passthrough | Accepted | D2; tool-selection accuracy |
| M9 | 2026-12-04 | No secret values in the registry or repository; names and steps only | Accepted | Secrets policy |
| M10 | 2026-12-04 | Every call sends a User-Agent with the shared contact email | Accepted | D5; CMS/CDC reject bare UAs |
| M11 | 2026-12-04 | Free-only: enable a source only when use, including commercial use, needs no payment | Accepted | D16 |
| M12 | 2026-12-04 | Derived tools require `DERIVED.md` and reference vectors | Accepted | Reproducibility and honesty |
| M13 | 2026-12-04 | The merged s01/s02/s03/s08 `server.py` files and `requirements.txt` are empty placeholders, not implemented functionality | Accepted | Prevents agents and reviewers assuming working code; MCP-0.2 completes them |

## Inherited decisions that shape this repo

| ID | Decision |
|---|---|
| D2 | 8-15 LLM-visible tools per server |
| D4 | Python, official MCP SDK, HTTPX |
| D5 | Full User-Agent with contact |
| D8 | No captcha bypass or terms violation |
| D11 | PMC OA Service replaced by OAI-PMH + BioC + datasets |
| D13 | Licensed adapters hidden until active |
| D15 | Registry is the source of truth |
| D16 | Free-only P0 |
| D19 | In-process MCP in P0 |
| D22 | P0 holds public data and synthetic documents only |

## Open questions

| ID | Question | Impact |
|---|---|---|
| Q1 | WHO ICTRP licence | Trial-registry coverage |
| Q2 | SNOMED CT licence | Terminology server |
| Q3 | MedDRA licence | Safety server |
| Q7 | Shared contact email | Every API registration and User-Agent |
| Q9 | InfoSec approval and data classes | Any non-public adapter |

## Template

```markdown
| M13 | YYYY-MM-DD | What was decided | Accepted | Why |
```
