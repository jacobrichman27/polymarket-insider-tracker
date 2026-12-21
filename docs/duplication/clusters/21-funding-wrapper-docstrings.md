---
cluster: 21
status: resolved
resolved-by: quality-required-gates
watch: src/polymarket_insider_tracker/profiler/_funding_rpc.py <-> src/polymarket_insider_tracker/profiler/funding.py
---

# Cluster 21

- **Files:** _funding_rpc.py, funding.py
- **Knowledge:** Parallel docstrings for the wrapped vs wrapper transfer-log API
- **Verdict:** resolved
- **Counts when first grouped (historical):** 1 clones, 13 duplicated lines. Current counts are generated, see [the README](../README.md).

- **Resolution:** required-gate typing repairs changed the wrapper and wrapped Transfer-log APIs (`LogsRpc` / `BlockTimestampScanner` protocols, typed scan results). The former parallel docstring clone is gone; the watch pair must stay clone-free.
