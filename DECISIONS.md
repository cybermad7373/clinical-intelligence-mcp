# DECISIONS.md - clinical-intelligence-mcp

MCP-specific decisions. Platform decisions are in the root `DECISIONS.md`. Add a
row; never rewrite history. Statuses: Accepted, Superseded, Proposed.

## Local decisions

| ID | Date | Decision | Status | Rationale |
|---|---|---|---|---|
| M1 | 2026-12-04 | Python 3.12 + official MCP SDK (FastMCP) | Superseded | Superseded by M21; originally: platform standard, typed tools and STDIO/HTTP transports |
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
| M14 | 2026-12-09 | `manifest.yaml` declares tools under a top-level `tools:` YAML list, one object per tool | Accepted | SPOC decision 2026-12-09; TRD 7.3 defines `name` per tool, so a list avoids a duplicate key |
| M15 | 2026-12-09 | The MCP-0.2 S02 manifest declares only the existing `health` tool; PubMed tools are deferred to the functional phase | Accepted | Scaffold scope; avoids inventing PubMed tool contracts before the ESearch/EFetch phase |
| M16 | 2026-12-09 | `health` is assigned `class: P` as a recorded scaffold exception to TRD 7.2 | Accepted | `class` is mandatory; TRD 7.2 defines P as a source wrapper, and no source-free class exists |
| M17 | 2026-12-09 | `health` uses `permission_class: read`, an empty-object `input_schema`, and the full TRD 7.4 envelope as `output_schema` | Accepted | Health writes nothing, takes no arguments, and `server.py` returns the universal envelope |
| M18 | 2026-12-09 | Manifest schemas use JSON Schema Draft 2020-12 | Accepted | No dialect is documented; 2020-12 matches the `const` and type-array constructs used |
| M19 | 2026-12-09 | `health` execution fields use minimal not-applicable defaults: `timeout: 5`, `retry_policy: none`, `rate_limit: none`, `cost_class: low`, `cache_policy: "off"`, `scope_requirements: []`, `provenance_profile: none`, `licence_requirements: []`, `error_contract: []`, `ui_hints: {}` | Accepted | Health has no I/O, source, licence or UI surface; these values keep all 17 fields present |
| M20 | 2026-12-09 | The 8-15 LLM-visible tool rule (D2/M8) applies to steady-state domain tools, not the scaffold `health` tool | Accepted | A one-tool scaffold manifest would otherwise violate D2 before any domain tool exists |
| M21 | 2026-12-09 | Python 3.13 is the authoritative project baseline, superseding the Python version in M1. `pyproject.toml`, Ruff and Mypy must target Python 3.13, and current project documentation must consistently specify Python 3.13. | Accepted | Confirmed 2026-12-09; M1's 3.12 reference is retained for history only |
| M22 | 2026-12-09 | MCP-0.2 ships interface-level placeholders only (Protocols, type definitions and canonical model shells) for the nine in-scope `shared/` packages; full implementations and P0/P1 adapters are deferred to later phases. `shared/telemetry/` is explicitly excluded from the PubMed Research Assistant POC scope, a documented exception to docs/09-shared-library.md. | Accepted | Scaffold scope; keeps the POC local and lightweight, and separates ports from adapters per docs/11 §1 |
| M23 | 2026-12-10 | Python 3.13 is confirmed as the platform-wide baseline for the backend, MCP and related project documentation, clarifying the scope of M21. The active Python 3.12 baseline statements in root `shared_folder/root/AGENTS.md`, tracker `docs/01-approach.md`, `docs/TRD.md`, `docs/ARCHITECTURE.md` and `docs/12-free-stack-setup.md` are updated to Python 3.13; historical references such as M1 and past-environment notes are preserved. | Accepted | Owner/stage-lead decision on 2026-12-10; one platform runtime avoids a split baseline. Application code and runtime configuration are out of scope for this documentation step. |
| M24 | 2026-12-11 | MCP-1.2 implements `shared/http_client` with async `httpx`, the contact User-Agent, registry timeouts and retries, an HTTPS egress allow-list, typed errors and a mandatory process-local per-host circuit breaker. The registry gains an optional `http:` policy block; `httpx` becomes a runtime dependency; tests use `httpx.MockTransport`. | Accepted | AGENTS.md section 5 and `docs/09-shared-library.md` list "breaker per host" as non-negotiable; the shorter MCP-1.2 tracker summary is not a waiver. Rate limiting (MCP-2.2) and PubMed adapters remain deferred. |
| M25 | 2026-12-12 | MCP-1.3 implements `shared/provenance` with a raw-bytes SHA-256 hasher (`sha256_hex`) and default provenance and envelope builders, preserving the MCP-0.2 dataclasses and protocols. Blank required metadata becomes "Not reported"; `source_updated_at=None` is preserved because the declared type is `str \| None`, while a blank string becomes "Not reported". The pending MCP-1.1 `cip-contracts` models are not redefined. | Accepted | The tracker marks MCP-1.3 as depending on MCP-1.1, which is not started; implementing against the existing ports unblocks MCP-1.4 without inventing contracts. Hashing raw payload bytes keeps the digest tied to the actual upstream response per docs/09. |
| M26 | 2026-12-12 | MCP-2.2 implements `shared/rate_limit` as an in-process asynchronous token bucket. The registry gains an optional `rate_limit_policy` block (`group` plus per-tier `requests`/`per_seconds`) alongside the unchanged human-readable `rate_limit` string. Buckets are keyed by `KeyTier(source_id=<limit group>, tier)`; `eutils` declares `group: ncbi`, and the MCP-2.3 `pmc_idconv` row will join the same group so both share one NCBI budget. One token is consumed per logical HTTP call; internal `shared/http_client` retries are not separately counted. A residual floating-point shortfall of at most `1e-9` token per acquisition is treated as satisfied (the deduction clamps at zero) so the refill boundary cannot produce an unadvanceable sub-ulp sleep; this is a bounded tolerance, not a rate relaxation. Refill uses an effective monotonic timestamp that never decreases, so a clock rollback freezes accrual instead of minting tokens and temporarily reduces throughput. A missing or malformed policy, including non-finite numeric values, fails closed. Distributed limiting (Upstash/Redis) is deferred and P0 assumes a single service instance. Known limitations: rate limiting is process-local, so N instances can allow N times the configured rate; there is no FIFO fairness, no persistence across restarts and no telemetry. The existing `RateLimit`, `KeyTier`, `RateLimiter` and `RateLimitPolicy` interfaces are unchanged; only the `KeyTier` docstring is reworded. | Accepted | AGENTS.md section 5 and docs/09 require registry-driven limits and forbid exceeding the documented 3/10 req/s. NCBI applies its limit per key/email rather than per endpoint, so a per-source key would allow 6 req/s. Follows the MCP-1.2 `http:` precedent for optional registry policy blocks and the M25 precedent for implementing against existing ports. |
| M27 | 2026-12-13 | Tools that issue more than one upstream call expose a single `payload_sha256` by hashing every raw response with `sha256_parts(*parts)`. Each part is framed as an 8-byte big-endian length followed by the raw bytes, then the frames are concatenated in call order and hashed with SHA-256. An empty input hashes the empty byte string. For MCP-2.1 `search_pubmed`, the composite digest is `sha256_parts(esearch_bytes, esummary_bytes)`; when no ESummary call is made (zero-result path), the digest is `sha256_parts(esearch_bytes)`. | Accepted | Plain concatenation is ambiguous (`"a"+"bc" == "ab"+"c"`), so framing is required to make the digest unambiguous. Raw received bytes are hashed without re-serialisation, preserving the MCP-1.3 provenance rule and giving one deterministic audit digest per logical tool response. |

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
