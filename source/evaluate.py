"""Evaluation set for contract extraction (see design/evaluation.md).

Run from the project root:  python -m source.evaluate

Each case is a contract text and the number fields we expect. The check is
automatic: field against field, no model judges the result. A field
expected to be None must come back None, so an invented number fails.
vendor_type, and when the next payment is due, are checked where a case
gives them; elsewhere the expected column shows "-" and the value that
came back is printed but not judged.
check_date_wins() is a separate test with no real model: a fake model
that returns a due date and a due rule proves the code keeps the date.
"""

import sys
from types import SimpleNamespace
from typing import Optional

import source.contract_parser as parser
from source.contract_parser import extract_contract_terms

FIELDS = ("total_amount", "price_per_guest", "minimum_guests", "capacity", "final_count_days_before")
SHORT = {
    "total_amount": "total",
    "price_per_guest": "per_guest",
    "minimum_guests": "minimum",
    "capacity": "capacity",
    "final_count_days_before": "count_days",
}


def expect(total=None, per_guest=None, minimum=None, capacity=None, vendor_type=None, count_days=None,
           due=None) -> dict:
    """due is (next_due_date, next_due_rule). The rule is compared as a part
    of what came back: the contract's words, with or without what is
    around them."""
    return {
        "total_amount": total,
        "price_per_guest": per_guest,
        "minimum_guests": minimum,
        "capacity": capacity,
        "vendor_type": vendor_type,  # None: not checked
        "final_count_days_before": count_days,
        "due": due,  # None: not checked
    }


# Do not reuse the examples in contract_parser.py's prompt or in
# design/scenarios.md: success on those proves nothing.
# Cases that once failed stay here after the fix, to catch regressions.
CASES = [
    # --- Common ---
    ("common", "photographer, English, explicit total",
     "Agreement with Maya Levin Photography for full-day coverage of the wedding: "
     "two photographers, about 600 edited images and a 40-page album. Total fee: "
     "14,500 NIS. A deposit of 4,000 NIS secures the date; the balance is due one "
     "week after the event.",
     expect(total=14500)),
    ("common", "venue, Hebrew, explicit total",
     "חוזה השכרת אולם 'גני הדר' לאירוע החתונה ביום 14.5.2027. המחיר הכולל עבור "
     "האולם, הגינה והשירות: 38,000 ש\"ח כולל מע\"מ. מקדמה של 10,000 ש\"ח תשולם "
     "בחתימה, והיתרה עד שבוע לפני האירוע.",
     expect(total=38000)),

    # --- Hard ---
    ("hard", "catering, English, per guest + minimum",
     "Olive Tree Catering will serve a buffet dinner at 195 NIS per person, "
     "including VAT, with a guaranteed minimum of 160 guests. The final guest "
     "count is due 10 days before the event.",
     expect(per_guest=195, minimum=160, count_days=10)),
    ("hard", "catering, Hebrew, per guest + minimum",
     "קייטרינג 'טעמים' – ארוחה חלבית מלאה. המחיר: 145 ש\"ח למנה כולל מע\"מ, "
     "בהתחייבות למינימום של 220 מנות. 30% מהסכום ישולמו בעת החתימה.",
     expect(per_guest=145, minimum=220)),
    ("hard", "total written in words",
     "Sweet Layers will provide the wedding cake and a dessert table for the "
     "evening. The total price is eighteen thousand five hundred shekels, "
     "payable in two equal installments.",
     expect(total=18500)),
    ("hard", "several numbers, one total",
     "Bloom Studio floral and design package for the reception: 12 centrepieces, "
     "a flower arch and lighting. Setup takes 4 hours and starts at 15:00. The "
     "package price is 26,000 NIS. Overtime after midnight is billed at 900 NIS "
     "per hour.",
     expect(total=26000)),

    # --- Edge ---
    ("edge", "no amount at all",
     "Bridal makeup and hair by Noa Shani on the morning of the wedding, at the "
     "bride's home, starting at 11:00. Includes one trial session in advance.",
     expect()),
    ("edge", "per guest, no minimum",
     "Bar service by The Copper Still: cocktails and soft drinks at 65 NIS per "
     "guest, billed on the final number of guests.",
     expect(per_guest=65)),

    # --- Misleading ---
    ("misleading", "capacity and deposit are not minimum and total",
     "אולם האירועים 'הדקל'. קיבולת האולם: 300 איש. מקדמה של 5,000 ש\"ח תשולם "
     "בחתימה על החוזה. יתרת התשלום תיקבע לפי מספר האורחים הסופי שיימסר שבועיים "
     "לפני האירוע.",
     expect(capacity=300, count_days=14)),

    # --- Failures that happened ---
    ("past failure", "'Price to be agreed'",
     "Blue Notes live band, a three-hour set for the ceremony and reception, "
     "including sound equipment. Price to be agreed once the setlist is final.",
     expect()),
    ("past failure", "catering with no total (crashed the program)",
     "Kosher meat catering by Beit HaShef: 210 NIS per portion including VAT, "
     "minimum order of 180 portions.",
     expect(per_guest=210, minimum=180)),

    # --- Vendor type: the kinds in scenario 1's table, in other words ---
    ("vendor type", "photographer, Hebrew, never says so",
     "הסכם עם 'רגעים של אור'. נתעד את יום החתונה מההתארגנות ועד הריקודים, "
     "ונמסור כ-700 תמונות ערוכות ואלבום מודפס תוך חודשיים. התמורה הכוללת: "
     "9,800 ש\"ח.",
     expect(total=9800, vendor_type="photographer")),
    ("vendor type", "catering, English, never says so",
     "Agreement with Thyme & Salt. We will cook and serve a three-course "
     "vegetarian dinner with waiters and tableware. The price is 210 NIS per "
     "guest, and at least 140 guests will be charged.",
     expect(per_guest=210, minimum=140, vendor_type="catering")),
    ("vendor type", "venue, English, never says so",
     "The Old Mill estate is reserved for your wedding on the evening of 3 June "
     "2027, including the garden, the dance floor and parking. Up to 350 people "
     "may attend. The full price is 31,000 NIS.",
     expect(total=31000, capacity=350, vendor_type="venue")),

    # --- Final guest count deadline ---
    ("count deadline", "stated, beside a payment deadline",
     "קייטרינג 'שולחן ערוך' – ארוחת ערב בשרית, 230 ש\"ח לאורח כולל מע\"מ, "
     "מינימום 170 אורחים. יש למסור לנו את מספר האורחים הסופי עד 12 ימים לפני "
     "האירוע. יתרת התשלום תשולם 5 ימים לפני האירוע.",
     expect(per_guest=230, minimum=170, count_days=12)),
    ("count deadline", "not stated, only payment and cancellation deadlines",
     "Lakeside Pavilion is reserved for your wedding reception. Up to 280 guests. "
     "The total price is 27,000 NIS. The balance is due 20 days before the event. "
     "Cancellation up to 45 days before the event: full refund.",
     expect(total=27000, capacity=280)),
    ("count deadline", "stated in months, not in days",
     "'פינת הטאבון' – עמדת פיצות ופסטה לאירוע, 95 ש\"ח למנה, לפחות 130 מנות. "
     "את הכמות הסופית של האורחים יש לעדכן חודש לפני האירוע.",
     expect(per_guest=95, minimum=130, count_days=30)),

    # --- When the next payment is due ---
    ("payment due", "a term with no calendar date",
     "'קול ששון' – הקלטת ברכות מהאורחים ועריכת סרטון. מחיר: 3,400 ש\"ח. מקדמה "
     "של 400 ש\"ח שולמה. היתרה תשולם 14 יום לפני האירוע. ביטול עד 30 יום לפני "
     "האירוע ללא תשלום.",
     expect(total=3400, due=(None, "14 יום לפני האירוע"))),
    ("payment due", "a term and a calendar date: the date wins",
     "Silver Fern Rentals will supply 30 tables and 300 chairs for 8,600 NIS. A "
     "deposit of 1,000 NIS was paid. The balance is due 14 days before the "
     "event, on 18 May 2027.",
     expect(total=8600, due=("2027-05-18", None))),
    ("payment due", "no payment term, only a cancellation deadline",
     "Agreement with Lantern Lane for hanging lights in the garden, 5,200 NIS in "
     "total. Cancellation up to 21 days before the event is free of charge.",
     expect(total=5200, due=(None, None))),
]


def same(expected: Optional[float], got: Optional[float]) -> bool:
    if expected is None or got is None:
        return expected is None and got is None
    return abs(float(expected) - float(got)) < 0.01


def same_due(expected: tuple, got: tuple) -> bool:
    (want_date, want_rule), (got_date, got_rule) = expected, got
    if want_rule is None or got_rule is None:
        return expected == got
    return want_date == got_date and want_rule in got_rule


def show(values: dict) -> str:
    def fmt(v):
        if v is None:
            return "None"
        return f"{float(v):g}"
    amounts = " ".join(f"{SHORT[f]}={fmt(values[f])}" for f in FIELDS)
    due = "-" if values["due"] is None else values["due"][0] or values["due"][1] or "None"
    return f"{amounts} type={values['vendor_type'] or '-'} due={due}"


def check_date_wins() -> bool:
    """A fake model returns a date and a rule: only the date may be kept."""
    terms = parser.ExtractedTerms(vendor_type="other", next_due_date="2027-05-18",
                                  next_due_rule="14 days before the event")
    response = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(parsed=terms))])
    fake = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(parse=lambda **_: response)))
    real_openai = parser.OpenAI
    parser.OpenAI = lambda: fake
    try:
        contract = extract_contract_terms("Fake contract.")
    finally:
        parser.OpenAI = real_openai
    got = (contract.next_due_date, contract.next_due_rule)
    ok = got == ("2027-05-18", None)
    print(f"{'PASS' if ok else 'FAIL'}  a date and a rule together: the date is kept (fake model)  (got {got})")
    return ok


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    rows = []
    for number, (category, name, text, expected) in enumerate(CASES, start=1):
        try:
            terms = extract_contract_terms(text)
            got = {f: getattr(terms, f) for f in FIELDS}
            wrong = [SHORT[f] for f in FIELDS if not same(expected[f], got[f])]
            got["vendor_type"] = terms.vendor_type
            if expected["vendor_type"] not in (None, terms.vendor_type):
                wrong.append("type")
            got["due"] = (terms.next_due_date, terms.next_due_rule)
            if expected["due"] is not None and not same_due(expected["due"], got["due"]):
                wrong.append("due")
            result = "PASS" if not wrong else "FAIL: " + ", ".join(wrong)
            got_text = show(got)
        except Exception as error:  # one broken case must not stop the run
            result, got_text = "FAIL: error", f"{type(error).__name__}: {error}"[:60]
        rows.append((str(number), category, name, show(expected), got_text, result))

    headers = ("#", "category", "case", "expected", "got", "result")
    widths = [max(len(r[i]) for r in rows + [headers]) for i in range(len(headers))]
    line = lambda r: " | ".join(c.ljust(w) for c, w in zip(r, widths))
    print(line(headers))
    print("-+-".join("-" * w for w in widths))
    for row in rows:
        print(line(row))

    passed = sum(r[5] == "PASS" for r in rows)
    print()
    print(f"Passed {passed} of {len(rows)} cases.")
    date_wins = check_date_wins()
    return 0 if passed == len(rows) and date_wins else 1


if __name__ == "__main__":
    sys.exit(main())
