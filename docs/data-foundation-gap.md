# Data collection foundation gap and required fix

This is the normative foundation-gap write-up moved out of [`Data.md`](../Data.md) so field-table reads stay small. Collection rules and field definitions remain in `Data.md`. Historical Phase A0 process-wiring design lives in [`research-archive-a0-design.md`](research-archive-a0-design.md).

## Repository foundation gap and required fix

### Current repo behavior (gap)

Slice 001's `TradePoller` already acquires all-participant public trades and proves a Redis complete-through boundary, but the live monitor path does **not** persist a durable Postgres fill tape. Most observations are handed downstream as in-memory `TradeEvent` values; Postgres typically receives only signal-bearing (or detector-skip) `risk_assessments`, plus opportunistic wallet/funding rows. Those monitor `funding_transfers` rows are not the research `proxy_funding` store (G-078). Quiet fills leave no durable row.

That blocks this collection contract: market windows, denominators, burst/leader structure, and `data_complete` analysis cannot be rebuilt from storage. It also blocks any later decision or trading consumer that needs honest trade-time market context. Ingest without a tape is monitoring, not the archive this document specifies.

A second handoff gap: the poller currently invokes consumers with `observation.event` only, dropping slice 001 `identity`. Archive inserts require that identity as `observation_id`.

### Required Phase A0 fix (blocking)

Before featuring, labels, versioned-market completeness, or any future execution work:

1. **Observation bus** — replace today’s single `on_trade(TradeEvent)` retain-always path with the fan-out contract below (see Observation fan-out contract). Emit `TradeObservation` (event + `identity` + provenance + raw payload). Keep a deprecation adapter for `TradeEvent`-only monitors if needed. **Honesty (2026-11-20):** slice `005` implements dual-mode delivery when `ARCHIVE_ENABLED=true`; monitor-only default remains retain-after-monitor. Full gate closure is tracked in `specs/005-research-trade-archive/tasks.md` Phase 8.
2. **Idempotent `trades` insert** — every observation writes Postgres immediately on the hot path. Unique key `(trade_ts, observation_id)` where `observation_id` is slice 001's observation `identity` (do not redefine the tuple; size/price canonicalization stays in slice 001). Restarts must not duplicate facts. Do not wait on Gamma, knowability caches, or Jev.
3. **Durable gap markers (A0)** — copy ingest loss / re-anchor markers out of Redis-only state so research survives TTL and can derive `data_complete`. **Versioned `markets` / knowability (A1)** follow in a separate bounded slice and must not block this insert.
4. **Fan-out + 001 amendment** — archive write is required for collection; detect/alert is failure-isolated on the same bus. Exact exception isolation, `EMITTED` meaning, and identity retain ownership are locked in Observation fan-out contract and must appear in the owned slice 001 `observation-boundary.md` amendment. A durable gap marker alone is not enough, and an archive-only parallel proof model is not allowed.

Reuse slice 001 polling, coverage, and boundary proof. Do not invent a second global feed. Do not overload `risk_assessments` as the fill grain.

### Observation fan-out contract (precise — do not guess)

Today `[TradePoller._deliver_one](../src/polymarket_insider_tracker/ingestor/trade_poller.py)` has **one** callback: `await self._on_trade(observation.event)`, then unconditionally `record_identity` even if the callback raised. A0 must not leave “ordered, failure-isolated bus” as prose. The 001 amendment + A0 plan must implement the following.

**Consumers (fixed order per observation):**

1. **Archive** (required when archive writing is enabled) — idempotent `trades` insert (+ raw); may accept into durable outbox under policy (b).
2. **Monitor** (optional) — existing `Pipeline.process_trade` / detect-score-alert path; receives at least `TradeEvent` (preferably full `TradeObservation`).
3. **Future decision/execution** — reserved slot; interface only in A0; must not run order code.

**Who owns identity retain and `EMITTED`:** the amended 001 delivery step—not the monitor. Under soft-preferred policy **(a)**, `record_identity` and disposition `emitted` are authorized **only after Archive durable success** (idempotent insert acknowledged). Under **(b)**, they are authorized after Archive **accepts** the observation into durable storage **or** the durable outbox (reconciler owns eventual insert). Monitor success or failure never authorizes or revokes identity retention.

**Exception isolation (locked):**

| Failure | Effect on Archive | Effect on Monitor | Identity / `EMITTED` (policy a) | Identity / `EMITTED` (policy b) |
| --- | --- | --- | --- | --- |
| Archive raises / insert fails | Failure recorded; recovery arm applies | **Still invoked** with the in-memory observation (monitor must not assume the row is on the tape) | **Do not** retain; not `emitted` for boundary credit | Retain/advance only if outbox accept succeeded; else same as (a) for retain |
| Monitor raises after Archive success | Unchanged (row stays durable) | Logged; monitor error counter; must not undo archive | **Retain**; `emitted` | Same |
| Monitor raises and Archive never succeeded | N/A | Logged | **Do not** retain | Per outbox accept only |

Constitution IV: assessment persist failure inside Monitor must not block alert dispatch; that is internal to Monitor and orthogonal to Archive retain.

**Deprecation window:** `TradePoller` may still accept a legacy `on_trade: TradeCallback` by wrapping it as the Monitor consumer behind the fan-out driver. New wiring passes an explicit fan-out (Archive + Monitor). Legacy single-callback mode without Archive is monitor-only (archive disabled)—not an accidental skip of the tape when archive is enabled.

#### Sequence: happy path (policy a)

```mermaid
sequenceDiagram
  participant Poller as TradePoller
  participant Boundary as ObservationBoundary
  participant Archive as ArchiveWriter
  participant Monitor as PipelineMonitor

  Poller->>Archive: write(TradeObservation)
  Archive-->>Poller: insert ok
  Poller->>Boundary: record_identity(id)
  Note over Poller: disposition emitted
  Poller->>Monitor: process_trade(event)
  Monitor-->>Poller: ok or logged error
  Note over Poller,Boundary: Monitor failure does not revoke identity
```

#### Sequence: Archive fails (policy a)

```mermaid
sequenceDiagram
  participant Poller as TradePoller
  participant Boundary as ObservationBoundary
  participant Archive as ArchiveWriter
  participant Monitor as PipelineMonitor

  Poller->>Archive: write(TradeObservation)
  Archive-->>Poller: fail
  Note over Poller: no record_identity; not emitted
  Poller->>Monitor: process_trade(event)
  Monitor-->>Poller: ok or logged error
  Note over Poller,Boundary: restart may re-emit while in reach
```

#### Sequence: Monitor fails after Archive ok (policy a)

```mermaid
sequenceDiagram
  participant Poller as TradePoller
  participant Boundary as ObservationBoundary
  participant Archive as ArchiveWriter
  participant Monitor as PipelineMonitor

  Poller->>Archive: write(TradeObservation)
  Archive-->>Poller: insert ok
  Poller->>Boundary: record_identity(id)
  Poller->>Monitor: process_trade(event)
  Monitor-->>Poller: exception logged
  Note over Boundary: identity remains; checkpoint may advance after page
```

#### Sequence: crash between Archive ok and record_identity (001-amended crash semantics)

```mermaid
sequenceDiagram
  participant Poller as TradePoller
  participant Boundary as ObservationBoundary
  participant Archive as ArchiveWriter

  Poller->>Archive: write(TradeObservation)
  Archive-->>Poller: insert ok
  Note over Poller: crash before record_identity
  Note over Archive,Boundary: row durable; identity missing
  Note over Poller: restart re-delivers; insert idempotent no-op; then record_identity
```

Crash between `record_identity` and page-level checkpoint advance stays as today’s 001 rule: next cycle sees identity, suppresses duplicate emission. Policy **(b)** replaces the Archive-fail diagram with outbox accept → retain + reconciler retry; diagrams for (b) belong in the 001 amendment once (b) is chosen.

**Implementers must not guess:** if code still does “one callback then always retain,” it violates this contract and the 001 amendment.

### Write-failure and identity retention (slice 001 contract amendment — not 005-local)

This is an amendment to slice 001’s observation-boundary contract, not a detail that Phase A / slice 005 may invent locally.

Slice 001 today defines (see `[specs/001-supported-trade-ingestion/contracts/observation-boundary.md](../specs/001-supported-trade-ingestion/contracts/observation-boundary.md)` and `[status-and-config.md](../specs/001-supported-trade-ingestion/contracts/status-and-config.md)`):

- identity is written **after the trade callback returns**;
- the checkpoint advances **after the whole proven page is delivered**;
- durable loss reasons are exactly `{horizon-expired, restart-beyond-horizon, continuity-mismatch}`.

`TradePoller._deliver_one` retains identity even when the consumer callback fails, then the cycle can advance the checkpoint. Under that contract, a restart will not re-emit the fill. Combining that behavior with “advance the Redis boundary and only write a durable write-failure / gap marker” makes incompleteness **visible but unrecoverable**: the marker records a hole, retained identity prevents re-delivery, and rule 1 (“persist the feed, then derive”) fails permanently for that observation.

**Rejected default:** advance-with-marker with no reconciliation or retry arm, implemented only inside 005 without amending 001.

**Owned amendment required before archive implement.** Write-failure markers, fan-out failure isolation, any new loss reason, and any change to when identity is retained must be specified as an owned update to slice 001’s contracts (at minimum `observation-boundary.md` and ingest status in `status-and-config.md`), with gap-register / tasks evidence under 001 or an explicit cross-slice contract that still names **001 as the boundary owner**. Without that, implement either silently breaks 001 semantics or ships an unauthorized parallel proof model.

**Locked (2026-11-18): policy (a) — retain identity only after durable archive insert.** The archive consumer’s successful Postgres write (idempotent on `(trade_ts, observation_id)`) is what authorizes `record_identity` / emission credit for that observation. Monitor or alert failure must not block archive success or identity retention; archive failure must not retain identity and must not silently advance the complete-through boundary past that fill. Policy **(b)** (advance with marker plus durable outbox reconciliation) remains a documented alternative only if a later versioned 001 amendment explicitly switches; it is **not** the A0 default. Marker-only advance remains rejected. Slice 005 implements **(a)**; it may not redefine the boundary unilaterally.

**Locked (2026-11-18): checkpoint back-pressure under (a).** While any archive-destined observation on the current page (or owed set) lacks a durable insert, **do not** advance the Redis complete-through checkpoint past that observation. Retry insert with bounded backoff; keep the fill eligible for re-delivery without identity credit. Surface archive/ingest health as `degraded` then `down` per the Dual-use health SLOs below—**do not** escape a long outage by advancing the boundary anyway (that reintroduces permanent holes). If, despite stalling, a fill becomes unreachable from live acquisition before it is ever inserted (process loss, crash without in-memory retry payload, or equivalent), record a durable write-failure / gap marker, set `data_complete=false` for affected windows, and alarm—denominators are not restored for that identity.

### Recovery story for write-failed / gap-marked rows (A0 acceptance)

`data_complete` and durable gap / write-failure markers are **necessary but not sufficient** for Phase A0 acceptance. Markers make holes visible; they do **not** restore market denominators, window stats, or any Derived feature that needs the missing fill on `trades`. A0 must name how write-failed observations are restored—or explicitly accept them as permanent with alarms—before implement.

**Rejected as A0 acceptance:** shipping markers (or `data_complete=false`) alone with no restore path and no explicit permanent-loss + SLO-alarm contract.

**Recovery mechanisms (choose with the 001 amendment’s (a) or (b); do not leave implied):**

| Policy | How missing rows get onto `trades` | What is durable besides the marker | When a hole becomes permanent |
| --- | --- | --- | --- |
| **(a) Re-emit until insert** | Identity is not retained until idempotent archive insert succeeds, so the poller can re-deliver the observation from the live acquisition path while it remains in reach | Not required for A0: no outbox. Core hot `raw_row_json` is still stored for forensics/debug; it is **not** the primary restore path under (a) | If the fill never becomes durable before it ages out of reachable acquisition / recovery horizon, the hole is **permanent**: keep the gap marker, set `data_complete=false` for affected windows, fire rate/SLO alarms. Denominators are **not** restored for that interval |
| **(b) Durable outbox + reconciliation** | Boundary may advance, but a durable outbox (or equivalent) stores enough payload to idempotently insert `(trade_ts, observation_id)` without global historical backfill. A bounded reconciler retries until success or explicit abandon | Outbox row / payload + write-failure marker; success clears or narrows the marker | After abandon (retry budget / wall-clock SLO exhausted): permanent hole, `data_complete=false`, rate/SLO alarms. Denominators remain unrestored for abandoned identities |
| **Permanent-with-alarms only** | No restore attempt | Marker + alarms | Immediate permanent hole |

**Locked for this archive:** implement policy **(a)** (re-emit until insert; identity after durable success) as the A0 default with checkpoint stall as above. Do **not** ship “permanent-with-alarms only” as the default, and do not implement **(b)** unless a later 001 amendment switches. Hot raw capture assists forensics/debug under (a); it is **not** the primary restore path.

**A0 acceptance checklist (recovery):**

1. Gap / write-failure markers exist and feed `data_complete` per the schema and completeness rules below.
2. The chosen restore path ((a) re-emit or (b) outbox reconciler) is specified, tested, and observable.
3. Exhausted / unreachable cases are explicitly permanent: markers retained, alarms fired, denominators **not** claimed complete.
4. Success of restore removes the observation from the failure set (and clears or narrows the marker) so the tape can again support denominators for that identity.

### Outcome-repair quality (A0 tape ≠ label-ready)

Splitting A0 (tape) from A1 (markets / Gamma) is right for latency, but it creates a **label-quality** hazard. The public trades API often returns `outcome_index=999` or empty `outcome`. Side-of-market, binary Yes-fold, and Phase C `bet_won` (and related labels) need **repaired** outcomes via `token_id` → Gamma. If A1 lags—or repair stays `unrepaired` at scale—Phase C inherits garbage even though the `trades` tape “exists.”

**Locked:**

1. **A0** always stores raw `outcome` / `outcome_index` and initializes `outcome_repair_status` to `not_attempted` (or `not_needed` when the API already supplied a usable label). A0 does **not** block insert on Gamma.
2. **A1’s first priority** (ahead of Jev / knowability niceties) is async, non-blocking Gamma outcome repair: set `outcome_repaired`, `outcome_index_repaired`, and `outcome_repair_status` ∈ {`ok`, `unrepaired`, `not_needed`}. Never invent an outcome.
3. **`outcome_repair_status` is a first-class quality KPI**, not a buried side field. Export and alert on rates: share of rows with thin API labels (`999`/empty) that are still `not_attempted` or `unrepaired` after a versioned lag (provisional: repair attempted within **minutes** of insert; `unrepaired` rate among thin rows below a versioned ceiling before Phase C primary runs—starting point **≤5%** unrepaired among thin rows over a trailing day, revise with ops data).
4. **Phase C gate:** primary `trade_labels` / win-loss joins that need side-of-market must filter to `outcome_repair_status` in {`ok`, `not_needed`} (or an explicit sensitivity stratum for `unrepaired`). Do not treat unrepaired thin labels as Core ground truth.
5. Outcome repair is **thinner than full A1 knowability**. If A1 scope slips, still ship repair + minimal token→outcome market metadata before Jev caches; do not hold repair behind regime-model polish.

**Rejected:** assuming “tape exists ⇒ labels can run”; or leaving repair status unmonitored until someone notices `bet_won` is nonsense.

### Label schedule fidelity (Phase C — locked)

Follower / after-trade labels (+5m / +1h / +24h, and similar fixed lags) need **schedule fidelity**, not only a durable tape. If label jobs lag or skip during outages and never catch up, fields such as `follower_volume_1h_after` become **selection-biased toward quiet periods** that happened to get labeled on time—busy outage windows drop out of the labeled set.

**What is still correct when a job runs late:** computing the label from the admitted tape over the **fixed window** `[trade_ts, trade_ts + H]` (plus `data_complete` for that window). Lateness alone does not change the definition if catch-up uses that window.

**What goes wrong:** dropping due work, “best effort when the cron wakes,” or only persisting labels for rows processed within a soft SLA—so primary studies silently condition on “job was healthy.”

**Locked Phase C rules:**

1. **Due-queue, not fire-and-forget cron.** Every eligible `observation_id` gets a durable due time per lag (`trade_ts + H`). Jobs claim due work; failures leave the row due for retry.
2. **Catch-up after outages is required.** When the worker returns, it processes overdue dues from the tape—do not leave permanent holes just because the +1h slot was missed wall-clock.
3. Persist per label (or per lag arm): `label_due_at`, `label_computed_at`, `label_schedule_lag_s` (= computed − due), and `label_schedule_status` ∈ {`on_time`, `late`, `skipped`, `pending`, `failed`} (names may vary; semantics are normative). Version soft SLA thresholds (provisional: **on_time** if lag ≤ 15m for +1h arms; ≤ 2h for +24h arms—revise with ops).
4. **`label_schedule_*` is a first-class quality KPI** beside tape `data_complete` and `outcome_repair_status`. Export/alert on overdue backlog, skip/fail rate, and share of primary-eligible rows with `late`/`skipped`/`failed`.
5. **Primary analysis gate:** for lag-window after-trade labels, require (a) the after-window tape `data_complete` (or labeled sensitivity), and (b) `label_schedule_status` in {`on_time`, `late`} with catch-up completed—not `skipped`/`failed`/`pending`. Stratify `late` vs `on_time` when lag could correlate with market stress. Do **not** treat “only rows labeled while jobs were healthy” as the default population without naming that bias.
6. Resolution-timed labels (`bet_won`, holding-to-resolution, etc.) follow resolution due times, not the +1h cron; still record computed-at / lag vs `resolved_at` (or policy due).

**Rejected:** assuming delayed labels are unbiased because the tape exists; or measuring follower volume only on the successfully cron’d subset without a schedule KPI.

### Cold-start burn-in policy (analysis readiness)

No global backfill is intentional. That choice has a consequence: early **windowed** Core features are path-dependent and biased low/unstable for days to weeks, not just “missing a few rows.” Treating underbuilt 24h/7d denominators, λ, burst origin, or wallet-in-market ranks as signal overfits to archive age.

**What is usable immediately after A0 starts**

- Admitted `trades` facts (identity, side, price, size, timestamps, raw hot payload, provenance).
- Non-windowed attributes once available (e.g. repaired outcome after Gamma, later labels on their delayed schedule).
- Wallet lifetime hydrate outputs when that arm has completed for a featured wallet (still subject to hydrate partial flags).

**What is not analysis-ready until burn-in**

- Any feature whose definition looks back over a market/wallet window that can include time **before** `archive_start_at` (or before the market’s first retained fill in this archive): 24h/7d volume and size denominators, Kyle λ, burst/leader structure, entry ranks, and similar Derived windows in sections 2–6.

**Locked burn-in policy (version as `burn_in_policy_version`):**

1. Persist `archive_start_at` (UTC) on every `trades` row and in collector config—the instant continuous all-participant archive collection began for this deployment.
2. Default **calendar burn-in:** windowed Core features for a trade are analysis-ready only if  
   `trade_ts >= archive_start_at + burn_in_horizon`.  
   Provisional default: **`burn_in_horizon = 7 days`** when the longest Core lookback in the study is ≤7d; use **`14 days`** when studies include 7d windows plus margin for quiet markets / `data_complete` churn. The Spec Kit / analysis config must state which horizon applies; never silently use 0.
3. Default **completeness burn-in (AND):** also require that, over a trailing 24h ending at `trade_ts` (or at analysis time for batch jobs), the share of windowed rows with `data_complete=true` is ≥ a versioned threshold (provisional **95%**). Calendar burn-in alone is not enough if ingest/write-failure holes dominate early ops.
4. Persist or derive an explicit readiness flag for research exports (e.g. `window_features_analysis_ready`) rather than relying on analysts to remember. Primary registered studies filter to ready rows; sensitivity may include burn-in / incomplete windows with that stratum labeled.
5. Live monitor alerts (slice 003/004 path) are **not** automatically gated on research burn-in unless a later decision/execution slice says so. Burn-in is a **research/label-training contract** first; a future trading consumer must re-state whether it refuses to act before burn-in.

**Rejected:** computing windowed Core features from day one and treating them as primary signal; or saying only “data_complete” without an `archive_start_at` horizon (completeness does not fix empty pre-archive history).

### Durable gap / write-failure schema (`ingest_gap_events`)

Redis `loss-events` (slice 001) are a **bounded operational buffer** (newest 50). Research needs a durable Postgres copy that outlives Redis trim/TTL. Write-failure is a **new reason and grain**—not a silent overload of `{horizon-expired, restart-beyond-horizon, continuity-mismatch}`.

**Table:** `ingest_gap_events` (name may vary; grain and columns are normative).

| Column | Type | Meaning |
| --- | --- | --- |
| `gap_id` | UUID / bigserial | Surrogate primary key |
| `source_id` | text | Same ingest source namespace as Redis (`polymarket:ingest:<source-id>:`) |
| `class` | enum | `ingest_loss` or `write_failure` — research stratification (see `data_complete` below) |
| `reason` | text/enum | For `ingest_loss`: `horizon-expired`, `restart-beyond-horizon`, or `continuity-mismatch` (001). For `write_failure`: `archive_insert_failed`, `archive_insert_abandoned` (and optionally `outbox_accept_failed` under (b)) |
| `from_time` | timestamptz / epoch s | Interval start (ingest loss) or event time (write failure; usually the observation’s `trade_ts`) |
| `to_time` | timestamptz / epoch s | Interval end (ingest loss) or same as `from_time` / null for point write failures |
| `observation_id` | char(64) null | Required for `write_failure` when the identity is known; null for interval ingest losses |
| `pages_examined` | int null | Copied from 001 loss JSON when present |
| `detected_at` | timestamptz | When the system detected the gap/failure |
| `recorded_at` | timestamptz | When the durable row was written |
| `resolved_at` | timestamptz null | Set when the hole is closed (ingest gap closed without loss, or write-failure restored / abandoned terminalized) |
| `status` | enum | `open`, `resolved`, or `abandoned` |
| `redis_payload` | jsonb null | Optional verbatim copy of the Redis loss-event JSON for ingest_loss rows |
| `detail` | jsonb null | Write-failure diagnostics (redacted): error class, retry count, outbox id—never secrets |

**Ingest-loss copy path:** on each Redis `loss-events` push (or equivalent boundary write), upsert/insert a durable `ingest_loss` row keyed so Redis re-trims do not create duplicates (e.g. unique on `(source_id, class, reason, from_time, to_time, detected_at)` or a hash of the Redis payload). Redis remains the hot operational list; Postgres is the research ledger. During continuous collection, first start after a missing Redis checkpoint and other collector-off intervals must still leave a durable hole. Development soak stop/start on `featuring_audit_scratch` is expected and is not that continuous-collection bar.

**Write-failure path:** Archive fan-out failures insert/update `write_failure` rows at observation grain (`observation_id`). Successful restore sets `status=resolved` and `resolved_at`. Exhausted recovery sets `status=abandoned`, `reason=archive_insert_abandoned`.

**001 amendment:** extend loss/status vocabulary so write-failure is not an undeclared side channel. Redis may mirror write-failure for ops, but the durable schema above is authoritative for research.

#### How `data_complete` treats the two classes

| Class | What it means | Effect on windowed `data_complete` | Stratification |
| --- | --- | --- | --- |
| `ingest_loss` | Provider/proof hole: fills may never have entered the collector | Any trade-time window that intersects `[from_time, to_time]` for an `open` or unresolved ingest loss → `data_complete=false` (or null if unknown overlap policy prefers null—default **false**) | Sensitivity: ingest-loss-only incompleteness |
| `write_failure` | Observation was seen; durable `trades` row missing or abandoned | Any window that needs that `observation_id` / its `trade_ts` for denominators → `data_complete=false` while `status` is `open` or `abandoned` | Sensitivity: persist-loss-only incompleteness |

**Locked:** both classes **fail** completeness for affected windows (rule 7 still applies: do not null features solely because the flag is false). They are **not** collapsed into one opaque “gap” for analysis: persist `class` (and `reason`) so primary studies can require `data_complete=true`, and sensitivity slices can separate provider loss from our persist loss. `resolved` write-failures no longer spoil windows once the `trades` row exists; `abandoned` write-failures continue to spoil forever for that identity’s contribution (denominators unrestored).

Optional companion fields on materialized features: `data_complete_ingest` / `data_complete_persist` booleans whose AND equals `data_complete`, if Phase B wants finer flags without changing the Core `data_complete` meaning.

### Dual-use health and `/ready` (not “leave 003 alone”)

Slice 003 makes PostgreSQL a required dependency for `GET /ready`. Once the archive lands, Postgres is the **trades tape**, not only a sparse `risk_assessments` store. Saying “leave `/ready` alone” while also requiring archive failures to be observable is underspecified: operators can see a ready monitor while the research tape is dead.

**Rejected:** unchanged 003 readiness semantics with archive failures only in logs; or failing `/ready` on every assessment-persist miss in a way that blocks alerts (constitution IV).

**Locked health model (when archive writing is enabled):**

- **Postgres unreachable** — Required dependency down (existing 003). Effect on ready: fail ready (503). Effect on alerts: no new authorized work assumed.
- **Archive tape component up** — Recent durable inserts succeeding within SLO when writes were attempted; or quiet market with no archive-destined attempts and no open backlog. Ready may be true. Alerts unchanged.
- **Archive tape degraded** — Transient write errors or short owed backlog inside the versioned SLO; recovery in progress (checkpoint may be stalled under policy (a)). Ready may stay true (same pattern as 003 ingestion degraded). Must not block alerts.
- **Archive tape down** — Sustained insert failure or owed backlog beyond the versioned SLO while archive is enabled. **Fail ready** — a ready process must not claim collection health with a dead tape. Must not block an otherwise authorized alert attempt (constitution IV).

Operator red-flag catalog (ingest, tape, repair, featuring/enrichment, funding honesty limits): [docs/collection-honesty-monitoring.md](collection-honesty-monitoring.md). Enrichment/repair diagnostics may degrade `/health` without failing tape ready.
- **Assessment persist failure** — Monitor evidence write failed. Does **not** by itself mark archive down; may be its own observable signal. **Must not** block or delay alert dispatch (constitution IV).

**Provisional tape SLOs** (version as `archive_tape_health_slo_version`; revise after ops data—starting points for the 003 amendment):

| State | Enter when (archive writing enabled) |
| --- | --- |
| `up` | No open owed archive inserts older than **30 seconds**, and no failed archive insert attempt in the last **60 seconds**. Quiet markets (no archive attempts and no backlog) stay `up`. |
| `degraded` | At least one archive insert failure in the last **60 seconds**, **or** any owed (not-yet-durable) archive observation older than **30 seconds** but younger than **5 minutes**. Ready may remain true. |
| `down` | Any owed archive observation older than **5 minutes**, **or** every archive insert attempt failed for a trailing **5 minutes** during which at least one attempt occurred. Fail `/ready` (503). |

Do **not** mark the tape `down` solely because no trades arrived (quiet market). Age of “owed” observations is measured from first archive-destined delivery attempt for that identity under policy (a).

Rules:

1. When archive writing is enabled, expose a first-class health **component** (for example `trade_archive` / `trades_tape`) distinct from generic “postgres up.”
2. Component vs readiness: follow slice 003’s `up` / `degraded` / `down` vocabulary. Only `down` fails `/ready`. The table above is the initial versioned backlog / failure SLO; the 003 amendment may revise numbers but not the quiet-market exemption or constitution IV.
3. Constitution IV stays intact: durable **assessment** persistence must not block alerts. Tape health failing `/ready` is about **process readiness for collection**, not about suppressing a dispatch that already qualified.
4. Monitor-only runs (archive writer disabled) keep current 003 `/ready` semantics without an archive component.
5. This is an owned change to slice 003 health/readiness contracts (at least [health-endpoints.md](../specs/003-safe-observable-operation/contracts/health-endpoints.md) / pipeline lifecycle) when archive is enabled—or an explicit cross-slice contract that still names **003 as the health owner**. A0 must not invent a parallel readiness story in logs only.
### Delivery phases (Spec Kit)

**Locked (2026-11-15):** the former single Phase A was too heavy for one bounded slice (observation bus + `trades`/`markets`/`ingest_gap_events` + Gamma admit/repair + knowability caches + optional Jev-on-miss + durable gap copy). Split it. “Knowability does not run per fill” only helps regime classification once metadata exists; it does **not** make Gamma cold starts free on an all-participant 5s poll.

**Hard latency rule (all A* phases):** admit / knowability / Gamma must **never block** observation emission or the idempotent `trades` insert. If classification is not ready, persist the fill immediately with regime `unknown` (and record provenance). Async or follow-up work may upgrade `markets` and repair outcomes; it must not stall the poller or the archive write path.

- **A0 — delivers:** Observation-bus fan-out; durable `trades` tape (every fill); durable ingest-gap / loss copy from Redis; section 1 fields from the API row and cheap derived values (including Partial API fields such as raw `outcome` / `outcome_index`). May stamp `unknown` knowability when A1 has not classified yet. Depends on the owned slice 001 boundary amendment **and** implements write-failure recovery policy **(a)** (retain identity only after durable insert; checkpoint stall under back-pressure)—markers alone are not acceptance. Plan must include provisional partition/index/retention/disk assumptions (see Provisional capacity)—not “Phase D later.”
  - **Acceptance:** Honest rebuildable tape + `data_complete` inputs + tested restore-or-explicit-permanent path under (a) + sized primary for interim retain; prerequisite for A1–E.
- **A1 — delivers:** Versioned `markets`; **Gamma outcome repair as first-class work** (see Outcome-repair quality); series/template knowability caches; human overrides; optional Jev-on-miss. Must **not** block A0 insert.
  - **Out of scope:** Changing A0 insert semantics; featuring budgets.
- **B — delivers:** Featuring **platform**: gate + budgeted enrichment arms (receipt / funding / hydrate plumbing, Partial statuses) + `trade_features` **grain/schema** + wallet-funding dims. Attempt Partial paths; persist statuses when incomplete. **Must** implement regime-upgrade → hot-window featured backfill enqueue (see Featuring) and enforce **two wallet-history stories** + `wallet_hydrate_status` stratification (section 4). Locked Spec Kit slice: `007-featured-enrichment`. Optional convenience snapshots in B are **not** the acceptance bar for the full §§1–6 field catalog.
  - **Out of scope:** Monitor thresholds and alerts; execution; insert-only featuring with no upgrade backfill; silent lifetime↔archive hybrids; claiming §§2–6 Core/Useful catalog completeness.
- **B.1 — delivers:** **Core field delivery** (`010-featured-core-features`): every §§1–6 Priority=`Core` row has an owned producer, storage grain, and readiness rule; honest arm producers (no fake-`ok` hydrate/funding); Core convenience snapshots materialized under `feature_version` + order-as-of; rematerialize without overwriting `live_as_of`. Covers A0/A1 gaps where Core facts were deferred or only stubbed.
  - **Out of scope:** Useful/Optional catalog (B.2); wash-adjusted Core promotion; Phase C labels.
- **B.2 — delivers:** **Useful field delivery** (`011-featured-useful-features`): remaining §§1–6 Priority=`Useful` rows so the intended catalog eventually lands under the same versioning / Partial / dualism rules. Optional rows stay Optional unless a later approved amendment promotes them.
  - **Out of scope:** Redefining Core readiness; execution.
- **C — delivers:** Delayed `trade_labels` + `market_resolutions`. **Gated on outcome-repair KPI** and **label schedule-fidelity KPI** (see Label schedule fidelity)—do not ship primary after-trade / win-loss pipelines while repair is bad or +1h/+24h jobs systematically skip/lag without catch-up.
  - **Out of scope:** Treating unrepaired `999`/empty outcomes as win/loss ground truth; treating on-time-only labeled cohorts as unbiased follower/after-trade evidence.
- **D — delivers:** Hot→warm compaction / durable export policy.
  - **Out of scope:** Long-horizon retention cost control as a substitute for A0 capacity planning.
- **E — delivers:** Future decision/execution consumer (separate approved product-boundary / constitution change).
  - **Out of scope:** Live trading — **not** authorized by this document.

Planes: **data** (A0–D) stays the source of truth; **decision** and **execution** plug into the observation bus and trade-time feature views later. Do not ship dormant order-placement modules inside collection slices. Live scoring and order placement remain out of scope for the collection phases; the leakage firewall and versioned tape are what make a later trading slice extendible without rewriting the feed. Slice ownership and next steps: [docs/research-archive-roadmap.md](research-archive-roadmap.md). Observation-bus A0 design and remote-warehouse access topology (do not download the full tape locally): [docs/research-archive-a0-design.md](research-archive-a0-design.md).
