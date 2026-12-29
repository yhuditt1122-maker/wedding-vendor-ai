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

### Saving a vendor under a similar name

`upsert_vendor` looks for the vendor being saved in three steps, in this
order:

1. An exact match on the name, with surrounding spaces ignored. The
   stored vendor is updated and nothing is asked.
2. `find_vendor` with `partial=True`: the new name is contained, as one
   piece, in exactly one stored name.
3. If step 2 finds nothing, a comparison by words: all the words of one
   name are in the other, in any order. This finds "קייטרינג שפע" for
   "שפע קייטרינג", and "אולם בית הגפן" for "בית הגפן", which step 2 misses.

Every match that is not exact needs the couple's explicit confirmation,
through `confirm_same_vendor`. If they confirm, the stored vendor is
updated and keeps its stored name. If they decline, if several vendors
match, or if no `confirm_same_vendor` was passed, a new vendor is added.
So saving "שפע" can never overwrite "שפע קייטרינג" without a yes.

An update never erases: a new value of None keeps the stored one. In the
same way a less exact value does not replace a more exact one: a
`vendor_type` of "other" keeps the type already stored.

Known limits:

- A stored total wins over a new price per guest. When the new contract
  states no total, its None does not overwrite the stored total, and a
  stated total always wins in the budget. If the caterer's price changed,
  the budget is still computed from the old total.
- The comparison by words may suggest different vendors that share
  words. That is why it always asks and never merges on its own.
- A vendor stored with a wrong type cannot be corrected to "other" by
  entering its contract again, because "other" never replaces a stored
  type. Another specific type does replace it.

### Payments have one source

`payments` is the only place that says what was paid or is due. On a
vendor's first save, the contract's `paid_amount` becomes one Payment
marked paid, and `paid_amount` is stored as null. An update to a stored
vendor changes its terms and keeps its payments. Nothing reads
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

### What is left to pay

`list_unpaid_payments` reports, for every vendor not yet paid in full,
what is left to pay it and the contract's `next_due_date` when one is
known. The amount is `budget_engine.vendor_left_to_pay`: the vendor's
total less what was paid to it, the same figure `budget_status` adds up
into left_to_pay. So "who haven't we paid" and "how much is left to
pay" cannot contradict each other. A vendor whose total is unknown is
listed with no amount, never left out.

Before this, the tool listed unpaid Payment records. In the demo data
built through main there were none: a contract's paid deposit becomes a
paid Payment, and nothing records the rest. So the assistant said
nobody was owed anything while the budget showed 62,750 ₪ left to pay.
We did not fix that by saving the balance as an unpaid Payment. A
balance is derived from two numbers; a Payment records what the
contract says.

The real fix is for the parser to extract the contract's payment
schedule, since the deposit and the balance, with their due terms, are
both written in the contract ("היתרה תשולם 14 יום לפני האירוע"). Today
that due term is lost: `next_due_date` holds a calendar date only. That
is module 3 work, and it means running the contract evaluation set
again.

## Calling the model with tools

source/assistant.py makes two calls. In the first, the model only
chooses: it gets the three tools from budget_tools.py with
`tool_choice="required"` and `parallel_tool_calls=False`, and the code
runs the chosen tool through a name-to-function table. In the second,
the model gets the question and the tool's result as plain text, with no
tools, and writes the answer.

### Deviation from the course: the result goes back as text

The course says to add the model's `message` and then a message with
role `tool`, `tool_call_id` and the result. We built exactly that, and
it failed on a vendor name that is not stored:

- For "כמה אנחנו חייבים לצלם?" the model called
  `get_vendor_details("צלם")`, and the tool returned "vendor not found"
  with the stored names.
- In the second call, made without tools, the model did not answer. It
  returned another tool call, `get_vendor_details("סטודיו טל")`: a
  vendor it picked itself. That is a guess at who the photographer is,
  the same kind of invention as a made-up number. The code returned the
  missing text as an empty answer.
- `tool_choice="none"` did not stop it: gemini-3.5-flash-lite ignores
  it, with the tools sent and without them; the finish reason stayed
  `tool_calls`.
- Gemini's own setting (`tool_config.function_calling_config.mode =
  NONE`, sent through `extra_body`) is refused by the OpenAI-compatible
  endpoint with a 400 error: `Unknown name "tool_config"`.

So the second call gets the result as text in an ordinary user message,
with no tool-call messages and no tools. The tool-call structure exists
so the model can decide what to do next, and here it must decide
nothing; keeping the structure would keep the invitation. With the
result as text, three runs of the same question all came back as text,
with no tool call and no vendor looked up. One of them still offered a
guess in words ("if you meant סטודיו טל"); the answer instructions now
say to ask which vendor was meant and never pick one. A second round of tool
calls would be an agent loop, which is module 6.

This is how the failure was found. Today the same question finds the
photographer by the stored type; see "Finding a vendor by its role".

`answer_question` never returns an empty string: if the model returns no
text it raises an error with the finish reason.

### Where each instruction lives

A tool's description says when to call it, which is all the first call
needs. Every rule about the answer (Hebrew, all unpaid payments with
their due dates, the upper bound when an amount is unknown, no internal
field names, the cancellation summary, asking which vendor when a name
is not found) is in the second call's instructions, the only ones the
model sees while it writes the answer. A rule about wording that sat in
a tool's description did not reach the model there: the unpaid-payments
answer left out the due dates in 2 of 3 runs.

A vendor name is matched in code, not by the model: `find_vendor` with
`partial=True` finds a vendor whose name contains the given text when
exactly one does, and reports the candidates when several do. This is
for lookups. Saving goes further, but only to ask the couple: see
"Saving a vendor under a similar name".

A found vendor's result says how it was found, in `match`: the exact
name, or part of the name with this the only vendor that contains it. A
tool that returns a different name from the one asked, without saying
why, is not an honest output, however well the model copes with it. The
answer rule for asking which vendor applies only when the result has an
explicit `error` field; a result without one is the vendor found.

The course says `reasoning_effort="none"`. The API rejects it:
gemini-3.5-flash-lite answers every request that carries "none" with a
400 error ("Request contains an invalid argument"), with tools or
without. We tested each parameter alone and this is the only one
rejected; "minimal", "low", "medium" and "high" are accepted. Both calls
use "low". "minimal" is closer to the course's value and was used first,
but "low" misspells vendor names less, in about the same time. The
measurement is in design/evaluation.md, "Why reasoning_effort is low".

`strict: True` on the tool definitions (all but `get_vendor_details`,
whose parameters are optional, which strict mode does not allow) and `parallel_tool_calls=False`
return no error, but the API does not show whether it honours them or
ignores them silently (it does ignore `tool_choice="none"`, above).
Nothing here relies on either: the code runs every tool call it
receives, and a call with a wrong argument fails in the tool function
rather than passing unnoticed.

Formatting is code's job. budget_tools.py returns amounts and dates
already formatted for display ("12,000 ₪", "1.5.2027"), and the model is
told to copy them as written. Asking the model to format a number would
have it touch the number. Only the model reads the tool output;
budget_engine.py and main.py keep real numbers.

Values the code creates (a payment's description, its due_rule) are
written in Hebrew from the start.

The cancellation policy reaches the model as cancellation_policy_summary,
because that is what it is: contract_parser.py asks for the terms "in
one short sentence", a summary and not the contract's wording. The
model presents it as a summary, without quotation marks, and says that
the full wording is in the contract.

Known gap: quoting the cancellation clause word for word. It needs a
change to the parser's instructions and so a new run of the contract
evaluation set; that is module 3 work and is not mixed into module 4.

### Finding a vendor by its role

"How much is left to pay the photographer?" found nothing: the vendor is
called "סטודיו טל", and no stored name says "צלם". So the parser now
classifies each vendor into `vendor_type`, one of a closed list (venue,
catering, photographer, music, flowers, other), and `get_vendor_details`
takes either `vendor_name` or `vendor_type`, both optional. The model
fills the name when the couple named the vendor and the type when they
said only a role ("הצלם", "האולם", "הדי ג'יי").

A type is matched exactly, in code. If the model sends both, the type is
used.

- One vendor of that type: its details.
- Several: the same "several vendors match" error as for a name, with
  their names. The couple is asked which one; the model never picks.
- None: "no vendor of this type", with the types that are stored and the
  names of any vendors that have no type.

The result also has `left_to_pay`, the figure `list_unpaid_payments`
gives. In data built through main the balance is not a stored Payment,
so without it the model would have to subtract, which it must not do.

Types reach the model in Hebrew ("צילום"), like amounts that are already
formatted, so the couple never sees an internal value.

"other" is not offered to the model and finds nobody. It says only that
the type was unclear, so if one makeup artist is stored as "other", a
question about the cake would find her.

Known limits:

- A vendor stored before `vendor_type` existed has none and is not found
  by role until its contract is entered again. Until then the couple is
  asked, with the names.
- The model sometimes misspells the vendor's name in the answer ("סודיו
  טל"). The vendor and the amounts are right, since both come from code.
  The counts are in design/evaluation.md.
