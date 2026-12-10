from source.budget_engine import calculate_remaining_balance, contract_commitment
from source.contract_parser import extract_contract_terms

def run_scenario_1() -> None:
    raw_budget = input('Enter total wedding budget (or press Enter to exit): ').strip()
    if not raw_budget:
        return
    total_budget = float(raw_budget)
    contract_text = input('Paste vendor contract details: ').strip()
    contract = extract_contract_terms(contract_text)
    summary = calculate_remaining_balance(total_budget, [contract])
    amount = contract_commitment(contract)
    if amount is None:
        shown = 'UNKNOWN'
    elif contract.total_amount is None:
        shown = f'{amount} ({contract.price_per_guest} per guest x minimum {contract.minimum_guests})'
    else:
        shown = f'{amount}'
    print(f'Vendor: {contract.vendor_name} | Total contract: {shown}')
    print(f'Committed: {summary.committed_amount} | Remaining budget: {summary.remaining_balance} | Overrun: {summary.overrun_amount}')
    if summary.unknown_amount_vendors:
        print('Not counted (amount unknown): ' + ', '.join(summary.unknown_amount_vendors))
        print('The figures above do not include these vendors.')

if __name__ == '__main__':
    run_scenario_1()
