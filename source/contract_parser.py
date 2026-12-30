"""Every call to the model: contract extraction, and the short chat that
asks the couple for a total the contract does not state."""

from typing import Callable, Literal, Optional

from dotenv import load_dotenv
from openai import OpenAI
from pydantic import BaseModel, Field

from source.models import ContractTerms, VendorType

load_dotenv()

MODEL = "gemini-3.5-flash-lite"

SYSTEM_PROMPT = """You extract key terms from a wedding vendor contract.
Use only what the contract text states. Never guess, estimate or compute
a value: if a term is not stated explicitly, return null for it.
- total_amount: the total contract price as one stated sum. If the
  contract gives only a price per guest or per unit, return null.
  A number written in words is still a number: write it in digits.
  Transcribing a written-out number is not a calculation; multiplying,
  adding or deriving a value is.
- paid_amount: a sum the contract says has already been paid. A deposit
  that is due on signing is not paid yet unless the text says it was paid.
- next_due_date: the date of the next payment, as YYYY-MM-DD, only if the
  contract gives a calendar date.
- cancellation_policy: the cancellation terms, in one short sentence.
- price_per_guest: the stated price per guest or per portion.
- minimum_guests: a number of guests or portions the couple pays for even
  if fewer come ("minimum", "guaranteed", "at least"). A capacity or a
  maximum is never a minimum.
- capacity: the most guests the vendor or place can take ("capacity",
  "seats", "up to", "maximum"). It is an upper limit, not a minimum.
- vendor_type: what kind of vendor this is. Choose exactly one value from
  this list: venue, catering, photographer, music, flowers, other. Never
  return a value that is not in the list, and never return null here: if
  the contract does not make the kind of vendor clear, or no other value
  fits, return other.
- final_count_days_before: how many days before the event the vendor must
  get the final number of guests. Fill it only if the contract explicitly
  states such a deadline; if not, return null. A payment or cancellation
  deadline is not a guest count deadline: never infer one from it.
  The value is always in whole days, also when the contract uses another
  unit: a week is 7, two weeks are 14, a month is 30. This change of unit
  is the only conversion you may make.
- next_due_rule: when the next payment after signing is due, copied in the
  contract's own words and language, only if the contract gives that term
  without a calendar date ("on the day of the event"). If it gives a
  calendar date, fill next_due_date and return null here. If it does not
  say when the payment is due, return null. A cancellation or guest count
  deadline is not a payment term.
Copy numbers as written. Apart from that one conversion, do not multiply,
add or fill in any value.
Amounts are plain numbers in the contract's currency, without symbols."""


class ExtractedTerms(BaseModel):
    """The model's output. Every term is optional so nothing is invented.

    vendor_type is the exception: it is required, and "other" is the value
    for a contract that does not make it clear.
    """

    vendor_name: Optional[str] = Field(None, description="Vendor or business name")
    total_amount: Optional[float] = Field(None, description="Total contract price")
    paid_amount: Optional[float] = Field(None, description="Amount already paid")
    next_due_date: Optional[str] = Field(None, description="Next payment date, YYYY-MM-DD")
    cancellation_policy: Optional[str] = Field(None, description="Cancellation terms")
    price_per_guest: Optional[float] = Field(None, description="Stated price per guest or portion")
    minimum_guests: Optional[int] = Field(None, description="Guests or portions paid for even if fewer come")
    capacity: Optional[int] = Field(None, description="Most guests the vendor or place can take; an upper limit")
    vendor_type: VendorType = Field(description="The kind of vendor; other if the contract does not make it clear")
    final_count_days_before: Optional[int] = Field(None, description="Days before the event the final guest count is due, only if stated")
    next_due_rule: Optional[str] = Field(None, description="When the next payment is due, in the contract's words, only if there is no calendar date")


def extract_contract_terms(contract_text: str) -> ContractTerms:
    """Return the contract's terms; a term the text does not state is None."""
    client = OpenAI()  # reads OPENAI_API_KEY and OPENAI_BASE_URL from .env
    response = client.chat.completions.parse(
        model=MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": contract_text},
        ],
        response_format=ExtractedTerms,
    )
    terms = response.choices[0].message.parsed
    if terms is None:
        raise ValueError("The model did not return structured contract terms.")
    contract = ContractTerms(**terms.model_dump())
    if contract.next_due_date is not None:
        contract.next_due_rule = None  # the date wins, whatever the model returned
    if contract.total_amount is not None:
        contract.total_amount_source = "contract"
    return contract


# --- Scenario 2: ask the couple for a missing total -----------------------

MAX_QUESTIONS = 3

CHAT_PROMPT = f"""You help a couple record the total price of one wedding
vendor contract. The contract does not state that total. Ordinary code has
already decided that you must ask for it; you only run this short chat.
The contract text is context only: that it lacks a price is why you ask.
- Your first turn is always status "ask". Ask one short, friendly question
  for the total amount the couple will pay this vendor.
- Every question is in Hebrew, always. The couple is Israeli. The
  contract's language and the language of their replies do not change
  this. Vendor names may stay as written in the contract.
- Return status "answered" with total_amount only when the couple has
  stated one total sum for the whole contract. Copy the number; never
  multiply, add or estimate.
- If the answer is ambiguous (a bare number that may be per hour or per
  guest, a range, a rate), ask one clarifying question for the total.
- Only after the couple has replied: if they say they do not know, that the price is not agreed yet,
  or will not say, return status "unknown".
- Never ask about anything except this one total.
- You may ask at most {MAX_QUESTIONS} questions in the whole chat."""


class AmountChatTurn(BaseModel):
    """One model turn in the chat about a missing total."""

    status: Literal["ask", "answered", "unknown"]
    question: Optional[str] = Field(None, description="The question, when status is ask")
    total_amount: Optional[float] = Field(None, description="The total, when status is answered")


def first_question(vendor_name: Optional[str]) -> str:
    """The code's own first question, for when the model asks none."""
    if not vendor_name:
        return "כמה אתם צפויים לשלם בסך הכול לספק הזה?"
    to = "ל-" if vendor_name[0].isascii() else "ל"
    return f"כמה אתם צפויים לשלם בסך הכול {to}{vendor_name}?"


def ask_couple_for_total(
    contract: ContractTerms,
    contract_text: str,
    ask_couple: Callable[[str], str],
) -> Optional[float]:
    """Run the bounded chat; return the couple's stated total, or None.

    ask_couple shows a question and returns the couple's reply. The whole
    history goes with every call, so a clarifying question has its context.

    The couple is always asked at least once. The prompt says so, but the
    model sometimes ends the chat on its first turn, so the code enforces
    it: until a question was asked, anything but a question is replaced by
    first_question. That question counts towards MAX_QUESTIONS.
    """
    client = OpenAI()
    vendor = contract.vendor_name or "this vendor"
    messages = [
        {"role": "system", "content": CHAT_PROMPT},
        {"role": "user", "content": f"Contract with {vendor}:\n{contract_text}"},
    ]
    questions_asked = 0
    while True:
        response = client.chat.completions.parse(
            model=MODEL, messages=messages, response_format=AmountChatTurn
        )
        turn = response.choices[0].message.parsed
        question = turn.question if turn is not None and turn.status == "ask" else None
        if questions_asked == 0:
            question = question or first_question(contract.vendor_name)
        elif turn is not None and turn.status == "answered":
            return turn.total_amount
        if not question or questions_asked >= MAX_QUESTIONS:
            return None
        reply = ask_couple(question).strip()
        questions_asked += 1
        if not reply:
            return None
        messages.append({"role": "assistant", "content": question})
        messages.append({"role": "user", "content": reply})
