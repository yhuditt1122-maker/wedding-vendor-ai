# wedding-vendor-ai

Helps a wedding couple keep track of their vendor contracts and budget.
The design is in `design/`, the code in `source/`.

## Running it

On this computer the project's Python is the one that comes with Thonny:
`C:\Users\user\AppData\Local\Programs\Thonny\python.exe` (Python 3.10).
It already has the packages in `requirements.txt`. The `python` on the
PATH is only the Microsoft Store stub, and `py` is not installed.

The simplest way: open `run.py` in Thonny and press F5. Or, from the
project root:

    "C:\Users\user\AppData\Local\Programs\Thonny\python.exe" -m source.main

There is also a web page, with the budget, a box for a contract, a box for
a free question and a button that writes the summary file:

    "C:\Users\user\AppData\Local\Programs\Thonny\python.exe" app.py

It prints an address, usually http://127.0.0.1:7860, to open in a browser
on this computer; Ctrl+C stops it. The total budget can be set only
from the terminal.

If installing the packages fails with CERTIFICATE_VERIFY_FAILED, have pip
use the certificates Windows trusts:

    "C:\Users\user\AppData\Local\Programs\Thonny\python.exe" -m pip install --use-feature=truststore -r requirements.txt

The couple's budget and vendors are saved to `data/wedding.json`, which is kept out
of git.
