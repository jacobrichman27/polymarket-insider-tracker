# Research analysis contract

This document freezes how later research joins, filters, labels, and interprets
archive rows. Normative field rules remain in [`Data.md`](../Data.md). Sequence
and next steps remain on [`research-archive-roadmap.md`](research-archive-roadmap.md).
Standing owner review lives in
[`research-data-quality-review.md`](research-data-quality-review.md). Owned
dispositions remain in [`specs/audit/gap-register.md`](../specs/audit/gap-register.md).

**Status:** G-056 Closed 2026-12-23. The repository owner accepted this
contract. This freeze is a non-product update, so it does **not** require an
unbiased-sample canvas. Acceptance does **not** close G-047–G-052 and does
**not** make any current cohort analysis-ready.

**Scope:** join and exclusion rules only. No product behavior change. No
producer repair. No rematerialize. No 008 labels. No insider-likelihood model.

Current bars that used to sit in dated follow-ups stay in the sections below. Dated follow-up text lives in [`research-analysis-contract-archive.md`](research-analysis-contract-archive.md). Open that archive only when a dated claim needs checking.

G-058 keep decisions still bind: keep the 48-hour prior-print lookback and `prior_print_absent`; keep `category_key_missing` when as-of `series_slug` is absent; keep SELL `bet_outcome_prob` null with `buy_side_exposure_proxy`; keep featuring in-play and post-`endDate` fills; keep abandoned eligible enrichment as a labeled permanent miss on this development tape.

## Warehouses and pins

Name the warehouse, pin, cohort, and sampling rule on every study.

| Warehouse | Role |
| --- | --- |
| `featuring_audit_scratch` | Current inspection warehouse |
| `polymarket_tracker` | Live warehouse; not interchangeable with scratch |

Do not treat a live query as scratch evidence, or the reverse.

A primary study pins **one** `feature_version` and **one**
`order_as_of_contract`. Mixed pins are unreproducible. As of 2026-12-28,
scratch `trade_features` still stores mixed `b.v1`–`b.v28` while featured code
is `b.v30`. Soak28 finished snapshots are `b.v26`; soak29 snapshots are
`b.v28`. Rematerialize is G-059,
after the deferred Dune populate. G-058 is decided.

Do not sort `feature_version` as text. Lexicographic order ranks `b.v9` after
`b.v20`.

## Grain

- `trades` stores one row per admitted observation. Maker and taker legs are
  distinct rows. The public API has no liquidity-role field.
- Market aggregates count each match once via fill fingerprint.
- Wallet features use every row for that `proxy_wallet`.
- `trade_features` is a featured convenience snapshot. It is not the tape.
- `risk_assessments` is not the tape.

Receipt role, when receipts supply wallets:

- `maker` if `proxy_wallet` equals `maker_wallet` and `taker_wallet` is a
  trading wallet
- `taker` if `proxy_wallet` equals `taker_wallet`
- `taker` if `taker_wallet` is a V2 exchange address
  (`0xe111180000d2663c0091e4f400237545b87b996b`,
  `0xe2222d279d744050d28e00520010520000310f59`, or
  `0xe3333700ca9d93003f00f0f71f8515005f6c00aa`). Those stored rows are
  taker-order `OrderFilled` events: the aggressor sits in `maker_wallet` and
  the exchange is not a counterparty.
- otherwise `role_unknown`

Until scratch receipts are re-decoded, stored `maker_wallet` /
`taker_wallet` still follow the pre-repair decoder. Use the exchange-address
rule above on current scratch rows.

## Knowability and markets joins

Trade-time market attributes come from the last `markets` row with
`known_at <= trade_ts`.

Forbidden joins:

- `trades.info_knowability_regime` as the research regime. On scratch
  2026-12-23 that column is `unknown` on every tape row.
- The latest `markets` row. A later snapshot can leak regime, series, UMA
  state, or `endDate`.
- Current `proxy_funding` / `wallets` snapshots when recomputing trade-time
  owner or hydrate claims.

If no as-of `markets` row exists, market-context fields are missing. Do not
fill them from a post-trade snapshot. Those rows stay out of primary
market-context studies.

Soak28 combo fills often have no as-of market: 496 / 1,688 had a market at
`known_at <= trade_ts`. 1,186 later markets arrived at a median lag of 8.2 s.
Keep those rows out of primary market-context studies until an as-of market
exists. G-068 owns that lag. Combo warm leaves regime `unknown`.

A current ordinary `unknown` market is not the same stratum as combo
`unknown`. On `featuring_audit_scratch` as of 2026-12-28 17:18 UTC, 4,510
markets first landed `unknown` under `knowability.v5`, and none later
received a classified version. A later series-cache or question-cache hit
is not the as-of regime for earlier fills. Join the markets version with
`known_at <= trade_ts`. After a real upgrade, earlier fills keep that old
as-of join. Do not treat a later classified cache as if it had been known
at the fill. Frozen ordinary `unknown` markets with large unfeatured fills
stay labeled until G-079 reclassifies them. A first-pass model `unknown`
with stored confidence is a different row from an `unknown` that never
received a model answer.

Truncated ordinary tape ids are a different family from combo ids. Join the
as-of `markets` row for the stored truncated `condition_id`. Do not silently
replace that join with the canonical full-id market. On
`featuring_audit_scratch` as of 2026-12-28 17:38 UTC, 2,982 / 2,983 latest
truncated ordinary markets have missing `series_slug`, and 125 / 158
still-unknown truncated markets have a classified full-id twin. Until G-081
looks up that stored full condition, keep the truncated-id regime labeled.
Use the stored canonical id even when it is not a zero-padded prefix of
the tape id. Do not treat a series-level twin `private_edge_possible` as
the truncated-id regime when the truncated title is a title-rule total,
exact score, or in-event market.

`trades.neg_risk` is a preferred durable copy. From `b.v30`, featuring
copies boolean as-of Gamma `negRisk` onto newly stamped fills. Rows stored
before that copy, fills with no as-of market, and combo payloads without
`negRisk` stay null. For older rows research reads Gamma, not the trade
column. On soak28 eligible as-of markets Gamma `negRisk` was
present on all 543 rows.

`featuring_reason` is not a knowability join:

- `eligible` is not proof that as-of regime is `private_edge_possible`
- `classifier_control` is the `no_private_edge` control sample
- `regime_unknown` featured rows need their own stratum

On scratch 2026-12-23, all 482 featured `regime_unknown` rows had no as-of
`markets` snapshot at insert, then a completed `regime_upgrade` work item.
Hot backfill does not rewrite `featuring_reason`. Filtering featured rows to
`featuring_reason=eligible` drops those backfilled fills. Join as-of markets
for regime; do not treat the stored reason as the post-upgrade decision.

Featuring is a cost gate, not a recall guarantee. `featuring_reason=eligible`
is also not proof that one notional bar held. Production cutoff is $2,000
under `featuring_config_version=b.v3`. Scratch `b.v1` eligible rows mixed
env cutoffs down to $50. Stored `b.v2` eligible rows start at $3,000.
`Data.md` states the production $2,000 cutoff. Stratify
`featuring_config_version`, trade date, and notional.

`featuring_reason=eligible` is also not proof that `trade_features` exist.
On scratch 2026-12-23, 605 eligible `b.v2` fills had abandoned `insert_time`
work, `receipt_status=not_attempted`, and no `trade_features` row. After
soak28 stop, that missing-feature stratum is 613 = historical 605 plus 8
unfinished soak-window eligible fills. Keep that missing-feature stratum
labeled.

## Order as-of

Pick one contract per primary study. Never mix them.

| Contract | Use |
| --- | --- |
| `live_as_of` | What a live consumer could have frozen at feature time |
| `fully_enriched` | Retrospective research / sensitivity, labeled as such |

Do not treat rematerialized `fully_enriched` values as what a live consumer
saw. Do not overwrite frozen `live_as_of` rows.

Order-dependent fields (burst origin, entry rank, same-second membership,
canonical-leg picks) follow Collection rule 6 at the chosen as-of instant.

## Outcomes

Research outcome is:

- `outcome_repaired` / `outcome_index_repaired` when
  `outcome_repair_status = ok`
- raw `outcome` / `outcome_index` when `outcome_repair_status = not_needed`
- not primary ground truth when status is `unrepaired` or `not_attempted`

Raw `outcome` null after repair `ok` is expected. Joining raw `outcome` after
repair drops every repaired row.

Phase C labels, when they exist, follow the same repair gate. Win is not
insider proof.

## Receipts, roles, and primary cohorts

Primary featured cohorts include makers and takers, including
`receipt_status=partial`.

On current scratch rows, filtering to `receipt_status=ok` is not a true
maker cohort. The pre-repair decoder stored 5,159 true makers and 2,482
complementary-token takers as `ok`, and stored same-token takers as
`partial` because it counted the taker-order echo as a second match. That
`ok`-only filter is forbidden as a primary population.

`partial` stays in the primary cohort with role and status labeled.
`failed` / `not_attempted` stay labeled sensitivity or exclusion strata, not
silent drops from a “receipt attempted” claim.

Keep API `side` and receipt `onchain_direction` as separate fields.
Convention-signed λ / imbalance stays Useful while the signed-flow latch is
unpublished. Do not overweight signed flow from stored `ok` receipts.

Do not read stored `counterparty_wallets` as wallets on the other side of
the fill unless A-011 stored-row proof exists. Pair-assist repair landed on
`main` `c9fb029`. Current `apply_tape_pair_assist` keeps fill counterparties.
On `featuring_audit_scratch` as of 2027-01-02, hashed featured-like rows
with counterparties cover fill legs and do not list same-side sibling
makers. Unfeatured opposite/complement legs that share a featured
transaction now often have counterparties; 4,736 still have none, mostly
beside featured `not_attempted` receipts. Keep G-065 Open until A-011
stored-row proof. Do not treat that inspection as A-011 close.

Do not read stored same-token taker `fee_usdc` as the taker fee. The
pre-repair decoder kept the first matching maker-order fee, usually 0.
Complementary-token taker fees already match the taker-order event. High
dollar fees on large complementary BUY fills are real chain fees. Failed
featured rows still store leftover fees and locators.

## Tape completeness

Primary study requires continuous collection. Development soaks on
`featuring_audit_scratch` check data quality while producers are still
being built. Empty hours between those soaks are expected.

- Use scratch for development inspection of admitted rows, producers, and
  featured snapshots.
- Do not treat current scratch as the primary-study cohort.
- Do not repair or backfill soak holes. Collection rule 5 still forbids
  global tape backfill.
- Primary windowed, opposite-leg, and complementary-token studies wait
  on continuous collection (G-062) and on `data_complete` for that
  continuous warehouse.
- A missing opposite soak leg is a soak-window artifact, not a
  pair-assist defect.

## Hydrate, funding, and identity

Read hydrate and funding from the chosen `trade_features` snapshot for that
order-as-of contract. Do not mix:

- `trades.wallet_hydrate_status`
- Core `payload.core.fields.wallet_hydrate_status`
- Useful hydrate fields
- a later `fully_enriched` rewrite

onto one trade-time claim.

`live_as_of` is frozen at receipt, before this fill's funding and hydrate
arms finish. On that contract, Core and Useful must both treat hydrate and
funding as the trade-arm status at freeze, usually `not_attempted`. Do not
read a later `wallets` or `proxy_funding` row onto `live_as_of`.

`fully_enriched` is retrospective. Core and Useful must still share one
snapshot: the trade-arm status after those arms, with a funding or hydrate
payload only when that dim matches the status **and** its hydrate or funding
history stops at this fill. A later wallet or funding row that includes a
later trade or deposit must not be attached. A later hit on `fully_enriched`
is not what a live consumer saw.

Hydrate reuse now stamps the covering wallet status for newly enriched
fills under `b.v27`. Stored soak28 eligible rows still include 57 trade
hydrate `partial` and 6 `skipped_budget` stamps against a covering `hit`.
Owner decision 2026-12-27: those soak rows are development test tape.
Leave the stored stamps. Do not re-enrich or rematerialize them for this
repair. Primary study waits on continuous collection. Do not treat a
stored trade `partial` or `skipped_budget` stamp as proof that no covering
hit wallet exists.

A covering wallet row proves that hydrate history stops at this fill only
when `event_horizon_at` is set and `<= trade_ts`. A null horizon, a
truncated `last_trade_ts`, or a stub pending payload is not that proof.
The covering-horizon producer and join are repaired under `b.v28`. Newly
enriched fills write the walked fill horizon. Stored scratch dims still
keep null horizons, so the stored covering join is not proof of the
repair. Do not rematerialize scratch from that stored join. G-069 stays
Open until newly enriched covering rows prove the write.

Until G-071 is repaired, a covering hit whose horizon is before the fill
describes that earlier horizon. From `b.v30` the join picks the closest
covering hit; snapshots written earlier may have used a later write that
hid a closer hit (G-072). Under `b.v29`, wallets too large for the heavy
hydrate cap stay `partial`, so the `hit` stratum leans toward smaller
wallets.

A covering funding row proves that deposits stop at this fill only when
the last deposit clock or `last_funded_block` is present and stops at the
fill. Missing clocks, a truncated inbound-0 partial, or a stub pending
payload is not that proof. From `b.v30` the covering-funding lookup
requires that proof, and an empty complete scan covers only fills at or
after its `scan_horizon_at`. Snapshots written before `b.v30` used the
older lookup. Do not rematerialize scratch from the stored covering join.
Until G-073 is repaired, a reused funding hit keeps the last deposit from
its earlier scan. Funding rows written during the outage that began
2026-12-25 are not funding evidence (G-076). Before `transfer_logs_v4`, a
funding `miss` means only that no external USDC.e or native USDC arrived
in the lookback; sampled wallets were funded in pUSD (G-055). From
`transfer_logs_v4`, pUSD is scanned and protocol activity is separated
using each deposit's transaction. `router_or_deposit` funding keeps its
timing and amount but is excluded from funder clusters. A curated Dune
first fund with no `funding_route` can still be clustered. Until G-077 is
repaired, current `lifetime_realized_pnl`, `lifetime_roi`, `lifetime_wins`,
`lifetime_resolved_bets`, `lifetime_expected_wins`, and
`lifetime_skill_pvalue` remain the closed-only producer and are not the
fill-time resolved set. Monitor `funding_transfers` rows are not funding
evidence (G-078).

Fully-enriched identity is separate from that funding-payload bind. Attach
`owner_address`, `wallet_type`, and `wallet_created_at` from the latest
`proxy_funding` row even when funding status disagrees, the miss schema is
stale, the trade arm is still `pending` / `not_attempted`, or that row's
deposits fall after the fill. Do not require `known_at <= trade_ts` for that
retrospective identity. Funding payload, funder, and exactness still come
only from a covering row.

Useful must not rewrite `trades.wallet_hydrate_status`. Current scratch
`b.v20` snapshots still disagree and are not rematerialized.

Lifetime (`lifetime_*`) and archive-path concentration stay separate families.
Primary `lifetime_*` use requires `wallet_hydrate_status=hit` on the chosen
snapshot. `partial` is a labeled sensitivity stratum. Until G-077 is
repaired, a hydrate `hit` still publishes the closed-only lifetime
profit, win, resolved-count, skill, and ROI fields.

Strong owner / first-funder clusters require `owner_address` or
`first_funding_exact=true`. Transfer-log window hits with
`first_funding_exact` false or null are not cluster-ready. Missing owner is
`identity_not_produced` until Dune identity is written onto `proxy_funding`.
Deposit wallets have no owner; that null is `deposit_wallet_no_owner`.
Exact first-funder cohorts use event time before `trade_ts`, including a later
Dune sync whose `known_at` is after the fill.

**2026-12-24 owner decision:** paid Dune populate waits until just before the
continuous research run. Until that populate, owner and exact first-funding
stay empty on scratch, and cluster studies stay gated. This note does not
close G-051 or G-052.

**2026-12-24 identity-bind repair:** fully-enriched Core and Useful now read
owner from the latest funding row, not from the funding-payload bind, not
from deposit coverage, and not from `known_at <= trade_ts`. Featured-code pin
is `b.v26`. Scratch snapshots are not rematerialized. The earlier covering-row
bind would have missed owner on 41 / 10,788 featured observations after a
later deposit rewrite. That residual was not a development-soak hole.

## Required stratifiers

Every primary featured study reports, and does not silently pool:

| Stratifier | Why |
| --- | --- |
| Receipt role × `receipt_status` | Stored `ok` mixes true makers with complementary-token takers; same-token takers sit in `partial` until receipts are re-decoded |
| Stored `counterparty_wallets` | 2026-12-23 lists were pair-assist overwrites. After `c9fb029`, keep G-065 Open until A-011 stored-row proof; do not treat the 2027-01-02 inspection as that proof |
| Stored `fee_usdc` | Same-token taker fees still follow the pre-repair maker-order log until receipts are re-decoded |
| Hydrate status on the chosen snapshot | Live and fully-enriched snapshots disagree; stored soak stamps can still disagree with a covering hit wallet on development test tape |
| Covering wallet `event_horizon_at` | Newly enriched completed walks store the walked fill horizon. Stored null-horizon rows are not proof that history stops at the fill |
| Reused earlier hydrate summary | A covering hit from an earlier horizon omits later fills (G-071); before `b.v30` a closer hit could be hidden (G-072) |
| Closed-only lifetime profit | Current stored lifetime profit, wins, resolved counts, skill, and ROI still omit still-held resolved positions. Owner chose the fill-time resolved set, including those rows (G-077) |
| Funding scan outage | Funding rows from 2026-12-25 until the `b.v30` repair are truncated partials from a failed provider (G-076) |
| Monitor `funding_transfers` | Collection-time clocks, raw amounts, `USDC`-only labels, no pUSD, 80k lookback, and no traced-wallet key (G-078) |
| Unscanned pUSD | Funding misses before `transfer_logs_v4` do not rule out pUSD funding (G-055) |
| Routed funding | `router_or_deposit` funders are bridge or deposit services and are not clustered |
| Covering funding deposit clocks | Miss, pending, truncated empty partial, and many older hits store no clocks. Missing clocks are not proof that deposits stop at the fill |
| `trades.neg_risk` | Null before `b.v30` and where as-of Gamma has no `negRisk`; join as-of Gamma `negRisk` for older rows |
| Combo as-of market presence | Most soak combo fills have no market at `known_at <= trade_ts` |
| Frozen ordinary `unknown` markets | Current-policy reuse never reclassifies an early `unknown` write (G-079). Combo `unknown` stays G-068 |
| Model-returned vs never-asked `unknown` | Stored confidence means the model was asked. Null confidence can mean the first pass never got a model answer |
| Truncated ordinary tape ids | Join the stored truncated `condition_id`. The canonical full-id twin is not the as-of regime until G-081 looks it up. Title-rule totals can honestly disagree with a series-level twin |
| Funding exactness / owner fill | Exact first-funding and owner stay empty until the deferred Dune populate |
| Extreme prices (`<=0.02` / `>=0.98`, and `<=0.05` / `>=0.95`) | Harvest prints are common |
| `side` BUY vs SELL | SELL `bet_outcome_prob` stays null with `buy_side_exposure_proxy` |
| Missing as-of `series_slug` | Category / series joins otherwise drop or invent a key; keep `category_key_missing` |
| Clock vs as-of `endDate`: pre-event, in-play / near end, post-`endDate` | Featured rows include in-play and post-end sports; keep them labeled and out of a pooled pre-event study |
| `featuring_reason` | Eligible, classifier control, and unknown featured are different populations; unknown featured can be successful regime-upgrade backfill with a stale insert-time reason |
| `featuring_config_version` and notional | `b.v1` mixed env cutoffs; stored `b.v2` cutoff is $3,000; current `b.v3` and `Data.md` production cutoff is $2,000 |
| Eligible with no `trade_features` | Abandoned enrichment left 605 eligible fills unfeatured; soak28 stop added 8 unfinished eligible fills |
| Prior-print availability | `price_before_24h` is often absent |
| `size_vs_volume_24h` denominator | Tiny prior volume makes the ratio explode |
| Warehouse role | Scratch soaks are development inspection; primary study waits on continuous collection |

Keep in-play and post-`endDate` rows labeled and out of a pooled pre-event
primary study. G-058 kept featuring those fills.

## `size_vs_volume_24h`

Interpret the stored Core field as subject notional divided by prior-window
fingerprint-once admitted volume (`volume_24h_rebuilt`). It is not
wash-cleaned volume. It is not “share of a typical day” when the prior window
is tiny. Ratios greater than 1 are definitionally possible when subject
notional exceeds prior 24h volume. Stratify empty and tiny denominators.
Do not swap in `size_vs_volume_24h_ex_wash` as the Core denominator.

## Labels and leakage

Sections 7 and 8 stay off `trades` and `trade_features`. Research joins keep
labels off trade-time features.

As of 2026-12-27, scratch has no `trade_labels` or `market_resolutions`
tables. 008 remains held until the remaining non-Dune research-readiness
gates exist. Owner review 2026-12-27 accepted soak28, including the join
dive. G-058 is decided. Paid Dune populate is not an 008 gate. The
receipt-role decode plan is recorded in
[`specs/audit/receipt-role-honesty-20261223.md`](../specs/audit/receipt-role-honesty-20261223.md).
The counterparty / fee plan is recorded in
[`specs/audit/counterparty-fee-honesty-20261223.md`](../specs/audit/counterparty-fee-honesty-20261223.md).
The soak-tape note is recorded in
[`specs/audit/scratch-tape-completeness-20261223.md`](../specs/audit/scratch-tape-completeness-20261223.md).
The soak28 join dive is recorded in
[`specs/audit/soak28-full-field-join-dive-20261227.md`](../specs/audit/soak28-full-field-join-dive-20261227.md).
The soak29 dive is recorded in
[`specs/audit/soak29-enrichment-repair-queue-20261228.md`](../specs/audit/soak29-enrichment-repair-queue-20261228.md).
G-066 is Closed: development soak holes are expected.

Windowed Core features (24h/7d denominators, λ, burst, ranks) stay
not analysis-ready until G-061 encodes the `archive_start_at` burn-in policy.
Fill facts on `trades` remain usable immediately.

## What this contract does not do

- It does not repair producers, rematerialize scratch, or catch up live
  `polymarket_tracker`.
- It does not close G-047–G-052, G-065, G-067, G-068, G-069, G-070, G-071–G-076, G-077, G-078, G-079, G-080, or G-081. G-058
  keep decisions are recorded above and in the 2026-12-24 evidence note.
- Owner review 2026-12-27 accepted soak28 and the join dive as a
  development quality check with labeled joins. That review does not
  close G-047–G-052.
- It does not treat current scratch soak tape as the primary-study cohort.
- It does not specify 008 or authorize insider-likelihood research.
- It does not publish the signed-flow latch.
- It does not treat the current scratch featured sample as a version-pinned,
  role-balanced, price-stratified, clock-stratified, labeled cohort.
