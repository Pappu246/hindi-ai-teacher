"""Bounded claim-vs-excerpt numeric agreement, not a general entailment verifier.

For a "Supported" claim that states a specific quantity (a numeric value with
a unit), this checks that the same value appears in at least one verbatim
supporting excerpt. A quantity value present in the claim but absent from every
supporting excerpt is a negative finding: the excerpt does not actually back
that number, even if the model labeled the claim Supported.

This is deliberately narrow:
- Only quantity values that carry a unit are checked; unit-less numbers (which
  usually belong to equations or derivations) are left to the arithmetic guard.
- Compound equalities are left to numeric_equality_issue.
- A None result means no negative finding under this grammar, never proof that
  the excerpt entails the whole claim. No eval/exec, no model calls.
"""
from __future__ import annotations

import re
import unicodedata
from fractions import Fraction

# Computation-safety budgets, NOT lesson/content-length caps.
_MAX_TEXT_CHARS = 4000
_MAX_NUMBERS = 32

_NUMBER_PATTERN = re.compile(r"[+-]?\d+(?:\.\d+)?")
_UNIT_PATTERN = re.compile(r"[A-Za-zऀ-ॿ°%℃₹$€£][A-Za-zऀ-ॿ°%℃'’\-]*")

# Common Hindi particles/function words that are not measurement units; they
# prevent mislabeling e.g. "25 का" as a quantity with unit "का".
_UNIT_STOPWORDS = {
    "का", "की", "को", "में", "से", "पर", "तक", "पहले", "बाद",
    "है", "हे", "थे", "था", "होता", "रहता", "रहे", "गयी", "गया",
}


def _normalize_digits(text: str) -> str:
    return "".join(str(unicodedata.decimal(c)) if c.isdecimal() else c for c in text)


def _value_present(value: str, excerpt_normalized: str) -> bool:
    """True when the numeric value appears in the excerpt as a standalone number."""
    pattern = re.compile(r"(?<!\d)" + re.escape(value) + r"(?!\d)")
    return bool(pattern.search(excerpt_normalized))


def _claim_quantity_values(text: str) -> list[tuple[str, str]] | None:
    """Return (value_string, unit) slots for the claim, or None on budget overrun."""
    if len(text) > _MAX_TEXT_CHARS:
        return None
    normalized = _normalize_digits(text)
    literals = _NUMBER_PATTERN.findall(normalized)
    if len(literals) > _MAX_NUMBERS:
        return None
    slots: list[tuple[str, str]] = []
    for match in _NUMBER_PATTERN.finditer(normalized):
        literal = match.group(0)
        if len(literal.lstrip("+-")) > 64:
            return None
        tail = normalized[match.end():].lstrip()
        unit_match = _UNIT_PATTERN.match(tail)
        if unit_match:
            unit = unit_match.group(0).strip("।,.;:!?()\"'")
            if unit and not unit[0].isdigit() and unit.casefold() not in _UNIT_STOPWORDS:
                slots.append((literal, unit.casefold()))
    return slots


def numeric_claim_disagreement(claim_text: str, excerpt_texts: list[str]) -> str | None:
    """Return a negative finding, or None when no quantity is unbacked.

    None is not proof of entailment: unit-less numbers, paraphrases and
    derived values remain outside this grammar and need independent review.
    """
    slots = _claim_quantity_values(claim_text)
    if slots is None:
        return "claim quantity analysis exceeds budget and requires independent review"
    if not slots:
        return None
    normalized_excerpts = [_normalize_digits(text) for text in excerpt_texts]
    for value, unit in slots:
        if not any(_value_present(value, excerpt) for excerpt in normalized_excerpts):
            return (
                f"claim states quantity {value} {unit} but no supporting excerpt "
                f"contains that value"
            )
    return None
