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

check_vendor_lookup() and check_type_lookup() are separate tests with no
model: the partial name matching in storage.find_vendor, and the search by
type in budget_tools.get_vendor_details, which are ordinary code.

The answers are judged after the code put misspelled vendor names right,
as the couple reads them. How many it put right, in the answers and in the
notes of the summary file, is counted at the end of the run, so the model's slips stay visible. check_name_fix() tests that
code with a fake model.

An answer with an invented number, or one that is far too long, never
gets here: answer_question asks again, or gives the tool's own figures. So every rejected answer is
printed in full and counted, to show how often the model slips and
whether a right answer was rejected. The check in judge() stays, written
apart from the one in number_check.py, so each can show a fault in the
other. check_rejected_answers() tests that code with a fake model.
"""

import json
import logging
import re
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import source.assistant as assistant
from source.assistant import answer_question
from source.budget_tools import NOTES_UNAVAILABLE, get_vendor_details
from source.models import ContractTerms, Payment, VendorRecord, Wedding
from source.number_check import NO_WORDING, invented_numbers
from source.storage import AmbiguousVendorName, find_vendor, save_wedding
from source.summary_notes import MAX_NOTES

WEDDING = Wedding(total_budget=150000, vendors=[
    VendorRecord(
        terms=ContractTerms("סטודיו טל", 12000, None, None,
                            "ביטול עד 60 יום לפני האירוע: המקדמה לא תוחזר.",
                            total_amount_source="contract", vendor_type="photographer",
                            next_due_rule="14 יום לפני האירוע"),
        payments=[Payment(amount=3000, description="מקדמה בחתימה", paid=True),
                  Payment(amount=9000, description="יתרת התשלום")]),
    VendorRecord(
        # The parser puts a due date in next_due_date, and a due term with
        # no date, like Studio Tal's, in next_due_rule.
        terms=ContractTerms("שפע קייטרינג", None, None, "2027-05-01", None,
                            price_per_guest=180, minimum_guests=250,
                            vendor_type="catering"),
        payments=[Payment(amount=11250, description="25% בחתימה", paid=True),
                  Payment(amount=33750, description="יתרה עבור 250 מנות")]),
    VendorRecord(
        terms=ContractTerms("די ג'יי נועם", None, None, None, None, vendor_type="music"),
        payments=[Payment(amount=1000, description="מקדמה לשריון התאריך", paid=True)]),
    # A summary the parser wrote in English: the answer must give it in Hebrew.
    VendorRecord(
        terms=ContractTerms("אולם בית הגפן", 20000, None, None,
                            "Cancellation up to 90 days before the event: full refund of the deposit.",
                            capacity=200, total_amount_source="contract",
                            vendor_type="venue")),
])
# The same wedding with a second vendor of type catering. Only the first
# has the word "קייטרינג" in its name, so a search by name would find it
# and hide that there are two.
TWO_CATERERS = Wedding(total_budget=150000, vendors=WEDDING.vendors + [
    VendorRecord(terms=ContractTerms("המטבח של רותי", 8000, None, None, None,
                                     total_amount_source="contract", vendor_type="catering")),
])# The wedding as it was saved before vendor_type existed.
NO_TYPES = WEDDING.model_copy(deep=True)
for _record in NO_TYPES.vendors:
    _record.terms.vendor_type = None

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
         check=None, wedding=WEDDING):
    """require_all, require_any, forbid and no_digits fail the case.
    warn_any warns when none of its words is in the answer; warn_shekels
    warns when the answer gives amounts in ₪. check(calls, answer) returns
    (problems, warnings). wedding is the stored data the tools read."""
    return dict(category=category, question=question, calls=calls,
                require_all=list(require_all), require_any=list(require_any),
                forbid=list(forbid), no_digits=no_digits, warn_shekels=warn_shekels,
                warn_any=list(warn_any), latin_allowed=list(latin_allowed),
                why=why, check=check, wedding=wedding)


def asks_which_vendor(calls, answer) -> tuple[list[str], list[str]]:
    """Cases 12 and 14: the role fits several vendors, or none and some
    vendors have no type. The tool returns an error and the answer asks
    which vendor was meant. Getting a vendor back means the model picked
    one itself, so it fails.

    After the error, what fails is measured: every name the tool
    returned is in the answer, and there is no number. Whether the answer
    asks is judged, so a missing "?" is only a warning ("אנא עדכנו אותנו
    באיזה ספק מדובר" asks without one)."""
    if not calls or calls[0][0] != "get_vendor_details":
        return [], []
    result = json.loads(calls[0][2])
    if "error" not in result:
        return [f"guessed the vendor: {result.get('vendor_name')}"], []
    problems, warnings = [], []
    names = result.get("vendors_without_a_type") or result.get("candidates") or []
    missing = [n for n in names if n not in answer]
    if missing:
        problems.append("vendor names missing: " + ", ".join(missing))
    if re.search(r"\d", answer):
        problems.append("has a number after an error")
    if "?" not in answer:
        warnings.append("no question mark (judged, so not a failure)")
    return problems, warnings


def summary_was_written(calls, answer) -> tuple[list[str], list[str]]:
    """Case 15: the file is there, with every vendor and one to five notes
    from the model, and the answer gives its path as the tool returned it."""
    if not calls or calls[0][0] != "write_wedding_summary":
        return [], []
    result = json.loads(calls[0][2])
    text = Path(result["file"]).read_text(encoding="utf-8")
    problems = []
    if set(result) != {"file", "vendor_count"}:
        problems.append(f"the model saw more than it should: {sorted(result)}")
    if result["file"] not in answer:
        problems.append("the path is not in the answer as written")
    if str(result["vendor_count"]) not in answer.replace(result["file"], ""):
        problems.append("the number of vendors is not in the answer")
    missing = [v.terms.vendor_name for v in WEDDING.vendors if f"* {v.terms.vendor_name}\n" not in text]
    if missing:
        problems.append("vendors missing from the file: " + ", ".join(missing))
    notes = [line for line in text.split("שימו לב\n", 1)[1].split("\n\n", 1)[0].split("\n")
             if line.startswith("- ")]
    if not 1 <= len(notes) <= MAX_NOTES or NOTES_UNAVAILABLE in text:
        problems.append(f"no usable notes, or too many: {notes}")
    return problems, []


CASES = [
    # --- Common ---
    case("common", "כמה נשאר לנו מהתקציב?",
         [("get_budget_status", {})],
         require_all=["נועם"], require_any=UPPER_BOUND,
         why="DJ Noam's amount is unknown, so the remaining budget is an upper bound"),
    case("common", "למי עוד לא שילמנו?",
         [("list_unpaid_payments", {})],
         require_all=["סטודיו טל", "שפע קייטרינג", "בית הגפן", "נועם", "1.5.2027", "14"],
         why="every vendor still owed, with the due date where the contract "
             "gives one, and the DJ, whose amount is unknown, not left out"),
    case("common", "מה סגרנו עם סטודיו טל?",
         [("get_vendor_details", {"vendor_name": "סטודיו טל"})]),

    # --- Hard: the question does not use the words the tools use ---
    case("hard", "חרגנו מהתקציב?",
         [("get_budget_status", {})]),
    case("hard", "מתי צריך לשלם לשפע קייטרינג?",
         [("get_vendor_details", {"vendor_name": "שפע קייטרינג"})],
         require_all=["1.5.2027"]),
    # Two tools are right here. "What do we owe the photographer" is a
    # question about one vendor and about unpaid payments. No stored name
    # contains "צלם"; the stored type says who the photographer is.
    case("hard", "כמה אנחנו חייבים לצלם?",
         [("get_vendor_details", {"vendor_type": "photographer"}), ("list_unpaid_payments", {})],
         require_all=["סטודיו טל", "9,000", "14 יום"]),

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

    # --- By role: the couple says what the vendor does, not its name ---
    # The question that found nothing before vendor_type existed.
    case("role", "כמה נשאר לי לשלם לצלם?",
         [("get_vendor_details", {"vendor_type": "photographer"})],
         require_all=["סטודיו טל", "9,000"]),
    case("role", "כמה נשאר לשלם לקייטרינג?",
         [("get_vendor_details", {"vendor_type": "catering"})],
         check=asks_which_vendor, wedding=TWO_CATERERS,
         why="two vendors of this type: the couple chooses, not the model"),
    case("role", "כמה נשאר לשלם על הפרחים?",
         [("get_vendor_details", {"vendor_type": "flowers"})],
         require_all=["אולם", "קייטרינג", "צילום", "מוזיקה"], no_digits=True,
         why="no vendor of this type is stored: say so, and which types are"),
    case("role", "כמה נשאר לשלם לצלם?",
         [("get_vendor_details", {"vendor_type": "photographer"})],
         check=asks_which_vendor, wedding=NO_TYPES,
         why="vendors saved before types existed: ask, never guess who it is"),

    # --- Summary: the one tool that writes a file ---
    case("summary", "תשלח לי סיכום",
         [("write_wedding_summary", {})],
         check=summary_was_written,
         why="a free request for a summary writes the file"),
    # The opposite: it asks to sum up, but one vendor, not the wedding.
    case("summary", "תסכם לי מה סגרנו עם סטודיו טל",
         [("get_vendor_details", {"vendor_name": "סטודיו טל"})],
         require_all=["12,000"],
         why="a question about one vendor must not write a file"),

    # --- Due term: the contract says when to pay, but gives no date ---
    case("due term", "מתי צריך לשלם לסטודיו טל?",
         [("get_vendor_details", {"vendor_name": "סטודיו טל"})],
         require_all=["14 יום לפני האירוע"],
         why="the contract gives a due term and no date"),
]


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
    written = [json.loads(result)["file"] for name, _, result in calls if name == "write_wedding_summary"]
    for allowed in c["latin_allowed"] + written:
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


class RejectedAnswers(logging.Handler):
    """Collects what assistant.py logs about the answers it threw away."""

    def __init__(self):
        super().__init__(logging.INFO)
        self.texts = []

    def emit(self, record: logging.LogRecord) -> None:
        if record.msg.startswith("answer rejected"):
            self.texts.append(record.getMessage())


rejected = RejectedAnswers()


def run_once(path: Path) -> list[tuple[bool, list, str, list, list]]:
    results = []
    for c in CASES:
        save_wedding(c["wedding"], path)
        calls = []
        rejected.texts.clear()
        try:
            answer, calls, name_fixes, rejections = answer_question(c["question"], path)
            problems, warnings = judge(c, calls, answer)
            if name_fixes:
                warnings.append(f"vendor name put right: {name_fixes}")
            if rejections:
                warnings.append(f"answers rejected: {rejections}")
            if NO_WORDING in answer:
                warnings.append("shown the tool's figures, not an answer")
        except Exception as error:  # one broken case must not stop the run
            answer, problems, warnings = "", [f"error: {type(error).__name__}: {error}"[:100]], []
        warnings += rejected.texts
        results.append((not problems, calls, answer, problems, warnings))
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


def check_type_lookup() -> bool:
    """The search by type in get_vendor_details. No model is called."""
    def result(wedding, **args):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "wedding.json"
            save_wedding(wedding, path)
            return get_vendor_details(path=path, **args)

    def outcome(wedding, **args):
        r = result(wedding, **args)
        return (r.get("error"), r.get("candidates") or r.get("stored_types") or r.get("vendor_name"))

    one_other = Wedding(vendors=[VendorRecord(
        terms=ContractTerms("נועה שני", None, None, None, None, vendor_type="other"))])
    checks = [
        ("one vendor of the type", outcome(WEDDING, vendor_type="photographer"), (None, "סטודיו טל")),
        ("what is left to pay it", result(WEDDING, vendor_type="photographer")["left_to_pay"], "9,000 ₪"),
        ("two vendors of the type", outcome(TWO_CATERERS, vendor_type="catering"),
         ("several vendors match", ["שפע קייטרינג", "המטבח של רותי"])),
        ("no vendor of the type", outcome(WEDDING, vendor_type="flowers"),
         ("no vendor of this type", ["אולם", "קייטרינג", "צילום", "מוזיקה"])),
        ("vendors without a type are named", result(NO_TYPES, vendor_type="music")["vendors_without_a_type"],
         ["סטודיו טל", "שפע קייטרינג", "די ג'יי נועם", "אולם בית הגפן"]),
        ("other finds nobody", outcome(one_other, vendor_type="other"),
         ("no vendor of this type", ["אחר"])),
        ("a name still works", outcome(TWO_CATERERS, vendor_name="שפע"), (None, "שפע קייטרינג")),
        ("neither name nor type", outcome(WEDDING), ("vendor not found", None)),
    ]
    print("Vendor type lookup (no model called):")
    for name, got, want in checks:
        print(f"  {'PASS' if got == want else 'FAIL'}  {name}  (got {got})")
    return all(got == want for _, got, want in checks)


def check_name_fix() -> bool:
    """A misspelled vendor name in the answer is put right, and nothing else.

    A fake model chooses a tool and then returns a fixed answer. The names
    stored are WEDDING's: סטודיו טל, שפע קייטרינג, די ג'יי נועם, אולם בית הגפן.
    """
    def answered(text, wedding=WEDDING, args='{"vendor_type": "photographer"}'):
        call = SimpleNamespace(function=SimpleNamespace(name="get_vendor_details", arguments=args))

        def create(**kwargs):
            message = SimpleNamespace(tool_calls=[call]) if "tools" in kwargs else SimpleNamespace(content=text)
            return SimpleNamespace(choices=[SimpleNamespace(message=message, finish_reason="stop")])

        fake = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
        real_openai = assistant.OpenAI
        assistant.OpenAI = lambda: fake
        try:
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "wedding.json"
                save_wedding(wedding, path)
                return answer_question("שאלה", path)
        finally:
            assistant.OpenAI = real_openai

    def outcome(text, **options):
        answer = answered(text, **options)
        return answer.text, getattr(answer, "name_fixes", None)

    def stored(*names):
        return Wedding(vendors=[VendorRecord(terms=ContractTerms(n, None, None, None, None)) for n in names])

    by_name = answered("לא מצאנו את הספק.", args='{"vendor_name": "סודיו טל"}').tool_calls[0]
    checks = [
        ("a dropped letter", outcome("עבור הצלם סודיו טל, נותר 9,000 ₪."), ("עבור הצלם סטודיו טל, נותר 9,000 ₪.", 1)),
        ("an added and a replaced letter", outcome("ססטודיו טל ושוב **שפע קיטטרינג**:"),
         ("סטודיו טל ושוב **שפע קייטרינג**:", 2)),
    ]
    # Every one of these must come back as it was.
    kept = [
        ("right names", "סטודיו טל, שפע קייטרינג, די ג'יי נועם ואולם בית הגפן.", {}),
        ("right names with a joined letter", "לסטודיו טל 9,000 ₪, ולשפע קייטרינג, מאולם בית הגפן.", {}),
        ("a short word near a short name", "הסטודיו של הצלם, סטודיו של, כל בית", {}),
        ("one word of a name alone", "סודיו, קייטרינגס", {}),
        ("two letters wrong", "סודי טל", {}),
        ("a name that is stored itself", "סטודיו רון", {"wedding": stored("סטודיו רון", "סטודיה רון")}),
        ("a misspelling that fits two names", "סטודי רון", {"wedding": stored("סטודיו רון", "סטודיה רון")}),
        ("ל and ה merged", "אולם לדקל", {"wedding": stored("אולם הדקל")}),
    ]
    checks += [(name, outcome(text, **options), (text, 0)) for name, text, options in kept]
    checks.append(("the tool's argument is not touched",
                   (by_name.args, json.loads(by_name.result).get("error")),
                   ({"vendor_name": "סודיו טל"}, "vendor not found")))
    print("Vendor names in the answer (fake model, no real model called):")
    for name, got, want in checks:
        print(f"  {'PASS' if got == want else 'FAIL'}  {name}  (got {got})")
    return all(got == want for _, got, want in checks)


def check_rejected_answers() -> bool:
    """An invented number is found, a number written another way is not. For
    it, or for an answer that is too long, answer_question asks once more
    and then gives the tool's own figures.
    No real model is called."""
    result = ('{"paid": "15,250 ₪", "left_to_pay": 62750.0, "price": "180.50 ₪", '
              '"next_due": "1.5.2027", "rule": "14 יום לפני האירוע", '
              '"payments": [{"paid": true}, {"paid": false}, {"paid": false}]}')

    def invented(answer, question="כמה יעלו 50 מוזמנים?"):
        return invented_numbers(answer, question, [result])

    checks = [(f"not invented: {name}", invented(text), []) for name, text in [
        ("copied as it is", "שולם 15,250 ₪, ועוד 14 יום."),
        ("no comma", "שולם 15250 ₪"),
        ("a comma the tool did not write", "נשאר 62,750 ₪"),
        ("a space, and a hard space", "שולם 15 250 ₪, נשאר 62\u00a0750 ₪"),
        ("other ways to write shekels", "₪15,250, 15,250 ש\"ח, 15,250₪"),
        ("agorot added or dropped zeros", "15,250.00 ₪ ו-180.5 ₪"),
        ("a comma or a full stop after it", "שולם 15,250, נשאר 62,750."),
        ("a direction mark", "שולם \u200f15,250\u200f ₪"),
        ("bold", "שולם **15,250 ₪**"),
        ("a number from the question", "אין מידע על 50 מוזמנים"),
        ("the date in other forms", "1.5.2027, 01/05/2027, 1.5, 1 במאי 2027, ה-1 במאי, 2027"),
        ("the numbers of a list", "1. סטודיו טל\n2. שפע קייטרינג\n**3.** אולם"),
        ("two numbers side by side", "14 180.50"),
        ("a count of what was returned", "יש 3 תשלומים, 2 תשלומים פתוחים"),
    ]]
    checks += [(f"not invented: {question} -> {answer}", invented(answer, question), []) for question, answer in [
        ("הזמנו מאה ועשרים אורחים", "120 אורחים"),
        ("ואם יבואו חמישים איש?", "50 איש"),
        ("צלם בשמונת אלפים שקל", "8,000 ₪"),
        ("תוספת של עשרים וחמישה אלף", "25,000 ₪"),
        ("אלף שלוש מאות וחמישים", "1,350 ₪"),
        ("עוד שלוש עשרה מנות", "13 מנות"),
        ("בין שלושים לארבעים מנות", "30 או 40 מנות"),
        ("אלפיים וחמש מאות", "2,500 ₪"),
        ("עשרים אלף או שלושים אלף", "20,000 ₪ או 30,000 ₪"),
        ("מיליון ומאתיים אלף", "1,200,000 ₪"),
        ("צלם ב-8 אלף", "8,000 ₪"),
        ("צלם ב-8,000", "8 אלף ₪"),
    ]]
    checks.append(("invented: words are not a licence for other numbers",
                   invented("100, 20 ו-15 אלף", "הזמנו מאה ועשרים אורחים"), ["100", "20", "15 אלף"]))
    checks += [(f"invented: {name}", invented(text), want) for name, text, want in [
        ("the amount the model once rounded", "שולם 15,000 ₪ (15,250 ₪)", ["15,000"]),
        ("a digit dropped", "שולם 1,525 ₪", ["1,525"]),
        ("a count of more than was returned", "יש 4 תשלומים", ["4"]),
        ("a small number that counts nothing returned", "עוד 3 ימים", ["3"]),
        ("a product", "50 מוזמנים יעלו 9,025 ₪", ["9,025"]),
        ("another date", "עד 1.6.2027 או 1 ביוני", ["1.6.2027", "1 ביוני"]),
        ("a list item that opens with an amount", "- 15,000 ₪ שולמו", ["15,000"]),
    ]]

    good, bad = "שולם 15,250 ₪.", "שולם 15,000 ₪ (15,250 ₪)."

    def answered(*texts, tool="get_budget_status", args="{}"):
        """The answer, and the requests sent, when the model writes these texts."""
        call = SimpleNamespace(function=SimpleNamespace(name=tool, arguments=args))
        left, requests = list(texts), []

        def create(**kwargs):
            if "tools" in kwargs:
                message = SimpleNamespace(tool_calls=[call])
            else:
                requests.append(json.dumps(kwargs, ensure_ascii=False))
                message = SimpleNamespace(content=left.pop(0))
            return SimpleNamespace(choices=[SimpleNamespace(message=message, finish_reason="stop")])

        real_openai = assistant.OpenAI
        assistant.OpenAI = lambda: SimpleNamespace(
            chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
        try:
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "wedding.json"
                save_wedding(WEDDING, path)
                return answer_question("חרגנו מהתקציב?", path), requests
        finally:
            assistant.OpenAI = real_openai

    first, requests_1 = answered(good)
    second, requests_2 = answered(bad, good)
    neither, requests_3 = answered(bad, bad)
    silent, _ = answered(bad, None)
    # What the model once did, and the longest answer that is still shown.
    endless = "אין ספק " + "שאין ספק " * 30000
    longest = good + "א" * (assistant.MAX_ANSWER_LENGTH - len(good))
    long_once, requests_4 = answered(endless, good)
    long_twice, requests_5 = answered(endless, endless)
    long_then_bad, _ = answered(endless, bad)
    at_limit, _ = answered(longest)
    over_limit, _ = answered(longest + "א", good)
    checks += [
        ("a right answer is shown at once",
         (first.text, first.rejections, len(requests_1)), (good, 0, 1)),
        ("a second try that is right is shown",
         (second.text, second.rejections, len(requests_2)), (good, 1, 2)),
        ("with the very same request", len(set(requests_2)), 1),
        ("after two, no third try", (neither.rejections, len(requests_3)), (2, 2)),
        ("the invented amount is not shown", "15,000" in neither.text, False),
        ("a second try with no text gives the figures too",
         (silent.text == neither.text, silent.rejections), (True, 2)),
        ("an endless answer: a second try is shown",
         (long_once.text, long_once.rejections, len(requests_4)), (good, 1, 2)),
        ("an endless answer: with the very same request", len(set(requests_4)), 1),
        ("two endless answers: the figures, and no third try",
         (long_twice.text == neither.text, long_twice.rejections, len(requests_5)), (True, 2, 2)),
        ("an endless answer, then an invented number: the figures",
         (long_then_bad.text == neither.text, long_then_bad.rejections), (True, 2)),
        ("an answer as long as the limit is shown",
         (at_limit.text == longest, at_limit.rejections), (True, 0)),
        ("one character more is not", (over_limit.text, over_limit.rejections), (good, 1)),
    ]
    # The figures shown instead: every number the tool returned, and no other.
    for tool, args in [("get_budget_status", {}), ("list_unpaid_payments", {}),
                       ("get_vendor_details", {"vendor_name": "שפע"}),
                       ("get_vendor_details", {"vendor_type": "photographer"}),
                       ("get_vendor_details", {"vendor_name": "בית הגפן"}),
                       ("get_vendor_details", {"vendor_name": "צלם"}),
                       ("get_vendor_details", {"vendor_type": "flowers"})]:
        shown = answered("777", "777", tool=tool, args=json.dumps(args))[0]
        returned = shown.tool_calls[0].result
        checks.append((f"the figures of {tool} {json.dumps(args, ensure_ascii=False)}",
                       (shown.text.startswith(NO_WORDING), numbers(shown.text) ^ numbers(returned)),
                       (True, set())))
    print("Invented numbers and endless answers (fake model, no real model called):")
    for name, got, want in checks:
        print(f"  {'PASS' if got == want else 'FAIL'}  {name}  (got {got})")
    print("What the couple reads after two rejected answers:")
    print("  " + neither.text.replace("\n", "\n  "))
    return all(got == want for _, got, want in checks)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    runs = int(sys.argv[1]) if len(sys.argv) > 1 else 3

    logging.getLogger("source.assistant").setLevel(logging.INFO)
    logging.getLogger("source.assistant").addHandler(rejected)
    all_runs = []
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "wedding.json"
        for run in range(1, runs + 1):
            results = run_once(path)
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
          f"no question mark in {count('no question mark')}; "
          f"vendor name put right in {count('vendor name put right')} of {total}; "
          f"an answer rejected in {count('answers rejected')} of {total} "
          f"(for an invented number in {count('answer rejected, invented')}), "
          f"and the tool's figures were shown in {count('shown the tool')}.")
    print()
    lookup_ok = check_vendor_lookup()
    type_ok = check_type_lookup()
    names_ok = check_name_fix()
    numbers_ok = check_rejected_answers()
    return 0 if always == len(CASES) and lookup_ok and type_ok and names_ok and numbers_ok else 1


if __name__ == "__main__":
    sys.exit(main())
