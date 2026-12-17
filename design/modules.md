# Modules

| Module | Responsibility | Status |
| --- | --- | --- |
| source/main.py | The terminal interface the couple uses | exists |
| source/models.py | Shared types: ContractTerms, BudgetSummary, BudgetStatus, Wedding, VendorRecord, Payment | exists |
| source/contract_parser.py | One LLM call: a contract's terms as typed quantities | exists as a stub |
| source/budget_engine.py | All budget arithmetic. Ordinary code, no AI | exists |
| source/conflicts.py | Compare a new contract with the stored ones | to build |
| source/storage.py | Save and read the wedding (budget, vendors, payments) in data/wedding.json | exists |
| source/budget_tools.py | Tool definitions and dispatch for the LLM | the three functions exist; the model is not connected yet |

Information flow: main.py calls contract_parser.py for a pasted
contract, then conflicts.py to check it against what storage.py holds,
then budget_engine.py for the figures.

Only contract_parser.py and, later, budget_tools.py talk to the model.
Every other module is ordinary deterministic code. A module that needs a
number gets it from budget_engine.py and never computes it itself.

## Stored data

The couple's data is one thing, a wedding, so it is one object in one
file: data/wedding.json at the project root.

    {
      "total_budget": 150000,
      "vendors": [ ... ]
    }

One file means one load and one save, so the budget and the vendors can
never be half updated against each other. Fields the wedding gains later
(the guest count that scenario 3 needs) go in this object, not in a new
file. The file is the couple's data, so data/ is in .gitignore;
save_wedding creates the folder when it is missing.

storage.py offers load_wedding, save_wedding, set_total_budget,
find_vendor and upsert_vendor; the last two work inside the wedding. A
vendor is found by its name, with surrounding spaces ignored. A vendor
with no name is refused, because every nameless vendor would otherwise
share one record. main.py asks the couple for the budget only when none
is stored.

A VendorRecord holds the ContractTerms as extracted and a list of
Payment. A Payment has an amount, a description of what it is for, a
due_date (YYYY-MM-DD) when a calendar date is known, a due_rule with the
due term as the contract words it ("14 days before the event"), and
whether it is paid.

### Payments have one source

`payments` is the only place that says what was paid or is due. On a
vendor's first save, the contract's `paid_amount` becomes one Payment
marked paid, and `paid_amount` is stored as null. An update to a stored
vendor replaces its terms and keeps its payments. Nothing reads
`ContractTerms.paid_amount` after extraction.

So the parser and the contract evaluation set stay as they are, and two
numbers for the same payment can never contradict each other. The tools
in budget_tools.py read and change payments only through
`VendorRecord.payments`, and any total over them is computed in
budget_engine.py.

### The budget figures

budget_engine.budget_status computes every figure the tools report:
committed, paid, left_to_pay, and against the stored budget the
remaining budget and any overrun (both None when no budget is stored).
committed, left_to_pay and the budget figures cover only vendors whose
amount is known; those vendors are listed by name. left_to_pay is
counted per vendor, so a payment to a vendor of unknown amount never
lowers it. The model is given these figures and never compares or adds
numbers itself.
