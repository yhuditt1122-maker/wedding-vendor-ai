"""Save and read the couple's wedding: its budget and its vendors. Ordinary code, no AI.

Everything lives in one file, data/wedding.json at the project root, so it
is read in one load and written in one save and can never be half updated.
That file is the couple's data, not code, and is kept out of git.
"""

import dataclasses
import os
from pathlib import Path
from typing import Callable, Optional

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
    text always finds the same vendor. upsert_vendor uses a partial match
    only to ask the couple: saving "שפע" must not overwrite "שפע קייטרינג"
    unless they confirm it is the same vendor.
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


def _find_similar_vendor(wedding: Wedding, name: str) -> Optional[VendorRecord]:
    """A stored vendor that may be the same one under another name.

    First find_vendor's partial match. It looks for the text as one piece
    inside a stored name, so it misses "קייטרינג שפע" for "שפע קייטרינג" and
    "אולם בית הגפן" for "בית הגפן". If it finds nothing, names are compared
    by words: all the words of one are in the other, in any order. This is
    wider than a lookup may be, so the result is only ever a question to
    the couple. Several matches raise AmbiguousVendorName.
    """
    record = find_vendor(wedding, name, partial=True)
    if record is not None:
        return record
    words = set(name.split())
    matches = []
    for candidate in wedding.vendors:
        stored = set((candidate.terms.vendor_name or "").split())
        if words and stored and (words <= stored or stored <= words):
            matches.append(candidate)
    if len(matches) > 1:
        raise AmbiguousVendorName(name, [r.terms.vendor_name for r in matches])
    return matches[0] if matches else None


def similar_vendor_name(wedding: Wedding, name: Optional[str]) -> Optional[str]:
    """The stored name to ask the couple about before saving under this name.

    None when there is nothing to ask: the name is stored exactly, no stored
    name is similar, or several are. upsert_vendor asks by this same rule,
    so a caller can ask first and pass it the answer.
    """
    if not name or find_vendor(wedding, name) is not None:
        return None
    try:
        similar = _find_similar_vendor(wedding, name)
    except AmbiguousVendorName:
        return None
    return similar.terms.vendor_name if similar is not None else None


def _merge_terms(stored: ContractTerms, new: ContractTerms) -> ContractTerms:
    """The stored terms updated with every new value that is not None.

    The stored vendor name is kept. A new vendor_type of "other" says only
    that the new text was not clear, so it does not replace a stored type.
    A due date and a due rule are never both kept, and the date wins: a new
    date clears a stored rule, and a new rule does not replace a stored date.
    """
    changes = {
        f.name: getattr(new, f.name)
        for f in dataclasses.fields(new)
        if f.name != "vendor_name" and getattr(new, f.name) is not None
    }
    if new.vendor_type == "other" and stored.vendor_type is not None:
        del changes["vendor_type"]
    merged = dataclasses.replace(stored, **changes)
    if merged.next_due_date is not None:
        merged.next_due_rule = None
    return merged


def set_total_budget(amount: float, path: Path = WEDDING_FILE) -> Wedding:
    wedding = load_wedding(path)
    wedding.total_budget = amount
    save_wedding(wedding, path)
    return wedding


def upsert_vendor(
    terms: ContractTerms,
    path: Path = WEDDING_FILE,
    confirm_same_vendor: Optional[Callable[[str], bool]] = None,
) -> VendorRecord:
    """Add a vendor, or update the terms of the stored vendor with that name.

    When no stored name is exactly this one but a single vendor has a
    similar name, confirm_same_vendor is called with the stored name. True
    updates that vendor, which keeps its stored name. In every other case,
    including several similar names or no confirm_same_vendor, the vendor
    is added as new: two vendors are never merged without confirmation.

    An update never erases: a new value of None keeps the stored one, and
    so does a vendor_type of "other" when a type is stored.

    On a vendor's first save, the contract's paid_amount becomes one Payment.
    From then on payments is the only record of what was paid: an update
    changes the terms but keeps the stored payments, and paid_amount is
    never stored, so no second number can contradict them.
    """
    if not terms.vendor_name or not _key(terms.vendor_name):
        raise ValueError("A vendor cannot be saved without a name.")
    stored_terms = dataclasses.replace(
        terms, vendor_name=_key(terms.vendor_name), paid_amount=None
    )

    wedding = load_wedding(path)
    record = find_vendor(wedding, terms.vendor_name)
    if record is None and confirm_same_vendor is not None:
        similar = similar_vendor_name(wedding, terms.vendor_name)
        if similar is not None and confirm_same_vendor(similar):
            record = find_vendor(wedding, similar)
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
        record.terms = _merge_terms(record.terms, stored_terms)

    save_wedding(wedding, path)
    return record
