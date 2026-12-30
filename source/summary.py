"""The couple's summary file (design/scenarios.md, scenario 5). Ordinary code, no AI.

build_summary gathers the data and write_summary words it in Hebrew. The
notes come from summary_notes.py and are only placed here.
Nothing is computed here: every amount comes from budget_engine.py and
every conflict from conflicts.py.
"""

from datetime import date
from pathlib import Path
from typing import Optional, Union

from source.budget_engine import (
    UNKNOWN_VENDOR,
    budget_status,
    contract_commitment,
    paid_to_vendor,
    vendor_left_to_pay,
)
from source.conflicts import find_conflicts
from source.display import TYPE_IN_HEBREW, israeli_date, next_due, shekels
from source.models import (
    BudgetStatus,
    CapacityConflict,
    CountDeadlineConflict,
    VendorRecord,
    VendorSummary,
    Wedding,
    WeddingSummary,
)
from source.storage import DATA_DIR

SUMMARY_FILE = DATA_DIR / "summary.txt"

UNKNOWN_AMOUNT = "לא ידוע"
NOT_STATED = "לא צוין"

# A total the contract states needs no remark.
SOURCE_IN_HEBREW = {
    "couple": " (לפי מה שמסרתם, לא מופיע בחוזה)",
    "minimum": " (המחיר לאורח כפול המינימום שבחוזה)",
}


def _vendor_summary(record: VendorRecord) -> VendorSummary:
    terms = record.terms
    total = contract_commitment(terms)
    if total is None:
        source = None
    elif terms.total_amount is None:
        source = "minimum"
    else:
        source = terms.total_amount_source
    return VendorSummary(
        name=terms.vendor_name or UNKNOWN_VENDOR,
        vendor_type=terms.vendor_type,
        total=total,
        total_source=source,
        paid=paid_to_vendor(record),
        left_to_pay=vendor_left_to_pay(record),
        next_due_date=terms.next_due_date,
        next_due_rule=terms.next_due_rule,
        cancellation_policy=terms.cancellation_policy,
        final_count_days_before=terms.final_count_days_before,
    )


def build_summary(wedding: Wedding) -> WeddingSummary:
    """Everything the summary shows, as data.

    What is unpaid is what is left to pay each vendor, by the same rule as
    budget_tools.list_unpaid_payments: a vendor paid in full is left out,
    and one whose amount is unknown is kept.
    """
    vendors = [_vendor_summary(record) for record in wedding.vendors]
    return WeddingSummary(
        vendors=vendors,
        budget=budget_status(wedding.vendors, wedding.total_budget),
        conflicts=find_conflicts(wedding.vendors),
        unpaid=[v for v in vendors if v.left_to_pay is None or v.left_to_pay > 0],
    )


def _days_before(days: int) -> str:
    if days == 1:
        return "יום אחד לפני האירוע"
    # Hebrew counts up to ten in the plural and above it in the singular.
    return f"{days} {'ימים' if days <= 10 else 'יום'} לפני האירוע"


# Above and below the title of the file. A section has one line of "=" under it.
TITLE_RULE = "*" * 40


def _heading(title: str) -> list[str]:
    return ["", title, "=" * len(title)]


def _budget_lines(budget: BudgetStatus) -> list[str]:
    lines = [f"תקציב: {shekels(budget.total_budget) or 'לא הוזן'}",
             f"התחייבויות לספקים: {shekels(budget.committed)}",
             f"שולם עד כה: {shekels(budget.paid)}",
             f"נשאר לשלם: {shekels(budget.left_to_pay)}"]
    if budget.overrun:
        lines.append(f"חריגה מהתקציב: {shekels(budget.overrun)}")
    elif budget.remaining_budget is not None:
        lines.append(f"יתרה בתקציב: {shekels(budget.remaining_budget)}")
    if budget.unknown_amount_vendors:
        lines.append("הסכום של הספקים הבאים לא ידוע, ולכן הוא לא נכלל "
                     "בהתחייבויות, בנשאר לשלם וביחס לתקציב: "
                     + ", ".join(budget.unknown_amount_vendors)
                     + ". מה ששולם להם כן נכלל בשולם עד כה.")
    return lines


def conflict_line(conflict: Union[CapacityConflict, CountDeadlineConflict]) -> str:
    """One conflict in Hebrew, for the summary file and the page."""
    if isinstance(conflict, CountDeadlineConflict):
        return (f"- {conflict.early_vendor_name}: מספר אורחים סופי "
                f"{_days_before(conflict.early_days_before)}. "
                f"{conflict.late_vendor_name}: {_days_before(conflict.late_days_before)}. "
                f"המועד המחייב הוא המוקדם: {_days_before(conflict.early_days_before)}.")
    cost = shekels(conflict.extra_cost)
    cost_shown = f"עלותן {cost}" if cost else "עלותן לא ידועה, כי אין בחוזה מחיר לאורח"
    return (f"- {conflict.caterer_name}: תשלום על {conflict.minimum} אורחים לפחות. "
            f"{conflict.venue_name}: עד {conflict.seats} אורחים. "
            f"מנות בלי מקום ישיבה: {conflict.gap}, {cost_shown}.")


def _unpaid_line(vendor: VendorSummary) -> str:
    amount = shekels(vendor.left_to_pay) or "סכום לא ידוע"
    due = next_due(vendor) or "מועד לא ידוע"
    # "עד" fits a date only: a rule is the contract's own wording.
    return f"- {vendor.name}: {amount}, " + (f"עד {due}" if vendor.next_due_date else due)


def _vendor_lines(vendor: VendorSummary) -> list[str]:
    days = vendor.final_count_days_before
    total = shekels(vendor.total) or UNKNOWN_AMOUNT
    return [
        "",
        f"* {vendor.name}",
        f"  סוג: {TYPE_IN_HEBREW.get(vendor.vendor_type, 'לא ידוע')}",
        f"  סכום כולל: {total}{SOURCE_IN_HEBREW.get(vendor.total_source, '')}",
        f"  שולם: {shekels(vendor.paid)}",
        f"  נשאר לשלם: {shekels(vendor.left_to_pay) or UNKNOWN_AMOUNT}",
        f"  מועד התשלום הבא: {next_due(vendor) or 'לא ידוע'}",
        f"  מספר אורחים סופי: {NOT_STATED if days is None else _days_before(days)}",
        f"  מדיניות ביטול (תקציר): {vendor.cancellation_policy or NOT_STATED}",
    ]


def summary_text(
    summary: WeddingSummary,
    notes: Optional[list[str]] = None,
    written_on: Optional[date] = None,
) -> str:
    """The summary in Hebrew: budget, conflicts, what is unpaid, notes, vendors.

    With notes None there is no notes section and the title is not marked:
    that is the text the notes are chosen from. With the title marked, the
    model copied whole lines into its notes (see design/evaluation.md).
    """
    day = israeli_date((written_on or date.today()).isoformat())
    title = ["סיכום החתונה"] if notes is None else [TITLE_RULE, "סיכום החתונה", TITLE_RULE]
    lines = [*title, f"נכתב בתאריך {day}"]
    lines += _heading("תמונת התקציב") + _budget_lines(summary.budget)
    lines += _heading("התנגשויות בין חוזים")
    lines += [conflict_line(c) for c in summary.conflicts] or ["לא נמצאו התנגשויות."]
    lines += _heading("מה נשאר לשלם, לפי ספק")
    lines += [_unpaid_line(v) for v in summary.unpaid] or ["אין תשלומים פתוחים."]
    if notes is not None:
        lines += _heading("שימו לב")
        lines += [f"- {note}" for note in notes] or ["אין הערות."]
    lines += _heading("הספקים")
    for vendor in summary.vendors:
        lines += _vendor_lines(vendor)
    if not summary.vendors:
        lines.append("עדיין לא נשמרו ספקים.")
    return "\n".join(lines) + "\n"


def write_summary(
    summary: WeddingSummary,
    path: Path = SUMMARY_FILE,
    notes: Optional[list[str]] = None,
) -> Path:
    """Write the summary file, replacing the previous one; return its path."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(summary_text(summary, notes), encoding="utf-8")
    return path
