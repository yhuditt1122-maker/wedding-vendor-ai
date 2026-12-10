"""All budget arithmetic. Ordinary code, no AI."""

from typing import Optional

from source.models import BudgetSummary, ContractTerms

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
