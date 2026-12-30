"""The web page: the budget, entering a contract, a free question and the
summary file.

Run from the project root:  python app.py  (which python: see README.md)

It only calls the existing code. The chat about a missing total is the one
the terminal runs (contract_parser.AmountChat), taken one step for each
click: nothing here waits for the couple inside a function. What is known
between the clicks is a Draft, kept by Gradio for each visitor apart.

The page is served to this computer only. The steps are tested without a
browser in source/evaluate_app.py.
"""

import copy
import dataclasses
import json
import os
import sys
from dataclasses import dataclass
from typing import Optional

# Gradio reports usage to its makers unless told not to, before the import.
os.environ["GRADIO_ANALYTICS_ENABLED"] = "False"

import gradio as gr
from openai import OpenAIError

from source.assistant import answer_question
from source.budget_engine import budget_status, contract_commitment
from source.budget_tools import write_wedding_summary
from source.conflicts import find_conflicts
from source.contract_parser import AmountChat, extract_contract_terms
from source.display import TYPE_IN_HEBREW, next_due, shekels
from source.models import ContractTerms
from source.storage import WEDDING_FILE, load_wedding, set_total_budget, similar_vendor_name, upsert_vendor
from source.summary import build_summary, conflict_line, summary_text

CSS = """
.gradio-container { direction: rtl; }
.small-line { direction: ltr; text-align: left; opacity: 0.7; }
.small-line p { font-size: 0.8em; font-family: monospace; }
.summary h1 { font-size: 1.2em; }
/* The title of the file: the lines of stars around it are drawn as rules. */
.summary hr:first-child + p { font-size: 1.6em; font-weight: bold; text-align: center; }
.asks { border: 2px solid #f97316; border-radius: 8px; padding: 12px; }
.conflicts { border: 2px solid #dc2626; border-radius: 8px; padding: 12px; background: #dc26261a; }
/* Gradio puts the class on two nested elements. */
.conflicts .conflicts { border: 0; padding: 0; background: none; }
.total, .total * { direction: rtl; text-align: right; }
"""


def budget_text() -> str:
    """The stored wedding's figures, read again on every visit."""
    wedding = load_wedding(WEDDING_FILE)
    status = budget_status(wedding.vendors, wedding.total_budget)
    lines = [
        f"- **תקציב:** {shekels(status.total_budget) or 'לא הוזן'}",
        f"- **התחייבויות לספקים:** {shekels(status.committed)}",
        f"- **שולם:** {shekels(status.paid)}",
        f"- **נשאר לשלם:** {shekels(status.left_to_pay)}",
    ]
    if status.overrun:
        lines.append(f"- **חריגה מהתקציב:** {shekels(status.overrun)}")
    elif status.remaining_budget is not None:
        lines.append(f"- **יתרה בתקציב:** {shekels(status.remaining_budget)}")
    if status.unknown_amount_vendors:
        lines.append("- **ספקים שהסכום שלהם לא ידוע:** " + ", ".join(status.unknown_amount_vendors)
                     + " (לא נכללים בהתחייבויות, בנשאר לשלם וביתרה)."
                     + " מה ששולם להם כן נכלל בשולם.")
    return "\n".join(lines)


def stored_budget() -> Optional[float]:
    """The total budget for its box; None, an empty box, if none was set."""
    return load_wedding(WEDDING_FILE).total_budget


def save_budget(total: Optional[float]) -> str:
    """Store the total budget and return what to tell the couple.

    An empty box or an amount that is not positive changes nothing.
    """
    if total is None or total <= 0:
        return "כתבו תקציב גדול מאפס. התקציב השמור לא השתנה."
    try:
        set_total_budget(total, WEDDING_FILE)
    except OSError as error:
        print(f"Budget not saved: {error}")
        return "לא הצלחנו לשמור את התקציב. אפשר לנסות שוב."
    return f"התקציב נשמר: {shekels(total)}."


# --- Entering a contract, one step for each click --------------------------


@dataclass
class Draft:
    """A contract that was extracted and not saved yet.

    question is what the couple is being asked about the total, or None.
    similar is the stored vendor they are being asked about, and
    asked_name the name it was asked for.
    """

    contract: ContractTerms
    chat: Optional[AmountChat] = None
    question: Optional[str] = None
    message: str = ""
    similar: Optional[str] = None
    asked_name: Optional[str] = None


@dataclass
class SaveStep:
    """What a click on save led to. draft is None once the vendor is saved."""

    draft: Optional[Draft]
    message: str
    conflicts: list[str] = dataclasses.field(default_factory=list)


def start_draft(contract_text: str) -> Draft:
    """Extract the terms; if they give no amount, open the chat about it.

    Raises ValueError or OpenAIError if the terms could not be extracted.
    """
    contract = extract_contract_terms(contract_text)
    draft = Draft(contract)
    if contract_commitment(contract) is not None:
        return draft
    chat = AmountChat(contract, contract_text)
    try:
        draft.question = chat.first_step().question
        draft.chat = chat
    except (ValueError, OpenAIError) as error:
        print(f"No question: {error}")
        draft.message = "אין בחוזה סכום, ולא הצלחנו לפתוח את השיחה עליו. אפשר לכתוב את הסכום בתיבה."
    return draft


def reply_step(draft: Draft, reply: str) -> Draft:
    """Give the chat the couple's reply: another question, or its end."""
    if draft.question is None:
        return draft
    # A copy, so that after a failed call the same reply can be sent again.
    chat = copy.deepcopy(draft.chat)
    try:
        step = chat.next_step(reply)
    except (ValueError, OpenAIError) as error:
        print(f"No reply from the model: {error}")
        return dataclasses.replace(draft, message="משהו השתבש. אפשר לשלוח את התשובה שוב.")
    if step.status == "question":
        return dataclasses.replace(draft, chat=chat, question=step.question, message="")
    if step.status == "unknown":
        return dataclasses.replace(draft, chat=None, question=None,
                                   message="הסכום נשאר לא ידוע. אפשר לשמור את הספק גם כך.")
    contract = dataclasses.replace(draft.contract, total_amount=step.total_amount,
                                   total_amount_source="couple")
    return dataclasses.replace(draft, contract=contract, chat=None, question=None,
                               message=f"רשמנו {shekels(step.total_amount)}, לפי מה שמסרתם. הסכום לא מופיע בחוזה.")


def edited_terms(draft: Draft, name: Optional[str], total: Optional[float]) -> ContractTerms:
    """The terms with what the couple changed in the two boxes.

    A total they changed is theirs, not the contract's.
    """
    terms = dataclasses.replace(draft.contract, vendor_name=(name or "").strip())
    if total != terms.total_amount:
        terms.total_amount = total
        terms.total_amount_source = None if total is None else "couple"
    return terms


def save_step(
    draft: Optional[Draft],
    name: Optional[str],
    total: Optional[float],
    same_vendor: Optional[bool] = None,
) -> SaveStep:
    """Save the vendor, or first ask whether it is a similar stored one.

    same_vendor is the couple's answer to that question, None before it was
    asked. It counts only for the name it was asked about: if they changed
    the name since, it is checked again. Two vendors are merged only on a yes.
    """
    if draft is None:
        return SaveStep(None, "אין חוזה לשמור. הדביקו חוזה וחלצו את התנאים.")
    terms = edited_terms(draft, name, total)
    if not terms.vendor_name:
        return SaveStep(draft, "צריך שם ספק כדי לשמור.")
    if total is not None and total < 0:
        return SaveStep(draft, "הסכום לא יכול להיות שלילי.")
    try:
        if same_vendor is None or terms.vendor_name != draft.asked_name:
            same_vendor = False
            similar = similar_vendor_name(load_wedding(WEDDING_FILE), terms.vendor_name)
            if similar is not None:
                return SaveStep(dataclasses.replace(draft, similar=similar, asked_name=terms.vendor_name), "")
        record = upsert_vendor(
            terms, WEDDING_FILE,
            confirm_same_vendor=lambda stored_name: same_vendor and stored_name == draft.similar,
        )
        vendors = load_wedding(WEDDING_FILE).vendors
    except OSError as error:
        print(f"Not saved: {error}")
        return SaveStep(draft, "לא הצלחנו לשמור. אפשר לנסות שוב.")
    amount = shekels(contract_commitment(record.terms)) or "לא ידוע"
    return SaveStep(None, f"**{record.terms.vendor_name}** נשמר. סכום כולל: {amount}.",
                    [conflict_line(conflict) for conflict in find_conflicts(vendors)])


def terms_text(contract: ContractTerms) -> str:
    """The extracted terms that are only for reading."""
    def shown(value):
        return "לא צוין" if value is None else value

    lines = [
        f"- **סוג:** {TYPE_IN_HEBREW.get(contract.vendor_type, 'לא ידוע')}",
        f"- **מחיר לאורח:** {shown(shekels(contract.price_per_guest))}",
        f"- **מינימום אורחים:** {shown(contract.minimum_guests)}",
        f"- **קיבולת:** {shown(contract.capacity)}",
        f"- **כבר שולם:** {shown(shekels(contract.paid_amount))}",
        f"- **מועד התשלום הבא:** {shown(next_due(contract))}",
        f"- **מספר אורחים סופי, ימים לפני האירוע:** {shown(contract.final_count_days_before)}",
        f"- **מדיניות ביטול (תקציר):** {shown(contract.cancellation_policy)}",
    ]
    if contract.total_amount is None and contract_commitment(contract) is not None:
        lines.insert(0, f"- **סכום לפי המחיר לאורח והמינימום:** {shekels(contract_commitment(contract))}")
    return "\n".join(lines)


# --- The rest of the page --------------------------------------------------


def ask(question: str) -> tuple[str, str]:
    """The answer, and the line that shows which tool it was built on."""
    question = question.strip()
    if not question:
        return "כתבו שאלה ואז לחצו על \"שאל\".", ""
    try:
        answer = answer_question(question, WEDDING_FILE)
    except (RuntimeError, OpenAIError) as error:
        print(f"No answer: {error}")
        return "לא הצלחנו לקבל תשובה הפעם. אפשר לנסות שוב.", f"`{type(error).__name__}`"
    # As in main.py, the tool line shows the mechanism; it is not part of
    # the answer to the couple.
    calls = [f"[tool] {call.name}({json.dumps(call.args, ensure_ascii=False)})"
             for call in answer.tool_calls]
    line = (" ".join(calls) + f" | name fixes: {answer.name_fixes}"
            f" | number rejections: {answer.number_rejections}")
    print(line)
    return answer.text, f"`{line}`"


def create_summary() -> tuple:
    """Write the summary file and show it: its text, a button to download
    it, and its path."""
    try:
        result = write_wedding_summary(WEDDING_FILE)
    except OSError as error:
        print(f"No summary: {error}")
        message = "לא הצלחנו לכתוב את קובץ הסיכום. אם הוא פתוח בתוכנה אחרת, סגרו אותו ונסו שוב."
        return message, gr.DownloadButton(visible=False), ""
    print(f"[tool] write_wedding_summary() | name fixes: {result['name_fixes']}")
    # The same text as in the file, with the notes in the same place.
    text = summary_text(build_summary(load_wedding(WEDDING_FILE)), result["notes"])
    return (text, gr.DownloadButton(value=result["file"], visible=True), f"`{result['file']}`")


# Gradio serves a download from a copy in the temporary folder. The copies are
# deleted after an hour, and when the page closes; a killed process leaves its last.
with gr.Blocks(title="ספקי החתונה", analytics_enabled=False, delete_cache=(600, 3600)) as page:
    gr.Markdown("# ספקי החתונה", rtl=True)

    gr.Markdown("## תמונת התקציב", rtl=True)
    budget = gr.Markdown(rtl=True)
    budget_box = gr.Number(label="תקציב כולל בש\"ח", elem_classes="total")
    budget_button = gr.Button("שמור תקציב")
    budget_message = gr.Markdown(rtl=True)
    page.load(lambda: (budget_text(), stored_budget()), outputs=[budget, budget_box])
    gr.on([budget_button.click, budget_box.submit],
          lambda total: (save_budget(total), budget_text()), budget_box, [budget_message, budget])

    gr.Markdown("## הוספת חוזה", rtl=True)
    draft_state = gr.State(None)
    contract_box = gr.Textbox(label="טקסט החוזה", placeholder="הדביקו כאן את החוזה", lines=6, rtl=True)
    extract_button = gr.Button("חלץ תנאים", variant="primary")
    contract_message = gr.Markdown(rtl=True)
    with gr.Column(visible=False) as draft_panel:
        name_box = gr.Textbox(label="שם הספק", rtl=True)
        total_box = gr.Number(label="סכום כולל בש\"ח (ריק אם לא ידוע)", elem_classes="total")
        terms_shown = gr.Markdown(rtl=True)
        with gr.Column(visible=False, elem_classes="asks") as chat_panel:
            chat_question = gr.Markdown(rtl=True)
            reply_box = gr.Textbox(label="התשובה שלכם", placeholder="אפשר להשאיר ריק אם לא יודעים", rtl=True)
            reply_button = gr.Button("שלח תשובה")
        chat_message = gr.Markdown(rtl=True)
        save_button = gr.Button("שמור ספק", variant="primary")
        with gr.Column(visible=False, elem_classes="asks") as same_panel:
            same_question = gr.Markdown(rtl=True)
            with gr.Row():
                yes_button = gr.Button("כן")
                no_button = gr.Button("לא")
    save_message = gr.Markdown(rtl=True)
    conflicts_shown = gr.Markdown(rtl=True, visible=False, elem_classes="conflicts")

    def show_chat(draft: Draft) -> dict:
        return {
            draft_state: draft,
            chat_panel: gr.Column(visible=draft.question is not None),
            chat_question: f"**{draft.question}**" if draft.question else "",
            chat_message: draft.message,
        }

    def on_extract(contract_text: str) -> dict:
        nothing = {draft_state: None, draft_panel: gr.Column(visible=False), save_message: "",
                   conflicts_shown: gr.Markdown(visible=False)}
        if not contract_text.strip():
            return {**nothing, contract_message: "הדביקו חוזה ואז לחצו על \"חלץ תנאים\"."}
        try:
            draft = start_draft(contract_text)
        except (ValueError, OpenAIError) as error:
            print(f"No terms: {error}")
            return {**nothing, contract_message: "לא הצלחנו לחלץ את התנאים. אפשר לנסות שוב."}
        return {**nothing, **show_chat(draft), contract_message: "",
                draft_panel: gr.Column(visible=True), same_panel: gr.Column(visible=False),
                name_box: draft.contract.vendor_name or "", total_box: draft.contract.total_amount,
                terms_shown: terms_text(draft.contract), reply_box: ""}

    def on_reply(draft: Optional[Draft], reply: str) -> dict:
        if draft is None:
            return {chat_message: ""}
        after = reply_step(draft, reply)
        shown = show_chat(after)
        if after.chat is not draft.chat:  # the reply was taken
            shown[reply_box] = ""
        if after.contract is not draft.contract:  # the chat gave a total
            shown[total_box] = after.contract.total_amount
        return shown

    def on_save(draft: Optional[Draft], name: str, total: Optional[float],
                same_vendor: Optional[bool] = None) -> dict:
        step = save_step(draft, name, total, same_vendor)
        asks = step.draft is not None and not step.message
        shown = {draft_state: step.draft, save_message: step.message,
                 same_panel: gr.Column(visible=asks)}
        if asks:
            shown[same_question] = f"**נראה שזה אותו ספק כמו \"{step.draft.similar}\". זה אותו ספק?**"
        if step.draft is None and draft is not None:  # saved
            shown[draft_panel] = gr.Column(visible=False)
            shown[contract_box] = ""
            shown[budget] = budget_text()
            shown[conflicts_shown] = gr.Markdown(
                "### שימו לב: התנגשות בין חוזים\n" + "\n".join(step.conflicts),
                visible=bool(step.conflicts))
        return shown

    draft_outputs = [draft_state, contract_message, draft_panel, name_box, total_box, terms_shown,
                     chat_panel, chat_question, chat_message, reply_box, same_panel, save_message,
                     conflicts_shown]
    extract_button.click(on_extract, contract_box, draft_outputs)
    gr.on([reply_button.click, reply_box.submit], on_reply, [draft_state, reply_box],
          [draft_state, chat_panel, chat_question, chat_message, reply_box, total_box])
    save_outputs = [draft_state, save_message, same_panel, same_question, draft_panel, contract_box,
                    budget, conflicts_shown]
    boxes = [draft_state, name_box, total_box]
    save_button.click(on_save, boxes, save_outputs)
    yes_button.click(lambda *values: on_save(*values, True), boxes, save_outputs)
    no_button.click(lambda *values: on_save(*values, False), boxes, save_outputs)

    gr.Markdown("## שאלה על הספקים והתקציב", rtl=True)
    question_box = gr.Textbox(label="השאלה שלכם", placeholder="כמה נשאר לנו לשלם לצלם?", rtl=True)
    ask_button = gr.Button("שאל", variant="primary")
    answer_text = gr.Markdown(rtl=True)
    tool_line = gr.Markdown(elem_classes="small-line")
    gr.on([ask_button.click, question_box.submit], ask, question_box, [answer_text, tool_line])

    gr.Markdown("## קובץ סיכום", rtl=True)
    summary_button = gr.Button("צור סיכום")
    download_button = gr.DownloadButton("הורד את הסיכום", visible=False)
    # The file is plain text, and its headings and lists are also Markdown.
    summary_shown = gr.Markdown(rtl=True, line_breaks=True, elem_classes="summary")
    path_line = gr.Markdown(elem_classes="small-line")
    summary_button.click(create_summary,
                         outputs=[summary_shown, download_button, path_line])


if __name__ == "__main__":
    # The printed tool lines have Hebrew, which a redirected output may not take.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    # This computer only: the page shows the couple's data and has no login.
    # No run history: Gradio would keep the questions and answers in the browser.
    page.launch(server_name="127.0.0.1", share=False, run_history=False, css=CSS, footer_links=[])
