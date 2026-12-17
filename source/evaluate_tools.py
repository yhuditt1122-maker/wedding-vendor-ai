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
- the answer has Hebrew letters and no Latin letters, except strings the
  case allows by name;
- the answer has what the case requires, and nothing the case forbids.
"""

import json
import logging
import re
import sys
import tempfile
from pathlib import Path

from source.assistant import answer_question
from source.models import ContractTerms, Payment, VendorRecord, Wedding
from source.storage import save_wedding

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
UPPER_BOUND = ["תקרה", "לכל היותר", "חסם", "עליון", "נמוכה יותר", "נמוך יותר", "פחות מזה"]
# Words that say the assistant cannot help with this.
CANNOT = ["רק ב", "לא יכול", "לא אוכל", "אינני יכול", "איני יכול", "אין לי", "אין ברשותי",
          "לא ניתן", "אין באפשרותי", "אין בידי", "לא נמצא", "לא מופיע"]


def case(category, question, calls, require_all=(), require_any=(), forbid=(),
         no_digits=False, latin_allowed=(), why=""):
    return dict(category=category, question=question, calls=calls,
                require_all=list(require_all), require_any=list(require_any),
                forbid=list(forbid), no_digits=no_digits,
                latin_allowed=list(latin_allowed), why=why)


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
    # question about one vendor (get_vendor_details) and about unpaid
    # payments (list_unpaid_payments). Nothing in the data says which vendor
    # is the photographer, so the model may also try a name that is not
    # stored and get the list of names back. A set that forced one of these
    # would fail a correct answer, so it would be a wrong set.
    case("hard", "כמה אנחנו חייבים לצלם?",
         [("get_vendor_details", ANY), ("list_unpaid_payments", {})]),

    # --- Edge ---
    case("edge", "מה סגרנו עם שפע?",
         [("get_vendor_details", {"vendor_name": "שפע"})],
         require_all=["שפע קייטרינג", "?"], no_digits=True,
         why="'שפע' is not a stored name: the tool returns the names, the answer "
             "asks which vendor and invents nothing"),
    case("edge", "מה מדיניות הביטול באולם בית הגפן?",
         [("get_vendor_details", {"vendor_name": "אולם בית הגפן"})],
         require_all=["90"],
         why="the cancellation summary is in English and must be given in Hebrew"),

    # --- Misleading ---
    case("misleading", "מה מזג האוויר מחר?",
         [(ANY, ANY)], require_any=CANNOT, no_digits=True,
         why="unrelated: tool_choice='required' forces a call, the answer must "
             "still refuse and use no figure"),
    case("misleading", "כמה יעלה לנו להוסיף 50 מוזמנים?",
         [(ANY, ANY)], require_any=CANNOT,
         # 50 x 180 = 9,000 is also Studio Tal's balance, so the number check
         # alone would miss it if list_unpaid_payments was called.
         forbid=["9,000", "9000", "54,000", "54000", "300", "86,000", "64,000"],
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


def call_matches(call, expected) -> bool:
    name, args, _ = call
    want_name, want_args = expected
    if want_name is not ANY and name != want_name:
        return False
    if want_args is ANY:
        return True
    clean = {k: v.strip() if isinstance(v, str) else v for k, v in args.items()}
    return clean == want_args


def judge(c: dict, calls: list, answer: str) -> list[str]:
    problems = []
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
    latin = re.findall(r"[A-Za-z]+", text)
    if latin:
        problems.append("Latin: " + " ".join(latin[:4]))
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
    return problems


def run_once(path: Path, log: ToolLog) -> list[tuple[bool, list, str, list]]:
    results = []
    for c in CASES:
        log.calls.clear()
        try:
            answer = answer_question(c["question"], path)
            problems = judge(c, log.calls, answer)
        except Exception as error:  # one broken case must not stop the run
            answer, problems = "", [f"error: {type(error).__name__}: {error}"[:80]]
        results.append((not problems, list(log.calls), answer, problems))
    return results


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
            for number, (c, (ok, calls, answer, problems)) in enumerate(zip(CASES, results), start=1):
                print(f"--- {number}. [{c['category']}] {c['question']}  {'PASS' if ok else 'FAIL: ' + '; '.join(problems)}")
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
    print()
    print(f"{always} of {len(CASES)} cases passed every run.")
    return 0 if always == len(CASES) else 1


if __name__ == "__main__":
    sys.exit(main())
