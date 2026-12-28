# Hydrate later-archive-fill combine — 2026-12-27

**Warehouse:** `featuring_audit_scratch`  
**As-of:** 2026-12-27 18:19–18:24 UTC  
**Featured-code pin on `main`:** `b.v27`  
**Featured-code pin on the unlanded G-069 branch:** `b.v28`  
**Stored scratch snapshots:** mixed `b.v1`–`b.v26`; soak28 finished snapshots are `b.v26`; `b.v27` / `b.v28` snapshots: 0  
**Featuring pin:** `b.v3` / $2,000  
**Latest soak:** soak28, `observed_at` 2026-12-27 01:46:54–03:46:54 UTC  
**Cohorts:** `featuring_reason=eligible` n=11,344; soak-window eligible n=543; current-featuring eligible `b.v3` n=2,916; `classifier_control` n=4,109  
**Sampling rule:** `ORDER BY md5(observation_id || observed_at::text || 'covering-horizon-clock-dive-20261227')`, then first rows in the named strata  
**Live warehouse:** `polymarket_tracker` was not inspected  
**Owners:** G-071 / G-051 / A-013  
**Disposition:** register the missing later-archive-fill combine. Do not rematerialize scratch. Do not re-enrich stored soak stamps. Do not start G-070, 008, Dune, or research from this note. G-051 and G-047–G-052 stay Open. This note is not human validation.

This note records the follow-up dive after the local G-069 covering-horizon
repair. CodeGraph was unavailable; source search used `rg`. The covering
join used here is the repaired rule: cover only when `event_horizon_at` is
set and `<= trade_ts`. Stored wallet dims were not rewritten.

## Problem

`Data.md` says later trades combine the first hydrate with later archive
fills. `lifetime_trades` adds archive fills after the snapshot.
`lifetime_last_trade_ts` takes the hydrate clock, then the max with later
archive fills `< trade_ts`. `lifetime_volume_usdc` does the same add.

The repaired covering join still lets an earlier hit cover a later fill
when that hit's horizon is `<= trade_ts`. Reuse then stamps that earlier
`hit` and does not walk again. Core `lifetime_trades` copies the covering
payload `trade_count`. Useful copies payload `last_trade_ts` and
`lifetime_volume_usdc`. Neither path adds the archive fills between the
covering horizon and this fill.

A covering hit whose horizon is before the fill therefore stops leaking
later history, and still undercounts this fill's lifetime whenever the
wallet traded in between.

## Four checks

**Contract.** Covering with `event_horizon_at <= trade_ts` matches the
G-069 leakage bar. Publishing that earlier hit's counts as this fill's
lifetime does not match `Data.md` lifetime construction. `live_as_of`
stays frozen and does not attach these dims.

**Census.** Wallet hits n=3,263. 693 hits have the current payload keys.
2,570 hits omit `last_trade_ts`. 3 hits store the key as null. No hit has
`last_trade_ts` equal to or after its own `event_horizon_at`. The walk
`end` is `trade_ts - 1s`, so a covering hit's last-trade clock does not
include the walked fill.

Repaired covering join on stored rows:

| Cohort | Covering `hit` | Horizon = fill | Horizon before fill | Earlier horizon with later archive fills |
| --- | ---: | ---: | ---: | ---: |
| Warehouse-wide eligible | 4,857 | 1,922 | 2,935 | 2,693 |
| Soak28 eligible | 310 | 29 | 281 | 271 |
| Current `b.v3` eligible | 1,675 | 443 | 1,232 | 1,131 |
| Classifier-control | 492 | 353 | 139 | 139 |

Eligible earlier-horizon covering hits: median lag 87,804 s, median 23
intervening archive fills, max 4,548. Covering `last_trade_ts` after or
equal to the fill: 0. Eligible covering hits with a current payload:
2,030. Eligible covering hits with a stale payload: 2,827.

Stored fully-enriched `lifetime_trades` equals the covering hit
`trade_count` on 3,505 eligible fills. 1,539 of those still have later
archive fills after the covering horizon. Only 1 stored row equals
covering count plus those intervening fills.

**Unbiased sample.** See below.

**Disposition.** Repair the later-archive-fill combine before G-059
rematerialize. Keep the G-069 covering rule. Do not treat missing
`last_trade_ts` on an old hit as a covering leak. Register G-071.

## Unbiased samples

Eligible first md5
`99dbd85b13b85c1960c19246cfeb0a771c43eff754b675b5a47787138aa79158`,
fill 2026-12-14 19:23:36 UTC, trade hydrate `hit`, `b.v2`. Covering hit
horizon 2026-12-14 19:23:28 UTC, `trade_count=1239`, `last_trade_ts`
null, payload missing current keys. One archive fill sits between that
horizon and this fill. Stored `b.v16` fully-enriched `lifetime_trades`
is 1239.

Soak first md5
`7446041beef3ab8a07b95ce39c585b4b13efe33810862c8a3a02b64435166523`,
fill 2026-12-27 03:06:46 UTC, trade hydrate `partial`. Latest wallet is a
truncated partial with a null horizon. Repaired covering dim: none.
Stored `b.v26` fully-enriched hydrate is `partial` and `lifetime_trades`
is null.

Eligible first earlier-horizon hit with no intervening archive fill
`faaaceded58f1a05954d6044ab3ec1a628acdd0d51e45838d18a04e8ad6d4f51`,
fill 2026-12-27 03:31:16 UTC. Covering hit horizon 2026-12-27 03:25:58
UTC, `trade_count=34`, last trade 2026-12-26 03:28:31 UTC. Stored
`b.v26` fully-enriched `lifetime_trades` is 34. Scratch has no later
archive fill in that 318 s window. Off-tape Polymarket trades in the
same window cannot be counted here.

Soak first earlier-horizon hit
`7804a77be12193e9962810e92ca39d975a6ab24825d10e16332dfd2ad7c6376b`,
fill 2026-12-27 02:38:16 UTC, trade hydrate `hit`. Covering hit horizon
2026-12-25 22:27:34 UTC, `trade_count=12856`, last trade 2026-12-25
22:22:43 UTC. 227 archive fills sit between that horizon and this fill.
Stored `b.v26` fully-enriched `lifetime_trades` is 12856 and
`lifetime_last_trade_ts` is the hydrate clock, not the later archive
max.

Current `b.v3` first stored-equal sample
`ce0d17e429973810360b72bfa632412820542757df5b21cb07b5006eb91132af`,
fill 2026-12-26 23:10:10 UTC. Covering count 3856, horizon 2026-12-26
23:01:41 UTC, 23 intervening archive fills, stored lifetime 3856.

## Root cause

1. Covering reuse treats an earlier hit as reusable for a later fill.
2. Core and Useful copy that hit's hydrate counts and last-trade clock.
3. Archive fills after the snapshot are loaded for cadence and median,
   not added to lifetime.
4. G-069 makes this more visible: recovered covering hits are often
   earlier walks that a later null-horizon partial had hidden.

## Proposed repair

When the covering hit's horizon is before this fill, add later archive
fills with `trade_ts` in `(horizon, fill)` to `lifetime_trades`,
`lifetime_markets`, `lifetime_volume_usdc`, and `lifetime_last_trade_ts`.
Keep archive-path concentration on its own ledger. Do not silently fall
back from hydrate to archive-only volume.

A later follow-up found that this summary add is not complete later-fill
lifetime. `wallets` stores counts, not hydrate source rows.
`lifetime_markets` cannot be unioned from a stored `market_count`.
Closed-position wins, skill, and PnL are copied from the earlier
snapshot. Eligible: 1,543 stored later-fill rows copy covering
`lifetime_markets` while intervening archive markets exist; 1,773 copy
covering `resolved_bets`. Expand the G-071 repair bar. Evidence
[`hydrate-later-fill-markets-closed-20261227.md`](./hydrate-later-fill-markets-closed-20261227.md).

A rematerialize that only repairs G-069 and G-070 would still publish
undercounted lifetime on most covering hits. Repair this combine before
G-059.

Scratch soak holes mean archive combine still cannot see off-tape
Polymarket trades. Label that remaining hole. Do not treat archive
combine as a fresh Data API walk.

Fully-enriched bind should also refuse a covering hit whose payload is
missing the current lifetime keys. 2,570 stored hits omit `last_trade_ts`.
Reuse already refuses those rows. The snapshot bind does not.

A later `regime_upgrade` of an old fill can write a newer wallet row
with an older horizon. The covering join then prefers that latest
`known_at` and can hide a covering hit whose horizon is closer to this
fill. Eligible: 223 covering hits hide a later covering horizon.
Registered G-072. Repair that selector before this combine. Evidence
[`hydrate-covering-horizon-order-20261227.md`](./hydrate-covering-horizon-order-20261227.md).

The one stored row whose lifetime equals covering count plus intervening
fills is `20261b3a...`: stored `b.v14` lifetime 2020, covering count
1970, intervening 50. That covering row was written 2026-12-27, after
the stored snapshot. It is not evidence that the producer already adds
later archive fills.

## Still open

- G-071 is registered and not repaired. The later-fill markets and
  closed-position follow-up expands the repair bar. Evidence
  [`hydrate-later-fill-markets-closed-20261227.md`](./hydrate-later-fill-markets-closed-20261227.md).
- G-069 local repair is not landed.
- G-070 funding covering clocks stay queued and were not started.
- G-072 covering-horizon order is registered and not repaired.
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

## Owner decision follow-up — 2026-12-28

Owner decision 2026-12-28 on G-077: the later-fill lifetime rebuild
uses resolved positions as of each fill, including still-held
redeemable rows. This follow-up does not repair the producer or close
G-071 or G-077.
