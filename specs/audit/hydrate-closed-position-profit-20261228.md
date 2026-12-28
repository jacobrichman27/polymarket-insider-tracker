# Hydrate closed-position profit versus published wallet profit — 2026-12-28

**Warehouse:** `featuring_audit_scratch` (`current_database()` confirmed)  
**As-of:** 2026-12-28 16:34 UTC  
**Soak:** soak30, `observed_at` 2026-12-28 07:01:40–09:01:40 UTC; wallet drain through 09:12 UTC  
**Featuring pin:** `b.v3` / $2,000  
**Featured-code pin on the soak checkout:** local uncommitted `b.v30` repair tree  
**Featured-code pin on this registration branch:** `origin/main` `05919e5` / `b.v29`  
**Cohort:** latest soak-window hydrate `hit` per wallet, 171 wallets  
**Sampling rule:** first 8 by `md5(proxy_wallet || 'soak30-pnl-dive')`  
**Live warehouse:** `polymarket_tracker` was not inspected  
**Owner:** G-077  
**Disposition:** register the closed-position versus published-profit gap. Owner decision later the same day: lifetime uses resolved positions including still-held redeemable rows, rebuilt as of the fill. Do not rematerialize scratch, re-enrich stored soak stamps, start Dune, 008, or research. Do not close G-047–G-052, G-051, G-071, or G-077. This note is not human validation.

The soak ran on the local repair checkout. The closed-position walker and
Useful publication rule are the same contract on `origin/main`: hydrate
sums `/v2/positions?status=CLOSED` `realized_pnl`, and Useful
`lifetime_realized_pnl` copies that sum. CodeGraph was unavailable; source
search used `rg`.

## Four checks

**Contract.** `Data.md` asks hydrate to walk `/v2/user-stats`, trades with
`end` at `trade_ts`, and `/v2/positions?status=CLOSED`. It defines
`lifetime_resolved_bets` / `lifetime_wins` from closed positions before
the fill, and `lifetime_realized_pnl` / `lifetime_roi` from closed-position
realized fields. The producer followed that contract. Official Data API
docs say `OPEN` still includes settled-but-unredeemed holdings and
`CLOSED` is exited positions. `/v2/user-stats` `all_time_pnl` is the
newest persisted `/v2/user-pnl` point, fetched with no `end` filter.

**Census.** Of 171 latest soak-window hits, 29 agree within $100 and 142
differ by more than $100. Median absolute gap is $4,070. The closed-bet
sum is more than $100 above published profit on 122 wallets. 41 wallets
flip from closed-positive to published-negative. Fresh-horizon hits still
disagree: 62 of 87 hits whose horizon is within 10 minutes of the write
differ by more than $100. Alternate published fields do not rescue the
comparison: the closed sum agrees within $100 with `settled_pnl` on 19
hits, `trade_pnl` on 11, and `position_pnl` on 16. Eligible
`fully_enriched` fills publish the closed-bet sum on 316 / 391 rows.

**Unbiased sample.** The eight hashed wallets include a near-agree
wallet, a no-exit wallet, a sign flip, two covering hits with earlier
horizons, and a $1.9M closed-bet wallet. Current API walks after the
warehouse read show that adding still-held resolved `total_pnl` to the
closed sum recovers published profit on the smaller wallets. Two heavier
wallets still leave a residual against published realized profit.

**Disposition.** Keep the closed walker as a faithful closed-only sum.
Do not treat it as published wallet profit or as the full resolved-bet
history. Keep G-071 separate: a later closed-only rebuild would keep
this hole. Register G-077. Do not close anything from this reading.

## Root cause

Three causes stack.

1. **Set.** Hydrate counts only exited `CLOSED` rows. A resolved loser
   that has not been redeemed stays `REDEEMABLE` inside `OPEN`. On those
   rows, `realized_pnl` is often just the fee, while the settled loss
   sits in `total_pnl`. Wins, resolved-bet counts, skill, and ROI inherit
   the same closed-only set.
2. **Clock.** The closed walk stops at the fill. Published profit is the
   newest persisted user-PnL point at hydrate time, with no as-of filter.
   On 87 / 171 hits that observation is before the fill horizon. On
   114 / 171 hits it is more than one hour before the hydrate write.
3. **Covering reuse.** 84 / 171 latest hits have a horizon more than 10
   minutes before the write, so the stored pair can mix an old closed
   sum with a later published snapshot. Fresh-horizon disagreement shows
   this is not the root cause. G-071 remains the covering-reuse gap.

## Sample reconstruction

Current closed realized plus still-held resolved `total_pnl`, compared
with current `/v2/user-stats` realized profit:

| Wallet | Closed realized | Still-held resolved total | Sum | Published realized | Residual |
| --- | ---: | ---: | ---: | ---: | ---: |
| `0x092b54b1` | 19,735.24 | −8,201.42 | 11,533.83 | 11,533.83 | 0.00 |
| `0x6e16749a` | −135.05 | 0.00 | −135.05 | −135.05 | 0.00 |
| `0x118d9ca8` | 1,042.29 | −1,471.38 | −429.09 | −429.09 | 0.00 |
| `0xd3c743fe` | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| `0x885ffdf3` | 1,914,800.69 | −1,525,135.25 | 389,665.43 | 412,607.98 | −22,942.55 |
| `0x10be4bc5` | 1,950.22 | 0.00 | 1,950.22 | 1,950.28 | −0.06 |
| `0x82578448` | 75,580.07 | −46,671.87 | 28,908.20 | 30,857.83 | −1,949.63 |
| `0x0a2516f0` | 3,758.03 | −605.49 | 3,152.54 | 3,131.53 | 21.01 |

This reconstruction is a current identity check, not an as-of fill
rebuild. Combo books on the residual wallets were empty.

Worked rows:

- `0x092b54b1`: as-of closed walk matches stored 17,244.71. The
  2026-12-27 end-of-day snapshot still held two settled losers. Useful
  copies 17,244.71. Current closed plus three still-held losers equals
  published 11,533.83.
- `0x118d9ca8`: stored closed sum 1,042.29 matches the as-of closed
  walk. Published profit was already −429.09 at 07:00. Current
  still-held resolved rows close the gap exactly. Useful copies
  1,042.29.
- `0xaaad9b34`, diagnostic and not in the hashed eight: as-of closed
  walk matched stored 2,026.07. Current closed plus 2,792 still-held
  resolved rows equals published −585.89 within $0.10.

## Owner decision — 2026-12-28

The owner chose resolved positions, including still-held redeemable rows,
rebuilt as of the fill.

Lifetime `lifetime_resolved_bets`, `lifetime_wins`,
`lifetime_expected_wins`, `lifetime_skill_pvalue`,
`lifetime_realized_pnl`, and `lifetime_roi` mean that fill-time resolved
set. Persist `CLOSED`, `REDEEMABLE`, and `REDEEMABLE_LOST` rows with
event times and rebuild as of each fill, with G-071. On still-held
resolved rows, use settled `total_pnl` and count a settled loser as a
loss. Do not copy undated `user_stats.all_time_pnl.realized_pnl` onto
fill-time lifetime fields. The repaired lifetime is fill-time resolved
history, not published wallet profit.

Until that repair lands, current stored closed-only fields are not the
resolved set and are not research-ready. This decision does not repair
the producer, rematerialize scratch, or close G-077.
