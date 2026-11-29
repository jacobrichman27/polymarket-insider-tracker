# Receipt reuse honesty fix (2026-11-27)

## Finding

Cohort export showed ~1308 `ok`/`partial` rows with null `onchain_direction`. All shared a tx with a directed sibling. Cause: FR-017 status reuse stamped sibling `receipt_status` onto other legs without per-wallet decode/locators.

## Fix

- Stop status-only receipt reuse across observations (`shared_arms.py`).
- Cache RPC receipt per tx (`CachingReceiptFetcher`); still decode each observation’s wallet/token.
- Charge enrichment RPC budget only on cache miss.

## Operator follow-up

Re-queue dishonest rows on scratch via `scripts/requeue_receipt_honesty.py`, let enrichment drain, re-export audit JSON.
