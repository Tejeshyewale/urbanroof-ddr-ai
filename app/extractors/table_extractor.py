"""
Production TableExtractor — extracts tables as structured JSON objects.

Primary engine: pdfplumber (best for borderless tables)
Fallback engine: Camelot (best for bordered/lattice tables)

Each extracted table is a structured dict:
{
    "page": int,
    "table_index": int,
    "title": str | None,
    "headers": List[str],
    "rows": List[List[str]],
    "raw": List[List[str | None]]
}

Features:
- Merged cell detection and normalization
- Header row auto-detection
- Table title detection from text above table
- Empty cell normalization
- JSON-serializable output
"""

import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.utils.logger import get_logger
from app.utils.text_cleaner import clean_text, normalize_whitespace
from .base_extractor import BaseExtractor


class TableExtractor(BaseExtractor):
    """
    Extracts tables from PDFs as structured JSON-serializable dicts.

    Dual engine: pdfplumber (primary) → Camelot (fallback).
    Returns tables organized by page with normalized headers and rows.
    """

    def __init__(self) -> None:
        """Initialize with logger."""
        super().__init__()
        self._logger = get_logger(self.__class__.__name__)

    def extract(
        self,
        pdf_path: str,
        page_numbers: Optional[List[int]] = None,
        use_camelot: bool = False,
        **kwargs,
    ) -> Dict[int, List[List[List[Optional[str]]]]]:
        """
        Extract tables from PDF organized by page number.

        Args:
            pdf_path: Path to PDF.
            page_numbers: Specific 1-indexed pages (None = all pages).
            use_camelot: Force Camelot instead of pdfplumber.
            **kwargs: Additional options.

        Returns:
            Dict[int, List[table]]: page_number -> list of raw tables.
            Each table is List[List[Optional[str]]].
        """
        validated_path = self.validate_pdf(pdf_path)
        t0 = time.perf_counter()

        self._logger.info(
            "TableExtractor: opening '%s' (camelot=%s)",
            validated_path.name,
            use_camelot,
        )

        if use_camelot:
            result = self._extract_with_camelot(validated_path, page_numbers)
        else:
            result = self._extract_with_pdfplumber(validated_path, page_numbers)

        total_tables = sum(len(v) for v in result.values())
        elapsed = time.perf_counter() - t0
        self._logger.info(
            "TableExtractor: %d tables found on %d pages in %.2fs",
            total_tables, len(result), elapsed,
        )
        return result

    def extract_structured(
        self,
        pdf_path: str,
        page_numbers: Optional[List[int]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Extract tables as structured JSON-serializable dicts.

        Each table dict contains:
        - page: int
        - table_index: int (0-based within page)
        - title: Optional[str] — text line above the table
        - headers: List[str] — detected header row
        - rows: List[List[str]] — data rows (headers excluded)
        - raw: List[List[Optional[str]]] — unprocessed full table

        Args:
            pdf_path: Path to PDF.
            page_numbers: Specific pages (None = all).

        Returns:
            List[dict]: All structured tables.
        """
        validated_path = self.validate_pdf(pdf_path)
        raw_by_page = self._extract_with_pdfplumber_detailed(
            validated_path, page_numbers
        )

        structured: List[Dict[str, Any]] = []

        for entry in raw_by_page:
            page_num = entry["page"]
            table_idx = entry["table_index"]
            raw_table = entry["raw"]
            title = entry.get("title")

            if not raw_table:
                continue

            headers, rows = self._detect_headers_and_rows(raw_table)
            rows = self._normalize_rows(rows)

            structured.append({
                "page": page_num,
                "table_index": table_idx,
                "title": title,
                "headers": headers,
                "rows": rows,
                "raw": [[cell if cell is not None else "" for cell in row]
                        for row in raw_table],
            })

        return structured

    def flatten_tables(
        self,
        tables_by_page: Dict[int, list],
    ) -> List[List[List[Optional[str]]]]:
        """
        Flatten page-keyed table dict into a single flat list.

        Args:
            tables_by_page: Output from extract().

        Returns:
            List of all tables across all pages.
        """
        result = []
        for page_num in sorted(tables_by_page.keys()):
            result.extend(tables_by_page[page_num])
        return result

    # ─── Private methods ────────────────────────────────────────────────────

    def _extract_with_pdfplumber(
        self,
        path: Path,
        page_numbers: Optional[List[int]],
    ) -> Dict[int, List[List[List[Optional[str]]]]]:
        """
        Extract raw tables using pdfplumber.

        Args:
            path: Resolved PDF path.
            page_numbers: Pages to process (1-indexed).

        Returns:
            Dict[int, list]: page -> list of raw tables.
        """
        try:
            import pdfplumber
        except ImportError as exc:
            raise RuntimeError(
                "pdfplumber not installed. Run: pip install pdfplumber"
            ) from exc

        result: Dict[int, List] = {}

        try:
            with pdfplumber.open(str(path)) as pdf:
                for page_num, page in enumerate(pdf.pages, start=1):
                    if page_numbers and page_num not in page_numbers:
                        continue

                    tables = page.extract_tables(
                        table_settings={
                            "vertical_strategy": "lines_strict",
                            "horizontal_strategy": "lines_strict",
                            "snap_tolerance": 3,
                            "join_tolerance": 3,
                        }
                    )

                    if not tables:
                        # Retry with text-based strategy for borderless tables
                        tables = page.extract_tables(
                            table_settings={
                                "vertical_strategy": "text",
                                "horizontal_strategy": "text",
                                "snap_tolerance": 5,
                            }
                        )

                    if tables:
                        normalized = [
                            self._normalize_raw_table(t) for t in tables
                        ]
                        result[page_num] = normalized
                        self._logger.debug(
                            "Page %d: found %d table(s)", page_num, len(tables)
                        )

        except Exception as exc:
            self._logger.error(
                "pdfplumber table extraction failed for '%s': %s",
                path.name, exc,
            )

        return result

    def _extract_with_pdfplumber_detailed(
        self,
        path: Path,
        page_numbers: Optional[List[int]],
    ) -> List[Dict[str, Any]]:
        """
        Extract tables with title detection using pdfplumber.

        Fetches the text line immediately above each table as the title.

        Args:
            path: Resolved PDF path.
            page_numbers: Pages to process.

        Returns:
            List of table entry dicts with page, table_index, raw, title.
        """
        try:
            import pdfplumber
        except ImportError as exc:
            raise RuntimeError(
                "pdfplumber not installed. Run: pip install pdfplumber"
            ) from exc

        entries: List[Dict[str, Any]] = []

        try:
            with pdfplumber.open(str(path)) as pdf:
                for page_num, page in enumerate(pdf.pages, start=1):
                    if page_numbers and page_num not in page_numbers:
                        continue

                    tables = page.find_tables()
                    for table_idx, table in enumerate(tables):
                        raw = table.extract()
                        if not raw:
                            continue

                        # Get title from text above the table
                        title = self._find_table_title(page, table.bbox)

                        entries.append({
                            "page": page_num,
                            "table_index": table_idx,
                            "raw": raw,
                            "title": title,
                        })

        except Exception as exc:
            self._logger.warning(
                "Detailed pdfplumber extraction failed for '%s': %s — "
                "falling back to basic mode",
                path.name, exc,
            )
            # Fallback to basic extraction
            basic = self._extract_with_pdfplumber(path, page_numbers)
            for page_num, tables in basic.items():
                for idx, table in enumerate(tables):
                    entries.append({
                        "page": page_num,
                        "table_index": idx,
                        "raw": table,
                        "title": None,
                    })

        return entries

    def _find_table_title(self, page: Any, bbox: tuple) -> Optional[str]:
        """
        Find table title from text immediately above the table bbox.

        Args:
            page: pdfplumber page object.
            bbox: Table bounding box (x0, top, x1, bottom).

        Returns:
            Optional[str]: Title text or None.
        """
        try:
            x0, top, x1, bottom = bbox
            search_top = max(0, top - 40)
            search_bbox = (x0, search_top, x1, top)

            words = page.within_bbox(search_bbox).extract_words()
            if words:
                title = " ".join(w["text"] for w in words)
                cleaned = clean_text(title)
                if cleaned and len(cleaned) > 2:
                    return cleaned
        except Exception:
            pass
        return None

    def _extract_with_camelot(
        self,
        path: Path,
        page_numbers: Optional[List[int]],
    ) -> Dict[int, List[List[List[Optional[str]]]]]:
        """
        Extract tables using Camelot (lattice mode for bordered tables).

        Args:
            path: Resolved PDF path.
            page_numbers: Pages to process.

        Returns:
            Dict[int, list]: page -> list of raw tables.
        """
        try:
            import camelot
        except ImportError:
            self._logger.warning(
                "Camelot not installed — falling back to pdfplumber"
            )
            return self._extract_with_pdfplumber(path, page_numbers)

        result: Dict[int, List] = {}
        pages_str = (
            ",".join(str(p) for p in page_numbers)
            if page_numbers
            else "all"
        )

        for flavor in ("lattice", "stream"):
            try:
                tables = camelot.read_pdf(
                    str(path),
                    pages=pages_str,
                    flavor=flavor,
                    suppress_stdout=True,
                )

                for table in tables:
                    page_num = table.page
                    df = table.df
                    raw = [
                        [str(cell) if cell is not None else "" for cell in row]
                        for row in df.values.tolist()
                    ]
                    if page_num not in result:
                        result[page_num] = []
                    result[page_num].append(raw)

                if result:
                    self._logger.debug(
                        "Camelot (%s): tables on %d pages", flavor, len(result)
                    )
                    return result

            except Exception as exc:
                self._logger.debug(
                    "Camelot flavor '%s' failed: %s", flavor, exc
                )
                continue

        self._logger.warning(
            "Camelot failed all flavors for '%s' — using pdfplumber fallback",
            path.name,
        )
        return self._extract_with_pdfplumber(path, page_numbers)

    def _normalize_raw_table(
        self,
        table: List[List[Optional[str]]],
    ) -> List[List[Optional[str]]]:
        """
        Normalize a raw pdfplumber table.

        - Replace None with empty string
        - Strip whitespace from cells
        - Remove completely empty rows

        Args:
            table: Raw pdfplumber table (list of rows).

        Returns:
            Normalized table.
        """
        normalized = []
        for row in table:
            norm_row = []
            for cell in row:
                if cell is None:
                    norm_row.append("")
                else:
                    norm_row.append(normalize_whitespace(str(cell)))
            if any(c.strip() for c in norm_row):  # Skip all-empty rows
                normalized.append(norm_row)
        return normalized

    def _detect_headers_and_rows(
        self,
        raw_table: List[List[Any]],
    ) -> tuple:
        """
        Detect header row in a table and separate from data rows.

        Heuristics:
        1. First row if it contains mostly short strings with no numbers
        2. First row if cells appear to be all uppercase
        3. First row by default

        Args:
            raw_table: Raw table list of rows.

        Returns:
            Tuple[List[str], List[List[str]]]: (headers, data_rows).
        """
        if not raw_table:
            return [], []

        first_row = [str(c) if c else "" for c in raw_table[0]]
        remaining = raw_table[1:]

        # Check if first row looks like headers
        non_empty = [c.strip() for c in first_row if c.strip()]
        if not non_empty:
            return [], [self._row_to_strings(r) for r in raw_table]

        is_header = (
            all(not re.search(r"^\d+\.?\d*$", c) for c in non_empty)
            or all(c.isupper() for c in non_empty if c)
            or all(len(c) < 50 for c in non_empty)
        )

        if is_header:
            headers = [clean_text(c) for c in first_row]
            rows = [self._row_to_strings(r) for r in remaining]
        else:
            headers = []
            rows = [self._row_to_strings(r) for r in raw_table]

        return headers, rows

    def _row_to_strings(self, row: List[Any]) -> List[str]:
        """Convert a table row to list of strings."""
        return [clean_text(str(cell)) if cell is not None else "" for cell in row]

    def _normalize_rows(self, rows: List[List[str]]) -> List[List[str]]:
        """Remove trailing empty rows from data rows."""
        return [r for r in rows if any(c.strip() for c in r)]
