"""Independent negative correctness gates; no provider or LLM verdict is trusted."""
from copy import deepcopy
import pytest
from app.services.pipeline import require_verified_narration, NeedsReview
from app.services.fact_checking import _apply_verdicts, ExtractedClaim, ClaimVerdict, CitationAssessment
from tests.test_dynamic_pipeline import verified


@pytest.mark.parametrize('equation', ['2 + 2 = 5.', '10 / 2 = 3', '(3 - 1) * 4 = 6',
                                     '0.1 + 0.2 = 0.4', '२ + २ = ५।', '1 / 0 = 1'])
def test_false_numeric_claim_blocked_even_with_cached_supported_verdict(equation):
    script = {'scenes': [{'scene_number': 1, 'narration': equation}]}
    with pytest.raises(NeedsReview, match='arithmetic'):
        require_verified_narration(script, verified(script))


@pytest.mark.parametrize('equation', ['2 + 2 = 4.', '10 / 2 = 5', '(3 - 1) * 4 = 8',
                                     '0.1 + 0.2 = 0.3', '२ + २ = ४।', '-2 * 3 = -6', '1/3 + 1/3 = 2/3'])
def test_exact_numeric_equalities_do_not_fail_negative_guard(equation):
    script = {'scenes': [{'scene_number': 1, 'narration': equation}]}
    require_verified_narration(script, verified(script))


def fact_result(text, assessments=None):
    return _apply_verdicts({'scenes': [{'scene_number': 1, 'narration': text, 'citation_ids': ['src']}]},
        [ExtractedClaim(claim_id='c1', scene_number=1, exact_text=text)],
        [ClaimVerdict(claim_id='c1', status='Supported', reason='Controlled wrong verdict',
                      citation_assessments=assessments or [CitationAssessment(source_id='src', supports_claim=True, evidence_excerpt=text)])],
        {'src': {'title': 'Fixture', 'url': 'https://example.edu', 'publisher': 'Fixture', 'evidence': text}})


def test_false_arithmetic_in_retrieved_source_still_cannot_pass():
    assert fact_result('2 + 2 = 5.') .status != 'passed'


def test_duplicate_opposing_source_assessments_fail_closed():
    text = 'Ice melts when heated.'
    assessments = [CitationAssessment(source_id='src', supports_claim=value, evidence_excerpt=text)
                   for value in [True, False]]
    result = fact_result(text, assessments)
    assert result.status != 'passed'
    assert result.claims[0]['status'] != 'Supported'


@pytest.mark.parametrize('text', ['F = m * a', 'x + 2 = 5', '2 ** 1000000000 = 1',
                                 '__import__("os").system("false") = 0'])
def test_numeric_guard_never_executes_or_claims_to_prove_symbolic_math(text):
    from app.services.arithmetic import numeric_equality_issue
    # None means "not checked", NOT "verified". Resource-unsafe numeric math
    # may instead return a review issue. Symbolic/prose math remains unresolved.
    result = numeric_equality_issue(text)
    assert result is None or isinstance(result, str)


def test_unsupported_numeric_syntax_requires_review_without_expensive_evaluation():
    from app.services.arithmetic import numeric_equality_issue
    assert numeric_equality_issue('2 ** 1000000000 = 1')
    assert numeric_equality_issue('9' * 600 + ' = 1')


def test_redis_default_publication_is_loopback_only():
    from pathlib import Path
    compose = (Path(__file__).resolve().parents[2] / 'docker-compose.yml').read_text(encoding="utf-8")
    assert '"127.0.0.1:${REDIS_PORT:-6379}:6379"' in compose
    assert '"${REDIS_PORT:-6379}:6379"' not in compose
