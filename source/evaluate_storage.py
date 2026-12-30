"""Evaluation set for saving a vendor under a similar name (source/storage.py).

Run from the project root:  python -m source.evaluate_storage

No model is called and no API key is needed: upsert_vendor is ordinary
code, so one run is enough. Every case works on its own temporary file,
never on the couple's data.
"""

import sys
import tempfile
from pathlib import Path

from source.models import ContractTerms, Payment, VendorRecord, Wedding
from source.storage import load_wedding, save_wedding, upsert_vendor

STORED = "שפע קייטרינג"
REORDERED = "קייטרינג שפע"
POLICY = "ביטול עד 60 יום לפני האירוע: המקדמה לא תוחזר."
DUE = "2027-05-01"
PAYMENTS = [Payment(amount=11250, description="25% בחתימה", paid=True)]


def save_over_stored(name: str, **options) -> list[VendorRecord]:
    """Store one caterer, save terms with no policy and no due date under
    `name`, and return the vendors then in the file."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "wedding.json"
        save_wedding(Wedding(vendors=[VendorRecord(
            terms=ContractTerms(STORED, None, None, DUE, POLICY,
                                price_per_guest=180, minimum_guests=250),
            payments=PAYMENTS)]), path)
        upsert_vendor(ContractTerms(name, None, None, None, None,
                                    price_per_guest=190, minimum_guests=250),
                      path, **options)
        return load_wedding(path).vendors


def names(vendors: list[VendorRecord]) -> list[str]:
    return [v.terms.vendor_name for v in vendors]


def confirmed() -> list[tuple]:
    asked = []

    def confirm(stored_name: str) -> bool:
        asked.append(stored_name)
        return True

    vendors = save_over_stored(REORDERED, confirm_same_vendor=confirm)
    return [
        ("asked about the stored name", asked, [STORED]),
        ("one vendor, stored name kept", names(vendors), [STORED]),
        ("payments kept", vendors[0].payments, PAYMENTS),
        ("price updated", vendors[0].terms.price_per_guest, 190),
    ]


def declined() -> list[tuple]:
    vendors = save_over_stored(REORDERED, confirm_same_vendor=lambda stored_name: False)
    return [("two vendors", names(vendors), [STORED, REORDERED])]


def no_confirm_function() -> list[tuple]:
    vendors = save_over_stored(REORDERED)
    return [("two vendors", names(vendors), [STORED, REORDERED])]


def none_does_not_erase() -> list[tuple]:
    vendors = save_over_stored(STORED)
    return [
        ("one vendor", names(vendors), [STORED]),
        ("cancellation policy kept", vendors[0].terms.cancellation_policy, POLICY),
        ("due date kept", vendors[0].terms.next_due_date, DUE),
        ("price updated", vendors[0].terms.price_per_guest, 190),
    ]


def other_does_not_erase_type() -> list[tuple]:
    def type_after(stored_type, new_type):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "wedding.json"
            for vendor_type in (stored_type, new_type):
                upsert_vendor(ContractTerms(STORED, None, None, None, None,
                                            vendor_type=vendor_type), path)
            return load_wedding(path).vendors[0].terms.vendor_type

    return [
        ("other keeps a stored catering", type_after("catering", "other"), "catering"),
        ("a specific type replaces other", type_after("other", "catering"), "catering"),
        ("a specific type replaces another", type_after("venue", "catering"), "catering"),
        ("other is stored when no type was", type_after(None, "other"), "other"),
    ]


def date_wins_over_rule() -> list[tuple]:
    def due_after(*terms):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "wedding.json"
            for date, rule in terms:
                upsert_vendor(ContractTerms(STORED, None, None, date, None, next_due_rule=rule), path)
            saved = load_wedding(path).vendors[0].terms
            return saved.next_due_date, saved.next_due_rule

    rule = "שבוע לפני האירוע"
    return [
        ("a new date clears a stored rule", due_after((None, rule), (DUE, None)), (DUE, None)),
        ("a new rule keeps a stored date", due_after((DUE, None), (None, rule)), (DUE, None)),
        ("a rule is stored when there is no date", due_after((None, None), (None, rule)), (None, rule)),
        ("no new term keeps the stored rule", due_after((None, rule), (None, None)), (None, rule)),
    ]


# Each case returns (check, got, expected) tuples.
CASES = [
    ("same words in another order, confirmed", confirmed),
    ("same words in another order, declined", declined),
    ("same words in another order, no confirm_same_vendor", no_confirm_function),
    ("update with cancellation_policy=None", none_does_not_erase),
    ("update with vendor_type=other", other_does_not_erase_type),
    ("update with a due date over a due rule, and back", date_wins_over_rule),
]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    passed = 0
    for name, run in CASES:
        checks = run()
        ok = all(got == want for _, got, want in checks)
        passed += ok
        print(f"{'PASS' if ok else 'FAIL'}  {name}")
        for check, got, want in checks:
            if got == want:
                print(f"      ok: {check}")
            else:
                print(f"      WRONG: {check}: expected {want}, got {got}")
    print(f"\n{passed} of {len(CASES)} cases passed.")
    return 0 if passed == len(CASES) else 1


if __name__ == "__main__":
    sys.exit(main())
