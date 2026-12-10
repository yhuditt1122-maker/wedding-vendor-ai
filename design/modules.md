# Modules

| Module | Responsibility | Status |
| --- | --- | --- |
| source/main.py | The terminal interface the couple uses | exists |
| source/models.py | Shared types: ContractTerms, BudgetSummary, VendorRecord, Payment | exists, needs normalized fields |
| source/contract_parser.py | One LLM call: a contract's terms as typed quantities | exists as a stub |
| source/budget_engine.py | All budget arithmetic. Ordinary code, no AI | exists |
| source/conflicts.py | Compare a new contract with the stored ones | to build |
| source/storage.py | Save and read vendor records and their payments | to build |
| source/budget_tools.py | Tool definitions and dispatch for the LLM | to build |

Information flow: main.py calls contract_parser.py for a pasted
contract, then conflicts.py to check it against what storage.py holds,
then budget_engine.py for the figures.

Only contract_parser.py and, later, budget_tools.py talk to the model.
Every other module is ordinary deterministic code. A module that needs a
number gets it from budget_engine.py and never computes it itself.
