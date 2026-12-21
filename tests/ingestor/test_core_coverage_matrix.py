"""Exact-cover and close-rule checks for the 010 Core coverage matrix."""

from __future__ import annotations

from polymarket_insider_tracker.ingestor.archive.core_matrix import (
    MatrixRow,
    assert_close_readiness,
    assert_exact_cover,
    assert_no_non_core_priority,
    parse_data_md_core_fields,
    parse_data_md_fields_by_priority,
    parse_matrix_rows,
    repository_root,
)

_ROOT = repository_root()
_DATA_MD = _ROOT / "Data.md"
_MATRIX = _ROOT / "specs/010-featured-core-features/contracts/core-coverage-matrix.md"


def test_matrix_exact_cover_of_data_md_core() -> None:
    data_fields = parse_data_md_core_fields(_DATA_MD)
    rows = parse_matrix_rows(_MATRIX)
    matrix_fields = {row.field_id for row in rows}
    assert_exact_cover(data_fields=data_fields, matrix_fields=matrix_fields)
    assert len(rows) == len(data_fields)
    assert all(row.storage_grain for row in rows)
    assert all(row.partial_null_rule for row in rows)


def test_close_rule_helper_accepts_only_locked_readiness() -> None:
    ok = [
        MatrixRow("a", 1, "trades", "a0", "required", "ready", "e"),
        MatrixRow("b", 4, "trade_features", "010", "status", "gated_wallet_funding", "e"),
        MatrixRow("c", 2, "trade_features", "010", "status", "gated_lambda", "e"),
    ]
    assert_close_readiness(ok)
    bad = ok + [MatrixRow("d", 2, "trade_features", "010", "status", "not_ready", "e")]
    try:
        assert_close_readiness(bad)
    except AssertionError as exc:
        assert "d" in str(exc)
        return
    raise AssertionError("expected not_ready rejection")


def test_matrix_readiness_values_are_known() -> None:
    """Enum hygiene only — does not require not_ready (that fights G-052 close)."""
    allowed = {"ready", "gated_wallet_funding", "gated_lambda", "not_ready"}
    rows = parse_matrix_rows(_MATRIX)
    assert rows
    assert all(row.readiness in allowed for row in rows)


def test_useful_and_optional_absent_from_matrix() -> None:
    matrix_fields = {row.field_id for row in parse_matrix_rows(_MATRIX)}
    useful = parse_data_md_fields_by_priority(_DATA_MD, priority="Useful")
    optional = parse_data_md_fields_by_priority(_DATA_MD, priority="Optional")
    assert useful, "expected Useful rows in Data.md §§1–6"
    assert_no_non_core_priority(matrix_fields=matrix_fields, non_core_fields=useful | optional)
