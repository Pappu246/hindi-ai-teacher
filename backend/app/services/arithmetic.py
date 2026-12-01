"""Bounded exact arithmetic rejection, not a general mathematical verifier.

Only whole claims consisting of numeric equalities are considered. A None
result means no negative finding, never independent proof of factual support.
Symbolic formulas, units, prose, approximations and derivations still require
independent validation. No eval/exec, calls, names or exponentiation are allowed.
"""
from __future__ import annotations

import ast
from fractions import Fraction
import re
import unicodedata


class ArithmeticReview(ValueError):
    pass


def _evaluate(source: str) -> Fraction:
    tree = ast.parse(source.strip(), mode='eval')
    if sum(1 for _ in ast.walk(tree)) > 128:
        raise ArithmeticReview('expression exceeds arithmetic validation budget')

    def visit(node: ast.AST) -> Fraction:
        if isinstance(node, ast.Expression):
            return visit(node.body)
        if isinstance(node, ast.Constant) and type(node.value) in {int, float}:
            literal = ast.get_source_segment(source.strip(), node)
            if literal is None or len(literal) > 64:
                raise ArithmeticReview('numeric literal exceeds arithmetic validation budget')
            value = Fraction(literal)
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            value = visit(node.operand) * (-1 if isinstance(node.op, ast.USub) else 1)
        elif isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)):
            left, right = visit(node.left), visit(node.right)
            if isinstance(node.op, ast.Add): value = left + right
            elif isinstance(node.op, ast.Sub): value = left - right
            elif isinstance(node.op, ast.Mult): value = left * right
            else: value = left / right
        else:
            raise ArithmeticReview('numeric operation requires independent validation')
        if value.numerator.bit_length() > 4096 or value.denominator.bit_length() > 4096:
            raise ArithmeticReview('result exceeds arithmetic validation budget')
        return value

    return visit(tree)


def numeric_equality_issue(text: str) -> str | None:
    text = text.strip()
    if text.startswith('<formula>') and text.endswith('</formula>'):
        text = text[len('<formula>'):-len('</formula>')].strip()
    text = text.rstrip('.!।').strip().replace('×', '*').replace('÷', '/').replace('−', '-')
    if '=' not in text or not re.fullmatch(r'[\d\s()+*/.=\-]+', text):
        return None
    # These are computation-safety budgets, NOT lesson/content-length caps.
    if len(text) > 512:
        return 'arithmetic expression requires independent validation (budget exceeded)'
    text = ''.join(str(unicodedata.decimal(c)) if c.isdecimal() else c for c in text)
    try:
        values = [_evaluate(side) for side in text.split('=')]
        if any(value != values[0] for value in values[1:]):
            return 'arithmetic equality is false under exact rational evaluation'
    except (ValueError, SyntaxError, ZeroDivisionError, RecursionError, OverflowError):
        return 'arithmetic equality is invalid or outside the independently checked grammar'
    return None
