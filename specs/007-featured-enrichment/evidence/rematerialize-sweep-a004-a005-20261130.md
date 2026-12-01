# A-004 / A-005 rematerialize + sweep-grain forensics (2026-11-30)

**Cohort**: disposable `featuring_audit_scratch`  
**Export rates**: [`cohort-audit-20261129T032842Z.json`](./cohort-audit-20261129T032842Z.json)  
**Machine dump**: [`rematerialize-sweep-a004-a005-20261130.json`](./rematerialize-sweep-a004-a005-20261130.json)  
**Related**: [`weak-collision-a003-20261129.md`](./weak-collision-a003-20261129.md)  
**Fingerprint version**: `b.v2`

## A-004 — Strong vs weak rematerialize

| Check | Result |
| --- | --- |
| `ok`/`partial` rows whose stored `fill_fingerprint` matches strong `(tx,token,log_index)` | **5000 / 5000** |
| `trade_features` `live_as_of` rows | 5179 |
| `trade_features` `fully_enriched` rows | **0** |
| Duplicate `live_as_of` PK rows | 0 (insert refuses overwrite) |
| Frozen `live_as_of` payload still `strength=weak` after trade gained `log_index` | **1308** |

### Interpretation

1. **Trades rematerialize honestly.** After receipt locators, `trades.fill_fingerprint` is strong and recomputes cleanly — no silent weak FP left on the fact row.
2. **FR-010 immutability holds.** Honesty `retry` work (1308 completed) updated trades but did **not** overwrite frozen `live_as_of` feature rows (`feature_version=b.v1`, payload stayed `weak`). That is correct refuse-in-place behavior.
3. **Gap (not a close at sample time):** `materialize_fully_enriched` existed but was **not** wired on the retry/requeue path (0 `fully_enriched` rows in this cohort).

### Follow-on (2026-12-01)

Code now writes idempotent `fully_enriched` when `live_as_of` is already frozen and a later ok/partial pass has `strength=strong` (`apply_observation_fingerprint`). Pre-existing completed retries on scratch still need a re-pass to populate rows; new post-locator retries get it automatically.

## A-005 — Multi-maker sweep grain

| Check | Result |
| --- | --- |
| `(tx, token)` groups in export | 3761 |
| Groups with **>1 weak key** (distinct price/size slices) | **510** |
| Those groups with every obs having `log_index` | **510 / 510** |
| Groups with distinct strong FP per observation | 215 |
| Groups where ≥2 obs share a `log_index` | 295 |
| Strong material collisions `(tx,token,log_index)` across >1 observation | **583** |
| Healthy opposite-leg weak pairs (`buy`+`sell`, n=2) | **267** |
| API `fills_in_tx` proxy (obs per wallet per tx) | mostly 1; tail 2–6 |

### Sample sweep

`0x5168f97559f10277…` — 16 observations, 15 weak keys, multiple resting prices/sizes in one tx/token (sweep grain present).

### Shared strong log (maker + taker)

Example pattern (583 cases): two API observations (BUY wallet + SELL wallet) decode to the **same** `log_index` and therefore the **same** strong fingerprint, often with different reported `size_shares`. That matches “one OrderFilled, two participant views,” not a decoder bug. Match-once aggregates must dedupe on strong fingerprint (or equivalent), never treat each observation as a distinct fill.

### Interpretation

1. **Sweep grain works as designed:** one taker × N makers at different price/size → N weak keys inside one `(tx, token)`.
2. **Opposite-leg pairing exists** (267 healthy weak pairs); same-side weak collisions remain the A-003 minority case.
3. **Strong FP is fill-grain, not observation-grain.** Shared log across maker/taker is expected; document for Core producers (G-052 / analysis gates) so λ/volume do not double-count.

## Disposition

| Item | Status |
| --- | --- |
| A-004 trades strong rematerialize | **Evidence landed** — pass on disposable cohort |
| A-004 `fully_enriched` feature rematerialize | **Code landed 2026-12-01** — path wired; scratch backfill of already-completed retries optional |
| A-005 sweep grain | **Evidence landed** — pass; note strong shared-log maker/taker dedupe |
| A-007 mint/merge | **Deferred / not blocking** (long run unobserved) |
| G-049 | Remains **Open** until A-002/A-017 + T062; A-003–A-005 evidence + fully_enriched wiring support progress |
