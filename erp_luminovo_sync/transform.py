"""
Transform cleaned ERP records into Luminovo API offer format.
"""

from typing import Any


def record_to_offer(
    record: dict[str, Any],
    currency: str,
    supplier_type: str,
    supplier_number: str,
    supplier_name: str,
    inventory_site: str,
) -> dict[str, Any]:
    """
    Convert a cleaned ERP record to Luminovo offer/inventory format.
    See: https://docs.luminovo.com - POST /offers/import
    """
    ipn = record["internal_part_number"]
    available_stock = record["available_stock"]
    unit_price = record["unit_price"]
    total_stock = record.get("total_stock")

    # Build supplier object (required)
    supplier: dict[str, Any] = {"type": supplier_type}
    if supplier_type == "Internal":
        if supplier_number:
            supplier["supplier_number"] = supplier_number
        if supplier_name:
            supplier["supplier"] = supplier_name
        if inventory_site:
            supplier["stock_location"] = inventory_site
    else:
        if supplier_number:
            supplier["supplier_number"] = supplier_number
        elif supplier_name:
            supplier["supplier"] = supplier_name
        if inventory_site:
            supplier["stock_location"] = inventory_site

    # Build availability (required: available_stock)
    availability: dict[str, Any] = {
        "available_stock": available_stock,
    }
    if total_stock is not None:
        availability["total_stock"] = total_stock

    # Build prices (required: at least one price break)
    # unit_price from API expects: { amount: string, currency: string }
    prices = [
        {
            "moq": 1,
            "mpq": 1,
            "unit_price": {
                "amount": str(unit_price),
                "currency": currency,
            },
        }
    ]

    offer: dict[str, Any] = {
        "part": ipn,
        "supplier": supplier,
        "availability": availability,
        "prices": prices,
    }

    return offer
