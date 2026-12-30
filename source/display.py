"""How stored values look to the couple: amounts, dates and vendor types.

Used by the tools the model calls and by the summary file, so both show
the same value the same way. Ordinary code, no AI; nothing is computed.
"""

from datetime import date
from typing import Optional, Union

from source.models import ContractTerms, VendorSummary

# The stored types as the couple reads them, so the model copies a Hebrew
# word and never shows or translates an internal value.
TYPE_IN_HEBREW = {
    "venue": "אולם",
    "catering": "קייטרינג",
    "photographer": "צילום",
    "music": "מוזיקה",
    "flowers": "פרחים",
    "other": "אחר",
}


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


def next_due(vendor: Union[ContractTerms, VendorSummary]) -> Optional[str]:
    """When the next payment is due: the date, or else the contract's own words."""
    return israeli_date(vendor.next_due_date) or vendor.next_due_rule
