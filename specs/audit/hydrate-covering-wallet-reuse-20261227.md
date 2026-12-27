# Hydrate covering-wallet reuse — 2026-12-27

**Warehouse for the diagnosed bug:** `featuring_audit_scratch`  
**As-of:** 2026-12-27  
**Featured-code pin after this change:** `b.v27`  
**Stored scratch snapshots:** mixed `b.v1`–`b.v26`; soak28 finished snapshots are `b.v26`  
**Owners:** G-051 / A-013  
**Disposition:** producer repair implemented; warehouse not rematerialized; owner decision 2026-12-27: stored soak stamps stay because those rows are testing-only; G-051 stays Open

This note records the hydrate reuse repair. It does not rematerialize
`trade_features`, does not rewrite stored soak28 trade stamps, does not
close G-047–G-052, and is not human validation. CodeGraph was unavailable;
source search used `rg`.

## Problem

Hydrate reuse copied an unordered sibling trade stamp (`LIMIT 1`, no
`ORDER BY`) whenever the covering wallet allowed reuse. Funding already
stamped the covering dim. Fully-enriched follows the trade stamp, so
lifetime stayed gated when a covering `hit` existed.

Soak28 join dive on `featuring_audit_scratch` / `b.v26` / `b.v3` / $2,000
found 57 eligible `partial` stamps and 6 `skipped_budget` stamps against a
covering `hit`. Evidence
[`soak28-full-field-join-dive-20261227.md`](./soak28-full-field-join-dive-20261227.md).

## Repair

- Hydrate reuse stamps the covering wallet status for this fill.
- A covering `hit` is not replaced by a sibling `partial` or
  `skipped_budget`.
- Truncated partial dims and hit rows missing `lifetime_is_first_trade`
  still block reuse.
- A later-horizon wallet is not reused for an earlier fill.
- `live_as_of` stays frozen.

## Owner decision — stored soak stamps

Owner decision 2026-12-27: stored soak28 stamps stay. Those rows are
development test tape. Do not re-enrich or rematerialize them for this
repair. Primary study waits on continuous collection.

## Local verification

- Failing regression first: covering `hit` plus sibling `partial` stamped
  `partial`; covering `hit` plus sibling `skipped_budget` stamped
  `skipped_budget`.
- After the repair, `tests/ingestor/test_enrichment_arm_reuse.py` covers
  covering-hit reuse, covering-partial reuse, later-horizon skip, S-027
  missing first-trade block, and truncated-partial block.
- `uv run python scripts/verify.py --profile static`: passed.
- `uv run python scripts/verify.py --profile compatibility`: 5082 passed,
  20 skipped.
- `uv run --env-file .env python scripts/verify.py --profile services`:
  passed.
- `uv run --locked --group dev python -m quality.verify`: dirty checkout
  fails gitleaks on ignored local `.env` and `BackupPythonAnywhereFiles/`.
  A committed-tree plus this branch's new files scan found 0 leaks.

## Still open

- Scratch `trade_features` not rematerialized (G-059).
- Stored soak28 hydrate stamps stay. Owner decision 2026-12-27: those
  rows are testing-only.
- G-051 / A-013 stay Open until A-013 evidence exists.
- After this product update lands, the owner-review canvas waits on
  newly enriched rows. Stored soak stamps are not proof of the repair.
- Covering-horizon join is a separate leftover. Only hits write
  `event_horizon_at`. Registered G-069. Evidence
  [`hydrate-covering-horizon-20261227.md`](./hydrate-covering-horizon-20261227.md).
- Funding covering clocks are a separate leftover. Missing clocks cover
  every fill. Registered G-070. Evidence
  [`funding-covering-clocks-20261227.md`](./funding-covering-clocks-20261227.md).
