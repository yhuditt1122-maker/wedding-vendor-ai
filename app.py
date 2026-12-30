"""The web page: the budget, a free question, and the summary file.

Run from the project root:  python app.py  (which python: see README.md)

It only calls the existing code. Entering a contract is not here: the chat
about a missing total is built on terminal input (source/main.py). The page
is served to this computer only, and keeps nothing between visitors.
"""

import json
import os
import sys
from pathlib import Path

# Gradio reports usage to its makers unless told not to, before the import.
os.environ["GRADIO_ANALYTICS_ENABLED"] = "False"

import gradio as gr
from openai import OpenAIError

from source.assistant import answer_question
from source.budget_engine import budget_status
from source.budget_tools import write_wedding_summary
from source.display import shekels
from source.storage import WEDDING_FILE, load_wedding

NOTES_HEADING = "שימו לב"  # as source/summary.py writes it

NO_CONTRACTS_HERE = (
    "הזנת חוזה חדש אינה זמינה בממשק הזה ומתבצעת מהקוד, "
    "כי השיחה על סכום חסר בנויה על קלט טרמינל."
)

CSS = """
.gradio-container { direction: rtl; }
.tool-line { direction: ltr; text-align: left; opacity: 0.7; }
.tool-line p { font-size: 0.8em; font-family: monospace; }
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
                     + " (לא נכללים בהתחייבויות, בנשאר לשלם וביתרה)")
    return "\n".join(lines)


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
    line = " ".join(calls) + f" | name fixes: {answer.name_fixes}"
    print(line)
    return answer.text, f"`{line}`"


def create_summary() -> str:
    """Write the summary file; show its path and the notes in it."""
    try:
        result = write_wedding_summary(WEDDING_FILE)
        text = Path(result["file"]).read_text(encoding="utf-8")
    except OSError as error:
        print(f"No summary: {error}")
        return "לא הצלחנו לכתוב את קובץ הסיכום. אם הוא פתוח בתוכנה אחרת, סגרו אותו ונסו שוב."
    print(f"[tool] write_wedding_summary() -> {result}")
    # The tool returns the path, not the notes: they are the first section.
    notes = text.split(f"\n{NOTES_HEADING}\n", 1)[1].split("\n\n", 1)[0].split("\n", 1)[1]
    return (f"**הסיכום נכתב לקובץ:** `{result['file']}`\n\n"
            f"**ספקים בסיכום:** {result['vendor_count']}\n\n"
            f"**הערות:**\n\n{notes}")


with gr.Blocks(title="ספקי החתונה", analytics_enabled=False) as page:
    gr.Markdown("# ספקי החתונה", rtl=True)

    gr.Markdown("## תמונת התקציב", rtl=True)
    budget = gr.Markdown(rtl=True)
    page.load(budget_text, outputs=budget)

    gr.Markdown("## שאלה על הספקים והתקציב", rtl=True)
    question_box = gr.Textbox(label="השאלה שלכם", placeholder="כמה נשאר לנו לשלם לצלם?", rtl=True)
    ask_button = gr.Button("שאל", variant="primary")
    answer_text = gr.Markdown(rtl=True)
    tool_line = gr.Markdown(elem_classes="tool-line")
    gr.on([ask_button.click, question_box.submit], ask, question_box, [answer_text, tool_line])

    gr.Markdown("## קובץ סיכום", rtl=True)
    summary_button = gr.Button("צור סיכום")
    summary_text = gr.Markdown(rtl=True)
    summary_button.click(create_summary, outputs=summary_text)

    gr.Markdown(f"---\n{NO_CONTRACTS_HERE}", rtl=True)


if __name__ == "__main__":
    # The printed tool lines have Hebrew, which a redirected output may not take.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    # This computer only: the page shows the couple's data and has no login.
    # No run history: Gradio would keep the questions and answers in the browser.
    page.launch(server_name="127.0.0.1", share=False, run_history=False, css=CSS, footer_links=[])
