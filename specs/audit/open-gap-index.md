# Open gap index

One line per open gap, for duplicate and contradiction checks. Current bars stay in [`gap-register.md`](gap-register.md). Dated receipts live in [`gap-register-open-receipts.md`](gap-register-open-receipts.md). Closed history is in [`gap-register-closed.md`](gap-register-closed.md).

| ID | Severity | Layer | Observed gap | Status |
| --- | --- | --- | --- | --- |
| G-022 | High | Detection dataflow | Market daily volume is cached, but the live pipeline does not pass it into size analysis; real volume impact is therefore always zero and... | Open |
| G-023 | High | Signal semantics | README promises wallet age under 48 hours, but for nonzero nonces the Polygon client cannot discover the first transaction without an ind... | Open |
| G-024 | High | Scoring contract | README and the tracked skill document a default threshold of 0.6; runtime and changelog use 0.80. | Open |
| G-025 | High | Scoring contract | The 3+ signal bonus is unreachable because the live signal bundle counts at most fresh-wallet and size-anomaly signals; niche only contri... | Open |
| G-026 | High | Capability wiring | `SniperDetector` has isolated tests but is not instantiated by the pipeline; “ML + heuristics” presents it as operational. | Open |
| G-027 | High | Capability wiring | Funding chains are traced and stored only after a fresh-wallet signal; funding suspiciousness is absent from scoring, persisted risk inpu... | Open |
| G-028 | Medium | Research claims | Changelog describes stored assessments as ground truth for future backtests and implies backtest scripts, but no backtest workflow exists... | Deferred |
| G-047 | High | Featuring / enrichment | Admitted tape has no featuring gate, enrichment budget, or per-arm statuses; expensive receipt/funding/hydrate work is undefined and can ... | Open |
| G-048 | High | Regime-upgrade backfill | Insert-time-only featuring under async knowability permanently starves early large fills when regime later becomes `private_edge_possible`. | Open |
| G-049 | High | Fingerprint / order-as-of | Match-once market aggregates and rule-6 ranks lack locked `fingerprint_version` and `live_as_of` vs `fully_enriched` contracts. | Open |
| G-051 | Medium | Wallet-history dualism | Lifetime hydrate and archive-path wallet features can be silently hybridized without `wallet_hydrate_status` stratification. | Open |
| G-052 | High | Core field delivery | Data.md §§1–6 Priority=`Core` convenience / enrichment fields lack a hard Spec Kit acceptance owner. Slice 007 FR-013 left `trade_feature... | Open |
| G-054 | Medium | Collection honesty monitoring | Plausible collection red flags (gaps, enrichment arms, funding exactness, FP collision, signed-flow publish, `data_complete` rate) lacked... | Partial / Open |
| G-055 | Medium | Funding token label | Data.md Useful `first_funding_token` (USDC.e / native USDC / pUSD) was never written by transfer_logs proofs (0 labeled rows on scratch a... | Open |
| G-059 | High | Scratch rematerialize | Scratch `trade_features` still stores mixed `b.v1`–`b.v28` while current featured code is `b.v30`. Mixed pins make Core/Useful research u... | Open |
| G-060 | High | Phase C labels / schedule fidelity | Delayed `trade_labels` / `market_resolutions` and `label_schedule_*` catch-up are still unimplemented. Primary win/loss and +1h/+24h foll... | Open |
| G-061 | Medium | Cold-start burn-in | Windowed Core features (24h/7d denominators, λ, burst, ranks) can be treated as analysis-ready before the versioned burn-in horizon. `arc... | Open |
| G-062 | High | Live warehouse / continuous collection | Live `polymarket_tracker` is not the current inspection warehouse: it still lacks featured rows and current archive columns. Gap-free alw... | Open |
| G-063 | Medium | Insider-likelihood research | Insider-likelihood research has no version-pinned, role-balanced, price-stratified, clock-stratified, labeled cohort yet. Current scratch... | Open / gated |
| G-064 | Medium | Phase D retention | Hot-to-warm compaction and durable export policy are still unbuilt. Primary retains provisional capacity only. | Open |
| G-065 | High | Counterparty pair-assist honesty | `apply_tape_pair_assist` replaces decoded fill counterparties with every other same-tx tape wallet. Stored featured lists then mix siblin... | Open |
| G-067 | High | Durable `neg_risk` copy | `Data.md` prefers a durable `trades.neg_risk` copy. The archive writer stores `None`, the public trade payload has no `negRisk` key, and ... | Open |
| G-068 | High | Combo as-of market lag | Combo metadata is warmed after admit. Most soak combo fills have no `markets` row with `known_at <= trade_ts`; the first combo market usu... | Open |
| G-069 | High | Hydrate covering horizon | Only a completed hydrate `hit` writes `event_horizon_at`. Null-horizon wallet rows fall back to `last_trade_ts`, or cover every fill when... | Open |
| G-070 | High | Funding covering clocks | `funding_covers_fill` covers every fill when deposit clocks are missing. Miss, pending, truncated empty partial, and many older hits stor... | Open |
| G-071 | High | Later-fill lifetime rebuild | A covering hydrate hit whose horizon is before the fill is copied as that fill's lifetime. Later archive fills are not added, distinct ma... | Open |
| G-072 | High | Covering-row order | `wallet_as_of_trade` keeps the latest `known_at` covering row. A later walk of an older fill can hide a covering hit closer to this fill.... | Open |
| G-073 | Medium | Funding top-up refresh | A completed funding hit is reused on later fills, so `last_deposit_at` stays frozen at the earlier scan. | Open |
| G-074 | High | Repeated wallet hydrate | Every later fill of a truncated partial wallet walks its history again and queues another upgrade. Soak29 wrote 1,452 partial rows for 19... | Open |
| G-075 | High | Enrichment claim order | Claim order changes with insert pressure, and idle workers take the oldest hydrate upgrades. Soak29 started 0 / 63 soak-window `regime_up... | Open |
| G-076 | High | Funding scan reliability | All 5,438 funding rows since 2026-12-25 are truncated partials from a failing fallback log RPC. Before the outage, 8 of 2,383 rows were h... | Open |
| G-077 | High | Closed-position profit honesty | Hydrate `realized_pnl_sum` and Useful `lifetime_realized_pnl` add exited `CLOSED` `realized_pnl` only. Still-held resolved positions stay... | Open |
| G-078 | Medium | Monitor funding store | Monitor `funding_transfers` rows are not usable funding evidence. Warehouse clocks are collection time, amounts are raw token units, ever... | Open |
| G-079 | High | Unknown-market reclassify | Current-policy market reuse keeps the first `unknown` write forever. On `featuring_audit_scratch` as of 2026-12-28 17:18 UTC, 4,510 marke... | Open |
| G-080 | Medium | Monitor Gamma volume crawl | The monitor `/markets` list crawl still pages by offset. Live Gamma now returns HTTP 422 past offset about 2,100 and asks for `/markets/k... | Open |
| G-081 | Medium | Truncated ordinary condition lookup | Ordinary tape ids that are 64 characters and not combo ids warm from `/v2/tokens`, store `canonical_condition_id`, keep the truncated tap... | Open |
