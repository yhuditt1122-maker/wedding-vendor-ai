"""Answer the couple's questions about their vendors and budget with tools.

Two calls. In the first, the model only chooses a tool. Ordinary code runs
it on the stored wedding. In the second, the model gets the question and
the tool's result as plain text, with no tools and no tool-call messages,
and words the answer. It has nothing left to decide, so it cannot look up
a vendor it picked itself. Every number comes from a tool; the model never
computes one, and code checks that: an answer with a number from anywhere
else is not shown. See design/modules.md, "Calling the model with tools".
"""

import json
import logging
from functools import partial
from pathlib import Path
from typing import NamedTuple

from dotenv import load_dotenv
from openai import OpenAI

from source.budget_tools import (
    get_budget_status,
    get_vendor_details,
    list_unpaid_payments,
    write_wedding_summary,
)
from source.contract_parser import MODEL
from source.display import TYPE_IN_HEBREW
from source.name_fix import fix_vendor_names
from source.number_check import NO_WORDING, invented_numbers, plain_result
from source.storage import WEDDING_FILE, load_wedding

# The course says reasoning_effort="none". gemini-3.5-flash-lite rejects
# "none" with a 400 error. "minimal" is the closest value it accepts, but
# "low" misspells vendor names less, in about the same time.
# The measurement is in design/evaluation.md, "Why reasoning_effort is low".
REASONING_EFFORT = "low"

# In characters. The model once repeated a few words for 167,097 of them. The longest right answer measured, every debt of a wedding with 20
# vendors, had 2,262 (design/evaluation.md, "An answer without an end").
MAX_ANSWER_LENGTH = 5000

load_dotenv()
log = logging.getLogger(__name__)

# First call: choose the tool. Nothing here is about the answer's wording;
# the model never writes the answer in this call.
CHOOSE_PROMPT = """You choose the one tool that answers a couple's
question about their wedding vendors, payments and budget. Call it with
the vendor name as the couple wrote it, or with the vendor type when they
named only a role ("the photographer"). A request for a summary of the
whole wedding is also yours: call write_wedding_summary. If the question is about none of
these, call get_budget_status: a tool must be called, and the answer will
say the question is out of scope."""

# Second call: write the answer. Every rule about the answer lives here,
# because this is the only prompt the model sees when it writes it.
ANSWER_PROMPT = """You answer a couple's question about their wedding
vendors and budget. You are given the question and the result of one
tool that ordinary code already ran. The facts come only from that result.
- Answer in Hebrew, always. The couple is Israeli. Vendor names stay as
  written. Use Hebrew letters only, apart from vendor names written in
  another script.
- Never show the couple a field name from the result, such as
  remaining_budget or unknown_amount_vendors. Say what it means in plain
  Hebrew words.
- Amounts and dates in the result are already formatted ("12,000 ₪",
  "1.5.2027"). Copy them exactly as written; never reformat them.
- Never compute a number. Do not add, subtract, multiply, divide, round,
  or work out a percentage or a difference. Every number in your answer
  must appear exactly in the result. If the question needs a number the
  result does not give, say that you do not have it.
- If the result lists vendors whose amount is unknown, their amounts are
  missing from every figure. Then the remaining budget is an upper bound,
  not a fact: the real remainder may be lower. Say so, and name them.
- For what is left to pay, list every vendor in the result, not some of
  them, each with the amount left and its due date. If a vendor has no
  due date, say that none is recorded. If a vendor's amount is not
  known, say so: never leave that vendor out.
- cancellation_policy_summary is a short summary of the contract's
  cancellation clause, not its wording. Present it as a summary, without
  quotation marks, and say that the full wording is in the contract. It
  is our own text, not the contract's, so give it in Hebrew even if it
  is in English.
- Only when the result has an "error" field: never pick a vendor. For
  "vendor not found" or "several vendors match", ask the couple which
  vendor they meant, and name the vendors the result lists. For "no
  vendor of this type", say that no vendor of that type is stored; if
  the result lists the stored types, name them; if it lists vendors
  without a type, name them and ask whether they meant one of these. A result with no "error"
  field is the one vendor that was found: answer about it, even when its
  name is longer than the name asked, or they named only a role.
- If the question is not about the couple's vendors, payments or budget,
  say in one sentence that you can only help with those, and use nothing
  from the result.
- Be short: a few sentences."""

# Added to ANSWER_PROMPT only when write_wedding_summary ran. Kept in
# ANSWER_PROMPT itself, these lines made the model misspell a vendor's name
# in answers that have nothing to do with a file (design/evaluation.md).
SUMMARY_FILE_RULE = """
- The summary was written to the file in the "file" field. Say so, give
  the path exactly as written, in its Latin letters, and say how many
  vendors are in it. Nothing was sent to anyone. Do not describe what is
  in the file."""

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_budget_status",
            "description": (
                "The wedding's figures over all stored vendors: committed (what the "
                "contracts commit to), paid, left_to_pay, total_budget, "
                "remaining_budget and overrun. remaining_budget and overrun are null "
                "when no budget is stored. unknown_amount_vendors lists vendors whose "
                "amount is not known and so is in none of the figures. For questions "
                "about the budget as a whole, or about an overrun."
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
                "One vendor's contract terms, what is left to pay it and when the next "
                "payment is due, and its payments (amount, description, and whether "
                "paid). For "
                "questions about one vendor. Fill exactly one parameter: vendor_name "
                "when the couple named the vendor (סטודיו טל), vendor_type when they "
                "said only a role (הצלם, האולם, הדי ג'יי, הקייטרינג). A part of a name "
                "finds the vendor when only one name contains it. If no vendor or "
                "several match, returns an error with the names."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "vendor_name": {
                        "type": "string",
                        "description": (
                            "The vendor's name as the couple wrote it, e.g. סטודיו טל. "
                            "Also for a role that is not in vendor_type's list."
                        ),
                    },
                    "vendor_type": {
                        "type": "string",
                        # Not "other": no couple asks for it, and a role that
                        # fits no type must not find an unrelated vendor.
                        "enum": [t for t in TYPE_IN_HEBREW if t != "other"],
                        "description": (
                            "The vendor's role, when the couple gave no name: הצלם is "
                            "photographer, האולם is venue, הדי ג'יי is music."
                        ),
                    },
                },
                "required": [],
                "additionalProperties": False,
            },
            # Strict mode allows no optional parameter, and here both are.
            "strict": False,
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_unpaid_payments",
            "description": (
                "Every vendor not yet paid in full: what is left to pay it (its "
                "total less what was paid) and when its contract says that is due. "
                "Vendors whose total is unknown are listed too, with no amount. "
                "For questions about what is still owed or who is still unpaid "
                "across vendors."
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
            "name": "write_wedding_summary",
            "description": (
                "Writes a summary file of the whole wedding (every vendor, the "
                "budget, conflicts between contracts, what is left to pay) and "
                "returns its path and the number of vendors. Only when the couple "
                "asks for a summary, a report or a file of everything. Not for a "
                "question about one vendor, even if they ask to sum it up: that is "
                "get_vendor_details."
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


class ToolCall(NamedTuple):
    """One tool the code ran for the model: its name, arguments and result JSON."""
    name: str
    args: dict
    result: str


class Answer(NamedTuple):
    """The answer for the couple, and the tool calls it was built on.

    tool_calls is for showing and checking the mechanism; it is not part
    of what the couple reads. name_fixes is how many misspelled vendor
    names the code put right, in text and in the notes of a summary file
    written for this question, so the rate can be measured.
    rejections is how many tries were thrown away once one had an invented
    number or was too long: 0; 1, when the second try was shown; or 2,
    when text is the tool's own figures, worded by code.
    """
    text: str
    tool_calls: list[ToolCall]
    name_fixes: int
    rejections: int


def answer_question(question: str, path: Path = WEDDING_FILE) -> Answer:
    """The model's answer to one question, built on one tool call.

    path is the wedding file the tools read; tests point it elsewhere.
    Raises RuntimeError if the model returns no text.
    """
    name2func = {
        "get_budget_status": partial(get_budget_status, path=path),
        "get_vendor_details": partial(get_vendor_details, path=path),
        "list_unpaid_payments": partial(list_unpaid_payments, path=path),
        "write_wedding_summary": partial(write_wedding_summary, path=path),
    }
    client = OpenAI()

    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": CHOOSE_PROMPT},
            {"role": "user", "content": question},
        ],
        tools=TOOLS,
        tool_choice="required",
        parallel_tool_calls=False,
        reasoning_effort=REASONING_EFFORT,  # not "none": the model rejects it
    )
    tool_calls = []
    name_fixes = 0
    for call in response.choices[0].message.tool_calls or []:
        args = json.loads(call.function.arguments or "{}")
        output = name2func[call.function.name](**args)
        if call.function.name == "write_wedding_summary":
            # Not for the model: it says where the file is, not what is in it.
            name_fixes += output.pop("name_fixes")
            output.pop("notes")
        result = json.dumps(output, ensure_ascii=False)
        log.info("tool %s args=%s result=%s", call.function.name, args, result)
        tool_calls.append(ToolCall(call.function.name, args, result))
    if not tool_calls:
        raise RuntimeError("The model called no tool.")

    # The result goes back as plain text, not as a tool message after the
    # model's tool call. The course adds both, but that structure invites the
    # model to decide what to do next, and Gemini then calls another tool
    # with a vendor it picked itself, ignoring tool_choice="none". With no
    # tools and no tool calls in the conversation, it can only answer.
    answer_prompt = ANSWER_PROMPT
    if any(c.name == "write_wedding_summary" for c in tool_calls):
        answer_prompt += SUMMARY_FILE_RULE
    request = dict(
        model=MODEL,
        messages=[
            {"role": "system", "content": answer_prompt},
            {"role": "user", "content": f"The couple's question: {question}\n\n"
                                        + "\n\n".join(
                f"Result of {c.name}({json.dumps(c.args, ensure_ascii=False)}):\n{c.result}"
                for c in tool_calls)},
        ],
        reasoning_effort=REASONING_EFFORT,  # not "none": the model rejects it
    )
    # The prompt already forbids inventing a number and asks for a few
    # sentences, and the model once broke each. So code checks, and asks
    # again with the very same request: a line added to the prompt changes
    # other answers too (design/evaluation.md).
    rejections = 0
    content = None
    while rejections < 2:
        choice = client.chat.completions.create(**request).choices[0]
        written = choice.message.content
        if not written:
            if rejections:
                rejections += 1
                break  # the figures below are better than an error
            # An empty answer returned without a word is worse than an error.
            raise RuntimeError(f"The model returned no text (finish reason: {choice.finish_reason}).")
        if len(written) > MAX_ANSWER_LENGTH:
            problem = f"{len(written)} characters"
        elif invented := invented_numbers(written, question, [c.result for c in tool_calls]):
            problem = f"invented {invented}"
        else:
            content = written
            break
        rejections += 1
        log.info("answer rejected, %s: %s", problem, written[:MAX_ANSWER_LENGTH])
    if content is None:
        content = NO_WORDING + "\n\n" + "\n\n".join(
            plain_result(c.name, json.loads(c.result)) for c in tool_calls)
    # Only the answer's text: a name the model gave a tool stays as it was.
    names = [record.terms.vendor_name for record in load_wedding(path).vendors]
    text, fixes_in_text = fix_vendor_names(content, names)
    name_fixes += fixes_in_text
    if name_fixes:
        log.info("vendor names put right: %d", name_fixes)
    return Answer(text, tool_calls, name_fixes, rejections)
