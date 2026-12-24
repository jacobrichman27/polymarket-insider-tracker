# Dune identity and curated exact first-funding — 2026-12-24

**Warehouse:** `featuring_audit_scratch` (not live `polymarket_tracker`)  
**As-of:** 2026-12-24  
**Featured-code pin after this change:** `b.v24` writer; identity-bind repair is `b.v26`  
**Stored scratch snapshots:** mixed `b.v1`–`b.v20`; `b.v23` / `b.v24` / `b.v25` / `b.v26` snapshots: 0  
**Owners:** A-014 / G-052 / S-004  
**Disposition:** writer implemented; live populate deferred until just before the continuous research run; gaps stay Open

## What landed in code

Bulk Dune sync reads `polymarket_polygon.users_address_lookup_v2` for wallets already in local `trades` / `proxy_funding`. It does not call Dune per fill. Transfer logs remain the live miss path.

The writer appends `proxy_funding` versions for:

- `owner_address`, `wallet_type`, `wallet_created_at`
- curated external first fund with `funding_source=dune`, `first_funding_exact=true`, `exactness_reason=dune_curated_first_fund`

Protocol contracts are not stored as `first_funder`. Identity overlay keeps Transfer last-deposit clocks and `transfer_logs_v3` when those facts already exist. A later inexact Transfer rescan does not demote a curated exact first fund. Exact first-funder cohorts use event time before `trade_ts`, including a Dune row whose `known_at` is after the fill.

`scripts/sync_dune_identity.py` requires `--i-am-using-disposable-db`, refuses live `polymarket_tracker`, and fails closed without `ARCHIVE_DUNE_API_KEY`. Tests use fakes and do not contact Dune.

## Scratch census before any live Dune sync

Inspection warehouse `featuring_audit_scratch`. No Dune key is configured in `.env`, `.env.featuring-audit`, or `.env.example`.

| Fact | Count |
| --- | --- |
| Distinct trade wallets | 62,086 |
| `proxy_funding` rows / wallets | 6,649 / 3,080 |
| `owner_address` non-null | 0 |
| `wallet_type` non-null | 0 |
| `first_funding_exact=true` | 0 |
| Featured `b.v20` fully_enriched owner fill | 0 / 1,782 |
| Featured `b.v20` fully_enriched exact first-funding | 0 / 1,782 |

These zeros are the pre-sync warehouse. They are not evidence that the writer failed.

## Owner decision — 2026-12-24

Do not start a Dune trial or paid plan during development. The writer can stay in code without a live key. Live scratch populate waits until just before the continuous research run, then the research rematerialize. G-058 is the next development step. 008 specify does not wait on the paid sync. Cluster studies and G-052 identity close still wait on owner or exact first-funding.

## Still open

- No live scratch sync until the deferred Dune populate. Do not start that paid step during earlier development.
- Scratch `trade_features` not rematerialized (G-059). Research rematerialize waits on the deferred Dune populate.
- G-051 / G-052 / A-014 stay Open.
- Fully-enriched identity bind repaired 2026-12-24 under `b.v26`: owner comes from the latest funding row. See [`fully-enriched-identity-bind-20261224.md`](./fully-enriched-identity-bind-20261224.md).
- `.env.featuring-audit` still pins `ARCHIVE_FEATURE_VERSION=b.v22`.
