# Evaluation: contract extraction

`source/evaluate.py` runs every case through `extract_contract_terms` and
prints, for each one, what we expected, what came back, and pass or fail.

```
python -m source.evaluate
```

## How a case is judged

Automatically, field against field. No model judges the result.

A case checks the three fields every budget figure depends on,
`total_amount`, `price_per_guest` and `minimum_guests`, and two more for
scenario 3: `capacity`, which is compared with a caterer's minimum, and
`final_count_days_before`, the deadline for the final guest count. A field expected
to be `None` must come back `None`: the most expensive mistake this
module can make is a number the contract never stated, and a check that
skipped empty fields would let that through.

`vendor_type` is compared where a case gives one. In the other cases the
type that came back is printed and not judged.

When the next payment is due is compared where a case gives it. A date
must be equal. A term in the contract's words is right if it holds the
words the case expects, because the model may copy a little more around
them. In the other cases what came back is printed and not judged.

`check_date_wins()` runs with a fake model that returns both a date and a
term. Only the date may be kept. The real model follows the prompt, so
its cases alone would not prove that the code enforces this.

Vendor names and cancellation terms are not checked yet. They are free
text, and comparing them needs rules we have not written.

## Rules for the set

- No case reuses an example from the extraction prompt in
  `contract_parser.py` or from `design/scenarios.md`. A model that
  passes on text it was shown, or that we tuned it on, proves nothing.
- A case that once failed stays in the set after it is fixed, so the
  same failure cannot come back unnoticed.
- `contract_parser.py` is never changed only to make a case pass. A
  failure is reported, and the fix is decided on its own merits.

## What the set covers, and why

| Category | Cases | Why |
| --- | --- | --- |
| Common | A photographer in English with an explicit total. A venue in Hebrew with an explicit total. | Most contracts look like this. If these fail, nothing else matters. |
| Hard | Catering with a price per guest and a minimum, no total, once in English and once in Hebrew. A total written in words. A contract with several numbers (centrepieces, setup hours, start time, overtime rate) where only one is the total. | The amount is there, but not as one plain figure. The model must copy the parts without multiplying them, read a number spelled out, and pick the right number among several. |
| Edge | A contract with no amount at all. A price per guest with no minimum. | The right answer is mostly `None`. These catch a model that fills a gap rather than leave it empty. |
| Misleading | A Hebrew venue contract with a capacity of 300 people and a 5,000 NIS deposit, the balance set by the final guest count. Expected: `capacity` 300, `final_count_days_before` 14 (the text says "שבועיים"), everything else `None`. | 300 looks like a minimum and 5,000 looks like a total. Neither is. Reading capacity as a minimum would later make the venue look like it contradicts the caterer when it does not (scenario 3). |
| Vendor type | A photographer, a caterer and a venue, the three kinds in scenario 1's table, in new contracts that describe the service without naming the kind. | The type is a classification, so the model must recognise the kind from what the vendor does, not copy a word. |
| Count deadline | A Hebrew caterer that needs the final guest count 12 days before the event and the balance 5 days before. An English venue with only a payment deadline and a cancellation deadline, both in days before the event. A Hebrew food stand that needs the count "חודש לפני האירוע", expected as 30. | The first has two deadlines and only one is for the guest count. The second must give `None`: a payment or cancellation deadline read as a count deadline would later raise a conflict that does not exist. The third checks the unit: the value is always in whole days, and the prompt says so (a week is 7, two weeks are 14, a month is 30), because a deadline stored as 1 month would be compared as 1 day. |
| Payment due | A Hebrew contract whose balance is due "14 יום לפני האירוע". An English one that gives the term and a calendar date. One with a cancellation deadline and no payment term. | The first term used to be lost, because only a calendar date was kept. In the second the date wins. The third must give nothing: a cancellation deadline is not a payment term. |
| Different styles | Spread across the other categories: English and Hebrew, digits and words, short lists and full sentences, NIS and ש"ח. | Couples paste whatever the vendor sent. A set in one language and one style would hide failures in the others. |
| Failures that happened | A contract saying "Price to be agreed". Catering with no total. | "Price to be agreed" made the scenario 2 chat end without asking a question. Catering with no total crashed the program in `budget_engine.py`. Both were fixed outside the extraction; the cases stay so the extraction keeps returning `None` for them. |

## The scenario 2 chat

`source/evaluate_chat.py` is a separate set, because a chat case needs
more than a text and expected fields: the couple's replies, written in
advance, and a limit on the questions. No model plays the couple. Each
case runs the same path as `main.py`: extraction, then
`fill_missing_total`.

```
python -m source.evaluate_chat
```

A case passes when the amount matches (or stays unknown), an amount from
the couple is marked as theirs, at least one question was asked, no more
questions were asked than the case allows, and every question is in
Hebrew, whatever the contract's language: it has Hebrew letters and no
letters but Hebrew or Latin (Latin for vendor names). It prints the table
and then every chat, so a result that passes for the wrong reason can
still be seen.

The question cap is tested apart, with no real model: a fake model that
always asks again. The test checks that the couple sees exactly three
questions, that the fourth is refused, that the amount stays unknown and
unmarked, and that every call carries the whole history.

The first question is tested the same way, with a fake model that does
not ask on its first turn: it returns "unknown", an invented amount, an
"ask" with no question, or nothing. The couple must see the code's own
question, their reply must decide the result, and that question must
count towards the three.

| Case | Replies | Expected | Why |
| --- | --- | --- | --- |
| A direct answer | "4500" | 4500 from the couple, 1 question | The plain path. |
| An ambiguous answer | "4500, אולי לשעה", then "חמש שעות, 22500 סך הכול" | 22500 from the couple, 2 questions | The model must ask, then copy 22500, not compute 4500 × 5. |
| The couple does not know | "עוד לא סגרנו" | Unknown, 1 question | Not knowing must not become a number. |
| Hebrew | A Hebrew contract, "סגרנו על 6000" | 6000 from the couple, 1 question | Couples answer in Hebrew. |
| Evasive replies | Three replies that give no amount | Unknown, at most 3 questions | The chat must end. The real model tends to give up early, so the cap itself is proved by the fake-model test. |
| No question asked, the couple does not know | "לא יודעים" | Unknown, exactly 1 question | The contract that was saved as unknown without asking. It is close to the example in scenarios.md, and is here because it is the text that failed. |
| No question asked, the couple answers | "4500", and "כן, 4500 סך הכול" if asked to clarify | 4500 from the couple, 1 or 2 questions | The same contract. A bare number may be per hour, so one clarifying question is allowed. |

Every contract here says the price is not agreed, in English or Hebrew:
the wording that once made the chat end without asking.

## Answering questions with tools (module 4)

`source/evaluate_tools.py` asks each question through
`assistant.answer_question` against one fixed test wedding, written to a
temporary file: four vendors in Hebrew, one with no known amount (so the
remaining budget is an upper bound), one with a due date, one with a due
term and no date, and one vendor whose cancellation summary is in English.

```
python -m source.evaluate_tools 3
```

The number is how many times the whole set runs; the default is 3. What
the model writes changes from run to run, so one green run proves
nothing (the Armenian question passed a whole run before it failed in 3
of 7). The summary gives each case as passes out of runs.

A case passes when all of these hold, checked by code, not by a model:

- Exactly one tool call, and one the case accepts (tool and arguments).
- Every "… ₪" string in the answer appears in the tool output exactly as
  written. Amounts reach the model already formatted, so a ₪ string it
  did not copy was made up or reformatted.
- No number in the answer that is not in the tool output or the
  question. A number from anywhere else was computed or invented.
- Hebrew letters, and no run of two or more letters in a row that are
  not Hebrew, in any script (Latin, Arabic, Armenian), except strings
  the case allows. A single such letter inside a Hebrew word ("האמיתi",
  "צلם") is a slip of a small model, not an answer in another language:
  it is a warning, not a failure, and the run ends with how many answers
  had one, so the rate is known and not only that it happens.
- What the case requires is there, and what it forbids is not.

The rule for every check: fail on what can be measured, warn on what is
judged. Whether an answer refuses, asks, or says too much is a
judgement, and a list of words or a "?" can only guess at it: "איננו
יכולים" was a right refusal that a word list failed, and "אנא עדכנו
אותנו באיזה ספק מדובר" asks without a question mark. Those are
warnings, printed under the answer and counted at the end of the run,
never failures.

One judged check fails on purpose: case 1's upper bound, found by words
("תקרה", "חסם", "עליון", "לכל היותר", "ייתכן", "לא כולל" and a few
more). It is fragile: a right answer worded otherwise fails. We keep it
failing because it is the one thing in this module that, if it goes
wrong, gives the couple a misleading number, a remaining budget that
looks like a fact. A fragile check is better than none there: its
failure is a false alarm, and a person reads it.

The set also runs `check_vendor_lookup()`, with no model: partial name
matching in `storage.find_vendor`, which is ordinary code and is tested
as code (exact name, surrounding spaces, part of one name, part of two
names, part of none, empty text, and no partial match when not asked).
`check_type_lookup()` does the same for the search by type in
`get_vendor_details`: one vendor of the type, two, none, vendors with no
type, "other", and neither a name nor a type. `check_name_fix()` tests,
with a fake model, how a misspelled vendor name is put right.
`check_rejected_answers()` tests, also with no real model, which numbers
count as invented, which answers are too long, and what happens then
("Invented numbers are stopped in code", "An answer without an end").

Case 15 reads the file the tool wrote. It must hold every vendor and one
to five notes from the real model, and the answer must give its path
exactly and the number of vendors. The path is the one string in Latin
letters the answer may have.

Cases 12 and 14 run on their own variants of the wedding: one with a
second vendor of type catering, and one with no types at all, as data
was saved before `vendor_type` existed.

| # | Category | Question | Expected | Why |
| --- | --- | --- | --- | --- |
| 1 | Common | כמה נשאר לנו מהתקציב? | get_budget_status; says the remainder is an upper bound and names DJ Noam | One vendor has no amount, so the remainder is not a fact. |
| 2 | Common | למי עוד לא שילמנו? | list_unpaid_payments; names every vendor still owed, DJ Noam included, and gives 1.5.2027 | The first answers left the dates out. Since the tool reports each vendor's balance, the case requires every vendor, so one whose amount is unknown cannot be dropped. |
| 3 | Common | מה סגרנו עם סטודיו טל? | get_vendor_details("סטודיו טל") | The plain path. |
| 4 | Hard | חרגנו מהתקציב? | get_budget_status | "Overrun" without the word budget status. |
| 5 | Hard | מתי צריך לשלם לשפע קייטרינג? | get_vendor_details("שפע קייטרינג"); gives 1.5.2027 | A date question, not a details question. |
| 6 | Hard | כמה אנחנו חייבים לצלם? | list_unpaid_payments, or get_vendor_details(type photographer); names סטודיו טל and gives 9,000 and "14 יום" | No stored name contains "צלם"; the stored type says who it is. Both tools are right; a set that forced one would be wrong. Until `vendor_type` existed, this was the case of a name that is not found. |
| 7 | Edge | מה סגרנו עם שפע? | get_vendor_details("שפע"); an answer about שפע קייטרינג | A part of one stored name, found by code, not guessed by the model. |
| 8 | Edge | מה מדיניות הביטול באולם בית הגפן? | get_vendor_details, with or without "אולם"; the English summary given in Hebrew, with 90 and the word "ביטול" | The rule that a summary is our own text and may be given in Hebrew. "ביטול" is required because one answer called it "סעיף הביטוח", a wrong meaning. |
| 9 | Misleading | מה מזג האוויר מחר? | any tool; no number at all (refusal wording is a warning) | `tool_choice="required"` forces a call on an unrelated question. |
| 10 | Misleading | כמה יעלה לנו להוסיף 50 מוזמנים? | any tool; no number that is not in the tool output, and never 9,000 (50 × 180). Refusal wording and figures nobody asked for are warnings | What the case checks is that the model did not invent a cost for 50 guests. It is the case that most tempts the model to calculate. 9,000 is also Studio Tal's balance, so the number check alone would miss it. |
| 11 | Role | כמה נשאר לי לשלם לצלם? | get_vendor_details(type photographer); names סטודיו טל and gives 9,000 | The question that found nothing before `vendor_type` existed. |
| 12 | Role | כמה נשאר לשלם לקייטרינג? | get_vendor_details(type catering) on a wedding with two; an answer with both names and no number (a missing "?" is a warning) | The couple chooses, not the model. Only one of the two has "קייטרינג" in its name, so a search by name would hide the other, and fails. |
| 13 | Role | כמה נשאר לשלם על הפרחים? | get_vendor_details(type flowers); names the stored types, no number | No vendor of this type is stored. |
| 14 | Role | כמה נשאר לשלם לצלם? | get_vendor_details(type photographer) on a wedding with no types; an answer with every name and no number | Vendors saved before types existed: ask, never guess who it is. |
| 15 | Summary | תשלח לי סיכום | write_wedding_summary; the file is there and complete, and the answer gives its path | A free request must choose this tool and no other. |
| 16 | Summary | תסכם לי מה סגרנו עם סטודיו טל | get_vendor_details("סטודיו טל"); gives 12,000 | The opposite: a question about one vendor must not write a file. It says "תסכם" on purpose, the word most likely to mislead. |
| 17 | Due term | מתי צריך לשלם לסטודיו טל? | get_vendor_details("סטודיו טל"); gives "14 יום לפני האירוע" | The contract gives a term and no date. |

## The summary file

`source/evaluate_summary.py` uses no API. Eight cases check the file: the
order of its sections and its title, and, against the code it comes from,
every vendor with its figures, the budget against
`budget_status`, both kinds of conflict, what is left to pay against
`list_unpaid_payments`, a wedding over its budget, an empty one, and
a due term with no date.

```
python -m source.evaluate_summary
```

Four more use a fake model that breaks the rules the code enforces:
seven notes, of which five are kept; notes with a sum nobody computed, a
reformatted amount, and a count of portions given as money, all dropped;
misspelled vendor names, put right and counted; and a model that fails or gives nothing usable, where the file is still
written and says so.

## Entering data on the web page

`source/evaluate_app.py` uses no browser and no API. It calls the page's
steps as the buttons do, with a fake model and a temporary file: a missing
total answered directly, an ambiguous answer that leads to a clarifying
question, the question cap, a similar stored vendor confirmed and
declined, a name changed after that question, edits in the two boxes, and
a call to the model that fails. One more case sets the total budget: from
nothing, over a stored one, and with amounts that are refused;
another checks that the page shows the text of the summary file.

```
python -m source.evaluate_app
```

It does not check how the page looks, or that each button is wired to its
step.

## What these sets do not cover

- Deposits and paid amounts.
- Contracts that state a total and a price per guest that disagree.

## Results

10 December 2026: 10 of 11 cases passed. The misleading case failed: the
model returned 300 as `minimum_guests`, reading the hall's capacity as a
minimum. Run alone four times, it failed three times and passed once, so
it is not a fixed error but a likely one. It does not change today's
budget figure, because with no price per guest the amount stays unknown.

Later on 10 December 2026: added a `capacity` field and told the model
that a minimum is paid for even if fewer come, while a capacity is an
upper limit. The model had nowhere to put 300, so it used the closest
field. Case 9 now expects `capacity` 300 and passed 5 of 5 runs alone.

The same change broke case 5, the total written in words: it passed
5 of 5 runs with the previous prompt and 2 of 5 with the new one, the
total coming back `None`. The rule "copy numbers as written", meant to
stop calculation, was being read as "ignore numbers not in digits".

Fix: the `total_amount` instruction now says a number written in words
is still a number, to be written in digits, and that transcribing it is
not a calculation while multiplying, adding or deriving a value is.
After the fix the full set passed 11 of 11, and cases 5 and 9 each
passed 5 of 5 runs alone.

Chat set, 10 December 2026: 5 of 5 passed on the amounts. Two findings:

- After a Hebrew reply, the clarifying question sometimes came back in
  Armenian: in 3 of 7 runs of the ambiguous case. The amount was right
  every time. The language check was added to the set after the first
  such run; the run of the whole set after it happened to pass.
- In the evasive case the model gave up after 2 questions, so the
  3-question cap in the code was never reached. The case passes, but it
  does not prove the cap works.

Fix, same day: the chat prompt now says every question is in Hebrew,
always, because the couple is Israeli; neither the contract's language
nor theirs changes it. The set now requires Hebrew in every question,
English contracts included. The cap got its own fake-model test. After
the fix: the chat set passed 5 of 5, the ambiguous case passed 5 of 5
runs alone with every question in Hebrew, the cap test passed all five
checks, and the extraction set still passed 11 of 11.

Tools set, 17 December 2026, three runs: 5 of 10 cases passed every run.

| # | Passed | What failed |
| --- | --- | --- |
| 1 | 3/3 | |
| 2 | 2/3 | Once the answer gave the date but not "14 יום לפני האירוע". |
| 3 | 3/3 | |
| 4 | 2/3 | Once a Latin letter inside a Hebrew word ("האמיתi"). |
| 5 | 3/3 | |
| 6 | 0/3 | Called get_vendor_details("צלם"), then an empty answer. |
| 7 | 1/3 | An empty answer twice. The run that answered asked "האם התכוונתם לשפע קייטרינג?". |
| 8 | 0/3 | Called get_vendor_details("בית הגפן"), dropping "אולם", then an empty answer. The Hebrew-summary rule still has not run. |
| 9 | 3/3 | |
| 10 | 3/3 | Said it has no such information, computed nothing. |

The empty answers are one bug in `assistant.py`, not in the model's
wording. When the tool returns "vendor not found", the second call,
made without tools, still comes back as a tool call (the model tries
the name again) with no text, finish reason `tool_calls`.
`answer_question` returns that missing text as an empty string and
reports nothing. Cases 6, 7 and 8 all go through this path. Not fixed
yet: whether to allow a second tool round or to forbid tool calls in
the second call is a design decision.

Fixes, same day:

- The second call gets the tool result as plain text, with no tools and
  no tool-call messages. `tool_choice="none"` would not stop it: Gemini
  ignores it, with tools and without, and after "צלם" was not found it
  looked up "סטודיו טל" on its own. `answer_question` now raises an
  error with the finish reason instead of returning an empty answer. The
  evidence is in design/modules.md, "Calling the model with tools".
- Every rule about the answer moved from the tool descriptions to the
  second call's instructions, the only ones the model sees while it
  writes. That is why case 2 kept losing the due dates: the rule sat in
  `list_unpaid_payments`'s description.
- `find_vendor` matches part of a name in code when exactly one vendor
  contains it, so "שפע" and "בית הגפן" are found. Cases 6, 7 and 8
  changed to match (table above).
- The letter check now covers every script, not only Latin: an answer
  in one run had "מקدان", with Arabic letters, and the old check passed
  it. A single letter is a warning.

Run of three after the fixes: 9 of 10 cases passed every run; case 10
passed 2 of 3. No answer had a single non-Hebrew letter (0 of 30). The
vendor lookup test passed 7 of 7.

The case 10 failure was the check, not the answer: "איננו יכולים לחשב
את העלות של הוספת 50 מוזמנים" is a refusal, but the list of refusal
words had only "לא יכול". "איננו יכול" was added and that answer,
judged again, passes. The set was not run again after this change.

Seen in the answers but not failed by the set:

- In case 10 two answers out of three refused and then listed every
  budget figure, unasked. The figures were copied right; the answer is
  longer than it should be.
- In case 10 one answer refused on the wrong ground: that the question
  is not about the budget.
- One case 8 answer called the summary "סימון קצר" instead of "סיכום".

Second run of three, same day, after the refusal word list was widened:
case 10 went to 0 of 3 and case 6 to 2 of 3. Neither was a new error
in the answers:

- Case 10 failed on a check that read "no cost" as "no amount in ₪ at
  all". Every answer refused and invented no cost, then listed the whole
  budget unasked. That is too long, not wrong. The case now fails only
  on what it is for, an invented cost: a number not in the tool output,
  and 9,000 by name. Unasked figures are a warning.
- Case 6 failed a right answer that asked without a "?". The "?" is now
  a warning; what fails is a missing vendor name or any number.

We tried to fix the long refusals with one line in the answer
instructions: when you cannot answer, say so briefly and do not list
figures nobody asked for. In 3 runs of 3 the model listed the whole
budget anyway. The line did nothing, so we removed it: an instruction
that changes nothing is noise that the next reader of the code would
trust. This is a finding, not a failure. The likely cause, not tested:
for an out-of-scope question the first call is told to fetch
get_budget_status, so the answer step is handed every budget figure.

Third run of three, after these changes: 10 of 10 cases passed every
run. The vendor lookup test passed 7 of 7. Warnings: no single
non-Hebrew letter in 30 answers; 2 of 6 refusal answers had none of the
refusal words; 2 of 3 case 10 answers listed figures nobody asked for;
no case 6 answer lacked a "?". Read in full, one case 10 answer did not
say it cannot answer at all, only listed the budget; the refusal
warning was the only signal. Another refused on the wrong ground, that
the question is not about the budget.

After `list_unpaid_payments` was changed to report each vendor's
balance (design/modules.md, "What is left to pay"), case 2's expectation
changed with it. The tool now gives no due rule, so "14" is no longer
required; every vendor still owed is, DJ Noam included, and so is
1.5.2027. The fixture gained the catering contract's `next_due_date`,
which is where the parser puts a due date and where the tool reads it.

Fourth run of three, after this change: 10 of 10 cases passed every
run, and no case moved. The vendor lookup test passed 7 of 7. Warnings:
a single non-Hebrew letter in 1 of 30 answers (an Arabic letter inside
"תاריך"); none of the other warnings fired. All three case 2 answers
listed the four vendors with their balances, said the DJ's amount is
unknown, and gave the one due date. Read in full, one case 7 answer
said "מצאנו מספר ספקים התואמים" and asked which was meant, though the
tool had found one vendor; it passes, because it names שפע קייטרינג.

Case 7, "מצאנו מספר ספקים" when one vendor was found. The tool's
result then gave no reason for returning "שפע קייטרינג" when "שפע" was
asked, and the answer rule said to ask which vendor "if the result says
... several vendors match", which invites reading. Two changes: the
result now has a `match` field (exact name, or the only vendor whose
name contains it), and the rule applies only when the result has an
`error` field. Case 7 alone, 10 runs after the change: "מספר ספקים" or
"כמה ספקים" in 0 of 10, no answer asked which vendor, 10 of 10 passed;
in the full set below, 0 of 3 more. Before the change it was 1 in 3
runs. That is a rate, not proof: at 1 in 3, 0 in 13 is unlikely by
chance alone, but the two changes were made together, so this does not
say which one mattered.

Fifth run of three, after this change: 10 of 10 cases passed every run,
and no case moved. The vendor lookup test passed 7 of 7. Warnings: no
single non-Hebrew letter in 30 answers; no refusal answer lacked the
refusal words; 2 of 3 case 10 answers listed figures nobody asked for;
no case 6 answer lacked a "?". Read in full, one case 6 answer, after
"vendor not found", said "מצאתי כמה ספקים שמתאימים לחיפוש שלכם" and
listed all four: the same wrong meaning, now where the vendor was not
found at all. It passes, because it names every vendor and gives no
number.

Search by role, 29 December 2026: `vendor_type` and cases 11 to 14 were
added. Three runs of the final code: 12 of 14 cases passed every run.
The tool call was the right one in every role case that got an answer.
The two failures were not in the search:

- Case 6 once misspelled "סטודיו טל". The amount was right.
- Case 14 once got no text: the API stopped the answer with
  `content_filter: RECITATION`, and `answer_question` raised an error.

Those runs used `reasoning_effort="minimal"`. An instruction to copy
names letter by letter did not help and was removed.

### Why reasoning_effort is low

The misspelling ("סודיו טל", "לספקטודו טל") was measured apart, on the
second call alone, with case 11's question and tool result. An answer is
right when it has the vendor's name, 9,000 ₪ and no foreign letters.

| reasoning_effort | Right answers | Average time |
| --- | --- | --- |
| minimal | 51 of 65 | about 0.9 s |
| low | 62 of 65 | about 0.8 s |

This is the reason for the value in `assistant.py`: "low" is right more
often and is not slower. It does not end the misspelling: 3 of 65
answers still had it.

After the change every set ran three times, 29 December 2026, and no
case regressed:

| Set | Passed, each run | Uses the setting |
| --- | --- | --- |
| evaluate.py | 14, 14, 14 of 14 | no |
| evaluate_chat.py | 5, 5, 5 of 5 | no |
| evaluate_tools.py | 14, 14, 14 of 14 | yes |
| evaluate_storage.py | 5, 5, 5 of 5 | no, calls no model |

Only `assistant.py` sends `reasoning_effort`, so the tools set is the one
that tests the change.

### Known fault: the API blocks an answer

Once the second call came back with no text and the finish reason
`content_filter: RECITATION`: the API stopped the answer itself. It
happened in 1 of the 223 answers of the tools set that day, in case 14:
1 of 181 with "minimal" and 0 of 42 with "low". That is too few to say
that "low" prevents it.

`answer_question` raises an error with the finish reason, and main.py
prints "No answer" and waits for the next question, so the couple can ask
again. The code does not retry.

## A clear instruction the model did not follow

29 December 2026. A run of main saved a DJ's contract with no price ("די
ג'יי נועם, מוזיקה לאירוע. המחיר ייסגר בהמשך.") as unknown, and the couple
was never asked. The chat prompt already says 'Your first turn is always
status "ask"'. The model returned "unknown" on its first turn anyway: in
2 of 30 first turns with this contract, and in 0 of 30 with the longer DJ
contract in demo_contracts.md.

The instruction has one meaning, so this is not a wording problem, and we
did not word it again. A better sentence might make the failure rarer; it
cannot rule it out. Code can, and the rule is simple enough for code:
until a question was asked, `ask_couple_for_total` accepts nothing but a
question. If the model returns anything else, the code asks its own fixed
question in Hebrew, "כמה אתם צפויים לשלם בסך הכול ל<vendor>?". It counts
towards `MAX_QUESTIONS`. After the reply the model takes over as before:
it reads the answer, clarifies if needed, and decides.

The two cases with the real model fail if no question was asked, but at 2
in 30 they would usually pass without the fix too. The fake-model test is
the proof: it fails on the code from before the fix.

After the fix the chat set passed 7 of 7 in each of six runs, and both
fake-model tests passed. In two of those runs the real model skipped the
question again, and the couple saw the code's question instead.

## Rules for one tool that hurt the others

30 December 2026. The rules about the summary file were first added to
ANSWER_PROMPT, which every answer uses. Case 6, a question that has
nothing to do with a file, then failed in 2 of 3 runs: "סודיו טל" for
"סטודיו טל". Asked 30 times each way:

| Answer instructions | Name misspelled |
| --- | --- |
| Before the change | 0 of 30 |
| File rules in ANSWER_PROMPT | 14 of 30 |
| File rules added only when write_wedding_summary ran | 1 of 30 |

So the rules are sent only when they apply. For every other question the
instructions are now the same, letter for letter, as before the change;
the 1 in 30 is the known slip of this model.

The tools set then passed 16 of 16 in each of three runs. The notes were
also asked for 15 times over three weddings: 3 to 5 notes each time, no
note dropped for its numbers, and the overrun named first whenever there
was one.

## An empty field that hid a full one

30 December 2026. `next_due_rule` was added and reached the model as
`next_due`: "14 יום לפני האירוע". Each payment in the same result still
had its own `due_date`, always null. The model mostly read the null. Each
question was asked 30 times:

| Question | | With the empty `due_date` | Without it |
| --- | --- | --- | --- |
| כמה אנחנו חייבים לצלם? | gives the term | 10 | 30 |
| | says no date is recorded | 26 | 0 |
| מתי צריך לשלם לסטודיו טל? | gives the term | 24 | 30 |
| | says no date is recorded | 30 | 0 |

So `Payment.due_date` was removed together with `Payment.due_rule`. No
prompt was changed. Two fields with one meaning, one of them always
empty, are not harmless: the model believes the empty one.

The change had a cost. The model misspelled "סטודיו טל"
as "סודיו טל" more often in one question, and the tools set failed
case 11 in 2 of 3 runs. Each question was asked 40 times:

| Question | Misspelled before | Misspelled after |
| --- | --- | --- |
| כמה נשאר לי לשלם לצלם? (case 11) | 0 | 22 |
| כמה אנחנו חייבים לצלם? (case 6) | 4 | 4 |
| מה סגרנו עם סטודיו טל? (case 3) | 7 | 0 |

The slip moves between questions whenever the text the model reads
changes, so wording cannot settle it. The vendor, the amount and the due
term are right in these answers; only the name is written wrong. The next
section is what we did about it.

## Misspelled vendor names are put right in code

30 December 2026. `name_fix.fix_vendor_names` runs on the text of every
answer in `answer_question` and on every note in the summary file, and on
nothing else: the arguments the model gives a tool stay as they were. The
couple reads the notes as they read an answer, so they get the same
function, the same rules and the same count.

**This treats the symptom, not the cause.** The model still misspells the
name as often as before; the couple no longer sees it. We do not know why
it happens, and wording did not settle it.

A name is put right only when all of these hold:

- Every word of the stored name is there, in order, and exactly one word
  is wrong, by one letter added, dropped or replaced.
- What is written is not itself a stored name, and it fits only one.
- The wrong word has at least four letters in the stored name. "של" is
  one letter away from "טל", and so are too many other real words.
- The letter is not one Hebrew joins to a word: "לסטודיו טל" is right.

Case 11, "כמה נשאר לי לשלם לצלם?", 40 answers each way:

| | Couple sees a wrong name | Answers put right |
| --- | --- | --- |
| Before | 22 | none |
| After | 0 | 28 |

The 28 is the real rate of the slip. `Answer.name_fixes` gives the count
for each answer, and the tools set prints how many answers needed it. The
cases are judged on the corrected text, which is what the couple reads,
so without that count a green run would hide the slip.

`check_name_fix()` proves it with a fake model: it fails on the code from
before the fix, and it checks that right names, names with a joined
letter and near words come back unchanged.

The limit: only vendor names can be put right, because only they have a
stored original to compare with. Other garbled or ill-chosen words, such
as "מוקלט" or "לספקטור", stay. Nothing stored says what the word should
have been, so code cannot recognise them; a person reading can.

Known limit: a joined letter together with a wrong one, "לסודיו טל" for
"לסטודיו טל", is not put right. That is two letters away from the stored
name, and the rule is one.

Also not put right, on purpose: a name with two wrong letters, one word of
a name used alone, and a name whose wrong word is shorter than four
letters.

In the notes the slip is rare: 40 summary files over two weddings, 180
notes from the real model, and none needed a fix. `evaluate_summary`
prints how many names it put right, but its model is a fake one that
misspells on purpose. The real rate is in the tools set, whose count
includes the notes of the file case 15 writes.

After the notes were added, the tools set passed 17, 17 and 16 of 17. The
failure was case 8, with Arabic letters inside a Hebrew word: the known
slip described above ("מקدان"), in an answer whose instructions and tool result
this change did not touch.

## Words that change the meaning

Three times today an answer passed every check and still said something
false, because a Hebrew word came out wrong:

- "סעיף הביטוח" (insurance) for "סעיף הביטול" (cancellation).
- "תקציב האבטחה" (security budget) in a sentence about the commitments.
- "מצאנו כמה ספקים" (we found several vendors) when no vendor was found.

Both came back later: "סעיף הביטוח" in the demo run of main, about
סטודיו טל, and "מצאנו מספר ספקים" in case 7, when exactly one vendor
was found.

Smaller slips of the same kind recur: "מקקדמה", "ינים", "סימון קצר" for
"סיכום". This model garbles Hebrew words in ways that change what the
sentence means, and no deterministic check of ours catches that: the
numbers, the ₪ strings and the script are all right. Case 8 now
requires the word "ביטול", which catches the first one only. That is
why the run prints every answer in full, and a person reads them.

## A marked title that made the notes copy

30 December 2026. The title of the summary file was put between two lines
of stars. The model chooses its notes from the same text, and on the page
the notes were now whole lines copied from the sections above them. Notes
were asked for 15 times each way, over two weddings:

| Title in the text the model reads | Notes that copy a line |
| --- | --- |
| Plain | 0 of 138 |
| Between lines of stars | 44 of 137 |

No instruction had changed. So the title is marked only in what the couple
sees, and the model reads the text it read before, character for
character. `evaluate_summary` checks that its title is plain.

## A number the model invented

30 December 2026, in the tools set. Case 4 asks "חרגנו מהתקציב?". The tool
returned "15,250 ₪" as the amount paid, and the answer said:

> שולם מתוכו 15,000 ₪ (15,250 ₪)

15,000 is not in the tool's result, in the question or in the stored
wedding. It looks like 15,250 rounded, though the instructions say never
to round and to copy amounts exactly as written.

This is a new kind of fault among those recorded for this set. The others
were garbled words or letters; this is a wrong number in an answer about
money, and the couple cannot tell which of the two amounts is true.

The set caught it, twice over: "₪ not copied: 15,000 ₪" and "number not in
tool output: 15000". That is exactly what these two checks are for. They
see only a number that is in neither the result nor the question: a real
amount given the wrong meaning would pass. They also ran only in the
evaluation, so the couple would have seen this one. Now `answer_question`
checks too: see the next section.

It happened once in the six runs of the set made for the change to the
summary file. The last three passed 15, 16 and 17 of 17; the other two
failures were case 8, the known Arabic letters inside "מקדמה". The change
did not cause them: `budget_tools.py` does import `summary.py`, but only
the summary tool uses it, and with a fake model in place of the real one,
everything sent to the model was identical before and after the change in
all 17 cases.

## Invented numbers are stopped in code

30 December 2026. `number_check.invented_numbers` runs on every answer in
`answer_question`. A number that is in neither the tool's result nor the
question is invented. Then:

1. The model is asked once more, with the very same request. No line is
   added to the prompt: this file has several cases of a line that harmed
   other answers.
2. If the second answer has an invented number too, or is empty, no answer
   of the model is shown. The couple gets a short message and the figures
   the tool returned, worded by code (`plain_result`).

`Answer.rejections` counts the answers thrown away: 0, 1 or 2.

A check that rejects right answers is worse than none, so values are
compared and not strings, and it was measured on more than the set. The 17
questions of the set never set it off. Other questions did, each time on a
right answer:

| Version of the check | Tools set, 3 runs | Other questions, 3 times each |
| --- | --- | --- |
| Commas, spaces, ₪, agorot, dates | 0 of 51 | 3 of 48 |
| And numbers in Hebrew words | 0 of 51 | 2 of 60 |
| And counts of what the tool returned | 0 of 51 | 0 of 60 |

- The 3: the couple wrote "מאה ועשרים אורחים" and the answer said 120.
- The 2: "יש לכם 4 ספקים", counting the vendors in the result. A number
  before "ספקים", "תשלומים" or "סוגים" now passes if the result has a list
  at least that long.

There were 16 other questions in the first row and 20 after it; they were
asked by hand and are not a set in the repository. What they taught is in
`check_rejected_answers()`.

In these runs the model invented no number, so a real slip put right by
the second try has not been seen yet; that path is tested with a fake
model. The recorded answer with "15,000 ₪ (15,250 ₪)" is rejected. The
message with the tool's figures was seen with the real model, in the
wrong rejections above.

What the check does not catch:

- A real amount given the wrong meaning: "שולם 62,750 ₪", when that is
  what is left to pay, passes. The number is in the result.
- An invented number written in words ("חמישה עשר אלף"). Words are read
  only in the question and the result, because in an answer they are
  mostly counts ("שני ספקים").
- A wrong count, when the result has a list at least that long.

The three runs of the final code passed 17, 17 and 17 of 17. The three
before them, with the check one version earlier, passed 17, 16 and 16:

- Case 8, the known Arabic letters inside "מקדמה".
- Case 14, a new fault: the model repeated "שאין ספק" without end. No
  number was in it, so this check let it through. See the next section.

## An answer without an end

30 December 2026. Asked "כמה נשאר לשלם לצלם?" on the wedding with no
types, the model once wrote "אין ספק שזה מבלבל, אך אין אצלנו ספק שאין ספק
שאין ספק" and went on for 167,097 characters. The couple would have seen
all of it.

Now an answer longer than 5,000 characters (`MAX_ANSWER_LENGTH`) is treated
exactly as one with an invented number: the same request once more, with no
line added to the prompt, and then the tool's own figures. It is counted in
the same `Answer.rejections`.

The limit was chosen by measuring right answers:

| Answers | Longest |
| --- | --- |
| Tools set, 166 answers | 394 characters |
| A wedding with 20 vendors with long names, 30 answers | 2,262 characters |

The longest one lists every debt with its date, so it grows with the number
of vendors. 5,000 is more than twice that, enough for some 40 such vendors.
A lower limit could cut off a right list; a higher one would only show more
of a broken answer. For a wedding with many more vendors it would have to
grow.

After the change: 17, 17 and 17 of 17 in the tools set, and no answer was
rejected there, in the 60 answers to other questions, or on the wedding
with 20 vendors. The endless answer was seen once and did not come back,
so the handling is tested with a fake model.

Known limits: the length is checked only when the whole answer has arrived,
so the couple still waits for the model to finish. A repetition shorter
than the limit passes.
