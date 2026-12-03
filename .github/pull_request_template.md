## Task

- Task ID:
- Tracker / issue:
- Owner / reviewer:

## What changed

<!-- Adapter, tool, shared module or registry change; why; which source. -->

## Source and licence

- Source ID:
- Tier and `cost`:
- Terms checked: yes / no (explain)
- Cache policy:
- Rate limit:

## Contract impact

- [ ] None
- [ ] Tool manifest / JSON Schema
- [ ] `shared/schemas/` or `cip-contracts` mirror
- [ ] Environment variables (`.env.example` updated)
- [ ] Registry rows (`sources.yaml`, `credentials.yaml`)

## Checks

- [ ] `ruff check .`
- [ ] `mypy shared servers`
- [ ] `pytest`
- [ ] Recorded fixtures added
- [ ] Live probe run (or scheduled in Actions)
- [ ] Envelope includes provenance, SHA-256, warnings and `partial`
- [ ] Error paths mapped to the error contract
- [ ] No LLM calls, prompt access, server-to-server calls or tenant data
- [ ] No secrets in code, YAML or logs

## Docs and tracker

- [ ] Generated docs rebuilt in root `docs/` (not hand-edited)
- [ ] Tracker status, actual end date and PR link updated
- [ ] `PROGRESS.md` / `HANDOFF.md` updated if the state changed
