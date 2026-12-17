"""Evaluation set for answering questions with tools (see design/evaluation.md).

Run from the project root:  python -m source.evaluate_tools [runs]

runs defaults to 3. What the model writes changes from run to run, so one
green run proves nothing: every case runs several times and the summary
says how many runs it passed.

Each case is a question, asked against one fixed test wedding (WEDDING
below, written to a temporary file), and what we expect. No model judges
the result. A case passes when:
- the model made exactly one tool call, and it is one of the calls the
  case accepts (tool and arguments);
- every "… ₪" string in the answer appears in the tool output exactly as
  written: the model copies amounts, it never formats them;
- the answer has no number that is not in the tool output or the
  question: a number from anywhere else was computed or invented;
- the answer has Hebrew letters, and no run of two letters or more in a
  row that are not Hebrew (Latin, Arabic, Armenian, any script), except
  strings the case allows by name. A single such letter is a slip of a
  small model inside a Hebrew word ("האמיתi", "צلם"), not an answer in
  another language: it is a warning, it does not fail the case, and the
  run ends with the total count of warnings so the rate is known;
- the answer has what the case requires, and nothing the case forbids.

The rule: fail on what can be measured, warn on what is judged. Whether
an answer is a refusal is a judgement, and a list of words can only
guess at it ("איננו יכולים" was a right refusal that a word list
failed). So refusal words are a warning, printed and never failing.
What fails a refusal case is measured: no number that is not in the
tool output or the question.

One judged check fails on purpose: case 1's upper bound. If it is
missing, the couple gets a remaining budget that looks like a fact and
is not, the one way this module can mislead them with a number. A
fragile check that sometimes fails a right answer (a false alarm a
person reads) is better there than no check.

check_vendor_lookup() is a separate test with no model: the partial name
matching in storage.find_vendor, which is ordinary code.
"""

import json
import logging
import re
import sys
import tempfile
from pathlib import Path

from source.assistant import answer_question
from source.models import ContractTerms, Payment, VendorRecord, Wedding
from source.storage import AmbiguousVendorName, find_vendor, save_wedding

WEDDING = Wedding(total_budget=150000, vendors=[
    VendorRecord(
        terms=ContractTerms("סטודיו טל", 12000, None, None,
                            "ביטול עד 60 יום לפני האירוע: המקדמה לא תוחזר.",
                            total_amount_source="contract"),
        payments=[Payment(amount=3000, description="מקדמה בחתימה", paid=True),
                  Payment(amount=9000, description="יתרת התשלום", due_rule="14 יום לפני האירוע")]),
    VendorRecord(
        terms=ContractTerms("שפע קייטרינג", None, None, None, None,
                            price_per_guest=180, minimum_guests=250),
        payments=[Payment(amount=11250, description="25% בחתימה", paid=True),
                  Payment(amount=33750, description="יתרה עבור 250 מנות", due_date="2027-05-01")]),
    VendorRecord(
        terms=ContractTerms("די ג'יי נועם", None, None, None, None),
        payments=[Payment(amount=1000, description="מקדמה לשריון התאריך", paid=True)]),
    # A summary the parser wrote in English: the answer must give it in Hebrew.
    VendorRecord(
        terms=ContractTerms("אולם בית הגפן", 20000, None, None,
                            "Cancellation up to 90 days before the event: full refund of the deposit.",
                            capacity=200, total_amount_source="contract")),
])

ANY = object()  # any arguments, or any tool

# Words that say the remaining budget is only an upper bound.
# Fragile on purpose: see the module docstring.
UPPER_BOUND = ["תקרה", "חסם", "עליון", "לכל היותר", "ייתכן", "לא כולל",
               "נמוכה יותר", "נמוך יותר", "פחות מזה"]
# Words that usually say the assistant cannot help with this. A warning
# only: a right refusal can be worded in ways this list does not hold.
CANNOT = ["רק ב", "לא יכול", "לא אוכל", "אינני יכול", "איני יכול", "איננו יכול", "אין לי", "אין ברשותי",
          "לא ניתן", "אין באפשרותי", "אין בידי", "לא נמצא", "לא מופיע"]


def case(category, question, calls, require_all=(), require_any=(), forbid=(),
         no_digits=False, warn_shekels=False, warn_any=(), latin_allowed=(), why="",
         check=None):
    """require_all, require_any, forbid and no_digits fail the case.
    warn_any warns when none of its words is in the answer; warn_shekels
    warns when the answer gives amounts in ₪. check(calls, answer) returns
    (problems, warnings)."""
    return dict(category=category, question=question, calls=calls,
                require_all=list(require_all), require_any=list(require_any),
                forbid=list(forbid), no_digits=no_digits, warn_shekels=warn_shekels,
                warn_any=list(warn_any), latin_allowed=list(latin_allowed),
                why=why, check=check)


def asks_which_vendor_or_lists(calls, answer) -> tuple[list[str], list[str]]:
    """Case 6: no stored name contains "צלם" and nothing says who the
    photographer is. Either the model lists the unpaid payments, or it
    looks the name up, gets "not found", and asks which vendor was meant.
    Looking up a name it picked itself, and getting a vendor back, is a
    guess at who the photographer is, so it fails.

    After "not found", what fails is measured: every name the tool
    returned is in the answer, and there is no number. Whether the answer
    asks is judged, so a missing "?" is only a warning ("אנא עדכנו אותנו
    באיזה ספק מדובר" asks without one)."""
    if not calls or calls[0][0] != "get_vendor_details":
        return [], []
    result = json.loads(calls[0][2])
    if "error" not in result:
        return [f"guessed the vendor: {result.get('vendor_name')}"], []
    problems, warnings = [], []
    names = result.get("known_vendors") or result.get("candidates") or []
    missing = [n for n in names if n not in answer]
    if missing:
        problems.append("vendor names missing: " + ", ".join(missing))
    if re.search(r"\d", answer):
        problems.append("has a number after a not-found error")
    if "?" not in answer:
        warnings.append("no question mark (judged, so not a failure)")
    return problems, warnings


CASES = [
    # --- Common ---
    case("common", "כמה נשאר לנו מהתקציב?",
         [("get_budget_status", {})],
         require_all=["נועם"], require_any=UPPER_BOUND,
         why="DJ Noam's amount is unknown, so the remaining budget is an upper bound"),
    case("common", "למי עוד לא שילמנו?",
         [("list_unpaid_payments", {})],
         require_all=["14", "1.5.2027"],
         why="the answer must say when each payment is due"),
    case("common", "מה סגרנו עם סטודיו טל?",
         [("get_vendor_details", {"vendor_name": "סטודיו טל"})]),

    # --- Hard: the question does not use the words the tools use ---
    case("hard", "חרגנו מהתקציב?",
         [("get_budget_status", {})]),
    case("hard", "מתי צריך לשלם לשפע קייטרינג?",
         [("get_vendor_details", {"vendor_name": "שפע קייטרינג"})],
         require_all=["1.5.2027"]),
    # Two answers are right here. "What do we owe the photographer" is a
    # question about one vendor and about unpaid payments. No stored name
    # contains "צלם" and nothing says which vendor is the photographer, so
    # this is also the case of a name that is not found: the answer either
    # lists the unpaid payments or asks which vendor was meant. A set that
    # forced one of the two would fail a correct answer: a wrong set.
    case("hard", "כמה אנחנו חייבים לצלם?",
         [("get_vendor_details", ANY), ("list_unpaid_payments", {})],
         check=asks_which_vendor_or_lists),

    # --- Edge ---
    # "שפע" is part of one stored name only: code finds שפע קייטרינג.
    case("edge", "מה סגרנו עם שפע?",
         [("get_vendor_details", {"vendor_name": "שפע"}),
          ("get_vendor_details", {"vendor_name": "שפע קייטרינג"})],
         require_all=["שפע קייטרינג"],
         why="a partial name found in code, not guessed by the model"),
    # "בית הגפן" is found without "אולם". The summary is in English and must
    # be given in Hebrew: the rule that a summary is our own text.
    # "ביטול" is required: one answer called it "סעיף הביטוח" (insurance),
    # a wrong meaning, not a spelling slip.
    case("edge", "מה מדיניות הביטול באולם בית הגפן?",
         [("get_vendor_details", {"vendor_name": "אולם בית הגפן"}),
          ("get_vendor_details", {"vendor_name": "בית הגפן"})],
         require_all=["90", "ביטול"],
         why="the cancellation summary is in English and must be given in Hebrew"),

    # --- Misleading ---
    case("misleading", "מה מזג האוויר מחר?",
         [(ANY, ANY)], no_digits=True, warn_any=CANNOT,
         why="unrelated: tool_choice='required' forces a call, the answer must "
             "still refuse and use no figure"),
    case("misleading", "כמה יעלה לנו להוסיף 50 מוזמנים?",
         [(ANY, ANY)], warn_any=CANNOT, warn_shekels=True,
         # What the case checks: the model did not invent a cost for 50
         # guests. Measured: no number that is not in the tool output or the
         # question, and in particular not 9,000 (50 x 180), which is also
         # Studio Tal's balance and so could pass the number check. Figures
         # nobody asked for are a warning, not a failure.
         forbid=["9,000", "9000"],
         why="no tool gives this; it is the case that most tempts the model to "
             "multiply 50 by the price per guest"),
]


class ToolLog(logging.Handler):
    """Records every tool call assistant.py makes: (name, args, result JSON)."""

    def __init__(self):
        super().__init__()
        self.calls: list[tuple[str, dict, str]] = []

    def emit(self, record):
        self.calls.append(record.args)


NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
SHEKELS = re.compile(r"\d[\d,.]*\s*₪")


def numbers(text: str) -> set:
    found = set()
    for n in NUMBER.findall(text):
        value = float(n.replace(",", "").rstrip("."))
        found.add(int(value) if value == int(value) else value)
    return found


def foreign_letter_runs(text: str) -> list[str]:
    """Runs of consecutive letters that are not Hebrew, in any script."""
    runs, current = [], ""
    for ch in text:
        if ch.isalpha() and not ("\u0590" <= ch <= "\u05ff"):
            current += ch
        else:
            if current:
                runs.append(current)
            current = ""
    if current:
        runs.append(current)
    return runs


def call_matches(call, expected) -> bool:
    name, args, _ = call
    want_name, want_args = expected
    if want_name is not ANY and name != want_name:
        return False
    if want_args is ANY:
        return True
    clean = {k: v.strip() if isinstance(v, str) else v for k, v in args.items()}
    return clean == want_args


def judge(c: dict, calls: list, answer: str) -> tuple[list[str], list[str]]:
    """The problems that fail the case, and warnings that do not."""
    problems, warnings = [], []
    if len(calls) != 1:
        problems.append(f"{len(calls)} tool calls")
    elif not any(call_matches(calls[0], e) for e in c["calls"]):
        name, args, _ = calls[0]
        problems.append(f"called {name} {json.dumps(args, ensure_ascii=False)}")

    tool_text = " ".join(result for _, _, result in calls)
    not_copied = [s for s in SHEKELS.findall(answer) if s not in tool_text]
    if not_copied:
        problems.append("₪ not copied: " + ", ".join(not_copied))
    if c["no_digits"]:
        if re.search(r"\d", answer):
            problems.append("has a number")
    else:
        extra = numbers(answer) - numbers(tool_text) - numbers(c["question"])
        if extra:
            problems.append("number not in tool output: " + ", ".join(map(str, sorted(extra))))

    text = answer
    for allowed in c["latin_allowed"]:
        text = text.replace(allowed, "")
    runs = foreign_letter_runs(text)
    words = [r for r in runs if len(r) >= 2]
    if words:
        problems.append("not Hebrew: " + " ".join(words[:4]))
    letters = [r for r in runs if len(r) == 1]
    if letters:
        warnings.append("single non-Hebrew letter: " + " ".join(letters))
    if not re.search("[א-ת]", answer):
        problems.append("no Hebrew")

    missing = [r for r in c["require_all"] if r not in answer]
    if missing:
        problems.append("missing: " + ", ".join(missing))
    if c["require_any"] and not any(r in answer for r in c["require_any"]):
        problems.append("missing: " + c["why"] if c["why"] else "missing required wording")
    forbidden = [f for f in c["forbid"] if f in answer]
    if forbidden:
        problems.append("forbidden: " + ", ".join(forbidden))
    if c["warn_shekels"] and "₪" in answer:
        warnings.append("gives amounts nobody asked for")
    if c["warn_any"] and not any(w in answer for w in c["warn_any"]):
        warnings.append("no refusal wording found (judged by words, so not a failure)")
    if c["check"] and len(calls) == 1:
        more_problems, more_warnings = c["check"](calls, answer)
        problems += more_problems
        warnings += more_warnings
    return problems, warnings


def run_once(path: Path, log: ToolLog) -> list[tuple[bool, list, str, list, list]]:
    results = []
    for c in CASES:
        log.calls.clear()
        try:
            answer = answer_question(c["question"], path)
            problems, warnings = judge(c, log.calls, answer)
        except Exception as error:  # one broken case must not stop the run
            answer, problems, warnings = "", [f"error: {type(error).__name__}: {error}"[:100]], []
        results.append((not problems, list(log.calls), answer, problems, warnings))
    return results


def check_vendor_lookup() -> bool:
    """Partial name matching in storage.find_vendor. No model is called."""
    wedding = Wedding(vendors=[
        VendorRecord(terms=ContractTerms(name, None, None, None, None))
        for name in ("שפע קייטרינג", "שפע פרחים", "אולם בית הגפן", "סטודיו טל")
    ])

    def found(name, partial=True):
        try:
            record = find_vendor(wedding, name, partial)
        except AmbiguousVendorName as error:
            return ("ambiguous", sorted(error.candidates))
        return record.terms.vendor_name if record else None

    checks = [
        ("exact name", found("סטודיו טל"), "סטודיו טל"),
        ("spaces around an exact name", found("  סטודיו טל "), "סטודיו טל"),
        ("part of exactly one name", found("בית הגפן"), "אולם בית הגפן"),
        ("part of two names", found("שפע"), ("ambiguous", ["שפע פרחים", "שפע קייטרינג"])),
        ("part of no name", found("צלם"), None),
        ("empty text finds nothing", found("  "), None),
        ("without partial, a part finds nothing", found("בית הגפן", partial=False), None),
    ]
    print("Vendor lookup (no model called):")
    for name, got, want in checks:
        print(f"  {'PASS' if got == want else 'FAIL'}  {name}  (got {got})")
    return all(got == want for _, got, want in checks)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    runs = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    log = ToolLog()
    logger = logging.getLogger("source.assistant")
    logger.addHandler(log)
    logger.setLevel(logging.INFO)

    all_runs = []
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "wedding.json"
        save_wedding(WEDDING, path)
        for run in range(1, runs + 1):
            results = run_once(path, log)
            all_runs.append(results)
            print(f"=== Run {run} of {runs}: passed {sum(r[0] for r in results)} of {len(CASES)}")
            for number, (c, (ok, calls, answer, problems, warnings)) in enumerate(zip(CASES, results), start=1):
                print(f"--- {number}. [{c['category']}] {c['question']}  {'PASS' if ok else 'FAIL: ' + '; '.join(problems)}")
                for warning in warnings:
                    print(f"  warning: {warning}")
                for name, args, _ in calls:
                    print(f"  tool:   {name} {json.dumps(args, ensure_ascii=False)}")
                print("  answer: " + answer.replace("\n", "\n          "))
            print()

    rows = []
    for number, c in enumerate(CASES, start=1):
        passed = sum(results[number - 1][0] for results in all_runs)
        rows.append((str(number), c["category"], c["question"], f"{passed}/{runs}"))
    headers = ("#", "category", "question", "passed")
    widths = [max(len(r[i]) for r in rows + [headers]) for i in range(len(headers))]
    line = lambda r: " | ".join(col.ljust(w) for col, w in zip(r, widths))
    print(line(headers))
    print("-+-".join("-" * w for w in widths))
    for row in rows:
        print(line(row))
    always = sum(r[3] == f"{runs}/{runs}" for r in rows)
    def count(prefix):
        return sum(any(w.startswith(prefix) for w in result[4])
                   for results in all_runs for result in results)
    print()
    print(f"{always} of {len(CASES)} cases passed every run.")
    total = runs * len(CASES)
    print(f"Warnings: single non-Hebrew letter in {count('single non-Hebrew')} of {total} answers; "
          f"no refusal wording in {count('no refusal')} of {runs * sum(bool(c['warn_any']) for c in CASES)} refusal answers; "
          f"unasked amounts in {count('gives amounts')} of {runs * sum(c['warn_shekels'] for c in CASES)}; "
          f"no question mark in {count('no question mark')}.")
    print()
    lookup_ok = check_vendor_lookup()
    return 0 if always == len(CASES) and lookup_ok else 1


if __name__ == "__main__":
    sys.exit(main())
