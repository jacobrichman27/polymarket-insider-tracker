# Enrichment decisions and open collection checks

These sections moved out of [`Data.md`](../Data.md) so field-table reads stay small. Collection rules and numbered field tables remain in `Data.md`. Storage, knowability, featuring, and retention live in [`data-storage-architecture.md`](data-storage-architecture.md).

## Enrichment decisions



### Enrichment budget and degradation

A featured trade can fan out into Gamma market joins, receipt decode, Transfer-log funding, and a lifetime hydrate with no bound. Bound it.

Budget is required. Numeric caps are provisional. Per featured observation there must be versioned wall-clock, Polygon RPC, and hydrate page/time caps in config. Enrichment is not unbounded. Exact numbers are starting points to load-test and revise, not frozen SLOs:


| Cap                               | Provisional starting point                            | Notes                                                                                                         |
| --------------------------------- | ----------------------------------------------------- | ------------------------------------------------------------------------------------------------------------- |
| Wall clock after feature decision | ~60s attempt budget (queue may retry under `pending`) | Aim to finish inside the leakage “few minutes” window; tune abandon/skip deadline vs `trade_ts` from ops data |
| External RPC calls (Polygon)      | ~8 per featured trade (receipt + Transfer-log pages)  | Hydrate uses Data API under its own cap (see section 4); raise/lower after measuring p95 queue depth          |
| Data API pages (hydrate)          | ~10 pages or ~15s, whichever first                    | Then `wallet_hydrate_status=partial`; calibrate on heavy wallets                                              |


Record `enrichment_budget_version` whenever caps change. Cheap local work (admit, current or trade-time `markets` join, tape-derived features, Dune sync hit) is not charged against the RPC cap.

Run order (highest value first). Skip a step only on cache hit or when not needed. Reuse means do not redo the external call when a prior version already satisfies the arm; still record that arm's status, and never omit an arm with a silent null.

1. Gamma / markets: metadata, outcome repair, UMA/knowability at trade time (`gamma_enrichment_status`)
2. Receipt decode: `onchain_direction`, counterparties, log locators (`receipt_status`)
3. Transfer-log funding: only on funding-cache miss or featured top-up refresh (`funding_lookup_status` / `funding_source`)
4. Lifetime hydrate: only on wallet hydrate miss (`wallet_hydrate_status`)

Degrade order (when over budget). Drop from the bottom up. Never silently leave a component as null:

1. Skip or defer hydrate (`skipped_budget` or `pending`)
2. Skip Transfer logs if a prior funding history row exists; else `skipped_budget`
3. Skip receipt only as last resort (`receipt_status=skipped_budget`)
4. Do not skip Gamma/markets for featured rows; if Gamma fails, set `gamma_enrichment_status=failed` and continue

Per-component status is required. Every featured row records status for each enrichment arm. Null field values are allowed only when status explains them (`not_attempted`, `skipped_budget`, `pending`, `failed`, `miss`, and so on). Do not use “field is null” alone to mean failure.

Fill receipts are in scope. Decode `OrderFilled` (and related) logs via Polygon RPC. Keep them even when size, funding, bursts, and category already work from the API feed.


| Receipt field                           | Insider-detection value                                                           |
| --------------------------------------- | --------------------------------------------------------------------------------- |
| `onchain_direction`                     | Useful; required input to the signed-flow / aggressor gate (vs API `side`) before overweighting λ / imbalance |
| `counterparty_wallets`                  | Useful. Wash / same-cluster self-trade; tape and/or receipt                         |
| `fee_usdc`, `log_index`, `block_number` | Lower for fees; locators matter for rule 6 / order as-of; maker/taker on `OrderFilled` feeds aggressor validation |


Keep API `side` and `onchain_direction` as separate fields. Market-tape signed aggregates always use API `side` on the convention canonical leg (see Signed-flow / aggressor gate). Per-row exposure may use `onchain_direction` when `receipt_status=ok` and the mapping is clear—Dubach’s ~59% figure is a prior, not settled (see primer). Counterparties are wallets on the other side of the fill. When receipt is `ok` / `partial`, keep the decoded opposite wallets. Tape assist may add same-tx opposite-side or complementary-token legs, including unfeatured small legs; it must not replace that list with every other same-tx wallet. Never store a V2 exchange as a counterparty.

### Proxy, owner, and funding

Store funding in one versioned table: `proxy_funding` (see Versioned dimensions in [`docs/data-storage-architecture.md`](docs/data-storage-architecture.md)). Never call Dune per fill. Monitor `funding_transfers` is a separate opportunistic store and is not research funding evidence (G-078). Two writers insert new versions when facts change:

1. Dune sync (scheduled): `polymarket_polygon.users_address_lookup_v2` supplies owner, wallet type, creation, and curated first funding. The v1 table is deprecated. About 1h curated lag; brand-new proxies often miss until the next sync.
2. Live Transfer logs (on first sight, Dune miss, or featured top-up refresh): bounded `eth_getLogs` for USDC.e / native USDC / pUSD `Transfer` to the proxy (`transfer_logs_v3+`). Split inbounds into **external** vs **Polymarket protocol/settlement** contracts. Persist external window-earliest as `first_funder` (hit only when external ≥1) plus protocol sidecar (`funding_capital_kind`, protocol counts/funders) so payout-only wallets are not confused with empty lookbacks. `first_funding_exact=true` only when genesis-backed (Dune curated first fund, or logs that reach creation / a proven empty prefix); else `false`. From `transfer_logs_v4`, inflows under $1 are ignored, and rewards, rebates, Perps withdrawals, trade settlements, position payouts, and batch payouts count as protocol inflows. A pUSD onramp deposit names the address that supplied the USDC.

**Dune sync.** Scheduled bulk (or watermark-incremental) pull of `users_address_lookup_v2` into local `proxy_funding`—not per-proxy or hot-path Dune calls (~70 rpm). Overlay identity onto existing Transfer facts and keep Transfer last-deposit clocks. Protocol contracts are not `first_funder`. A later inexact Transfer rescan must not demote a Dune-curated exact first fund. On local miss use Transfer logs and wait for the next sync. Record watermark, row counts, and credit use.

Prefer the current `proxy_funding` row online. `live_as_of` rematerialize keeps Dune owner fields off the freeze snapshot. `fully_enriched` rematerialize attaches Dune owner, wallet type, and creation from the latest funding row, even when `known_at` is after `trade_ts`, even when the funding payload does not bind, and even when that row's deposits fall after the fill. Funding payload, funder, and exactness still come only from a covering row. Funding edges and fanout stay event time before `trade_ts`. Dune owns `owner_address` and `wallet_type`. `wallet_created_at` may come from Dune or the on-chain creation writer. Proxy-factory self-indexer stays out of scope unless both paths miss too often on large fresh wallets.

### Wallet lifetime hydrate (featured only)

On first featured sight of a `proxy_wallet` (no current `wallets` row), queue one budgeted Data API hydrate: `/v2/user-stats`, capped `/v2/trades?user=` or `/v2/activity?user=&type=TRADE` with `taker_only=false` and `end` at `trade_ts`, plus resolved positions as of `trade_ts`. Resolved positions are exited `CLOSED` rows and still-held `REDEEMABLE` / `REDEEMABLE_LOST` rows whose event time is before the fill. Persist those pre-`trade_ts` rows; cache a `wallets` version; rematerialize lifetime features by event time before `trade_ts`. Cap pages/time → `partial`; budget skip → `skipped_budget` / `pending`. `lifetime_is_first_trade` is `true` only on a complete empty walk; else `null`. Later trades combine hydrate with later archive fills. Persist `wallet_hydrate_status` for every featured lifetime attempt. This path is **not** interchangeable with archive-path wallet features—see section 4 **Two wallet-history stories**. `/v2/user-stats` is stored on the hydrate payload and is not the fill-time lifetime profit. Owner decision 2026-12-28: lifetime resolved bets, wins, skill, realized profit, and ROI use that resolved set, not exited `CLOSED` rows alone (G-077). Current stored rows still follow the closed-only producer until that repair lands.

### Out of scope and repair

CTF transfer indexer is out of scope. Clusters and wash use shared owner or exact first funder (`first_funding_exact=true`) plus fill counterparties.

Outcome label repair: when `outcome_index` is `999` or `outcome` is empty, keep raw API values and repair via `token_id` to Gamma. Persist repaired fields and `outcome_repair_status` (`ok` / `unrepaired` / `not_needed`). Never invent an outcome. Status is separate from receipt, funding, and hydrate arms.

Knowability regimes, caches, onset, and admit/write rules are under Knowability in [`docs/data-storage-architecture.md`](docs/data-storage-architecture.md).

## Open questions and once-collecting checks

Decide before or early in the first Spec Kit implementation slice; measure on live archive where noted.

**Design (locked)**

- **`unknown` admit vs feature:** always **admit** `unknown` into `trades`; **do not feature by default**. Featuring §3 matches this lock (featured regime is `private_edge_possible`). Widening featuring to include `unknown` requires a versioned policy/config bump.
- **Wash-adjusted stats vs featuring gate:** demote `volume_24h_ex_wash`, `market_wash_share_24h`, and wash-excluding size-vs-volume (`size_vs_volume_24h_ex_wash`) from Core to **Useful/Partial** diagnostics. Core size-vs-volume uses **full admitted** tape volume only. Keep the $2k + regime featuring gate as a cost control; do not claim Core wash-cleaned denominators while enrichment is featured-only.
- **Signed-flow / aggressor gate:** API has no maker–taker role; “prefer taker else rule 6” is convention not truth. Elevate the former once-collecting `side` vs `onchain_direction` check to a **KPI gate** (plus convention-leg vs receipt aggressor when available) before overweighting λ / signed imbalance / initiator features. Demote `buy_imbalance_1h` from Core to Useful/Partial until the gate passes; λ was already Useful. See Canonical tables.
- **Two wallet-history stories:** lifetime hydrate (`lifetime_*`, featured + page-capped) vs archive-path concentration/skill are incompatible ledgers. Analyses must pick one family (or join with strata) and **stratify `lifetime_*` on `wallet_hydrate_status`**. Demote `lifetime_is_first_trade`, `share_of_lifetime_volume`, `lifetime_skill_pvalue`, and standalone `lifetime_volume_usdc` claims from Core to Useful/Partial until status is `hit`. Forbid silent hydrate↔archive hybrids. See section 4.
- **Label schedule fidelity:** Phase C after-trade / follower lags use a durable due-queue + catch-up; persist `label_schedule_*`; treat job lag/skip as a KPI beside tape gaps. Primary studies must not use on-time-only cron cohorts as if unbiased. See Label schedule fidelity.

**Design (locked) — write-failure / ready (2026-11-18)**

- **Policy (a):** retain identity only after durable archive insert; no outbox as A0 default.
- **Checkpoint:** stall complete-through past not-yet-durable archive observations; escalate tape health `degraded`→`down` (do not advance-anyway to escape outages).
- **Tape SLOs (provisional):** `degraded` after 30s owed backlog or a failure in 60s; `down` (fail ready) after 5 minutes owed or 5 minutes of failed attempts; quiet markets stay `up`. See Dual-use health.

**Design (still open)**

- Add `outcome_decider_class` on `markets` (ACDC who-decides axis), separate from knowability regime / `category`?
- Separate approved widening of featuring (or a cheap wash/cluster path for sub-$2k flow) if wash-cleaned Core denominators are required later—do not silently re-promote wash-adjusted stats to Core without coverage.
- Slice **001 observation-boundary / status-and-config amendment** (2026-11-18): encodes locked (a) + stall + fan-out in contracts; runtime implement remains with slice 005.
- Slice **003 health-endpoints / pipeline-lifecycle amendment** (2026-11-18): encodes `trade_archive` + provisional ready SLOs; runtime implement remains with slice 005 health wiring.
- Slice **005-research-trade-archive** planned (2026-11-18): Phase A0 `spec.md` clarified + `plan.md` / data-model / contracts / quickstart; tasks → implement still ahead. Opt-in `ARCHIVE_ENABLED` default off; ledger-only completeness; no fingerprint columns in A0.

**Design (deferred — not Phase A0 / 005 clarify)**

- Prefer fingerprint `(tx, token, log_index)` when receipt-enriched; keep weak `(tx, token, price, size)` only when `log_index` is missing? **Park for Phase B** (featured enrichment / sections 2–6 aggregates), or a named gap owned by that slice. A0’s insert key remains `(trade_ts, observation_id)` only. A0 **may** store an optional provisional weak `fill_fingerprint` column derived from `(transaction_hash, token_id, price, size)` for later rematerialization; that is a convenience, not a clarify blocker, and must not redefine observation identity. Do not widen the A0/005 clarify set with `log_index` fingerprint rules.

**Measure once collecting**

- Signed-flow / aggressor KPI evidence (~1k enriched receipts): `side` vs `onchain_direction` classes and convention-leg vs receipt aggressor when available — owned by the Canonical tables gate, not a free-standing optional check.
- `data_complete=false` rate in busy windows; how much volume/λ/burst move in sensitivity slices.
- `first_funding_exact=false` rate and cluster false-link risk from windowed Transfer logs.
- Wallet-history dualism: `wallet_hydrate_status` mix (`hit`/`partial`/…) and `lifetime_is_first_trade` null vs true rates on heavy wallets; confirm primary studies stratify and do not mix archive concentration with `lifetime_*`.
- Dune bulk-sync lag vs Transfer-log hit rate on featured fresh wallets.
- Weak-fingerprint collision rate (same tx/token/price/size, distinct fills) when `log_index` is later available.
- Knowability `unknown` incidence under the locked admit-but-do-not-feature default; enrichment-cost impact only if a later policy opts `unknown` into featuring.
- No-private-edge classifier-control sample: false `no_private_edge` rate under human review.

Sources: [ACDC political markets](https://acdatacollective.org/work/insider-risks-in-polymarket-political-markets/) · [ACDC classifying risk](https://acdatacollective.org/wp-content/uploads/2026/08/ACDC-Classifying-Insider-Trading-Risk.pdf) · [Nechepurenko (summarizing Gomez-Cram et al. and Mitts & Ofir)](https://arxiv.org/html/2605.02287) · [Information leakage at population scale](https://arxiv.org/pdf/2605.00459) · [Dubach microstructure](https://arxiv.org/html/2604.24366v2) · [Polymarket List trades API](https://docs.polymarket.com/api-reference/feeds/list-trades.md) · [Dune users_address_lookup_v2](https://docs.dune.com/data-catalog/curated/prediction-markets/polymarket/users_address_lookup) · [Euronews, ceasefire wallets](https://www.euronews.com/business/2026/04/09/newly-made-polymarket-accounts-won-massively-on-us-iran-ceasefire-bets) · [Cointelegraph, Bubblemaps cluster](https://cointelegraph.com/news/bubblemaps-polymarket-cluster-win-military-bets)

## Feasibility verification notes (2026-10-29; enrichment decisions 2026-10-31)

Checked against live `GET /v2/trades` + OpenAPI `Trade`, Gamma `GET /markets` / `GET /events`, a Polygon receipt for a CTF Exchange V2 `OrderFilled`, and Dune curated `polymarket_polygon` docs (~1h refresh; Plus ~70 execute rpm).

1. API Trade rows omit `log_index` / `block_number` (need receipt).
2. `outcome_index: 999` and empty `event_slug` are common; repair is best-effort.
3. V2 `OrderFilled` exposes maker, taker, side, amounts, fee; counterparties from logs in the same tx. A maker-order event names the resting wallet as `maker` and the aggressor as `taker`. The following taker-order event names the aggressor as `maker` and the exchange as `taker`. Decode role from that event kind. Do not store the exchange as a counterparty, and do not treat the taker-order echo as a second fill.
4. Gamma provides question/description/`resolutionSource`/dates/`negRisk`/events/siblings; top-level `category` is usually null. Use `tags` (`include_tag=true`).
5. Funding path (Dune cache + live Transfer logs), wallet lifetime hydrate, enrichment budget/degrade order + per-arm statuses (`receipt_status`, etc.), versioned `known_at` dimension tables, and “no CTF transfer indexer” are under Enrichment decisions in [`docs/data-enrichment-decisions.md`](docs/data-enrichment-decisions.md); knowability and hot–warm under [Data storage architecture](docs/data-storage-architecture.md).
6. Market denominators use the full admitted tape (fingerprint once); completeness via `data_complete`. No global tape backfill; wallet lifetime via featured hydrate (`taker_only=false`, section 4).



## Deferred (not in this list)

Removed from the collect-now schema: profile display fields; `builder_code`; per-trade raw `position_transfer_events` / `market_action_events` blobs; deposit/withdrawal graph fields that depended on a non-curated Dune capital-actions path; archive-biased “fresh wallet” share features (`new_wallet_share_1h`, `fresh_same_side_wallets_2h`, `secs_after_first_fresh_big_bet`); full on-chain `position_*` accounting; `transfer_linked_wallets` and any cluster edge that requires a CTF transfer indexer; and a Polygon proxy-factory self-indexer (revisit only if Dune sync + live Transfer-log funding still miss too often on large fresh wallets).

## What this lets you test

Forward analysis on the collected archive only (not pre-archive backtests). Labels are win/timing/holding **proxies**, not observed “insider.” Pre-register endpoints, matched or stratified controls (price, category, size, regime), and FP filters (e.g. `proposal_pending`) before treating feature hits as signal.

- Which single factors separate winning bets from losing ones, within each category and title pattern.
- Whether combinations matter more than single flags. For example: fresh wallet × large size × deadline contract × funded just in time × same-side burst.
- Precision of any rule vs matched controls—not raw win rate alone.
- Leader/follower structure. How much same-side volume follows burst originators, and how quickly.
- Feature-definition drift on collected rows under a new `feature_version`.
- Tape completeness: primary on `data_complete=true`; sensitivity on false/null (rule 7).

Start with the Core rows once labels accrue **and** windowed features pass the `archive_start_at` burn-in policy (calendar horizon + completeness threshold). Live scoring and order execution are out of scope for the collection phases. Phase A0 (durable `trades` tape) is the blocking prerequisite for collection quality and for any later decision/trading consumer that needs rebuildable market context; A1 adds non-blocking versioned markets/knowability on top.
