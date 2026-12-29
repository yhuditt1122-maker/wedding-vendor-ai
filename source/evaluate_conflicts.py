"""Evaluation set for conflicts between contracts (design/scenarios.md, scenario 3).

Run from the project root:  python -m source.evaluate_conflicts

No model is called and no API key is needed: find_conflicts is ordinary
code, so one run is enough.
"""

import sys

from source.conflicts import MINIMUM_OVER_CAPACITY, find_conflicts
from source.models import Conflict, ContractTerms, VendorRecord


def venue(capacity: int) -> VendorRecord:
    return VendorRecord(terms=ContractTerms(
        "Beit HaGefen", 20000, None, None, None, capacity=capacity))


def caterer(price_per_guest) -> VendorRecord:
    return VendorRecord(terms=ContractTerms(
        "Shefa Catering", None, None, None, None,
        price_per_guest=price_per_guest, minimum_guests=250))


def conflict(extra_cost) -> Conflict:
    return Conflict(kind=MINIMUM_OVER_CAPACITY, venue_name="Beit HaGefen",
                    caterer_name="Shefa Catering", seats=200, minimum=250,
                    gap=50, extra_cost=extra_cost)


# (name, records, expected conflicts)
CASES = [
    ("hall of 200, minimum 250 at 180 per guest",
     [venue(200), caterer(180)], [conflict(9000)]),
    ("hall of 300, same caterer",
     [venue(300), caterer(180)], []),
    ("hall of 200, caterer with no price per guest",
     [venue(200), caterer(None)], [conflict(None)]),
]


def main() -> int:
    passed = 0
    for name, records, expected in CASES:
        got = find_conflicts(records)
        ok = got == expected
        passed += ok
        shown = ", ".join(f"gap {c.gap}, extra_cost {c.extra_cost}" for c in got) or "no conflict"
        print(f"{'PASS' if ok else 'FAIL'}  {name}  (got: {shown})")
        if not ok:
            print(f"      expected: {expected}")
            print(f"      got:      {got}")
    print(f"\n{passed} of {len(CASES)} cases passed.")
    return 0 if passed == len(CASES) else 1


if __name__ == "__main__":
    sys.exit(main())
