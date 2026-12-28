"""Archive defaults safe for ``config`` to import (no ingestor package load)."""

from __future__ import annotations

DEFAULT_KNOWABILITY_MODEL_MAX_CALLS_PER_DAY = 10_000
DEFAULT_FEATURING_CONFIG_VERSION = "b.v3"
DEFAULT_ENRICHMENT_BUDGET_VERSION = "b.v3"
DEFAULT_FINGERPRINT_VERSION = "b.v2"
DEFAULT_FEATURE_VERSION = "b.v30"
# Empty = Useful λ overweight unpublished. Operator sets the latched feature_version.
DEFAULT_SIGNED_FLOW_PUBLISH_FEATURE_VERSION = ""
DEFAULT_FEATURING_NOTIONAL_CUTOFF_USDC = 2000
# Historical featuring cutoffs. Backfill uses the fill's stored version, not a later bump.
FEATURING_CUTOFF_BY_VERSION = {
    "b.v1": 5000,
    "b.v2": 3000,
    "b.v3": 2000,
}
DEFAULT_CLASSIFIER_CONTROL_SAMPLE_RATE = 0.0001
DEFAULT_ENRICHMENT_WALL_SECONDS = 60
# Receipt, creation search (~27), 80k-block funding walk (9), inflow checks, and retries.
DEFAULT_ENRICHMENT_RPC_CAP = 64
DEFAULT_ENRICHMENT_HYDRATE_PAGES = 10
DEFAULT_ENRICHMENT_HYDRATE_SECONDS = 15
# Concurrent enrichment claim loops. 8 kept $2k eligible drain ahead of soak28 peaks.
DEFAULT_ENRICHMENT_CONCURRENCY = 8
# While eligible insert-time work is pending, lower ranks may take one claim after this wait.
DEFAULT_ENRICHMENT_STARVATION_SECONDS = 120
# Failed market warms wait this long before catch-up retries the same condition.
DEFAULT_MARKET_WARM_MISS_COOLDOWN_SECONDS = 300
# Combo positions can lag the fill; retry sooner than ordinary Gamma misses.
DEFAULT_COMBO_MARKET_WARM_MISS_COOLDOWN_SECONDS = 30
DEFAULT_CATCHUP_COMBO_LIMIT = 8
DEFAULT_CATCHUP_TRUNCATED_LIMIT = 4
DEFAULT_CATCHUP_ORDINARY_LIMIT = 8
DEFAULT_OUTCOME_REPAIR_BATCH_SIZE = 200
DEFAULT_TAPE_PARTITION_FUTURE_DAYS = 7
# 0 = selective heavy path disabled (use standard pages/seconds only).
DEFAULT_ENRICHMENT_HYDRATE_PAGES_HEAVY = 0
DEFAULT_ENRICHMENT_HYDRATE_SECONDS_HEAVY = 0
# 0 = use profiler DEFAULT_MAX_LOOKBACK_BLOCKS (80_000).
DEFAULT_FUNDING_MAX_LOOKBACK_BLOCKS = 0
DEFAULT_HOT_WINDOW_DAYS = 14
