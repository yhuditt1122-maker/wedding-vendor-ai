import json
from typing import Union

from source.assistant import answer_question
from source.budget_engine import budget_status, contract_commitment
from source.conflicts import find_conflicts
from source.contract_parser import ask_couple_for_total, extract_contract_terms
from source.models import CapacityConflict, ContractTerms, CountDeadlineConflict, VendorRecord
from source.storage import WEDDING_FILE, load_wedding, set_total_budget, upsert_vendor


def ask_in_terminal(question: str) -> str:
    print(f'Assistant: {question}')
    return input('You: ')


def ask_same_vendor(new_name: str, stored_name: str) -> bool:
    """Ask until the answer is כן or לא: a merge needs an explicit yes."""
    while True:
        answer = input(f'Is "{new_name}" the same vendor as "{stored_name}" already saved? (כן/לא) ').strip()
        if answer in ('כן', 'לא'):
            return answer == 'כן'


def fill_missing_total(contract: ContractTerms, contract_text: str, ask_couple) -> None:
    """Scenario 2: the code, not the model, decides that the amount is missing.

    If the couple states a total, record it and mark it as theirs.
    """
    if contract_commitment(contract) is not None:
        return
    stated = ask_couple_for_total(contract, contract_text, ask_couple)
    if stated is not None:
        contract.total_amount = stated
        contract.total_amount_source = 'couple'


def describe_conflict(conflict: Union[CapacityConflict, CountDeadlineConflict]) -> str:
    """Scenario 3: the wording of a conflict; the numbers come from conflicts.py."""
    if isinstance(conflict, CountDeadlineConflict):
        return (f'Conflict: {conflict.early_vendor_name} needs the final guest count '
                f'{conflict.early_days_before} days before the event, '
                f'but {conflict.late_vendor_name} only {conflict.late_days_before} days before: '
                f'the count must be final {conflict.early_days_before} days before the event')
    if conflict.extra_cost is None:
        cost = 'extra cost UNKNOWN (no price per guest in the contract)'
    else:
        cost = f'extra cost {conflict.extra_cost}'
    return (f'Conflict: {conflict.caterer_name} charges for at least {conflict.minimum} guests, '
            f'but {conflict.venue_name} seats {conflict.seats}: '
            f'{conflict.gap} portions with no seat, {cost}')


def run_scenario_1() -> None:
    total_budget = load_wedding().total_budget
    if total_budget is None:
        raw_budget = input('Enter total wedding budget (or press Enter to exit): ').strip()
        if not raw_budget:
            return
        total_budget = float(raw_budget)
        set_total_budget(total_budget)
    else:
        print(f'Wedding budget: {total_budget} (saved)')
    # Contracts not saved (no vendor name) still count in this run's summary.
    unsaved = []
    while True:
        contract_text = input('Paste vendor contract details (or press Enter when done): ').strip()
        if not contract_text:
            break
        contract = extract_contract_terms(contract_text)
        fill_missing_total(contract, contract_text, ask_in_terminal)

        amount = contract_commitment(contract)
        if amount is None:
            shown = 'UNKNOWN'
        elif contract.total_amount is None:
            shown = f'{amount} ({contract.price_per_guest} per guest x minimum {contract.minimum_guests})'
        elif contract.total_amount_source == 'couple':
            shown = f'{amount} (stated by the couple, NOT in the contract)'
        else:
            shown = f'{amount}'
        print(f'Vendor: {contract.vendor_name} | Total contract: {shown}')

        try:
            upsert_vendor(
                contract,
                confirm_same_vendor=lambda stored_name: ask_same_vendor(contract.vendor_name, stored_name),
            )
            print(f'Saved to {WEDDING_FILE}')
        except ValueError as error:
            print(f'Not saved: {error}')
            unsaved.append(VendorRecord(terms=contract))

    records = load_wedding().vendors + unsaved
    for conflict in find_conflicts(records):
        print(describe_conflict(conflict))
    status = budget_status(records, total_budget)
    print(f'All vendors: committed {status.committed} | paid {status.paid} | left to pay {status.left_to_pay}')
    print(f'Budget {status.total_budget}: remaining {status.remaining_budget} | overrun {status.overrun}')
    if status.unknown_amount_vendors:
        print('Not counted (amount unknown): ' + ', '.join(status.unknown_amount_vendors))
        print('The figures above do not include these vendors.')

    ask_questions()


def ask_questions() -> None:
    """Answer the couple's questions until they write יציאה."""
    while True:
        question = input('\nQuestion (יציאה to exit): ').strip()
        if question == 'יציאה':
            return
        if not question:
            continue
        try:
            answer = answer_question(question)
        except RuntimeError as error:
            print(f'No answer: {error}')
            continue
        # The tool line shows the mechanism in the demo; it is not part of
        # the answer to the couple.
        for call in answer.tool_calls:
            print(f'[tool] {call.name}({json.dumps(call.args, ensure_ascii=False)})')
        print(answer.text)


if __name__ == '__main__':
    run_scenario_1()
