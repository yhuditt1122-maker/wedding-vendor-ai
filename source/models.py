"""Structured data types used across wedding-vendor-ai modules."""

from dataclasses import dataclass, field
from typing import Literal, Optional, Union

from pydantic import BaseModel, Field

# A closed list, so the model classifies a vendor and never words its type.
VendorType = Literal["venue", "catering", "photographer", "music", "flowers", "other"]


@dataclass
class ContractTerms:
    """Structured terms extracted from a vendor contract.

    A term the contract does not state is None. Nothing here is computed.
    """

    vendor_name: Optional[str]
    total_amount: Optional[float]
    paid_amount: Optional[float]
    next_due_date: Optional[str]
    cancellation_policy: Optional[str]
    price_per_guest: Optional[float] = None
    minimum_guests: Optional[int] = None
    # The most guests the vendor can take (e.g. a hall's seats). Not a minimum.
    capacity: Optional[int] = None
    # Where total_amount came from: "contract", "couple", or None if unknown.
    total_amount_source: Optional[str] = None
    # "other" is a type the contract does not make clear. None is a vendor
    # stored before this field existed.
    vendor_type: Optional[VendorType] = None
    # How many days before the event the vendor needs the final guest count.
    final_count_days_before: Optional[int] = None
    # The next payment's due term as the contract words it ("14 days before
    # the event"), only when there is no next_due_date: never both.
    next_due_rule: Optional[str] = None


@dataclass
class BudgetStatus:
    """The wedding's figures: committed, paid, left to pay, and the budget.

    committed and left_to_pay cover only vendors whose amount is known;
    paid covers every vendor. A vendor with an unknown amount is listed by
    name, because nothing can be said about what is left to pay it.
    remaining_budget and overrun are None when no budget is stored.
    """

    committed: float
    paid: float
    left_to_pay: float
    total_budget: Optional[float]
    remaining_budget: Optional[float]
    overrun: Optional[float]
    unknown_amount_vendors: list[str] = field(default_factory=list)


@dataclass
class CapacityConflict:
    """One contract charges for more guests than another can seat.

    Names and numbers only: no wording.

    extra_cost is None when the caterer's price per guest is unknown.
    """

    kind: str
    venue_name: str
    caterer_name: str
    seats: int
    minimum: int
    gap: int
    extra_cost: Optional[float]


@dataclass
class CountDeadlineConflict:
    """Two vendors need the final guest count at different times.

    Names and numbers only: no wording. The early vendor's deadline is the
    binding one. It has the larger number, because the numbers are days
    before the event.
    """

    early_vendor_name: str
    early_days_before: int
    late_vendor_name: str
    late_days_before: int


class Payment(BaseModel):
    """One payment to a vendor, recorded as given. Nothing here is computed.

    When the next payment is due is in ContractTerms, not here.
    """

    amount: float
    description: str = Field(description="What the payment is for, e.g. deposit on signing")
    paid: bool = False


class VendorRecord(BaseModel):
    """A stored vendor: its contract terms and its payments.

    payments is the only source for anything about payments. terms.paid_amount
    is turned into a Payment on the vendor's first save and is never read again.
    """

    terms: ContractTerms
    payments: list[Payment] = Field(default_factory=list)


class Wedding(BaseModel):
    """Everything stored for one couple: the budget and the vendors."""

    total_budget: Optional[float] = None
    vendors: list[VendorRecord] = Field(default_factory=list)


@dataclass
class VendorSummary:
    """One vendor as the summary file shows it.

    total and left_to_pay are None when the amount is unknown. total_source
    is "contract", "couple", or "minimum" for a price per guest times the
    contract's minimum; None when the total is unknown.
    """

    name: str
    vendor_type: Optional[VendorType]
    total: Optional[float]
    total_source: Optional[str]
    paid: float
    left_to_pay: Optional[float]
    next_due_date: Optional[str]
    next_due_rule: Optional[str]
    cancellation_policy: Optional[str]
    final_count_days_before: Optional[int]


@dataclass
class WeddingSummary:
    """Everything the summary file shows, before any wording.

    unpaid holds the vendors not paid in full, and those whose amount is
    unknown.
    """

    vendors: list[VendorSummary]
    budget: BudgetStatus
    conflicts: list[Union[CapacityConflict, CountDeadlineConflict]]
    unpaid: list[VendorSummary]
