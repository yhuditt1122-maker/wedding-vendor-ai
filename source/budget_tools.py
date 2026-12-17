"""The functions the model may call. Ordinary code, no AI.

Each returns plain data (dicts and lists that json.dumps accepts), never
text for the couple. Every number comes from budget_engine.py; every
record comes from storage.py. Payments are read only from
VendorRecord.payments (see design/modules.md, "Payments have one source").
"""

import dataclasses
from pathlib import Path

from source.budget_engine import budget_status
from source.storage import WEDDING_FILE, find_vendor, load_wedding


def get_budget_status(path: Path = WEDDING_FILE) -> dict:
    """Committed, paid and left to pay over all stored vendors, the budget,
    what remains of it and any overrun, and the vendors whose amount is
    unknown (they are not in committed, left_to_pay or the budget figures)."""
    wedding = load_wedding(path)
    return dataclasses.asdict(budget_status(wedding.vendors, wedding.total_budget))


def get_vendor_details(vendor_name: str, path: Path = WEDDING_FILE) -> dict:
    """One vendor's contract terms and payments.

    If no vendor has that name, returns an error with the names that do
    exist, so the caller can correct a misspelling instead of guessing.
    """
    wedding = load_wedding(path)
    record = find_vendor(wedding, vendor_name)
    if record is None:
        return {
            "error": "vendor not found",
            "vendor_name": vendor_name,
            "known_vendors": [v.terms.vendor_name for v in wedding.vendors],
        }
    return record.model_dump(mode="json")


def list_unpaid_payments(path: Path = WEDDING_FILE) -> list[dict]:
    """Every payment not yet paid, each with its vendor's name."""
    unpaid = []
    for record in load_wedding(path).vendors:
        for payment in record.payments:
            if not payment.paid:
                unpaid.append({
                    "vendor_name": record.terms.vendor_name,
                    "description": payment.description,
                    "amount": payment.amount,
                    "due_date": payment.due_date,
                    "due_rule": payment.due_rule,
                })
    return unpaid
