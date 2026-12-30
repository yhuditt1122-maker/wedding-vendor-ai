# Scenarios

## 1. Extract the key terms of a contract

The couple pastes the text of a signed contract and sees a table of its
key terms.

| Contract text | vendor_type | total | deposit | cancellation_window_days |
| --- | --- | --- | --- | --- |
| "Studio Tal, photography package, 12,000 NIS, 3,000 NIS deposit on signing, balance 14 days before the event. Cancellation up to 60 days before: deposit retained." | photographer | 12000 | 3000 | 60 |
| "Shefa Catering, 180 NIS per guest including VAT, minimum 250 guests. 25% on signing." | catering | (not stated) | 25% | (not stated) |
| "Beit HaGefen hall rental 20,000 NIS. Seats 200. Music stops at 23:30." | venue | 20000 | (not stated) | (not stated) |

## 2. Ask the couple for a missing term

When a contract states no amount (no total, and no price per guest with
a minimum), ordinary code decides to ask. The model then runs a short
chat with the couple about that one amount: it asks a question, and if
the answer is ambiguous it asks one clarifying question. The chat is
capped at three questions. If the couple does not know, or the cap is
reached, the amount stays unknown and the vendor is listed as not
counted. An amount the couple gives is recorded as coming from the
couple, not the contract, and the output says so.

The scenario runs in the terminal and on the web page. Both use the same
bounded loop, `AmountChat` in source/contract_parser.py, so the first
question, the clarifying question and the cap are the same in both.

Contract: "DJ Noam, music for the evening. Price to be agreed."

| Case | Chat | Result |
| --- | --- | --- |
| A direct answer | Assistant: What is the total amount you will pay DJ Noam?<br>Couple: 4500 | 4500, stated by the couple, not in the contract |
| An ambiguous answer | Assistant: Could you please tell me the total amount you will pay this vendor?<br>Couple: 4500, I think it was per hour<br>Assistant: Just to be sure, is 4500 the total amount for the whole contract, or is it per hour?<br>Couple: Five hours, so 22500 in total | 22500, stated by the couple, not in the contract |
| The couple does not know | Assistant: What is the total amount you will pay this vendor?<br>Couple: No idea yet, we haven't agreed | Amount unknown; DJ Noam listed as not counted |

## 3. Flag a contradiction between two contracts

| Stored | New contract | Expected alert |
| --- | --- | --- |
| Venue: seats 200 | Catering: minimum 250 portions | 50 portions with no seat, 9,000 NIS |
| Venue: final count 14 days before | Catering: final count 21 days before | The caterer needs the final count 7 days before the venue does |

Current limit: the capacity rule takes the smallest capacity and the
largest minimum across all stored vendors. If the couple saved two halls
to compare them, the smaller one is the one that counts, even if they
booked the larger. The MVP has one hall, so this is acceptable.

## 4. The budget table

After a contract is saved, the couple sees committed, paid, remaining,
and the overrun against the planned budget.

## 5. A summary file

The couple asks for a summary and gets a file with every vendor's terms,
the budget, and at most five notes that say what costs money or what is
about to fall due.

## 6. A free-text question about the contracts

## 7. A question that needs several searches in a row
