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

The couple's budget and vendors are saved to `data/wedding.json`, which is kept out
of git.
