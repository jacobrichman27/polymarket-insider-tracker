# Hydrate later-fill markets and closed positions — 2026-12-27

**Warehouse:** `featuring_audit_scratch`  
**As-of:** 2026-12-27 18:43–18:46 UTC  
**Featured-code pin on `main`:** `b.v27`  
**Featured-code pin on the unlanded G-069 branch:** `b.v28`  
**Stored scratch snapshots:** mixed `b.v1`–`b.v26`; soak28 finished snapshots are `b.v26`; `b.v27` / `b.v28` snapshots: 0  
**Featuring pin:** `b.v3` / $2,000  
**Latest soak:** soak28, `observed_at` 2026-12-27 01:46:54–03:46:54 UTC  
**Cohorts:** `featuring_reason=eligible` n=11,344; soak-window eligible n=543; current-featuring eligible `b.v3` n=2,916; `classifier_control` n=4,109  
**Sampling rule:** `ORDER BY md5(observation_id || observed_at::text || 'hydrate-later-fill-markets-closed-20261227')`, then first rows in the named strata  
**Live warehouse:** `polymarket_tracker` was not inspected  
**Owners:** G-071 / G-051 / A-013  
**Disposition:** expand the G-071 later-fill lifetime repair. Do not rematerialize scratch. Do not re-enrich stored soak stamps. Do not start G-070, 008, Dune, or research from this note. G-051 and G-047–G-052 stay Open. This note is not human validation.

This note records the follow-up after the later-archive-fill combine was
registered. CodeGraph was unavailable; source search used `rg`. The covering
join used here is the repaired G-069 rule: cover only when `event_horizon_at`
is set and `<= trade_ts`. The covering selector is the current latest
`known_at` among covering rows. Stored wallet dims were not rewritten.
Wallet rows n=10,908. Latest `known_at` 2026-12-27 03:46:36 UTC. Hits
n=3,263.

## Problem

`Data.md` builds lifetime as of each fill. Later trades combine the first
hydrate with later archive fills. Distinct markets and closed-position
wins, skill, and PnL are also as-of that fill. Hydrate inputs are
event-sourced: persist the pre-fill trades and closed positions, then
rebuild by event time before `trade_ts`.

The producer currently stores a summary cache on `wallets`. Payload keys
are counts, clocks, and closed-position totals. There is no hydrate-trade
or closed-position source table. Core copies covering `trade_count`,
`market_count`, `resolved_bets`, and `wins`. Useful copies last-trade,
volume, skill, and realized PnL from that same summary. A later fill
whose covering hit stops before the fill therefore inherits the earlier
market count and closed-position set.

Adding later archive fill counts can repair trade count, volume, and
last-trade time. It cannot union distinct markets without the hydrate
market ids. It cannot refresh closed positions that resolved after the
earlier snapshot. A rolling current-wallet total would also leak later
history into earlier fills.

## Four checks

**Contract.** Later-fill lifetime must be as-of this fill. Copying an
earlier covering summary is not that lifetime. Archive-path concentration
stays a separate ledger. `live_as_of` stays frozen.

**Census.** Hits with `market_count`: 2,672 / 3,263. Hits with
`resolved_bets`: 2,662 / 3,263.

Repaired covering join, latest covering `known_at`:

| Cohort | Covering `hit` | Horizon before fill | Earlier hit with intervening archive markets | Stored `lifetime_markets` equals covering count while intervening markets exist | Stored `lifetime_resolved_bets` equals covering resolved on an earlier hit |
| --- | ---: | ---: | ---: | ---: | ---: |
| Warehouse-wide eligible | 4,857 | 2,935 | 2,693 | 1,543 | 1,773 |
| Soak28 eligible | 310 | 281 | 271 | 172 | 182 |
| Current `b.v3` eligible | 1,675 | 1,232 | 1,131 | 652 | 747 |
| Classifier-control | 492 | 139 | 139 | 38 | 38 |

Eligible earlier covering hits: 2,916 / 2,935 have covering
`market_count`; 2,912 / 2,935 have covering `resolved_bets`. Median
intervening archive markets 4, max 422. Stored fully-enriched
`lifetime_trades` still equals the covering count on 1,539 eligible
fills that have intervening archive fills.

On the current latest-`known_at` selector, 223 eligible earlier covering
hits hide a later covering hit. All 223 of those later hits have a
higher `trade_count`. 214 have a higher `market_count`. 177 have a
higher `resolved_bets`. 171 have a higher `wins`. That later-hit
shadowing is G-072. After a closest-horizon selector, eligible earlier
hits fall to 2,895, and later covering hits with more resolved bets
fall to 0. G-072 does not repair the remaining earlier hits that have
no later covering snapshot.

Eligible earlier hits with no later covering hit: 2,712. Of those,
2,477 still have intervening archive fills, and 1,686 stored
fully-enriched rows copy the earlier covering `resolved_bets`. Scratch
has no `market_resolutions` table, so those remaining closed-position
copies cannot be re-scored from archive resolutions here. The producer
still publishes the earlier closed set as this later fill's lifetime.

**Unbiased sample.** See below.

**Disposition.** Expand G-071. A summary-only add of later archive fill
counts is not complete later-fill lifetime. Persist hydrate trade and
closed-position rows, rebuild trade, market, volume, and last-trade
lifetime as of each fill, and refresh closed-position fields with close
time before this fill. Keep G-072 as the covering-row order. Repair
after G-072 and before G-059 rematerialize.

## Unbiased samples

Eligible first earlier covering hit
`d2548f555b7eee676402aa62255c173112e138d2bc8df2dda2f16b3b5ba23b57`,
fill 2026-12-26 22:37:35 UTC, trade hydrate `skipped_budget`, `b.v3`.
This is also the first current-`b.v3` earlier covering hit under the
same sampling rule. Covering hit horizon 2026-12-18 17:00:46 UTC,
`trade_count=100738`, `market_count=2559`, `resolved_bets=2277`,
`wins=1992`. 184 archive fills on 80 markets sit between that horizon
and this fill. Stored `b.v26` fully-enriched hydrate is
`skipped_budget` and lifetime is null. No later covering hit exists.

Soak first earlier covering hit
`492cb3062634289ad755fc2a57f7215cfc9cc32e482816c651310e1c5472f9c0`,
fill 2026-12-27 02:30:35 UTC, trade hydrate `partial`. Covering hit
horizon 2026-12-25 23:55:40 UTC, `trade_count=21239`,
`market_count=3726`, `resolved_bets=4010`. 63 archive fills on 21
markets sit between that horizon and this fill. Stored `b.v26`
fully-enriched hydrate is `partial` and lifetime is null.

Eligible first later covering hit with more resolved bets
`77a856b29a03f16c2ade8e1fe34d53d1eb63321d9bd8115817fa191a135a9ee4`,
fill 2026-12-25 22:55:16 UTC, trade hydrate `hit`. Chosen covering hit
`known_at` 2026-12-27 03:08:26 UTC, horizon 2026-12-14 17:39:09 UTC,
`trade_count=1271`, `market_count=439`, `resolved_bets=280`,
`wins=217`. A closer covering hit horizon 2026-12-25 22:55:01 UTC has
`trade_count=2687`, `market_count=1082`, `resolved_bets=687`,
`wins=535`. Stored `b.v26` fully-enriched lifetime matches that closer
hit. This row is G-072 shadowing: a rematerialize on the latest
`known_at` join would replace the stored fill-time lifetime with the
older smaller summary.

Eligible first earlier hit with no later covering hit, stored markets
equal covering count, and intervening archive markets
`3d6305c6d47e72a16aa162e03aaf5dc2251a07b0059235daea3be54f93b82918`,
fill 2026-12-27 00:16:28 UTC. Covering hit horizon 2026-12-25 23:49:50
UTC, `trade_count=117`, `market_count=48`, `resolved_bets=33`,
`wins=31`. Three archive fills on three markets sit between that
horizon and this fill. Stored `b.v26` fully-enriched lifetime is 117
trades, 48 markets, 33 resolved, 31 wins, and skill plus realized PnL
from that earlier closed set.

Eligible first fill-horizon covering hit
`a731ad6c7b92e31a101b773de66868e04f9be1b3b37ae81e9ff93d55011df4a0`,
fill 2026-11-29 02:27:02 UTC. Covering horizon equals the fill.
Stored `b.v11` lifetime matches covering 839 trades, 276 markets, 381
resolved, 301 wins. No intervening archive fills.

Classifier-control first earlier covering hit
`13d25f982330548d499cad43b86e4d7f178df662a627335b420e7ca9c41850d3`,
fill 2026-12-14 00:17:52 UTC. Covering horizon 2026-12-13 22:41:13
UTC, `trade_count=3847`, `market_count=87`, `resolved_bets=88`,
`wins=71`. 1,588 archive fills on 22 markets sit between that horizon
and this fill. Stored `b.v14` fully-enriched lifetime copies those
earlier covering totals.

## Root cause

1. Hydrate persists a summary cache, not the trade and closed-position
   rows `Data.md` names as event-sourced inputs.
2. Covering reuse lets an earlier hit cover a later fill.
3. Core and Useful copy that earlier summary, including market count
   and closed-position totals.
4. Archive fills after the snapshot are not added, and they could not
   honestly rebuild distinct markets or closed-position skill even if
   fill counts were added.

## Proposed repair

Keep the first featured-sight Data API hydrate. Do not re-walk that
trade history on every later fill, and do not keep a rolling
current-wallet total as the research source.

Persist the hydrate trade and closed-position rows with event
timestamps. When the covering hit horizon is before this fill, rebuild
lifetime as of this fill from those rows plus later archive fills
`< trade_ts`:

- `lifetime_trades`, `lifetime_volume_usdc`, `lifetime_last_trade_ts`,
  and `lifetime_dormancy_days` add or take the max with later archive
  fills.
- `lifetime_markets` is the union of hydrate market ids and later
  archive `condition_id`s before this fill. Do not add an intervening
  market count onto a stored `market_count`.
- `lifetime_resolved_bets`, `lifetime_wins`, `lifetime_expected_wins`,
  `lifetime_skill_pvalue`, `lifetime_realized_pnl`, and `lifetime_roi`
  use closed positions with close time before this fill. Copying the
  earlier snapshot is not enough. Archive fills alone do not refresh
  those fields.

Keep archive-path concentration on its own ledger. Do not silently fall
back from hydrate to archive-only volume. Scratch soak holes still hide
off-tape Polymarket trades. Label that remaining hole.

Repair G-072 before this rebuild. A closest-horizon selector recovers
the 223 shadowed later hits. It does not rebuild the remaining earlier
hits.

## Still open

- G-071 remains registered and not repaired. This note expands its
  repair bar.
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

This note recorded a closed-position rebuild. Owner decision 2026-12-28
on G-077: persist and rebuild resolved positions as of each fill,
including still-held `REDEEMABLE` / `REDEEMABLE_LOST` rows. A closed-only
rebuild would keep that hole. Repair G-071 and G-077 together. This
follow-up does not repair the producer or close G-071 or G-077.
