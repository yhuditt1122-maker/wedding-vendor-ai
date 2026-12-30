# Course modules: what is used, and why

> A technique is not added to a product only because the course has a
> module about it (course booklet, section 12.9.3).

So each module below is a decision, and "not used" is as much an answer
as "used".

| Module | Technique | In the MVP | In short |
| --- | --- | --- | --- |
| 3 | Working with language models | Yes | Extraction, a short chat, structured output, evaluation sets |
| 4 | Tool calling | Yes | Four tools, and a forced choice that also classifies the question |
| 5 | RAG | No | There is no collection to retrieve from |
| 6 | Agent loop | In a bounded form | One loop about one missing amount; no loop over the tools |
| 7 | Fine-tuning | No | Too few examples, and the faults had cheaper answers |

## Module 3: working with language models

**Technique.** Prompts with explicit rules, output in a fixed structure,
a conversation that keeps its history, and measuring the result.

**In the MVP.** Yes.

**Why.** A contract is free text in any wording, in Hebrew or in English.
Ordinary code cannot read "minimum 250 portions" in all the ways vendors
write it; a model can. What it returns must be typed values, because
ordinary code then compares and adds them.

**Where.**

- Extracting a contract's terms: `extract_contract_terms` in
  source/contract_parser.py.
- The chat about a total the contract does not state:
  `ask_couple_for_total`, in the same file.
- The notes in the summary file: `choose_notes` in
  source/summary_notes.py.
- Structured output: the pydantic types `ExtractedTerms`,
  `AmountChatTurn` and `SummaryNotes`. Closed lists (`Literal`) are used
  where the model must classify and not word something.
- The evaluation sets: source/evaluate.py and the other evaluate_*.py
  files, described in design/evaluation.md.

## Module 4: tool calling

**Technique.** The model chooses a function and its arguments; ordinary
code runs it.

**In the MVP.** Yes.

**Why.** The couple asks in free words, but every number must come from
code. With tools the model decides what is being asked, and never
computes the answer.

**Where.** The four functions are in source/budget_tools.py:
`get_budget_status`, `get_vendor_details`, `list_unpaid_payments` and
`write_wedding_summary`. Their definitions, and the two calls around
them, are in source/assistant.py.

The first call must choose a tool (`tool_choice="required"`), so the
choice works as a classifier: it sorts a free question into one of four
kinds. The second call gets the result as plain text, with no tools, and
only words the answer. This differs from the course, and the reason is in
design/modules.md, "Deviation from the course: the result goes back as
text".

## Module 5: RAG

**Technique.** Retrieving the relevant passages from a large collection,
and giving only those to the model.

**In the MVP.** No.

**Why.** There is no collection. Each extraction has one contract, the
one the couple pasted, and the model gets all of it. Later questions are
answered from the stored terms, not from contract text.

The original work proposal mapped the contracts to RAG. During the work
it became clear that this is a problem of extraction and normalisation,
not of retrieval. The contract is already in our hands; the hard part is
to turn "מינימום 250 מנות" and "180 ש"ח לאורח" into numeric fields that
can be compared.

**The limit without it.** The couple cannot ask about a clause that has
no field, for example when the music must stop. The contract's text is
not stored, so there is nothing to search.

**When it would fit.** When a couple has dozens of contracts and wants to
ask a free question across all of them. design/vision.md has the wider
capability: asking about the contracts in plain language. It would first
need the contracts' text to be stored.

## Module 6: agent loop

**Technique.** The model works in a loop: it chooses a step, sees the
result, and decides whether to go on or to stop.

**In the MVP.** In a bounded form.

**What exists.** `ask_couple_for_total` in source/contract_parser.py. On
each turn the model returns a `status`, and so decides whether to ask
again or to finish. Code sets the bounds: it forces a first question if
the model did not ask one, and stops the loop at `MAX_QUESTIONS`.

**What was not built.** A full agent loop over the tools, which is
scenario 7 in design/scenarios.md.

**Why.** By section 7.1.2 of the course booklet, an agent loop is needed
only when the sequence of actions cannot be fixed in advance and also
cannot be computed by ordinary code. Here the main sequence is fixed:
extract, save, compute, report. Most of the couple's questions are
answered by one tool call.

**The limit without it.** A question that needs the details of several
vendors, one after the other, is not answered reliably. Three questions
were tried three times each on the test wedding of evaluate_tools.py:

| Question | Result |
| --- | --- |
| Which vendor has the most left to pay? | Answered 3 of 3: one tool returns every vendor's balance |
| Whose cancellation policy is better, the photographer's or the hall's? | Both policies in 1 of 3; in the others only one vendor was looked up |
| What is the difference in price between the photographer and the hall? | Refused 3 of 3 |

The last one would also need the difference to be computed in code,
because the model may not compute it.

## Module 7: fine-tuning

**Technique.** Adapting a model to a task with labelled examples of our
own.

**In the MVP.** No.

**Why.** It needs a large number of labelled examples, and we have twenty
labelled contracts, the cases in source/evaluate.py. They are also the
test set: a model trained on them could not be tested on them.

The two faults we measured were handled without touching the model:

- **Garbled Hebrew words.** `reasoning_effort` "low" instead of "minimal"
  raised the right answers from 51 to 62 of 65. The slip did not go away,
  so code puts a misspelled vendor name right (source/name_fix.py).
- **Not following a clear instruction.** The model sometimes skipped the
  first question to the couple. Code now asks it.

**The limit without it.** The first fault is reduced, not solved. Garbled
words that are not vendor names still reach the couple, and code cannot
recognise them. Fine-tuning might help there; we have not tested it. The
measurements are in design/evaluation.md.
