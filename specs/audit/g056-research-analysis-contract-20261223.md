# G-056 research analysis contract — census and samples

**Logged:** 2026-12-23  
**Gap:** G-056  
**Warehouse:** `featuring_audit_scratch` (`current_database()` confirmed)  
**As-of:** 2026-12-23T05:45Z  
**Tape span:** 2026-11-27T14:44:50Z → 2026-12-18T22:29:49Z  
**Archive start:** 2026-11-27T14:44:57Z  
**Featured-code pin:** `b.v22`  
**Scratch `trade_features` pins:** mixed `b.v1`–`b.v20` (no `b.v21` / `b.v22` rows)  
**Live warehouse check:** `polymarket_tracker` has 1,771,096 `trades`, 0 `trade_features`, no `maker_wallet` column. Not used as inspection evidence.

This receipt supports the G-056 freeze in
[`docs/research-analysis-contract.md`](../../docs/research-analysis-contract.md).
It does **not** close G-047–G-052 or G-058–G-063. This freeze is a
non-product update, so a sample canvas is not required.

## Four checks

1. **Contract.** Producers have not yet been rematerialized to one pin. Trade-row
   knowability, latest-market joins, raw outcomes after repair, maker-only
   `ok` receipts, mixed order-as-of snapshots, and unlabeled in-play clocks
   would all overclaim if used as primary research joins.
2. **Census.** Counts below. Cohort for featured rates: distinct
   `(observation_id, trade_ts)` with any `trade_features` row (`n=10,788`).
   Tape census: all `trades` (`n=4,341,339`).
3. **Unbiased sample.** One row per stratum, ordered by `md5(observation_id)`,
   not newest / receipt-ok / maker-only. Joins include as-of `markets`, latest
   `markets`, and latest stored `live_as_of` / `fully_enriched` snapshots.
4. **Disposition.** Keep the frozen join rules. Register producer leftovers on
   existing G-047 / G-051 / G-052 / G-058 / G-059 owners. Do not close those
   gaps from this inspection.

## Census

### Tape

| Metric | Value |
| --- | ---: |
| Tape rows | 4,341,339 |
| `trades.info_knowability_regime` | `unknown` 4,341,339 / 4,341,339 |
| Receipt `not_attempted` / `ok` / `partial` / `failed` | 4,330,521 / 7,641 / 3,116 / 61 |
| Featuring `eligible` / `classifier_control` / `regime_unknown` | 8,428 / 3,967 / 360,817 |
| Eligible tape rows with no `trade_features` | 605 (8,428 eligible tape vs 7,823 featured eligible) |
| Outcome repair `not_needed` / `ok` / `unrepaired` / `not_attempted` | 3,710,786 / 540,728 / 62,866 / 26,959 |
| Repair `ok` with raw `outcome` blank | 540,728 / 540,728 |
| Side BUY / SELL | 3,630,883 / 710,456 |
| Price `<=0.02` / `>=0.98` | 209,183 / 280,356 |

### Featured observations

| Metric | Value |
| --- | ---: |
| Featured observations | 10,788 |
| `trade_features` rows | 30,260 |
| Distinct observations with `b.v20` | 1,782 |
| Eligible featured with no `b.v20` row | 6,332 |
| Observations with both order-as-of contracts | 6,964 |
| `live_as_of` only | 3,824 |
| Receipt `ok` maker / `ok` taker | 7,641 / **0** |
| Receipt `partial` maker / taker | 815 / 2,301 |
| Featuring eligible / control / unknown | 7,823 / 2,483 / 482 |
| Eligible as-of regime `private_edge_possible` | 7,820 |
| Eligible missing as-of `markets` | 0 of eligible; 482 unknown-featured have no as-of market |
| Unknown-featured with a later `markets` row | 482 / 482 |
| As-of `series_slug` null | 1,050 featured; 439 eligible |
| Repair `ok` featured with raw `outcome` blank | 705 / 705 |
| Featured SELL | 1,883 |
| Featured price `>=0.98` | 1,713 |
| Eligible notional `< $3,000` / `< $5,000` | 3,478 / 5,201 of 7,823 |
| Eligible median notional | $3,367.76 |
| Eligible trades before `archive_start_at + 7 days` | 3,723 / 7,823 |

### `b.v20` fully_enriched (`n=1,782`)

| Metric | Value |
| --- | ---: |
| Owner filled | 0 |
| `first_funding_exact=true` | 0 |
| Core hydrate `hit` / `partial` | 756 / 989 |
| Matching `live_as_of` Core hydrate | `not_attempted` + `field_status=ok` on 1,782 / 1,782 |
| As-of `series_slug` null | 79 |
| `secs_to_deadline < 0` | 391 |
| `secs_to_deadline` in `[0, 1h)` | 567 |
| `price_before_24h` null | 1,301 |
| `size_vs_volume_24h` equals notional / `volume_24h_rebuilt` | 1,757 / 1,757 non-null |
| `size_vs_volume_24h > 1` | 363 |
| SELL `bet_outcome_prob` | 207 / 207 null + `buy_side_exposure_proxy` |
| Live vs FE `wallet_entry_rank` disagreements | 9 |
| Live vs FE hydrate disagreements | 1,782 |

`trade_labels` and `market_resolutions` are absent.

## Unbiased samples

Sampling rule: featured observations, one row per stratum, `ORDER BY md5(observation_id)`.
Not newest, not receipt-ok-only, not maker-only.

| Stratum | observation_id | Join facts a researcher would see |
| --- | --- | --- |
| maker_ok | `13a2326cdad58f683c241662142b5913b468b622de5f003b8dc35e0466fe2656` | Eligible Dota BUY 0.85, notional **$56.67**, receipt ok maker. Trade regime `unknown`; as-of markets `private_edge_possible`. Live pin `b.v7` only; no FE row. Live hydrate `not_attempted`/`ok`. |
| taker_partial | `8b4c08648978c48f3a9e104d51f0ae976a087b2cdb8a276b80dd889a3177ba97` | Eligible Dota BUY 0.58, notional $241, receipt **partial taker**. Would vanish from an `ok`-only cohort. Live `b.v7` only. |
| maker_partial | `870b0abeb1fd200f7256fa6e651e11b07ec0baf9837e8f90bcea8a1492637605` | NBA BUY 0.53, $32,549, partial maker, `b.v20`. Live hydrate `not_attempted`; FE hydrate `hit`; trades hydrate `hit`. |
| receipt_failed | `6fa49c14148d26fa735ac1ce80292f361bd92c386ec5f82b370f583b9a39102f` | NHL BUY 0.75, $44,539, receipt `failed`, role unknown, but `log_index`/`onchain_direction` present. Post-end (`secs=-5852`). `b.v11`. |
| classifier_control | `94eaf440673fa3d7375301c29186042f51862f3afbfffe56be3c4ac0676249b3` | BTC 5m Up/Down, notional $4.06, as-of `no_private_edge`. In-play (`secs=132`). Control, not private-edge primary. |
| missing_asof_market | `960b6307a0960938c72dcdcde4de51a34f1cea45eb22c25582e8716da8565b9e` | Featured `regime_unknown`, BUY 0.10, $55.56, partial maker. No as-of market. Latest market 6s later is `private_edge_possible` / `primera-division`. Latest join would leak. Gamma `failed`. Pin `b.v1`. |
| repair_ok_raw_blank | `5ac38f1658ad4c0d4426526aee32416066ddc66d66c0d0984212058ec4c137fc` | Control XRP 15m, raw `outcome` null, repair `ok`, repaired `Up`. Raw-outcome join drops the row. |
| sell | `b4269057218b958b20206b6b31eee61cc5ee02b553e8351bdfd5bc7cf4cd44ad` | CFB SELL 0.43, $602, ok maker, post-end (`secs=-3423`). Live `b.v7` only. |
| harvest_price | `b8838398cf2004e4086d8e16aeb89987eec2c65620c5d50b20264600d81cfede` | UFC BUY 0.981, $5,163, ok maker. `b.v13` `category_concentration` `category_key_missing` while current as-of `series_slug=ufc`. Pin fields and current markets disagree. |
| post_end | `495bafed6799c4e41f1540d897db7a77fb0ef53e29456f59370cf2d56a24f249` | Distinct from the hydrate-disagree row. UConn/FAU O/U, BUY 0.735, $15,000, **partial taker**, `secs=-6549`, as-of `private_edge_possible`. |
| missing_series | `a0ae3e6d6efb0c583a71ae657ff520429092bf24a6a80d4ec6e4bb3bc60e39c6` | Spain PM Yes BUY 0.89, $89, eligible, as-of series null, knowability source `model`. Live `b.v7` only. |
| live_fe_hydrate_disagree | `af0097771f1996bfdb89f33db2499ab1c4f2e0e10cb69c0d1e4321ddbed0e00d` | NBA Spurs/Cavaliers BUY 0.42, $4,200, `b.v20`. Live hydrate `not_attempted`/`ok`; FE and trades `partial`. Post-end (`secs=-494`). |
| size_vs_volume_gt10 | `f87057ac7e0ab3f017a147a42d842bb0c6eaee6b22631bea394d4d4dc2902996` | NHL Kings/Penguins BUY 0.47, $3,382, `size_vs_volume_24h=11.27` because prior 24h volume is $300. In-play (`secs=872`). `price_before_24h` absent. |
| outcome_unrepaired_or_pending | `b0cb19bd7293ea9900f5e3d1c270a6bd44815dc0a53814f9a54ed3448bf2511a` | Bundesliga 1H O/U, raw outcome null, repair `not_attempted`, partial taker, $4,900. Near end (`secs=663`). `size_vs_volume_24h=12.90` on $380 prior volume. |

## Owner review

Looks correct enough to freeze as join rules:

- As-of `markets` is the knowability source; trade-row regime is unusable.
- Repair `ok` must use repaired outcomes.
- `size_vs_volume_24h` matches subject notional over prior rebuilt volume.
- Maker and taker legs are both present; takers are visible only if `partial` stays in.

Suspicious or less than ideal for later research:

- Receipt `ok` remains maker-only (G-047 / A-001 / A-005).
- `live_as_of` Core hydrate is `not_attempted` with `field_status=ok` on current pins, while FE/trades later show `hit`/`partial` (G-051 / A-013).
- Owner and exact first-funding remain empty (G-052 / S-004).
- Featured `eligible` includes thousands of sub-$3k notionals, 482 `regime_unknown` rows with no as-of market, harvest prices, and post-`endDate` sports (G-047 / G-058).
- Mixed pins and missing `b.v22` rematerialize (G-059).
- 24h prior prints missing on most `b.v20` FE rows (G-058).
- Failed receipts still carry locators and `onchain_direction` (A-001).
- Half of eligible featured trades sit inside the provisional 7-day burn-in (G-061).

Disposition: freeze the analysis contract; keep G-056 Open until the owner
accepts the contract; do not treat this evidence note as a research-ready
claim; do not specify 008 yet.

## Follow-up 2026-12-23 — featuring-status owners

The owner-review bullets above mixed historical cutoff rows with current
gate behavior, and treated featured `regime_unknown` as unknown-opt-in
featuring. Rechecked on the same warehouse:

- All 3,478 eligible featured notionals below $3,000 are `featuring_config_version=b.v1`.
  `b.v1` eligible min notional is $50. `b.v2` eligible featured min notional is
  $3,000. Current production gate held. `Data.md` still states $5k.
- All 482 featured `regime_unknown` rows have a completed `regime_upgrade`
  work item and no `insert_time` work item. Insert-time featuring left
  `featuring_reason=regime_unknown` because no as-of `markets` row existed.
  Backfill does not rewrite that reason. Owner: A-012 / G-048.
- 605 eligible tape rows with no `trade_features` are all `b.v2`, all
  `receipt_status=not_attempted`, and all have abandoned `insert_time` work
  from pre-soak queue clears. Owner: A-010 / G-047. G-058 decides whether
  abandoned eligible work stays a permanent miss.
- Current rematerialize script coverage would miss classifier-control,
  backfilled `regime_unknown`, and eligible failed-receipt featured rows.
  Owner: G-059.

These notes do not close G-047–G-052.

## Owner acceptance 2026-12-23

The repository owner reviewed the frozen contract and accepted it. G-056 is
Closed. Acceptance does not close G-047–G-052, does not authorize 008, and
does not make the current scratch featured sample analysis-ready.
