"""Evaluation set for the scenario 2 chat (see design/evaluation.md).

Run from the project root:  python -m source.evaluate_chat

Each case is a contract that states no amount, the couple's replies
written in advance, and what we expect. No model plays the couple. The
case runs the same path as main.py: extraction, then fill_missing_total.

A case passes when:
- the amount matches (None means it must stay unknown),
- an amount from the couple is marked as theirs, and an unknown one is not,
- the assistant asked at least one question (the past failure: the chat
  ended without asking), and no more than the case allows,
- after a reply in Hebrew, the next question is in Hebrew.
"""

import sys
from typing import Optional

from source.contract_parser import MAX_QUESTIONS, extract_contract_terms
from source.evaluate import same
from source.main import fill_missing_total

# (name, contract text, the couple's replies in order, expected amount,
#  most questions the assistant may ask)
CASES = [
    ("direct answer",
     "Lights by Omer: stage and dance-floor lighting for the evening. "
     "Price to be agreed.",
     ["4500"], 4500, 1),
    ("ambiguous answer, then clarified (copy 22500, not 4500 x 5)",
     "Photo booth rental by SnapBox for the reception, with an attendant on "
     "site. Price to be agreed.",
     ["4500, אולי לשעה", "חמש שעות, 22500 סך הכול"], 22500, 2),
    ("the couple does not know",
     "Valet parking by ParkEasy for the guests' cars. Price to be agreed.",
     ["עוד לא סגרנו"], None, 1),
    ("Hebrew contract, Hebrew answer",
     "להקת 'גרוב' – הופעה חיה בקבלת הפנים ובמסיבה. המחיר ייקבע בהמשך.",
     ["סגרנו על 6000"], 6000, 1),
    ("evasive three times hits the question cap",
     "Fireworks show by SkyBloom at the end of the evening. Price to be agreed.",
     ["It depends", "Something reasonable, like everyone else", "We'll see what feels right"],
     None, MAX_QUESTIONS),
]


class ScriptedCouple:
    """Answers each question with the next prepared reply, and records the chat."""

    def __init__(self, replies: list[str]):
        self.replies = list(replies)
        self.transcript: list[str] = []
        self.questions = 0
        self.last_reply = ""
        self.wrong_language = 0

    def __call__(self, question: str) -> str:
        self.questions += 1
        # After a Hebrew reply, the next question must be in Hebrew too.
        if has_hebrew(self.last_reply) and not has_hebrew(question):
            self.wrong_language += 1
        self.transcript.append(f"Assistant: {question}")
        reply = self.replies.pop(0) if self.replies else ""
        self.transcript.append(f"Couple:    {reply}" if reply else "Couple:    (no prepared reply left)")
        self.last_reply = reply
        return reply


def has_hebrew(text: str) -> bool:
    return any("֐" <= ch <= "׿" for ch in text)


def fmt(amount: Optional[float], source: Optional[str] = None) -> str:
    if amount is None:
        return "unknown"
    return f"{float(amount):g}" + (f" from {source}" if source else "")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    rows, transcripts = [], []
    for number, (name, text, replies, expected, max_questions) in enumerate(CASES, start=1):
        couple = ScriptedCouple(replies)
        try:
            contract = extract_contract_terms(text)
            fill_missing_total(contract, text, couple)
            amount, source = contract.total_amount, contract.total_amount_source
            problems = []
            if not same(expected, amount):
                problems.append("amount")
            if expected is not None and source != "couple":
                problems.append("not marked as the couple's")
            if couple.questions == 0:
                problems.append("asked no question")
            if couple.questions > max_questions:
                problems.append(f"asked {couple.questions} > {max_questions}")
            if couple.wrong_language:
                problems.append("answered Hebrew with a non-Hebrew question")
            result = "PASS" if not problems else "FAIL: " + ", ".join(problems)
            got = fmt(amount, source)
        except Exception as error:  # one broken case must not stop the run
            result, got = "FAIL: error", f"{type(error).__name__}: {error}"[:60]
        expected_text = fmt(expected, "couple" if expected is not None else None)
        rows.append((str(number), name, f"{couple.questions}/{max_questions}", expected_text, got, result))
        transcripts.append((number, name, couple.transcript))

    headers = ("#", "case", "questions", "expected", "got", "result")
    widths = [max(len(r[i]) for r in rows + [headers]) for i in range(len(headers))]
    line = lambda r: " | ".join(c.ljust(w) for c, w in zip(r, widths))
    print(line(headers))
    print("-+-".join("-" * w for w in widths))
    for row in rows:
        print(line(row))

    passed = sum(r[5] == "PASS" for r in rows)
    print()
    print(f"Passed {passed} of {len(rows)} cases.")

    print()
    for number, name, transcript in transcripts:
        print(f"--- {number}. {name}")
        for entry in transcript or ["(no chat)"]:
            print("  " + entry)
    return 0 if passed == len(rows) else 1


if __name__ == "__main__":
    sys.exit(main())
