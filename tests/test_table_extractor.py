"""
Comprehensive tests for TableExtractor.
"""

import pytest
from unittest.mock import MagicMock, patch

from app.extractors.table_extractor import TableExtractor


class TestTableExtractor:
    """Tests for TableExtractor class."""

    def setup_method(self):
        self.extractor = TableExtractor()

    def test_extract_returns_dict(self, sample_inspection_pdf):
        """extract() should return a dict keyed by page number."""
        result = self.extractor.extract(sample_inspection_pdf)
        assert isinstance(result, dict)

    def test_extract_structured_returns_list(self, sample_inspection_pdf):
        """extract_structured() should return a list."""
        result = self.extractor.extract_structured(sample_inspection_pdf)
        assert isinstance(result, list)

    def test_raises_on_missing_file(self):
        """Should raise FileNotFoundError for missing PDF."""
        with pytest.raises(FileNotFoundError):
            self.extractor.extract("nonexistent.pdf")

    def test_raises_on_non_pdf(self, tmp_path):
        """Should raise ValueError for non-PDF files."""
        txt = tmp_path / "test.txt"
        txt.write_text("not a pdf")
        with pytest.raises(ValueError):
            self.extractor.extract(str(txt))

    def test_structured_table_has_required_keys(self, sample_inspection_pdf):
        """Each structured table should have page, headers, rows keys."""
        tables = self.extractor.extract_structured(sample_inspection_pdf)
        for table in tables:
            assert "page" in table
            assert "headers" in table
            assert "rows" in table
            assert "raw" in table
            assert isinstance(table["page"], int)
            assert isinstance(table["headers"], list)
            assert isinstance(table["rows"], list)

    def test_normalize_raw_table_handles_none(self):
        """_normalize_raw_table should convert None to empty string."""
        raw = [[None, "value", None], ["a", None, "b"]]
        result = self.extractor._normalize_raw_table(raw)
        assert all("" == cell or cell for row in result for cell in row)

    def test_normalize_raw_table_removes_empty_rows(self):
        """_normalize_raw_table should remove completely empty rows."""
        raw = [[None, None, None], ["a", "b", "c"]]
        result = self.extractor._normalize_raw_table(raw)
        assert len(result) == 1
        assert result[0] == ["a", "b", "c"]

    def test_detect_headers_empty_table(self):
        """Empty table should return empty headers and rows."""
        headers, rows = self.extractor._detect_headers_and_rows([])
        assert headers == []
        assert rows == []

    def test_detect_headers_uppercase_first_row(self):
        """All-uppercase first row should be detected as headers."""
        raw = [["AREA", "ISSUE", "SEVERITY"], ["Hall", "Dampness", "High"]]
        headers, rows = self.extractor._detect_headers_and_rows(raw)
        assert headers == ["AREA", "ISSUE", "SEVERITY"]
        assert len(rows) == 1

    def test_detect_headers_numeric_first_row_not_header(self):
        """First row with numbers should not be treated as header."""
        raw = [["100", "200", "300"], ["Hall", "Dampness", "High"]]
        headers, rows = self.extractor._detect_headers_and_rows(raw)
        # All rows should be in data (no header detected for numeric rows)
        assert len(rows) == 2

    def test_flatten_tables(self):
        """flatten_tables should concatenate all tables from all pages."""
        tables_by_page = {
            1: [["row1"]],
            2: [["row2"], ["row3"]],
            3: [],
        }
        result = self.extractor.flatten_tables(tables_by_page)
        assert len(result) == 3

    def test_row_to_strings_handles_none(self):
        """_row_to_strings should handle None values."""
        row = [None, "text", 42, None]
        result = self.extractor._row_to_strings(row)
        assert all(isinstance(v, str) for v in result)


class TestTableExtractorFindTitle:
    """Tests for table title detection."""

    def test_find_title_returns_string_or_none(self, tmp_path):
        """_find_table_title should return str or None."""
        extractor = TableExtractor()
        mock_page = MagicMock()
        mock_page.within_bbox.return_value.extract_words.return_value = [
            {"text": "Summary"}, {"text": "Table"}
        ]
        result = extractor._find_table_title(mock_page, (0, 100, 500, 200))
        assert result == "Summary Table"

    def test_find_title_returns_none_on_no_words(self, tmp_path):
        """_find_table_title should return None when no words above table."""
        extractor = TableExtractor()
        mock_page = MagicMock()
        mock_page.within_bbox.return_value.extract_words.return_value = []
        result = extractor._find_table_title(mock_page, (0, 100, 500, 200))
        assert result is None
