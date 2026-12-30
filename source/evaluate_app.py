"""Evaluation set for what the couple enters on the web page (app.py): a
contract and the total budget.

Run from the project root:  python -m source.evaluate_app

No browser, no real model and no API key: a fake model returns turns
written in advance, and the cases call the page's steps as its buttons
do. Every case works on its own temporary file, never on the couple's
data. The rules of the chat itself are tested in evaluate_chat.py.
"""

import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

from openai import OpenAIError

import app
import source.contract_parser as parser
from source import summary_notes
from source.contract_parser import MAX_QUESTIONS, AmountChatTurn, ExtractedTerms
from source.models import ContractTerms, Payment, VendorRecord, Wedding
from source.storage import load_wedding, save_wedding
from source.summary_notes import SummaryNotes

DJ = ExtractedTerms(vendor_name="די ג'יי עידו", vendor_type="music")
CATERER = ExtractedTerms(vendor_name="קייטרינג רון", vendor_type="catering",
                         price_per_guest=200, minimum_guests=260)
STORED = "רון קייטרינג"
PAYMENTS = [Payment(amount=5000, description="מקדמה", paid=True)]


def question(text: str) -> AmountChatTurn:
    return AmountChatTurn(status="ask", question=text)


def total(amount: float) -> AmountChatTurn:
    return AmountChatTurn(status="answered", total_amount=amount)


class Page:
    """The page's steps on a temporary wedding, with a fake model.

    turns are what the model returns after the terms, in order; an exception is
    raised instead. sent holds the messages of each call in the chat.
    """

    def __init__(self, terms: ExtractedTerms, turns=(), vendors=()):
        self.terms, self.turns, self.sent = terms, list(turns), []
        self.vendors = list(vendors)

    def _parse(self, *, messages, response_format, **_):
        if response_format is ExtractedTerms:
            reply = self.terms
        else:
            self.sent.append([m["content"] for m in messages])
            reply = self.turns.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(parsed=reply))])

    def __enter__(self):
        self.folder = tempfile.TemporaryDirectory()
        self.real = parser.OpenAI, summary_notes.OpenAI, app.WEDDING_FILE
        fake = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(parse=self._parse)))
        parser.OpenAI = summary_notes.OpenAI = lambda: fake
        app.WEDDING_FILE = Path(self.folder.name) / "wedding.json"
        save_wedding(Wedding(total_budget=90000, vendors=self.vendors), app.WEDDING_FILE)
        return self

    def __exit__(self, *_):
        parser.OpenAI, summary_notes.OpenAI, app.WEDDING_FILE = self.real
        self.folder.cleanup()

    def stored(self) -> list[tuple]:
        """(name, total, where the total came from) of every stored vendor."""
        return [(v.terms.vendor_name, v.terms.total_amount, v.terms.total_amount_source)
                for v in load_wedding(app.WEDDING_FILE).vendors]


def save_unchanged(draft: app.Draft, same_vendor=None) -> app.SaveStep:
    """Click save, or yes or no, with the boxes as the page filled them."""
    return app.save_step(draft, draft.contract.vendor_name, draft.contract.total_amount, same_vendor)


def direct_answer() -> list[tuple]:
    with Page(DJ, [question("מה הסכום הכולל?"), total(4500)]) as page:
        asked = app.start_draft("חוזה")
        answered = app.reply_step(asked, "4500")
        before = page.stored()
        saved = save_unchanged(answered)
        return [
            ("the page asks at once", asked.question, "מה הסכום הכולל?"),
            ("the chat is over", (answered.question, answered.chat), (None, None)),
            ("nothing is stored before save", before, []),
            ("stored, as the couple's", page.stored(), [("די ג'יי עידו", 4500, "couple")]),
            ("the draft is gone, so it is not saved twice", saved.draft, None),
            ("the budget shows it", "התחייבויות לספקים:** 4,500 ₪" in app.budget_text(), True),
        ]


def ambiguous_answer() -> list[tuple]:
    clarify = "4500 לשעה או בסך הכול?"
    with Page(DJ, [question("מה הסכום הכולל?"), question(clarify), total(22500)]) as page:
        first = app.start_draft("חוזה")
        second = app.reply_step(first, "4500, נדמה לי לפי שעה")
        third = app.reply_step(second, "22500 סך הכול")
        save_unchanged(third)
        return [
            ("a clarifying question takes the first one's place", second.question, clarify),
            ("no total yet", second.contract.total_amount, None),
            ("the model gets the whole history", page.sent[-1][2:],
             ["מה הסכום הכולל?", "4500, נדמה לי לפי שעה", clarify, "22500 סך הכול"]),
            ("stored, as the couple's", page.stored(), [("די ג'יי עידו", 22500, "couple")]),
        ]


def question_cap() -> list[tuple]:
    with Page(DJ, [question(f"שאלה {i}") for i in range(1, MAX_QUESTIONS + 3)]) as page:
        draft, seen = app.start_draft("חוזה"), []
        while draft.question is not None:
            seen.append(draft.question)
            draft = app.reply_step(draft, "לא בטוחים")
        save_unchanged(draft)
        return [
            (f"{MAX_QUESTIONS} questions and no more", seen, [f"שאלה {i}" for i in range(1, MAX_QUESTIONS + 1)]),
            ("stored as unknown", page.stored(), [("די ג'יי עידו", None, None)]),
            ("the budget names it", "לא ידוע:** די ג'יי עידו" in app.budget_text(), True),
        ]


def stored_caterer() -> VendorRecord:
    return VendorRecord(terms=ContractTerms(STORED, None, None, None, None, price_per_guest=180,
                                            minimum_guests=250, vendor_type="catering"), payments=PAYMENTS)


def similar_vendor(same: bool) -> tuple:
    hall = VendorRecord(terms=ContractTerms("גן האלה", 24000, None, None, None, capacity=220,
                                            total_amount_source="contract"))
    with Page(CATERER, vendors=[hall, stored_caterer()]) as page:
        draft = app.start_draft("חוזה")
        asked = save_unchanged(draft)
        before = page.stored()
        saved = save_unchanged(asked.draft, same)
        vendors = load_wedding(app.WEDDING_FILE).vendors
        return draft, asked, before, saved, vendors


def similar_confirmed() -> list[tuple]:
    draft, asked, before, saved, vendors = similar_vendor(True)
    return [
        ("a price per guest with a minimum opens no chat", draft.question, None),
        ("the page asks about the stored name", asked.draft.similar, STORED),
        ("nothing is stored before the answer", [name for name, *_ in before], ["גן האלה", STORED]),
        ("one caterer, stored name kept", [v.terms.vendor_name for v in vendors], ["גן האלה", STORED]),
        ("new price, old payments", (vendors[1].terms.price_per_guest, vendors[1].payments), (200, PAYMENTS)),
        ("the conflict with the hall is returned",
         [part in saved.conflicts[0] for part in ("260", "220", "8,000 ₪")], [True] * 3),
    ]


def similar_declined() -> list[tuple]:
    _, _, _, saved, vendors = similar_vendor(False)
    return [
        ("two caterers", [v.terms.vendor_name for v in vendors], ["גן האלה", STORED, "קייטרינג רון"]),
        ("the stored one is unchanged", vendors[1], stored_caterer()),
        ("saved", saved.draft, None),
    ]


def name_changed_after_asking() -> list[tuple]:
    with Page(CATERER, vendors=[stored_caterer()]) as page:
        asked = save_unchanged(app.start_draft("חוזה"))
        app.save_step(asked.draft, "המטבח של דנה", None, True)
        new_name = [name for name, *_ in page.stored()]
    with Page(CATERER, vendors=[stored_caterer()]) as page:
        asked = save_unchanged(app.start_draft("חוזה"))
        again = app.save_step(asked.draft, "קייטרינג רון ובניו", None, True)
        return [
            ("a yes does not merge a vendor of another name", new_name, [STORED, "המטבח של דנה"]),
            ("another similar name is asked about again",
             (again.draft.asked_name, len(page.stored())), ("קייטרינג רון ובניו", 1)),
        ]


def boxes_edited() -> list[tuple]:
    hall = ExtractedTerms(vendor_name="גן האלה", vendor_type="venue", total_amount=24000)

    def stored_after(name, amount):
        with Page(hall) as page:
            step = app.save_step(app.start_draft("חוזה"), name, amount)
            return page.stored() or step.message

    return [
        ("unchanged: the contract's total", stored_after("גן האלה", 24000), [("גן האלה", 24000, "contract")]),
        ("changed: the couple's", stored_after(" אולם האלה ", 25000), [("אולם האלה", 25000, "couple")]),
        ("no name: not saved", stored_after("  ", 24000), "צריך שם ספק כדי לשמור."),
        ("a negative total: not saved", stored_after("גן האלה", -5), "הסכום לא יכול להיות שלילי."),
        ("no contract: nothing to save", app.save_step(None, "גן האלה", 5).draft, None),
    ]


def total_budget() -> list[tuple]:
    with Page(DJ) as page:
        app.WEDDING_FILE.unlink()  # a couple that starts from nothing
        empty = app.stored_budget(), "תקציב:** לא הוזן" in app.budget_text()
        app.save_budget(120000)
        first = app.stored_budget(), "תקציב:** 120,000 ₪" in app.budget_text()
    with Page(DJ, vendors=[stored_caterer()]) as page:
        before = app.stored_budget()
        refused = []
        for wrong in (None, 0, -5):
            app.save_budget(wrong)
            refused.append(app.stored_budget())
        app.save_budget(40000)
        return [
            ("no file yet: an empty box, and no budget shown", empty, (None, True)),
            ("the first budget is stored and shown", first, (120000, True)),
            ("the box shows the stored budget", before, 90000),
            ("empty, zero and negative change nothing", refused, [90000] * 3),
            ("a new budget replaces the old one", app.stored_budget(), 40000),
            ("an overrun is shown at once", "חריגה מהתקציב:** 5,000 ₪" in app.budget_text(), True),
            ("the vendors are untouched", load_wedding(app.WEDDING_FILE).vendors, [stored_caterer()]),
        ]


def summary_shown() -> list[tuple]:
    note = "נשאר לשלם לרון קייטרינג 40,000 ₪."
    with Page(DJ, [SummaryNotes(notes=[note])], vendors=[stored_caterer()]):
        text, button, path = app.create_summary()
        file = Path(path.strip("`")).read_text(encoding="utf-8")
        return [
            ("the page shows the text of the file", text, file),
            ("the note is there once", text.count(note), 1),
            ("the button gives that file", Path(button.value["path"] if isinstance(button.value, dict)
                                                else button.value).name, "summary.txt"),
        ]


def calls_fail() -> list[tuple]:
    error = OpenAIError("no connection")
    with Page(DJ, [question("מה הסכום?"), error, total(4500)]) as page:
        asked = app.start_draft("חוזה")
        failed = app.reply_step(asked, "4500")
        retried = app.reply_step(failed, "4500")
        history = page.sent[-1][2:]
    with Page(DJ, [error]) as page:
        no_chat = app.start_draft("חוזה")
        app.save_step(no_chat, "די ג'יי עידו", 4500)
        return [
            ("the question stays, with a message", (failed.question, bool(failed.message)), ("מה הסכום?", True)),
            ("the same reply can be sent again, once in the history",
             (retried.contract.total_amount, history), (4500, ["מה הסכום?", "4500"])),
            ("no first question: a total can be typed", (no_chat.question, page.stored()),
             (None, [("די ג'יי עידו", 4500, "couple")])),
        ]


# Each case returns (check, got, expected) tuples.
CASES = [
    ("missing total, a direct answer", direct_answer),
    ("missing total, an ambiguous answer and a clarifying question", ambiguous_answer),
    ("missing total, the question cap", question_cap),
    ("a similar stored vendor, confirmed", similar_confirmed),
    ("a similar stored vendor, declined", similar_declined),
    ("the name changed after the question about a similar vendor", name_changed_after_asking),
    ("the name and the total edited in the boxes", boxes_edited),
    ("setting the total budget", total_budget),
    ("the summary on the page", summary_shown),
    ("a call to the model fails", calls_fail),
]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    passed = 0
    for name, run in CASES:
        checks = run()
        wrong = [c for c in checks if c[1] != c[2]]
        passed += not wrong
        print(f"{'FAIL' if wrong else 'PASS'}  {name}")
        for check, got, expected in checks:
            if got == expected:
                print(f"      ok: {check}")
            else:
                print(f"      WRONG: {check}\n        expected: {expected}\n        got:      {got}")
    print(f"\n{passed} of {len(CASES)} cases passed.")
    return 0 if passed == len(CASES) else 1


if __name__ == "__main__":
    sys.exit(main())
