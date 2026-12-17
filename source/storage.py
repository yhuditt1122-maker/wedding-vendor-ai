"""Save and read the couple's vendor records. Ordinary code, no AI.

The records live in data/vendors.json at the project root. That file is the
couple's data, not code, and is kept out of git.
"""

import dataclasses
import os
from pathlib import Path
from typing import Optional

from pydantic import TypeAdapter

from source.models import ContractTerms, Payment, VendorRecord

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
VENDORS_FILE = DATA_DIR / "vendors.json"

_VENDORS = TypeAdapter(list[VendorRecord])


def _key(name: str) -> str:
    return name.strip()


def load_vendors(path: Path = VENDORS_FILE) -> list[VendorRecord]:
    """Every stored vendor; an empty list if nothing has been saved yet."""
    if not path.exists():
        return []
    return _VENDORS.validate_json(path.read_bytes())


def save_vendors(vendors: list[VendorRecord], path: Path = VENDORS_FILE) -> None:
    """Write the whole list, creating the data folder if it is missing.

    The file is written beside the old one and then swapped in, so a crash
    mid-write never leaves the couple with half a file.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(_VENDORS.dump_json(vendors, indent=2))
    os.replace(tmp, path)


def find_vendor(vendors: list[VendorRecord], name: str) -> Optional[VendorRecord]:
    for record in vendors:
        if _key(record.terms.vendor_name or "") == _key(name):
            return record
    return None


def upsert_vendor(terms: ContractTerms, path: Path = VENDORS_FILE) -> VendorRecord:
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

    vendors = load_vendors(path)
    record = find_vendor(vendors, terms.vendor_name)
    if record is None:
        payments = []
        if terms.paid_amount is not None and terms.paid_amount > 0:
            payments.append(
                Payment(
                    amount=terms.paid_amount,
                    description="Paid, as stated in the contract",
                    paid=True,
                )
            )
        record = VendorRecord(terms=stored_terms, payments=payments)
        vendors.append(record)
    else:
        record.terms = stored_terms

    save_vendors(vendors, path)
    return record
