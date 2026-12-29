"""Contradictions between stored contracts. Ordinary code, no AI.

Returns numbers only: the wording belongs to whoever shows them.
"""

from source.budget_engine import UNKNOWN_VENDOR
from source.models import Conflict, VendorRecord

MINIMUM_OVER_CAPACITY = "minimum_over_capacity"


def find_conflicts(records: list[VendorRecord]) -> list[Conflict]:
    """Where the guests one contract charges for do not fit in another.

    The smallest capacity and the largest minimum decide, so there is at
    most one conflict of this kind. If no contract states a capacity, or
    none states a minimum, there is nothing to compare and no conflict.
    """
    with_capacity = [r.terms for r in records if r.terms.capacity is not None]
    with_minimum = [r.terms for r in records if r.terms.minimum_guests is not None]
    if not with_capacity or not with_minimum:
        return []
    venue = min(with_capacity, key=lambda terms: terms.capacity)
    caterer = max(with_minimum, key=lambda terms: terms.minimum_guests)
    gap = caterer.minimum_guests - venue.capacity
    if gap <= 0:
        return []
    price = caterer.price_per_guest
    return [Conflict(
        kind=MINIMUM_OVER_CAPACITY,
        venue_name=venue.vendor_name or UNKNOWN_VENDOR,
        caterer_name=caterer.vendor_name or UNKNOWN_VENDOR,
        seats=venue.capacity,
        minimum=caterer.minimum_guests,
        gap=gap,
        extra_cost=None if price is None else gap * price,
    )]
