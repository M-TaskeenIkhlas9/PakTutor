"""
Read a question written in Urdu using Latin letters.

Most students here type Urdu that way — "newton ka teeno laws ko smjhao" — and the
embedding model has never seen it. It knows Urdu script and it knows English, but
"smjhao" and "teeno" are nothing to it, so the search falls back to whatever English
words happen to be in the sentence and the wrong pages come back.

The fix is not translation. It is enough to append the English sense of the words we
recognise, so the search sees "explain three laws" alongside what the student wrote.
The student's own wording is never changed.
"""

from __future__ import annotations

import re
from typing import Dict, List

# Question words and instructions.
_ASKING: Dict[str, str] = {
    "samjhao": "explain", "smjhao": "explain", "samjhaao": "explain",
    "samjhayen": "explain", "samjhaen": "explain", "samjhaiye": "explain",
    "samjha": "explain", "tashreeh": "explain", "wazahat": "explain", "wazaahat": "explain",
    "batao": "tell", "btao": "tell", "bataye": "tell", "batayen": "tell", "bta": "tell",
    "likho": "write", "likhen": "write", "likhiye": "write",
    "hal": "solve", "karo": "do", "kro": "do",
    "tareef": "definition", "matlab": "meaning", "mtlb": "meaning",
    "farq": "difference", "fark": "difference",
    "misal": "example", "misaal": "example", "misalain": "examples",
    "kya": "what", "kia": "what", "kaise": "how", "kese": "how", "kaisay": "how",
    "kyun": "why", "kyu": "why", "kion": "why", "kab": "when", "kahan": "where",
    "konsa": "which", "kaunsa": "which",
}

# Counting words, which carry real meaning in a question like "teeno laws".
_NUMBERS: Dict[str, str] = {
    "aik": "one", "ek": "one", "do": "two", "dono": "both", "teen": "three",
    "teeno": "three", "tino": "three", "char": "four", "chaar": "four",
    "panch": "five", "paanch": "five",
}

# The subject vocabulary a matric student is most likely to type in Roman Urdu.
_SUBJECT: Dict[str, str] = {
    "qanoon": "law", "qanun": "law", "qawaneen": "laws", "qanoons": "laws",
    "harkat": "motion", "raftaar": "speed", "raftar": "speed", "taizi": "acceleration",
    "quwat": "force", "quwwat": "force", "taqat": "force", "zor": "force",
    "kaam": "work", "tawanai": "energy", "toanai": "energy", "tawanaai": "energy",
    "wazan": "weight", "kamiyat": "mass", "kamiat": "mass",
    "kashish": "gravity", "sakoon": "rest", "tawazun": "equilibrium",
    "garmi": "heat", "hararat": "temperature", "roshni": "light", "awaz": "sound",
    "bijli": "electricity", "magnet": "magnet", "lehar": "wave", "lehrain": "waves",
    "dabao": "pressure", "kasafat": "density", "hajam": "volume",
    "khaliya": "cell", "khalia": "cell", "saans": "respiration", "nizam": "system",
    "khoon": "blood", "dil": "heart", "pattay": "leaves", "jarr": "root",
    "tezabi": "acidic", "namak": "salt", "kimiyai": "chemical", "tabdeeli": "change",
    "amal": "reaction", "unsar": "element", "murakkab": "compound",
    "adad": "number", "zarb": "multiply", "taqseem": "divide", "jama": "add",
    "muthallas": "triangle", "daira": "circle", "zawiya": "angle",
}

_GLOSSARY = {**_ASKING, **_NUMBERS, **_SUBJECT}

_WORD = re.compile(r"[a-z]+")


# What it does: Says whether a question looks like Urdu written in Latin letters.
# Parameters: question (str) - what the student typed.
# Returns: bool - True when enough Roman Urdu words are present to act on.
def looks_roman_urdu(question: str) -> bool:
    words = _WORD.findall((question or "").lower())
    if not words:
        return False
    hits = sum(1 for word in words if word in _GLOSSARY)
    # One stray match is a coincidence; two mean the student is writing Urdu.
    return hits >= 2 or (hits == 1 and len(words) <= 4)


# What it does: Adds the English sense of the Roman Urdu words in a question.
# Parameters: question (str) - what the student typed.
# Returns: str - the question with an English gloss appended, or unchanged.
def expand(question: str) -> str:
    if not question or not looks_roman_urdu(question):
        return question
    seen: List[str] = []
    for word in _WORD.findall(question.lower()):
        english = _GLOSSARY.get(word)
        if english and english not in seen:
            seen.append(english)
    return f"{question} {' '.join(seen)}" if seen else question
