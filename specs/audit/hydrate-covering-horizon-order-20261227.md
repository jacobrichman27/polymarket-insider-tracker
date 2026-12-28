# Hydrate covering-horizon order — 2026-12-27

**Warehouse:** `featuring_audit_scratch`  
**As-of:** 2026-12-27 18:23–18:24 UTC  
**Featured-code pin on `main`:** `b.v27`  
**Featured-code pin on the unlanded G-069 branch:** `b.v28`  
**Stored scratch snapshots:** mixed `b.v1`–`b.v26`; soak28 finished snapshots are `b.v26`  
**Featuring pin:** `b.v3` / $2,000  
**Latest soak:** soak28, `observed_at` 2026-12-27 01:46:54–03:46:54 UTC  
**Cohorts:** `featuring_reason=eligible` n=11,344; soak-window eligible n=543; current-featuring eligible `b.v3` n=2,916; `classifier_control` n=4,109  
**Sampling rule:** `ORDER BY md5(observation_id || observed_at::text || 'covering-horizon-clock-dive-20261227')`, then first rows in the named strata  
**Live warehouse:** `polymarket_tracker` was not inspected  
**Owners:** G-072 / G-051 / A-013  
**Disposition:** register the covering-row order defect. Do not rematerialize scratch. Do not re-enrich stored soak stamps. Do not start G-070, G-071, 008, Dune, or research from this note. G-051 and G-047–G-052 stay Open. This note is not human validation.

This note records a leftover found while re-checking the covering-horizon
clock dive. CodeGraph was unavailable; source search used `rg`. The covering
predicate used here is the repaired G-069 rule: cover only when
`event_horizon_at` is set and `<= trade_ts`. Stored wallet dims were not
rewritten.

## Problem

`wallet_as_of_trade` walks wallet rows by `known_at` descending and keeps
the first row whose horizon covers the fill. That prefers the latest
write, not the covering row whose horizon is closest to the fill.

A later enrichment of an older fill writes a new wallet row whose
`known_at` is now and whose `event_horizon_at` is that older fill. For a
later fill, that older-horizon row still covers, so it becomes the
covering dim and hides a covering hit whose horizon is later.

The later write is usually a delayed `regime_upgrade` of an old fill.
The old fill's walk is correct for that old fill. The defect is the
later fill's covering selector.

G-069 stops null-horizon cover-all. It does not stop a later
older-horizon hit from replacing a better covering hit. G-071 still
needs the archive-fill combine after the chosen covering horizon. If
the selector first picks the wrong covering hit, G-071 would add
archive fills after a stale horizon and still miss the later hydrate
snapshot that already counted those trades.

## Four checks

**Contract.** Lifetime hydrate is as-of history before this fill.
Choosing the latest covering write is not the same as choosing the
covering snapshot that stops closest to this fill. `live_as_of` stays
frozen.

**Census.** Wallet rows n=10,908. Latest `known_at` 2026-12-27
03:46:36 UTC. Writes after that stamp: 0.

45 wallet rows on 36 wallets have a later `known_at` and an earlier
`event_horizon_at` than the previous row. All 45 match finished
enrichment of a fill whose `trade_ts` equals the rewritten horizon.
40 of those 45 match `regime_upgrade`.

Repaired covering join, then compare the chosen hit to the covering
row with the latest horizon that still stops at the fill:

| Cohort | Covering `hit` | Chosen hit hides a later covering horizon | Fill-horizon hit exists but earlier horizon chosen |
| --- | ---: | ---: | ---: |
| Warehouse-wide eligible | 4,857 | 223 | 40 |
| Soak28 eligible | 310 | 42 | 2 |
| Current `b.v3` eligible | 1,675 | 170 | 22 |
| Classifier-control | 492 | 0 | 0 |

**Unbiased sample.** See below.

**Disposition.** Repair the covering-row order before G-071 and before
G-059 rematerialize. Keep the G-069 covering predicate. Register G-072.

## Unbiased samples

Eligible first md5 shadowed covering hit
`578e6499af718554e2e8f7e0f78385a29eec313fb255734120c66b9678fe1e88`,
fill 2026-12-26 18:40:46 UTC, trade hydrate `hit`, `b.v3`. Chosen
covering hit `known_at` 2026-12-27 02:33:10 UTC, horizon 2026-12-12
20:47:17 UTC, `trade_count=56`. A covering hit from 2026-12-18 17:50:29
UTC has horizon 2026-12-18 17:49:33 UTC and `trade_count=581`. Stored
`b.v26` fully-enriched `lifetime_trades` is 581, from the 2026-12-18
snapshot, not from the later rewrite. The 2026-12-27 rewrite finished
`regime_upgrade` work on old fill
`357a8845874fafb22bd23ba62cc668c2b65836f9ccab539a08a604f9bd47b2db`.

Eligible first fill-horizon hit hidden by a later older-horizon row
`9cf691b252857011a848e391629a6783914fff76e91adf60055da514f3f1974a`,
fill 2026-12-26 18:42:25 UTC. The fill's own walk at 2026-12-26
22:25:07 UTC wrote horizon equal to the fill and `trade_count=2633`.
Stored `b.v26` fully-enriched lifetime is 2633. A later rewrite at
2026-12-27 00:30:57 UTC stored horizon 2026-12-15 21:48:05 UTC and
`trade_count=1044`. That rewrite finished `regime_upgrade` on old fill
`6d3f3daa7ed1d07e298e7a560d3af0d0a0221d7554cc626f160ce19f9d40b980`.
A rematerialize on the current selector would replace 2633 with 1044.

## Root cause

1. Completed hydrate persist writes the walked fill's `trade_ts` as the
   horizon and `now` as `known_at`.
2. Delayed work on an old fill therefore writes a new row with an old
   horizon.
3. Covering selection keeps the newest `known_at` among covering rows.
4. A later fill then binds that older snapshot and can lose a covering
   hit whose horizon is closer to the fill.

## Proposed repair

Among wallet rows that cover the fill, choose the latest
`event_horizon_at`, then the latest `known_at`. Do not let a later
walk of an older fill replace a covering hit whose horizon is closer
to this fill.

Repair this selector after G-069 lands and before G-071. A rematerialize
that only repairs G-069, G-070, and G-071 can still bind a later
older-horizon rewrite.

## Still open

- G-072 is registered and not repaired.
- G-069 local repair is not landed.
- G-070 funding covering clocks stay queued and were not started.
- G-071 later-fill lifetime rebuild stays queued and was not started.
  A later follow-up expanded that repair to markets and closed-position
  fields. Evidence
  [`hydrate-later-fill-markets-closed-20261227.md`](./hydrate-later-fill-markets-closed-20261227.md).
- Scratch `trade_features` not rematerialized (G-059).
- Stored soak28 stamps stay. Owner decision 2026-12-27: those rows are
  testing-only.
- G-051 / A-013 stay Open.
- G-047–G-052 stay Open.

## Registration follow-up — 2026-12-28

This note was written before G-069 landed. G-069 is now on `main`
`078e445` under `b.v28`. The finding is registered in the gap register
with the soak29 repair queue. Soak29 evidence and the current repair
order are in
[`soak29-enrichment-repair-queue-20261228.md`](./soak29-enrichment-repair-queue-20261228.md).

Soak29 also found 13 eligible fills whose closest covering row is
`partial` while an earlier covering row is `hit`. The selector should
choose the closest covering `hit` when one exists, and otherwise the
closest covering row.
