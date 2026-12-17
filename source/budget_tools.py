"""The functions the model may call. Ordinary code, no AI.

Each returns plain data (dicts and lists that json.dumps accepts), never
sentences for the couple. Every number comes from budget_engine.py; every
record comes from storage.py. Payments are read only from
VendorRecord.payments (see design/modules.md, "Payments have one source").

Only the model reads what these functions return, so amounts and dates
come out already formatted for display ("12,000 ₪", "1.5.2027"). The
model copies them as they are and never has to touch a number.
budget_engine.py and main.py keep working with real numbers.
"""

import dataclasses
from datetime import date
from pathlib import Path
from typing import Optional

from source.budget_engine import budget_status, vendor_left_to_pay
from source.models import Payment
from source.storage import WEDDING_FILE, AmbiguousVendorName, find_vendor, load_wedding

BUDGET_AMOUNTS = ("committed", "paid", "left_to_pay", "total_budget", "remaining_budget", "overrun")


def shekels(amount: Optional[float]) -> Optional[str]:
    """12000.0 -> "12,000 ₪"; agorot are shown only when there are any."""
    if amount is None:
        return None
    if amount == int(amount):
        return f"{int(amount):,} ₪"
    return f"{amount:,.2f} ₪"


def israeli_date(iso: Optional[str]) -> Optional[str]:
    """"2027-05-01" -> "1.5.2027". A value that is not a date is left as it is."""
    if iso is None:
        return None
    try:
        d = date.fromisoformat(iso)
    except ValueError:
        return iso
    return f"{d.day}.{d.month}.{d.year}"


def _payment(payment: Payment) -> dict:
    return {
        "description": payment.description,
        "amount": shekels(payment.amount),
        "due_date": israeli_date(payment.due_date),
        "due_rule": payment.due_rule,
        "paid": payment.paid,
    }


def get_budget_status(path: Path = WEDDING_FILE) -> dict:
    """Committed, paid and left to pay over all stored vendors, the budget,
    what remains of it and any overrun, and the vendors whose amount is
    unknown (they are not in committed, left_to_pay or the budget figures)."""
    wedding = load_wedding(path)
    status = dataclasses.asdict(budget_status(wedding.vendors, wedding.total_budget))
    for key in BUDGET_AMOUNTS:
        status[key] = shekels(status[key])
    return status


def get_vendor_details(vendor_name: str, path: Path = WEDDING_FILE) -> dict:
    """One vendor's contract terms and payments.

    A part of a name finds the vendor if exactly one name contains it.
    If several do, returns an error with the candidates; if none does, an
    error with the names that exist. The model is never left to guess.

    match says how the vendor was found, so a name that differs from the
    one asked for comes with its reason.
    """
    wedding = load_wedding(path)
    try:
        record = find_vendor(wedding, vendor_name, partial=True)
    except AmbiguousVendorName as error:
        return {
            "error": "several vendors match",
            "vendor_name": vendor_name,
            "candidates": error.candidates,
        }
    if record is None:
        return {
            "error": "vendor not found",
            "vendor_name": vendor_name,
            "known_vendors": [v.terms.vendor_name for v in wedding.vendors],
        }
    terms = record.terms
    exact = terms.vendor_name == vendor_name.strip()
    return {
        "vendor_name": terms.vendor_name,
        "match": "exact name" if exact else "part of the name: the only vendor whose name contains it",
        "total_amount": shekels(terms.total_amount),
        "total_amount_source": terms.total_amount_source,
        "price_per_guest": shekels(terms.price_per_guest),
        "minimum_guests": terms.minimum_guests,
        "capacity": terms.capacity,
        "next_due_date": israeli_date(terms.next_due_date),
        # The parser summarises the clause in one sentence; it is not a quote.
        "cancellation_policy_summary": terms.cancellation_policy,
        "payments": [_payment(p) for p in record.payments],
    }


def list_unpaid_payments(path: Path = WEDDING_FILE) -> list[dict]:
    """What is left to pay each vendor, and when the contract says it is due.

    left_to_pay is the vendor's total less what was paid to it, the same
    figure budget_status adds up, so the two tools cannot disagree. It is
    derived, not a payment the contract lists: the contracts' payment
    schedules are not extracted yet (see design/modules.md, "What is left
    to pay"). A vendor paid in full is left out. A vendor whose total is
    unknown is listed with amount_known false, never left out.
    """
    unpaid = []
    for record in load_wedding(path).vendors:
        left = vendor_left_to_pay(record)
        if left is not None and left <= 0:
            continue
        unpaid.append({
            "vendor_name": record.terms.vendor_name,
            "amount_known": left is not None,
            "left_to_pay": shekels(left),
            "next_due_date": israeli_date(record.terms.next_due_date),
        })
    return unpaid
