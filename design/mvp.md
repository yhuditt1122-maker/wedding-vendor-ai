# Wedding Vendor Assistant: MVP

Pain: couples sign many vendor contracts (venue, catering, photographer,
DJ, designer). Each contract reads reasonably on its own. The expensive
surprises come from the gaps between them, and from fine print that is
hard to compare: a catering minimum against a venue capacity, a price
per guest quoted with or without VAT, a deposit stated as a percentage
in one contract and as a sum in another.

Product: an assistant for the couple. The couple uploads each signed
contract; the assistant extracts its key terms as comparable, typed
quantities, flags terms that contradict another signed contract, and
keeps a single budget table with what is paid, what is still owed, and
whether the total exceeds the planned budget.

Users: the couple only. Vendors are not users of the MVP.

| Feature | Technique |
| --- | --- |
| Extracting a contract's key terms as typed quantities | LLM call |
| Flagging contradictions between two signed contracts | LLM call + ordinary code |
| Asking the couple for a term the contract does not state | Multi-turn conversation |
| Computing balances, overruns, and guest counts | Ordinary code (not AI) |
| Reading vendor records and writing to the budget table | Tool calling |
| Writing a summary of all vendors with the notes that matter | LLM call + tool calling |

Out of scope for the MVP: contacting vendors by email or WhatsApp,
seating charts, vendor discovery and comparison, calendar integration.

Fine-tuning (module 7) is not part of the MVP: the project has no set of
labelled examples to train on, and a general model with structured
output handles the extraction well.
