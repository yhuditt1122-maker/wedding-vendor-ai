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
- every question is in Hebrew, whatever the contract's language: it has
  Hebrew letters and no letters other than Hebrew or Latin (Latin is
  allowed for vendor names).

check_question_cap() is a separate test with no real model: a fake model
that always asks again proves the chat stops after MAX_QUESTIONS.
check_first_question() is another: a fake model that never asks on its
first turn proves the code asks instead.
"""

import sys
from types import SimpleNamespace
from typing import Optional

from source.contract_parser import MAX_QUESTIONS, extract_contract_terms
from source.evaluate import same
from source.main import fill_missing_total
from source.models import ContractTerms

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
    # The contract that was saved as unknown with no question asked. The
    # model skips the question only sometimes, so these can pass by luck;
    # check_first_question() is the proof.
    ("past failure: no question asked, the couple does not know",
     "די ג'יי נועם, מוזיקה לאירוע. המחיר ייסגר בהמשך.",
     ["לא יודעים"], None, 1),
    # A bare number may be per hour, so one clarifying question is allowed.
    ("past failure: no question asked, the couple answers",
     "די ג'יי נועם, מוזיקה לאירוע. המחיר ייסגר בהמשך.",
     ["4500", "כן, 4500 סך הכול"], 4500, 2),
]


class ScriptedCouple:
    """Answers each question with the next prepared reply, and records the chat."""

    def __init__(self, replies: list[str]):
        self.replies = list(replies)
        self.transcript: list[str] = []
        self.questions = 0
        self.wrong_language = 0

    def __call__(self, question: str) -> str:
        self.questions += 1
        if not is_hebrew(question):
            self.wrong_language += 1
        self.transcript.append(f"Assistant: {question}")
        reply = self.replies.pop(0) if self.replies else ""
        self.transcript.append(f"Couple:    {reply}" if reply else "Couple:    (no prepared reply left)")
        return reply


def _hebrew_letter(ch: str) -> bool:
    return "֐" <= ch <= "׿"


def is_hebrew(text: str) -> bool:
    """Has Hebrew letters, and every letter is Hebrew or Latin."""
    letters = [ch for ch in text if ch.isalpha()]
    return any(_hebrew_letter(ch) for ch in letters) and all(
        _hebrew_letter(ch) or ch.isascii() for ch in letters
    )


def check_question_cap() -> bool:
    """With a fake model that always asks again, the chat must stop.

    No real model is called. Expected: the couple sees exactly
    MAX_QUESTIONS questions, the model is called once more and its next
    question is refused, the amount stays unknown and is not marked as the
    couple's, and every call carries the whole history.
    """
    import source.contract_parser as parser

    calls: list[int] = []  # number of messages sent on each call

    class FakeOpenAI:
        def __init__(self, *args, **kwargs):
            self.chat = SimpleNamespace(completions=SimpleNamespace(parse=self.parse))

        def parse(self, *, messages, **kwargs):
            calls.append(len(messages))
            turn = parser.AmountChatTurn(status="ask", question=f"שאלה מספר {len(calls)}: מה הסכום הכולל?")
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(parsed=turn))])

    shown: list[str] = []

    def evasive_couple(question: str) -> str:
        shown.append(question)
        return "לא בטוחים"

    contract = ContractTerms(None, None, None, None, None)
    real_openai = parser.OpenAI
    parser.OpenAI = FakeOpenAI
    try:
        fill_missing_total(contract, "Fake contract with no amount.", evasive_couple)
    finally:
        parser.OpenAI = real_openai

    expected_calls = [2 + 2 * i for i in range(MAX_QUESTIONS + 1)]  # history grows by 2 each turn
    checks = [
        (f"couple saw exactly {MAX_QUESTIONS} questions", len(shown) == MAX_QUESTIONS, len(shown)),
        (f"model called {MAX_QUESTIONS + 1} times, the last question refused", len(calls) == MAX_QUESTIONS + 1, len(calls)),
        ("every call carried the whole history", calls == expected_calls, calls),
        ("amount stayed unknown", contract.total_amount is None, contract.total_amount),
        ("not marked as the couple's", contract.total_amount_source is None, contract.total_amount_source),
    ]
    print("Question cap (fake model, no real model called):")
    for name, ok, got in checks:
        print(f"  {'PASS' if ok else 'FAIL'}  {name}  (got {got})")
    return all(ok for _, ok, _ in checks)


def check_first_question() -> bool:
    """With a fake model that does not ask on its first turn, the code asks.

    No real model is called. Whatever the first turn is, the couple must see
    the code's question, and the model's next turn must decide the result.
    A model that then keeps asking must still stop at MAX_QUESTIONS, so the
    code's question is counted.
    """
    import source.contract_parser as parser

    Turn = parser.AmountChatTurn
    again = Turn(status="ask", question="מה הסכום הכולל?")

    def chat(turns: list, vendor_name: Optional[str] = "די ג'יי נועם"):
        """Run the chat on these model turns; the last one repeats."""
        shown, sent, left = [], [], list(turns)

        class FakeOpenAI:
            def __init__(self, *args, **kwargs):
                self.chat = SimpleNamespace(completions=SimpleNamespace(parse=self.parse))

            def parse(self, *, messages, **kwargs):
                sent.append([m["content"] for m in messages])
                turn = left.pop(0) if len(left) > 1 else left[0]
                return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(parsed=turn))])

        def couple(question: str) -> str:
            shown.append(question)
            return "4500"

        contract = ContractTerms(vendor_name, None, None, None, None)
        real_openai = parser.OpenAI
        parser.OpenAI = FakeOpenAI
        try:
            fill_missing_total(contract, "Fake contract with no amount.", couple)
        finally:
            parser.OpenAI = real_openai
        return contract.total_amount, shown, sent

    ours = "כמה אתם צפויים לשלם בסך הכול לדי ג'יי נועם?"
    answered = Turn(status="answered", total_amount=4500)
    unknown = Turn(status="unknown")
    checks = []
    for name, first in [
        ("unknown", unknown),
        ("answered with an invented amount", Turn(status="answered", total_amount=999)),
        ("ask with no question", Turn(status="ask")),
        ("nothing", None),
    ]:
        amount, shown, sent = chat([first, answered])
        checks.append((f"first turn is {name}: the code asks, then 4500",
                       (amount, shown) == (4500, [ours]) and sent[-1][-2:] == [ours, "4500"],
                       (amount, shown)))
    amount, shown, _ = chat([unknown, unknown])
    checks.append(("unknown after the question stays unknown", (amount, shown) == (None, [ours]), (amount, len(shown))))
    amount, shown, _ = chat([again, answered])
    checks.append(("a question from the model is not replaced", shown == [again.question], shown))
    amount, shown, _ = chat([unknown, again])
    checks.append((f"the code's question counts: {MAX_QUESTIONS} in all",
                   amount is None and shown == [ours] + [again.question] * (MAX_QUESTIONS - 1), len(shown)))
    names = [q for name in (None, "SnapBox") for q in chat([unknown, unknown], name)[1]]
    checks.append(("no vendor name, or a Latin one",
                   len(names) == 2 and all(is_hebrew(q) for q in names) and "ל-SnapBox" in names[1], names))

    print("First question (fake model, no real model called):")
    for name, ok, got in checks:
        print(f"  {'PASS' if ok else 'FAIL'}  {name}  (got {got})")
    return all(ok for _, ok, _ in checks)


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
                problems.append(f"{couple.wrong_language} question(s) not in Hebrew")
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
    print()
    cap_ok = check_question_cap()
    first_ok = check_first_question()
    return 0 if passed == len(rows) and cap_ok and first_ok else 1


if __name__ == "__main__":
    sys.exit(main())
