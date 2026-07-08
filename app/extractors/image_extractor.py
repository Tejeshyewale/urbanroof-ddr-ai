"""
Production ImageExtractor — enhanced with image hashing, better caption
detection using coordinate proximity, and full metadata collection.

Every extracted image gets:
- Unique content hash (SHA-256) to detect duplicates
- Accurate bounding box from page geometry
- Caption from spatially-nearest text block
- Source PDF, page number, dimensions, format
"""

import hashlib
import io
import time
from pathlib import Path
from typing import List, Optional, Tuple

import fitz  # PyMuPDF
from PIL import Image

from app.models.image import ExtractedImage
from app.utils.id_generator import generate_id
from app.utils.logger import get_logger
from app.utils.text_cleaner import clean_text
from .base_extractor import BaseExtractor


# Caption label patterns commonly found in inspection/thermal reports
_PHOTO_CAPTION_PREFIXES = (
    "photo", "fig", "figure", "image", "img", "thermal",
    "positive", "negative", "view", "area", "location",
    "plate", "pic", "picture",
)


class ImageExtractor(BaseExtractor):
    """
    Production image extractor for PDF documents.

    Extracts every embedded raster image with:
    - Preserved original resolution (no downscaling)
    - Content-based SHA-256 hash for deduplication
    - Spatial caption detection (nearest text below image)
    - Full metadata: page, bbox, dimensions, format, source
    - Configurable minimum size threshold to skip icons/decorations

    Output images are saved to `output_dir` with unique filenames.
    """

    def __init__(
        self,
        output_dir: str,
        min_width: int = 50,
        min_height: int = 50,
        image_format: str = "png",
        dpi: int = 150,
    ) -> None:
        """
        Initialize ImageExtractor.

        Args:
            output_dir: Directory to save extracted images.
            min_width: Minimum image width in pixels (skip smaller).
            min_height: Minimum image height in pixels (skip smaller).
            image_format: Save format: 'png' or 'jpeg'.
            dpi: DPI used when rasterizing pages (not for embedded images).
        """
        super().__init__()
        self._output_dir = Path(output_dir)
        self._output_dir.mkdir(parents=True, exist_ok=True)
        self._min_width = min_width
        self._min_height = min_height
        self._image_format = image_format.lower()
        self._dpi = dpi
        self._logger = get_logger(self.__class__.__name__)

    def extract(
        self,
        pdf_path: str,
        source_label: Optional[str] = None,
        **kwargs,
    ) -> List[ExtractedImage]:
        """
        Extract all embedded images from a PDF.

        Skips duplicate images (same SHA-256 hash).
        Skips images below minimum size threshold.

        Args:
            pdf_path: Path to source PDF.
            source_label: Label for source PDF in metadata (e.g. 'inspection').
            **kwargs: Unused.

        Returns:
            List[ExtractedImage]: All extracted images with metadata.
        """
        validated_path = self.validate_pdf(pdf_path)
        source_name = source_label or validated_path.name
        t0 = time.perf_counter()

        self._logger.info(
            "ImageExtractor: opening '%s'", validated_path.name
        )

        extracted: List[ExtractedImage] = []
        seen_hashes: set = set()  # Deduplication by content hash

        doc = fitz.open(str(validated_path))
        try:
            for page_idx in range(doc.page_count):
                page = doc[page_idx]
                page_number = page_idx + 1
                text_blocks = page.get_text("blocks")

                page_images = self._extract_page_images(
                    doc=doc,
                    page=page,
                    page_number=page_number,
                    source_pdf=source_name,
                    text_blocks=text_blocks,
                    seen_hashes=seen_hashes,
                )
                extracted.extend(page_images)

        finally:
            doc.close()

        elapsed = time.perf_counter() - t0
        self._logger.info(
            "ImageExtractor: extracted %d images from '%s' in %.2fs",
            len(extracted),
            validated_path.name,
            elapsed,
        )
        return extracted

    # ─── Private methods ────────────────────────────────────────────────────

    def _extract_page_images(
        self,
        doc: fitz.Document,
        page: fitz.Page,
        page_number: int,
        source_pdf: str,
        text_blocks: list,
        seen_hashes: set,
    ) -> List[ExtractedImage]:
        """
        Extract all images from a single PDF page.

        Args:
            doc: Open PyMuPDF document.
            page: Current page.
            page_number: 1-indexed page number.
            source_pdf: Source PDF filename.
            text_blocks: Pre-fetched text blocks for caption detection.
            seen_hashes: Set of already-seen content hashes for dedup.

        Returns:
            List[ExtractedImage]: Images found on this page.
        """
        results: List[ExtractedImage] = []
        image_list = page.get_images(full=True)

        for img_index, img_info in enumerate(image_list):
            try:
                xref = img_info[0]
                image_data = doc.extract_image(xref)
                if not image_data:
                    continue

                img_bytes: bytes = image_data["image"]
                img_ext: str = image_data.get("ext", self._image_format)
                img_width: int = image_data.get("width", 0)
                img_height: int = image_data.get("height", 0)

                # Size filter
                if img_width < self._min_width or img_height < self._min_height:
                    self._logger.debug(
                        "Skipping small image %dx%d on page %d",
                        img_width, img_height, page_number,
                    )
                    continue

                # Content-hash deduplication
                content_hash = self._hash_bytes(img_bytes)
                if content_hash in seen_hashes:
                    self._logger.debug(
                        "Skipping duplicate image (hash=%s) on page %d",
                        content_hash[:8], page_number,
                    )
                    continue
                seen_hashes.add(content_hash)

                # Bounding box
                bbox = self._get_image_bbox(page, xref)

                # Caption detection using spatial proximity
                caption = self._find_caption(text_blocks, bbox, page.rect.height)

                # Save image to disk
                image_id = generate_id("img")
                filename = f"p{page_number:03d}_{img_index + 1:02d}_{image_id}.{self._image_format}"
                filepath = self._output_dir / filename

                saved = self._save_image(img_bytes, filepath)
                if not saved:
                    continue

                extracted_img = ExtractedImage(
                    image_id=image_id,
                    filename=filename,
                    filepath=str(filepath),
                    source_pdf=source_pdf,
                    page_number=page_number,
                    caption=caption,
                    location_description=None,  # Set later by parser
                    coordinates=bbox,
                    width=img_width,
                    height=img_height,
                    image_type=self._image_format,
                    is_available=True,
                )
                # Store hash in extra metadata via object attribute
                object.__setattr__(extracted_img, '_content_hash', content_hash)
                results.append(extracted_img)

            except Exception as exc:
                self._logger.warning(
                    "Failed to extract image %d on page %d: %s",
                    img_index, page_number, exc,
                )

        return results

    def _get_image_bbox(
        self,
        page: fitz.Page,
        xref: int,
    ) -> Optional[Tuple[float, float, float, float]]:
        """
        Get bounding box of image on page using image rect lookup.

        Args:
            page: PDF page.
            xref: Image xref number.

        Returns:
            Optional tuple (x0, y0, x1, y1) or None.
        """
        try:
            rects = page.get_image_rects(xref)
            if rects:
                r = rects[0]
                return (r.x0, r.y0, r.x1, r.y1)
        except Exception:
            pass

        # Fallback: search all image blocks on page
        try:
            for block in page.get_text("rawdict").get("blocks", []):
                if block.get("type") == 1:  # image block
                    if block.get("xref") == xref:
                        b = block["bbox"]
                        return (b[0], b[1], b[2], b[3])
        except Exception:
            pass

        return None

    def _find_caption(
        self,
        text_blocks: list,
        bbox: Optional[Tuple[float, float, float, float]],
        page_height: float,
        proximity: float = 60.0,
    ) -> Optional[str]:
        """
        Find caption text nearest to an image using coordinate analysis.

        Searches for text blocks:
        1. Immediately below the image (most common pattern)
        2. Immediately above the image (some report styles)
        3. Matching known photo/figure caption prefixes

        Args:
            text_blocks: All text blocks on the page (from get_text("blocks")).
            bbox: Image bounding box (x0, y0, x1, y1).
            page_height: Page height for normalizing positions.
            proximity: Max pixel distance to search for caption.

        Returns:
            Optional[str]: Caption text or None.
        """
        if not bbox:
            return None

        x0, y0, x1, y1 = bbox
        candidates_below: List[Tuple[float, str]] = []
        candidates_above: List[Tuple[float, str]] = []

        for block in text_blocks:
            if len(block) < 5 or block[6] != 0:  # skip non-text blocks
                continue

            bx0, by0, bx1, by1 = block[0], block[1], block[2], block[3]
            text = clean_text(block[4])
            if not text or len(text) < 3:
                continue

            # Horizontal overlap check
            h_overlap = min(x1, bx1) - max(x0, bx0)
            if h_overlap < 0:
                # Allow caption even with slight horizontal miss
                if abs(bx0 - x0) > (x1 - x0) * 0.5:
                    continue

            # Below image
            gap_below = by0 - y1
            if 0 <= gap_below <= proximity:
                candidates_below.append((gap_below, text))

            # Above image
            gap_above = y0 - by1
            if 0 <= gap_above <= proximity * 0.5:
                candidates_above.append((gap_above, text))

        # Prefer text directly below; fall back to above
        for gap, text in sorted(candidates_below, key=lambda c: c[0]):
            if self._looks_like_caption(text):
                return text
            # Even if not a labelled caption, return closest text
            if gap < 30:
                return text

        for gap, text in sorted(candidates_above, key=lambda c: c[0]):
            if self._looks_like_caption(text):
                return text

        # Return any candidate below if nothing matched specifically
        if candidates_below:
            return sorted(candidates_below, key=lambda c: c[0])[0][1]

        return None

    def _looks_like_caption(self, text: str) -> bool:
        """
        Heuristic check whether text looks like a photo/image caption.

        Args:
            text: Candidate caption text.

        Returns:
            bool: True if text matches caption patterns.
        """
        lower = text.lower().strip()
        for prefix in _PHOTO_CAPTION_PREFIXES:
            if lower.startswith(prefix):
                return True
        # Numbered captions: "1.", "2." etc.
        if len(lower) < 50 and (lower[:2].rstrip(".").isdigit()):
            return True
        return False

    def _save_image(self, img_bytes: bytes, filepath: Path) -> bool:
        """
        Save raw image bytes to disk with format conversion if needed.

        Args:
            img_bytes: Raw image bytes from PDF.
            filepath: Target path to save image.

        Returns:
            bool: True if saved successfully.
        """
        try:
            img = Image.open(io.BytesIO(img_bytes))

            # Normalize color mode
            if img.mode == "CMYK":
                img = img.convert("RGB")
            elif img.mode == "P":
                img = img.convert("RGBA")

            # JPEG requires RGB
            if self._image_format == "jpeg" and img.mode in ("RGBA", "LA", "P"):
                bg = Image.new("RGB", img.size, (255, 255, 255))
                if img.mode == "RGBA":
                    bg.paste(img, mask=img.split()[3])
                else:
                    bg.paste(img)
                img = bg

            save_kwargs: dict = {}
            if self._image_format == "jpeg":
                save_kwargs = {"quality": 92, "optimize": True}
            elif self._image_format == "png":
                save_kwargs = {"optimize": True}

            img.save(str(filepath), format=self._image_format.upper(), **save_kwargs)
            self._logger.debug("Saved image: %s (%dx%d)", filepath.name, img.width, img.height)
            return True

        except Exception as exc:
            self._logger.warning("Failed to save image '%s': %s", filepath, exc)
            return False

    @staticmethod
    def _hash_bytes(data: bytes) -> str:
        """
        Compute SHA-256 hash of raw bytes.

        Args:
            data: Raw bytes to hash.

        Returns:
            str: Hex digest string.
        """
        return hashlib.sha256(data).hexdigest()
