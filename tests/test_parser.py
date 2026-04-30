"""
tests/test_parser.py

Unit tests for JSONCleaner.
These tests require no API keys and run offline.
"""

import pytest
from magi.output.parser import JSONCleaner


class TestDirectParse:
    def test_valid_json_object(self):
        raw = '{"answer": "yes", "reasoning": "because", "confidence": 0.9}'
        result = JSONCleaner.extract(raw)
        assert result["answer"] == "yes"
        assert result["confidence"] == 0.9
        assert not JSONCleaner.is_error(result)

    def test_valid_json_with_whitespace(self):
        raw = '  \n{"answer": "no"}  \n'
        result = JSONCleaner.extract(raw)
        assert result["answer"] == "no"


class TestFenceExtraction:
    def test_json_fenced_block(self):
        raw = 'Sure, here is my answer:\n```json\n{"answer": "42"}\n```'
        result = JSONCleaner.extract(raw)
        assert result["answer"] == "42"

    def test_plain_fenced_block(self):
        raw = '```\n{"answer": "hello"}\n```'
        result = JSONCleaner.extract(raw)
        assert result["answer"] == "hello"


class TestBraceScan:
    def test_json_embedded_in_prose(self):
        raw = 'I think the answer is {"answer": "yes", "reasoning": "it makes sense"} as I explained.'
        result = JSONCleaner.extract(raw)
        assert result["answer"] == "yes"

    def test_json_with_nested_objects(self):
        raw = 'Here: {"answer": "A", "meta": {"key": "val"}}'
        result = JSONCleaner.extract(raw)
        assert result["answer"] == "A"
        assert result["meta"]["key"] == "val"


class TestErrorSentinel:
    def test_plain_text_returns_sentinel(self):
        raw = "I think the answer is yes, definitely."
        result = JSONCleaner.extract(raw)
        assert JSONCleaner.is_error(result)
        # Raw text should be preserved in answer field
        assert "yes" in result["answer"]

    def test_empty_string_returns_sentinel(self):
        result = JSONCleaner.extract("")
        assert JSONCleaner.is_error(result)

    def test_never_raises(self):
        # No input should ever raise an exception
        for raw in ["", "{", "{{{}}", None.__class__.__name__, "null", "[]"]:
            result = JSONCleaner.extract(raw)
            assert isinstance(result, dict)


class TestEscaping:
    def test_string_with_escaped_quotes(self):
        raw = '{"answer": "He said \\"yes\\"", "confidence": 0.8}'
        result = JSONCleaner.extract(raw)
        assert "yes" in result["answer"]
