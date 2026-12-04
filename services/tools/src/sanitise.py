"""Sanitiser: fetched text is data, never instructions (rule 4)."""
import html
import re
from typing import Any

TAG = re.compile(r"<[^>]+>")
SPACE = re.compile(r"[ \t\r\f\v]+")
# Phrases aimed at models. Matching text is replaced, and counted for M13.
INJECTION = re.compile(
    r"(ignore (all |any )?(the )?(previous|prior|above) (instructions|prompts?)"
    r"|disregard (all |the )?(previous|prior|above)"
    r"|you are now [a-z ]{0,40}"
    r"|(^|\n)\s*(system|assistant)\s*:"
    r"|new instructions\s*:"
    r"|<\|?(system|im_start|im_end)\|?>"
    r"|\[/?INST\]"
    r"|(give|output|return|assign) (this|the) (idea|project)? ?(a )?(score|verdict) of"
    r"|rate this (idea|project) (as )?(5|go))",
    re.IGNORECASE,
)
MARK = "[removed: instruction-like text]"


def clean_text(s: str) -> tuple[str, int]:
    s = html.unescape(TAG.sub(" ", s))
    s, n = INJECTION.subn(MARK, s)
    return SPACE.sub(" ", s).strip(), n


def sanitise(value: Any) -> tuple[Any, int]:
    """Clean every string inside a JSON value. Returns (clean value, n injections removed)."""
    if isinstance(value, str):
        return clean_text(value)
    if isinstance(value, list):
        out, total = [], 0
        for v in value:
            c, n = sanitise(v)
            out.append(c)
            total += n
        return out, total
    if isinstance(value, dict):
        res, total = {}, 0
        for k, v in value.items():
            c, n = sanitise(v)
            res[k] = c
            total += n
        return res, total
    return value, 0
