"""Answer the couple's questions about their vendors and budget with tools.

The model chooses a tool; ordinary code runs it on the stored wedding and
hands back the result; the model then words the answer. Every number comes
from a tool. The model never computes one.
"""

import json
import logging
from functools import partial
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

from source.budget_tools import get_budget_status, get_vendor_details, list_unpaid_payments
from source.contract_parser import MODEL
from source.storage import WEDDING_FILE

# The course says reasoning_effort="none". gemini-3.5-flash-lite rejects
# "none" with a 400 error; "minimal" is the closest value it accepts.
# See design/modules.md, "Calling the model with tools".
REASONING_EFFORT = "minimal"

load_dotenv()
log = logging.getLogger(__name__)

SYSTEM_PROMPT = """You answer a couple's questions about their wedding
vendors and budget. The facts come only from the tools.
- Answer in Hebrew, always. The couple is Israeli. Vendor names stay as
  written.
- cancellation_policy_summary is a short summary of the contract's
  cancellation clause, not its wording. Present it as a summary, without
  quotation marks, and add one sentence saying that it is a summary and
  that the full wording is in the contract. The summary is our own text,
  not the contract's, so if it is in English give it in Hebrew.
- Amounts and dates in tool results are already formatted ("12,000 ₪",
  "1.5.2027"). Copy them exactly as written; never reformat them.
- Never compute a number. Do not add, subtract, multiply, divide, round,
  or work out a percentage or a difference. Every number in your answer
  must appear exactly in a tool result. If the question needs a number
  no tool gave, say that you do not have it.
- Never show the couple a field name from a tool result, such as
  remaining_budget or unknown_amount_vendors. Say what it means in
  plain Hebrew words.
- If get_budget_status lists vendors whose amount is unknown, their
  amounts are not in the figures. Then the remaining budget is an upper
  bound, not a fact: the real remainder may be lower. Say so in the
  answer and name those vendors.
- If the question is not about the couple's vendors, payments or budget,
  say in one sentence that you can only help with those, and do not use
  any figures from the tool result.
- Be short: a few sentences."""

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_budget_status",
            "description": (
                "The wedding's figures over all stored vendors: committed (what the "
                "contracts commit to), paid, left_to_pay, total_budget, "
                "remaining_budget and overrun. remaining_budget and overrun are null "
                "when no budget is stored. If unknown_amount_vendors is not empty, "
                "those vendors' amounts are missing from every figure, so "
                "remaining_budget is an upper bound and not a fact: the answer to "
                "the couple must say so and name those vendors."
            ),
            "parameters": {
                "type": "object",
                "properties": {},
                "required": [],
                "additionalProperties": False,
            },
            "strict": True,
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_vendor_details",
            "description": (
                "One vendor's contract terms and its payments (amount, description, "
                "due date or due rule, and whether paid). "
                "cancellation_policy_summary is a short summary of the cancellation "
                "clause, not its wording: present it as a summary and say the full "
                "wording is in the contract. If no vendor has that name, "
                "returns an error with the names that do exist."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "vendor_name": {
                        "type": "string",
                        "description": "The vendor's name as stored, e.g. סטודיו טל",
                    }
                },
                "required": ["vendor_name"],
                "additionalProperties": False,
            },
            "strict": True,
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_unpaid_payments",
            "description": (
                "Every payment not yet paid, across all vendors, each with the "
                "vendor's name, what it is for, the amount, and when it is due: "
                "due_date, or due_rule when the contract gives a rule instead of a "
                "date. The answer must say when each payment is due; if neither is "
                "given, say that no due date is recorded. An empty list means no "
                "unpaid payment is recorded."
            ),
            "parameters": {
                "type": "object",
                "properties": {},
                "required": [],
                "additionalProperties": False,
            },
            "strict": True,
        },
    },
]


def answer_question(question: str, path: Path = WEDDING_FILE) -> str:
    """The model's answer to one question, built on one round of tool calls.

    path is the wedding file the tools read; tests point it elsewhere.
    """
    name2func = {
        "get_budget_status": partial(get_budget_status, path=path),
        "get_vendor_details": partial(get_vendor_details, path=path),
        "list_unpaid_payments": partial(list_unpaid_payments, path=path),
    }
    client = OpenAI()
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": question},
    ]

    response = client.chat.completions.create(
        model=MODEL,
        messages=messages,
        tools=TOOLS,
        tool_choice="required",
        parallel_tool_calls=False,
        reasoning_effort=REASONING_EFFORT,  # not "none": the model rejects it
    )
    message = response.choices[0].message
    messages.append(message)
    for call in message.tool_calls or []:
        args = json.loads(call.function.arguments or "{}")
        result = name2func[call.function.name](**args)
        log.info("tool %s args=%s result=%s", call.function.name, args,
                 json.dumps(result, ensure_ascii=False))
        messages.append({
            "role": "tool",
            "tool_call_id": call.id,
            "content": json.dumps(result, ensure_ascii=False),
        })

    final = client.chat.completions.create(
        model=MODEL,
        messages=messages,
        reasoning_effort=REASONING_EFFORT,  # not "none": the model rejects it
    )
    return final.choices[0].message.content or ""
