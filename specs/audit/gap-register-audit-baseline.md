# Brownfield audit baseline

Historical 2026-09-06 audit header, evidence baseline, and external references moved unchanged from the live gap register.

**Audit date**: 2026-09-06
**Upstream anchor**: `main` at `b54dbd3596ab7075ba28676f3194461ae4b48cd5`
**Adoption branch**: `codex/spec-kit-brownfield-adoption`
**Scope**: repository structure, public promises, runtime wiring, dependencies, storage,
tests, CI, current provider contracts, and a safe end-to-end monitoring workflow

## Evidence Baseline

The audit used the current upstream checkout, repository history and issue tracker,
deterministic local commands, and bounded read-only provider probes. No real alert was
sent and no trade was placed.

| Evidence | Result |
|---|---|
| `ruff check src tests` | Pass |
| `ruff format --check src tests` | Fail: `tests/detector/test_size_anomaly.py` |
| `mypy src` | Fail: 5 errors; CI currently ignores this failure |
| Clean `uv sync --all-extras --python 3.11 && uv run pytest -q` on Apple Silicon | 679 passed, 1 skipped, 23 errors because the async database runtime lacks `greenlet` |
| Same test command after diagnostic-only `greenlet` install | 702 passed, 1 skipped |
| Full suite coverage after diagnostic-only install | 88% total; orchestration and database paths remain materially lower |
| Documented PostgreSQL migration command | Fail: no PostgreSQL driver is installed |
| Current public trade source probe | Official public trade query returns wallet-bearing trade rows |
| Configured WebSocket protocol probe | No trade event; subscription envelope does not match the configured channel contract |
| Default primary Polygon endpoint probe | HTTP 401; the documented fallback endpoint responds |
| Latest upstream CI run at the anchor commit | Failed overall because format checking failed |

Primary external references:

- [GitHub Spec Kit guide for existing projects](https://github.com/github/spec-kit/blob/main/docs/guides/existing-projects.md)
- [GitHub Spec Kit agentic SDD workflow](https://github.com/github/spec-kit/blob/main/docs/reference/agentic-sdd.md)
- [Polymarket public trades contract](https://docs.polymarket.com/api-reference/core/get-trades-for-a-user-or-markets)
- [Polymarket API rate limits](https://docs.polymarket.com/api-reference/rate-limits)
- [Polymarket Market WebSocket contract](https://docs.polymarket.com/api-reference/wss/market)
- [Polymarket changelog](https://docs.polymarket.com/changelog/predictions)
- [SQLAlchemy asynchronous installation notes](https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html#asyncio-platform-installation-notes-including-apple-m1)
- [Latest failed upstream CI run](https://github.com/pselamy/polymarket-insider-tracker/actions/runs/27736522053)
- [Open issue #93](https://github.com/pselamy/polymarket-insider-tracker/issues/93)
