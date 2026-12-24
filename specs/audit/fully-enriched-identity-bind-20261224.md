# Fully-enriched identity bind — 2026-12-24

**Warehouse:** `featuring_audit_scratch` (not live `polymarket_tracker`)  
**As-of:** 2026-12-24  
**Featured-code pin after this change:** `b.v26`  
**Stored scratch snapshots:** mixed `b.v1`–`b.v20`; `b.v25` / `b.v26` snapshots: 0  
**Owners:** A-014 / G-052 / G-059  
**Disposition:** producer repair implemented and locally verified; warehouse not rematerialized; gaps stay Open

Scratch was not rematerialized. After this product update lands, the human
packet inspects the unpopulated warehouse and the unre-materialized snapshots.

## Problem

Data.md rematerialized Dune owner with `known_at <= trade_ts`. A late Dune sync
writes `known_at` after every historical scratch fill. That join would leave
owner empty on all 10,788 featured observations after rematerialize.

Fully-enriched bind also copied owner only when the funding payload bound.
Scratch featured trades include 1,913 `pending` / `not_attempted` rows, 3,969
miss rows whose latest dim is not `transfer_logs_v3`, and 221 trade `hit` rows
whose latest dim is `miss`. Those rows would drop owner even after Dune wrote it.

A later covering-row bind still dropped owner when a later funding rewrite
recorded a deposit after the fill. Dune overlay copies that latest payload,
including the later deposit clocks. On the featured cohort, 41 / 10,788
observations on 14 wallets have a latest funding row that does not cover the
fill. That residual is not a development-soak hole. See the soak check below.

## Repair

- `live_as_of` still attaches no later funding or identity dim.
- `fully_enriched` attaches `owner_address`, `wallet_type`, and
  `wallet_created_at` from the latest funding row.
- Identity bind does not require the funding-payload status bind.
- Identity bind does not require that row's deposits to stop at the fill.
- Funding payload, funder, and exactness stay behind the existing status,
  schema, and covering-row gates.

## Soak check — covering-row residual

Featured cohort `n=10,788` on `featuring_audit_scratch`. Sampling rule for the
residual rows: `ORDER BY md5(observation_id || trade_ts)`.

| Fact | Count |
| --- | --- |
| Latest funding row covers the fill | 10,747 |
| Latest funding row does not cover the fill | 41 observations / 14 wallets |
| Of those 41, an earlier covering row exists | 40 |
| Of those 41, no covering row exists | 1 |

The 41 exist because a later funding version recorded a later deposit or
`last_funded_block`. All 14 residual wallets traded again on scratch. This is
not caused by non-continuous development soaks: 36 / 41 already had a first
funding lookup within one hour of the fill, and later deposits in empty tape
hours are on-chain wallet events. Continuous collection would still rewrite
funding after those deposits. G-066 stays Closed.

The `b.v26` repair reads identity from that latest row, so a later top-up
cannot hide Dune owner on an earlier fully-enriched fill.

## Local verification

- Targeted hydrate/identity tests: 12 passed in `tests/ingestor/test_hydrate_funding_snapshot.py`.
- Related Dune, wallet/funding, and config tests: 155 passed.
- `uv run --python 3.13 python scripts/verify.py --profile static`: passed on the landing rerun.
- `uv run --python 3.13 python scripts/verify.py --profile compatibility`: 5016 passed, 20 skipped on the landing rerun.
- `uv run --env-file .env --python 3.13 python scripts/verify.py --profile services`: passed on the landing rerun, including `011_dune_identity_sync_runs` on a disposable database.
- `uv run --locked --group dev python -m quality.verify`: dirty checkout fails gitleaks on ignored local `.env` and `BackupPythonAnywhereFiles/`. A clean worktree of this tree passed on the landing rerun.

## Still open

- Scratch `trade_features` not rematerialized (G-059).
- Paid Dune populate remains deferred.
- G-051 / G-052 / A-014 stay Open.
- `.env.featuring-audit` still pins `ARCHIVE_FEATURE_VERSION=b.v22`.
