# Hydrate / funding snapshot honesty — A-013 / A-014 / G-051

**Warehouse:** `featuring_audit_scratch`  
**As-of:** 2026-12-24 03:22 UTC  
**Featured-code pin at inspection:** `b.v22`  
**Scratch `trade_features` pin inspected:** `b.v20` (newest stored pin; 1,782 live + 1,782 fully_enriched)  
**Cohort:** featured distinct observations with both `b.v20` contracts  
**Sampling rule:** featured `b.v20` rows `ORDER BY md5(observation_id || trade_ts)`, first rows with live Useful `lifetime_skill_pvalue` present  
**Live warehouse:** `polymarket_tracker` was not inspected for this repair  

This note records the 2026-12-24 scratch disagreement and the producer repair.
It does not rematerialize `trade_features`, does not close G-047–G-052, and is
not human validation. CodeGraph was unavailable; source search used `rg`.

## What disagreed

On `b.v20` featured rows:

| Check | Count |
| --- | ---: |
| Live Core `wallet_hydrate_status=not_attempted` | 1,782 / 1,782 |
| Live Core hydrate `field_status=ok` with that `not_attempted` value | 1,782 / 1,782 |
| Live Useful `lifetime_skill_pvalue` present | 195 / 1,782 |
| Live Useful `size_vs_wallet_median` present | 197 / 1,782 |
| Live vs FE Core hydrate disagree | 1,782 / 1,782 |
| FE Core vs Useful skill disagree | partial 24 skill `ok`; skipped_budget 6 skill `ok`; hit 80 `gated_hydrate` |
| `trades.wallet_hydrate_status` vs live Core | 1,782 / 1,782 |
| Latest `wallets.known_at` after `trade_ts` | 1,293 / 1,782 |
| Latest vs as-of wallet hydrate disagree | 403 / 1,782 |
| Latest `proxy_funding.known_at` after `trade_ts` | 1,097 / 1,782 |
| Latest vs as-of funding status disagree | 310 / 1,782 |

`live_as_of` is frozen at receipt, before this fill's funding and hydrate arms.
Live Core `not_attempted` is the honest freeze value. The leak is Useful reading
the latest wallet dim, publishing lifetime skill, and rewriting
`trades.wallet_hydrate_status` after Core snapshot.

## Unbiased samples

First md5 live rows with Useful skill present:

| observation_id | trades hydrate | live Core | live skill | FE Core |
| --- | --- | --- | --- | --- |
| `350ed47a…840f` | `hit` | `not_attempted` | 0.635 | `hit` |
| `773f6e8a…ddef` | `hit` | `not_attempted` | 0.060 | `hit` |
| `cd72c43d…0ca6` | `hit` | `not_attempted` | 1.37e-11 | `hit` |

Those live skill values match the later FE skill. The live snapshot is not a
trade-time claim.

## Repair

- Core and Useful load one `hydrate_funding_snapshot` for the same
  `order_as_of_contract`.
- `live_as_of` uses the trade-arm status at freeze and attaches no later dim.
- `fully_enriched` stays retrospective: trade arm first, covering dim only when
  the status class matches and the dim history stops at this fill.
- Useful no longer rewrites `trades.wallet_hydrate_status`.
- `not_attempted` / `pending` status echo is no longer `field_status=ok`.
- Featured-code pin is `b.v23` so new snapshots do not mix with `b.v22`.
- Scratch `trade_features` were not rematerialized.

## Four checks

1. **Contract.** One contract must not disagree with itself. Later lookups must
   not leak onto `live_as_of`. Lifetime primary use still requires snapshot
   `wallet_hydrate_status=hit`.
2. **Census.** The `b.v20` mixes above are the stored disagreement.
3. **Unbiased sample.** First md5 live rows with Useful skill, joined to trades
   and FE Core.
4. **Disposition.** Repair the producers. Keep mixed-pin snapshots stale until
   G-059. Leave G-051 Open. Dune identity stays the next queue item.

## Disposition

| Finding | Keep / repair / exclude / register |
| --- | --- |
| Live Core `not_attempted` at receipt freeze | Keep as the live contract. |
| Live Useful skill while Core is `not_attempted` | Repair. |
| Useful rewrite of `trades.wallet_hydrate_status` | Repair. |
| FE Core vs Useful hydrate disagreement | Repair. |
| Latest dim `known_at` after `trade_ts` | Keep labeled on retrospective FE; do not leak onto live. |
| Latest wallet last trade after the subject fill | Repair. 625 / 1,782 featured rows; 96 of those already have FE hydrate `hit`. |
| Latest funding deposit after the subject fill | Repair. 3 / 1,782 featured rows. |
| Sibling sync rewriting earlier trades to a later dim status | Repair. 59 trades are `hit` while stored FE hydrate is not. |
| Rematerialize writing one payload to both contracts | Repair. Live and fully-enriched must be built separately. |
| Mixed-pin scratch snapshots | Keep stale until G-059. |
| G-051 / A-013 / A-014 | Remain Open. |

## Remaining producer repair

Fully-enriched bind, hydrate reuse, and funding reuse now take the latest dim
whose history stops at this fill. Sibling honesty sync updates only the
subject trade. `scripts/core_rematerialize_snapshots.py` builds separate
`live_as_of` and `fully_enriched` payloads. Scratch snapshots were not
rematerialized.

## Follow-up — 2026-12-24

The hydrate landing left Dune identity as the next queue item. Owner decision
later the same day: paid Dune populate waits until just before the continuous
research run. Fully-enriched identity bind was then repaired locally under
`b.v26`. That later queue change does not rewrite this hydrate evidence
and does not close G-051.
