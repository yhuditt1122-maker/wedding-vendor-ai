"""Save and read the couple's wedding: its budget and its vendors. Ordinary code, no AI.

Everything lives in one file, data/wedding.json at the project root, so it
is read in one load and written in one save and can never be half updated.
That file is the couple's data, not code, and is kept out of git.
"""

import dataclasses
import os
from pathlib import Path
from typing import Optional

from source.models import ContractTerms, Payment, VendorRecord, Wedding

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
WEDDING_FILE = DATA_DIR / "wedding.json"


def _key(name: str) -> str:
    return name.strip()


def load_wedding(path: Path = WEDDING_FILE) -> Wedding:
    """The stored wedding; an empty one if nothing has been saved yet."""
    if not path.exists():
        return Wedding()
    return Wedding.model_validate_json(path.read_bytes())


def save_wedding(wedding: Wedding, path: Path = WEDDING_FILE) -> None:
    """Write the whole wedding, creating the data folder if it is missing.

    The file is written beside the old one and then swapped in, so a crash
    mid-write never leaves the couple with half a file.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(wedding.model_dump_json(indent=2), encoding="utf-8")
    os.replace(tmp, path)


class AmbiguousVendorName(ValueError):
    """A partial name that matches more than one stored vendor."""

    def __init__(self, name: str, candidates: list[str]):
        super().__init__(f"'{name}' matches several vendors: {', '.join(candidates)}")
        self.candidates = candidates


def find_vendor(wedding: Wedding, name: str, partial: bool = False) -> Optional[VendorRecord]:
    """The vendor with this name, ignoring surrounding spaces.

    With partial=True and no exact match, a vendor whose name contains the
    given text is found if it is the only one; if several contain it,
    AmbiguousVendorName lists them. This is ordinary code, so the same
    text always finds the same vendor. upsert_vendor never matches
    partially: saving "שפע" must not overwrite "שפע קייטרינג".
    """
    key = _key(name)
    if not key:
        return None
    for record in wedding.vendors:
        if _key(record.terms.vendor_name or "") == key:
            return record
    if not partial:
        return None
    matches = [r for r in wedding.vendors if key in (r.terms.vendor_name or "")]
    if len(matches) > 1:
        raise AmbiguousVendorName(name, [r.terms.vendor_name for r in matches])
    return matches[0] if matches else None


def set_total_budget(amount: float, path: Path = WEDDING_FILE) -> Wedding:
    wedding = load_wedding(path)
    wedding.total_budget = amount
    save_wedding(wedding, path)
    return wedding


def upsert_vendor(terms: ContractTerms, path: Path = WEDDING_FILE) -> VendorRecord:
    """Add a vendor, or replace the terms of the stored vendor with that name.

    On a vendor's first save, the contract's paid_amount becomes one Payment.
    From then on payments is the only record of what was paid: an update
    replaces the terms but keeps the stored payments, and paid_amount is
    never stored, so no second number can contradict them.
    """
    if not terms.vendor_name or not _key(terms.vendor_name):
        raise ValueError("A vendor cannot be saved without a name.")
    stored_terms = dataclasses.replace(
        terms, vendor_name=_key(terms.vendor_name), paid_amount=None
    )

    wedding = load_wedding(path)
    record = find_vendor(wedding, terms.vendor_name)
    if record is None:
        payments = []
        if terms.paid_amount is not None and terms.paid_amount > 0:
            payments.append(
                Payment(
                    amount=terms.paid_amount,
                    # Values the code creates are in Hebrew from the start.
                    description="תשלום ששולם, לפי החוזה",
                    paid=True,
                )
            )
        record = VendorRecord(terms=stored_terms, payments=payments)
        wedding.vendors.append(record)
    else:
        record.terms = stored_terms

    save_wedding(wedding, path)
    return record
