"""Evaluation set for the summary file (design/scenarios.md, scenario 5).

Run from the project root:  python -m source.evaluate_summary

No model is called and no API key is needed: the notes are tested with a
fake model that breaks the rules the code enforces. Every case writes its
own temporary file, never the couple's data. The run ends with how many
vendor names were put right in the notes; the rate with the real model
is counted by evaluate_tools. The file of the first case is
printed, because whether it reads well is for a person to judge.
"""

import re
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

from openai import OpenAIError

from source import summary_notes
from source.budget_engine import budget_status
from source.budget_tools import NOTES_UNAVAILABLE, list_unpaid_payments, write_wedding_summary
from source.display import shekels
from source.models import ContractTerms, CountDeadlineConflict, Payment, VendorRecord, Wedding
from source.storage import save_wedding
from source.summary import build_summary, summary_text, write_summary

HALL, CATERER, PHOTOGRAPHER, DJ = "גן האלה", "מטעמי רון", "סטודיו גל", "די ג'יי עידו"

WEDDING = Wedding(total_budget=90000, vendors=[
    VendorRecord(
        terms=ContractTerms(HALL, 24000, None, "2027-06-10", "ביטול עד 90 יום לפני האירוע: החזר מלא.",
                            capacity=220, total_amount_source="contract", vendor_type="venue",
                            final_count_days_before=10),
        payments=[Payment(amount=6000, description="מקדמה", paid=True)]),
    VendorRecord(
        terms=ContractTerms(CATERER, None, None, "2027-06-20", None,
                            price_per_guest=200, minimum_guests=260, vendor_type="catering",
                            final_count_days_before=18),
        payments=[Payment(amount=13000, description="מקדמה", paid=True)]),
    VendorRecord(  # paid in full
        terms=ContractTerms(PHOTOGRAPHER, 11000, None, None, "המקדמה לא תוחזר.",
                            total_amount_source="couple", vendor_type="photographer"),
        payments=[Payment(amount=11000, description="תשלום מלא", paid=True)]),
    VendorRecord(  # no known amount, but something was paid
        terms=ContractTerms(DJ, None, None, None, None, vendor_type="music"),
        payments=[Payment(amount=500, description="מקדמה", paid=True)]),
])


def written(wedding: Wedding) -> str:
    with tempfile.TemporaryDirectory() as folder:
        path = write_summary(build_summary(wedding), Path(folder) / "data" / "summary.txt")
        return path.read_text(encoding="utf-8")


def section(text: str, title: str) -> str:
    """The text under one heading, up to the next heading."""
    after = text.split(f"\n{title}\n{'=' * len(title)}\n", 1)[1]
    return re.split(r"\n\n[^\n]+\n=+\n", after, maxsplit=1)[0]


def vendor_block(text: str, name: str) -> str:
    return section(text, "הספקים").split(f"* {name}\n", 1)[1].split("\n\n", 1)[0]


def order_and_title() -> list[tuple]:
    summary = build_summary(WEDDING)
    headings = lambda text: re.findall(r"\n\n([^\n]+)\n=+\n", text)
    before, after = ["תמונת התקציב", "התנגשויות בין חוזים", "מה נשאר לשלם, לפי ספק"], ["הספקים"]
    text = summary_text(summary, ["הערה"])
    title = text.split("\n")[:3]
    return [
        ("the notes come after what is left to pay, before the vendors", headings(text), before + ["שימו לב"] + after),
        ("with no notes yet, no section for them", headings(summary_text(summary)), before + after),
        ("the model gets a plain title", summary_text(summary).split("\n")[0], "סיכום החתונה"),
        ("the title is between two lines of stars", title, ["*" * 40, "סיכום החתונה", "*" * 40]),
    ]


def every_vendor() -> list[tuple]:
    text = written(WEDDING)
    blocks = {name: vendor_block(text, name) for name in (HALL, CATERER, PHOTOGRAPHER, DJ)}
    return [
        ("one block per vendor", section(text, "הספקים").count("\n* "), 4),
        ("hall: total, paid, left, due, count",
         [part in blocks[HALL] for part in
          ("סוג: אולם", "סכום כולל: 24,000 ₪", "שולם: 6,000 ₪", "נשאר לשלם: 18,000 ₪",
           "10.6.2027", "10 ימים לפני", "90 יום")], [True] * 7),
        ("caterer: total from the minimum, and it says so",
         "סכום כולל: 52,000 ₪ (המחיר לאורח כפול המינימום שבחוזה)" in blocks[CATERER], True),
        ("photographer: the total is marked as the couple's",
         "סכום כולל: 11,000 ₪ (לפי מה שמסרתם" in blocks[PHOTOGRAPHER], True),
        ("DJ: total and left unknown, paid shown",
         [part in blocks[DJ] for part in
          ("סכום כולל: לא ידוע", "נשאר לשלם: לא ידוע", "שולם: 500 ₪")], [True] * 3),
    ]


def budget_matches() -> list[tuple]:
    summary = build_summary(WEDDING)
    status = budget_status(WEDDING.vendors, WEDDING.total_budget)
    shown = section(written(WEDDING), "תמונת התקציב")
    return [
        ("same figures as budget_status", summary.budget, status),
        ("vendors' totals add up to committed",
         sum(v.total for v in summary.vendors if v.total is not None), status.committed),
        ("vendors' left adds up to left_to_pay",
         sum(v.left_to_pay for v in summary.vendors if v.left_to_pay is not None), status.left_to_pay),
        ("the file shows them",
         [line in shown for line in
          (f"תקציב: {shekels(status.total_budget)}",
           f"התחייבויות לספקים: {shekels(status.committed)}",
           f"שולם עד כה: {shekels(status.paid)}",
           f"נשאר לשלם: {shekels(status.left_to_pay)}",
           f"יתרה בתקציב: {shekels(status.remaining_budget)}")], [True] * 5),
        ("the vendor with no amount is named there", DJ in shown, True),
    ]


def conflicts_shown() -> list[tuple]:
    shown = section(written(WEDDING), "התנגשויות בין חוזים")
    capacity, deadline = shown.strip().split("\n")
    return [
        ("capacity: 260 over 220, 40 portions, 8,000",
         [part in capacity for part in (HALL, CATERER, "260", "220", "40", "8,000 ₪")], [True] * 6),
        ("count deadline: the binding one is 18",
         [part in deadline for part in (HALL, CATERER, "המוקדם: 18 יום")], [True] * 3),
        ("both kinds are in the data",
         [isinstance(c, CountDeadlineConflict) for c in build_summary(WEDDING).conflicts], [False, True]),
    ]


def unpaid_matches_the_tool() -> list[tuple]:
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "wedding.json"
        save_wedding(WEDDING, path)
        tool = [(p["vendor_name"], p["left_to_pay"]) for p in list_unpaid_payments(path)]
    shown = section(written(WEDDING), "מה נשאר לשלם, לפי ספק")
    return [
        ("same vendors and amounts as list_unpaid_payments",
         [(v.name, shekels(v.left_to_pay)) for v in build_summary(WEDDING).unpaid], tool),
        ("the vendor paid in full is left out", PHOTOGRAPHER in shown, False),
        ("the vendor with no amount is there", f"{DJ}: סכום לא ידוע" in shown, True),
    ]


def over_budget() -> list[tuple]:
    shown = section(written(Wedding(total_budget=80000, vendors=WEDDING.vendors)), "תמונת התקציב")
    return [("overrun shown, and no remaining budget",
             ["חריגה מהתקציב: 7,000 ₪" in shown, "יתרה בתקציב" in shown], [True, False])]


def nothing_saved() -> list[tuple]:
    text = written(Wedding())
    return [("each part says it is empty",
             [part in text for part in ("תקציב: לא הוזן", "לא נמצאו התנגשויות",
                                        "אין תשלומים פתוחים", "עדיין לא נשמרו ספקים")], [True] * 4)]


NAME_FIXES = []  # one count for every run of the tool


def tool_with_fake_model(answer, wedding: Wedding = WEDDING) -> tuple[list[str], int, dict]:
    """Run write_wedding_summary with a model that returns `answer`: a list
    of notes, None for no structured output, or an error to raise. Returns
    the lines under the notes heading, how many calls were made, and the
    tool's result."""
    calls = []

    def parse(**kwargs):
        calls.append(kwargs)
        if isinstance(answer, Exception):
            raise answer
        parsed = None if answer is None else summary_notes.SummaryNotes(notes=answer)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(parsed=parsed))])

    fake = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(parse=parse)))
    real_openai = summary_notes.OpenAI
    summary_notes.OpenAI = lambda: fake
    try:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "wedding.json"
            save_wedding(wedding, path)
            result = write_wedding_summary(path)
            NAME_FIXES.append(result["name_fixes"])
            text = Path(result["file"]).read_text(encoding="utf-8")
    finally:
        summary_notes.OpenAI = real_openai
    lines = section(text, "שימו לב").split("\n")
    # The tool returns the notes that are in the file, whatever the model did.
    assert lines == ([f"- {note}" for note in result["notes"]] or ["אין הערות."]), (lines, result["notes"])
    return lines, len(calls), result


def notes_are_capped() -> list[tuple]:
    words = ["ראשונה", "שנייה", "שלישית", "רביעית", "חמישית", "שישית", "שביעית"]
    lines, calls, result = tool_with_fake_model([f"הערה {w}" for w in words])
    return [
        ("seven notes, the first five kept", lines, [f"- הערה {w}" for w in words[:5]]),
        ("one call to the model", calls, 1),
        ("the tool returns the file and the vendor count",
         (Path(result["file"]).name, result["vendor_count"]), ("summary.txt", 4)),
        ("and the notes", result["notes"], [f"הערה {w}" for w in words[:5]]),
    ]


def invented_numbers_are_dropped() -> list[tuple]:
    good = "המנות העודפות של מטעמי רון עולות 8,000 ₪."
    lines, _, _ = tool_with_fake_model([
        "לשני הספקים יחד נשאר לשלם 57,500 ₪.",  # a sum nobody computed
        good,
        "חסרים 40 ₪.",  # 40 is in the summary, but as portions
        "נשאר לשלם לגן האלה 18000 ₪.",  # reformatted
    ])
    return [("only the note that copies its numbers is kept", lines, [f"- {good}"])]


def names_in_notes() -> list[tuple]:
    right = [f"נשאר לשלם ל{HALL} 18,000 ₪.", f"הסכום של {DJ} לא ידוע."]
    wrong, _, result = tool_with_fake_model(["סטודו גל כבר קיבל 11,000 ₪.", "מטעמי רון וגם מטעממי רון.", *right])
    kept, _, kept_result = tool_with_fake_model(right)
    return [
        ("misspelled names are put right, the others stay", wrong,
         [f"- {PHOTOGRAPHER} כבר קיבל 11,000 ₪.", f"- {CATERER} וגם {CATERER}.", *(f"- {n}" for n in right)]),
        ("and counted", result["name_fixes"], 2),
        ("right names stay as they are", (kept, kept_result["name_fixes"]), ([f"- {n}" for n in right], 0)),
    ]


def notes_fail() -> list[tuple]:
    unavailable = [f"- {NOTES_UNAVAILABLE}"]
    return [
        ("the API fails: the file is written and says so",
         tool_with_fake_model(OpenAIError("no connection"))[0], unavailable),
        ("no structured output", tool_with_fake_model(None)[0], unavailable),
        ("every note is dropped", tool_with_fake_model(["חסרים 123 ₪."])[0], unavailable),
        ("the model has nothing to say", tool_with_fake_model([])[0], ["אין הערות."]),
        ("no vendors: the model is not called", tool_with_fake_model(["הערה"], Wedding())[:2], (["אין הערות."], 0)),
    ]


def due_rule_is_shown() -> list[tuple]:
    text = written(Wedding(vendors=[VendorRecord(terms=ContractTerms(
        PHOTOGRAPHER, 9000, None, None, None, next_due_rule="14 יום לפני האירוע"))]))
    return [
        ("in the vendor's block", "מועד התשלום הבא: 14 יום לפני האירוע" in vendor_block(text, PHOTOGRAPHER), True),
        ("in what is left to pay", f"- {PHOTOGRAPHER}: 9,000 ₪, 14 יום לפני האירוע" in text, True),
    ]


# Each case returns (check, got, expected) tuples.
CASES = [
    ("four vendors, one with no amount: every vendor is there", every_vendor),
    ("the order of the sections, and the title", order_and_title),
    ("the figures match budget_status", budget_matches),
    ("the conflicts are there", conflicts_shown),
    ("unpaid matches the model's tool", unpaid_matches_the_tool),
    ("over budget", over_budget),
    ("an empty wedding", nothing_saved),
    ("a due term with no date", due_rule_is_shown),
    ("a model that writes seven notes", notes_are_capped),
    ("a model that writes numbers of its own", invented_numbers_are_dropped),
    ("a model that misspells vendor names", names_in_notes),
    ("a model that gives no usable notes", notes_fail),
]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    print(written(WEDDING))
    print("-" * 60)
    passed = 0
    for name, run in CASES:
        wrong = [(check, got, expected) for check, got, expected in run() if got != expected]
        passed += not wrong
        print(f"{'FAIL' if wrong else 'PASS'}  {name}")
        for check, got, expected in wrong:
            print(f"      {check}\n        expected: {expected}\n        got:      {got}")
    print(f"\nVendor names put right in the notes: {sum(NAME_FIXES)} "
          f"in {len(NAME_FIXES)} files (fake model).")
    print(f"{passed} of {len(CASES)} cases passed.")
    return 0 if passed == len(CASES) else 1


if __name__ == "__main__":
    sys.exit(main())
