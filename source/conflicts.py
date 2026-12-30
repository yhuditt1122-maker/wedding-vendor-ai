"""Contradictions between stored contracts. Ordinary code, no AI.

Returns numbers only: the wording belongs to whoever shows them.
"""

from typing import Union

from source.budget_engine import UNKNOWN_VENDOR
from source.models import CapacityConflict, CountDeadlineConflict, VendorRecord

MINIMUM_OVER_CAPACITY = "minimum_over_capacity"


def find_conflicts(
    records: list[VendorRecord],
) -> list[Union[CapacityConflict, CountDeadlineConflict]]:
    """Every contradiction between the vendors' contracts."""
    return _capacity_conflicts(records) + _count_deadline_conflicts(records)


def _capacity_conflicts(records: list[VendorRecord]) -> list[CapacityConflict]:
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
    return [CapacityConflict(
        kind=MINIMUM_OVER_CAPACITY,
        venue_name=venue.vendor_name or UNKNOWN_VENDOR,
        caterer_name=caterer.vendor_name or UNKNOWN_VENDOR,
        seats=venue.capacity,
        minimum=caterer.minimum_guests,
        gap=gap,
        extra_cost=None if price is None else gap * price,
    )]


def _count_deadline_conflicts(records: list[VendorRecord]) -> list[CountDeadlineConflict]:
    """Where vendors need the final guest count at different times.

    The binding deadline is the earliest one: the most days before the
    event. It is set against the latest one, so there is at most one
    conflict of this kind however many vendors have a deadline. One
    deadline alone, or equal ones, are no conflict.
    """
    with_deadline = [r.terms for r in records if r.terms.final_count_days_before is not None]
    if not with_deadline:
        return []
    early = max(with_deadline, key=lambda terms: terms.final_count_days_before)
    late = min(with_deadline, key=lambda terms: terms.final_count_days_before)
    if early.final_count_days_before == late.final_count_days_before:
        return []
    return [CountDeadlineConflict(
        early_vendor_name=early.vendor_name or UNKNOWN_VENDOR,
        early_days_before=early.final_count_days_before,
        late_vendor_name=late.vendor_name or UNKNOWN_VENDOR,
        late_days_before=late.final_count_days_before,
    )]
