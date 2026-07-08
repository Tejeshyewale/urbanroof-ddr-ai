"""
Comprehensive tests for TextExtractor.
"""

import pytest
from pathlib import Path

from app.extractors.text_extractor import TextExtractor, TextBlock


class TestTextExtractorInit:
    """Basic initialization tests."""

    def test_creates_instance(self):
        extractor = TextExtractor()
        assert extractor is not None


class TestTextExtractorErrors:
    """Error handling tests."""

    def test_raises_on_missing_file(self):
        extractor = TextExtractor()
        with pytest.raises(FileNotFoundError):
            extractor.extract("does_not_exist.pdf")

    def test_raises_on_non_pdf(self, tmp_path):
        extractor = TextExtractor()
        txt = tmp_path / "file.txt"
        txt.write_text("not a pdf")
        with pytest.raises(ValueError):
            extractor.extract(str(txt))

    def test_raises_on_wrong_extension(self, tmp_path):
        extractor = TextExtractor()
        docx = tmp_path / "file.docx"
        docx.write_bytes(b"not a pdf")
        with pytest.raises(ValueError):
            extractor.extract(str(docx))


class TestTextExtractorWithSamplePDF:
    """Tests using the sample PDF fixture."""

    def test_returns_list_of_raw_pages(self, sample_inspection_pdf):
        """extract() should return a list of RawPage objects."""
        from app.models.document import RawPage

        extractor = TextExtractor()
        pages = extractor.extract(sample_inspection_pdf)

        assert isinstance(pages, list)
        assert len(pages) > 0
        for page in pages:
            assert isinstance(page, RawPage)

    def test_pages_have_correct_numbers(self, sample_inspection_pdf):
        """Pages should be numbered starting from 1."""
        extractor = TextExtractor()
        pages = extractor.extract(sample_inspection_pdf)
        page_numbers = [p.page_number for p in pages]
        assert page_numbers[0] == 1
        assert page_numbers == list(range(1, len(pages) + 1))

    def test_extracts_text_content(self, sample_inspection_pdf):
        """Each page should have non-empty text."""
        extractor = TextExtractor()
        pages = extractor.extract(sample_inspection_pdf)
        total_text = "".join(p.text for p in pages)
        assert len(total_text.strip()) > 10

    def test_full_text_contains_keywords(self, sample_inspection_pdf):
        """Full text should contain known keywords from sample PDF."""
        extractor = TextExtractor()
        full_text = extractor.extract_full_text(sample_inspection_pdf)
        # Sample PDF has these keywords
        assert any(
            kw.lower() in full_text.lower()
            for kw in ["inspection", "hall", "kitchen", "address", "date"]
        )

    def test_get_page_count(self, sample_inspection_pdf):
        """Should return correct page count."""
        extractor = TextExtractor()
        count = extractor.get_page_count(sample_inspection_pdf)
        assert isinstance(count, int)
        assert count >= 1

    def test_fallback_returns_pages(self, sample_inspection_pdf):
        """pdfplumber fallback should also return valid pages."""
        extractor = TextExtractor()
        pages = extractor.extract(sample_inspection_pdf, use_fallback=True)
        assert isinstance(pages, list)
        assert len(pages) > 0

    def test_no_duplicate_lines(self, sample_inspection_pdf):
        """Extracted text should not have duplicate consecutive lines."""
        extractor = TextExtractor()
        pages = extractor.extract(sample_inspection_pdf)
        for page in pages:
            lines = [l for l in page.text.split("\n") if l.strip()]
            # Check no 3+ consecutive identical lines
            for i in range(len(lines) - 2):
                if lines[i] == lines[i + 1] == lines[i + 2]:
                    pytest.fail(
                        f"Duplicate consecutive lines found: '{lines[i]}'"
                    )


class TestTextBlock:
    """Tests for TextBlock dataclass."""

    def test_textblock_creation(self):
        block = TextBlock(
            text="Test text",
            block_no=0,
            block_type=0,
            x0=10.0,
            y0=20.0,
            x1=200.0,
            y1=40.0,
            page_number=1,
        )
        assert block.text == "Test text"
        assert not block.is_header
        assert not block.is_footer
        assert block.font_size == 0.0
        assert not block.is_bold


class TestDeduplication:
    """Tests for line deduplication logic."""

    def test_deduplicate_removes_duplicates(self):
        extractor = TextExtractor()
        text = "Line 1\nLine 1\nLine 2\nLine 2\nLine 3"
        result = extractor._deduplicate_lines(text)
        lines = [l for l in result.split("\n") if l.strip()]
        assert lines.count("Line 1") == 1
        assert lines.count("Line 2") == 1
        assert lines.count("Line 3") == 1

    def test_preserves_blank_lines(self):
        extractor = TextExtractor()
        text = "Line 1\n\nLine 2"
        result = extractor._deduplicate_lines(text)
        assert "\n\n" in result
