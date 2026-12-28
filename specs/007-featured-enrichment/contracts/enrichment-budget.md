# Contract: Enrichment Budget and Arms

**Feature**: `007-featured-enrichment`  
**Owns**: FR-003–FR-006, FR-017

## Non-blocking

Enrichment runs asynchronously. Injected slowness MUST NOT stall Archive insert or poller emission.

## Arm order (highest value first)

1. Markets / Gamma (`gamma_enrichment_status`)
2. Receipt decode (`receipt_status`, locators, `onchain_direction`, counterparties when applicable)
3. Transfer-log funding on miss/top-up (`funding_lookup_status`)
4. Lifetime hydrate on miss (`wallet_hydrate_status`)

Reuse external results when a prior version already satisfies the arm; still record this pass’s status.

## Caps (provisional — revise after ops data)

| Cap | Starting point |
| --- | --- |
| Wall clock per attempt | ~60s (queue may retry while `pending`) |
| Polygon RPC calls | 64 per featured trade attempt (`enrichment_budget_version=b.v3`; was 8 under `b.v1`) |
| Hydrate Data API | ~10 pages or ~15s, whichever first |

The hydrate walk checks the hydrate and wall time caps between pages and stops as `partial` when either is spent.

Every funding `eth_getLogs` and deposit receipt request, including retries, is charged to the RPC cap. When the cap is above 12, the log walk keeps 3 calls back for the funding route and deposit clocks.

The default cap covers the receipt, the wallet creation search (about 27 calls), the 80,000-block funding walk (9), inflow checks, follow-ups, and retries. The 250,000-block soak lookback uses 128 calls under `b.v4`.

Record `enrichment_budget_version` whenever caps change. Cheap local work is not charged to RPC cap.

## Degrade order (over budget)

1. Skip/defer hydrate → `skipped_budget` / `pending`
2. Skip Transfer logs if prior funding exists; else `skipped_budget`
3. Skip receipt only as last resort → `receipt_status=skipped_budget`
4. Do **not** skip markets/Gamma for featured rows; on failure set `failed` and continue

## Status honesty

Null enriched fields are allowed only when status explains them (`not_attempted`, `pending`, `ok`, `partial`, `failed`, `skipped_budget`, `miss`, …).

## Claim order

Pending work is claimed in one fixed order: `insert_time` (eligible first), `regime_upgrade`, `retry`, `classifier_control`, `hydrate_upgrade`. Oldest-first applies within each group.

- At most one `hydrate_upgrade` runs at a time.
- The reserved worker and the overdue share go to the least recently served lower group.
- Pending jobs that no longer qualify are abandoned with a `retired_*` reason.

## FR-017 hybrid reuse

- Featuring eligibility: per observation.
- Receipt arm: **RPC once per `transaction_hash`** (cached); **decode per observation** (wallet/token → `onchain_direction` / locators). Do **not** status-stamp sibling `ok`/`partial` onto other legs without per-leg fields (live cohort finding 2026-11-27; fix + forensics 2026-11-28).
- Funding / hydrate: once per proxy/wallet grain. Hydrate reuse stamps the covering wallet status for this fill, not an unordered sibling trade stamp. Do not copy a sibling `partial` or `skipped_budget` over a covering `hit`. A covering truncated partial is reused by later fills; only the `hydrate_upgrade` trigger walks it again. Hit rows missing `lifetime_is_first_trade` still block reuse. Funding reuse is recomputed after receipt decoding supplies the fill block. After an incomplete funding scan, that wallet is not rescanned for 30 minutes.
- Unfeatured opposite/small legs: counterparties via tape pair-assist without requiring featuring. Keep decoded opposite wallets when receipt is `ok`/`partial`. Tape assist may add same-tx opposite-side or complementary-token legs, and must not replace that list with every other same-tx wallet. Never store a V2 exchange as a counterparty.
