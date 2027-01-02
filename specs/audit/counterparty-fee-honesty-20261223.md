# Counterparty and fee honesty — A-001 / A-011 / G-047 / G-065

**Logged:** 2026-12-23  
**Owners:** A-001, A-011, G-047, G-065  
**Warehouse:** `featuring_audit_scratch` (`current_database()` confirmed)  
**As-of:** 2026-12-23T18:36Z  
**Tape span:** 2026-11-27T14:44:50Z → 2026-12-18T22:29:49Z  
**Featured-code pin:** `b.v22`  
**Scratch `trade_features` pins:** mixed `b.v1`–`b.v20`  
**Live warehouse:** not used  
**Decoder on `main`:** `f087a4c` (receipt-role repair landed; scratch receipts not re-decoded)

This note records the fee / leftover-failed dive and the tape pair-assist
dive that followed the receipt-role landing. It does **not** change
producers, rematerialize scratch, close G-047–G-052, or authorize 008.
This is an intermediate inspection, so a sample canvas is not required.

## Four checks

1. **Contract.** `Data.md` names `counterparty_wallets` as wallets on the
   other side of the fill. FR-017 asked for tape fingerprint pair-assist on
   unfeatured opposite legs. `fee_usdc` is the fill fee from `OrderFilled`.
   Failed decode must clear locators, fee, and role fields. Locators are set
   when receipt is `ok` or `partial`.
2. **Census.** Featured distinct observations `n=10,788`. Tape
   `n=4,341,339`. Stored featured fees concentrate on complementary-token
   takers. Pair-assist lists match the full same-tx wallet set on 10,729
   featured rows. Unfeatured `not_attempted` counterparties: 0 /
   4,330,521.
3. **Unbiased sample.** Featured rows, `ORDER BY md5(observation_id ||
   trade_ts)`, first row per stored receipt-role stratum, plus every
   featured `failed` row and every featured fee/notional above 5%. Sampled
   receipts were re-read from public Polygon RPC and decoded with the
   landed V2 rule.
4. **Disposition.** Keep high complementary-taker dollar fees as real chain
   fees. Repair pair-assist before scratch receipt re-decode. Repair stored
   fees, failed leftovers, and exchange-only counterparties at that
   re-decode. Do not close G-047–G-052 from this note.

## Fee census

Stored featured `fee_usdc` follows the pre-repair first-match log.
Complementary-token takers kept the taker-order fee. Same-token takers kept
the first maker-order fee, usually 0. After the landed decoder, taker fees
come from the taker-order echo.

| Stored stratum | n | fee = 0 | fee > 0 | fee sum USDC | max fee |
| --- | ---: | ---: | ---: | ---: | ---: |
| `ok` / exchange taker | 2,482 | 27 | 2,455 | 236,638.39 | 8,649.81 |
| `ok` / true maker | 5,159 | 5,090 | 69 | 53.86 | 4.21 |
| `partial` / maker | 815 | 797 | 18 | 16.93 | 5.00 |
| `partial` / taker | 2,301 | 2,251 | 50 | 31.85 | 4.21 |
| `failed` | 31 | 26 | 5 | 2,372.29 | 1,269.84 |

Ten featured BUY rows have `fee_usdc / notional_usdc` above 5%, max 6.9%.
On-chain taker-order fee divided by `makerAmountFilled` matches that rate.
Those dollars are the chain fee. Polymarket `Fees.sol` defaults
`maxFeeRateBps` to 500 and skips the cap when the live rate is 0.
`getMaxFeeRate()` returned 0 on `0xe111…996b` and `0xe222…0f59` at
inspection time. `0xe333…00aa` reverted, so that third address is
unconfirmed.

All 3,116 featured `partial` rows and all 31 featured `failed` rows store a
non-null `fee_usdc`. `Data.md` currently says fee is null when receipt is
not `ok`. Locators are already allowed on `ok` / `partial`.

## Failed leftovers

All 31 featured `failed` rows still store direction, block, `log_index`,
fee, and counterparties. Maker and taker are null. Landed decode of those
receipts returns `ok` 17 / `partial` 14 / `failed` 0, with 13 makers and 18
takers. Leftover `log_index` matches the fresh locator. Thirteen of those
rows store fee 0 while the repaired taker-order fee is positive, including
908.75 and 556.77.

Unfeatured `failed` n=30 cleared locators and fees; 28 still have
counterparties because pair-assist runs after the receipt arm.

`scripts/requeue_receipt_honesty.py` resets only `ok` / `partial` rows with
null `onchain_direction`, and it leaves maker, taker, and counterparties.
That path is too narrow for the planned scratch re-decode.

## Pair-assist census

`apply_tape_pair_assist` runs after the receipt arm and replaces
`counterparty_wallets` with every other same-tx tape wallet. It ignores
`fill_fingerprint`, token, condition, and side.

| Check | Result |
| --- | ---: |
| Featured counterparties = all other same-tx wallets | 10,729 / 10,788 |
| Featured list length > 1 | 6,610 |
| Average / max counterparty count | 5.38 / 40 |
| Includes same-market complementary-token wallet | 8,615 |
| Includes a different-market wallet | 0 |
| Has a same-tx fingerprint peer | 1,547 |
| True makers, receipt `ok`/`partial` | 5,974 |
| True makers whose list is exactly the stored taker | 2,188 |
| True makers listing a same-token same-side sibling | 3,475 |
| Tape `not_attempted` rows with counterparties | 0 / 4,330,521 |
| Featured rows listing only a V2 exchange as counterparty | 11 |

Core `counterparty_in_same_cluster` uses fingerprint peers, so that Core
field is not poisoned by this overwrite. Wash stays `gated_wash`. Useful
`counterparty_wallets` copies the trades list.

Pair-assist runs only on featured enrichment work, so FR-017 unfeatured
opposite-leg tape edges are not written.

## Unbiased samples

| Stratum | observation_id | Receipt counterparties | Stored counterparties |
| --- | --- | --- | --- |
| `failed` | `ee0a80b5…c04` | `0x84cf…2f63` | Same one wallet; two-leg tx |
| `ok` / exchange taker | `92828e02…b932` | Six complementary makers | Same six makers; taker sweep matched the same-tx set |
| `ok` / true maker | `a1a90067…1b49` | Taker `0x9140…2449` | Taker plus sibling maker `0x758d…d9e` |
| `partial` / maker | `5bc7c96a…4ae` | Taker `0x0259…769e` | 35 wallets, including same-token BUY makers |
| `partial` / taker | `39dcfd86…a538` | Maker `0xa42f…5f5a` | Same one wallet; two-leg tx |

Fee re-reads: complementary taker sample stored 118.95 and the taker-order
fee is 118.95. Max-fee row `bc9d68d9…` stored 8,649.81 on a $320,363 BUY
(2.7% of on-chain cash). Failed leftover `ee0a80b5…` still decodes `ok`
maker, fee 0, log 449.

## Repair plan

Do this before scratch receipt re-decode:

1. When receipt is `ok` or `partial`, keep the decoded opposite wallets.
   Never store a V2 exchange as a counterparty.
2. Tape assist may add same-tx opposite-side or complementary-token
   wallets. It must not replace the receipt list with every same-tx wallet.
3. Write that tape edge onto unfeatured opposite/small legs without
   featuring them.
4. Keep failed-decode clearing. If tape assist later supplies
   counterparties, label that source separately from receipt counterparties.
5. Add a multi-maker tx test. A two-leg tx is not enough.
6. Broaden the receipt re-decode reset so it covers featured `failed`
   leftovers, maker/taker, fees, and counterparties.
7. Then re-decode scratch receipts with the landed V2 rule, including
   taker-order fees.

Until that repair, do not read stored `counterparty_wallets` as fill
counterparties. Do not read stored same-token taker `fee_usdc` as the
taker fee.

## Disposition

| Finding | Keep / repair / exclude / register |
| --- | --- |
| High complementary-taker dollar fees | Keep. Chain fees match stored dollars. |
| Same-token taker fees stored from the maker-order log | Repair at receipt re-decode. |
| `Data.md` fee/locator null rules vs stored `partial` / `failed` | Repair. Fee may stay on `ok` / `partial`; failed clears fee. |
| 31 featured `failed` leftovers, including fee leftovers | Repair / re-decode. |
| Pair-assist overwrite / sibling makers as counterparties | Repair. Register G-065 / A-011. |
| FR-017 unfeatured opposite legs have 0 counterparties | Repair with pair-assist. |
| 11 featured rows listing only the V2 exchange | Repair at re-decode plus pair-assist. |
| Narrow `requeue_receipt_honesty.py` reset | Repair before scratch re-decode. |
| G-047–G-052 | Remain Open. This note does not close them. |

## Next

Pair-assist repair is in this landing. Scratch rows are not rewritten.
After that repair lands, re-decode scratch receipts and reset
counterparties. A pair-assist rerun alone would keep the overwritten
`ok`/`partial` lists. Do not rematerialize `trade_features` first. Do not
specify 008 until that re-decode and the remaining research-readiness
queue land.

## Follow-up — 2026-12-24

Owner decision: paid Dune populate waits until just before the continuous
research run. 008 specify does not wait on that paid sync. Fully-enriched
identity bind was later repaired locally under `b.v26`. The current
queue lives on [`docs/research-archive-roadmap.md`](../../docs/research-archive-roadmap.md).
This note does not close G-047 or G-065.

## Follow-up — 2027-01-02

Pair-assist repair landed on `main` `c9fb029`. Current
`apply_tape_pair_assist` keeps fill counterparties. On
`featuring_audit_scratch` as of 2027-01-02, hashed featured-like rows
with counterparties cover fill legs and do not list same-side sibling
makers. 4,736 unfeatured opposite/complement legs that share a featured
transaction still have no counterparties. This follow-up does not close
G-047 or G-065. A-011 stored-row proof is still required.
