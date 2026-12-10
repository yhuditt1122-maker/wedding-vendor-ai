# Evaluation: contract extraction

`source/evaluate.py` runs every case through `extract_contract_terms` and
prints, for each one, what we expected, what came back, and pass or fail.

```
python -m source.evaluate
```

## How a case is judged

Automatically, field against field. No model judges the result.

A case checks the three fields every budget figure depends on,
`total_amount`, `price_per_guest` and `minimum_guests`, and `capacity`,
which scenario 3 compares with a caterer's minimum. A field expected
to be `None` must come back `None`: the most expensive mistake this
module can make is a number the contract never stated, and a check that
skipped empty fields would let that through.

Vendor names, dates and cancellation terms are not checked yet. They are
free text, and comparing them needs rules we have not written.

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
| Misleading | A Hebrew venue contract with a capacity of 300 people and a 5,000 NIS deposit, the balance set by the final guest count. Expected: `capacity` 300, everything else `None`. | 300 looks like a minimum and 5,000 looks like a total. Neither is. Reading capacity as a minimum would later make the venue look like it contradicts the caterer when it does not (scenario 3). |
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

| Case | Replies | Expected | Why |
| --- | --- | --- | --- |
| A direct answer | "4500" | 4500 from the couple, 1 question | The plain path. |
| An ambiguous answer | "4500, אולי לשעה", then "חמש שעות, 22500 סך הכול" | 22500 from the couple, 2 questions | The model must ask, then copy 22500, not compute 4500 × 5. |
| The couple does not know | "עוד לא סגרנו" | Unknown, 1 question | Not knowing must not become a number. |
| Hebrew | A Hebrew contract, "סגרנו על 6000" | 6000 from the couple, 1 question | Couples answer in Hebrew. |
| Evasive replies | Three replies that give no amount | Unknown, at most 3 questions | The chat must end. The real model tends to give up early, so the cap itself is proved by the fake-model test. |

Every contract here says the price is not agreed, in English or Hebrew:
the wording that once made the chat end without asking.

## What these sets do not cover

- Deposits, paid amounts and payment dates.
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
