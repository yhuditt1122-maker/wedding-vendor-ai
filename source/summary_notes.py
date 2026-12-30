"""The notes in the couple's summary file: one call to the model.

The model gets the summary that ordinary code already worded, and picks
what is worth pointing out. It computes nothing. What can be measured is
enforced here and not only asked for in the prompt: the cap of
MAX_NOTES, and that every number in a note appears in the summary.
"""

import logging
import re

from dotenv import load_dotenv
from openai import OpenAI, OpenAIError
from pydantic import BaseModel, Field

from source.contract_parser import MODEL

load_dotenv()
log = logging.getLogger(__name__)

MAX_NOTES = 5

NOTES_PROMPT = f"""You choose what a couple should notice in the summary
of their wedding contracts. Ordinary code wrote the summary; the facts
come only from it.
- Return at most {MAX_NOTES} notes, the most important first. Fewer is
  fine. Each note is one short sentence about one thing.
- A note is about something that costs money or is about to be due: an
  overrun, a conflict between contracts and what it costs, a payment that
  is due soon, a vendor whose amount is unknown, a final guest count
  deadline.
- Do not repeat a figure that asks nothing of the couple, such as a
  vendor that is paid in full.
- Write in Hebrew only. Copy vendor names as written.
- Never compute a number: do not add, subtract, multiply or round, and do
  not count days between dates. Copy amounts and dates exactly as written
  in the summary. Do not number the notes."""

NUMBER = re.compile(r"\d(?:[\d,.]*\d)?")
SHEKELS = re.compile(r"\d[\d,.]*\s*₪")


class SummaryNotes(BaseModel):
    """The model's output."""

    notes: list[str] = Field(description="Short notes in Hebrew, the most important first")


class NotesError(RuntimeError):
    """The model gave no notes that can be used."""


def copies_its_numbers(note: str, facts: str) -> bool:
    """Whether every number and every ₪ amount in the note is in facts as written."""
    return (set(NUMBER.findall(note)) <= set(NUMBER.findall(facts))
            and all(amount in facts for amount in SHEKELS.findall(note)))


def choose_notes(facts: str) -> list[str]:
    """Up to MAX_NOTES notes on the summary text in facts.

    A note with a number that is not in facts is dropped, because it was
    computed or invented. Raises NotesError if the call fails, or if the
    model wrote notes and none of them can be used.
    """
    try:
        response = OpenAI().chat.completions.parse(
            model=MODEL,
            messages=[
                {"role": "system", "content": NOTES_PROMPT},
                {"role": "user", "content": facts},
            ],
            response_format=SummaryNotes,
            reasoning_effort="low",  # as in assistant.py, and for the same reason
        )
    except OpenAIError as error:
        raise NotesError(f"The call for notes failed: {error}") from error
    parsed = response.choices[0].message.parsed
    if parsed is None:
        raise NotesError("The model did not return structured notes.")
    written = [" ".join(note.split()) for note in parsed.notes if note.strip()]
    kept = []
    for note in written:
        if copies_its_numbers(note, facts):
            kept.append(note)
        else:
            log.warning("note dropped, a number is not in the summary: %s", note)
    if written and not kept:
        raise NotesError("Every note had a number that is not in the summary.")
    return kept[:MAX_NOTES]
