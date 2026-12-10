# Scenarios

## 1. Extract the key terms of a contract

The couple pastes the text of a signed contract and sees a table of its
key terms.

| Contract text | vendor_type | total | deposit | cancellation_window_days |
| --- | --- | --- | --- | --- |
| "Photography package, 12,000 NIS, 3,000 NIS deposit on signing, balance 14 days before the event. Cancellation up to 60 days before: deposit retained." | photographer | 12000 | 3000 | 60 |
| "Catering, 180 NIS per guest including VAT, minimum 250 guests. 25% on signing." | catering | (not stated) | 25% | (not stated) |
| "Hall rental 20,000 NIS. Seats 200. Music stops at 23:30." | venue | 20000 | (not stated) | (not stated) |

## 2. Ask the couple for a missing term

When a required term is missing, the assistant asks one question about
it and records the answer as coming from the couple, not the contract.

## 3. Flag a contradiction between two contracts

| Stored | New contract | Expected alert |
| --- | --- | --- |
| Venue: seats 200 | Catering: minimum 250 portions | 50 portions with no seat, 9,000 NIS |
| Venue: final count 14 days before | Catering: final count 21 days before | The venue's date is already past the caterer's |

## 4. The budget table

After a contract is saved, the couple sees committed, paid, remaining,
and the overrun against the planned budget.

## 5. A summary file

The couple asks for a summary and gets a file with every vendor's terms,
the budget, and at most five notes that say what costs money or what is
about to fall due.

## 6. A free-text question about the contracts

## 7. A question that needs several searches in a row
