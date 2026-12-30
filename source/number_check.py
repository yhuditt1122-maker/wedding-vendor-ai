"""Find numbers the model invented in an answer. Ordinary code, no AI.

A number in the answer is invented if it is in neither the tool's result
nor the question. Values are compared, not strings: "15250", "15,250 ₪",
"15 250" and "15,250.00" are one number, and "1.5.2027", "01/05/2027" and
"1 במאי 2027" one date. The couple may write a number in words, "מאה
ועשרים", and the answer give it as 120. The number of an item in a list
is not a figure, and neither is a count of what the tool returned ("4
ספקים"), as long as it returned that many.

A real amount given the wrong meaning passes: this checks where a number
came from, not what the answer says about it (see design/evaluation.md,
"A number the model invented").

plain_result() words a tool's result without the model, for the couple to
read when the model could not do it without inventing a number.
"""

import json
import re
from typing import NamedTuple, Optional

from source.summary import SOURCE_IN_HEBREW

MONTHS = ["ינואר", "פברואר", "מרץ", "אפריל", "מאי", "יוני",
          "יולי", "אוגוסט", "ספטמבר", "אוקטובר", "נובמבר", "דצמבר"]

# Invisible marks that set the direction of text, sometimes put beside a number.
DIRECTION_MARKS = re.compile("[\u200e\u200f\u202a-\u202e\u2066-\u2069]")
# "1. סטודיו טל", "**2)** ...": the place in a list, at the start of a line.
LIST_ITEM = re.compile(r"^[ \t*#>-]*\d{1,2}[.)](?=[\s*])", re.MULTILINE)

ISO_DATE = re.compile(r"(?<!\d)(?P<y>\d{4})-(?P<m>\d{1,2})-(?P<d>\d{1,2})(?!\d)")
SHORT_DATE = re.compile(r"(?<![\d.,/])(?P<d>\d{1,2})(?P<sep>[./])(?P<m>\d{1,2})(?P=sep)(?P<y>\d{4})(?!\d)")
WORD_DATE = re.compile(r"(?<!\d)(?P<d>\d{1,2})\s+ב?(?P<month>" + "|".join(MONTHS) + r")(?:\s+(?P<y>\d{4}))?(?!\d)")

SPACE = "[ \u00a0\u2009\u202f]"
NUMBER = re.compile(rf"(?<![\d,.])\d{{1,3}}(?:{SPACE}\d{{3}})+(?![\d,])(?:\.\d+)?|\d[\d,]*(?:\.\d+)?")
THOUSANDS = re.compile(rf"{SPACE}?(אלף|אלפים|אלפי|מיליון)(?![א-ת])")

# "4 ספקים", "3 התשלומים": a count of things the tool listed.
COUNTED = re.compile(rf"{SPACE}ה?(ספקים|תשלומים|סוגים)(?![א-ת])")

# Numbers in words, in every form Hebrew gives them.
WORDS = {word: value for value, words in {
    1: "אחד אחת", 2: "שני שתי שניים שתיים שנים שתים", 3: "שלוש שלושה שלושת",
    4: "ארבע ארבעה ארבעת", 5: "חמש חמישה חמשת", 6: "שש שישה ששה ששת",
    7: "שבע שבעה שבעת", 8: "שמונה שמונת", 9: "תשע תשעה תשעת", 10: "עשר עשרה עשרת",
    20: "עשרים", 30: "שלושים", 40: "ארבעים", 50: "חמישים", 60: "שישים ששים",
    70: "שבעים", 80: "שמונים", 90: "תשעים", 100: "מאה", 200: "מאתיים",
}.items() for word in words.split()}
TWO_THOUSAND = "אלפיים"
MULTIPLIERS = {"מאות": 100, "אלף": 1000, "אלפים": 1000, "אלפי": 1000, "מיליון": 1000000}


class Day(NamedTuple):
    day: int
    month: int
    year: Optional[int]


class Number(NamedTuple):
    """A number as it was written, its value, and its parts: "15 250" may
    be one number or two. counts is whether it counts vendors or payments."""
    written: str
    value: float
    parts: list[float]
    counts: bool


def _read(text: str) -> tuple[list[tuple[str, Day]], list[Number]]:
    """The dates and the numbers in the text."""
    text = DIRECTION_MARKS.sub("", text)
    days = []

    def take(match: re.Match) -> str:
        found = match.groupdict()
        month = int(found["m"]) if "m" in found else MONTHS.index(found["month"]) + 1
        days.append((match.group(), Day(int(found["d"]), month, int(found["y"]) if found["y"] else None)))
        return " | "  # so the numbers around a date are not joined

    for pattern in (ISO_DATE, SHORT_DATE, WORD_DATE):
        text = pattern.sub(take, text)
    numbers = []
    for match in NUMBER.finditer(text):
        written = match.group().rstrip(",")
        plain = written.replace(",", "")
        value, parts = float(re.sub(SPACE, "", plain)), [float(p) for p in re.split(SPACE, plain)]
        unit = THOUSANDS.match(text, match.end())
        if unit:  # "8 אלף" is 8000, and not 8
            written += unit.group()
            value *= MULTIPLIERS[unit.group(1)]
            parts = [value]
        numbers.append(Number(written, value, parts, bool(COUNTED.match(text, match.end()))))
    return days, numbers


def _number_word(token: str) -> Optional[str]:
    """The number word in the token, without letters joined to its front."""
    for start in range(3):
        word = token[start:]
        if word in WORDS or word in MULTIPLIERS or word == TWO_THOUSAND:
            return word
        if token[start:start + 1] not in tuple("ובלכהמש"):
            return None
    return None


def numbers_in_words(text: str) -> set[float]:
    """The values of the numbers written in Hebrew words: "מאה ועשרים" is 120.

    Only for the sources. In an answer, a word such as "שני" in "שני
    ספקים" is usually a count of what the result lists, not a figure.
    """
    found = set()
    total = current = 0

    def close() -> None:
        nonlocal total, current
        if total + current:
            found.add(float(total + current))
        total = current = 0

    end = 0
    for token in re.finditer("[א-ת]+", text):
        word = _number_word(token.group())
        if word is None or text[end:token.start()].strip(" -־"):
            close()
        end = token.end()
        if word is None:
            continue
        if word == "מאות":
            current = max(current, 1) * 100
        elif word in MULTIPLIERS or word == TWO_THOUSAND:
            size = 2000 if word == TWO_THOUSAND else max(current, 1) * MULTIPLIERS[word]
            if 0 < total <= size:  # a second number: "עשרים אלף שלושים אלף"
                current = 0
                close()
            total += size
            current = 0
        else:
            value = WORDS[word]
            # A number goes from large to small, except in "שלוש עשרה".
            teen = value == 10 and 0 < current % 100 < 10
            last = next((size for size in (1, 10, 100) if current % (size * 10)), 1000)
            if current and not teen and value >= last:
                close()
            current += value
    close()
    return found


def _longest_list(value) -> int:
    """How many items the longest list in a tool's result has."""
    if isinstance(value, dict):
        return max(map(_longest_list, value.values()), default=0)
    if isinstance(value, list):
        return max([len(value), *map(_longest_list, value)])
    return 0


def invented_numbers(answer: str, question: str, results: list[str]) -> list[str]:
    """The numbers and dates in the answer that are in neither the question
    nor the tools' results (JSON), as the answer wrote them."""
    sources = [question, *results]
    items = max((_longest_list(json.loads(result)) for result in results), default=0)
    known_days, known = [], set()
    for source in sources:
        days, numbers = _read(source)
        known_days += [day for _, day in days]
        for number in numbers:
            known.update([number.value, *number.parts])
        known |= numbers_in_words(source)
    for day in known_days:
        # "1.5" without the year, and the year alone.
        known.update([float(f"{day.day}.{day.month}"), float(f"{day.day}.{day.month:02}")])
        if day.year:
            known.add(float(day.year))

    def same_day(a: Day, b: Day) -> bool:
        return a[:2] == b[:2] and (a.year == b.year or None in (a.year, b.year))

    days, numbers = _read(LIST_ITEM.sub("", answer))
    invented = [written for written, day in days if not any(same_day(day, k) for k in known_days)]
    invented += [n.written for n in numbers
                 if n.value not in known and not all(part in known for part in n.parts)
                 and not (n.counts and n.value <= items)]
    return invented


# --- The result in plain Hebrew, without the model --------------------------

NO_WORDING = "לא הצלחנו לנסח תשובה שכל המספרים בה נכונים. אלה הנתונים השמורים:"

BUDGET_LABELS = {
    "total_budget": "תקציב",
    "committed": "התחייבויות לספקים",
    "paid": "שולם",
    "left_to_pay": "נשאר לשלם",
    "remaining_budget": "יתרה בתקציב",
    "overrun": "חריגה מהתקציב",
}
VENDOR_LABELS = {
    "price_per_guest": "מחיר לאורח",
    "minimum_guests": "מינימום אורחים",
    "capacity": "מספר אורחים מרבי",
    "left_to_pay": "נשאר לשלם",
    "next_due": "מועד התשלום הבא",
    "cancellation_policy_summary": "מדיניות ביטול (תקציר)",
}
ERRORS = {
    "vendor not found": "לא מצאנו את הספק",
    "several vendors match": "כמה ספקים מתאימים",
    "no vendor of this type": "לא שמור ספק מסוג זה",
}
NAME_LISTS = {
    "candidates": "הספקים המתאימים",
    "known_vendors": "הספקים השמורים",
    "stored_types": "הסוגים השמורים",
    "vendors_without_a_type": "ספקים שהסוג שלהם לא ידוע",
}


def _labelled(result: dict, labels: dict) -> list[str]:
    return [f"- {label}: {result[key]}" for key, label in labels.items() if result.get(key) is not None]


def plain_result(name: str, result) -> str:
    """What one tool returned, in Hebrew, with its figures as they are."""
    if name == "get_budget_status":
        lines = _labelled(result, BUDGET_LABELS)
        if result["unknown_amount_vendors"]:
            lines.append("- הסכום של הספקים הבאים לא ידוע, ולכן ההתחייבויות והנשאר לשלם "
                         "עשויים להיות גבוהים יותר, והיתרה נמוכה יותר: "
                         + ", ".join(result["unknown_amount_vendors"]))
    elif name == "list_unpaid_payments":
        lines = [f"- {v['vendor_name']}: {v['left_to_pay'] or 'סכום לא ידוע'}, "
                 f"מועד: {v['next_due'] or 'לא ידוע'}" for v in result] or ["- אין תשלומים פתוחים."]
    elif name == "write_wedding_summary":
        lines = [f"- קובץ הסיכום נכתב: {result['file']}", f"- ספקים בסיכום: {result['vendor_count']}"]
    elif "error" in result:
        lines = [f"- {ERRORS[result['error']]}."]
        lines += [f"- {label}: {', '.join(result[key])}" for key, label in NAME_LISTS.items() if result.get(key)]
    else:
        source = SOURCE_IN_HEBREW.get(result["total_amount_source"], "")
        lines = [f"- ספק: {result['vendor_name']}"]
        if result["total_amount"]:
            lines.append(f"- סכום כולל: {result['total_amount']}{source}")
        elif result["left_to_pay"] is None:  # else it follows from the price per guest
            lines.append("- סכום כולל: לא ידוע")
        lines += _labelled(result, VENDOR_LABELS)
        lines += [f"- תשלום, {p['description']}: {p['amount'] or 'סכום לא ידוע'} "
                  f"({'שולם' if p['paid'] else 'טרם שולם'})" for p in result["payments"]]
    return "\n".join(lines)
