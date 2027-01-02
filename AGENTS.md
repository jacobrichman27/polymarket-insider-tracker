# Repository Agent Guidance

The [constitution](.specify/memory/constitution.md) governs; specs own what/why;
plans own implementation. This file is an entry point to those authorities, not a
replacement for them. Before changing the repository, read the active slice's
spec, plan, and tasks when that slice is in scope. Open only the owned
[`gap-register`](specs/audit/gap-register.md) entries for the current item; do
not load the full register, `Data.md`, or the roadmap unless the task needs them.

## Context and token use

Use one session per queue item. Start implementation work in a fresh session.
Do not open a continuation prompt that says to read `Data.md`, the full gap
register, and the full roadmap first.

Name the exact context in the prompt. Example: work on G-071; read only its gap
row, its roadmap row, and the active slice's spec, plan, and tasks; search
`Data.md` for the fields involved; do not open evidence folders unless a claim
needs checking.

Always-applied Cursor rules and this file are already in context. Do not re-read
them unless the file changed. Read
[`docs/research-data-quality-review.md`](docs/research-data-quality-review.md)
when judging data or writing a packet. Read the canvas skill once in a session
before the first canvas.

Look up one gap row with `grep '^| G-071 ' specs/audit/gap-register.md`. If the
live file has no match, search [`specs/audit/gap-register-closed.md`](specs/audit/gap-register-closed.md).
Dated receipts for open rows live in
[`specs/audit/gap-register-open-receipts.md`](specs/audit/gap-register-open-receipts.md).
Open that file only when a dated claim needs checking. Slice map, deferrals, and
the 2026-09-06 audit notes live in
[`specs/audit/gap-register-history.md`](specs/audit/gap-register-history.md).
The 2026-09-06 audit baseline lives in
[`specs/audit/gap-register-audit-baseline.md`](specs/audit/gap-register-audit-baseline.md).
For duplicate or contradiction checks, read
[`specs/audit/open-gap-index.md`](specs/audit/open-gap-index.md) instead of the
full register. Look up one roadmap queue ID with
`grep '^| hydrate-later-fill-lifetime ' docs/research-archive-roadmap.md`, then
read the matching suggested next step. Finished queue rows, unfinished queue
receipts, and landed Spec Kit sequencing live in
[`docs/research-archive-roadmap-archive.md`](docs/research-archive-roadmap-archive.md).

Search `Data.md` for field tables. Foundation-gap contracts live in
[`docs/data-foundation-gap.md`](docs/data-foundation-gap.md). Storage,
knowability, featuring, and retention live in
[`docs/data-storage-architecture.md`](docs/data-storage-architecture.md).
Enrichment decisions and open collection checks live in
[`docs/data-enrichment-decisions.md`](docs/data-enrichment-decisions.md).
Relentless CI enrollment history lives in
[`docs/relentless-ci-adoption-log.md`](docs/relentless-ci-adoption-log.md).
Dated analysis-contract follow-ups live in
[`docs/research-analysis-contract-archive.md`](docs/research-analysis-contract-archive.md).
Open a dated `specs/audit/` evidence note only when a current claim depends on
it.

When a gap closes, move the unchanged row to the closed archive and update the
open-gap index. When a queue row finishes, move the unchanged row to the roadmap
archive and keep the live status paragraph to a few lines.

## Scope and safe effects

- This is read-only research and monitoring, not trading execution or advice.
  Detection signals are evidence for investigation, not proof of wrongdoing.
- Preserve public APIs, CLI/configuration, schemas, thresholds, and behavior unless
  an approved specification explicitly authorizes a change and migration path.
- Supported ingestion is near-real-time polling of the documented anonymous public trades
  query with all-participant coverage by default, a 5-second cadence (about 1% of the
  published limit), a durable complete-through boundary in Redis, and a visible
  `possible-data-loss` state plus durable loss events when a page cannot be proven. The
  10-minute recovery horizon is a retention and loss-detection bound, not a completeness
  guarantee. `POLYMARKET_WS_URL` is in a deprecation window: warned, never used, never
  reinterpreted. No Polymarket credential is required or sent to the trades endpoint.
- Tests and verification must not accidentally contact market, chain, or notification
  services. Real Discord/Telegram delivery requires explicit authorization. Dry runs
  must neither deliver nor poison later real-delivery deduplication state.
  The dry-run dedup-ordering gap G-018 is closed by slice 003 (see
  `specs/audit/gap-register.md`): FR-009 dry-run safety holds because
  `AlertDispatcher.dispatch` returns before any delivery-state write, proven by the
  channel-scoped tests (`tests/alerter/test_deduplication.py`,
  `tests/integration/test_end_to_end.py`) and retained in
  `specs/003-safe-observable-operation/evidence/verification.md`. Do not treat a dry
  run alone as evidence that shared delivery state is isolated — cite the gap-register
  entry and the channel-scoped tests.
- Preserve durable research assessments. Persistence failures must be observable
  without blocking an otherwise authorized alert attempt.
- Never log secrets or credential-bearing URLs. Exercise migration downgrades only
  in disposable databases, never in the configured application database.

## Spec Kit and change ownership

Follow the applicable sequence: specify → clarify → plan → reviewer-owned domain
requirements-quality checklists → tasks → analyze → human validation → implement
→ converge. Record existing approval honestly; new scope needs its own validation.

Explicitly activate the intended feature before every per-slice command. For
slice 002, from the repository root (choose the actual slice, not this example blindly):

```bash
SPECIFY_FEATURE_DIRECTORY=specs/002-reproducible-runtime .specify/scripts/bash/check-prerequisites.sh --json --require-tasks --include-tasks
```

Do not let ignored local pointer state silently choose a slice. The built-in
`checklists/requirements.md` is author-owned; domain requirements-quality checklists
are human-reviewer-owned. Agents must not mark human criteria satisfied. On this fork,
the repository owner (or a human reviewer they designate) owns those `[x]` decisions
and other living governance approvals in the constitution—not the upstream author.
Historical evidence that names Patrick remains a factual record of past approvals.

## Research data quality and human validation

Follow the always-applied Cursor rule `.cursor/rules/research-data-quality.mdc`
and [`docs/research-data-quality-review.md`](docs/research-data-quality-review.md).
[`Data.md`](Data.md) is the field and collection north star;
[`docs/research-archive-roadmap.md`](docs/research-archive-roadmap.md) is the
next-step authority. Update the roadmap in the same change when queued work
finishes or a new next-step item is found.

Update owned tasks and gaps with actual evidence. Append corrections and verification
receipts rather than rewriting historical results to imply earlier success. Keep
unrelated concerns in separate PRs; each requested quality gate and its underlying
remediation belong together. Preserve user changes and use one writer per worktree.

## Navigation and maintainable code

Use CodeGraph before broad source searches only when `.codegraph/` already exists
or the `codegraph` command is on `PATH`. This checkout does not initialize
CodeGraph by default. If it is unavailable, state that briefly and use `rg`.
Keep `.codegraph/` in local Git `info/exclude`, not tracked state.

Prefer cohesive small functions, explicit typed boundaries, early returns, and
named domain operations. Use tables or polymorphism when they clarify real variants;
do not trade readable branches for indirection just to lower an analyzer score.
Preserve evaluation order, transactions, retries, cancellation, and error behavior.
Start behavior changes with failing regression evidence when practical; otherwise
record why and the equivalent reproducible check in the plan.

Use established libraries before rebuilding protocols. Do not reintroduce copied
tool-specific skill trees such as `.claude/skills`. Preserve the managed
`.agents/skills/speckit-*` integration; shared project guidance belongs here and in
owned specs, not duplicated global instruction payloads.

## Test doubles and behavioral coverage

Prefer real value objects and lightweight working fakes. Reusable fakes need shared
contract tests against real implementations for exercised behavior. Keep real local
database and transport tests where they provide stronger evidence.

`unittest.mock` and generic mock frameworks are prohibited. The AST policy scans
tests and root `conftest.py`, including aliases and literal dynamic imports.
Follow the [test-quality contract](specs/002-reproducible-runtime/contracts/test-quality.md)
for shared Redis contracts and narrow lifecycle/failure-injection exceptions.

Do not replace mocks with a homemade mock framework: no dynamic attribute trees,
generic return-value/side-effect DSL, or call-assertion framework. Assert resulting
state, payloads, returned results, and failures. Delivery/retry counts are appropriate
when the interaction itself is the external contract. `pytest.monkeypatch` remains
appropriate for environment isolation and narrow boundary/failure injection. A
functional HTTP transport remains a fake despite an upstream “Mock” name.

Preserve applicable ingest → enrich → detect/score → persist → deliver/suppress
coverage, including failure, retry, deduplication, restart, and degraded dependencies.
Test counts and line coverage alone are not completion evidence. Redis fakes do not
replace real Redis parity, and SQLite does not establish PostgreSQL driver/migration
correctness. These are acceptance requirements, not claims that every existing test
already meets them; consult the active slice's tasks and evidence.

## Required verification

Use the checked-in lock and supported Python 3.11–3.13. This repo requires uv
`>=0.11,<0.12` (`mise.toml` pins 0.11.26). uv 0.12+ fails the project pin. If
`uv --version` is 0.12 or newer, run the pinned 0.11.x tool (`mise exec -- uv …`
when mise is installed, or another 0.11.x install) instead of the Homebrew 0.12
binary. Put uv 0.11.x and `mise` on `PATH` before `quality.verify`; the security
scanners call `mise`. Black is the formatter (100 columns); Ruff owns lint/import rules. The
independent strict type gates are mypy (`src`, `scripts`) and Pyright
(`src/polymarket_insider_tracker`). Preserve their configured scope and
strictness; do not substitute another checker silently.

`scripts/verify.py` already accepts `--json`, which prints one summary object
and omits passing-gate logs. Use `--json` for agent runs. If a gate fails, rerun
only that gate for details (`verify.py --help` lists the underlying commands).
Do not Read a full verification terminal file; tail the last lines, or rerun the
failed gate. Pytest defaults to `-q`. Use `-v` only when a failure needs
per-test names. While editing, run targeted tests with `-qq`. Run the full
required gates once before landing.

```bash
uv sync --locked --all-extras --python 3.13
uv run python scripts/verify.py --profile static --json
uv run python scripts/verify.py --profile compatibility --json
uv run --env-file .env python scripts/verify.py --profile services --json
```

Follow the [quickstart](specs/002-reproducible-runtime/quickstart.md) for local
service setup and clean-checkout verification, including isolated compatibility
runs for each supported minor. `uv run python scripts/verify.py --help` lists the
actual underlying gate commands. The [runtime contract](specs/002-reproducible-runtime/contracts/runtime-verification.md)
owns exact membership, exits, and service/migration safety.

Vulture runs at default confidence over `src tests scripts alembic conftest.py quality`.
Complexipy checks functions **and module-level control flow** over that scope with
maximum cognitive complexity **5**, using the fail-closed launcher:

```bash
uv run --isolated --locked --all-extras --python 3.11 python scripts/complexipy_gate.py src tests scripts alembic conftest.py quality --max-complexity-allowed 5 --no-ignore --ignore-complexity=false --snapshot-ignore=true --snapshot-create=false --exclude=. --check-script=true
```

Fix underlying issues. Do not introduce baselines, grandfathering, allowlists,
exclusions, suppressions, reduced confidence, raised thresholds, non-blocking status,
or weaker types to make checks green. Do not replace full-tree enforcement with
diff/staged checks or use snapshots, report-only success, or cwd configuration to
evade the launcher. Low scores do not by themselves prove low cognitive load.

The static profile separately enforces per-function cyclomatic complexity **10** with native Ruff
C901 and missing-path E902 across the source scope `src tests scripts alembic conftest.py`. Its
explicit isolated invocation disables inline suppression, Git ignores and path exclusions; use
`verify.py --help` for the exact command.

The vendored Relentless CI gate definitions run from the same checked-in
`quality/checks.json` locally and in the hosted "Relentless CI gate" job. Before
proposing a merge, run:

```bash
uv run --locked --group dev python -m quality.verify
```

Enrollment is staged: `quality/checks.json` and the `quality.verify` hooks contain
only controls that pass on the current tree with zero suppressions. Every other
control is listed with its measured violation count in
[docs/relentless-ci-adoption.md](docs/relentless-ci-adoption.md) and stays visibly
unenrolled. `quality/checks.json` may only ever grow in later changes; never remove
or reorder an enrolled control to hide a failure.

## Review and delivery

Save the Agy first pass → Claude Code Fable correction → independent Codex
adversarial review sequence for risky work, such as schemas, producers, labels,
and funding logic. This is not a mandate to run three agents for every change.
Preserve immutable first-pass and corrective commits. Record unavailable
tools/models honestly. Inspect the actual diff and independently rerun
verification before accepting a worker's report; a launch, idle signal, test
count, or green summary is not proof.

Start new work on a new branch from current `origin/main`; do not implement,
edit, or commit on `main`. When an authorized item is ready to commit, push, or
land, follow [`docs/finish-and-land.md`](docs/finish-and-land.md). Distinguish
implemented, locally verified, PR-green, merged, and main-verified states in
handoffs.
