# Collection honesty monitoring

Operator catalog of **plausible red flags** for the research trade archive. Normative field/KPI rules live in [`Data.md`](../Data.md); standing owner review and human sample validation live in [`research-data-quality-review.md`](research-data-quality-review.md); this document maps them to **signals**, **planes**, and **isolation** so enrichment honesty never fails tape readiness or blocks alerts (constitution IV).

**Planes**

| Plane | Surface | Use |
| --- | --- | --- |
| Ready | `GET /ready` | Process claims collection health; only component `down` fails it |
| Health | `GET /health` | `up` / `degraded` / `down` per component |
| Metrics | `GET /metrics` (Prometheus) | Rates, histograms, backlog ages — scrape + alert externally |
| Durable | Postgres ledgers / statuses | Forensics and cohort audits (007 deferred A-001–A-017) |
| Risk alerts | Discord/Telegram | Score-gated only — **not** tape/enrichment paging |

Enrichment / repair diagnostics may be `degraded` on `/health` while `/ready` stays true. They **must not** alone mark `trade_archive` `down`.

Post-run burn-in analysis (early featuring cutoff **$500**, production lens **$2k**): [`archive-burnin-analysis.md`](archive-burnin-analysis.md) + `scripts/archive_burnin_report.py`.

---

## Red-flag catalog (provisional thresholds — version after ops data)

### Ingest / boundary (001)

| Red flag | Why plausible | Signal today | Action |
| --- | --- | --- | --- |
| Sustained `horizon-expired` / page unproven | Laptop+monitor / slow consumers | `polymarket_ingest_loss_events_total{reason}`; durable `ingest_gap_events` | Page ops; always-on host / isolate monitor load |
| Acquisition freshness >60s while process up | Size-anomaly CLOB miss retries share the poller loop | `/health` ingestion `down`; CLOB `get_market` warn storms | Set `ARCHIVE_COLLECT_PRIORITY=true` for tape burn-in; hot-path miss coalesce + zero retries (process isolation still deferred) |
| Monitor callbacks dropped | Every fill queues for detection | `polymarket_ingest_monitor_dropped_total`; `polymarket_ingest_monitor_filtered_total` | Under `ARCHIVE_COLLECT_PRIORITY`, trades below the detector floor bypass the queue; investigate drops of trades above it |
| Provider lag spike | API slowdown | `ingest_provider_lag_seconds` | Degrade investigation; do not advance past unproven pages |
| Boundary stall with empty market | Misread quiet vs stuck | `ingest_boundary_timestamp_seconds` + quiet exemption | Confirm with tape insert rate |

### Tape persist (A0 / `trade_archive`)

| Red flag | Why plausible | Signal today | Action |
| --- | --- | --- | --- |
| Owed backlog >30s / >5min | Insert failures / stall under policy (a) | `trade_archive` health; `archive_oldest_owed_age_seconds` | Ready fails only at **down**; restore or abandon+alarm |
| Partition miss | Ahead-create failed | `archive_partition_miss_total` | Page immediately — fail-closed inserts |
| Write abandon rate | Exhausted re-emit horizon | `archive_write_failures_total{reason=abandoned}` | Permanent hole; `data_complete` honesty |
| Insert rate 2× sizing plan | Capacity runaway | `archive_insert_rate_total` | Disk/autovacuum runbook (host disk ≥70% ops-only) |

### Unexpected input / distribution (shape drift)

These catch **weird tape** before analysis trusts windows. Prefer rate/ratio alerts vs absolute counts. Provisional alert ideas in italics.

| Indicator | Why it matters | Metric | Provisional alert |
| --- | --- | --- | --- |
| Thin API outcomes (`999`/empty) | Repair load / label poison | `tape_anomaly_total{kind=thin_outcome}` | *Share of inserts > baseline +20pp for 1h* |
| Price outside \[0,1\] | Schema/provider bug | `tape_anomaly_total{kind=price_out_of_range}` | *Any sustained >0* |
| Side not BUY/SELL | Enum drift | `tape_anomaly_total{kind=unexpected_side}` | *Any* |
| Non-positive size/notional | Bad parse / dust abuse | `tape_anomaly_total{kind=nonpositive_size_or_notional}` | *Rate >0.1% of inserts* |
| Missing tx/wallet on row | Identity break | `tape_anomaly_total{kind=missing_identity_fields}` | *Any* |
| Future `trade_ts` | Clock skew / bad provider time | `tape_anomaly_total{kind=future_trade_ts}` | *Any sustained* |
| Stale fill (>1h lag at insert) | Boundary stall / backlog | `tape_anomaly_total{kind=stale_trade_ts}` + lag histogram | *p95 lag >15m or stale share >1%* |
| Missing Core `raw_row` while retention on | Silent Core drop | `tape_anomaly_total{kind=missing_raw_row}` | *Any when raw-on* |
| Ingest lag distribution | Acquisition health | `tape_ingest_lag_seconds` | *p95 vs 72h baseline* |
| Notional mix shift | Featuring/$2k cohort change; wash/spam | `tape_notional_usdc` | *Share ≥$2k doubles; or <$1 share explodes* |
| Price pile at 0/1 | Resolution print flood / bad book | `tape_price` | *Share in {0,1} bins spikes* |
| Featuring reason mix | Regime/notional policy drift | `featuring_reason_total{reason}` | *`unknown`/below_cutoff share jumps* |
| Duplicate:insert ratio | Replay storm / identity churn | `archive_inserts_total` | *duplicates ≫ inserts for 15m* |
| Receipt completed as `pending` | Stub / decode hang | `enrichment_unexpected_total{kind=receipt_still_pending}` | *After A-001: any on completed attempts* |
| Hydrate claimed `ok` | Stub / unverified Data-API walk | `enrichment_unexpected_total{kind=hydrate_ok_unverified}` | *Any until real walk lands; stubs must stay `pending`* |
| Unknown arm status string | Code/contract drift | `enrichment_unexpected_total{kind=markets_unknown_status}` | *Any* |
| Markets/Gamma status vs column | Arm key `markets` → `gamma_enrichment_status`; snapshot join is `partial` not Gamma `ok` | Arm counters + row column | *Treat `ok` as live refresh only* |
| `trades.neg_risk` always null | From `b.v30`, newly stamped fills copy as-of Gamma `negRisk`. Older stored rows stay null | `neg_risk` null rate vs as-of Gamma | *Any newly stamped fill with as-of Gamma `negRisk` whose `trades.neg_risk` stays null; join Gamma for older rows* |
| Trade hydrate stamp vs covering wallet | Newly enriched rows must stamp the covering wallet status. Stored soak28 stamps can still disagree; owner decision 2026-12-27: those rows are testing-only | Trade `wallet_hydrate_status` vs covering `wallets` | *Any covering-hit disagreement on fills enriched after the G-051 repair* |
| Covering wallet with null `event_horizon_at` | Newly enriched completed walks write the walked fill horizon. Stored null-horizon dims stay until rewrite and must not cover. A covering row whose horizon is after the fill is still a leak | Covering `wallets.event_horizon_at` vs fill `trade_ts` | *Any newly enriched completed wallet with a null horizon; any covering row whose horizon is after the fill* |
| Covering funding with missing deposit clocks | From `b.v30`, newly written covering rows need deposit clocks or `scan_horizon_at`. Stored older clockless rows still cover every fill until rewrite | Covering `proxy_funding` `last_deposit_at` / `last_funded_block` / `scan_horizon_at` vs fill | *Any newly written covering row with no deposit proof; any stored covering row whose deposit clocks and last funded block are missing* |
| Monitor `funding_transfers` used as funding evidence | Stored monitor rows use collection-time clocks, raw amounts, a single `USDC` label, no pUSD scan, 80k lookback, and no traced-wallet key (G-078) | `funding_transfers.timestamp` vs `created_at`; amount scale; token; recipient vs `proxy_funding` | *Any research or investigation claim that reads `funding_transfers` as first-funder, last-deposit, token, amount, clock, or cluster evidence* |
| Combo fill with no as-of market | Combo warm lands after admit | Combo `trades` vs `markets.known_at <= trade_ts` | *Primary market-context studies exclude those rows* |
| Ordinary `unknown` market reused after a classified series cache | Current-policy reuse never rereads the cache (G-079) | Latest ordinary `unknown` `markets` vs later classified `knowability_series_cache` | *Any ordinary unknown market whose series cache is already classified* |
| Monitor Gamma `/markets` crawl truncated | Offset pagination now 422s past about 2,100 (G-080) | `gamma volume refresh: truncated` plus `/markets` 422s | *Any soak crawl that cannot page past the provider offset cap* |
| Truncated ordinary id missing series while the full-id twin is classified | Token warm stores the canonical full id and never looks it up (G-081) | Latest 64-character non-combo `markets` vs the stored canonical full-id market | Investigate before treating the truncated-id regime as the full market classification |

**Not yet scraped (add when cheap):** new-`condition_id`/day rate; same-`transaction_hash` observation fan-out histogram (multi-maker vs runaway); open `ingest_gap_events` gauge by class; `data_complete` busy-window rate; weak-FP collision rate (A-003); funding `miss`∧Transfer fail after Dune lag window.

### Outcome repair (A1)

| Red flag | Why plausible | Signal today | Action |
| --- | --- | --- | --- |
| Thin rows stuck `not_attempted` past lag | Repair worker down / Gamma | `outcome_repair` degraded; lag/unrepaired gauges | Fix repair; block Phase C primary until KPI ok |
| Unrepaired ratio > ceiling (~5%) | Token map holes | `outcome_repair_unrepaired_ratio` | Do not ship win/loss labels as Core |

### Featuring / enrichment platform (B / 007)

| Red flag | Why plausible | Signal | Action |
| --- | --- | --- | --- |
| Enrichment loop errors | RPC/API/DB faults | `featured_enrichment` degraded; `enrichment_loop_errors_total` | Investigate; tape ready holds |
| Featuring enqueue failures | Insert path fire-and-forget miss | `featuring_enqueue_total{result=error}` | Hot fills never enriched |
| Arm `failed` / chronic `skipped_budget` | Budget too tight / arm bugs | `enrichment_arm_status_total{arm,status}` | Raise budget version or fix arm; do not claim Core fields |
| Receipt stuck `pending` / fake `ok` without locators | RPC miss, V1-only decode, or status-only tx reuse | Arm counters; A-001; [`forensics-20261128.md`](../specs/007-featured-enrichment/evidence/forensics-20261128.md) | No signed-flow Core overweight; never treat status alone as field presence |
| Hydrate `ok` with empty lifetime facts | Dishonest stub | Arm status + A-013 audit | Treat as dualism breach; fix before B.1 Core |
| Funding `miss` / inexact first fund clustered | Dune lag + window Transfer | `funding_lookup_status` / `first_funding_exact` (row + future gauges) | No strong cluster on inexact |
| Signed-flow KPI unpublished | Cohort not audited | `signed_flow_kpi_published`; disagreement counters | λ / imbalance Useful only (`lambda_core_allowed`) |
| Weak fingerprint collision rate high | Multi-maker / fee aliases | Deferred A-003 export | Rematerialize / stratum; bump FP version if needed |
| Regime-upgrade backfill silent miss | Left-hot / worker stop | Featuring enqueue trigger labels | A-012 audit |
| Frozen ordinary `unknown` never upgrades | Current-policy reuse skips later cache or model sources (G-079) | Latest ordinary `unknown` markets with later classified series cache, or with large `regime_unknown` fills | Investigate before treating those fills as featuring-ineligible forever |
| Repeated wallet hydrate walks | Reuse or upgrade dedup regresses (G-074) | `wallets` rows per `proxy_wallet` since the soak mark | Investigate more than two walks for one wallet in a soak |
| Starved enrichment group | Claim order or share regresses (G-075) | Oldest pending `enrichment_work_items.enqueued_at` per `trigger` | Investigate a group that keeps aging while others run |
| Funding scans never complete | Funding log provider outage (G-076) | Share of `proxy_funding` rows that are `hit` or `miss`; payload `scan_failure`; `eth_getLogs chunk ... failed`, `funding log scans paused`, and `funding head block RPC failed` log lines | Do not treat those rows as funding evidence |
| Monitor funding store unusable | Tracer POA clocks, raw amounts, USDC-only scan, 80k lookback, hop rows not keyed to the traced wallet (G-078) | `funding_transfers` clock vs insert; token mix; recipient vs `wallet_profiles` / `proxy_funding` | Keep research funding on `proxy_funding`. Do not treat monitor rows as funding evidence |
| Monitor 24h volume crawl truncated | Gamma offset cap (G-080) | Soak `gamma volume refresh: truncated` counts | Size-anomaly ratios below the crawled top markets stay on the niche path |

### Funding honesty (analysis contract — not “fix fiat”)

| Red flag | Why | Monitoring stance |
| --- | --- | --- |
| Clustering on bridge/`deposit` funders | Shared weak link | Fail closed: require `first_funding_exact` + uncommon funder in analysis; `router_or_deposit` funding is excluded from clusters (`routed_funding`) |
| Claiming fiat vs crypto origin | Not on-chain | **Do not monitor as a product KPI** — out of scope |
| Dune lag miss on fresh featured wallets | Expected ~1h | `funding_lookup_status=miss` rate — expected spike, alarm only if Transfer also fails |

### Soak acceptance checks

`scripts/launch_featuring_soak.py` writes a before-start report to the stopper log: whether the funding log provider answers and the leftover queued jobs. `scripts/soak_wall_stopper.py --acceptance-report` writes an after-stop report: the oldest waiting job per group, the completed funding scan share, and hydrate walks per wallet. `scripts/monitor_soak_rpc.py` counts funding head-block failures, failed log chunks, and paused funding scans. These reports do not block a soak.

### Core / Useful field delivery (B.1 / B.2 — when specified)

| Red flag | Why | Stance |
| --- | --- | --- |
| Core coverage matrix row missing | Silent catalog hole | G-052 acceptance; ledger in `010` |
| Fake-complete hydrate/funding feeding Core snapshots | Overclaim | G-052 + arm honesty metrics above |
| Closed-only lifetime profit, wins, resolved counts, skill, or ROI | Current producer omits still-held resolved positions (G-077) | Do not treat current stored closed-only fields as the fill-time resolved set or as wallet profit |

### Labels (C — future)

| Red flag | Stance |
| --- | --- |
| `label_schedule_*` overdue / skip bias | Phase C KPI — not wired yet |

---

## Isolation matrix (locked)

| Condition | `/ready` | `trade_archive` | Risk alerts |
| --- | --- | --- | --- |
| Tape insert down (owed SLO) | Fail | `down` | Still must not block authorized attempt |
| Outcome repair KPI breach | Hold | Unchanged | Unchanged |
| Featured enrichment degraded | Hold | Unchanged | Unchanged |
| Assessment persist fail | Hold | Unchanged | Dispatch still allowed |

---

## Implementation status

| Area | In-process now | Still deferred |
| --- | --- | --- |
| Ingest + tape | Metrics + `trade_archive` | Alertmanager rules; disk scrape |
| Outcome repair | Metrics + diagnostic component | Live burn-in cutover claim |
| Featured enrichment | Metrics + `featured_enrichment` diagnostic (2026-11-26); reason + unexpected counters; soak acceptance reports (2026-12-28) | Cohort audits A-001–A-017; queue-depth SQL gauge; Alertmanager |
| Tape shape / lag | `tape_anomaly_*`, lag/notional/price histograms (2026-11-26) | Market/tx fan-out gauges; Alertmanager baselining |
| Gap ledger rates | Durable rows; ingest loss + `archive_gap_events_total` | Postgres open-gap gauges / `data_complete` export |
| Fingerprint / signed-flow publish | Helpers + disagreement counters when observed | Disposable-cohort KPI publish gate |
| B.1/B.2 field coverage | Gaps G-052/G-053 | Spec Kit `010`/`011` |

External alerting (PagerDuty/Alertmanager) is **ops wiring** on scraped metrics — not Discord risk alerts.
