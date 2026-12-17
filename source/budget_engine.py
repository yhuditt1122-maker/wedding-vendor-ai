"""All budget arithmetic. Ordinary code, no AI."""

from typing import Optional

from source.models import BudgetSummary, ContractTerms, BudgetStatus, VendorRecord

UNKNOWN_VENDOR = "Unnamed vendor"


def contract_commitment(contract: ContractTerms, guest_count: Optional[int] = None) -> Optional[float]:
    """What the couple owes under one contract, or None if it cannot be known.

    A stated total wins. Otherwise the price per guest is multiplied by the
    guest count, but never by less than the contract's minimum; with no guest
    count, by the minimum itself.
    """
    if contract.total_amount is not None:
        return contract.total_amount
    if contract.price_per_guest is None:
        return None
    billable = [n for n in (guest_count, contract.minimum_guests) if n is not None]
    if not billable:
        return None
    return contract.price_per_guest * max(billable)


def calculate_remaining_balance(
    total_budget: float,
    contracts: list[ContractTerms],
    guest_count: Optional[int] = None,
) -> BudgetSummary:
    committed = 0.0
    unknown: list[str] = []
    for contract in contracts:
        amount = contract_commitment(contract, guest_count)
        if amount is None:
            unknown.append(contract.vendor_name or UNKNOWN_VENDOR)
        else:
            committed += amount
    remaining = total_budget - committed
    overrun = abs(remaining) if remaining < 0 else 0.0
    return BudgetSummary(
        total_budget=total_budget,
        committed_amount=committed,
        remaining_balance=max(remaining, 0.0),
        overrun_amount=overrun,
        unknown_amount_vendors=unknown,
    )


def paid_to_vendor(record: VendorRecord) -> float:
    """The sum of a vendor's payments marked paid."""
    return sum(p.amount for p in record.payments if p.paid)


def vendor_left_to_pay(record: VendorRecord, guest_count: Optional[int] = None) -> Optional[float]:
    """The vendor's total less what was paid to it, or None if the total is unknown."""
    amount = contract_commitment(record.terms, guest_count)
    if amount is None:
        return None
    return amount - paid_to_vendor(record)


def budget_status(
    records: list[VendorRecord],
    total_budget: Optional[float] = None,
    guest_count: Optional[int] = None,
) -> BudgetStatus:
    """Committed, paid and left to pay across the stored vendors, and how
    the commitment stands against the budget.

    What is left to pay is counted per vendor, and only for vendors whose
    amount is known: a payment to a vendor of unknown amount is still paid,
    but says nothing about what remains. With no budget stored, the
    remaining budget and the overrun are None.
    """
    committed = 0.0
    paid = 0.0
    left = 0.0
    unknown: list[str] = []
    for record in records:
        paid += paid_to_vendor(record)
        amount = contract_commitment(record.terms, guest_count)
        if amount is None:
            unknown.append(record.terms.vendor_name or UNKNOWN_VENDOR)
        else:
            committed += amount
            left += vendor_left_to_pay(record, guest_count)
    remaining = overrun = None
    if total_budget is not None:
        remaining = max(total_budget - committed, 0.0)
        overrun = max(committed - total_budget, 0.0)
    return BudgetStatus(
        committed=committed,
        paid=paid,
        left_to_pay=left,
        total_budget=total_budget,
        remaining_budget=remaining,
        overrun=overrun,
        unknown_amount_vendors=unknown,
    )
