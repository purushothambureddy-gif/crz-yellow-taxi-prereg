"""Input schema validation and normalization for TLC Yellow Taxi records."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any


class SchemaValidationError(ValueError):
    """Raised when an input dataset violates the locked input contract."""


def normalize_header(
    raw_headers: list[str],
    required_columns: list[str],
    aliases: dict[str, str],
) -> dict[str, str]:
    """Return mapping canonical_name -> raw_column_name with case-insensitive matching."""
    alias_lower = {k.lower(): v for k, v in aliases.items()}
    raw_by_lower: dict[str, str] = {}
    for col in raw_headers:
        cleaned = col.strip()
        lower = cleaned.lower()
        canonical_target = alias_lower.get(lower, cleaned)
        raw_by_lower[canonical_target.lower()] = col

    mapping: dict[str, str] = {}
    missing: list[str] = []
    for req in required_columns:
        hit = raw_by_lower.get(req.lower())
        if hit is None:
            missing.append(req)
        else:
            mapping[req] = hit

    if missing:
        raise SchemaValidationError(
            f"Input schema missing required columns: {missing}. Present columns: {raw_headers}"
        )

    # Also expose any optional columns present
    for col in raw_headers:
        cleaned = col.strip()
        canonical = alias_lower.get(cleaned.lower(), cleaned)
        if canonical not in mapping:
            mapping[canonical] = col

    return mapping


def load_raw_records(input_path: Path, config_plan: dict[str, Any]) -> tuple[list[dict[str, str]], dict[str, str]]:
    """Read raw trip records (CSV directly; Parquet requires optional pyarrow extra)."""
    if not input_path.is_file():
        raise FileNotFoundError(f"Input file does not exist: {input_path}")

    suffix = input_path.suffix.lower()
    required = list(config_plan["dataset"]["required_columns"])
    aliases = dict(config_plan["dataset"].get("column_aliases", {}))

    if suffix == ".parquet":
        try:
            import pyarrow.parquet as pq  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError(
                "Reading .parquet files requires the optional 'pyarrow' dependency "
                "(install via `pip install -e .[parquet]`). CSV fixtures work with base deps."
            ) from exc
        table = pq.read_table(input_path)
        headers = list(table.column_names)
        mapping = normalize_header(headers, required, aliases)
        raw_dict = table.to_pydict()
        n_rows = table.num_rows
        if n_rows < 1:
            raise SchemaValidationError(f"Input file has 0 rows: {input_path}")
        records: list[dict[str, str]] = []
        for idx in range(n_rows):
            rec = {canon: "" if raw_dict[orig][idx] is None else str(raw_dict[orig][idx]) for canon, orig in mapping.items()}
            records.append(rec)
        return records, mapping

    if suffix == ".csv":
        with input_path.open("r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            if not reader.fieldnames:
                raise SchemaValidationError(f"Input CSV has no header row: {input_path}")
            mapping = normalize_header(list(reader.fieldnames), required, aliases)
            records = []
            for row in reader:
                records.append({canon: (row.get(orig) or "").strip() for canon, orig in mapping.items()})
        if len(records) < 1:
            raise SchemaValidationError(f"Input CSV has 0 data rows: {input_path}")
        return records, mapping

    raise SchemaValidationError(f"Unsupported input format '{suffix}'. Expected .csv or .parquet.")
