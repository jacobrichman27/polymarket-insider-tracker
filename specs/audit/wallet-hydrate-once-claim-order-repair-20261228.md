# Once-per-wallet hydrate and claim-order repair — 2026-12-28

**Warehouse:** `featuring_audit_scratch` (`current_database()` confirmed)  
**As-of:** 2026-12-28 05:13 UTC  
**Featured-code pin after this change:** `b.v29`  
**Stored scratch snapshots:** mixed `b.v1`–`b.v28`; 5,718 `b.v28` rows; `b.v29` rows: 0  
**Featuring pin:** `b.v3` / $2,000  
**Enrichment budget:** `b.v2`, unchanged  
**Latest soak:** soak29, `observed_at` 2026-12-27 19:44:10–2026-12-28 00:44:10 UTC  
**Cohorts:** pending `hydrate_upgrade` jobs n=2,269; pending `regime_upgrade` jobs n=66; wallet rows since the soak29 mark n=1,780; funding rows since the soak29 mark n=2,548  
**Sampling rule:** `ORDER BY md5(observation_id || 'hydrate-once-repair')`, first row in each retirement outcome  
**Live warehouse:** `polymarket_tracker` was not inspected  
**Owners:** G-074 / G-075 / G-054  
**Disposition:** repair landed. Scratch was not changed; the retirement simulation below was rolled back. G-074, G-075, G-069, G-051, and G-047–G-052 stay Open. This note is not human validation.

This note records the repair queued in
[`soak29-enrichment-repair-queue-20261228.md`](./soak29-enrichment-repair-queue-20261228.md).
CodeGraph was unavailable; source search used `rg`. No post-repair
enrichment ran, so the warehouse cannot yet prove `b.v29` behavior.

## Repair

### Wallet hydrate (G-074)

- Later fills reuse a covering truncated partial. Only `hydrate_upgrade`
  walks that wallet again.
- At most one `hydrate_upgrade` is queued per wallet and budget version.
- An upgrade is queued only when the estimated full walk fits the heavy
  cap: one stats page, trade pages of 1,000 rows sized from
  `all_time_pnl.trade_count`, and closed-position pages of 100 rows sized
  from the projected market count.
- The walk stops between pages when the hydrate or wall time cap is spent.
- A queued upgrade stores compressed resume state on the partial row and
  continues from that cursor. The state is removed when the upgrade runs
  or is retired. A failed resume falls back to a fresh walk.
- Each enrichment worker reuses one HTTP client. A failed page is retried
  twice with backoff.
- A failed upgrade keeps the earlier partial.
- A successful upgrade queues `retry` for later partial fills of that
  wallet that have a fully-enriched snapshot at the current pin.
- `live_as_of` stays frozen.

### Claim order (G-075)

- One order at all times: insert (eligible first), `regime_upgrade`,
  `retry`, `classifier_control`, `hydrate_upgrade`. Oldest-first within
  each group.
- At most one `hydrate_upgrade` runs at a time.
- The reserved slot and the 120 s overdue share go to the least recently
  served lower group.
- The catch-up loop retires pending `regime_upgrade` jobs below the
  fill's stored cutoff, and pending upgrades that are duplicates, already
  covered by a hit, already attempted, or too large for the heavy cap.
- Postgres claim transactions disable JIT compilation.

### Soak acceptance checks (G-054)

- `scripts/launch_featuring_soak.py` records whether the funding log
  provider answers and the leftover queue before start.
- `scripts/soak_wall_stopper.py` records the oldest waiting job per
  group, completed funding scan share, and walks per wallet after stop.
- `scripts/monitor_soak_rpc.py` counts funding head-block failures.
- The checks report only and do not block a soak.

## Four checks

**Contract.** `Data.md` asks for one budgeted lifetime hydrate on first
featured sight, time caps, and regime-upgrade backfill.

**Census.** Simulated retirement on stored scratch jobs, rolled back:

| Outcome | Jobs |
| --- | ---: |
| Duplicate upgrade retired | 1,996 |
| Exceeds heavy cap | 144 |
| Already attempted | 24 |
| Already covered by a hit | 18 |
| Upgrade kept | 87 |
| Regime upgrade below cutoff | 0 |

Of the 87 kept upgrades, 15 are on `b.v2` fills from 2026-12-12 to
2026-12-18. Claim selection on scratch took about 0.04 s.

The after-stop report for soak29 shows 0 of 2,548 funding scans
completed and 1,780 walks on 479 wallets (mean 3.7, max 180).

**Unbiased sample.**

- Kept: `27d203c0733257aafb3b489b3144bf394d37005827d0ea53dc350ae8b55d95c2`,
  fill 2026-12-17 23:51:27 UTC. Partial with 34,840 fills and 2,307
  markets; estimate 60 pages.
- Exceeds cap: `e87a1723a9a86a72bf67d70bac5cc4be8568dddd2a2e65ffe4648b88a6e26bfc`,
  fill 2026-12-26 23:35:34 UTC. 767,636 fills; estimate 980 pages.
- Already hit: `02ac2aa5de385e6912eb19a53320ee893d74e96ef27d3d0079fdc9d72f5cd300`,
  fill 2026-12-26 18:52:40 UTC. Covering hit horizon is 2026-12-14
  14:16:18 UTC.
- Already attempted: `6fb1b3ac768a6bd7f9c998f8a9833e2d1bbdaf6f2aa26bcefa30576a9059b263`.
- Duplicate: `dfb9bd15a9f188999acbcd4ec1332cc6186fd9035fa583bc36cd68c82d1fe99d`.

**Disposition.** Land the repair, then use the next soak to prove it.

## Local verification

- New tests: `tests/ingestor/test_wallet_hydrate_once.py`,
  `tests/ingestor/test_enrichment_claim_groups.py`,
  `tests/ingestor/test_soak_acceptance.py`.
- `scripts/verify.py --profile static`: passed.
- `scripts/verify.py --profile compatibility`: 5,113 passed, 20 skipped.
- `scripts/verify.py --profile services`: passed.
- `quality.verify` was not run on this dirty checkout. The changed
  `storage/repos.py` claim lines are covered by the storage tests.

## Still open

- Two workers that start on a new wallet at the same moment can both walk it.
- A fill enriched after a later fill of the same wallet has no covering
  row and walks again.
- Wallets whose only partial predates this change do not get a new upgrade.
- Resume depends on the Data API accepting an older cursor.
- G-070–G-073 and G-076 were not started.
- Scratch `trade_features` not rematerialized (G-059).
- Owner-review canvas waits until this product update lands.

## Follow-up: size of the remaining limits — 2026-12-28

Measured on `featuring_audit_scratch` over completed soak29 enrichment
jobs other than `hydrate_upgrade`. A fresh wallet is one with no covering
wallet row when its first soak29 job started.

| Limit | Measured |
| --- | ---: |
| Fresh wallets | 375 of 655 |
| Fresh wallets with an overlapping job | 27 |
| Overlapping jobs and their worker time | 33 jobs, 0.47 of 28.4 worker-hours |
| Fresh wallets later enriched for an earlier fill | 16 |
| Stored truncated partials that fit the heavy cap | 74 of 185 |
| Those with no upgrade queued or run | 0 |

All 16 out-of-order cases came from `regime_upgrade` jobs for older fills.
Nine followed an `insert_time` job, with a median gap of about 12 days.

Disposition: these limits are accepted for this repair and are not queued
as separate work. The 15 kept upgrades on `b.v2` fills will re-enrich
those fills on the next soak unless they are retired first.
