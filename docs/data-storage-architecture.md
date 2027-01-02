# Data storage architecture

This is the normative storage-architecture write-up moved out of [`Data.md`](../Data.md) so field-table reads stay small. Collection rules and field definitions remain in `Data.md`. Foundation-gap requirements live in [`data-foundation-gap.md`](data-foundation-gap.md).

## Data storage architecture

This archive supports long-running forward research: continuous ingestion from archive start, reproducible features on collected rows, and retention measured in months to years.

Four design concerns:

1. Knowability: classify each market's information structure (series/template caches) and write fills for all regimes
2. Canonical tables: which facts are stored once, and how versioned dimensions work
3. Featuring: which stored rows get expensive enrichment
4. Retention: how detail ages (hot / warm / durable)

Storage rules:

- One fill row per observation in `trades`. Do not keep a parallel "large trades only" tape.
- Resolve knowability before insert. Admit every classified regime into `trades`, including `no_private_edge` (see Knowability). Featuring—not admit—decides expensive enrichment (see Featuring).
- **Trade-time reads follow fact kind.** Snapshot-only fields (Gamma/UMA on `markets`; Dune owner on `proxy_funding` for `live_as_of`): last version with `known_at` at or before `trade_ts`. Event-sourced fields (Transfer funding edges, lifetime hydrate inputs, fanout rebuilt from first-funding events): rebuild with event time before `trade_ts`—do not require the enrichment snapshot's `known_at` ≤ `trade_ts`. `fully_enriched` identity uses the latest funding row, not `known_at` and not deposit coverage. See Versioned dimensions and Collection rules, rule 2.
- When used, `trade_features` stores derived columns only and joins `trades` for price, size, and wallet.
- When a trade leaves the hot tier, compact `trades`. Do not delete fills. Durable-tier artifacts must stay addressable. See Retention.



### 1. Knowability

One market-level decision: classify how privileged knowledge can relate to the outcome, then write admitted fills. Series and template caches support that classification. All regimes enter `trades`; Featuring gates enrichment. This does not run per fill.

#### Information structure

Classify whether privileged private or insider knowledge can relate to the market's outcome before public resolution. Assign a regime on first sight, when Gamma text or series changes, and when a current ordinary `unknown` market is seen again and a later lookup now has a source the first pass lacked. That later source is a classified series cache, a classified question cache, a human override, a newly available Gamma series, or a model call when the first pass never received a model answer. A later series-cache write from another market in the same series is such a source. A first pass that stored model `unknown` with confidence may stay `unknown` unless a cache, override, or Gamma change now names a regime. If the later lookup still returns `unknown`, leave it. Do not reclassify combo markets this way. Do not invent a series from the event slug. Do not call a decision model per fill. Version the prompt and schema; store confidence. Persist regime as a new `markets` version when it changes. Keep series/question/template caches versioned the same way. Derive trade-time flags for admitted fills from the version with `known_at` at or before `trade_ts`, not from a later overwrite. Reusing a current-policy `markets` row without that later lookup leaves an early `unknown` write permanent (G-079). Ordinary tape ids that are 64 characters and not combo ids keep that stored tape id. Warm them from public token metadata, store the canonical full condition id, and look that stored full condition up before classification so series cache can apply. Use the stored canonical id even when it is not a zero-padded prefix of the tape id. Do not rewrite the tape id to the full condition. Do not copy a series `private_edge_possible` regime onto a title-rule `no_private_edge` total, exact-score, or in-event title. Featuring and research join the stored tape id (G-081).

Lookup order (first hit wins; record `knowability_label_source`):

1. Human override for a series or template id.
2. Gamma `seriesSlug` cache when present (one regime per series and policy version).
3. Exact normalized question-text cache when series is missing.
4. Normalized question template (slot out teams, tickers, dates, strikes, and so on) when matching is enabled. Examples: `SPORTS_MATCHUP_WINNER`, `CRYPTO_UP_OR_DOWN_WINDOW`, `EARNINGS_BEAT_EPS`.
5. Cheap decision model only on miss; write through to series and question caches (not free-form templates).


| Regime                   | Meaning                                                                                            |
| ------------------------ | -------------------------------------------------------------------------------------------------- |
| `no_private_edge`        | No meaningful privileged non-public informational edge before settlement is public                 |
| `private_edge_possible`  | Some party can hold a privileged non-public informational advantage before settlement is public    |
| `unknown`                | Listing does not clearly establish whether a privileged edge exists                                |


**Policy lock (amended 2026-11-27):** there is no “windowed” regime and no live `knowable_from` onset. Timing of when privileged knowledge might appear does not create another class. Privileged edge is a **single** regime (`private_edge_possible` under `knowability.v5`); do not split settlement-fact vs intermediate-factor knowledge at classification time. Historical `private_settlement_possible` / `private_factor_possible` / `never_early` / `always_latent` / `windowed` rows under earlier policy stamps remain as stored history. The `markets.knowable_from` column may remain nullable for legacy rows but is unused under `v5`.

Audit cache hits periodically and rematerialize after a policy/model-version bump. Do not mix versions in one analysis slice. Keep a small seeded random sample of featuring-rejected `no_private_edge` fills as a classifier control (not full enrichment of that population). Production sample rate is **0.0001** under `featuring_config_version=b.v3`.

#### Admit / write policy

After the regime is set, write fills for that market into the archive. A versioned `knowability_policy` records how classification and write rules were applied. It runs before insert:

1. Resolve market metadata (Gamma).
2. Resolve the knowability regime (cache or model) as above.
3. Admit `no_private_edge`, `private_edge_possible`, and `unknown` into `trades`. Do not drop `no_private_edge` fills (they keep wallet and market tape complete; Featuring keeps them off expensive enrichment). Always admit `unknown` so an LLM or cache miss is not irreversible under the no-backfill rule; by default Featuring also keeps `unknown` off expensive enrichment (see Featuring). Record `knowability_label_source` and confidence.
4. Record the policy version and knowability provenance on admitted rows.

This pass has no reject-aggregates path and no force-exclude. Policy changes apply forward under a new policy version.

Supporting config (not one row per fill): versioned `knowability_policy` and knowability series/template caches. Version them and append on change when regimes or admit rules change.

### 2. Canonical tables

Which facts are stored, and how versioned dimension tables work.


| Entity               | Key                                  | Role                                                                |
| -------------------- | ------------------------------------ | ------------------------------------------------------------------- |
| `trades`             | `(trade_ts, observation_id)`         | Fill facts (who, token, price, size, time, transaction)             |
| `markets`            | `condition_id` + `known_at`          | Versioned Gamma/knowability attributes (append-on-change)           |
| `wallets`            | `proxy_wallet` + `known_at`          | Versioned wallet attributes / lifetime hydrate snapshots            |
| `proxy_funding`      | `proxy_wallet` + `known_at`          | Versioned funding edges, owner fields, recent inbounds              |
| `funder_fanout`      | `funder` + `known_at`                | Versioned count of proxies funded (fanout only grows)               |
| `trade_features`     | `observation_id` + `feature_version` | Optional stored section 2–6 columns (featured convenience snapshot) |
| `trade_labels`       | `observation_id`                     | Delayed section 7–8 outcomes / after-trade fields                   |
| `market_resolutions` | `condition_id`                       | How the market settled                                              |


`trades`. One row per admitted API observation under `taker_only=false` (maker and taker). Holds trade facts and foreign keys to market and wallet. `observation_id` is slice 001's observation `identity` (see `[specs/001-supported-trade-ingestion/data-model.md](../specs/001-supported-trade-ingestion/data-model.md)`); both legs of a match are distinct rows under that tuple. The Trade schema has no liquidity-role field. Partition by `trade_ts`; unique key is `(trade_ts, observation_id)` (partition key required). Logical identity remains `observation_id`.

**Market vs wallet use of the same tape.** Observation grain ≠ match grain. Store maker and taker as separate `trades` rows (wallet features / hydrate need every leg). Market-level aggregates must count each **match** once via fill fingerprint—provisional weak `(transaction_hash, token_id, price, size)`, or strong with `log_index` when enriched. Incomplete pairs still contribute one fingerprint from the leg you have. Wallet features and hydrate use every row for that `proxy_wallet`.

**Fingerprint quality gate (locked — Phase B owns the rule; A0 does not pretend):** correct A0 `observation_id` does **not** make market aggregates trustworthy. Until Phase B locks and versions strong vs weak fingerprint (`fingerprint_version`), provisional weak keys can silently merge distinct fills that share tx/token/price/size (or fail to merge true pairs when canonicalization differs)—distorting volume, λ, burst, and size-vs-volume. Consequences:

1. A0 may optionally persist a provisional weak `fill_fingerprint` column for later rematerialization; it must **not** replace `observation_id` and must **not** be treated as Core aggregate truth.
2. Fingerprint-dependent Core/Useful market features (sections 2–6 denominators, λ, burst, fingerprint-once counts) are **not analysis-ready** for primary studies until `fingerprint_version` is locked and features are rematerialized under that version (AND burn-in / `data_complete` as elsewhere). Sensitivity strata may use provisional weak with that stratum labeled.
3. After receipts supply `log_index`, rematerialize under the strong rule for rows that have it; keep a documented fallback for unenriched rows. Do not silently mix strong and weak in one primary analysis slice without versioning.
4. Not shipping continuous research collection before Phase B does **not** remove this risk from the contract—it only means you may never run primary studies on weak-fingerprint windows. The gate still belongs in Spec Kit / exports so early or partial deploys cannot overclaim.

**Signed flow after fingerprint dedupe.** Maker and taker legs share a fingerprint but opposite `side`. The public trades API has **no** aggressor / maker–taker role. For signed market aggregates (λ, imbalance, Yes-equivalent signed notional): when a receipt (or other approved source) identifies the taker, prefer that leg; else pick one leg by Collection rule 6—never arrival order. That pick is a **stable convention**, not aggressor truth. Unsigned volume, `price_before`, and same-side burst/size counts do not use that signer (side-filter first where needed, then dedupe).

**Signed-flow / aggressor gate (locked — elevate from once-collecting checks):** λ, signed imbalance, and “who initiated” research stay **soft** until you measure convention error against receipts and treat disagreement as a first-class error class. Do not overweight those features in primary models on convention alone.

1. Keep API `side` and receipt `onchain_direction` as separate fields; market-tape signed aggregates use API `side` on the canonical leg under the convention above.
2. On a versioned sample of enriched fills (provisional **~1k** with `receipt_status` in {`ok`, `partial`}), classify disagreements: API `side` vs `onchain_direction` (complement / mint–merge / true mismatch); and convention canonical-leg vs receipt maker/taker aggressor when `OrderFilled` exposes both. Persist rates as a KPI (e.g. `signed_flow_agreement_rate` / disagreement-class histogram), not a one-off notebook.
3. **Gate before overweighting:** primary studies and any future live scoring may treat λ / signed imbalance / initiator features as first-class inputs only after that KPI is published for the deployed `feature_version` / enrichment cohort and the disagreement classes are labeled in the analysis contract. Until then: Useful/sensitivity only, or explicit “convention-signed” stratum—same honesty bar as wash-adjusted demotion and fingerprint readiness.
4. Featured-only receipts mean the validation sample is biased toward large fills; report that coverage limit beside the KPI. Expanding receipt coverage is a separate featuring decision, not a silent claim that convention equals truth on the full tape.

On-chain receipt fields (direction, counterparties, fee, log index, block number) live as columns on `trades` or on a 1:1 extension with the same grain.

#### Versioned dimensions (`known_at`)

Enrichment often writes a `wallets` / `proxy_funding` snapshot *after* the trade that triggered it, while filtering content to before `trade_ts`. A blind "last row with `known_at` ≤ `trade_ts`" miss that snapshot and diverge from live. Split by fact kind:

**Snapshot-only** (join last version with `known_at` ≤ `trade_ts` for trade-time / `live_as_of`): Gamma / knowability / UMA / siblings on `markets`; Dune `owner_address` / `wallet_type` / `wallet_created_at` on `proxy_funding`. `fully_enriched` rematerialize attaches those identity fields from the latest `proxy_funding` row. Identity bind does not require the funding-payload status bind, and it does not require that row's deposits to stop at the fill. Funding payload still uses the covering row.

**Event-sourced** (rebuild with event time before `trade_ts`; snapshot `known_at` is cache metadata only): Transfer-log first funding and inbounds; lifetime hydrate inputs (API trades/activity/resolved positions); `funder_fanout` from observed first-funding edges. Persist those edges/rows with event timestamps so rematerialization does not depend on the post-trade snapshot's `known_at`.

On snapshot change: insert a new row with `known_at`. Do not overwrite a prior version in place. Unique on `(natural key, known_at)`. Live joins may use the latest snapshot per key. Recomputing snapshot fields from only the latest version uses future knowledge (e.g. UMA status, Dune owner).


| Table           | Holds                                                                 | Trade-time read |
| --------------- | --------------------------------------------------------------------- | --------------- |
| `markets`       | Gamma / knowability / UMA / siblings                                  | Snapshot: `known_at` ≤ `trade_ts` |
| `proxy_funding` | Dune owner fields + Transfer edges / inbounds                         | Trade-time owner: snapshot `known_at`. Fully-enriched owner: latest row. Funding edges: event time before `trade_ts` |
| `wallets`       | Lifetime hydrate cache                                                | Rebuild from hydrate source rows / archive with event time before `trade_ts` |
| `funder_fanout` | Fanout cache                                                          | Rebuild from first-funding events before `trade_ts` |


Version snapshots on change, not every poll. Featured `trade_features` may copy trade-time values for convenience; rematerialization follows the split above, not latest-only caches.

Sections 2 through 6 may be materialized into `trade_features` or computed later from `trades` plus the trade-time rules under Collection rules, rule 2. Never compute snapshot fields from current-only rows. After-the-fact fields go in `trade_labels` on a delayed schedule. Never write them into that trade's trade-time feature row (see Collection rules, rule 3). Window stats (trailing volume, unique traders, and so on) are computed from `trades`. There is no per-fill market-snapshot table.

#### Where the section 1–9 fields live

Per-variable Table columns in sections 1 through 9 own the mapping. Summary:


| Sections | Tables                                                    | When                                                        |
| -------- | --------------------------------------------------------- | ----------------------------------------------------------- |
| 1        | `trades`, `markets`                                       | At ingest (admitted); within minutes of the trade           |
| 2–6      | `trade_features` (or compute via trade-time versions)     | Same near-real-time cutoff (see Collection rules, rule 2)   |
| 7        | `market_resolutions`, `trade_labels`                      | After resolution / delayed market labels                    |
| 8        | `trade_labels`                                            | After lags / resolution only (see Collection rules, rule 3) |
| 9        | `trades`, `trade_features` (optional future: assessments) | Alongside the write that produced the value                 |


Research reads join these tables under explicit version columns.

### 3. Featuring

Which already-stored fills get priority enrichment and optional `trade_features`. Featuring does not decide whether the market was admitted (that is Knowability). Phase B (`007`) owns the gate + enrichment platform; **B.1** (`010`) owns Core §§1–6 field materialization; **B.2** (`011`) owns remaining Useful rows so the catalog eventually lands.


| Lever          | Decides                                                              | Effect                                                                                          |
| -------------- | -------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------- |
| Knowability    | Regime on `markets` (series/question/template caches)        | All regimes admitted to `trades`; regime feeds the featuring gate                               |
| Featuring gate | Which stored trades get priority enrichment / optional `trade_features` | Regime `private_edge_possible` and per-fill notional at or above the cutoff. Default: `unknown` is **not** featured |


**Locked decision (2026-11-15; regime names amended 2026-11-27; cutoff amended 2026-12-24 and 2026-12-25):** featuring requires both (1) knowability regime `private_edge_possible` and (2) per-fill notional at or above the versioned cutoff. Production cutoff is **$2,000** under `featuring_config_version=b.v3`. The original 2026-11-15 lock used $5k; `b.v2` used $3,000. Owner decision 2026-12-25 lowers the bar to $2,000 so mid-size private-edge fills enter the featured research set, and lowers the classifier-control sample rate from 0.001 to 0.0001 so that extra eligible enrichment is paid for by fewer tiny `no_private_edge` control fills. Stored `b.v2` rows keep their insert-time featuring result. Legacy `private_settlement_possible` / `private_factor_possible` remain featuring-eligible during transition. **`unknown` is always admitted to `trades` but is not featured by default**, so a model or cache miss degrades enrichment cost instead of opening the expensive arms. `no_private_edge` rows stay on `trades` for tape and denominators but skip priority enrichment / `trade_features` (except the small classifier-control sample under Knowability). `unknown` may be opted into featuring only under a new versioned `knowability_policy` / featuring-config bump with explicit rationale—not by silently widening the default gate. Expensive enrichment applies only to the featured population. Train/serve alignment for featured-only models is out of scope beyond recording the gate. Split packages under the per-fill bar are out of scope this pass.

**G-058 owner decisions (2026-12-24):** keep the 48-hour prior-print lookback and `prior_print_absent` when the last older print sits outside that window. Keep `category_key_missing` when as-of `series_slug` is absent; do not invent a series from the event slug. Keep SELL `bet_outcome_prob` null with `buy_side_exposure_proxy`. Keep featuring in-play and post-`endDate` fills; label the clocks and keep those rows out of a pooled pre-event study. Keep abandoned eligible enrichment as a labeled permanent miss on the current development tape. Featuring still uses regime and notional only; it does not drop fills for being in-play or past `endDate`.

**Featuring config `b.v3` (owner decision 2026-12-25):** production notional cutoff is $2,000. Classifier-control sample rate is 0.0001. Do not rewrite stored `b.v1` / `b.v2` featuring results. Do not rematerialize scratch as part of this bump. New inserts and later featuring evaluations use `b.v3`.

**Cost vs recall (real tradeoff — do not paper over):** the $2k + regime gate optimizes **enrichment cost**, not insider **recall**. Literature-suspicious patterns often involve fresh wallets, mid-size conviction, or clustered small prints. Funding, hydrate, receipts, and wash/cluster edges are therefore missing for most of the admitted tape, while unsigned market denominators still correctly claim the **full** admitted feed. That is a structural mismatch: **wash-adjusted** volumes and cluster features are systematically incomplete exactly where small coordinated flow lives. Honest response (locked 2026-11-15): keep the featuring gate for expensive arms; **demote wash-adjusted market stats from Core** to Useful/Partial diagnostics (see Design locked below and variable tables). Do not call wash-cleaned volume a Core denominator until enrichment coverage matches the claim—or until a separate approved gate widens enrichment.

**Both-leg featuring (note for Phase B — no gate change now):** featuring is per observation. One match is two `trades` rows, so independent gates can (1) spend enrichment twice on one economic match when both legs clear the cutoff, and (2) leave small opposite-side / follower legs unenriched when only the large leg qualifies. Tape pairing (same `transaction_hash` opposite-side or complementary-token legs, or the same fill fingerprint, on the admitted tape) can still supply `counterparty_wallets` and basic cluster edges without featuring the small leg. Do not treat every other same-tx wallet as a counterparty. Receipt-backed wash will not—those arms stay missing on unfeatured legs. Do **not** change the per-fill gate in A0/A1. Phase B should decide whether to dedupe shared arms by tx/fingerprint, add a cheap tape-only pair-assist, or keep independent featuring and accept the waste/asymmetry (wash-adjusted stats already demoted).

**Regime upgrade → featured backfill (locked for Phase B):** `unknown` not featured is the right **insert-time** cost degrade under A0→A1 async classification. It is **not** safe to evaluate featuring only once at insert. A real `private_edge_possible` market can sit as `unknown` long enough that early large fills miss the enrichment queue forever if there is no follow-up—biasing early-window research against slow-to-classify markets. This is **not** global historical tape backfill (collection rule 5 still holds). Required Phase B rule: when a market’s regime is upgraded from `unknown` (or otherwise becomes featuring-eligible) to `private_edge_possible`, **enqueue featuring evaluation** for already-stored fills on that market that (1) still sit in the **hot** retention window, (2) meet the notional cutoff under the current featuring config, and (3) have not already completed or abandoned enrichment for that `enrichment_budget_version`. A1 owns the regime upgrade; Phase B owns the enqueue/worker. That upgrade can happen only if a later lookup actually classifies the market. A current-policy `unknown` row that is reused forever never reaches this backfill (G-079). Fills that have already left hot without enrichment are a permanent enrichment miss for those arms (tape row remains); do not pretend warm/cold rows are receipt-enrichable without an explicit later amendment. Upgrades **to** `no_private_edge` must not enqueue featured enrichment (classifier-control sample unchanged).

Budget, degrade order, and per-arm statuses for featured enrichment are under Enrichment decisions in [`data-enrichment-decisions.md`](data-enrichment-decisions.md).

### How a fill moves through storage

End-to-end path across the four concerns: knowability (section 1) classifies and writes; tables (section 2) insert; featuring (section 3) optionally enriches; outcome labels fill later; retention (section 4) ages the same `trades` row.

```mermaid
flowchart TD
  A[Data API fill] --> B[Load market metadata Gamma]
  B --> C[Resolve knowability via cache / model]
  C --> D[Apply knowability_policy]
  D --> F[Version markets row<br/>regime]
  F --> G[Idempotent insert into trades]
  G --> H{Featured?}
  H -->|Yes| I[Enrich per budget: Gamma → receipt → funding → hydrate<br/>write statuses + optional trade_features]
  H -->|No| J[Remain on trades tape only]
  I --> K[Later: trade_labels, market_resolutions]
  J --> K
```



Subsets such as "above featuring threshold" or "feature version V" are queries or views. They are not parallel copies of the tape.

### 4. Retention (hot / warm / durable)

How detail ages on the same logical `trades` stream.


| Tier    | Horizon                               | Role                                                 |
| ------- | ------------------------------------- | ---------------------------------------------------- |
| Hot     | 7–30 days (configurable)              | Full detail while windows and enrichment run         |
| Warm    | Months to years while rebuilds matter | Compact facts for rematerialize and tape scans       |
| Durable | Indefinite                            | Markets, histories, labels, resolutions, gap markers |


Hot holds full fact detail, Core `raw_row_json` (unless a versioned cost flag explicitly amends that requirement), and wider receipt enrichment. It supports live 24h and 7d windows, debugging, and priority enrichment.

Warm holds compact `trades` facts only. That is enough to rematerialize features and scan the admitted tape for research.

Durable holds versioned `markets`, `wallets`, `proxy_funding`, and `funder_fanout`, knowability series/template caches, optional `trade_features` and `trade_labels`, `market_resolutions`, and ingest-gap markers.

#### Hot to warm compaction

When a `trades` row leaves the hot window, compact it. Do not delete it. Field-level rules are the Retain column in [section 1](#1-raw-trade-record-real-time).

Stays on warm `trades`:

- Identity and time: `observation_id`, `trade_ts`, `proxy_wallet`, `condition_id`, `token_id`
- Economics: `side`, `price`, `size_shares`, `notional_usdc`, and receipt-backed `onchain_direction` / `fee_usdc` / counterparties / log locators when already enriched
- Outcome keys: raw and repaired outcome fields, repair status
- Small provenance: `source`, scope/policy versions, `receipt_status`, `gamma_enrichment_status`, `wallet_history_complete`, `archive_start_at`, completeness flags on the row

Dropped at hot-to-warm:

- `raw_row_json` and other full API/debug blobs (hot only)
- Debug denormalization of market text onto `trades` when `markets` already holds the durable copy

Still available in warm analysis without sitting on warm `trades`:

- Market/event names and full Gamma context via join to `markets`
- Durable-tier tables above (`trade_features`, labels, resolutions, versioned dimensions, gap markers, knowability caches)

Compaction rules:

- Leaving hot narrows the fill. The fill remains in the archive.
- Compacting or exporting warm partitions must not strand durable-tier rows. Any trade that still has features or labels stays addressable.
- If warm partitions are copied to compressed columnar files and detached from the primary DB, record that export policy. They remain part of the same logical archive.
- `trade_features` is not hot-compacted. It is already narrow, written only for featured rows (when used), and retained under Durable.



### Physical layout and operations

- Primary store: PostgreSQL, with `trades` partitioned by `trade_ts`. Unique / primary key is `(trade_ts, observation_id)` (partition key required in the constraint).
- Collector state: a small fast store (for example Redis) may hold ingest cursors and deduplication keys. It is not the research warehouse. Phase A0 must also persist gap / write-failure markers durably so Redis TTL cannot erase completeness evidence.
- Ingest-gap markers: retain complete-through / `possible-data-loss` markers per slice 001 in Redis for ops; mirror them into durable `ingest_gap_events` (and write-failure rows) per Durable gap schema. Reachable depth is ~10k–20k rows; the ~10-minute horizon is loss-detection, not completeness. Derive `data_complete` from the durable table’s open/abandoned rows intersecting each feature window (Collection rule 7).
- Observation handoff: archive and monitor consumers share one `TradePoller`; the archive path requires `TradeObservation.identity` as `observation_id` (see Repository foundation gap and required fix).
- Backup/restore targets and whether an online feature store is required remain for implementation plans. **Partition grain, indexes, and interim retention are not “left to Phase D”** — see Provisional capacity below.

### Provisional capacity (required in A0 plan — revise with measurement)

All-participant coverage from a cold `archive_start_at` can grow disk and indexes for weeks before Phase D compaction/export exists. Qualitative “volume is heavy” is not enough. The A0 Spec Kit plan must record provisional assumptions, a disk budget, and alarms; numbers below are **starting points to load-test and revise**, not frozen SLOs.

| Assumption | Provisional default | Notes |
| --- | --- | --- |
| Partition grain | **Daily** partitions on `trade_ts` (UTC day) | Prefer daily over weekly so a runaway day is detachable; create partitions ahead (e.g. +7 days) and alarm if the writer hits an unpartitioned range |
| Hot window expectation | **14 days** full-detail rows on primary Postgres **including Core `raw_row_json`** | Aligns with Retention’s 7–30 day hot band; size the first deployment for this window **plus** headroom before D ships. Budget must assume raw on unless a versioned cost flag amends the Core requirement |
| Interim retain-on-primary (pre-D) | Keep partitions for **hot 14 days + warm 76 days ≈ 90 days** on the primary, then **detach** older partitions to operator-managed storage (or drop only with an explicit, recorded export). Do not delete fills silently | This is a provisional ops contract until Phase D automates hot→warm compaction and Parquet export. Detach ≠ destroy: detached partitions remain part of the logical archive |
| Growth sizing input | Plan disk for **5×10⁵ to 2×10⁶ observation rows/day** (maker+taker legs) until measured | Cold start has no historical tape, but live all-participant rate is unknown a priori; treat the range as P50–busy provisional. Recompute after 72h of A0 metrics (`trades` inserts/day, avg row bytes) |
| Row bytes (hot) | **~2.5–10 KiB/row** with Core `raw_row_json`; **~0.5–2 KiB/row** only if a versioned flag amends raw off | Default A0 sizing **includes** raw. Turning raw off is an explicit Data.md/priority amendment for that deploy, not an implementation hedge |
| Index sketch (A0) | PK `(trade_ts, observation_id)`; btree `(condition_id, trade_ts)`; btree `(proxy_wallet, trade_ts)`; btree `(transaction_hash, trade_ts)` | Enough for idempotent insert, market windows, wallet scans, and fill-fingerprint joins. Defer BRIN/extra indexes until measured. Expect indexes ≈ 0.5–1.5× table heap for this sketch |
| Disk budget formula | `days_on_primary × rows/day × bytes/row × (1 + index_factor) × safety` with **safety ≥ 2** until 72h measurement | Example: 90 × 1e6 × 1 KiB × 2 × 2 ≈ **~360 GiB** provisional primary budget before detach — recalculate with real bytes |
| Alarms (A0) | Disk ≥ 70% of budget; partition missing for tomorrow; insert rate above 2× the sizing input for 1h; index bloat / autovacuum lag beyond a versioned threshold | Tie tape health `degraded`/`down` to sustained insert backlog (see Dual-use health), not only to disk |

**A0 acceptance:** the slice plan states these (or revised) assumptions, the deployment provisions the budget, and metrics exist to replace the growth sizing input. Phase D may shorten primary retain via compaction/export, but A0 must not ship an unbounded “keep every partition forever with no budget.”
