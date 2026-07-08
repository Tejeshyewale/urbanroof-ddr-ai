"""
Enhanced TextExtractor — production implementation.

Full extraction pipeline:
- Per-block text with coordinates and type classification
- Header/footer detection using position heuristics
- Duplicate line removal
- Paragraph vs heading classification
- Structured TextBlock objects per page
"""

import hashlib
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import fitz  # PyMuPDF

from app.models.document import RawPage
from app.utils.text_cleaner import clean_text, normalize_whitespace
from app.utils.logger import get_logger
from .base_extractor import BaseExtractor


@dataclass
class TextBlock:
    """
    A single extracted text block with layout metadata.

    Attributes:
        text: Cleaned text content of the block.
        block_no: Block index on the page.
        block_type: 0=text, 1=image block in PDF.
        x0, y0, x1, y1: Bounding box coordinates on page.
        page_number: 1-indexed page number.
        is_header: True if detected as page header.
        is_footer: True if detected as page footer.
        font_size: Approximate font size (from span data).
        is_bold: Whether text appears bold.
    """

    text: str
    block_no: int
    block_type: int
    x0: float
    y0: float
    x1: float
    y1: float
    page_number: int
    is_header: bool = False
    is_footer: bool = False
    font_size: float = 0.0
    is_bold: bool = False


class TextExtractor(BaseExtractor):
    """
    Production-grade text extractor for PDF documents.

    Features:
    - PyMuPDF primary + pdfplumber fallback
    - Per-block extraction with coordinates and font metadata
    - Header/footer auto-detection using Y-position thresholds
    - Duplicate line removal (OCR artifacts, repeated headers)
    - Paragraph and heading classification
    - Full text + structured blocks per page
    """

    HEADER_ZONE_FRACTION = 0.08   # Top 8% of page height = header zone
    FOOTER_ZONE_FRACTION = 0.08   # Bottom 8% of page height = footer zone
    MIN_BLOCK_CHARS = 2

    def __init__(self) -> None:
        """Initialize with logger."""
        super().__init__()
        self._logger = get_logger(self.__class__.__name__)

    def extract(
        self,
        pdf_path: str,
        use_fallback: bool = False,
        **kwargs,
    ) -> List[RawPage]:
        """
        Extract text from all pages of a PDF.

        Args:
            pdf_path: Path to the PDF file.
            use_fallback: Force pdfplumber instead of PyMuPDF.
            **kwargs: Additional options.

        Returns:
            List[RawPage]: One per page with extracted text and tables.

        Raises:
            FileNotFoundError: If PDF does not exist.
            RuntimeError: If all extraction engines fail.
        """
        validated_path = self.validate_pdf(pdf_path)
        t0 = time.perf_counter()
        self._logger.info(
            "TextExtractor: opening '%s' (fallback=%s)",
            validated_path.name,
            use_fallback,
        )

        if use_fallback:
            pages = self._extract_with_pdfplumber(validated_path)
        else:
            pages = self._extract_with_pymupdf(validated_path)

        elapsed = time.perf_counter() - t0
        self._logger.info(
            "TextExtractor: extracted %d pages from '%s' in %.2fs",
            len(pages),
            validated_path.name,
            elapsed,
        )
        return pages

    def extract_blocks(self, pdf_path: str) -> List[TextBlock]:
        """
        Extract all text blocks from a PDF with full layout metadata.

        Returns a flat list of TextBlock objects sorted by (page, y0, x0).

        Args:
            pdf_path: Path to the PDF.

        Returns:
            List[TextBlock]: All blocks across all pages.
        """
        validated_path = self.validate_pdf(pdf_path)
        all_blocks: List[TextBlock] = []

        doc = fitz.open(str(validated_path))
        try:
            for page_idx in range(doc.page_count):
                page = doc[page_idx]
                page_height = page.rect.height
                page_blocks = self._extract_page_blocks(
                    page=page,
                    page_number=page_idx + 1,
                    page_height=page_height,
                )
                all_blocks.extend(page_blocks)
        finally:
            doc.close()

        return all_blocks

    def extract_full_text(self, pdf_path: str) -> str:
        """
        Extract all text from a PDF as a single clean string.

        Args:
            pdf_path: Path to PDF.

        Returns:
            str: All pages concatenated with separators.
        """
        pages = self.extract(pdf_path)
        parts = []
        for page in pages:
            if page.text.strip():
                parts.append(f"--- Page {page.page_number} ---\n{page.text}")
        return "\n\n".join(parts)

    def get_page_count(self, pdf_path: str) -> int:
        """
        Return total page count of a PDF.

        Args:
            pdf_path: Path to PDF.

        Returns:
            int: Number of pages.
        """
        path = self.validate_pdf(pdf_path)
        try:
            doc = fitz.open(str(path))
            count = doc.page_count
            doc.close()
            return count
        except Exception as exc:
            self._logger.error("Cannot read page count for '%s': %s", path, exc)
            return 0

    # ─── Private methods ────────────────────────────────────────────────────

    def _extract_with_pymupdf(self, path: Path) -> List[RawPage]:
        """
        Extract text per page using PyMuPDF with block-level detail.

        Args:
            path: Resolved PDF path.

        Returns:
            List[RawPage]: Structured pages.
        """
        pages: List[RawPage] = []

        try:
            doc = fitz.open(str(path))
            self._logger.debug(
                "PyMuPDF opened: '%s' (%d pages)", path.name, doc.page_count
            )

            for page_idx in range(doc.page_count):
                page = doc[page_idx]
                page_height = page.rect.height
                page_number = page_idx + 1

                blocks = self._extract_page_blocks(page, page_number, page_height)

                # Filter out headers/footers for main text, but keep them in
                # full_text for searching
                content_blocks = [b for b in blocks if not b.is_header and not b.is_footer]
                full_blocks = blocks

                # Build page text from content blocks, deduplicating lines
                page_text = self._blocks_to_text(content_blocks)
                full_text = self._blocks_to_text(full_blocks)

                pages.append(
                    RawPage(
                        page_number=page_number,
                        text=full_text,  # Use full text including headers for metadata
                        tables=[],
                        images=[],
                    )
                )

            doc.close()
            self._logger.debug(
                "PyMuPDF: %d pages extracted from '%s'", len(pages), path.name
            )
            return pages

        except Exception as exc:
            self._logger.warning(
                "PyMuPDF failed for '%s': %s — falling back to pdfplumber",
                path.name,
                exc,
            )
            return self._extract_with_pdfplumber(path)

    def _extract_page_blocks(
        self,
        page: fitz.Page,
        page_number: int,
        page_height: float,
    ) -> List[TextBlock]:
        """
        Extract all text blocks from a single page.

        Args:
            page: PyMuPDF page object.
            page_number: 1-indexed page number.
            page_height: Total height of page in points.

        Returns:
            List[TextBlock]: All text blocks on this page.
        """
        header_threshold = page_height * self.HEADER_ZONE_FRACTION
        footer_threshold = page_height * (1.0 - self.FOOTER_ZONE_FRACTION)

        raw_blocks = page.get_text("blocks")
        result: List[TextBlock] = []

        for block in raw_blocks:
            if len(block) < 7:
                continue

            x0, y0, x1, y1, text, block_no, block_type = (
                block[0], block[1], block[2], block[3],
                block[4], block[5], block[6],
            )

            # Only process text blocks (type 0)
            if block_type != 0:
                continue

            cleaned = clean_text(text)
            if not cleaned or len(cleaned) < self.MIN_BLOCK_CHARS:
                continue

            is_header = y0 < header_threshold
            is_footer = y1 > footer_threshold

            # Get font info from span-level extraction
            font_size, is_bold = self._get_font_info(page, x0, y0, x1, y1)

            tb = TextBlock(
                text=cleaned,
                block_no=int(block_no),
                block_type=int(block_type),
                x0=x0,
                y0=y0,
                x1=x1,
                y1=y1,
                page_number=page_number,
                is_header=is_header,
                is_footer=is_footer,
                font_size=font_size,
                is_bold=is_bold,
            )
            result.append(tb)

        return sorted(result, key=lambda b: (b.y0, b.x0))

    def _get_font_info(
        self,
        page: fitz.Page,
        x0: float,
        y0: float,
        x1: float,
        y1: float,
    ) -> Tuple[float, bool]:
        """
        Extract font size and bold flag from spans overlapping a block region.

        Args:
            page: PDF page.
            x0, y0, x1, y1: Block bounding box.

        Returns:
            Tuple[float, bool]: (font_size, is_bold).
        """
        try:
            clip = fitz.Rect(x0, y0, x1, y1)
            words = page.get_text("rawdict", clip=clip)
            font_sizes = []
            bold_flags = []

            for block in words.get("blocks", []):
                for line in block.get("lines", []):
                    for span in line.get("spans", []):
                        fs = span.get("size", 0)
                        flags = span.get("flags", 0)
                        if fs > 0:
                            font_sizes.append(fs)
                            # Bit 4 = bold in PyMuPDF flags
                            bold_flags.append(bool(flags & 16))

            avg_size = sum(font_sizes) / len(font_sizes) if font_sizes else 0.0
            is_bold = any(bold_flags)
            return round(avg_size, 1), is_bold
        except Exception:
            return 0.0, False

    def _blocks_to_text(self, blocks: List[TextBlock]) -> str:
        """
        Convert a list of TextBlock objects into a clean text string.

        Deduplicates consecutive identical lines.

        Args:
            blocks: Sorted list of TextBlock objects.

        Returns:
            str: Joined, deduplicated text.
        """
        lines: List[str] = []
        seen_hashes: set = set()

        for block in blocks:
            for raw_line in block.text.split("\n"):
                line = normalize_whitespace(raw_line)
                if not line:
                    continue
                # Deduplicate: skip if same line hash already seen
                line_hash = hashlib.md5(line.encode()).hexdigest()
                if line_hash in seen_hashes:
                    continue
                seen_hashes.add(line_hash)
                lines.append(line)

        return "\n".join(lines)

    def _extract_with_pdfplumber(self, path: Path) -> List[RawPage]:
        """
        Extract text using pdfplumber as fallback engine.

        Args:
            path: Resolved PDF path.

        Returns:
            List[RawPage]: Extracted pages.

        Raises:
            RuntimeError: If pdfplumber also fails.
        """
        try:
            import pdfplumber
        except ImportError as exc:
            raise RuntimeError(
                "pdfplumber not installed. Run: pip install pdfplumber"
            ) from exc

        pages: List[RawPage] = []

        try:
            with pdfplumber.open(str(path)) as pdf:
                for page_num, page in enumerate(pdf.pages, start=1):
                    raw_text = page.extract_text(x_tolerance=2, y_tolerance=2) or ""
                    cleaned = self._deduplicate_lines(clean_text(raw_text))
                    pages.append(
                        RawPage(
                            page_number=page_num,
                            text=cleaned,
                            tables=[],
                            images=[],
                        )
                    )

            self._logger.info(
                "pdfplumber fallback: %d pages from '%s'", len(pages), path.name
            )
            return pages

        except Exception as exc:
            raise RuntimeError(
                f"All extraction engines failed for '{path}': {exc}"
            ) from exc

    def _deduplicate_lines(self, text: str) -> str:
        """
        Remove duplicate consecutive lines from text.

        Args:
            text: Input text possibly with repeated lines.

        Returns:
            str: Deduplicated text.
        """
        lines = text.split("\n")
        seen: set = set()
        unique: List[str] = []
        for line in lines:
            stripped = line.strip()
            if stripped and stripped not in seen:
                seen.add(stripped)
                unique.append(line)
            elif not stripped:
                unique.append("")  # preserve blank lines
        return "\n".join(unique)
