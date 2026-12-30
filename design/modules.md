# Modules

| Module | Responsibility | Status |
| --- | --- | --- |
| source/main.py | The terminal interface the couple uses, and the wording of what it prints | exists |
| app.py | The web page (Gradio): the budget, entering a contract, a free question and the summary file. Only calls the existing code | exists |
| source/models.py | Shared types: ContractTerms, VendorType, BudgetStatus, CapacityConflict, CountDeadlineConflict, Payment, VendorRecord, Wedding, VendorSummary, WeddingSummary | exists |
| source/contract_parser.py | Calls the model: extracts a contract's terms as typed values, and runs the short chat that asks the couple for a missing total | exists |
| source/budget_engine.py | All budget arithmetic. Ordinary code, no AI | exists |
| source/conflicts.py | Finds contradictions between the vendors' contracts and returns numbers only. Ordinary code, no AI | exists |
| source/storage.py | Saves and reads the wedding (budget, vendors, payments) in data/wedding.json | exists |
| source/budget_tools.py | The four functions the model may choose from: budget status, one vendor's details, what is left to pay, and writing the summary file. Ordinary code; only the last leads to a model call, through summary_notes.py | exists |
| source/summary.py | Gathers what the summary file shows and writes it in Hebrew to data/summary.txt. Ordinary code, no AI | exists |
| source/summary_notes.py | Calls the model: chooses up to five notes for the summary file, and drops any note with a number of its own | exists |
| source/display.py | How an amount, a date and a vendor type look to the couple. Ordinary code, no AI | exists |
| source/name_fix.py | Puts right a misspelled vendor name in an answer or in a note of the summary file, by comparing it with the stored names. Ordinary code, no AI | exists |
| source/number_check.py | Finds numbers in an answer that are in neither the tool's result nor the question, and words a tool's result in Hebrew for when no answer can be shown. Ordinary code, no AI | exists |
| source/assistant.py | Calls the model: answers the couple's questions. Holds the tool definitions and runs the tool the model chose | exists |

Information flow, in the order main.py runs it:

1. For each contract the couple pastes, contract_parser.py extracts the
   terms. If budget_engine.py cannot tell the amount, contract_parser.py
   asks the couple for the total. storage.py then saves the vendor.
2. After the last contract, conflicts.py checks all the vendors together:
   the stored ones, and any from this run that could not be saved because
   they have no name.
3. budget_engine.py computes the figures over the same vendors.
4. The couple asks questions. assistant.py has the model choose a function
   from budget_tools.py, runs it, and has the model word the answer. The
   functions read the vendors from storage.py and the figures from
   budget_engine.py. If the couple asks for a summary, the function
   writes the summary file.

Only contract_parser.py, assistant.py and summary_notes.py talk to the
model. Every other module is ordinary deterministic code. Budget figures come only from
budget_engine.py, and the gap and extra cost of a conflict only from
conflicts.py; the model never computes a number.

## Conflicts between contracts

conflicts.find_conflicts looks for two kinds, each with its own type. It
returns names and numbers; the wording is in main.py.

- `CapacityConflict`: the largest minimum of guests is more than the
  smallest capacity.
- `CountDeadlineConflict`: vendors need the final guest count at
  different times. `final_count_days_before` counts days before the
  event, so the binding deadline, the earliest, is the largest number:
  21 days before comes before 14. One vendor with a deadline, or equal
  deadlines, are no conflict.

Known limits:

- There is at most one conflict of each kind. With three count deadlines
  the earliest and the latest are reported, and the one between them is
  not named. The binding deadline is still the right one.
- A vendor stored before `final_count_days_before` existed has none, so
  it takes no part in this check until its contract is entered again.
- A month is taken as 30 days (see contract_parser.py). No wedding date
  is stored, so deadlines are compared in days and never as calendar
  dates, and a count deadline given as a calendar date is not compared.

## The summary file

The couple asks for a summary in a free question. The model chooses
`write_wedding_summary`, which writes `summary.txt` beside
data/wedding.json, replacing the previous one, and returns the path, the
number of vendors and the notes. The model that words the answer gets only
the path and the number; the notes are for whoever shows them, as app.py
does. It is the only tool that writes anything. The
file is the couple's data, and data/ is in .gitignore.

1. `summary.build_summary` gathers the data: every vendor, the figures of
   `budget_status`, the conflicts of `find_conflicts`, and what is left to
   pay each vendor, by the same rule as `list_unpaid_payments`. It
   computes nothing. A total the couple stated, or one that is a price per
   guest times the minimum, is marked as such.
2. `summary.summary_text` words it in Hebrew. The title of the file is
   between two lines of stars; each section has a line of "=" under it.
   The text the model chooses notes from has neither the stars nor notes.
3. `summary_notes.choose_notes` sends that text to the model in one call
   with structured output. The model picks up to five things that cost
   money or are about to be due.
4. `summary.write_summary` writes the file, with the notes after what is
   left to pay and before the vendors.

What the notes may be is enforced in code, not only in the prompt:

- At most `MAX_NOTES` (5) are kept, the first ones.
- A note with a number that is not in the summary, as written, is
  dropped: it was computed, invented or reformatted. An amount in ₪ must
  appear in the summary as an amount in ₪.
- A misspelled vendor name is put right by name_fix.py, as in an answer,
  and counted in the same `Answer.name_fixes`. The model that words the
  answer does not see the count.
- If the call fails, or no note can be used, the file is still written
  and says that there are no notes this time.

Known limits:

- The number check does not see a real number put beside the wrong
  vendor, or a number written in words. A note is a pointer; the figures
  around it come from code.
- The file shows the day it was written. It does not change when a
  contract is added; the couple asks for a new one.
- The model is not told how close a date is. It gets today's date and the
  due dates, and may not count the days between them.

## The web page

app.py, at the project root, is a second way in beside main.py. It shows,
in Hebrew:

- The figures of `budget_status`, read again on every visit.
- A box with the stored total budget, always shown and empty if none was
  set, and a button that saves it with `storage.set_total_budget`. So the
  couple can start from nothing there. An empty box, zero or a negative
  amount is refused and changes nothing. The terminal asks for the budget
  only when none is stored, so a stored one is changed on the page.
- A box for a contract. See "Entering a contract on the page" below.
- A box for a free question, answered by `answer_question`. Under the
  answer, one small line has the tool that was called and
  `Answer.name_fixes` and `Answer.rejections`, like the `[tool]`
  line in main.py.
- A button that runs `write_wedding_summary` directly, with no question to
  the model about which tool to use. It shows the summary,
  a button to download the file, and its path in a small line at the end.
  The text is worded again by `summary_text` with the notes the tool
  returned, and not read from the file, so the page and the file show the
  same text with the notes in the same place.

It computes nothing and reads nothing out of texts made for people: what
it shows comes back from the functions as data. If no answer comes back,
or the summary file cannot be written, it says so and keeps working.

Known limits:

- If the vendor is saved while the chat about its total is still open,
  the chat ends and the total is stored as it stands in its box; an empty
  box is an unknown amount.
- There is no login, so the page is served to this computer only
  (127.0.0.1). Nothing is kept between visitors, and Gradio's usage
  reports and its run history in the browser are turned off.

### Entering a contract on the page

The chat about a missing total is one bounded loop with two interfaces.
`contract_parser.AmountChat` holds its state, the messages and the number
of questions asked, and its rules: a first question is always asked, and
there are at most `MAX_QUESTIONS`. `first_step` gives the first question
and `next_step` takes a reply and gives another question, a total, or
"unknown". In the terminal, `ask_couple_for_total` loops over these steps
and waits for input between them. On the page each reply is a new
request, so every click runs one step and returns.

1. `start_draft` extracts the terms. If they give no amount, by the same
   rule as in the terminal, it opens the chat at once.
2. `reply_step` gives the chat one reply. A total that comes out is stored
   with `total_amount_source` "couple". If the call to the model fails,
   the same reply can be sent again.
3. The name and the total can be edited; the other terms are only shown.
   A total the couple changed is theirs too, not the contract's.
4. `save_step` first calls `storage.similar_vendor_name`, the match
   `upsert_vendor` uses. If a stored vendor is similar, nothing is saved
   and the page asks yes or no. The answer reaches `upsert_vendor` through
   `confirm_same_vendor`, and holds only for the name it was asked about:
   if the name was changed since, it is checked again.
5. After saving, the budget is refreshed and the conflicts of
   `find_conflicts` are shown in a red box, worded by
   `summary.conflict_line` as in the summary file.

Between the clicks a `Draft` is kept in `gr.State`, apart for each
visitor, and never in a global variable. Nothing is in
data/wedding.json until the vendor is saved.

## Stored data

The couple's data is one thing, a wedding, so it is one object in one
file: data/wedding.json at the project root.

    {
      "total_budget": 150000,
      "vendors": [ ... ]
    }

One file means one load and one save, so the budget and the vendors can
never be half updated against each other. Fields the wedding gains later
go in this object, not in a new file. No guest count is stored: scenario
3 works without one. The file is the
couple's data, so data/ is in .gitignore; save_wedding creates the folder
when it is missing.

storage.py offers load_wedding, save_wedding, set_total_budget,
find_vendor and upsert_vendor; the last two work inside the wedding. A
vendor is found by its name, with surrounding spaces ignored. A vendor
with no name is refused, because every nameless vendor would otherwise
share one record. main.py asks the couple for the budget only when none
is stored.

A VendorRecord holds the ContractTerms as extracted and a list of
Payment. A Payment has an amount, a description of what it is for, and
whether it is paid. When the next payment is due is in the terms; see
"When the next payment is due".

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
what is left to pay it and when the contract says that is due. The amount is `budget_engine.vendor_left_to_pay`: the vendor's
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

Not implemented: extracting the contract's whole payment schedule. Only
the next payment's due term is kept, not each payment with its amount.

### When the next payment is due

Two fields of ContractTerms say it, and at most one of them is filled:

- `next_due_date`, when the contract gives a calendar date.
- `next_due_rule`, the term in the contract's own words ("14 יום לפני
  האירוע"), only when it gives no date.

The date wins, in code: contract_parser.py drops a rule that comes with a
date, and an update in storage.py clears a stored rule when a date
arrives and does not replace a stored date with a rule.
`display.next_due` gives the one to show. The summary file and the tools
use it, so the model gets one value, `next_due`, and never has to choose.

Payment used to have a `due_rule` and a `due_date` for this. Nothing ever
filled them, and both were removed:

- The term belongs to what is still owed. The stored Payments are sums
  already paid; keeping the term there would mean saving the balance as
  an unpaid Payment, which we decided against (above), and is impossible
  when the total is unknown.
- An update keeps a vendor's payments and changes its terms, so entering
  a contract again could never correct a term kept in a Payment.
- An empty twin misleads the model: see design/evaluation.md, "An empty
  field that hid a full one".

Known limits:

- A vendor stored before `next_due_rule` existed has none until its
  contract is entered again.
- If a new contract replaces a stored date with a term, the old date
  stays.
- A term is shown as the contract words it, so an English contract gives
  an English term in the summary file.
- When a contract gives only a term for a payment on signing, that is the
  term kept ("בעת החתימה"), even though the couple has probably signed.

## Calling the model with tools

source/assistant.py makes two calls. In the first, the model only
chooses: it gets the four tools from budget_tools.py with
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

It never shows a number the model invented. number_check.py compares the
numbers in the answer with the tool's result and the question. If one is
in neither, the same request is sent once more; if that fails too, the
couple gets a short message and the tool's own figures, worded by code.
An answer longer than `MAX_ANSWER_LENGTH` is treated the same way.
`Answer.rejections` counts the answers thrown away. A real amount given the
wrong meaning passes the check. See design/evaluation.md, "Invented numbers
are stopped in code" and "An answer without an end".

### Where each instruction lives

A tool's description says when to call it, which is all the first call
needs. Every rule about the answer (Hebrew, all unpaid payments with
their due dates, the upper bound when an amount is unknown, no internal
field names, the cancellation summary, asking which vendor when a name
is not found) is in the second call's instructions, the only ones the
model sees while it writes the answer. The rules about the summary file
are added to them only when `write_wedding_summary` ran: kept there for
every question, they made the model misspell a vendor's name
(design/evaluation.md, "Rules for one tool that hurt the others"). A rule about wording that sat in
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
whose parameters are optional, which strict mode does not allow)
returns no error, but the API does not show whether it honours it or
ignores it silently (it does ignore `tool_choice="none"`, above). Nothing
here relies on it: a call with a wrong argument fails in the tool
function rather than passing unnoticed.

`parallel_tool_calls=False` was seen not to be honoured every time. On 30
December 2026 three questions that compare vendors were asked three times
each, and in 1 of the 9 runs the model called two tools: "למי יש מדיניות
ביטול נוחה יותר, לצלם או לאולם?" gave one `get_vendor_details` call for
the photographer and one for the hall. The code does not assume one call:
`answer_question` loops over every call that came back, runs each, and
gives all the results to the second call. That answer had both policies.

Formatting is code's job. budget_tools.py returns amounts and dates
already formatted for display ("12,000 ₪", "1.5.2027") by display.py, and the model is
told to copy them as written. Asking the model to format a number would
have it touch the number. Only the model reads the tool output;
budget_engine.py and main.py keep real numbers.

Values the code creates (a payment's description) are written in Hebrew from the start.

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
  name_fix.py puts the name right when one letter is wrong, and
  `Answer.name_fixes` says how many times. It treats the symptom: the
  rules, the counts and the limits are in design/evaluation.md,
  "Misspelled vendor names are put right in code".
