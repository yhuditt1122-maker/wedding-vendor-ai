from source.budget_engine import calculate_remaining_balance, contract_commitment
from source.contract_parser import ask_couple_for_total, extract_contract_terms
from source.models import ContractTerms
from source.storage import VENDORS_FILE, upsert_vendor


def ask_in_terminal(question: str) -> str:
    print(f'Assistant: {question}')
    return input('You: ')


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


def run_scenario_1() -> None:
    raw_budget = input('Enter total wedding budget (or press Enter to exit): ').strip()
    if not raw_budget:
        return
    total_budget = float(raw_budget)
    contract_text = input('Paste vendor contract details: ').strip()
    contract = extract_contract_terms(contract_text)
    fill_missing_total(contract, contract_text, ask_in_terminal)

    summary = calculate_remaining_balance(total_budget, [contract])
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
    print(f'Committed: {summary.committed_amount} | Remaining budget: {summary.remaining_balance} | Overrun: {summary.overrun_amount}')
    if summary.unknown_amount_vendors:
        print('Not counted (amount unknown): ' + ', '.join(summary.unknown_amount_vendors))
        print('The figures above do not include these vendors.')
    try:
        upsert_vendor(contract)
        print(f'Saved to {VENDORS_FILE}')
    except ValueError as error:
        print(f'Not saved: {error}')

if __name__ == '__main__':
    run_scenario_1()
