# Core field validation audit (010 / G-052)

**Purpose:** Prove Core values mean what Data.md says — not only that producers ran or statuses look honest.  
**Scratch only:** disposable Postgres + `--i-am-using-disposable-db` (or equivalent). Never burn-in.  
**Status:** Scheduled in [`plan.md`](../plan.md) §Core field validation audit. Append dated receipts; do not rewrite earlier rows to imply success.

**Coverage target:** Every §§1–6 Priority=`Core` matrix row gets a validation method below. Methods differ by readiness.

| Method | Meaning |
| --- | --- |
| **F** | Deterministic fixtures (exact math / null rules) |
| **R** | Disposable **recompute-vs-stored** diff (offline formula vs `trades` / `markets` / `trade_features`) |
| **S** | Status / honesty strata (null explained by arm status; no fake-ok) |
| **J** | Join / as-of check (`known_at` ≤ `trade_ts`; no latest-only leak) |
| **G** | Gate fail-closed (must stay not analysis-ready until honesty / KPI) |
| **D** | Deferred until producer ships (`not_ready` → promote into F+R when implemented) |

---

## When (execution order)

| Wave | When | What to run | Exit criteria |
| --- | --- | --- | --- |
| **V0** | Continuous in CI / every PR touching Core | Matrix exact cover (**F**); existing `test_core_*` / fingerprint fixtures | Green required; does not close G-052 |
| **V1** | **Live **R** passed 2026-12-01** (after Core `fully_enriched` backfill) | §2 single-trade **R** + FP match-once **R**; edge-case **F** expansion | Receipt: [`core-field-recompute-20261201T233529Z.json`](./core-field-recompute-20261201T233529Z.json) — 500 rows, 0 mismatches |
| **V2** | **Done 2026-12-01** (live scratch sample) | §1 locator / status **S**+**R** (receipt vs trade columns); §1+§3 markets join **J** sample | Receipt: [`core-v2-join-honesty-20261201T234824Z.json`](./core-v2-join-honesty-20261201T234824Z.json) — 0 locator violations, 0 join leaks, 0 gamma mismatches |
| **V3** | After next 010 producer wave lands §§3/5/6 derived Core | Promote those rows from **D** → **F**+**R**; recompute spot-check | Matrix `ready` + fixture + disposable receipt |
| **V4** | After 007 **A-013 / A-014** (or 010 equivalent honesty) | §4 + funding-cluster Core **G** then **R** under dualism strata | Still gated until honesty; then stratified recompute |
| **V5** | After G-050 KPI publish | λ overweight **G** only (no Core λ rows today); convention-leg **R** if any signed Core later | Do not treat Useful kyle as Core |

G-052 Closed requires matrix ready-or-two-gates **and** V1–V3 complete for every non-gated `ready` producer (V4/V5 remain locked gates with **G** evidence).

---

## Field coverage by family

### A. §1 tape facts already on `trades` (inherited a0) — V0 **F** + V2 **R** sample

| Fields | Check |
| --- | --- |
| `observation_id`, `transaction_hash`, `trade_ts`, `proxy_wallet`, `condition_id`/`token_id`/`outcome`/`outcome_index`, `side`, `price`, `size_shares`/`notional_usdc`, `source`, `raw_row_json`, `exchange_version`, outcome-repair trio | Spot-check: stored columns match admitted API row (or documented repair). Sample N≥100 featured + N≥100 non-featured. Flag canonicalization drift (price/size). |

### B. §1 receipt / locator Core — V2 **S**+**R**

| Fields | Check |
| --- | --- |
| `receipt_status`, `log_index`/`block_number`, `onchain_direction` | Re-decode sample receipts; compare to trade columns. **Require:** status `ok`/`partial` ⇒ locators/direction present per decode rules; `pending`/`failed`/`skipped_budget` ⇒ Core locator values empty (honesty helpers). Cross-link 007 A-001 forensics; do not re-open mint/merge hunt as a blocker. |
| `gamma_enrichment_status` | Matches markets arm outcome; `failed` when no trade-time markets row. |

### C. §1+§3 markets join Core (a1) — V2 **J**

| Fields | Check |
| --- | --- |
| `title`/`slug`/`event_slug`; §3 question/description/resolution_source; event/siblings; tags; category (+ source/slug); series; knowability template/regime/label/confidence/model; UMA status; `market_created_at`/`end_date` | Join `markets` with `known_at` ≤ `trade_ts`. Diff vs latest-only join on a sample; any newer-only leak is a fail. |

### D. §2 single-trade Core (materialized) — V0 **F** + **V1 R** (priority)

| Fields | Offline recompute | Edge cases that must appear in **F** and be counted in **R** |
| --- | --- | --- |
| `bet_outcome_prob` | price when exposure increases; else null | SELL / non-increasing exposure; inventory miss labeled |
| `payoff_multiple` | 1/prob when prob set | price 0 → null; never Inf |
| `max_profit_usdc` | shares × (1 − price) when prob set | price 1 → 0 profit; null when prob null |
| `size_vs_market_median_24h` | notional / median of prior-24h FP-once notionals | empty window → null; single prior; many legs same FP count once |
| `size_vs_volume_24h` | notional / sum FP-once prior-24h notionals | zero volume → null; **reject** wash-cleaned base; maker+taker pair once |
| `secs_to_deadline` | end_date − trade_ts from as-of `markets.raw_market_json.endDate` | missing end_date → null; end before trade → negative allowed (observed); `b.v2` rematerialize 2026-12-01 — live **R** 500/0 ([`core-field-recompute-20261202T000931Z.json`](./core-field-recompute-20261202T000931Z.json)); legacy `b.v1` may stay null |

**V1 procedure:** export featured `trade_features` rows with `payload.core`; recompute from admitted `trades` (+ markets end_date when available); write mismatch table (field, rate, examples). Latch required.

### E. §3–§6 derived Core — V3 wave A then remaining waves

| Section | Fields | Status |
| --- | --- | --- |
| market-context wave | `could_outcome_be_knowable`, `is_deadline_contract`, `proposal_pending`, `price_before` (1m/1h/24h), `price_drift_1h`, `volume_24h_rebuilt`/`volume_1h_rebuilt` | **F** in `test_market_context_core.py`; live **R** under `b.v3` ([`core-field-recompute-20261202T001525Z.json`](./core-field-recompute-20261202T001525Z.json) 500/0) |
| §3 deferred | `outcome_rank_in_event` | still **D** / `not_ready` |
| §5 | `avg_entry_price`, `fills_in_market_so_far`, `wallet_entry_rank` | still **D**; wallet path uses every leg; market ranks use FP-once where Data.md says match grain |
| §6 | cluster + burst Core set (non-gated) | still **D**; Cluster IDs stable; burst windows; originator rules; no double-count shared FP |

### F. Wallet / funding Core (`gated_wallet_funding`) — V4 **G** then **R**

All §4 Core rows + `wallet_history_complete`/`archive_start_at` + §6 `wallets_same_first_funder` / `funder_fanout` / funding cluster.  

**Until A-013/A-014 (or 010 equivalent):** only **G** — readiness false; draft values must not flip matrix to `ready`.  
**After honesty:** stratified **R** (hydrate status × lifetime vs archive path); funding exactness / miss-top-up rates.

### G. λ / signed overweight — V5 **G**

No §§1–6 Core λ rows today. Keep **G** on `lambda_overweight_ready`. If a Core signed field is added later, add convention-leg **R** (API `side` after match-once).

---

## Edge-case / stress strata (apply in V1–V3)

Always report rates (not only means) on disposable cohort:

1. Shared strong FP maker+taker pairs  
2. Weak-only fingerprints (must not enter primary Core match-once without sensitivity label)  
3. `receipt_status` ∈ {pending, failed, skipped_budget, ok, partial}  
4. Empty vs thin vs dense 24h market windows  
5. Missing markets `end_date` / missing trade-time markets snapshot  
6. Featured vs non-featured legs (denominators still full admitted tape)  
7. Binary vs multi-outcome / neg-risk if present in scratch  
8. `live_as_of` vs `fully_enriched` payload Core agreement / expected divergence after locators  

---

## Scripts / fixtures to add (implementation follow-on)

| Deliverable | Wave | Role |
| --- | --- | --- |
| Expand `test_core_snapshots.py` edge table | V0/V1 | **F** for §2 edges — **done** (SELL / price 0 / price 1 / empty+shared FP / wash) |
| `scripts/core_field_recompute_spotcheck.py` (+ latch) | **V1** | **R** for §2 + FP-once denominators — **done** (live 500/0) |
| `scripts/core_backfill_fully_enriched.py` (+ latch) | **V1** | Scratch rematerialize: pre-Core immutable `live_as_of` → insert `fully_enriched` with Core |
| `scripts/core_v2_join_honesty_spotcheck.py` (+ latch) | **V2** | Receipt locator honesty + markets as-of vs latest leak + tape identity sample — **done** |
| Per-producer **F**+**R** when §§3/5/6 ship | V3 | promote **D** → validated `ready` |
| Reuse / mirror 007 A-013/A-014 receipts | V4 | unlock funding **R** |

Existing: `scripts/core_fp_dedupe_spotcheck.py` (dry latch) — keep; V1 should supersede with full recompute.

---

## Explicit non-goals

- Using burn-in / application DB as scratch  
- Closing G-047–G-051 from this audit alone  
- Treating Useful fields as Core  
- Claiming G-052 Closed while any non-gated Core row lacks **F**+(**R** or inherited a0/a1 proof with sample **R**)  
- Full 007 cohort re-audit of every arm (link 007 evidence; only re-run where Core values depend on new producers)
