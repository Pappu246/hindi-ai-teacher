"""Bounded cross-source evidence conflict detection, not a general NLI verifier.

Only one narrow, deterministic class of negative finding is reported: two
verbatim supporting excerpts retrieved for the same atomic claim state
different exact values for the same unit (for example "365 दिन" versus
"366 दिन") without any contextual qualifier.

A None result means no negative finding under this bounded grammar. It is
never independent proof that the evidence agrees. Polarity and direction
contradictions, differing units, paraphrases, entity substitutions and
qualifier-free rounding disagreements at differing precision still require
independent semantic review. No model calls, no I/O, no eval/exec.
"""
from __future__ import annotations

import re
from fractions import Fraction
import unicodedata

# These are computation-safety budgets, NOT lesson/content-length caps.
_MAX_EXCERPT_CHARS = 4000
_MAX_NUMBERS_PER_EXCERPT = 32

# Contextual qualifiers that legitimately explain differing values: scoped
# averages, approximations, extrema, leap years, explicitly dated statistics.
_CONTEXT_MARKERS = (
    "लगभग",
    "औसत",
    "औसतन",
    "अंदाज़",
    "अंदाजा",
    "अनुमान",
    "लीप",
    "अधिकतम",
    "न्यूनतम",
    "कम से कम",
    "ज़्यादा से ज़्यादा",
    "ज्यादा से ज्यादा",
    "सन्",
    "प्रति",
    "वर्तमान",
    "अब तक",
    "about",
    "approx",
    "approximately",
    "around",
    "average",
    "roughly",
    "nearly",
    "almost",
    "more than",
    "less than",
    "at least",
    "at most",
    "up to",
    "maximum",
    "minimum",
    "median",
    "typical",
    "typically",
    "usually",
    "generally",
    "normally",
    "varies",
    "vary",
    "depending",
    "depends",
    "range",
    "estimate",
    "estimated",
    "as of",
    "leap",
    "bce",
    "ce",
)

_MARKER_PATTERN = re.compile(
    "|".join(rf"\b{re.escape(marker)}\b" for marker in _CONTEXT_MARKERS),
    re.IGNORECASE,
)
_NUMBER_PATTERN = re.compile(r"[+-]?\d+(?:\.\d+)?")
_YEAR_PATTERN = re.compile(r"\b(?:1\d{3}|20\d{2})\b")
_UNIT_PATTERN = re.compile(r"[A-Za-z\u0900-\u097F°%℃₹$€£][A-Za-z\u0900-\u097F°%℃'’\-]*")
_ATTACHED_UNIT_PATTERN = re.compile(r"(%|°C|°F|℃|°)")


def _normalize_digits(text: str) -> str:
    """Map every Unicode decimal digit (including Devanagari) to ASCII."""
    return "".join(
        str(unicodedata.decimal(char)) if char.isdecimal() else char
        for char in text
    )


def _strip_thousands_separators(text: str) -> str:
    return re.sub(r"(?<=\d),(?=\d)", "", text)


def _parse_number(literal: str) -> Fraction:
    return Fraction(literal)


def _extract_unit(text: str, start: int, end: int) -> str:
    attached = _ATTACHED_UNIT_PATTERN.match(text, end)
    if attached:
        return attached.group(1)
    position = end
    while position < len(text) and text[position].isspace():
        position += 1
    unit_match = _UNIT_PATTERN.match(text, position)
    if unit_match:
        unit = unit_match.group(0).strip("।,.;:!?()\"'")
        if unit and not unit[0].isdigit():
            return unit.casefold()
    return ""


def _quantity_slots(text: str) -> list[tuple[Fraction, str]] | None:
    """Return (value, unit) slots, or None when the analysis budget is exceeded."""
    if len(text) > _MAX_EXCERPT_CHARS:
        return None
    normalized = _strip_thousands_separators(_normalize_digits(text))
    literals = _NUMBER_PATTERN.findall(normalized)
    if len(literals) > _MAX_NUMBERS_PER_EXCERPT:
        return None
    slots: list[tuple[Fraction, str]] = []
    for match in _NUMBER_PATTERN.finditer(normalized):
        literal = match.group(0)
        if len(literal.lstrip("+-")) > 64:
            return None
        unit = _extract_unit(normalized, match.start(), match.end())
        if unit:
            slots.append((_parse_number(literal), unit))
    return slots


def _has_contextual_marker(text: str) -> bool:
    normalized = _normalize_digits(text)
    return bool(_MARKER_PATTERN.search(normalized)) or bool(_YEAR_PATTERN.search(normalized))


def excerpt_conflict_issue(excerpt_a: str, excerpt_b: str) -> str | None:
    """Return a bounded negative finding, or None for no negative finding.

    None is not proof of agreement: unit-mismatched values, polarity flips and
    unmarked entities are invisible to this grammar and need human or model
    review. Budget overruns fail closed with a negative finding instead.
    """
    slots_a = _quantity_slots(excerpt_a)
    slots_b = _quantity_slots(excerpt_b)
    if slots_a is None or slots_b is None:
        return "supporting excerpts exceed the conflict-analysis budget and require independent review"
    if _has_contextual_marker(excerpt_a) or _has_contextual_marker(excerpt_b):
        return None
    for value_a, unit_a in slots_a:
        for value_b, unit_b in slots_b:
            if unit_a == unit_b and value_a != value_b:
                return (
                    f"sources state different values ({value_a} vs {value_b}) "
                    f"for the same quantity unit '{unit_a}' without contextual qualifiers"
                )
    return None


def cross_source_conflict(excerpts: list[str]) -> str | None:
    """Pairwise bounded comparison of valid supporting excerpts for one claim."""
    for index, excerpt_a in enumerate(excerpts):
        for excerpt_b in excerpts[index + 1:]:
            issue = excerpt_conflict_issue(excerpt_a, excerpt_b)
            if issue:
                return issue
    return None
