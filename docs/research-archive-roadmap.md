# Research trade archive roadmap

This document is the source of truth for archive sequencing and next steps. Normative collection rules live in [`Data.md`](../Data.md). Standing owner review lives in [`research-data-quality-review.md`](research-data-quality-review.md). Unbiased row samples and the owner review are required after a completed product update lands, shown in a readable canvas, and are not required for intermediate steps or non-product updates. Specs own what and why. Plans own implementation. Inspection notes, canvases, and chat todos may propose changes, but they do not replace the **Suggested next concrete steps** below. If another note disagrees with this document, update this document first.

Keep this document current. Whenever queued work is finished, paused, blocked, or superseded, update the status paragraph, **Suggested next concrete steps**, and the matching short work-queue row in the same change. Whenever inspection, implementation, or a later decision finds work that is not already listed, add it here and, if the finding is durable, register an owned G/A/S id. Do not leave the next-step queue only in chat, canvases, tasks, or gap-register prose.

Historical Phase A0 process-wiring design, later-trading extensibility, and remote-warehouse access topology live in [`research-archive-a0-design.md`](research-archive-a0-design.md). Those records are not the next-step queue.

**Status (2027-01-02):** Featured-code pin on `main` is `b.v30`. Inspection warehouse is `featuring_audit_scratch`; live `polymarket_tracker` is behind. G-047–G-052 stay Open. Next on this branch is owner review of soak30, then G-071 / G-077. Uncommitted fill-time wallet lifetime work lives on `fill-time-wallet-lifetime` and is not on this docs branch. When combining the two, keep that checkout's next-step text. Do not rematerialize, start 008, start Dune, or start research yet. Finished queue rows and dated inspection notes live in [`research-archive-roadmap-archive.md`](research-archive-roadmap-archive.md).


## Suggested next concrete steps

Finished historical steps live in [`research-archive-roadmap-archive.md`](research-archive-roadmap-archive.md). The current queue is:

1. **Owner-review soak30 after this `b.v30` landing.** Soak30 already ran on `featuring_audit_scratch` under the uncommitted `b.v30` tree. Present the packet, then wait. Do not start G-071, G-073, 008, Dune, rematerialize, or research from that sample reading. G-074, G-075, G-072, G-076, G-070, G-067, G-055, and the G-054 monitor-queue filter stay Open until that review.
2. **Rebuild wallet lifetime as of each fill with the fill-time resolved set** (G-071 with G-077 / G-051 / A-013 / `hydrate-later-fill-lifetime` / `closed-position-profit-honesty`). After the G-072 covering-row repair, persist hydrate trade and resolved-position rows and rebuild lifetime as of each fill with later archive fills. Resolved positions include still-held redeemable rows. Keep `live_as_of` frozen. The G-074 / G-075 repair is landed under `b.v29` and waits on soak evidence.
3. **Refresh funding top-ups on later fills** (G-073 / A-014 / `funding-topup-refresh`). Refresh last-deposit facts from the prior scan horizon through this fill's block. Monitor `funding_transfers` is not that inbound Transfer store (G-078).
4. **Reclassify frozen ordinary unknown markets** (G-079 / `unknown-market-reclassify`). When a current ordinary `unknown` market is seen again, look up the regime again only if a later source now exists: classified series or question cache, override, Gamma text or series change, or a model call when the first pass never received a model answer. If that lookup still returns `unknown`, leave it. Append a new `markets` version. Do not rewrite earlier as-of joins. Do not reclassify combo markets. After a real upgrade to `private_edge_possible`, G-048 backfill can feature later hot-window large fills.
5. **Look up the stored full condition for truncated ordinary ids** (G-081 / `truncated-canonical-condition`). Keep the stored truncated tape id. After token warm, look up the stored canonical full condition and use its series in the ordinary lookup order. Use that stored id even when it is not a zero-padded prefix of the tape id. Keep title-rule `no_private_edge` for totals, exact scores, and in-event titles. Do not rewrite tape ids to the full condition. Combo ids stay G-068.
6. **Repair the monitor Gamma volume crawl** (G-080 / `gamma-volume-crawl-offset`). Move the `/markets` list crawl to keyset pagination and stop retrying offsets past the provider cap. Keep archive per-condition lookup on its current path. This is not the chip-export featuring miss.
7. **Keep combo as-of market lag labeled** (G-068 / `combo-asof-market-lag`). Keep combo rows without an as-of market out of primary market-context studies. Do not fill the hole from a later snapshot. Warm combo conditions earlier only if combo market context is required.
8. **Specify and implement 008 labels / resolutions** (G-060 / `specify-008-labels`) after G-065 / A-011 stored-row proof, scratch receipt re-decode, the featuring-quality landing, and owner review of soak28. Pair-assist repair landed on `main` `c9fb029`. G-058 Closed 2026-12-24. Featuring config `b.v3` is on `main`. Phase C still owns delayed labels. Win is not insider proof. Paid Dune populate is not an 008 gate. Cluster studies still wait on owner or exact first-funding. 2026-12-28: G-071–G-077 are queued ahead of 008. G-079 and G-081 are also queued ahead of 008.
9. **Catch up the live warehouse and continuous collection** (G-062 / `live-warehouse-catchup`). Then Phase D retention (G-064). Primary study waits on this continuous collection. Development soaks on scratch are quality checks, not that primary tape. Live warehouse plumbing does not need a paid Dune plan. Later soaks and continuous collection should feature the $2,000 private-edge band under `b.v3`. The G-074–G-076 repairs are implemented; soak evidence still waits. Repair G-079 before continuous collection so later large fills can feature after a real upgrade. Repair G-081 before continuous collection so truncated ordinary ids can use the stored full condition's series.
10. **Populate Dune identity and curated exact first-funding** (A-014 / G-052 / S-004 / `dune-identity-first-funding`) just before the continuous research run. The bulk writer is implemented against `users_address_lookup_v2`. Do not start a Dune trial or Analyst plan during earlier development. When this step starts: begin the trial, put a Read-scope key in `ARCHIVE_DUNE_API_KEY`, run `scripts/sync_dune_identity.py` on `featuring_audit_scratch`, inspect coverage and credits, then keep Analyst only if the fill is honest and the credit burn fits. Transfer-log hits are not cluster-ready while `first_funding_exact` stays false. Classify `funding_route` on curated Dune first funds before clustering them. Do not close G-051 or G-052 from the writer alone.
11. **Rematerialize scratch to one current pin** (G-059 / `scratch-rematerialize`) after the deferred Dune populate and the G-070–G-077 repairs. Current featured-code pin is `b.v30`. Fully-enriched identity now binds from the latest funding row, not from `known_at <= trade_ts` and not from deposit coverage. Leave `live_as_of` frozen. Cover every featured observation, including classifier-control and backfilled `regime_unknown` rows. The current rematerialize script selects only `featuring_reason=eligible` with receipt `ok`/`partial`. A rematerialize before Dune populate is not the research pin. Scratch `trade_features` now also stores soak `b.v26` snapshots and remains mixed `b.v1`–`b.v26`. G-069 producer repair is landed; rematerialize still waits on G-070. 2026-12-28: scratch also stores `b.v28` snapshots and is mixed `b.v1`–`b.v28`. Repair G-071 and G-077 before this rematerialize. Repair G-079 before treating frozen ordinary `unknown` markets as finished classifications. Repair G-081 before treating a truncated ordinary tape id as classified from its canonical full-id twin.
12. **Close 007/010 only with evidence** (G-047–G-052 / T062 / T042 / `close-007-010`). Leave G-047–G-052 Open until the remaining bars are actually met. A-014 identity coverage waits on the deferred Dune populate, and A-014 must also prove that funding payload comes only from a covering row whose deposits stop at the fill (G-070). A-012 still needs the stale `featuring_reason` after regime-upgrade backfill, and still must not treat trade-row `unknown` as the research regime. A-010 still needs the 605 abandoned eligible fills with no `trade_features`, plus the 8 soak unfinished leftovers. A-013 still needs hydrate reuse to follow the covering wallet, and newly enriched covering rows must prove history stops at the fill (G-069). A-013 also covers G-071, G-072, G-074, and G-077. A-014 also covers G-073 and G-076. A-012 also covers G-075. A-012 must also keep frozen ordinary `unknown` markets (G-079) separate from a successful upgrade that left a stale `featuring_reason`. A-012 must also keep truncated ordinary tape ids (G-081) separate from a classified full-id twin until that stored full condition is looked up.
13. **Only then run insider-likelihood research** (G-063 / `insider-likelihood-research`). Cluster-ready research also waits on Dune owner or exact first-funding. Do not start from stored `trades.neg_risk` written before the G-067 copy, or from combo rows without an as-of market. Do not treat a stored null-horizon wallet as covering proof. Do not treat a clockless covering funding row as proof that deposits stop at the fill (G-070). Do not treat a reused earlier hydrate summary as this fill's lifetime (G-071 / G-072), a reused earlier funding hit as this fill's last deposit (G-073), outage-truncated funding rows as funding evidence (G-076), or current closed-only lifetime fields as the fill-time resolved set or as published wallet profit (G-077). Do not treat monitor `funding_transfers` as first-funder, last-deposit, token, amount, clock, or cluster evidence (G-078). Do not treat a frozen ordinary `unknown` market as a finished classification (G-079). Do not treat a truncated monitor volume crawl as complete 24h coverage (G-080). Do not treat a truncated ordinary tape id as classified from its canonical full-id twin until G-081 looks that full condition up.

Owner decision 2026-12-28: before the next soak, land G-072, G-076 with G-070, G-067, and the G-054 monitor-queue filter. G-071 and G-073 follow that soak. Those repairs are implemented under `b.v30`. The same day the owner added the G-055 pUSD scan rule to that batch and raised the soak budget to 128 RPC calls. Soak30 already ran on the uncommitted `b.v30` tree. After this landing, owner review of soak30 waits. G-071 and G-073 follow that review.

Also still pending from the original queue, and not replaced by the list above: `label-schedule-fidelity` (G-060 / owned by 008), `burn-in-policy` (G-061), `collection-honesty-monitoring` remainder (G-054), 012 T020 pUSD scan (G-055), whose soak evidence is still pending, and monitor funding-store honesty (G-078). Keep research funding on `proxy_funding`. Do not treat stored `funding_transfers` as funding evidence.

## Research-readiness hold before 008

Do not specify `008` until the remaining non-Dune research-readiness gates exist. G-047–G-052 stay Open. Primary study waits on continuous collection. Paid Dune populate waits until just before that research run. Dated inspection notes that used to live here are in [`research-archive-roadmap-archive.md`](research-archive-roadmap-archive.md).

## Work queue

**Suggested next concrete steps** above is the live queue. This table keeps the queue IDs. Dated status text for these rows lives in [`research-archive-roadmap-archive.md`](research-archive-roadmap-archive.md).

| ID | Status |
| --- | --- |
| soak30 owner review | next — suggested step 1; G-074, G-075, G-072, G-076, G-070, G-067, G-055, G-054 stay Open until that review |
| specify-010-core-fields | G-052 Open — suggested step 12 |
| label-schedule-fidelity | pending — G-060; owned by 008 |
| defer-fingerprint | G-049 Open |
| featured-ops-audit | paused — G-047–G-051 Open; A-013/A-014 still open |
| collection-honesty-monitoring | partial — G-054 Open |
| burn-in-policy | pending — G-061 |
| hydrate-funding-snapshot-honesty | landed — G-051 Open |
| dune-identity-first-funding | writer landed; populate deferred — suggested step 10 |
| hydrate-covering-row-order | implemented `b.v30` — G-072 Open until newly enriched proof |
| hydrate-later-fill-lifetime | pending — G-071 with G-077; suggested step 2 |
| closed-position-profit-honesty | pending — G-077 with G-071; suggested step 2 |
| funding-scan-reliability | implemented `b.v30` — G-076 Open until soak proof |
| funding-covering-clocks | implemented `b.v30` — G-070 Open until newly enriched proof |
| pusd-funding-scan | implemented `b.v30` — G-055 Open until soak proof |
| funding-topup-refresh | pending — G-073; suggested step 3 |
| monitor-funding-store-honesty | pending — G-078 |
| copy-neg-risk-from-gamma | implemented `b.v30` — G-067 Open until newly stored proof |
| combo-asof-market-lag | pending — G-068; suggested step 7 |
| unknown-market-reclassify | pending — G-079; suggested step 4 |
| gamma-volume-crawl-offset | pending — G-080; suggested step 6 |
| truncated-canonical-condition | pending — G-081; suggested step 5 |
| scratch-rematerialize | pending — G-059; suggested step 11 |
| close-007-010 | pending — G-047–G-052; suggested step 12 |
| specify-008-labels | pending — G-060; suggested step 8 |
| live-warehouse-catchup | pending — G-062; suggested step 9 |
| insider-likelihood-research | pending — G-063; suggested step 13 |

## Spec Kit sequencing

Landed A0–B.2 sequencing lives in [`research-archive-roadmap-archive.md`](research-archive-roadmap-archive.md). Remaining proposed slices are `008-labels-resolutions` (G-060) and `009-archive-retention` (G-064). Phase E stays gated. Register gaps in [`specs/audit/gap-register.md`](../specs/audit/gap-register.md) before implementation. Activate the intended slice explicitly once its directory exists. Keep [`specs/README.md`](../specs/README.md) execution order in sync when slices are specified.

## Related docs

| Doc | Role |
| --- | --- |
| [`Data.md`](../Data.md) | Normative research schema, collection rules, and field tables. |
| [`data-foundation-gap.md`](data-foundation-gap.md) | Foundation-gap, fan-out, and recovery contracts moved out of `Data.md`. |
| [`data-storage-architecture.md`](data-storage-architecture.md) | Storage, knowability, featuring, retention, and delivery-phase contracts moved out of `Data.md`. |
| [`data-enrichment-decisions.md`](data-enrichment-decisions.md) | Enrichment budget, funding writers, lifetime hydrate, feasibility notes, deferred fields, and open collection checks moved out of `Data.md`. |
| [`../specs/audit/gap-register-audit-baseline.md`](../specs/audit/gap-register-audit-baseline.md) | Historical 2026-09-06 audit baseline moved out of the live gap register. |
| [`../specs/audit/gap-register-open-receipts.md`](../specs/audit/gap-register-open-receipts.md) | Dated receipts for open gap rows. |
| [`../specs/audit/gap-register-history.md`](../specs/audit/gap-register-history.md) | Slice map, deferrals, and 2026-09-06 audit notes. |
| [`research-archive-roadmap-archive.md`](research-archive-roadmap-archive.md) | Finished queue rows, dated inspection notes, unfinished queue receipts, and landed Spec Kit sequencing. |
| [`specs/audit/open-gap-index.md`](../specs/audit/open-gap-index.md) | One-line open-gap index for duplicate checks. |
| [`specs/audit/gap-register-closed.md`](../specs/audit/gap-register-closed.md) | Closed gap rows and historical receipts. |
| [`research-analysis-contract.md`](research-analysis-contract.md) | Frozen research join/filter rules (G-056 Closed 2026-12-23). |
| [`research-analysis-contract-archive.md`](research-analysis-contract-archive.md) | Dated analysis-contract follow-ups moved out of the live contract. |
| [`research-data-quality-review.md`](research-data-quality-review.md) | Standing owner review, four checks, and a readable sample/owner-review canvas after a completed product update lands. |
| [`research-archive-a0-design.md`](research-archive-a0-design.md) | Historical A0 design, later-trading extensibility, and remote-warehouse access. |
| [`specs/README.md`](../specs/README.md) | Slice index and activation order. Numeric prefixes are creation order, not the next-step queue. |
| [`specs/audit/gap-register.md`](../specs/audit/gap-register.md) | Owned gap dispositions. Inspection notes do not close G-047–G-052. |
| [`finish-and-land.md`](finish-and-land.md) | Checklist Cursor runs when a spec or item is finished and ready to commit, push, or land. New work starts on a new branch, not `main`. |

## Open constraints for remaining work

**Leakage.** Do not write section 7 or 8 fields onto `trades` or `trade_features`. Research joins keep labels off trade-time features.

**Cold-start burn-in.** Do not treat 24h/7d denominators, λ, burst, or ranks as analysis-ready until the versioned burn-in horizon in [`data-storage-architecture.md`](data-storage-architecture.md) **Cold-start burn-in policy**. G-061 / `burn-in-policy` is still pending.

**Order as-of.** Analysis must pick one contract (`live_as_of` vs `fully_enriched`) and must not treat rematerialized warm features as what a live consumer saw.

**Signed-flow / λ.** Keep λ gated while the publish latch is unpublished. Do not overweight signed imbalance from stored `ok` receipts. Current scratch `ok` rows still mix makers with complementary-token takers until receipt re-decode.

**Counterparties / fees.** Pair-assist repair landed on `main` `c9fb029`. Current producer keeps fill counterparties. G-065 stays Open until A-011 stored-row proof, including unfeatured opposite legs. 2027-01-02 scratch inspection found hashed featured-like lists covering fill legs, and 4,736 unfeatured opposite/complement legs that still have no counterparties. Do not treat that inspection as A-011 close. Do not read stored same-token taker `fee_usdc` as the taker fee until scratch receipts are re-decoded. High complementary-taker dollar fees are real chain fees.

**Tape completeness.** Development soaks on scratch start and stop on purpose. Empty hours between soaks are expected and are not a repair gate. Primary study waits on continuous collection (G-062). Do not global-backfill soak holes.

**Wallet-history dualism.** Featured hydrate and archive-path concentration stay separate ledgers. Core and Useful must not disagree on the same order-as-of snapshot. Hydrate reuse must follow the covering wallet status, not an unordered sibling trade stamp. A covering wallet row proves history stops at the fill only when `event_horizon_at` is set and `<= trade_ts` (G-069). A covering funding row proves deposits stop at the fill only when those deposit clocks or blocks are present and stop at the fill (G-070). A reused earlier hydrate summary is not this fill's lifetime until G-071 and G-072 are repaired. Current closed-only lifetime fields are not the fill-time resolved set until G-077 is repaired. A reused earlier funding hit is not this fill's last deposit until G-073 is repaired.

**`neg_risk`.** `Data.md` prefers a durable `trades.neg_risk` copy. From `b.v30`, featuring copies as-of Gamma `negRisk` onto newly stamped fills. Older stored rows stay null, and research reads Gamma for them.

**Combo as-of markets.** Combo rows without a `markets` row at `known_at <= trade_ts` stay out of primary market-context studies. Do not fill that hole from a later snapshot.

**Frozen ordinary unknown markets.** A current ordinary `unknown` market is a different stratum from combo `unknown`. Research joins the as-of markets version. A later classified series cache is not the as-of regime for earlier fills (G-079).

**Outcome repair.** Phase C primary labels join repaired outcomes when repair status is `ok`. Raw `outcome` null after repair is not the research join.

**Label schedule fidelity.** +1h/+24h labels need a due-queue and catch-up. That work is G-060 / owned by 008.

**Identity.** Never redefine `observation_id`. Dune owns `owner_address`, `wallet_type`, and curated exact first fund. Owner decision 2026-12-24: do not pay for Dune during development. Live populate waits until just before the continuous research run. Until then, missing owner stays `identity_not_produced`, and strong clusters stay gated. Fully-enriched rematerialize attaches later Dune owner from the latest funding row, even when that row's deposits fall after the fill. Funding payload still comes only from a covering row whose deposits stop at the fill. A clockless funding row is not that proof (G-070). Live snapshots stay frozen.

**No premature execution.** Do not add order placement to the archive writer or monitor scorer. Phase E stays gated on a constitution or product-boundary change.
