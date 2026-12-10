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

## What this set does not cover

- The scenario 2 chat. The "Price to be agreed" failure was in that
  chat, and this set tests only that extraction leaves the total empty.
  Testing the chat needs scripted couple replies.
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
