# Research data quality review

This is the standing review contract for research-archive data, producers, and
analysis results. Sequence and next steps remain on
[`research-archive-roadmap.md`](research-archive-roadmap.md). Normative field
rules remain in [`Data.md`](../Data.md). Honest flags and collection KPIs remain
in [`collection-honesty-monitoring.md`](collection-honesty-monitoring.md). Owned
dispositions remain in [`specs/audit/gap-register.md`](../specs/audit/gap-register.md). Dated receipts live in [`specs/audit/gap-register-open-receipts.md`](../specs/audit/gap-register-open-receipts.md). Duplicate checks use [`specs/audit/open-gap-index.md`](../specs/audit/open-gap-index.md). Search `Data.md` for the fields involved. Enrichment decisions live in [`data-enrichment-decisions.md`](data-enrichment-decisions.md).

A green test, a finished Spec Kit task, or a sampled story is not by itself
research-ready evidence.

## Goal

Keep the warehouse and every implementation step honest enough for later
insider-likelihood research. Detection language stays investigation evidence,
not proof of wrongdoing.

## Owner review

Work this project as the owner, not as a reporter of the last successful query.

- Inspect how the data and results actually look before explaining them.
- Do not assume a field, join, status, or coverage rate is correct because the
writer, spec, or earlier slice said it should be.
- Compare the row, the join, and the census to `Data.md` and to the question
the research would later ask.
- If anything looks suspicious, inconsistent, sparsely covered, biased, leaked,
or otherwise less than ideal for the goal, raise it in the same response.
Register a new or existing G/A/S owner when the finding is durable.
- Name the warehouse, pin, cohort, and sampling rule used. Do not treat live
`polymarket_tracker` and scratch `featuring_audit_scratch` as interchangeable.

## Four checks

Run these whenever data is produced, rematerialized, sampled, or used to judge a
step:

1. **Contract.** Did producers follow `Data.md`, slice contracts, and the frozen
analysis rules in [`research-analysis-contract.md`](research-analysis-contract.md)?
Receipt roles, knowability, order-as-of clocks, outcome
repair, funding exactness, leakage, and `live_as_of` vs `fully_enriched` are
contract questions, not sample anecdotes.
2. **Census.** Report coverage rates, status mixes, and distribution stats for
the cohort that the work actually touched: eligible rows, version pins,
receipt-role coverage, hydrate/funding exactness, owner coverage, clock
regime, price extremes, repaired vs raw outcomes, prior-print availability,
and any field the step claimed to fill.
3. **Unbiased sample.** Pull rows that represent the work just done. Stratify
across the statuses and regimes that matter for that step. Do not reuse a
newest, receipt-ok, maker-only, or otherwise convenient sample as proof.
Show the values a researcher would join, not a cleaned summary that hides
the raw fields.
4. **Disposition.** Each finding is keep, repair, exclude, or register. Do not
silently reinterpret a suspicious row as fine. Inspection notes do not close
G-047–G-052 or other open gaps.

## Human validation after a landed product update

Unbiased row samples and the owner review are required after a completed
product update lands. They are not required for the intermediate steps used
to get there, and they are not required for non-product updates.

A product update changes collection, storage, producers, featuring,
enrichment, labels, rematerialize, or research exports of warehouse data.
It has landed when that change is complete on this fork's `main`, or, for a
warehouse rematerialize, when the rematerialize has finished on the named
warehouse.

Intermediate steps include specify, clarify, plan, tasks, partial
implementation, and local verification before the product update is complete
and landed. Non-product updates include docs, process, Git-batching,
roadmap or gap registration, and an analysis-contract freeze that does not
change producers.

After a completed product update lands, present a human packet:

- High-level metrics: coverage rates and distribution stats for the cohort and
fields the update touched, with the warehouse, pin, and as-of time named.
- Unbiased samples: a small set of full rows, including the joins needed to
judge the update, drawn without convenience bias.
- The agent's owner review summary: what looks correct, what looks suspicious
or wrong, and what is less than ideal for the research goal.

Show that packet in a readable canvas. The owner then inspects the canvas.
The agent may not mark the update human-validated, tick a reviewer-owned
checklist, or start the next research-dependent product step on the agent's
own sample reading.

Owner-style review still applies during intermediate and non-product work:
inspect results, do not assume, and raise anything suspicious or less than
ideal. That ongoing review does not by itself require the sample canvas.

## Cadence

- After a completed product update lands: human packet above, shown in a
canvas.
- Intermediate steps and non-product updates: no sample canvas.
- After rematerialize or a pin change that has completed: full census plus
stratified samples on the canvas.
- Before treating a cohort as analysis-ready: contract, census, unbiased
sample, and open-gap review together.

## What this does not do

- It does not replace Spec Kit verification, Relentless CI, or live/scratch
isolation rules.
- It does not authorize 008, rematerialize, continuous collection, or
insider-likelihood modeling by itself.
- It does not publish the signed-flow latch.
