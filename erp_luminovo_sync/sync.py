#!/usr/bin/env python3
"""
ERP to Luminovo Stock Sync - Main entry point.
Synchronizes stock levels from ERP export file to Luminovo.
"""

import logging
import sys
from pathlib import Path

from .config import load_config
from .data_processor import load_and_clean_data
from .luminovo_client import LuminovoAPIError, LuminovoClient
from .setup_logging import setup_logging
from .transform import record_to_offer


def run_sync() -> int:
    """
    Execute the full sync: load config, clean data, transform, push to API.
    Returns exit code (0 = success, non-zero = failure).
    """
    logger = logging.getLogger("sync")

    try:
        config = load_config()
    except ValueError as e:
        logging.error("Configuration error: %s", e)
        return 1

    log_path = config["log_file_path"]
    log_level = config.get("log_level", "INFO")
    setup_logging(log_path, log_level)

    logger.info("=== ERP to Luminovo Sync started ===")

    # ================================================
    # 1. Load and clean data
    # ================================================
    input_path = config["input_file_path"]
    if not Path(input_path).exists():
        logger.error("Input file not found: %s", input_path)
        return 1

    try:
        records, stats = load_and_clean_data(
            input_path,
            config["column_mapping"],
        )
    except Exception as e:
        logger.exception("Data loading/cleaning failed: %s", e)
        return 1

    if not records:
        logger.warning("No valid records to sync. Check input file and column mapping.")
        return 0  # Not a crash - just nothing to do

    # ================================================
    # 2. Transform to Luminovo format
    # ================================================
    offers = []
    for rec in records:
        offer = record_to_offer(
            rec,
            currency=config["currency"],
            supplier_type=config["supplier_type"],
            supplier_number=config["supplier_number"],
            supplier_name=config["supplier_name"],
            inventory_site=config["inventory_site"],
        )
        offers.append(offer)

    # import json
    # for i, offer in enumerate(offers):
    #     print(f"\n--- Offer {i + 1} ---")
    #     print(json.dumps(offer, indent=2))
    #     print("\n")
    # return 0

    # ================================================
    # 3. Push to API in batches
    # ================================================
    client = LuminovoClient(
        api_token=config["luminovo_api_token"],
        base_url=config["luminovo_api_base_url"],
        max_retries=config["max_retries"],
        retry_delay=config["retry_delay_seconds"],
        timeout=config["request_timeout_seconds"],
        use_token_directly=config.get("luminovo_use_token_directly", False),
    )

    batch_size = config["batch_size"]
    all_responses: list[dict] = []
    success_count = 0
    error_count = 0

    for i in range(0, len(offers), batch_size):
        batch = offers[i : i + batch_size]
        batch_num = (i // batch_size) + 1
        total_batches = (len(offers) + batch_size - 1) // batch_size

        try:
            responses = client.import_offers(batch, config["import_context"])
            all_responses.extend(responses)

            for r in responses:
                status = r.get("status", 0)
                if status == 200:
                    success_count += 1
                else:
                    error_count += 1
                    part = r.get("part", r.get("key", {}).get("part", "?"))
                    desc = r.get("description", r.get("error_code", "Unknown error"))
                    logger.warning("Offer failed for part %s: %s (status=%s)", part, desc, status)

            logger.info("Batch %d/%d: %d offers sent", batch_num, total_batches, len(batch))

        except LuminovoAPIError as e:
            logger.exception("API error on batch %d: %s (status=%s)", batch_num, e, e.status_code)
            return 1

    logger.info(
        "=== Sync complete: %d succeeded, %d failed, %d skipped (invalid/duplicate) ===",
        success_count,
        error_count,
        stats["invalid_rows_skipped"] + stats["duplicates_skipped"] + stats["empty_rows_skipped"] + stats["header_artifacts_skipped"],
    )
    return 0


if __name__ == "__main__":
    sys.exit(run_sync())
