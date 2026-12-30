"""Put right a misspelled vendor name in what the model wrote: an answer, or
a note in the summary file. Ordinary code, no AI.

The model sometimes writes "סודיו טל" for "סטודיו טל". This treats the
symptom, not the cause, and only for vendor names: they are the only
words with a stored original to compare with (see design/evaluation.md,
"Misspelled vendor names are put right in code").
"""

import re

# A shorter word is one letter away from too many real ones: "של" from "טל".
MIN_LETTERS = 4

# Letters Hebrew joins to the front of a word: "לסטודיו טל" is no mistake.
PREFIXES = "ובהלמשכ"

PUNCTUATION = ".,:;!?()[]*\"'-–"


def one_letter_apart(a: str, b: str) -> bool:
    """Whether one letter added, dropped or replaced turns a into b."""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    if len(a) > len(b):
        a, b = b, a
    i = 0
    while i < len(a) and a[i] == b[i]:
        i += 1
    return a[i:] == b[i + 1:] or (len(a) == len(b) and a[i + 1:] == b[i + 1:])


def _has_prefix(word: str, stored: str) -> bool:
    """Whether word is the stored word with a joined letter, not a mistake.

    "ל" and "ה" merge: "לדקל" is a right way to write "ל" + "הדקל".
    """
    if word[:1] not in tuple(PREFIXES):
        return False
    return word[1:] == stored or (stored.startswith("ה") and word[1:] == stored[1:])


def _is_misspelling(words: list[str], name: list[str]) -> bool:
    """Whether words are the name with one letter wrong in one long word."""
    different = [(w, n) for w, n in zip(words, name) if w != n]
    if len(words) != len(name) or len(different) != 1:
        return False
    word, stored = different[0]
    return (sum(c.isalpha() for c in stored) >= MIN_LETTERS
            and one_letter_apart(word, stored)
            and not _has_prefix(word, stored))


def fix_vendor_names(text: str, names: list[str]) -> tuple[str, int]:
    """The text with misspelled vendor names put right, and how many were.

    A whole name is compared, never a part of it: every word must be the
    stored one except a single word that is one letter away. Words that are
    a stored name themselves are left alone, and so is a misspelling that
    fits two stored names.
    """
    stored = {" ".join(name.split()): name.split() for name in names if name and name.strip()}
    tokens = list(re.finditer(r"\S+", text))
    fixes = []
    end_of_last = 0
    for i, token in enumerate(tokens):
        if token.start() < end_of_last:
            continue
        for length in sorted({len(words) for words in stored.values()}, reverse=True):
            if i + length > len(tokens):
                continue
            start, end = token.start(), tokens[i + length - 1].end()
            while start < end and text[start] in PUNCTUATION:
                start += 1
            while end > start and text[end - 1] in PUNCTUATION:
                end -= 1
            words = text[start:end].split()
            if " ".join(words) in stored:
                break
            fits = [name for name, name_words in stored.items() if _is_misspelling(words, name_words)]
            if len(fits) == 1:
                fixes.append((start, end, fits[0]))
                end_of_last = end
                break
    for start, end, name in reversed(fixes):
        text = text[:start] + name + text[end:]
    return text, len(fixes)
