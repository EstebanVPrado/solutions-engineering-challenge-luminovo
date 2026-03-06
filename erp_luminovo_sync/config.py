"""
Configuration management for ERP-Luminovo sync.
All settings loaded from environment variables or .env file.
Column mapping loaded from JSON file.
"""

import json
import os
from pathlib import Path

# Project root (directory containing this package)
_PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Default column mapping keys expected by data_processor
_DEFAULT_COLUMN_MAPPING = {
    "available_stock": "Available Stock",
    "total_stock": "Total Stock",
    "unit_price": "Unit Price",
    "internal_part_number": "Internal Part Number",
}


def _get_env(key: str, default: str | None = None, required: bool = False) -> str | None:
    """Get environment variable, optionally required."""
    value = os.environ.get(key, default)
    if required and not value:
        raise ValueError(f"Required environment variable {key} is not set")
    return value


def _load_column_mapping() -> dict[str, str]:
    """Load column mapping from JSON file. Path configurable via COLUMN_MAPPING_FILE env var."""
    mapping_path = _get_env("COLUMN_MAPPING_FILE", "column_mapping.json")
    if not Path(mapping_path).is_absolute():
        mapping_path = str(_PROJECT_ROOT / mapping_path)

    path = Path(mapping_path)
    if not path.exists():
        raise ValueError(
            f"Column mapping file not found: {mapping_path}. "
            "Create column_mapping.json from column_mapping.example.json or copy from project."
        )

    with open(path, encoding="utf-8") as f:
        data = json.load(f)

    # Merge with defaults so missing keys get fallbacks
    result = dict(_DEFAULT_COLUMN_MAPPING)
    for key, value in data.items():
        if key in result and isinstance(value, str):
            result[key] = value
    return result


def load_config() -> dict:
    """
    Load configuration from environment variables.
    Supports .env file loading if python-dotenv is available.
    """
    # Optional: load .env file from project root if dotenv is available
    try:
        from dotenv import load_dotenv
        load_dotenv(_PROJECT_ROOT / ".env")
    except ImportError:
        pass

    log_path = _get_env("LOG_FILE_PATH", "logs/sync.log")
    if log_path and not Path(log_path).is_absolute():
        log_path = str(_PROJECT_ROOT / log_path)

    return {
        # API credentials
        # "luminovo_api_token": _get_env("LUMINOVO_API_TOKEN", required=True),
        "luminovo_api_base_url": _get_env("LUMINOVO_API_BASE_URL", "https://api.luminovo.com"),
        "luminovo_use_token_directly": _get_env("LUMINOVO_USE_TOKEN_DIRECTLY", "false").lower() in ("1", "true", "yes"),

        # File paths
        "input_file_path": _get_env("INPUT_FILE_PATH", required=True),
        "log_file_path": log_path or "logs/sync.log",

        # Data mapping (for different customer ERP column names)
        "column_mapping": _load_column_mapping(),

        # Supplier/inventory settings (for internal inventory)
        "supplier_type": _get_env("SUPPLIER_TYPE", "Internal"),
        "supplier_number": _get_env("SUPPLIER_NUMBER", ""),
        "supplier_name": _get_env("SUPPLIER_NAME", "Main Warehouse"),
        "inventory_site": _get_env("INVENTORY_SITE", ""),

        # Currency and import context
        "currency": _get_env("CURRENCY", "EUR"),
        "import_context": _get_env("IMPORT_CONTEXT", "ERP Daily Sync"),

        # Retry settings
        "max_retries": int(_get_env("MAX_RETRIES", "3")),
        "retry_delay_seconds": float(_get_env("RETRY_DELAY_SECONDS", "2.0")),
        "request_timeout_seconds": int(_get_env("REQUEST_TIMEOUT_SECONDS", "30") or "30"),

        # Batch size for API (Luminovo may have limits)
        "batch_size": int(_get_env("BATCH_SIZE", "100")),

        # Logging
        "log_level": _get_env("LOG_LEVEL", "INFO"),
    }
