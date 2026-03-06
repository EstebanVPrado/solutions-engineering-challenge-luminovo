"""
Data validation and cleaning for ERP export files.
Handles: missing fields, duplicates, number formatting, empty rows, header artifacts.
"""

import logging
import re
from typing import Any

import pandas as pd

logger = logging.getLogger(__name__)

# Common column name variations across different ERP systems
COLUMN_ALIASES = {
    "available_stock": [
        "Available Stock", "available_stock", "AvailableStock", "available stock",
        "Stock Available", "stock_available", "Qty Available", "qty_available",
    ],
    "total_stock": [
        "Total Stock", "total_stock", "TotalStock", "total stock",
        "Stock Total", "stock_total", "Total Qty", "total_qty",
    ],
    "unit_price": [
        "Unit Price", "unit_price", "UnitPrice", "unit price",
        "Price", "price", "Unit Cost", "unit_cost",
    ],
    "internal_part_number": [
        "Internal Part Number", "internal_part_number", "InternalPartNumber",
        "IPN", "ipn", "Part Number", "part_number", "PartNumber",
        "SKU", "sku", "Article Number", "article_number",
    ],
}


def _normalize_column_name(name: str) -> str | None:
    """Map a column name to our standard key, or return None if no match."""
    if not name or not isinstance(name, str):
        return None
    name_clean = str(name).strip()
    for key, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            if name_clean.lower() == alias.lower():
                return key
    return None


def _parse_number(value: Any) -> float | int | None:
    """
    Parse a number from various formats: commas, dots, strings with spaces.
    Returns None if unparseable.
    """
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, (int, float)):
        if pd.isna(value):
            return None
        return int(value) if value == int(value) else float(value)
    s = str(value).strip()
    if not s:
        return None
    # Remove common formatting: spaces, thousands separators
    s = s.replace(" ", "").replace("\xa0", "")
    # Replace comma with dot for decimal
    s = s.replace(",", ".")
    # Remove any remaining non-numeric except . and -
    if re.match(r"^-?[\d.]+$", s):
        try:
            f = float(s)
            return int(f) if f == int(f) else f
        except ValueError:
            return None
    return None


def _parse_part_identifier(value: Any) -> str | int | None:
    """
    Parse internal part number - can be string or numeric.
    Returns None if invalid.
    """
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, (int, float)):
        if pd.isna(value):
            return None
        return int(value) if value == int(value) else str(int(value))
    s = str(value).strip()
    if not s:
        return None
    # Try to parse as number for consistency
    num = _parse_number(s)
    if num is not None:
        return int(num) if num == int(num) else str(num)
    return s if s else None


def _is_empty_row(row: pd.Series, required_cols: list[str]) -> bool:
    """Check if row is effectively empty (all required cols missing or empty)."""
    for col in required_cols:
        val = row.get(col)
        if val is not None and not (isinstance(val, float) and pd.isna(val)):
            s = str(val).strip()
            if s and s.lower() not in ("", "nan", "none"):
                return False
    return True


def _is_header_artifact_row(row: pd.Series, cols: list[str]) -> bool:
    """
    Detect rows that look like header repeats or artifacts
    (e.g. "Available Stock" appearing in a data cell).
    """
    for col in cols:
        val = row.get(col)
        if val is not None:
            s = str(val).strip()
            # Check if it looks like a header value
            for aliases in COLUMN_ALIASES.values():
                for alias in aliases:
                    if s.lower() == alias.lower():
                        return True
    return False

def load_and_clean_data(
    file_path: str,
    column_mapping: dict[str, str],
    sheet_name: str | int = 0,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """
    Load Excel/CSV file, normalize columns, validate and clean data.
    Returns (valid_records, stats) where stats has counts for skipped/duplicate/etc.
    """
    stats = {
        "total_rows": 0,
        "empty_rows_skipped": 0,
        "header_artifacts_skipped": 0,
        "invalid_rows_skipped": 0,
        "duplicates_skipped": 0,
        "valid_records": 0,
    }

    # Read the file
    try:
        if file_path.lower().endswith(".csv"):
            df = pd.read_csv(file_path, dtype=str)
        else:
            df = pd.read_excel(file_path, sheet_name=sheet_name, dtype=str)
    except Exception as e:
        logger.error("Failed to load file %s: %s", file_path, e)
        raise

    stats["total_rows"] = len(df)

    if df.empty:
        logger.warning("File is empty: %s", file_path)
        return [], stats

    # Build column mapping: our_key -> actual column name in file
    our_to_actual: dict[str, str] = {}
    for our_key, configured_name in column_mapping.items():
        configured_name = (configured_name or "").strip()
        # Try to find by configured name
        if configured_name and configured_name in df.columns:
            our_to_actual[our_key] = configured_name
            continue
        
        # Try to find by alias
        for alias in COLUMN_ALIASES.get(our_key, []):
            if alias in df.columns:
                our_to_actual[our_key] = alias
                break
        # If not found, try to find by normalized name
        if our_key not in our_to_actual:
            for col in df.columns:
                if _normalize_column_name(col) == our_key:
                    our_to_actual[our_key] = col
                    break

    required = ["internal_part_number", "available_stock", "unit_price"]
    missing_cols = [k for k in required if k not in our_to_actual]
    if missing_cols:
        raise ValueError(
            f"Required columns not found: {missing_cols}. "
            f"Available columns: {list(df.columns)}. "
            f"Configure COL_* env vars or ensure file has expected headers."
        )

    # Rename for easier processing
    df_work = df.rename(columns={v: k for k, v in our_to_actual.items()})
    work_cols = list(our_to_actual.keys())

    valid_records: list[dict[str, Any]] = []
    seen_ipns: set[str | int] = set()

    for idx, row in df_work.iterrows():
        row_num = idx + 2  # 1-based + header

        # Skip empty rows
        if _is_empty_row(row, required):
            stats["empty_rows_skipped"] += 1
            logger.debug("Row %d: skipped empty row", row_num)
            continue

        # Skip header artifact rows
        if _is_header_artifact_row(row, work_cols):
            stats["header_artifacts_skipped"] += 1
            logger.warning("Row %d: skipped header artifact", row_num)
            continue

        # Parse and validate
        ipn = _parse_part_identifier(row.get("internal_part_number"))
        if ipn is None:
            stats["invalid_rows_skipped"] += 1
            logger.warning("Row %d: invalid or missing Internal Part Number: %s", row_num, row.get("internal_part_number"))
            continue

        available = _parse_number(row.get("available_stock"))
        if available is None or available < 0:
            stats["invalid_rows_skipped"] += 1
            logger.warning("Row %d: invalid Available Stock for IPN %s: %s", row_num, ipn, row.get("available_stock"))
            continue

        unit_price = _parse_number(row.get("unit_price"))
        if unit_price is None or unit_price < 0:
            stats["invalid_rows_skipped"] += 1
            logger.warning("Row %d: invalid Unit Price for IPN %s: %s", row_num, ipn, row.get("unit_price"))
            continue

        # Duplicate check (use string key for hashability across int/str)
        ipn_key = str(ipn)
        if ipn_key in seen_ipns:
            stats["duplicates_skipped"] += 1
            logger.warning("Row %d: duplicate IPN %s, keeping first occurrence", row_num, ipn)
            continue
        seen_ipns.add(ipn_key)

        total = _parse_number(row.get("total_stock"))
        if total is not None and total < 0:
            total = None  # Ignore invalid total, use available only

        valid_records.append({
            "internal_part_number": ipn,
            "available_stock": int(available) if available == int(available) else available,
            "total_stock": int(total) if total is not None and total == int(total) else (total if total is not None else None),
            "unit_price": unit_price,
        })
        stats["valid_records"] += 1

    logger.info(
        "Data cleaning complete: %d valid, %d empty skipped, %d invalid, %d duplicates, %d header artifacts",
        stats["valid_records"],
        stats["empty_rows_skipped"],
        stats["invalid_rows_skipped"],
        stats["duplicates_skipped"],
        stats["header_artifacts_skipped"],
    )
    return valid_records, stats
