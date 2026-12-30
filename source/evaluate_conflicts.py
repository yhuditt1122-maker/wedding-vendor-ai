"""Evaluation set for conflicts between contracts (design/scenarios.md, scenario 3).

Run from the project root:  python -m source.evaluate_conflicts

No model is called and no API key is needed: find_conflicts is ordinary
code, so one run is enough.
"""

import sys

from source.conflicts import MINIMUM_OVER_CAPACITY, find_conflicts
from source.models import CapacityConflict, ContractTerms, CountDeadlineConflict, VendorRecord


def venue(capacity: int) -> VendorRecord:
    return VendorRecord(terms=ContractTerms(
        "Beit HaGefen", 20000, None, None, None, capacity=capacity))


def caterer(price_per_guest) -> VendorRecord:
    return VendorRecord(terms=ContractTerms(
        "Shefa Catering", None, None, None, None,
        price_per_guest=price_per_guest, minimum_guests=250))


def conflict(extra_cost) -> CapacityConflict:
    return CapacityConflict(kind=MINIMUM_OVER_CAPACITY, venue_name="Beit HaGefen",
                            caterer_name="Shefa Catering", seats=200, minimum=250,
                            gap=50, extra_cost=extra_cost)


def count_due(name: str, days_before) -> VendorRecord:
    return VendorRecord(terms=ContractTerms(
        name, None, None, None, None, final_count_days_before=days_before))


# (name, records, expected conflicts)
CASES = [
    ("hall of 200, minimum 250 at 180 per guest",
     [venue(200), caterer(180)], [conflict(9000)]),
    ("hall of 300, same caterer",
     [venue(300), caterer(180)], []),
    ("hall of 200, caterer with no price per guest",
     [venue(200), caterer(None)], [conflict(None)]),
    ("final count 14 days before against 21: 21 is binding",
     [count_due("Beit HaGefen", 14), count_due("Shefa Catering", 21)],
     [CountDeadlineConflict(early_vendor_name="Shefa Catering", early_days_before=21,
                            late_vendor_name="Beit HaGefen", late_days_before=14)]),
    ("final count 21 days before for both",
     [count_due("Beit HaGefen", 21), count_due("Shefa Catering", 21)], []),
    ("only one vendor states a final count deadline",
     [count_due("Beit HaGefen", None), count_due("Shefa Catering", 21)], []),
]


def show(conflict) -> str:
    if isinstance(conflict, CountDeadlineConflict):
        return (f"early {conflict.early_vendor_name} {conflict.early_days_before}, "
                f"late {conflict.late_vendor_name} {conflict.late_days_before}")
    return f"gap {conflict.gap}, extra_cost {conflict.extra_cost}"


def main() -> int:
    passed = 0
    for name, records, expected in CASES:
        got = find_conflicts(records)
        ok = got == expected
        passed += ok
        shown = "; ".join(show(c) for c in got) or "no conflict"
        print(f"{'PASS' if ok else 'FAIL'}  {name}  (got: {shown})")
        if not ok:
            print(f"      expected: {expected}")
            print(f"      got:      {got}")
    print(f"\n{passed} of {len(CASES)} cases passed.")
    return 0 if passed == len(CASES) else 1


if __name__ == "__main__":
    sys.exit(main())
