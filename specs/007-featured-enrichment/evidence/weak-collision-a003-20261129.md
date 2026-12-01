# A-003 weak-fingerprint collision forensics (2026-11-29)

**Cohort**: disposable `featuring_audit_scratch`  
**Export rates**: [`cohort-audit-20261129T032842Z.json`](./cohort-audit-20261129T032842Z.json)  
**Machine dump**: [`weak-collision-a003-20261129.json`](./weak-collision-a003-20261129.json)  
**Fingerprint version**: `b.v2`

## Automated rates

| Metric | Value |
| --- | --- |
| Weak keys in export slice | 4697 |
| Suspect keys (`assess_weak_collision`) | 26 |
| Suspect rate | **0.55%** |
| Suspects with every row rematerialized (`log_index` present) | **26 / 26** |
| Suspects with distinct strong FP per observation | **26 / 26** |
| Max observations on one weak key | 5 |

## Taxonomy of the 26 suspects

| Kind | Count | What it is |
| --- | --- | --- |
| `same_side_two_wallets` | 21 | Exactly two observations, same API side, two distinct wallets, same tx/token/price/size |
| `distinct_strong_same_weak` | 5 | 3–5 observations, same side, distinct wallets, same weak material |

No fee/rounding under-merge of a **single** fill was observed: every suspect already had distinct `log_index` values and distinct stored strong fingerprints. Weak collision here is the **expected** multi-maker same-slice-price/size case (round lots 80 / 100 / 200 / 300), not a decoder or rematerialize failure.

Healthy opposite-leg pairs (`observation_count == 2` and `same_side_max == 1`) correctly stay **outside** the suspect set.

## Sampled txs (deep)

### Multi-maker same level (n=5)

`0x6811f6262a470f044b592c33ef8a240c64acb88d12725f7363e4c550c70eb106`

- Weak material: price `0.959`, size `80` (five SELL wallets)
- Logs: 481, 483, 485, 487, 489 — five distinct strong FPs, all `receipt_status=ok`, `onchain_direction=sell`
- Interpretation: one taker sweep hitting five makers at the same resting size/price; weak key collides by design (no `side`/`proxy_wallet` in key)

### Multi-maker same level (n=4 BUY)

`0x3951a5609e7f443a4fbbf2f26f2173b15c6ca9967aa97c559281022d2deab4bc`

- price `0.977`, size `80`; logs 192, 194, 196, 202; four wallets; all agree buy

### Same-side pair (n=2)

`0xb94b7d69308efdd5f70901b6cd76788eb0af2db80773d8718ed0f1d76c1bc83d`

- Two BUY wallets at `0.832` / `80`; logs 611 vs 614; distinct strong FPs

Full row dumps for eight prioritized samples are in the JSON `deep_samples` array.

## Interpretation

1. **A-003 KPI is firing for the right reason**: multi-maker (or multi-wallet) fills that share tx/token/canonical price/size. Rate is low (~0.55% of weak keys in this directed export).
2. **Strong rematerialize (A-004 adjacent) holds on every suspect**: locators split the weak collision into distinct Core-ready strong fingerprints. Do **not** bump `ARCHIVE_FINGERPRINT_VERSION` from this sample.
3. **Do not treat suspects as Core truth before strong lock**: keep using `assess_weak_collision` as a monitoring signal only (contract §fingerprint-and-order).
4. **Residual risk**: if a future cohort shows same weak key + **shared** `log_index` / identical strong FP across wallets, that would be under-merge / aliasing — not seen here.

## Disposition

| Item | Status |
| --- | --- |
| A-003 sample + rate | **Evidence landed** for this disposable cohort |
| A-002 canonicalization | Unchanged; no version bump |
| G-049 | Remains **Open** until broader backlog + T062; this receipt supports “collision KPI works + rematerialize honest” |
| Next audit pressure | A-007 mint/merge still unobserved; A-006 aggressor-gate publish still deferred |
