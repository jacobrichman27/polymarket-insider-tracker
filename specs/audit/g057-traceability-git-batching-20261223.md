# G-057 Git-batching traceability speedup

**Logged:** 2026-12-23  
**Gap:** G-057  
**Scope:** verification tooling only. No archive producer, warehouse, or
research-join change.

## Change

`scripts/traceability.py` still requires working bytes to equal the committed
`HEAD` blob, including assume-unchanged and skip-worktree cases. The full-tree
scan now reads those blobs with `ls-tree` plus one `git cat-file --batch`
instead of one `git show` per tracked file. The before/after execution
fingerprint is `HEAD^{tree}` rather than a second per-file blob hash.

Claimed-test checks still compare one path with `git show HEAD:<path>`.
Nested harness execution, clean committed checkout, and dirty-source
regressions stay in place.

## Timing

Measured on this checkout, 1,165 committed source paths excluding ledger
outputs:

| Scan | Before | After |
| --- | ---: | ---: |
| One full-tree committed-byte read | 12.102s | 0.080s |
| `tests/tooling/test_traceability.py` + `tests/tooling/test_ci_workflow.py` | previously about 14 minutes for tooling | 67 passed in 89.79s |

## Verification

- `tests/tooling/test_traceability.py` and `tests/tooling/test_ci_workflow.py`: 67 passed
- Black, Ruff, Ruff C901/E902, Complexipy ≤5, Vulture, and Pyright on the touched files
- mypy on `scripts/traceability.py` with the local Python 3.11 interpreter
- Isolated `uv run --python 3.11 mypy` was not run: this checkout's `uv` is 0.12.7 and the lock requires `>=0.11,<0.12`

**Landing verification 2026-12-23:** with `uv` 0.11.26 and Python 3.13,
`scripts/verify.py --profile static`, `--profile compatibility` (4975 passed,
24 skipped), and `--profile services` passed on this working tree.
`quality.verify` on the dirty checkout failed closed on ignored local files
(`.env`, `BackupPythonAnywhereFiles/`); those paths are not part of this
landing. The hosted Relentless CI gate is the clean-tree check.

This receipt does not close G-047–G-052 and does not authorize 008.
