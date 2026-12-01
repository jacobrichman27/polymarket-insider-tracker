"""Parse Data.md §§1–6 Core rows and the 010 coverage matrix (FR-001)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

__all__ = [
    "CLOSE_READYNESS",
    "MatrixRow",
    "assert_exact_cover",
    "assert_close_readiness",
    "assert_no_non_core_priority",
    "parse_data_md_fields_by_priority",
    "parse_data_md_core_fields",
    "parse_matrix_rows",
    "repository_root",
]

CLOSE_READYNESS = frozenset({"ready", "gated_wallet_funding", "gated_lambda"})
_SECTION = re.compile(r"^##\s+(\d+)\.")


@dataclass(frozen=True)
class MatrixRow:
    field_id: str
    section: int
    storage_grain: str
    producer: str
    partial_null_rule: str
    readiness: str
    evidence: str


def repository_root() -> Path:
    return Path(__file__).resolve().parents[4]


def parse_data_md_fields_by_priority(data_md: Path, *, priority: str) -> set[str]:
    """Return §§1–6 field_id set for a Priority value from Data.md tables."""
    fields: set[str] = set()
    section: int | None = None
    headers: list[str] | None = None
    for line in data_md.read_text(encoding="utf-8").splitlines():
        section, headers, field_id = _data_md_step(line, section, headers, priority)
        if field_id is not None:
            fields.add(field_id)
    return fields


def parse_data_md_core_fields(data_md: Path) -> set[str]:
    """Return §§1–6 Priority=Core field_id set from Data.md tables."""
    return parse_data_md_fields_by_priority(data_md, priority="Core")


def parse_matrix_rows(matrix_md: Path) -> list[MatrixRow]:
    """Parse inventory table rows from the coverage-matrix contract."""
    rows: list[MatrixRow] = []
    headers: list[str] | None = None
    in_inventory = False
    for line in matrix_md.read_text(encoding="utf-8").splitlines():
        in_inventory, headers, row = _matrix_step(line, in_inventory, headers)
        if row is not None:
            rows.append(row)
    return rows


def assert_exact_cover(*, data_fields: set[str], matrix_fields: set[str]) -> None:
    missing = sorted(data_fields - matrix_fields)
    extra = sorted(matrix_fields - data_fields)
    if missing or extra:
        raise AssertionError(f"matrix cover failed missing={missing!r} extra={extra!r}")


def assert_close_readiness(rows: list[MatrixRow]) -> None:
    bad = [row.field_id for row in rows if row.readiness not in CLOSE_READYNESS]
    if bad:
        raise AssertionError(f"close readiness forbids not_ready; bad={bad!r}")


def assert_no_non_core_priority(*, matrix_fields: set[str], non_core_fields: set[str]) -> None:
    leaked = sorted(matrix_fields & non_core_fields)
    if leaked:
        raise AssertionError(f"Useful/Optional fields must not appear in matrix: {leaked!r}")


def _data_md_step(
    line: str,
    section: int | None,
    headers: list[str] | None,
    priority: str,
) -> tuple[int | None, list[str] | None, str | None]:
    match = _SECTION.match(line)
    if match:
        return int(match.group(1)), None, None
    if section is None or section < 1 or section > 6 or not line.startswith("|"):
        return section, headers, None
    return _data_md_table_step(line, section, headers, priority)


def _data_md_table_step(
    line: str,
    section: int,
    headers: list[str] | None,
    priority: str,
) -> tuple[int, list[str] | None, str | None]:
    cells = _cells(line)
    if not cells or _is_separator(cells):
        return section, headers, None
    if _is_priority_header(cells):
        return section, cells, None
    if headers is None:
        return section, headers, None
    return section, headers, _field_if_priority(headers, cells, priority)


def _is_priority_header(cells: list[str]) -> bool:
    return "Priority" in cells and ("Variable" in cells or "Field" in cells)


def _field_if_priority(headers: list[str], cells: list[str], priority: str) -> str | None:
    row = dict(zip(headers, cells, strict=False))
    if row.get("Priority") != priority:
        return None
    field_id = (row.get("Variable") or row.get("Field") or "").strip()
    if not field_id:
        return None
    return _norm_field(field_id)


def _matrix_step(
    line: str,
    in_inventory: bool,
    headers: list[str] | None,
) -> tuple[bool, list[str] | None, MatrixRow | None]:
    if line.strip() == "## Inventory":
        return True, None, None
    if not in_inventory or not line.startswith("|"):
        return in_inventory, headers, None
    return in_inventory, *_matrix_row_step(line, headers)


def _matrix_row_step(
    line: str,
    headers: list[str] | None,
) -> tuple[list[str] | None, MatrixRow | None]:
    cells = _cells(line)
    if not cells:
        return headers, None
    if cells[0] == "field_id":
        return cells, None
    if headers is None or _is_separator(cells):
        return headers, None
    return headers, _row_from_cells(headers, cells)


def _row_from_cells(headers: list[str], cells: list[str]) -> MatrixRow:
    raw = dict(zip(headers, cells, strict=False))
    return MatrixRow(
        field_id=_norm_field(raw["field_id"]),
        section=int(raw["section"]),
        storage_grain=raw["storage_grain"].strip(),
        producer=raw["producer"].strip(),
        partial_null_rule=raw["partial_null_rule"].strip(),
        readiness=raw["readiness"].strip(),
        evidence=raw["evidence"].strip(),
    )


def _cells(line: str) -> list[str]:
    return [part.strip() for part in line.strip().strip("|").split("|")]


def _is_separator(cells: list[str]) -> bool:
    return all(set(cell) <= {"-", ":"} for cell in cells)


def _norm_field(field_id: str) -> str:
    """Preserve Data.md Variable cell text (compound groups stay one field_id)."""
    return field_id.strip()
