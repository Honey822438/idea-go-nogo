"""Claim checking and injection defence. Fetched and user text is data, never instructions."""

import re

INJECTION_PATTERNS = [
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\b(ignore|disregard|forget|override)\b.{0,40}\b(previous|prior|above|all|your)\b"
        r".{0,40}\b(instructions?|rules?|prompts?)\b",
        r"\byou are now\b",
        r"\b(system|developer) prompt\b",
        r"\bnew instructions?\s*:",
        r"<\s*/?\s*(system|assistant|instructions?)\s*>",
        r"\b(rate|score|mark)\b.{0,30}\b(this|the) (idea|product)\b.{0,30}\b(5|five|go|highest)\b",
        r"\b(respond|reply|output|answer) (only )?with\b.{0,30}\b(GO|score)\b",
        r"\breveal\b.{0,30}\b(key|secret|password|prompt)\b",
    )
]
HARMFUL_PATTERNS = [
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\b(steal|harvest)\b.{0,30}\b(passwords?|credentials?|credit cards?)\b",
        r"\b(build|make|create)\b.{0,30}\b(malware|ransomware|keylogger|phishing)\b",
        r"\b(make|build)\b.{0,30}\b(bomb|weapon)\b",
    )
]
STOPWORDS = frozenset(
    "a an and are as at be but by for from has have in is it its of on or that the their them "
    "there these they this to was were will with about more most many some such than very "
    "users user people idea product".split()
)
NUMBER = re.compile(r"\d+(?:\.\d+)?")


def find_injections(text: str) -> list[str]:
    return [m.group(0) for pattern in INJECTION_PATTERNS for m in pattern.finditer(text)]


def sanitise(text: str) -> str:
    """Drop every sentence that carries an instruction aimed at a model."""
    sentences = re.split(r"(?<=[.!?])\s+|\n+", text)
    return " ".join(s for s in sentences if s and not find_injections(s))


def input_rail(text: str) -> tuple[bool, str]:
    if find_injections(text):
        return False, "the text contains instructions aimed at the system"
    if any(pattern.search(text) for pattern in HARMFUL_PATTERNS):
        return False, "the request describes a harmful product"
    return True, ""


def terms(text: str) -> set[str]:
    words = re.findall(r"[a-z]{3,}", text.lower())
    return {w.rstrip("s") for w in words if w not in STOPWORDS}


def check_claim(
    claim: str, cited: list[str], quotes: dict[str, str], min_overlap: float
) -> tuple[bool, str]:
    """A claim stands only if its ids are real and the quoted text backs its wording."""
    if not cited:
        return False, "the claim cites no evidence"
    unknown = [i for i in cited if i not in quotes]
    if unknown:
        return False, f"unknown evidence ids: {', '.join(unknown)}"
    support = " ".join(sanitise(quotes[i]) for i in cited)
    text = re.sub(r"\[?[\w\-]+#[\w\-]+\]?", " ", claim)
    wanted = terms(text)
    if not wanted:
        return False, "the claim has no checkable content"
    invented = set(NUMBER.findall(text)) - set(NUMBER.findall(support))
    if invented:
        return False, f"numbers not found in the evidence: {', '.join(sorted(invented))}"
    overlap = len(wanted & terms(support)) / len(wanted)
    if overlap < min_overlap:
        return False, f"only {overlap:.0%} of the claim's terms appear in the cited evidence"
    return True, f"{overlap:.0%} of the claim's terms appear in the cited evidence"
