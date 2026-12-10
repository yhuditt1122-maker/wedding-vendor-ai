"""Structured data types used across wedding-vendor-ai modules."""

from dataclasses import dataclass, field
from typing import Optional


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


@dataclass
class BudgetSummary:
    """Calculated budget and remaining balance details."""

    total_budget: float
    committed_amount: float
    remaining_balance: float
    overrun_amount: float
    unknown_amount_vendors: list[str] = field(default_factory=list)
