"""
tests/test_voting.py

Unit tests for VotingEngine.
"""

import pytest
from magi.core.voting import VotingEngine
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


class TestMajorityVote:
    def test_clear_majority(self):
        responses = [
            make_response("A", "The answer is yes."),
            make_response("B", "The answer is yes."),
            make_response("C", "The answer is no, definitely not."),
        ]
        answer, method = VotingEngine.select(responses)
        assert "yes" in answer.lower()
        assert "2/3" in method

    def test_all_agree(self):
        responses = [
            make_response("A", "Paris"),
            make_response("B", "Paris"),
            make_response("C", "Paris"),
        ]
        answer, method = VotingEngine.select(responses)
        assert answer == "Paris"

    def test_all_fail_uses_fallback(self):
        responses = [
            make_response("A", "error", parse_success=False),
            make_response("B", "error", parse_success=False),
        ]
        answer, method = VotingEngine.select(responses)
        assert "fallback" in method

    def test_single_valid_response(self):
        responses = [
            make_response("A", "Only this one works", parse_success=True),
            make_response("B", "fail", parse_success=False),
        ]
        answer, method = VotingEngine.select(responses)
        assert answer == "Only this one works"


class TestDecisionMethod:
    def test_method_string_format(self):
        responses = [
            make_response("A", "yes"),
            make_response("B", "yes"),
            make_response("C", "no"),
        ]
        _, method = VotingEngine.select(responses)
        assert method.startswith("vote:")
