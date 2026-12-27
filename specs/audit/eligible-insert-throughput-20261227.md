# Eligible insert-time throughput

**Logged:** 2026-12-27  
**Warehouse:** `featuring_audit_scratch` (`current_database()` confirmed)  
**As-of:** 2026-12-27T03:49Z  
**Featured-code pin:** `b.v26`  
**Featuring pin:** `b.v3`  
**Cutoff:** $2,000  
**Live warehouse:** `polymarket_tracker` was not used as inspection evidence.

This receipt records the repair for soak26 eligible insert-time lag. It does **not** close G-047–G-052, rematerialize scratch, start Dune,
start 008, or mark the soak human-validated.

## What changed

Soak26 featured 711 private-edge fills at $2,000 and finished insert-time
enrichment for 152 of them. Raising the cutoff to $2,500 would not have
cleared that queue: 445 of 556 leftovers were already $2,500 or larger.

The repair keeps $2,000 and changes producer timing and capacity:

- Claim at most one enrichment job per `transaction_hash` at a time.
- Take ordered same-tx row locks only when pair-assist writes counterparties.
- Serialize same-tx claims with a Postgres advisory lock, not a trade-row
  lock, so claim and completion do not invert lock order.
- While eligible insert work is behind, the reserved lower-rank slot prefers
  retry, control, and regime work over ~2-minute hydrate upgrades.
- Default and featuring-audit enrichment concurrency is 8.

## Soak28 four checks

Soak mark `2026-12-27T01:46:54Z`, wall end `2026-12-27T03:46:54Z`,
concurrency 8, dry-run featuring-audit.

1. **Contract.** Featuring still uses as-of `private_edge_possible` plus
   $2,000. Combo fills stay `regime_unknown`. Pair-assist still writes
   fill counterparties. Trade-row `info_knowability_regime` remains
   `unknown` on every soak-window eligible fill.
2. **Census.** Window n=376,139. Eligible 543. Insert-time completions 890
   (356 older + 534 soak-window eligible). Soak-window eligible insert
   status: completed 535, pending 2, running 6. Pending insert at stop: 2.
   Insert duration avg 39.9 s. Same-tx insert overlap >1 s: 0. Deadlocks: 0.
   Combo conditions 485, warmed 482. Combo fills 1,688, repair ok 1,682.
   Hydrate-upgrade completed 81, pending 1,285. Monitor drops 44,248.
3. **Unbiased sample.** First soak-window combo `ok` repairs and first
   completed eligible rows, `ORDER BY observation_id`. Combo samples keep
   repaired Yes/No and `regime_unknown`. Eligible samples join as-of
   `private_edge_possible` markets while the trade row stays `unknown`.
4. **Disposition.** Keep the throughput repair and the $2,000 cutoff.
   Hydrate backlog, funding `partial` from Transfer-log RPC failures,
   monitor drops, trade-row knowability, and 3 unwarmed combo conditions
   stay separate. Do not close G-047–G-052 from this receipt.

## Earlier smokes

A 15-minute smoke at concurrency 8 completed 155 insert jobs with one
deadlock: claim `FOR UPDATE` on a trade row inverted lock order with
pair-assist then work-item completion. After the advisory-lock change, a
second 15-minute smoke logged 0 deadlocks, 187 insert completions, and 0
same-tx insert overlaps longer than 1 second.

## Later soak28 join dive

A later full-field join dive on the same warehouse and soak window is
recorded in [`soak28-full-field-join-dive-20261227.md`](./soak28-full-field-join-dive-20261227.md).
That dive does not rewrite this throughput receipt. Owner review 2026-12-27
accepted soak28 as a development quality check. G-047–G-052 stay Open.
