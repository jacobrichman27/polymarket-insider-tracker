# Hydrate covering-horizon join — 2026-12-27

**Warehouse:** `featuring_audit_scratch`  
**As-of:** 2026-12-27 17:18–17:19 UTC  
**Featured-code pin:** `b.v27`  
**Stored scratch snapshots:** mixed `b.v1`–`b.v26`; soak28 finished snapshots are `b.v26`; `b.v27` snapshots: 0  
**Featuring pin:** `b.v3` / $2,000  
**Cohorts:** `featuring_reason=eligible` n=11,344; soak-window eligible `observed_at` 2026-12-27 01:46:54–03:46:54 UTC n=543; `classifier_control` n=4,109  
**Sampling rule:** `ORDER BY md5(observation_id || observed_at::text || 'covering-horizon-dive-20261227')`, then first rows in the named strata  
**Live warehouse:** `polymarket_tracker` was not inspected  
**Owners:** G-069 / G-051 / A-013  
**Disposition:** repair the producer and covering join. Do not rematerialize scratch. Do not re-enrich stored soak stamps. G-051 and G-047–G-052 stay Open. This note is not human validation.

This note records the covering-horizon dive after hydrate covering-wallet
reuse landed on `main` `e653c31`. CodeGraph was unavailable; source search
used `rg`. No post-landing enrichment ran, so the warehouse cannot prove
`b.v27` stamps.

## Problem

`Data.md` requires lifetime hydrate rebuilt from events before `trade_ts`.
The analysis contract requires fully-enriched hydrate payload only when
that dim's history stops at the fill.

Only a completed `hit` writes `event_horizon_at=trade_ts`. Partial,
pending, failed, and miss leave the horizon null. `wallet_covers_trade`
then falls back to payload `last_trade_ts`, and if that clock is also
missing it treats the row as covering every fill.

`last_trade_ts` is the newest trade seen in a truncated walk. It is not
proof that the walk stopped at this fill. A later `known_at` row walked
for an earlier fill can still cover a later fill. Lookup keeps the latest
covering row, so that incomplete row can hide an earlier covering hit.
`b.v27` reuse stamps whatever that join returns.

## Census

Wallet dims n=10,908. Horizon is set on all 3,263 hits and on none of the
7,645 non-hits (`partial` 5,847, `pending` 1,762, `failed` 24, `miss` 12).
Of 5,847 partials, 3,654 still use an older payload with no
`last_trade_ts`. Pending stubs are `{source: data_api_stub}` with both
clocks empty.

Eligible covering dim:

| Status | Count |
| --- | ---: |
| `hit` | 4,497 |
| `partial` | 6,259 |
| `pending` | 268 |
| `failed` | 196 |
| `miss` | 13 |
| none | 111 |

6,736 / 11,344 eligible covering dims have a null horizon. Covering
`last_trade_ts` after the fill: 0.

360 eligible fills have a covering `hit` that the current join does not
use, because a later `partial` (353) or `failed` (7) still covers. 230 of
those later rows cover through `last_trade_ts`; 130 cover because both
clocks are empty. 56 of the 360 also store trade hydrate `hit`, so a
fully-enriched rematerialize today would drop lifetime that an earlier
covering hit could still support. Across eligible trade-stamp hits, 720
would fail the fully-enriched bind.

Soak eligible: 30 covering hits are shadowed, all by a later `partial`.
Soak trade-stamp hits currently cover with hits. Classifier-control:
2,950 covering dims have a null horizon; 6 covering hits are shadowed.

Warehouse writes after the `b.v27` landing: 0.

## Unbiased samples

Eligible first md5 `76917725793a7d3ad1a3df6e9d1e269cfe2d70783dbad3f118a5649c24e84744`:
trade hydrate `partial`; covering dim is a later truncated partial with
both clocks empty.

Eligible shadowed hit
`8568e99ff4253295d5cc56534fe4912f93e01b8e9570fcfb38bcf55ff44ac3fd`, fill
2026-12-25 23:30:08 UTC, trade stamp `hit`. Stored `b.v26` fully-enriched
still has `lifetime_trades=107214` from the 2026-12-26 covering hit. On
2026-12-27 02:32 UTC, soak re-ran `regime_upgrade` for an earlier
2026-12-12 fill of the same wallet and wrote a truncated partial with
horizon null and `last_trade_ts=2026-12-12 19:00:43`. That last trade is
before the Dec 25 fill, so the join now picks the Dec 12 walk.

Soak first md5 `f015fb95fd68b66296fd0da2c09e957b54adf4166a1601b0f000d43a07ba05d3`:
covering hit; stored fully-enriched lifetime present.

Soak shadowed
`22bef952d8999e56acbe451e8d872b79790aacf79aab05f5fd0d814d227682ff`: trade
stamp `partial`; later covering partial; earlier covering hit unused.

Eligible pending cover
`10b16085e098d1ec0360c97281b1ccb026fa3f9176262dc1ff7509106d9781ca`:
covering stub pending with both clocks empty.

## Root cause

1. Only a completed hit writes `event_horizon_at=trade_ts`.
2. Null horizon plus null `last_trade_ts` covers every fill.
3. Null horizon plus `last_trade_ts` treats a truncated newest-seen
   timestamp as coverage.
4. Latest `known_at` then prefers that incomplete row over an earlier
   covering hit.
5. Truncated partials block reuse, so enrichment walks again and writes
   another null-horizon partial.
6. Fully-enriched bind requires the covering dim to be `hit`. A shadowed
   hit demotes the trade stamp and drops lifetime.

## Proposed repair

Write `event_horizon_at` to the walked fill's `trade_ts` for every
completed attempt: hit, partial, miss, and failed. Stub pending should
carry that fill's horizon, or should not count as covering.

Change `wallet_covers_trade` so a row covers only when
`event_horizon_at` is set and `<= trade_ts`. Do not treat a missing
last-trade clock as cover-all. Do not use `last_trade_ts` as the coverage
proof.

Stored rows will keep null horizons until a later rewrite. Until then, a
null-horizon row should not cover. Prefer an existing covering hit over a
later incomplete row only as a transition if stored hits must remain
usable before any dim rewrite.

Repair this join before G-059 rematerialize.

## Still open

- Producer and join are not repaired.
- Scratch `trade_features` not rematerialized (G-059).
- Stored soak28 hydrate stamps stay. Owner decision 2026-12-27: those
  rows are testing-only.
- G-051 / A-013 / G-069 stay Open.
- Funding covering has a similar cover-all fallback. Registered G-070.
  Evidence [`funding-covering-clocks-20261227.md`](./funding-covering-clocks-20261227.md).
- G-047–G-052 stay Open.
