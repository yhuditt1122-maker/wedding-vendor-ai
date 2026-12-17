"""Structured data types used across wedding-vendor-ai modules."""

from dataclasses import dataclass, field
from typing import Optional

from pydantic import BaseModel, Field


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


class Payment(BaseModel):
    """One payment to a vendor, recorded as given. Nothing here is computed."""

    amount: float
    description: str = Field(description="What the payment is for, e.g. deposit on signing")
    due_date: Optional[str] = Field(None, description="YYYY-MM-DD, only if a calendar date is known")
    due_rule: Optional[str] = Field(None, description="The due term as the contract words it")
    paid: bool = False


class VendorRecord(BaseModel):
    """A stored vendor: its contract terms and its payments.

    payments is the only source for anything about payments. terms.paid_amount
    is turned into a Payment on the vendor's first save and is never read again.
    """

    terms: ContractTerms
    payments: list[Payment] = Field(default_factory=list)
