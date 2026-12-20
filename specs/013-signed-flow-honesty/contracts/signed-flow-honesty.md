# Contract: Signed-flow honesty (G-050)

**Owns**: Dual-stratum signed-flow KPI evidence + Useful λ overweight publish latch  
**Does not own**: Wash exclusions; λ→Core; G-047–G-049 / G-051 / G-052; A-007 mint/merge observation; burn-in DB

## Locked disagreement vocabularies

### Wallet-side (`DisagreementClass`)

`agree` | `complement` | `mint_merge` | `true_mismatch` | `unavailable`

Classifier inputs: `api_side`, `onchain_direction`, `receipt_status` (existing `classify_disagreement`).

### Aggressor stratum

`agree` | `disagree` | `unavailable`

Classifier inputs: convention canonical-leg signed side; receipt aggressor direction when maker/taker (or approved equivalent) is known. Missing aggressor evidence → `unavailable` only.

## Evidence pack (required before publish-latch flip)

Must include:

1. Wallet-side histogram + rates for a named disposable cohort tied to `feature_version`.
2. Aggressor-stratum counts (including `unavailable`).
3. Actual classifiable n; **shortfall note** if n &lt; provisional ~1000 (no fabricated volume).
4. **A-007** note (deferred / unobserved mint_merge).
5. **A-008** residual note (sample or unobserved/sparse)—non-blocking.
6. Proof cohort id cited for the latch.
7. At least one worked aggressor-stratum example when maker/taker evidence exists in the cohort; otherwise an honest “none observed” note.

Wallet-side alone MUST NOT authorize publish-latch flip. The evidence pack is not the Useful latch.

## Publish latch (Useful)

| Rule | Contract |
|---|---|
| Mechanism | Explicit operator/config latch keyed by `feature_version` |
| Auto from rates | Forbidden |
| Scope | Once latched for version V, any rematerialize with `ARCHIVE_FEATURE_VERSION=V` honors it; proof cohort is cited in evidence, not required as a second DB identity check |
| Env | `ARCHIVE_SIGNED_FLOW_PUBLISH_FEATURE_VERSION` — empty = unpublished; set to the active `feature_version` to latch |
| Default | Unpublished (Useful hard path must not permanently hard-code false after this slice—read the latch) |
| After latch, missing λ inputs | `signed_flow_inputs_missing` (never `ok`+null) |

`useful_lambda_overweight_ready(False)` → `gated_lambda`.  
`useful_lambda_overweight_ready(True)` → gate ready (`ok` readiness); numeric honesty still forbids `ok`+null.

## Convention canonical leg

Market-tape signed aggregates use API `side` on the fingerprint-deduped convention canonical leg. Prefer a receipt-identified taker when known, else Collection tape order. Arrival order is not aggressor truth. This slice MUST NOT redefine that convention as aggressor truth.

Clean opposite-leg pairs that do not share a strong fingerprint MAY collapse only when they are exactly two fills on the same `transaction_hash`+`token_id` and either receipt roles uniquely name those two wallets or price and size match. Stored fingerprints are not rewritten.

## Two-outcome complementary fold

Useful signed λ / imbalance and Core `price_before` fold the complementary token onto the subject token for every two-outcome market: price `1 − p`, side flipped. This includes Yes/No, Up/Down, Over/Under, and named binaries. Multi-outcome markets stay per-token. Missing trade-time outcome labels fail closed to the subject token.

## Health / readiness boundary

Signed-flow KPI degraded or unpublished MUST NOT redefine A0 tape `/ready` failure (007 Decision 11 preserved).

## Gap-register disposition

When latch flips: update G-050 notes with publish status, proof cohort, A-007 deferral, A-008 residual disposition. Do **not** mark G-047–G-049 / G-051 / G-052 Closed from this slice alone.
