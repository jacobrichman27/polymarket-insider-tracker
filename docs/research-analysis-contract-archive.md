# Research analysis contract archive

Dated follow-ups moved unchanged from [`research-analysis-contract.md`](research-analysis-contract.md). Current join and exclusion rules stay in the live contract. This move does not close any gap.

**2026-12-23 receipt-role follow-up:** stored scratch roles still follow the
pre-repair decoder until receipts are re-decoded. Read V2 exchange
`taker_wallet` values as takers. This note does not rematerialize scratch
and does not close G-047. Decoder repair is on `main` `f087a4c`.

**2026-12-23 counterparty / fee follow-up:** stored `counterparty_wallets`
are same-tx co-participant lists after pair-assist overwrite, not fill
counterparties. Stored same-token taker `fee_usdc` still follows the
pre-repair maker-order log. See
[`specs/audit/counterparty-fee-honesty-20261223.md`](../specs/audit/counterparty-fee-honesty-20261223.md).
G-065 owns the pair-assist repair. Repair that producer before scratch
receipt re-decode.

**2027-01-02 counterparty follow-up:** pair-assist repair landed on `main`
`c9fb029`. Current `apply_tape_pair_assist` keeps fill counterparties.
On `featuring_audit_scratch` as of 2027-01-02, hashed featured-like rows
with counterparties cover fill legs and do not list same-side sibling
makers. Unfeatured opposite/complement legs that share a featured
transaction now often have counterparties; 4,736 still have none, mostly
beside featured `not_attempted` receipts. This follow-up does not close
G-065 or G-047. Keep G-065 Open until A-011 stored-row proof.

**2026-12-23 tape-completeness follow-up:** `featuring_audit_scratch` is
development soak tape. Empty hours between soaks are expected. The owner
decided those soak holes are not a concern. Primary study waits on
continuous collection (G-062). See
[`specs/audit/scratch-tape-completeness-20261223.md`](../specs/audit/scratch-tape-completeness-20261223.md).
G-066 is Closed on that owner decision. Collection rule 5 still forbids
global tape backfill. Do not treat current scratch as the primary-study
cohort.

**2026-12-24 G-058 decisions:** keep the 48-hour prior-print lookback and
`prior_print_absent`; keep `category_key_missing` when as-of `series_slug`
is absent; keep SELL `bet_outcome_prob` null with `buy_side_exposure_proxy`;
keep featuring in-play and post-`endDate` fills; keep abandoned eligible
enrichment as a labeled permanent miss on this development tape; state the
then-production featuring cutoff as $3,000. This contract still **stratifies**
those rows. Evidence
[`specs/audit/g058-producer-contract-decisions-20261224.md`](../specs/audit/g058-producer-contract-decisions-20261224.md).

**2026-12-25 featuring config `b.v3`:** production cutoff is $2,000 and the
classifier-control sample rate is 0.0001. Stored `b.v2` eligible rows still
start at $3,000. Stratify `featuring_config_version` and notional. Evidence
[`specs/audit/featuring-config-b-v3-20261225.md`](../specs/audit/featuring-config-b-v3-20261225.md).

**2026-12-27 soak28 join dive:** soak28 finished snapshots on
`featuring_audit_scratch` / `b.v26` / `b.v3` / $2,000. Keep `live_as_of`
frozen. Research wallet claims use `fully_enriched` and the covering
hydrate/funding status. Do not read stored `trades.neg_risk` written before the `b.v30` copy; join
as-of Gamma `negRisk` for those older rows. Do not read
`trades.info_knowability_regime`. Combo rows without a `markets` row at
`known_at <= trade_ts` stay out of primary market-context studies. Do not
fill that hole from a later snapshot. Eligible fills with no
`trade_features` are now 613. This follow-up does not close G-047–G-052. Owner review 2026-12-27
accepted soak28 and the join dive as a development quality check with
labeled joins. Evidence
[`specs/audit/soak28-full-field-join-dive-20261227.md`](../specs/audit/soak28-full-field-join-dive-20261227.md).

**2026-12-27 hydrate covering-wallet reuse:** newly enriched fills stamp
the covering wallet status under `b.v27`. Owner decision 2026-12-27:
stored soak28 trade stamps stay because those rows are development test
tape. Do not re-enrich or rematerialize them for this repair. This
follow-up does not close G-051. Evidence
[`specs/audit/hydrate-covering-wallet-reuse-20261227.md`](../specs/audit/hydrate-covering-wallet-reuse-20261227.md).

**2026-12-27 hydrate covering-horizon dive:** only a completed hit writes
`event_horizon_at`. A covering wallet row with a null horizon is not proof
that hydrate history stops at this fill. `last_trade_ts` is the newest
trade seen in a truncated walk, not that stop. Do not treat a stored
covering `partial`, `pending`, `failed`, or `miss` with a null horizon as
the covering hit for that fill. G-069 owns the producer and join repair.
This follow-up does not close G-051. Evidence
[`specs/audit/hydrate-covering-horizon-20261227.md`](../specs/audit/hydrate-covering-horizon-20261227.md).

**2026-12-27 hydrate covering-horizon repair:** every completed hydrate
attempt writes the walked fill onto `event_horizon_at`. A covering wallet
row covers only when that horizon is set and `<= trade_ts`. Featured-code
pin is `b.v28`. Newly enriched fills after this landing are the proof
surface. Stored scratch dims keep their null horizons. Do not rematerialize
scratch from this landing. G-069 stays Open until newly enriched covering
rows prove that write. This follow-up does not close G-051. Evidence
[`specs/audit/hydrate-covering-horizon-repair-20261227.md`](../specs/audit/hydrate-covering-horizon-repair-20261227.md).

**2026-12-28 once-per-wallet hydrate repair:** under `b.v29`, later fills
reuse a covering truncated partial wallet row. A wallet gets at most one
heavy upgrade, and only when its full walk fits the heavy cap. Wallets
too large for that cap stay `partial`. A successful upgrade queues a
refresh of later partial fills of that wallet that already have a
`b.v29` fully-enriched snapshot. Do not rematerialize scratch from this
change. G-074 stays Open until newly enriched fills prove it. Evidence
[`specs/audit/wallet-hydrate-once-claim-order-repair-20261228.md`](../specs/audit/wallet-hydrate-once-claim-order-repair-20261228.md).

**2026-12-28 soak29 dive:** a reused earlier hydrate summary is not this
fill's lifetime (G-071), and the latest wallet write can hide a closer
covering hit (G-072). A reused earlier funding hit is not this fill's last
deposit (G-073). Funding rows written since 2026-12-25 are outage-truncated
partials and are not funding evidence (G-076). Evidence [`specs/audit/soak29-enrichment-repair-queue-20261228.md`](../specs/audit/soak29-enrichment-repair-queue-20261228.md).

**2026-12-28 soak30 closed-position profit dive:** `lifetime_realized_pnl`,
`lifetime_roi`, `lifetime_wins`, `lifetime_resolved_bets`, and
`lifetime_skill_pvalue` currently use exited `CLOSED` positions only.
Still-held resolved positions are omitted, and the closed-bet sum is not
published wallet profit (G-077). Owner decision 2026-12-28: those fields
mean resolved positions as of the fill, including still-held redeemable
rows. Until that repair lands, do not treat the current closed-only
fields as the resolved set or as wallet profit. Do not copy undated
`/v2/user-stats` realized profit onto fill-time lifetime fields. Evidence
[`specs/audit/hydrate-closed-position-profit-20261228.md`](../specs/audit/hydrate-closed-position-profit-20261228.md).
**2026-12-28 soak30 monitor-funding dive:** monitor `funding_transfers`
rows are not research funding evidence (G-078). Use `proxy_funding` for
first-funder, last-deposit, token, amount, clock, and cluster claims.
Evidence [`specs/audit/monitor-funding-store-honesty-20261228.md`](../specs/audit/monitor-funding-store-honesty-20261228.md).

**2026-12-27 funding covering dive:** missing deposit clocks make
`funding_covers_fill` cover every fill. A covering funding row with no
`last_deposit_at`, `first_funded_at`, or `last_funded_block` is not proof
that deposits stop at this fill. Do not treat a stored covering `miss`,
`pending`, or truncated inbound-0 `partial` as a covering hit. G-070 owns
the producer and join repair. This follow-up does not close G-051.
Evidence
[`specs/audit/funding-covering-clocks-20261227.md`](../specs/audit/funding-covering-clocks-20261227.md).

**2026-12-28 funding-scan and covering-join repair:** under `b.v30`, the
wallet join picks the closest covering hit, else the closest covering row.
Funding scans end at the fill block and record `scan_horizon_at`,
`covered_to_block`, `lookback_blocks`, and any `scan_failure`. Funding
coverage needs proof that deposits stop at the fill, and a covering hit
outranks a later empty scan. Newly stamped fills copy as-of Gamma `negRisk`
onto `trades.neg_risk`. The default RPC cap is 64 under enrichment budget
`b.v3`, and the 250,000-block soak lookback uses 128 under `b.v4`. Do not
rematerialize scratch from this change.
G-072, G-076, G-070, G-067, G-055, and the G-054 monitor-queue filter stay
Open until newly enriched fills prove them. Evidence [`specs/audit/funding-scan-covering-join-repair-20261228.md`](../specs/audit/funding-scan-covering-join-repair-20261228.md).
Soak30 ran on the uncommitted `b.v30` tree; owner review of that soak waits
until this product update is on `main`.
