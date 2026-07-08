"""
Unit tests for text cleaning utilities.
"""

import pytest
from app.utils.text_cleaner import (
    clean_text,
    normalize_whitespace,
    extract_numbers_from_text,
    to_sentence_case,
    is_meaningful_text,
)


class TestNormalizeWhitespace:
    """Tests for normalize_whitespace function."""

    def test_strips_leading_trailing_whitespace(self):
        assert normalize_whitespace("  hello  ") == "hello"

    def test_collapses_multiple_spaces(self):
        assert normalize_whitespace("hello   world") == "hello world"

    def test_handles_empty_string(self):
        assert normalize_whitespace("") == ""

    def test_handles_tabs(self):
        assert normalize_whitespace("hello\tworld") == "hello world"

    def test_collapses_excessive_newlines(self):
        result = normalize_whitespace("line1\n\n\n\nline2")
        assert result == "line1\n\nline2"


class TestCleanText:
    """Tests for clean_text function."""

    def test_returns_empty_for_none(self):
        assert clean_text(None) == ""

    def test_removes_null_bytes(self):
        assert "\x00" not in clean_text("hello\x00world")

    def test_normalizes_unicode(self):
        # NFKC normalization: ligatures etc.
        result = clean_text("ﬁ")  # fi ligature
        assert result == "fi"

    def test_handles_normal_text(self):
        result = clean_text("  Hall dampness observed.  ")
        assert result == "Hall dampness observed."


class TestExtractNumbers:
    """Tests for extract_numbers_from_text function."""

    def test_extracts_integers(self):
        result = extract_numbers_from_text("Temperature: 45 degrees")
        assert 45.0 in result

    def test_extracts_floats(self):
        result = extract_numbers_from_text("45.6°C hotspot")
        assert 45.6 in result

    def test_extracts_negative(self):
        result = extract_numbers_from_text("Delta: -3.2°C")
        assert -3.2 in result

    def test_returns_empty_for_no_numbers(self):
        assert extract_numbers_from_text("no numbers here") == []


class TestToSentenceCase:
    """Tests for to_sentence_case function."""

    def test_capitalizes_first_letter(self):
        assert to_sentence_case("hello world") == "Hello world"

    def test_handles_already_capitalized(self):
        assert to_sentence_case("Hello World") == "Hello World"

    def test_handles_empty_string(self):
        assert to_sentence_case("") == ""

    def test_single_character(self):
        assert to_sentence_case("a") == "A"


class TestIsMeaningfulText:
    """Tests for is_meaningful_text function."""

    def test_rejects_none(self):
        assert not is_meaningful_text(None)

    def test_rejects_short_text(self):
        assert not is_meaningful_text("hi", min_length=10)

    def test_accepts_long_meaningful_text(self):
        assert is_meaningful_text("This is a meaningful observation about dampness", min_length=10)

    def test_rejects_numeric_only(self):
        assert not is_meaningful_text("123 456 789 0", min_length=5)
