# Finish and land

This is the checklist Cursor runs when a spec, gap, or other authorized item
is finished and the work is ready to commit, push, or land. Specs own what
and why. Plans own implementation. The constitution governs. Next steps stay
on [`research-archive-roadmap.md`](research-archive-roadmap.md).

Do not start the next Spec Kit slice or research-dependent product step until
the requested landing is main-verified, when that was the agreed gate.

Start every piece of new work on a new branch from current `origin/main`.
Do not implement, edit, or commit on `main`.

## 1. Finish the item

- [ ] Spec Kit slice: implement is done, converge has run, owned
      [`gap-register`](../specs/audit/gap-register.md) entries are updated with
      actual evidence, and reviewer-owned checklist boxes are still human-owned.
- [ ] Queue item that is not a full slice: evidence receipt is written, and the
      matching roadmap row plus gap-register disposition are updated in the same
      change.
- [ ] Roadmap status, **Suggested next concrete steps**, and the work-queue row
      match the finished, paused, blocked, or superseded state.
- [ ] Domain-naming grep is clean for new identifiers:

```bash
rg -n --glob '*.py' \
  '\b(section[0-9]|Section[0-9]|rule[0-9]|Rule[0-9]|wave_[a-z0-9]+|US[0-9]+|T0[0-9]{2,}|secs[0-9]+_)\b' \
  src tests scripts
```

- [ ] Owner-style review is done. Suspicious, inconsistent, biased, leaked,
      sparsely covered, or otherwise less-than-ideal findings are raised.
      Inspection notes do not close G-047–G-052 or other open gaps.
- [ ] Unrelated concerns stay in separate PRs. Each requested quality gate and
      its underlying remediation belong together.

## 2. Verify locally

Use the checked-in lock and supported Python. On this repo the official
commands are:

Use uv 0.11.x (`>=0.11,<0.12`). uv 0.12+ fails the project pin.

```bash
uv sync --locked --all-extras --python 3.13
uv run python scripts/verify.py --profile static --json
uv run python scripts/verify.py --profile compatibility --json
uv run --env-file .env python scripts/verify.py --profile services --json
uv run --locked --group dev python -m quality.verify
```

`--json` already exists and prints one summary object. If a gate fails, rerun that
gate alone for details. Do not Read a full verification terminal file; tail it.
Pytest defaults to `-q`. While editing, run targeted tests with `-qq`; run the full
required gates once before landing. Put uv 0.11.x and `mise` on `PATH` before
`quality.verify`.

- [ ] Run the gates the change can affect. Product, schema, runtime, and
      tooling changes need the required profiles in [`AGENTS.md`](../AGENTS.md).
      Docs-only or process-only changes still need the gates hosted required
      checks will run.
- [ ] Tests and verification do not contact market, chain, or notification
      services unless that contact is explicitly authorized.
- [ ] Record what ran, what passed, and any gate that could not run, with the
      reason. A green summary is not proof; inspect the actual diff and rerun
      verification independently when a worker reported the result.
- [ ] Handoff state is **locally verified** only after those local gates pass.

## 3. Commit

- [ ] The work is on a feature branch, not `main`.
- [ ] Commit only when the user asked for a commit.
- [ ] Do not commit secrets, `.env` files, or credential-bearing URLs.
- [ ] Do not commit untracked `.cursor/rules` unless the user asked.
- [ ] Keep the commit bounded to the finished item.

## 4. Push, PR, merge

The repository owner lands work on this fork through `gh`, not the GitHub
website. Target `jacobrichman27/polymarket-insider-tracker`, not
`pselamy/...`.

- [ ] Push the feature branch to `origin`.
- [ ] Open a PR targeting this fork’s `main` with `gh pr create`.
- [ ] Wait for **Required checks** and **Relentless CI gate** at the exact
      head. Do not merge early. Apple Silicon advisory may fail; it is not
      required.
- [ ] Merge with `gh pr merge` after those checks pass.
- [ ] Fetch `origin/main`, confirm the tree match, and main-verify: static,
      compatibility, services, and `quality.verify` as appropriate.
- [ ] Report the PR URL and final `main` SHA. Do not ask the user to click
      through GitHub for routine open / wait / merge.

## 5. After a completed product update lands

A product update changes collection, storage, producers, featuring,
enrichment, labels, rematerialize, or research exports of warehouse data.
Docs, process, Git-batching, roadmap or gap registration, and an
analysis-contract freeze that does not change producers are non-product
updates.

- [ ] Product update: present coverage rates, distribution stats, unbiased
      full-row samples, and the owner review in a readable canvas, then wait.
      Do not mark the update human-validated, tick a reviewer-owned checklist,
      or start the next research-dependent product step from the agent’s own
      sample reading.
- [ ] Non-product update: no sample canvas.

## Handoff states

Name the current state honestly:

1. implemented
2. locally verified
3. PR-green
4. merged
5. main-verified
