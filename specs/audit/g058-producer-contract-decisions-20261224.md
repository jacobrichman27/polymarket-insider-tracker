# G-058 producer / contract decisions

**Logged:** 2026-12-24  
**Gap:** G-058  
**Warehouse:** `featuring_audit_scratch` (`current_database()` confirmed)  
**As-of:** 2026-12-24T22:56Z  
**Featured-code pin:** `b.v26`  
**Newest stored pin:** `b.v20`  
**Live warehouse:** `polymarket_tracker` was not used as inspection evidence.

This receipt records the owner keep / repair / exclude decisions for G-058.
It is a non-product update, so a sample canvas is not required. It does
**not** close G-047–G-052 or G-065, does **not** rematerialize scratch, and
does **not** start 008.

## Four checks

1. **Contract.** Current producers already match the kept behavior: 48-hour
   prior-print lookback, `category_key_missing` when as-of `series_slug` is
   absent, SELL `bet_outcome_prob` null with `buy_side_exposure_proxy`,
   featuring by regime and notional only, and production cutoff $3,000 under
   `featuring_config_version=b.v2`.
2. **Census.** Newest stored pin `b.v20` fully-enriched `n=1,782`. Current
   `b.v2` eligible tape starts at $3,000. Abandoned eligible fills with no
   `trade_features` remain 605.
3. **Unbiased sample.** One or two `b.v20` fully-enriched rows per decision
   stratum, ordered by `md5(observation_id || trade_ts)`. Abandoned eligible
   samples use the same key on `trades`.
4. **Disposition.** Keep the five producer behaviors. Update `Data.md` and
   the roadmap to the production $3,000 cutoff. Close G-058 on these owner
   decisions. Do not close G-047–G-052 from this note.

## Owner decisions 2026-12-24

| Question | Decision |
| --- | --- |
| 24h prior when the last older print sits outside the 48h lookback | **Keep** the 48-hour lookback and `prior_print_absent`. Do not use a print older than 48 hours as `price_before_24h`. |
| Category fallback when Gamma omits `series_slug` | **Keep** null + `category_key_missing`. Do not invent a series from the event slug. |
| SELL probability / inventory | **Keep** SELL `bet_outcome_prob` null + `buy_side_exposure_proxy`. Do not flip a SELL into buying the other side. |
| In-play and post-`endDate` featuring | **Keep** featuring those fills. Keep clock labels. Keep them out of a pooled pre-event primary study. |
| Abandoned eligible enrichment | **Keep** the 605 fills as a labeled permanent miss on this development tape. Do not requeue them. |
| Featuring cutoff | **Update** `Data.md` and the roadmap to the production $3,000 cutoff under `b.v2`. |

## Census

### `b.v20` fully-enriched (`n=1,782`)

| Metric | Value |
| --- | ---: |
| `price_before_24h` filled / `prior_print_absent` / `prior_prints_limit` | 481 / 1,298 / 3 |
| Absent 24h prior with no same-token print at or before 24h | 1,055 |
| Absent 24h prior whose last older print is older than 48h | 243 |
| Absent 24h prior whose last older print sits inside 48h | 0 |
| As-of `series_slug` null | 79 |
| Eligible as-of `series_slug` null | 74 |
| `category_concentration` `category_key_missing` | 79 |
| SELL / `buy_side_exposure_proxy` | 207 / 207 |
| `secs_to_deadline < 0` | 391 |
| `secs_to_deadline` in `[0, 1h)` | 567 |
| Featuring `b.v2` | 1,782 |
| Eligible notional `$3,000`–`$5,000` | 609 |

### Current featuring gate and abandoned eligible fills

| Metric | Value |
| --- | ---: |
| `b.v2` eligible tape rows | 4,515 |
| `b.v2` eligible min notional | $3,000 |
| `b.v2` eligible notional `$3,000`–`$5,000` | 1,919 |
| Eligible fills with no `trade_features` | 605 |
| Those 605: `b.v2` / receipt `not_attempted` / abandoned `insert_time` | 605 / 605 / 605 |

The 243 lookback misses are real older prints. Using them would change
`price_before_24h` into last-available price. The 1,055 rows with no
qualifying older print stay `prior_print_absent`.

## Unbiased samples

Sampling rule: `ORDER BY md5(observation_id || trade_ts)`. Newest stored pin
`b.v20` fully-enriched, except the abandoned eligible rows, which have no
snapshot.

| Stratum | observation_id | Join facts |
| --- | --- | --- |
| missing_series | `41775ac6aa5a2a526ca0b1053eba98b34498083bd0fff6d8260276faffdfbe08` | Eligible Jensen Huang resignation BUY 0.95, $4,750. As-of `series_slug` null. `category_key_missing`. |
| missing_series | `99f7fb6e7581929e25098e3ca977af413bd6a51fe6afd6fdc6c201522315cd9b` | Eligible Russia mobilization BUY 0.90, $3,500. As-of `series_slug` null. `price_before_24h` absent. |
| sell | `350ed47a1e36f50ef675b9bd00592f8f1da86e326573da1d1ee95b31d1b9840f` | Eligible Xi Jinping SELL 0.996, $11,974. `bet_outcome_prob` null + `buy_side_exposure_proxy`. |
| sell | `a107f7adfe2cc29bf7967c42542b387f0125419708ff0416bc8b18ffedbc8ee8` | Classifier-control Solana Up/Down SELL 0.28, $1.40. Same SELL proxy. In-play (`secs=101`). |
| post_end | `96136d245bba3de3f0e4cdf5b922dbbbdb205d8661927b0cd7ef686251362156` | Eligible Nuggets vs. Trail Blazers BUY 0.98, $6,673. `secs=-8659`. |
| post_end | `773f6e8aac7a2a96370f2558280316cd77b78de68de4ea3b617b70666ea4ddef` | Eligible SS Lazio BUY 0.60, $10,638. `secs=-772`. `price_before_24h` absent. |
| price_24h_absent | `9033a052b57fca518b937d4f26d604fde410f8a64e13f2ef2150d69adaa499c2` | Classifier-control Bitcoin Up/Down BUY 0.50, $1.00. Short market; 24h prior absent. |
| abandoned_eligible | `9e5d71163759e3b8791a06bd9a35128370556cad17eb7c4f2e038f1b88522df6` | Eligible Iranian blockade SELL 0.89, $3,500. `b.v2`, receipt `not_attempted`, no `trade_features`. |
| abandoned_eligible | `9ba3548aba17414584dca2b662fc8f466366914bbec4d7e60ebf98b8143c38ef` | Eligible Nets vs. Pistons BUY 0.46, $7,791. Same abandoned missing-feature stratum. |

## What this does not do

- It does not repair producers, rematerialize scratch, or catch up live
  `polymarket_tracker`.
- It does not close G-047–G-052. A-010 still owns explaining the 605
  abandoned eligible fills.
- It does not start 008. Pair-assist repair and scratch receipt re-decode
  remain the other 008 bars.
- It does not treat current scratch soak tape as the primary-study cohort.
