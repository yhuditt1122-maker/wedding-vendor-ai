"""The functions the model may call. Ordinary code, except for the notes
write_wedding_summary asks summary_notes.py for.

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
import logging
from pathlib import Path
from typing import Optional

from source.budget_engine import budget_status, vendor_left_to_pay
from source.display import TYPE_IN_HEBREW, next_due, shekels
from source.models import Payment
from source.name_fix import fix_vendor_names
from source.storage import WEDDING_FILE, AmbiguousVendorName, find_vendor, load_wedding
from source.summary import SUMMARY_FILE, build_summary, summary_text, write_summary
from source.summary_notes import NotesError, choose_notes

log = logging.getLogger(__name__)

BUDGET_AMOUNTS = ("committed", "paid", "left_to_pay", "total_budget", "remaining_budget", "overrun")


def _payment(payment: Payment) -> dict:
    return {
        "description": payment.description,
        "amount": shekels(payment.amount),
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


def get_vendor_details(
    vendor_name: Optional[str] = None,
    vendor_type: Optional[str] = None,
    path: Path = WEDDING_FILE,
) -> dict:
    """One vendor's contract terms and payments, found by name or by type.

    A type is matched exactly, and is the one used if both are given. One
    vendor of that type is found; several return the same error as several
    names; none returns an error with the types that are stored, and the
    vendors that have no type. "other"
    finds nobody: it says only that the type was unclear, so the one vendor
    stored with it need not be the one the couple meant.

    A part of a name finds the vendor if exactly one name contains it.
    If several do, returns an error with the candidates; if none does, an
    error with the names that exist. The model is never left to guess.

    match says how the vendor was found, so a name that differs from the
    one asked for comes with its reason.
    """
    wedding = load_wedding(path)
    if vendor_type:
        type_shown = TYPE_IN_HEBREW.get(vendor_type, vendor_type)
        matches = [v for v in wedding.vendors
                   if v.terms.vendor_type == vendor_type and vendor_type != "other"]
        if len(matches) > 1:
            return {
                "error": "several vendors match",
                "vendor_type": type_shown,
                "candidates": [v.terms.vendor_name for v in matches],
            }
        if not matches:
            stored = {v.terms.vendor_type for v in wedding.vendors}
            stored_types = [shown for t, shown in TYPE_IN_HEBREW.items() if t in stored]
            # Stored before types existed, so the one the couple means may
            # be among them.
            untyped = [v.terms.vendor_name for v in wedding.vendors if v.terms.vendor_type is None]
            result = {"error": "no vendor of this type", "vendor_type": type_shown}
            # An empty list is left out: the model words it ("the types are empty").
            if stored_types:
                result["stored_types"] = stored_types
            if untyped:
                result["vendors_without_a_type"] = untyped
            return result
        record = matches[0]
        match = "vendor type: the only vendor of this type"
    else:
        try:
            record = find_vendor(wedding, vendor_name or "", partial=True)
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
        exact = record.terms.vendor_name == vendor_name.strip()
        match = "exact name" if exact else "part of the name: the only vendor whose name contains it"
    terms = record.terms
    return {
        "vendor_name": terms.vendor_name,
        "vendor_type": TYPE_IN_HEBREW.get(terms.vendor_type),
        "match": match,
        "total_amount": shekels(terms.total_amount),
        "total_amount_source": terms.total_amount_source,
        # The same figure list_unpaid_payments gives. Without it the model
        # would have to subtract what was paid from the total.
        "left_to_pay": shekels(vendor_left_to_pay(record)),
        "price_per_guest": shekels(terms.price_per_guest),
        "minimum_guests": terms.minimum_guests,
        "capacity": terms.capacity,
        "next_due": next_due(terms),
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
            "next_due": next_due(record.terms),
        })
    return unpaid


NOTES_UNAVAILABLE = "לא הצלחנו להכין הערות הפעם. שאר הסיכום מלא."


def write_wedding_summary(path: Path = WEDDING_FILE) -> dict:
    """Write the summary file beside the wedding file; return where it is,
    how many vendors are in it, and the notes as they were written there.

    The notes are an extra: if the model gives none that can be used, the
    file is still written, and says so in their place. A misspelled vendor
    name in a note is put right as in an answer; name_fixes counts them.

    notes is for whoever shows them, and name_fixes for measuring.
    assistant.py takes both out of what the model sees.
    """
    summary = build_summary(load_wedding(path))
    notes = []
    name_fixes = 0
    if summary.vendors:  # with no vendors there is nothing to point out
        try:
            names = [vendor.name for vendor in summary.vendors]
            for note in choose_notes(summary_text(summary)):
                fixed, count = fix_vendor_names(note, names)
                notes.append(fixed)
                name_fixes += count
        except NotesError as error:
            log.warning("summary written without notes: %s", error)
            notes = [NOTES_UNAVAILABLE]
    written = write_summary(summary, path.with_name(SUMMARY_FILE.name), notes)
    # Forward slashes: a backslash is doubled in JSON, and the model would
    # copy it doubled.
    return {
        "file": written.as_posix(),
        "vendor_count": len(summary.vendors),
        "notes": notes,
        "name_fixes": name_fixes,
    }
