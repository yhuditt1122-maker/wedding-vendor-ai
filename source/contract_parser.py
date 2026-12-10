"""Extract structured terms from a vendor contract with one LLM call."""

from typing import Optional

from dotenv import load_dotenv
from openai import OpenAI
from pydantic import BaseModel, Field

from source.models import ContractTerms

load_dotenv()

MODEL = "gemini-3.5-flash-lite"

SYSTEM_PROMPT = """You extract key terms from a wedding vendor contract.
Use only what the contract text states. Never guess, estimate or compute
a value: if a term is not stated explicitly, return null for it.
- total_amount: the total contract price as one stated sum. If the
  contract gives only a price per guest or per unit, return null.
- paid_amount: a sum the contract says has already been paid. A deposit
  that is due on signing is not paid yet unless the text says it was paid.
- next_due_date: the date of the next payment, as YYYY-MM-DD, only if the
  contract gives a calendar date.
- cancellation_policy: the cancellation terms, in one short sentence.
- price_per_guest: the stated price per guest or per portion.
- minimum_guests: the stated minimum number of guests or portions.
Copy numbers as written. Do not multiply, add or fill in any value.
Amounts are plain numbers in the contract's currency, without symbols."""


class ExtractedTerms(BaseModel):
    """The model's output. Every field is optional so nothing is invented."""

    vendor_name: Optional[str] = Field(None, description="Vendor or business name")
    total_amount: Optional[float] = Field(None, description="Total contract price")
    paid_amount: Optional[float] = Field(None, description="Amount already paid")
    next_due_date: Optional[str] = Field(None, description="Next payment date, YYYY-MM-DD")
    cancellation_policy: Optional[str] = Field(None, description="Cancellation terms")
    price_per_guest: Optional[float] = Field(None, description="Stated price per guest or portion")
    minimum_guests: Optional[int] = Field(None, description="Stated minimum guests or portions")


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
    return ContractTerms(**terms.model_dump())
