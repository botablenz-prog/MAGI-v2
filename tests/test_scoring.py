"""
tests/test_scoring.py

Unit tests for DisagreementScorer.
"""

import pytest
from magi.core.scoring import DisagreementScorer
from magi.output.schemas import AgentResponse


def make_response(name: str, answer: str, parse_success: bool = True) -> AgentResponse:
    return AgentResponse(
        agent_name=name,
        model="test/model",
        role="tester",
        answer=answer,
        raw_text=answer,
        parse_success=parse_success,
    )


class TestStringDistance:
    def test_identical_answers_score_zero(self):
        responses = [
            make_response("A", "The answer is yes."),
            make_response("B", "The answer is yes."),
            make_response("C", "The answer is yes."),
        ]
        score = DisagreementScorer.compute(responses)
        assert score == 0.0

    def test_completely_different_answers_score_high(self):
        responses = [
            make_response("A", "aaaaaaaaaaaaaaaaaaaaaaaa"),
            make_response("B", "bbbbbbbbbbbbbbbbbbbbbbbb"),
            make_response("C", "cccccccccccccccccccccccc"),
        ]
        score = DisagreementScorer.compute(responses)
        assert score > 0.8

    def test_single_response_returns_zero(self):
        responses = [make_response("A", "yes")]
        score = DisagreementScorer.compute(responses)
        assert score == 0.0

    def test_score_in_range(self):
        responses = [
            make_response("A", "I strongly agree with this proposal."),
            make_response("B", "I somewhat agree."),
            make_response("C", "I disagree completely."),
        ]
        score = DisagreementScorer.compute(responses)
        assert 0.0 <= score <= 1.0

    def test_failed_responses_excluded(self):
        responses = [
            make_response("A", "yes", parse_success=True),
            make_response("B", "yes", parse_success=True),
            make_response("C", "GARBAGE", parse_success=False),
        ]
        # With 2 identical valid responses, score should be 0
        score = DisagreementScorer.compute(responses)
        assert score == 0.0
