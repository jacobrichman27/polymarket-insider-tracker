# Data collection spec: per-trade variables for insider detection

Background primer (Polymarket, chain basics, data sources): `[docs/data-collection-primer.md](docs/data-collection-primer.md)`. Implementation sequencing and next steps: `[docs/research-archive-roadmap.md](docs/research-archive-roadmap.md)`. Frozen research join/filter rules: `[docs/research-analysis-contract.md](docs/research-analysis-contract.md)`. Standing data-quality review and human sample validation: `[docs/research-data-quality-review.md](docs/research-data-quality-review.md)`. Historical Phase A0 process-wiring design: `[docs/research-archive-a0-design.md](docs/research-archive-a0-design.md)`. Spec Kit activation order (including proposed `005`–`009`): `[specs/README.md](specs/README.md)`.

## How to read this

We collect roughly 100 analytical variables across nine levels for research on insider-style trading patterns. Prefer Polymarket's public APIs, Polygon logs, and Dune where it helps. Do not rely on manual tagging, paid address labels, order-book capture, or news research. Persist trade facts as of each fill's timestamp. Add outcome and after-trade fields once they are knowable. Tables, retention, and market coverage are under [Data storage architecture](docs/data-storage-architecture.md). Named storage contracts that used to sit in this file — Canonical tables, Versioned dimensions, Knowability, Featuring, Cold-start burn-in policy, Outcome-repair quality, Label schedule fidelity, Dual-use health, and Delivery phases — live in that same storage document. Foundation-gap and fan-out contracts live in [`docs/data-foundation-gap.md`](docs/data-foundation-gap.md). Enrichment decisions, feasibility notes, deferred fields, and open collection checks live in [`docs/data-enrichment-decisions.md`](docs/data-enrichment-decisions.md).

**Jump to variable tables:** [1. Raw trade](#1-raw-trade-record-real-time) · [2. Single-trade](#2-single-trade-features-real-time) · [3. Market context](#3-market-context-at-trade-time-real-time) · [4. Wallet profile](#4-wallet-profile-as-of-the-trade-real-time) · [5. Wallet in market](#5-wallet-in-this-market-real-time) · [6. Network](#6-cross-wallet-and-network-features-real-time) · [7. Labels](#7-market-resolution-and-per-trade-outcomes-labels-only) · [8. After-trade](#8-after-trade-behaviour-labels-only) · [9. Provenance](#9-provenance)

### Codes used in the tables


| Column | Values |
| --- | --- |
| Source | Where the value comes from. `API` = Data API v2 (`/v2/trades`, `/v2/activity`, `/v2/resolutions`). `Gamma` = market and event metadata and resolution. `CLOB` = price history. `Chain` = Polygon logs (fill receipts, redemptions). `Dune` = curated `polymarket_polygon` tables synced into a local cache (`users_address_lookup_v2`). `Model` = cheap structured decision model or LLM over market text (for example Jev). `Derived` = computed from your own stored trades. |
| Priority | `Core` = needed for the first models. `Useful` = adds signal or helps rule out false positives. `Optional` = research extra. |
| Feasible | Verified against live APIs, OpenAPI schemas, Gamma responses, Polygon receipts, and Dune's curated catalog — do not assume availability from the Source label alone. Feasible describes **coverage reliability**, not “skip this field.” `Yes` = verified available for every trade near real time at scale (API and/or your own Polygon log index, plus your stored trade feed for Derived). `Partial` = attempt collection; expect material gaps, enrichment holes, V1- or V2-only fields, or lagged cache/indexer paths — persist what you get and explain holes with status columns (for example `receipt_status`), never treat null alone as “not attempted.” `Later` = not knowable at trade time, but collect on the delayed schedule at scale. `No` = stated path does not work for every trade in real time at scale; do not pretend it does — find a substitute, defer, or leave explicitly out of scope. |
| Notes | General guidance for the row (how to compute, where to join, when Later fields fill). `—` means nothing beyond the other columns. |
| Concern | Why Feasible is Partial or No, enrichment holes, reliability traps, infra that can fail, or soft and heuristic bounds. `—` when Feasible is Yes or Later and no material issue is called out. |
| Table | Physical home when persisted: `trades`, `markets`, `trade_features` (sections 2 through 6 when materialized; otherwise compute in analysis from trade-time sources), `trade_labels`, `market_resolutions`, `proxy_funding`, `wallets`, `funder_fanout`. Optional later: `risk_assessments` if a scoring pass is added. Snapshot tables (`markets`, Dune owner fields) use `known_at` for trade-time joins. Event-sourced funding/hydrate facts rebuild by event time (see Versioned dimensions in [`docs/data-storage-architecture.md`](docs/data-storage-architecture.md)). |




### Collection rules

1. **Persist the feed, then derive.** Ingest all-participant observations (`taker_only=false`) for markets Knowability admits. Store one row per API observation (maker and taker). The API has no maker/taker role field. Market-level aggregates count each match once via a fill fingerprint (see `trades` under Canonical tables in [`docs/data-storage-architecture.md`](docs/data-storage-architecture.md)). Wallet-level features and hydrate use every row for that `proxy_wallet`. You can recompute feature definitions from facts you stored, but you cannot recover fills you never wrote. Quiet fills must leave a `trades` row; signal gating must never decide whether a fill is stored.
2. **Prevent data leakage.** Trade-time and near-real-time features (sections 1 through 6) must come from information available at or before the trade fill. You must also be able to collect them within a few minutes of settlement. Allowed sources include the API row; Gamma/UMA/Dune-owner via last `markets`/`proxy_funding` snapshot with `known_at` at or before `trade_ts`; Transfer-log funding and lifetime hydrate rebuilt from events with event time before `trade_ts` (not from a hydrate/`proxy_funding` snapshot whose `known_at` is after the trade); on-chain receipt decode; and derived windows over fills already stored. Do not treat a field as trade-time if it only appears hours later, needs a post-hoc research pass, embeds future prices, outcomes, or follower flow, or is joined from the latest snapshot when you recompute later. Later analysis of the same stored `live_as_of` row must use that same cutoff. `fully_enriched` is retrospective: Dune owner, wallet type, and creation may come from the latest `proxy_funding` row, even when that row's `known_at` is after `trade_ts` and even when its deposits fall after the fill. Do not copy that retrospective identity onto `live_as_of`. Funding payload still comes only from a covering row whose deposits stop at the fill.
3. **Labels stay out of that trade's trade-time features.** Fill sections 7 and 8 and resolution joins later: after 1 hour, after 24 hours, at resolution, and at resolution plus 30 days. Those fields evaluate the trade after the fact. Once they are in the past, they may feed trade-time features for later trades by the same wallet. Never write them into that trade's sections 1 through 6 or its `trade_features` row. This pipeline collects data first and does not require live inference. The trade-time versus label split is still a storage contract (and the firewall a future live decision/execution consumer must respect).
4. **Version everything.** Record feature versions, knowability-policy versions, enrichment-budget versions, and source versions so older rows stay interpretable when definitions change.
5. **Cold start and burn-in.** Do not backfill the historical global tape. Collect market-wide windows forward from `archive_start_at` so they fill over time. On first featured sight of a wallet, you may hydrate that wallet's lifetime aggregates once (see section 4, wallet profile). Cold start does **not** mean “all data is unusable for a while.” Durable fill facts on `trades` are valid from day one. What is systematically wrong—not merely sparse—are **path-dependent windowed** features (24h/7d denominators, λ, burst origin, wallet-in-market ranks, and similar sections 2–6 lookbacks) until the archive has burned in. See Cold-start burn-in policy in [`docs/data-storage-architecture.md`](docs/data-storage-architecture.md).
6. **Same-second total order.** For “before this trade,” burst origin, entry rank, signed canonical-leg picks, and similar ties, order by `(trade_ts, block_number, log_index, observation_id)`. Missing `block_number` / `log_index` sort after peers that already have locators at the **as-of** instant used for that computation. See **Order as-of enrichment contract** below—this rule alone is not a stable live↔research contract.
7. **Flag incomplete tape windows.** Keep computing windowed market features when ingest proof fails; set `data_complete` beside them (section 9). Do not null features only because the flag is false/null. Primary analysis on `data_complete=true`; sensitivity on false/null. Development soaks on `featuring_audit_scratch` check data quality while producers are still being built. Those soaks start and stop on purpose, so empty hours between soaks are expected and are not a primary-study defect. Primary study waits on continuous collection. During continuous collection, collector-off intervals must leave a durable hole. Collection rule 5 still forbids global historical tape backfill.
8. **Assessments are not the tape.** `risk_assessments` (monitor scoring evidence) is optional and sparse. It must never substitute for `trades`. Market windows, denominators, and `data_complete` are rebuilt from the admitted `trades` tape plus gap markers.
9. **Partial is still collect.** `Feasible=Partial` means the value will sometimes be missing or delayed, not that the collector should ignore the field. Persist available values for Core and Useful Partial rows; record per-arm status when enrichment can fail or skip. Phase sequencing may delay *when* an expensive Partial path is wired (for example Chain receipts in Phase B platform, with Core/Useful convenience materialization in B.1/B.2), but the long-run archive still aims to collect those fields. `Later` waits for its schedule. `No` stays out until a working path exists.

### Order as-of enrichment contract (locked)

Rule 6’s sort key is well-defined, but **without** `block_number` / `log_index` the total order among same-`trade_ts` fills is convention-dependent: missing locators sort after enriched peers, so burst originator, entry rank, and signed canonical-leg picks **move** when receipts later fill locators. A rematerialization that uses post-enrichment locators can disagree with what a live consumer would have seen minutes after the fill.

**Locked (Phase B owns materialization; do not pretend A0 tape order is live-stable):**

1. Treat order-dependent Derived fields (burst origin / leader, entry rank, same-second “before this trade” membership, signed canonical-leg choice when ties remain) as **as-of** values. Every materialized write must record which contract produced them.
2. Two allowed contracts — never mix silently in one primary study or one live decision path (table below).
3. Do **not** overwrite a frozen `live_as_of` row in place when a peer’s receipt arrives later. Rematerialize under a new `feature_version` (and/or `order_as_of_contract=fully_enriched`) if you want the post-receipt order.
4. A0 does not need to freeze ranks (no featuring/`trade_features` yet). The instability is still real for any early analysis that applies rule 6 on a partially enriched tape—label that stratum or wait for Phase B’s contract.
5. Rejected: “rematerialize from warm facts always equals live”; or sorting by ingest arrival / `observation_id` alone while claiming on-chain total order.

| Contract | Locators used | Use |
| --- | --- | --- |
| `live_as_of` | Only locators known at feature decision time (peers still missing locators sort after per rule 6) | Default for any future live decision/execution consumer; freeze the computed fields (and `feature_version` / `order_as_of_contract`) on `trade_features` or equivalent |
| `fully_enriched` | Rematerialize after receipts using locators then present | Research / sensitivity only when labeled; may disagree with `live_as_of` |

## Repository foundation gap and required fix

Normative foundation-gap requirements, observation fan-out, write-failure, and recovery live in [`docs/data-foundation-gap.md`](docs/data-foundation-gap.md).

## Data storage architecture

Normative tables, retention, market coverage, knowability, featuring, and capacity live in [`docs/data-storage-architecture.md`](docs/data-storage-architecture.md).

## Enrichment decisions

Budget, degrade order, per-arm statuses, funding writers, lifetime hydrate, and related repair rules live in [`docs/data-enrichment-decisions.md`](docs/data-enrichment-decisions.md).

## 1. Raw trade record (real time)

Admitted all-participant observations (`taker_only=false`). Stable market attributes live on `markets`. Keep `onchain_direction` beside API `side` when enriched ([Dubach](https://arxiv.org/html/2604.24366v2) prior only; see primer).

We decided: store maker and taker legs in `trades`. Market-level aggregates count each match once (fill fingerprint; see Canonical tables in [`docs/data-storage-architecture.md`](docs/data-storage-architecture.md)). Wallet-level fields use every row for that wallet. Featuring is per observation: regime-eligible and notional bar (see Featuring in [`docs/data-storage-architecture.md`](docs/data-storage-architecture.md)); both legs of one match may feature independently if each passes.

Retain (hot vs warm on `trades`; see Retention):


| Retain | Meaning |
| --- | --- |
| Warm | On the compact fact in hot and warm (and any export of that fact) |
| Warm if enriched | Same if set while hot; else null |
| Hot only | Dropped at compaction; not required for warm rebuilds / ML |
| Join `markets` | Read from `markets` (optional hot denorm for debugging) |


Table is the durable physical home (see Codes). For section 1, that is almost always `trades` or `markets`.


| Variable | What it is | Source | Priority | Feasible | Retain | Table | Notes | Concern |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `observation_id` | Slice 001 observation `identity` (SHA-256 of the canonical identity tuple) | Derived | Core | Yes | Warm | `trades` | Same tuple as ingest: tx, wallet, `conditionId`, asset, side, canonical price/size, timestamp. See slice 001 data model. | Do not redefine; size/price canonicalization is owned there. |
| `transaction_hash` | Settling Polygon transaction | API | Core | Yes | Warm | `trades` | Always on the API row. | — |
| `receipt_status` | Receipt enrichment arm: `not_attempted` / `pending` / `ok` / `partial` / `failed` / `skipped_budget` | Derived | Core | Yes | Warm | `trades` | Required on featured rows; explains null receipt fields. | Do not infer attempt/failure from null `onchain_direction` alone. |
| `gamma_enrichment_status` | Gamma/markets arm: `ok` / `partial` / `failed` / `pending` | Derived | Core | Yes | Warm | `trades` | Market join, outcome repair, UMA/knowability refresh for this feature pass. | — |
| `log_index`, `block_number` | On-chain location within the transaction / block | Chain | Core | Partial | Warm if enriched | `trades` | Set when `receipt_status` is `ok` or `partial`. | Null when not attempted, skipped, failed, or pending—see `receipt_status`. |
| `trade_ts` | Block timestamp of the fill (UTC) | API, Chain | Core | Yes | Warm | `trades` | API `timestamp` is block time (epoch seconds). Prefer matching the receipt block timestamp if you enrich on-chain. | — |
| `observed_at` | When your collector first saw the row; `ingest_lag_s` = observed_at − trade_ts | Derived | Useful | Yes | Warm | `trades` | Local collector clock in UTC; keep for lag audits. | — |
| `proxy_wallet` | Trading account (Safe, Magic or deposit-wallet proxy) | API | Core | Yes | Warm | `trades` | Always present on `/v2/trades`. | — |
| `condition_id`, `token_id`, `outcome`, `outcome_index` | Market, outcome token and raw API labels | API | Core | Partial | Warm | `trades` | Always store raw; repair via token metadata below—do not drop the trade. | `outcome_index=999` / empty `outcome` are common unlabeled rows. |
| `outcome_repaired`, `outcome_index_repaired`, `outcome_repair_status` | Human outcome label and index after Gamma/`token_id` lookup | Gamma, Derived | Core | Yes | Warm | `trades` | Map `token_id` to outcome; status `not_attempted` (A0 default) / `ok` / `unrepaired` / `not_needed`. First-class KPI (see Outcome-repair quality). Phase C primary labels require `ok` or `not_needed`. | Needed for win/loss and side-of-market; `999`/empty are common—unrepaired at scale poisons labels. |
| `side` | BUY or SELL as reported by the API | API | Core | Yes | Warm | `trades` | Feed truth; market-tape signed aggregates use this. | — |
| `onchain_direction` | Direction from the `OrderFilled` event (V1 asset ids; **V2 explicit `side` + tokenId**) | Chain | Core | Yes | Warm if enriched | `trades` | Beside `side`; optional per-row exposure when `receipt_status=ok` and mapping clear. Live tape is mostly V2 (2026-11). V2 taker-order events use the aggressor's `side`; maker-order events invert `side` for the taker. | Null meaning is `receipt_status`, not “unknown direction.” Never claim `ok`/`partial` without locators/direction (per-leg decode). Failed decode clears locators and role fields. |
| `counterparty_wallets` | Wallet(s) on the other side of the fill; wash / cluster links | API, Chain | Useful | Yes | Warm if enriched | `trades` | When receipt is `ok` / `partial`, keep decoded opposite wallets. Tape assist may add same-tx opposite-side or complementary-token legs, including unfeatured small legs. Do not replace that list with every other same-tx wallet. Never store a V2 exchange. | Null until tape pair or receipt supplies them; see `receipt_status`. Failed decode clears receipt counterparties. |
| `price` | USDC per share, 0–1 | API | Core | Yes | Warm | `trades` | — | — |
| `size_shares`, `notional_usdc` | Shares filled; size × price | API | Core | Yes | Warm | `trades` | API `size` is shares; notional = size × price. Never put `filter_type=CASH&filter_amount=5000` (or any size filter) on archive ingest—scoring/featuring views only. | — |
| `fee_usdc` | Fee charged on the fill | Chain | Optional | Yes | Warm if enriched | `trades` | Convert from raw 1e6 units on the `OrderFilled` decode. V2 maker fills use the maker-order fee; V2 taker fills use the taker-order fee. | Set when `receipt_status` is `ok` or `partial`. Null when not attempted, skipped, failed, or pending. |
| `fills_in_tx` | Number of fills this wallet got in the same transaction (one order sweeping several levels) | Derived | Useful | Yes | Warm if enriched | `trades` | Count OrderFilled (or API rows) for this wallet in the same `transaction_hash`. | Incomplete unless `receipt_status` is `ok`/`partial`. |
| `exchange_version` | V1 CTF Exchange, V2 (from 28 Apr 2026), or Protocol V2 (new markets from about 2 Nov 2026, tentative) | Chain | Core | Yes | Warm if enriched | `trades` | Map emitting contract address (CTF V1/V2, NegRisk, Protocol V2 / Dune `v3`). | Protocol V2 cutover date is tentative; null if never enriched. |
| `neg_risk` | Trade went through the multi-outcome (Neg Risk) exchange | Chain, Gamma | Useful | Yes | Warm | `trades` | Prefer durable copy on `trades` (also on `markets`). | Do not depend on hot-only denorm alone. |
| `title`, `slug`, `event_slug` | Market and event names | API, Gamma | Core | Partial | Join `markets` | `markets` | May denormalize on the hot `trades` row for debugging; warm analysis joins `markets`. | API `event_slug` / titles are often empty until Gamma repair. |
| `source` | Which endpoint or table the row came from | API | Core | Yes | Warm | `trades` | Tiny enum/string; keep on the compact fact. | — |
| `raw_row_json` | Untouched API payload | API | Core | Yes | Hot only | `trades` | Required on the hot `trades` row for every admitted observation in A0+. The observation bus must carry the provider bytes (or an equivalent durable raw capture) through to insert—do not drop raw because the poller “already parsed.” Dropped at hot→warm compaction. Config may disable raw retention only under a versioned cost flag that **amends** this row’s Priority/Feasible for that deployment; silent omission is not allowed. | Rebuilds and ML must not require it after warm compaction. Disk cost: see Provisional capacity. |
| `wallet_history_complete`, `archive_start_at` | Whether lifetime hydrate succeeded for this wallet; when this archive began collecting | Derived | Core | Yes | Warm | `trades` | Prefer `wallet_hydrate_status` on features (section 4 dualism); `wallet_history_complete` may mirror `hit`. `archive_start_at` is collector start for burn-in. | Burn-in ≠ hydrate completeness. Lifetime ≠ archive-path history. |




## 2. Single-trade features (real time)

These describe one bet on its own: what it paid, how big it was for this market and wallet, and when it happened.

Kyle λ / implied depth (tape-only). Trailing price impact per $ of signed flow on the admitted tape before `trade_ts`, one print per fingerprint, signed per Canonical tables (API `side` on the convention canonical leg). Binary / two-outcome markets: fold the complementary outcome onto the subject token (`1 − p`, side flip) before λ / imbalance / `price_before`, including Yes/No, Up/Down, Over/Under, and named binaries; multi-outcome stays per-token. Depth from 1/λ (not L2). Require min trades/notional or leave null. Soft until the signed-flow / aggressor gate; do not overweight on convention alone.

When materialized for featured trades, these land on `trade_features`. Otherwise compute in analysis from `trades` plus trade-time sources under Collection rules, rule 2.


| Variable | What it is | Source | Priority | Feasible | Table | Notes | Concern |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `bet_outcome_prob` | Price of the outcome this fill opens or adds (bet-direction only) | Derived | Core | Yes | `trade_features` | Current producer treats BUY as exposure-increasing and SELL as not. SELL stays null with `buy_side_exposure_proxy`. Do not flip every SELL to “buy the other side.” Owner decision 2026-12-24 kept that SELL stratum. | Archive inventory is not computed on the current producer. |
| `payoff_multiple` | 1 / `bet_outcome_prob`: return per $ if right | Derived | Core | Yes | `trade_features` | Only when `bet_outcome_prob` is set; guard division by zero. | Undefined/infinite if price is 0. |
| `max_profit_usdc` | Shares × (1 − price): profit if the bet wins | Derived | Core | Yes | `trade_features` | Only when `bet_outcome_prob` is set (position-opening / exposure-increasing fills). | — |
| `size_vs_market_median_24h` | ~~Notional / median trade notional in this market over the prior 24 h~~ **Retired from Core (`b.v15+`)** | Derived | — (retired) | — | — | Dropped: under featuring notional gate (≥$2k) raw ratio is almost always ≫10 vs micro-tape medians — not a meaningful Core signal. Prefer peer/log analysis offline if needed. | Do not reintroduce as Core without a peer-cohort definition. |
| `size_zscore_market` | Log-notional z-score vs the market's prior 7 days | Derived | Useful | Yes | `trade_features` | Needs prior-7d market history in the archive. | Biased if only featured fills are stored. |
| `size_vs_volume_24h` | Notional / market 24 h **admitted** volume (fingerprint once; **not** wash-excluding) | Derived | Core | Yes | `trade_features` | Use full-tape volume. Wash-excluding impact lives in Useful diagnostics below. | Do not silently swap in wash-cleaned volume while enrichment is featured-only. |
| `size_vs_volume_24h_ex_wash` | Notional / 24 h volume excluding wash-flagged fills | Derived | Useful | Partial | `trade_features` | Wash via section 6; incomplete for non-featured small flow (see Featuring cost vs recall). | Structural undercount under $2k gate—diagnostic only, not Core. |
| `kyle_lambda_1h`, `kyle_lambda_24h` | Trailing Kyle λ: outcome price move per $ of signed flow in each window before this trade | Derived | Useful | Partial | `trade_features` | Tape-only; convention canonical leg (taker if known else rule 6); API `side`; two-outcome complementary fold. Soft until signed-flow / aggressor gate. | Convention ≠ aggressor truth; gate KPI before primary overweight; null if window too thin. |
| `lambda_percentile` | Percentile of trailing λ vs this market’s own recent history (versioned window) | Derived | Useful | Partial | `trade_features` | Prefer same-market history over global cross-section. | Needs enough prior windows; admitted-tape only. |
| `size_over_implied_depth` | This notional / depth implied by trailing λ (e.g. notional × λ, or vs $ per 1¢ move) | Derived | Useful | Partial | `trade_features` | Better “large in a thin market” flag than raw notional ratios; freeze at trade time. | Realized impact depth, not L2 book; inherits λ nulls and sign errors. |
| `size_vs_wallet_median` | Notional / this wallet's median prior trade (within-trader size, per Mitts & Ofir) | Derived | Useful | Partial | `trade_features` | Full-archive prior median (no newest-N cap); stratify on `wallet_hydrate_status`. **Demoted from Core** when used as lifetime median without `hit`. | Undercount/unstable on `partial`. |
| `round_size` | Notional within 1% of a round number ($1k, $5k, $10k) | Derived | Optional | Yes | `trade_features` | — | — |
| `secs_to_deadline` | Time from trade to the market's end date ("X by date Y") | Gamma | Core | Yes | `trade_features` | From trade-time `markets.end_date` / Gamma `endDate` (`known_at ≤ trade_ts`). Negatives = at/past end (contracted). Stratify with `is_deadline_contract` before treating as urgency. | Null when `endDate` is missing; joining only the current `markets` row would leak later dates. |
| `secs_since_market_open` | Time from market creation to trade | Gamma | Useful | Yes | `trade_features` | From trade-time `markets` created/start dates. | — |
| `hour_et`, `weekday`, `off_hours` | Local time; nights and weekends (US Eastern) | Derived | Useful | Yes | `trade_features` | From `trade_ts`; DST via America/New_York. | — |




## 3. Market context at trade time (real time)

These record what the market looked like the instant the trade happened, rebuilt from stored trades and Gamma's market fields. Market type matters: insider risk is highest in markets decided by an individual or small group and lowest for public votes ([ACDC](https://acdatacollective.org/work/insider-risks-in-polymarket-political-markets/)). Keep the full Gamma tag list and a derived coarse `category` on every analysis row (via join) and compare results within them.

Stable market attributes live on versioned `markets`: live joins use the current row; trade-time joins use `known_at` at or before `trade_ts`. Microstructure and knowability flags at `trade_ts` live on `trade_features` when materialized, else join the trade-time `markets` version.

UMA proposal state (Gamma). Poll `umaResolutionStatus` / `umaResolutionStatuses` into `markets`. On change insert a new `markets` version with `known_at`. Optionally freeze on featured `trade_features`. Once a price is `proposed`, late buying near certainty is usually harvesting. That is a cheap high-precision false-positive filter. Never overwrite a version in place or rejoin only the current row when recomputing older trades.


| Variable | What it is | Source | Priority | Feasible | Table | Notes | Concern |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `question`, `description`, `resolution_source` | Market title, full wording, and resolution source URL | Gamma | Core | Yes | `markets` | Gamma `question`, `description`, `resolutionSource`; join at read time. | — |
| `event_id`, `event_title`, `sibling_markets` | Parent event, its title and its other outcomes | Gamma | Core | Yes | `markets` | From Gamma event embed / `GET /events`. | — |
| `tags` | Full Gamma tag list: each `{id, slug, label}` with `include_tag=true` | Gamma | Core | Yes | `markets` | Primary taxonomy. | Do not rely on often-null top-level Gamma `category`. |
| `category` | Coarse bucket (e.g. sports, politics, finance, crypto, other) from tags then title keywords | Derived | Core | Yes | `markets` | Versioned parent-tag map. | Ignore Gamma's usually-null `category` string. |
| `category_source`, `category_tag_slug` | How `category` was chosen: `tag` / `title` / `unknown`, plus winning tag slug when `tag` | Derived | Core | Yes | `markets` | Audit / rematerialize when the tag map version changes. | — |
| `series_slug`, `series_recurrence` | Parent Polymarket series when present | Gamma | Core | Yes | `markets` | From event `seriesSlug` / `series[].recurrence`. Knowability series/template cache key. | — |
| `knowability_template_id` | Normalized market-shape id after slotting entities out of the question | Derived | Core | Yes | `markets` | e.g. `SPORTS_MATCHUP_WINNER`, `CRYPTO_UP_OR_DOWN_WINDOW`, `EARNINGS_BEAT_EPS`. | — |
| `info_knowability_regime` | Privileged-knowledge structure before public resolution | Model, Cache | Core | Yes | `markets` | Values under `knowability.v5`: `no_private_edge`, `private_edge_possible`, `unknown`. See Knowability. | Mis-classifying `no_private_edge` as featured-eligible wastes enrichment; `unknown` fail-opens. Version the regime. |
| `knowable_from` | Legacy onset column (unused under `knowability.v5`) | — | Optional | Later | `markets` | Retained nullable for historical `windowed` rows; new classifications leave null. | Do not revive onset-based regimes without a policy bump. |
| `knowability_label_source` | How the regime was chosen: `override`, `series`, `question`, `template`, `title_rule`, `model`, or `unknown` | Derived | Core | Yes | `markets` | Audit + cost control. `title_rule` = deterministic easy public-title short-circuit before Decisions. | — |
| `knowability_confidence`, `knowability_model_version` | Confidence plus prompt/model (or cache-entry) id | Model, Cache | Core | Yes | `markets` | Rematerialize on schema/model-version change. | — |
| `could_outcome_be_knowable` | At trade time: could a privileged insider already know the outcome? | Derived | Core | Yes | `trade_features` | Maps `private_edge_possible`→true / `no_private_edge`→false. **Do not use as a primary feature inside featured cohorts** (featuring already selects private-edge; FE soaks are ~100% true). Prefer `info_knowability_regime` + `knowability_label_source`. | Null if regime is `unknown`. |
| `insider_knowledge_phase` | Soft timing heuristic inside a private_edge_possible regime (optional research) | Derived | Useful | Partial | `trade_features` | Optional research aid; not a separate knowability regime. | Heuristic only—not a hard ground truth. |
| `is_deadline_contract` | "Will X happen by date Y" wording heuristic | Derived | Core | Yes | `trade_features` | Orthogonal to knowability regime. | Wording heuristic can misclassify. |
| `uma_resolution_status` | UMA oracle lifecycle at trade time (e.g. `proposed`, `disputed`, `resolved`, or null) | Gamma | Core | Yes | `markets` | From Gamma; new `markets` version on change; optional copy on `trade_features`. Null if non-UMA / not started. | Joining only the current row after status advances leaks. |
| `proposal_pending` | True when a UMA price proposal is public (`proposed`) at trade time | Derived | Core | Yes | `trade_features` | FP filter: post-proposal buying at ~97¢ is usually harvesting, not insider activity. Keep `disputed` separate. Derive from trade-time `uma_resolution_status`. | — |
| `market_created_at`, `end_date` | Lifecycle dates | Gamma | Core | Yes | `markets` | — | — |
| `outcome_rank_in_event` | Price rank of chosen outcome among siblings at trade time (1 = favourite) | Derived | Core | Yes | `trade_features` | Needs sibling prices at trade time. | Missing siblings → null/rank-1 of 1. |
| `event_outcome_count` | Number of outcomes in the event | Gamma | Useful | Yes | `markets` | — | — |
| `price_before` (1 min, 1 h, 24 h) | Last trade price of the outcome at each lag before the trade | Derived | Core | Yes | `trade_features` | Last fingerprint price only (both legs share `price`; ignore `side` / canonical-leg signer). Two-outcome: complementary-token prints enter the subject tape as `1 − p`. | Sparse early tape → null lags; token-only binary lags miss No-leg updates. |
| `price_drift_1h` | Price change over the hour before the trade | Derived | Core | Yes | `trade_features` | From `price_before` 1h vs trade price. | — |
| `volume_24h_rebuilt`, `volume_1h_rebuilt` | Market notional over prior 24 h and 1 h | Derived | Core | Yes | `trade_features` | From admitted `trades`, once per fill fingerprint. | Biased if featured-only; double-counts if every observation row is summed. |
| `volume_24h_ex_wash` | Same, excluding wash-flagged fills | Derived | Useful | Partial | `trade_features` | Same fingerprint volume; counterparties + `proxy_funding` clusters. **Demoted from Core** (2026-11-15): featured-only enrichment undercounts small coordinated wash. | Structural undercount under $2k gate—diagnostic / sensitivity, not primary denominator. |
| `market_wash_share_24h` | Share of prior 24 h volume flagged as wash | Derived | Useful | Partial | `trade_features` | Same wash definition. | Same structural undercount as `volume_24h_ex_wash`. |
| `trades_10m`, `trades_1h` | Trade count in the market before this one | Derived | Useful | Yes | `trade_features` | Full admitted feed; count once per fill fingerprint. | — |
| `unique_traders_24h` | Distinct wallets trading in the prior 24 h | Derived | Useful | Yes | `trade_features` | Full admitted feed. | — |
| `buy_imbalance_1h` | Net volume into this outcome over the last hour / total | Derived | Useful | Partial | `trade_features` | Same signing/fold rules as Kyle λ. **Demoted from Core** until signed-flow / aggressor gate passes. | Convention-signed only; no API aggressor role. |




## 4. Wallet profile as of the trade (real time)

These describe who placed the bet, using only what was true before it. They cover two insider types. One-shot wallets are fresh, funded just in time, and focused on one event. Repeat "Orcas" place few bets, in one category, with improbable win rates ([Gomez-Cram via Nechepurenko](https://arxiv.org/html/2605.02287); [ACDC](https://acdatacollective.org/wp-content/uploads/2026/08/ACDC-Classifying-Insider-Trading-Risk.pdf)). A related pattern is a dormant wallet topped up shortly before a large trade. Use last-deposit timing and size, not only first-funding-to-first-bet. Use the wallet's trade history, not its Polygon transaction count, which is meaningless for proxy wallets.

Identity and funding: for live featuring, join the current `proxy_funding` row. On change, update `proxy_funding` / `funder_fanout` caches. Optional copies on `trade_features` are convenience only. Rematerialize per Versioned dimensions (`live_as_of` owner via freeze / `known_at`; `fully_enriched` owner via the latest funding row; Transfer edges and fanout via event time).

How funding is resolved: prefer current `proxy_funding`; on miss or featured top-up refresh, Transfer-log path as under Enrichment decisions in [`docs/data-enrichment-decisions.md`](docs/data-enrichment-decisions.md). Mark `first_funding_exact` there.


| Variable | What it is | Source | Priority | Feasible | Table | Notes | Concern |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `owner_address`, `wallet_type` | Signer that controls the proxy; Safe / Magic / deposit wallet | Dune (`users_address_lookup_v2`) | Core | Partial | `trade_features` | Dune-only via `proxy_funding` (Transfer logs do not provide owner); ~1h curated/sync lag. Deposit wallets have no owner. | Fresh wallets (main featuring target) almost always miss until the next Dune sync. |
| `wallet_created_at` | Proxy creation time | Dune, Chain | Core | Partial | `trade_features` | Dune or on-chain creation writer; Dune has ~1h lag. | Same: brand-new proxies null at trade time. |
| `first_funded_at`, `first_funder` | First **external** deposit time and sending address (Polymarket protocol/settlement contracts excluded) | Dune, Chain | Core | Yes | `trade_features` | Transfer `transfer_logs_v3+`: `first_funder` is external-only. Gate strong cluster use on `first_funding_exact`. Protocol-only inbounds → null + `funding_protocol_only`. | Shared deposit/bridge `from` is still a weak link; `transfer_logs_v4` ignores inflows under $1. |
| `first_funded_tx_hash` | Tx hash of that first funding transfer | Dune, Chain | Core | Yes | `trade_features` | Needed for route decode; set by either path. | — |
| `first_funding_usdc` | Amount of the first **external** inbound in-window (birth deposit size) | Chain | Core | Yes | `trade_features` | Transfer hit only (`b.v19+`); distinct from `last_deposit_usdc` (may be a later top-up). | Sparse while external hits are rare; null + funding reasons otherwise. |
| `funding_exactness_reason` | Why `first_funding_exact` is true/false (Transfer genesis / lookback honesty) | Derived | Core | Yes | `trade_features` | Echo of payload `exactness_reason` (`b.v19+`): e.g. `genesis_empty_prefix`, `creation_outside_lookback`, `protocol_only_inbound`, `missing_wallet_created_at`, `truncated`. | Stratify “exact=0” — created_at can land while creation is outside lookback. |
| `creation_in_window` | Whether resolved creation block fell inside the Transfer lookback | Derived | Core | Yes | `trade_features` | Bool from Transfer payload (`b.v19+`). | False with created_at set ⇒ not genesis-exact in this window. |
| `funding_capital_kind` | Capital provenance stratum: `external` / `protocol_only` / `no_usdc_in_window` | Derived | Core | Yes | `trade_features` | From Transfer payload counts after protocol split (`b.v17+`). Use to stratify miss vs payout-only wallets. | Does not prove lifetime genesis; window-bounded. |
| `has_external_inbound`, `has_protocol_inbound` | Whether lookback saw any external vs protocol USDC Transfer to the proxy | Derived | Core | Yes | `trade_features` | Sidecar to `first_funder`; protocol evidence retained without poisoning external funder. | — |
| `external_inbound_count`, `protocol_inbound_count` | Counts of external vs protocol inbounds in the scanned window | Derived | Core | Yes | `trade_features` | `inbound_count` on payload equals external count for back-compat. | Truncation/pruning still bound completeness. |
| `first_protocol_funder`, `last_protocol_funder` | Earliest/latest Polymarket protocol contract that sent USDC in-window | Chain | Core | Yes | `trade_features` | Settlement/CTF/exchange payouts; never written into `first_funder`. | Not external capital; analysis-only stratum. |
| `funding_source` | Which writer set funding edges: `dune` / `transfer_logs` / `miss` | Derived | Core | Yes | `trade_features` | Audit live vs curated path. | — |
| `first_funding_exact` | Whether `first_funder` is proven lifetime-first, not merely earliest in a bounded log window | Derived | Core | Yes | `trade_features` | `true` for Dune curated first fund or genesis-backed Transfer walk; `false` when window-truncated. | Window-earliest on an older Dune-missed wallet is often a later top-up; do not strong-cluster on it. |
| `funding_route` | Direct transfer vs Polymarket deposit/bridge (weak link) | Chain (from funding tx) | Core | Yes | `trade_features` | Classify from the receipt of `first_funded_tx_hash`: `router_or_deposit` for onramp and deposit-service funding, else `direct`. | Null without tx hash; bridge routes weaken attribution. |
| `first_funding_token` | Token of first external deposit (USDC.e / native USDC / pUSD) | Chain | Useful | Yes | `trade_features` | Optional token label; amount is Core `first_funding_usdc` (`b.v19+`). | Null when decode fails. |
| `secs_funding_to_first_bet` | Gap between first deposit and lifetime first trade | Derived | Core | Yes | `trade_features` | One-shot birth pattern; prefer `lifetime_first_trade_ts` once hydrated. | Null on funding miss or hydrate miss. Does not catch reactivation top-ups. |
| `last_deposit_at`, `last_funder`, `last_deposit_usdc` | Most recent inbound stablecoin transfer before this trade | Chain | Core | Yes | `trade_features` | From the same Transfer-log inbound list (`ts < trade_ts`); min-amount filter recommended. | Bridge `from` still weak; sell/exit proceeds can look like deposits. |
| `last_deposit_to_trade_secs` | `trade_ts − last_deposit_at` | Derived | Core | Yes | `trade_features` | Reactivation / top-up-before-bet timing. | Null when no prior inbound in the scanned window. |
| `funding_to_notional_ratio` | This trade notional / last deposit amount | Derived | Core | Yes | `trade_features` | Versioned; optional alt: notional / sum of inbounds in a 24–72h window. | Dust last-deposit inflates ratio—apply min amount or prefer largest inbound in-window. |
| `funding_lookup_status` | `hit` / `miss` / `pending` / `skipped_budget` / `failed` after Dune join and optional live-log attempt | Derived | Core | Yes | `trade_features` | Distinguishes cache miss from budget skip / RPC failure. | `hit` requires ≥1 **external** inbound; protocol-only windows stay `miss` with `funding_capital_kind=protocol_only`. `miss` ≠ `skipped_budget`. |


Lifetime history and skill (all strictly before the trade). Materialized on `trade_features` for featured trades.

How lifetime aggregates are built: one budgeted per-wallet hydrate on first featured sight (see [`docs/data-enrichment-decisions.md`](docs/data-enrichment-decisions.md)); later trades rebuild from those events plus later archive fills. Path-dependent features that need category maps, receipts, or in-archive graphs stay archive-derived below.

### Two wallet-history stories (locked — do not unify)

Hydrate is **featured-only** and **page/time-capped**. Archive concentration features are **blind to pre-archive history by design**. These are two incompatible “wallet history” objects—not two views of the same complete ledger.

| Family | Grain / source | What it can claim | Structural hole |
| --- | --- | --- | --- |
| **Lifetime (`lifetime_`*)** | Featured hydrate ± later archive fills (`wallet_hydrate_status`) | Pre-`trade_ts` Polymarket activity when the walk completes (`hit`) | Heavy wallets often `partial`/`null`; non-featured wallets never hydrated |
| **Archive-path** | Admitted `trades` since `archive_start_at` (+ maps/receipts) | In-archive concentration, cadence, category skill under your maps | Blind to pre-archive / never-admitted history; not a lifetime substitute |

**Analysis contract:**

1. Every primary study that uses wallet-history features must **pick one family** (or join both with explicit strata)—never pool them as interchangeable Core inputs.
2. Any use of `lifetime_*` in primary analysis must **stratify on `wallet_hydrate_status`**: default primary filter `hit`; `partial` only as a labeled sensitivity stratum; do not pool `miss` / `pending` / `skipped_budget` / `failed` with `hit`.
3. **Forbid silent hybrids** such as “prefer hydrate volume else archive volume” without a persisted `history_source` (or equivalent) and status. Do not invent Core by falling back across families.
4. Completeness-sensitive lifetime fields (`lifetime_is_first_trade`, `share_of_lifetime_volume`, `lifetime_skill_pvalue`, and analogous skill/share claims) are **Useful until status is `hit`** for that row’s cohort—collect under Partial rules, but do not overweight as Core ground truth on `partial`/null. Raising hydrate page/time caps for a research cohort is a separate versioned budget decision; it does not erase the dualism.
5. Archive-path concentration stays Core **only as an archive-path claim** (Concern: pre-archive blindness remains). Do not “fix” it with hydrate lifetime summaries that lack event/category maps.
6. Phase B owns hydrate + status persistence; A0 does not. Rejected: unbounded hydrate for every featured wallet; `lifetime_is_first_trade=true` on `partial`; treating archive concentration as lifetime concentration.
7. Lifetime resolved-bet, win, expected-win, skill, realized-profit, and ROI fields mean resolved positions as of the fill, including still-held redeemable rows (G-077). Until that repair lands, current stored closed-only fields are not that set and are not published wallet profit.


| Variable | What it is | Source | Priority | Feasible | Table | Notes | Concern |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `wallet_hydrate_status` | `hit` / `partial` / `miss` / `pending` / `skipped_budget` / `failed` for the lifetime pull | Derived | Core | Yes | `trade_features` | **Required stratifier** for any `lifetime_`* primary analysis (see Two wallet-history stories). | `partial` on page/time cap; `skipped_budget` when degraded. |
| `lifetime_first_trade_ts` | Wallet’s first Polymarket trade time before this fill | API | Core | Yes | `trade_features` | From hydrated trades/activity (`ts < trade_ts`). | Null until hydrate completes. |
| `lifetime_last_trade_ts` | Most recent prior trade time before this fill | API, Derived | Useful | Yes | `trade_features` | Hydrate snapshot, then max with later archive fills `< trade_ts`. | — |
| `wallet_age_at_trade` | `trade_ts − lifetime_first_trade_ts` (else `wallet_created_at`) | Derived | Core | Yes | `trade_features` | Prefer lifetime first trade; fall back to funding/creation. | — |
| `lifetime_is_first_trade` | No earlier Polymarket trade before this fill | Derived | Useful | Partial | `trade_features` | `true` only on complete empty walk (`hit` with zero priors); else `null` (never `true` on `partial`). **Demoted from Core**—gate on `wallet_hydrate_status=hit`. | Heavy wallets often stay `null` under page/time cap. |
| `lifetime_trades`, `lifetime_markets` | Trade count and distinct markets before this fill | API | Core | Yes | `trade_features` | Counts/stats from hydrate; add archive fills after snapshot. | `lifetime_markets` from `/v2/user-stats` may differ slightly from distinct `condition_id` counts. |
| `lifetime_volume_usdc` | Notional traded before this fill | API | Useful | Partial | `trade_features` | Sum hydrated notionals (`ts < trade_ts`) + later archive fills. Stratify on `wallet_hydrate_status`; undercount on `partial`. | Not archive-only volume; demoted from Core as a standalone claim when status ≠ `hit`. |
| `share_of_lifetime_volume` | This trade / (`lifetime_volume_usdc` + this trade) | Derived | Useful | Partial | `trade_features` | Lifetime family only; **demoted from Core** until `wallet_hydrate_status=hit` (inflated on `partial`). | Do not substitute archive-only volume silently. |
| `lifetime_resolved_bets`, `lifetime_wins` | Resolved positions before this fill, including still-held redeemable rows; how many of those resolved rows won | API | Core | Yes | `trade_features` | From `/v2/positions` `CLOSED`, `REDEEMABLE`, and `REDEEMABLE_LOST` with event time `< trade_ts`. A resolved row wins when its settled profit is positive: `realized_pnl` on exited `CLOSED` rows, `total_pnl` on still-held resolved rows. | Current stored rows still use the closed-only producer until G-077 repair. Definition may differ from archive section-7 joins. |
| `lifetime_expected_wins` | Sum of entry prices across those resolved bets | API | Core | Partial | `trade_features` | When resolved-position rows expose entry/avg price. | Null/Partial if API row lacks entry price. Current stored rows still use the closed-only set (G-077). |
| `lifetime_skill_pvalue` | Chance of doing this well by luck (lifetime resolved set) | Derived | Useful | Partial | `trade_features` | Lifetime family; version the formula. **Demoted from Core**—primary only with `wallet_hydrate_status=hit`. | Not interchangeable with archive-only skill; unstable with few resolved bets. Current stored rows still use the closed-only set (G-077). |
| `lifetime_realized_pnl`, `lifetime_roi` | Settled profit and return on resolved positions before this fill | API | Useful | Yes | `trade_features` | Exited `CLOSED` `realized_pnl` plus still-held resolved `total_pnl`, with matching cost basis. | Not published wallet profit. Do not substitute undated `/v2/user-stats` realized profit. Current stored rows still use the closed-only producer (G-077). |
| `lifetime_dormancy_days` | Days since `lifetime_last_trade_ts` | Derived | Useful | Yes | `trade_features` | — | — |


Archive-path wallet features (need fill-level history under your maps/receipts; **not** replaced by lifetime summaries—second family under Two wallet-history stories):


| Variable | What it is | Source | Priority | Feasible | Table | Notes | Concern |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `event_concentration` | Share of *archive* prior volume in this event | Derived | Core | Yes | `trade_features` | Archive-path FP-once priors uncapped (no newest-N); needs `event_id` on admitted prior trades. | Blind to pre-archive history—do not “fix” with `lifetime_`*. |
| `category_concentration` | Share of *archive* prior volume in this derived `category` | Derived | Core | Yes | `trade_features` | Same uncapped FP-once archive priors; versioned tag-to-bucket map from section 3. | Pre-archive blind; tag-map version drift; not lifetime concentration. |
| `prior_category_win_rate` | Win rate in this derived `category` on archive-resolved trades | Derived | Useful | Yes | `trade_features` | Same tag map as `category_concentration`. | Sparse until in-archive resolutions accrue. |
| `prior_dormancy_after_win` | Quiet 30+ days after an earlier archive win, now back | Derived | Useful | Yes | `trade_features` | From trade+resolution archive. | — |
| `wallet_round_trip_share` | Newest-500 prior archive volume in near-zero-profit round trips within 10 minutes | Derived | Useful | Yes | `trade_features` | `useful.round_trip.v2`: explicit newest-500 window (not silent lifetime). | Heuristic thresholds; not proof of wash. |
| `wallet_self_cluster_share` | Prior archive volume vs own funding cluster | Derived | Useful | Yes | `trade_features` | `proxy_funding` clusters + counterparties. | Null/weak on funding miss or missing counterparties. |
| `bot_cadence_score` | Regularity of timing on newest 500 prior admitted fills | Derived | Useful | Yes | `trade_features` | `useful.bot_cadence.v2`: newest-500 inter-arrival CV (explicit window). | Not a lifetime cadence; whales only see recent fills by contract. |




## 5. Wallet in this market (real time)

These describe how the wallet built exposure in this market from archive fills (not full on-chain positions). Inventory = buys − sells. Insiders tend to enter early, add with conviction, and hold to resolution ([Nechepurenko](https://arxiv.org/html/2605.02287) Maduro example).


| Variable | What it is | Source | Priority | Feasible | Table | Notes | Concern |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `avg_entry_price` | Volume-weighted entry price from this wallet’s fills in the market so far | Derived | Core | Yes | `trade_features` | Archive buys and sells; inventory = buys − sells—not full on-chain position accounting. | — |
| `fills_in_market_so_far` | Number of fills in this market for this wallet, this one included | Derived | Core | Yes | `trade_features` | — | — |
| `secs_since_first_entry` | Time since this wallet's first trade in the market | Derived | Useful | Yes | `trade_features` | Uncapped `MIN(trade_ts)` on wallet×condition priors. | — |
| `split_order_pattern` | Several similar-size fills within minutes, up to this one | Derived | Useful | Yes | `trade_features` | — | Heuristic pattern, not proof of intent. |
| `wallet_entry_rank` | Order of this wallet's first entry among buyers of this side so far (1 = first) | Derived | Core | Yes | `trade_features` | Among wallets in your admitted feed for that side; order first entries by Collection rule 6. | Out-of-scope / unadmitted earlier buyers are invisible. |
| `share_of_side_volume` | Wallet's share of same-side volume in this outcome (token) over the prior 7d admitted tape, subject fill included | Derived | Useful | Yes | `trade_features` | Uncapped SQL sum on `token_id`+side; ∈ (0, 1]. | Admitted-tape coverage only; not full-chain. |
| `hedged` | Wallet already has fills on the opposite outcome or sibling markets | Derived | Useful | Yes | `trade_features` | Archive + event map. | Misses hedges only outside the archive. |
| `adding_into_rise` | This fill adds after price rose since first entry | Derived | Useful | Yes | `trade_features` | — | — |




## 6. Cross-wallet and network features (real time)

These place the trade among other wallets: clusters via shared owner or exact first funder from `proxy_funding`, and leader/follower structure from synchronized archive entries ([ACDC via Casino.org](https://www.casino.org/news/report-warns-prediction-markets-could-tip-foreign-adversaries/)).

Shared funding and control


| Variable | What it is | Source | Priority | Feasible | Table | Notes | Concern |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `wallets_same_first_funder` | Other proxies with the same first-deposit address | Dune, Chain | Core | Yes | `trade_features` | Exact first-funding edges only (`first_funding_exact=true`), excluding `router_or_deposit` funding; event time before `trade_ts`. | Empty on funding miss or inexact windowed funder; high-fanout funders are weak links. |
| `funder_fanout` | How many wallets that funder has funded (high = weak link) | Dune, Chain | Core | Yes | `trade_features` | Count first-funding events before `trade_ts`. | Joining only the latest cache count leaks. |
| `funding_cluster_id`, `funding_cluster_size` | Wallets linked by low-fanout funder or same owner | Derived | Core | Yes | `trade_features` | No CTF transfer edges this pass. | Clusters miss transfer-only links by design. |
| `cluster_wallets_in_this_market` | Cluster members in this market so far + combined notional | Derived | Core | Yes | `trade_features` | `proxy_funding` clusters + archive. | Understates when funding miss or out-of-scope siblings. |
| `cluster_same_side_share` | Share of cluster volume on the same outcome so far | Derived | Core | Yes | `trade_features` | Same inputs. | Same coverage limits. |
| `counterparty_in_same_cluster` | Counterparty in same cluster / same owner | Derived | Core | Yes | `trade_features` | Needs counterparties from tape and/or receipt. | Null until counterparties are known. |
| `funded_by_prior_winner` | Funder is a wallet with earlier improbable wins | Dune, Derived | Core | Yes | `trade_features` | Uses prior skill labels on the funder. | Null on funding miss; sparse early skill history. |
| `co_trading_score` | Co-occurrence in same markets within minutes before this trade | Derived | Useful | Yes | `trade_features` | From archive windows. | Correlation ≠ shared control. |
| `same_owner_signer` | Different proxies with the same owner address | Dune | Useful | Yes | `trade_features` | From `proxy_funding` `owner`. | Null on miss. |


Synchronized entry and leader/follower order


| Variable | What it is | Source | Priority | Feasible | Table | Notes | Concern |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `same_side_wallets_5m`, `_30m`, `_2h` | Distinct wallets that bought the same outcome in each window before this trade | Derived | Core | Yes | `trade_features` | Each wallet’s own leg `side` (not market canonical-leg signer). | — |
| `burst_notional_2h` | Combined notional of that same-side activity so far | Derived | Core | Yes | `trade_features` | Filter matching-side legs first, then one notional per fingerprint (no opposite-side pick). | — |
| `similar_size_count_5m`, `_24h`, `_72h` | Fills within ±10% of this notional in each window before this trade | Derived | Useful | Yes | `trade_features` | Same: side-filter then fingerprint; not the λ/imbalance canonical-leg signer. | — |
| `exact_size_count_5m`, `_24h`, `_72h` | Fills at the same notional (within size/price quantization) in each window before this trade | Derived | Useful | Yes | `trade_features` | Same as similar_size; equality on quantized notional. | Define equality on quantized notional so float noise does not split clones. |
| `burst_id` | Burst starts at 3+ distinct wallets on same outcome within 2 h; ends after 2 h quiet | Derived | Core | Yes | `trade_features` | From archive. | Threshold choice affects who counts as originator. |
| `is_burst_originator` | This wallet made the first trade of the current burst | Derived | Core | Yes | `trade_features` | First by Collection rule 6 total order, not `trade_ts` alone. | Invisible earlier out-of-scope prints can steal “true” origin. |
| `secs_after_burst_start` | Time since the burst's first trade (0 for originator) | Derived | Core | Yes | `trade_features` | Burst start = min under rule 6. | Same origin-boundary issue; same-second ties need the total order. |
| `cross_market_same_event` | Same wallet/cluster already same direction in sibling markets | Derived | Useful | Yes | `trade_features` | Needs event sibling map. | — |


Keep the counterparty side too: who took the other side of the suspected insider's fill (same-`transaction_hash` opposite-side or complementary-token tape row and/or receipt). An unrelated market maker on the other side is normal; a related wallet can mean wash trading. Do not treat every other same-tx wallet as a counterparty.

## 7. Market resolution and per-trade outcomes (labels only)

The resolution turns every stored trade into a labelled example: did the bet win, and how improbable was the win.

Per market, stored on `market_resolutions`:


| Variable | What it is | Source | Priority | Feasible | Table | Notes | Concern |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `resolved_outcome`, `payout_per_share` | Winning outcome; 1, 0, or 50/50 | Gamma, Chain | Core | Later | `market_resolutions` | After close: Gamma and/or `/v2/resolutions`. | — |
| `closed_at`, `resolved_at` | Trading stop and final settlement | Gamma | Core | Later | `market_resolutions` | Poll after close. | — |
| `resolved_early` | Resolved before end date because the event occurred | Derived | Core | Later | `market_resolutions` | Compare `resolved_at` to `end_date`. | — |
| `price_shock_at` | First time winning outcome rose 30+ points in an hour on broad flow | Derived | Core | Later | `market_resolutions` | Recompute from archive; exclude single-cluster moves when possible. | Threshold/heuristic; cluster filter incomplete without enrichment. |
| `price_before_shock` | Outcome price just before that shock | Derived | Useful | Later | `market_resolutions` | Same pipeline as `price_shock_at`. | Null when no shock is detected. |


Per trade, stored on `trade_labels`:


| Variable | What it is | Source | Priority | Feasible | Table | Notes | Concern |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `bet_won` | The outcome this trade bet on won | Derived | Core | Later | `trade_labels` | After resolution join. | Needs repaired outcome when API labels were thin. |
| `pnl_if_held_usdc` | PnL if held to resolution | Derived | Core | Later | `trade_labels` | Ignores exits. | Overstates if the wallet exited early. |
| `realized_pnl_usdc` | Actual profit using the wallet's exits | Derived | Core | Later | `trade_labels` | Needs exits + resolution. | Incomplete without later sells in the archive. |
| `roi` | Realized PnL / notional | Derived | Core | Later | `trade_labels` | From `realized_pnl_usdc`. | Same exit-coverage limit. |
| `surprise` | 1 − entry price if the bet won | Derived | Core | Later | `trade_labels` | After win known. | — |
| `secs_before_price_shock` | Time from trade to `price_shock_at` | Derived | Core | Later | `trade_labels` | After `price_shock_at` set. | Null when no shock. |
| `secs_before_resolution` | Time from trade to resolution | Gamma | Core | Later | `trade_labels` | After `resolved_at`. | — |




## 8. After-trade behaviour (labels only)

None of these belong in the trade-time feature row for the trade they describe, because they happen after it (see Collection rules, rule 3). Collect them anyway:

- They separate insiders from lucky bettors. Holding to resolution versus exiting early, then going dormant, is observable from your trade archive without a withdrawal indexer.
- They become features for the wallet's next trades. Once a trade resolves, its after-trade behaviour is in the past for every later trade (see `funded_by_prior_winner`, `prior_dormancy_after_win`, and other section 4 / 6 wallet features).
- They measure the cost of the signal. Follower volume shows how much copy-trading an insider bet triggers, and how fast the information spreads.

Deposit/withdrawal graph fields are out of scope until a dedicated USDC capital indexer exists. The Feeds later trades as column says which trade-time feature each one feeds. Concern covers issues. Notes covers timing and how-to. Physical home: `trade_labels`.


| Variable | What it is | Source | Priority | Feeds later trades as | Feasible | Table | Notes | Concern |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `price_impact` | Last trade price just after − just before, in the bet's direction | Derived | Core | Evaluation only | Later | `trade_labels` | Fill at +lags from archive. | Thin markets → noisy impact. |
| `price_after_5m`, `_1h`, `_24h` | Last trade price of the outcome at each lag after the trade | Derived | Core | Evaluation only | Later | `trade_labels` | Fixed window from `trade_ts`; due-queue + catch-up (Label schedule fidelity). | Selection-biased if only on-time cron succeeds. |
| `follower_volume_1h_after` | Same-side volume from other wallets in the hour after | Derived | Core | Wallet's past "was followed" rate | Later | `trade_labels` | Tape over `[trade_ts, trade_ts+1h]`; gate on schedule status + window `data_complete`. | Quiet-period bias if jobs skip busy outages. |
| `exits_before_resolution` | Sold before resolution; when and at what price | Derived | Core | `prior_realized_pnl`, holding style | Later | `trade_labels` | Later sells by same wallet/token in the archive (maker and taker legs). | Misses exits only outside the admitted feed or hydrate window—not maker activity inside it. |
| `held_to_resolution` | Still holding at resolution | Derived | Core | Holding style | Later | `trade_labels` | Infer from archive fills vs `resolved_at` (maker and taker legs; not full position accounting). | Can misclassify if exits are outside the admitted feed or hydrate window. |
| `redeemed_at` | When winnings were redeemed | Chain | Useful | Holding / redemption style | Later | `trade_labels` | After resolution. | Dune-lagged if used instead of own log index. |
| `dormant_after_days` | Days until next trade; none = went dormant | Derived | Core | `prior_dormancy_after_win` | Later | `trade_labels` | Timeout or next trade in archive. | — |
| `next_markets_category` | If it traded again, which derived `category` | Derived | Useful | `category_concentration` | Later | `trade_labels` | Same tag-to-bucket map as section 3. | — |




## 9. Provenance

Provenance fields keep collected rows comparable when definitions change. Optional assessment fields are deferred until a scoring pass exists.


| Variable | What it is | Source | Priority | Feasible | Table | Notes | Concern |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `feature_version` | Version of the feature definitions that produced the row | Derived | Core | Yes | `trade_features` | — | — |
| `enrichment_budget_version` | Config version of enrichment caps / degrade order | Derived | Core | Yes | `trade_features` | Pairs with per-arm statuses in section 1 / section 4. | — |
| `data_complete` | Proven complete-through for the window behind tape-dependent features | Derived | Core | Partial | `trades`, `trade_features` | From durable `ingest_gap_events`: both `ingest_loss` and `write_failure` fail completeness for overlapping windows (see Durable gap schema). Stratify by `class`/`reason` in sensitivity. Not “every real-world fill is stored.” Primary study uses this flag on the continuous-collection warehouse. Development soak snapshots on `featuring_audit_scratch` are quality checks, not that primary tape. | Flag and stratify; do not hard-null features for unknown bias. |
| `label_due_at`, `label_computed_at`, `label_schedule_lag_s`, `label_schedule_status` | When a delayed label was due vs written; lag and status | Derived | Core | Later | `trade_labels` | Per lag arm (+5m/+1h/+24h/resolution). See Label schedule fidelity. | Quiet-period bias if only on-time rows enter primary studies. |
| `scoring_version`, `scoring_config` | Scorer config recorded with an assessment | Derived | Optional | Later | `risk_assessments` | Deferred — not part of collection-only delivery. | — |
| `score`, `signals_fired`, `reasons` | Model output at trade time (pre-registered) | Derived | Optional | Later | `risk_assessments` | Deferred — not part of collection-only delivery. | — |

## Feasibility verification notes

The 2026-10-29 feasibility checks live in [`docs/data-enrichment-decisions.md`](docs/data-enrichment-decisions.md).

## Deferred fields

Fields removed from the collect-now schema live in [`docs/data-enrichment-decisions.md`](docs/data-enrichment-decisions.md).

## What this lets you test

The research questions this archive supports live in [`docs/data-enrichment-decisions.md`](docs/data-enrichment-decisions.md).

## Open questions and once-collecting checks

Locked design decisions, still-open design questions, and once-collecting checks live in [`docs/data-enrichment-decisions.md`](docs/data-enrichment-decisions.md).
