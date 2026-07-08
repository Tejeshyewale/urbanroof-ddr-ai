"""
Comprehensive tests for ImageExtractor.
"""

import hashlib
import io
import os
from pathlib import Path
from typing import List
from unittest.mock import MagicMock, patch

import pytest

from app.extractors.image_extractor import ImageExtractor
from app.models.image import ExtractedImage


class TestImageExtractor:
    """Tests for ImageExtractor class."""

    def setup_method(self, tmp_path_factory):
        """Create a temporary output directory."""
        self._tmp = None

    def _make_extractor(self, tmp_path: Path) -> ImageExtractor:
        return ImageExtractor(
            output_dir=str(tmp_path / "images"),
            min_width=10,
            min_height=10,
            image_format="png",
        )

    def test_init_creates_output_dir(self, tmp_path):
        """ImageExtractor should create output directory on init."""
        target = tmp_path / "my_images"
        assert not target.exists()
        ImageExtractor(output_dir=str(target))
        assert target.is_dir()

    def test_raises_on_missing_pdf(self, tmp_path):
        """Should raise FileNotFoundError for missing PDF."""
        extractor = self._make_extractor(tmp_path)
        with pytest.raises(FileNotFoundError):
            extractor.extract("nonexistent.pdf")

    def test_raises_on_non_pdf(self, tmp_path):
        """Should raise ValueError for non-PDF files."""
        extractor = self._make_extractor(tmp_path)
        txt = tmp_path / "test.txt"
        txt.write_text("not a pdf")
        with pytest.raises(ValueError):
            extractor.extract(str(txt))

    def test_extract_returns_list(self, tmp_path, sample_inspection_pdf):
        """extract() should return a list."""
        extractor = self._make_extractor(tmp_path)
        result = extractor.extract(sample_inspection_pdf)
        assert isinstance(result, list)

    def test_extracted_images_are_available(self, tmp_path, sample_inspection_pdf):
        """Extracted images should be marked as available."""
        extractor = self._make_extractor(tmp_path)
        images = extractor.extract(sample_inspection_pdf)
        for img in images:
            assert isinstance(img, ExtractedImage)
            # If image was saved, it should be available
            if img.filepath and Path(img.filepath).exists():
                assert img.is_available

    def test_images_have_unique_ids(self, tmp_path, sample_inspection_pdf):
        """All extracted images should have unique IDs."""
        extractor = self._make_extractor(tmp_path)
        images = extractor.extract(sample_inspection_pdf)
        if images:
            ids = [img.image_id for img in images]
            assert len(ids) == len(set(ids))

    def test_caption_detection_below(self, tmp_path):
        """_find_caption should detect text directly below image."""
        extractor = self._make_extractor(tmp_path)
        # Simulate text blocks: one at y=200 (below image y1=180)
        text_blocks = [
            (50, 200, 300, 215, "Photo 1: Hall dampness", 0, 0),
            (50, 50, 300, 60, "Some header text", 0, 0),
        ]
        bbox = (50, 100, 300, 180)  # image bbox
        caption = extractor._find_caption(text_blocks, bbox, page_height=800)
        assert caption is not None
        assert "Photo 1" in caption

    def test_caption_detection_none_when_far(self, tmp_path):
        """_find_caption should return None when no text nearby."""
        extractor = self._make_extractor(tmp_path)
        text_blocks = [
            (50, 400, 300, 415, "Far away text", 0, 0),  # 220px below
        ]
        bbox = (50, 100, 300, 180)
        caption = extractor._find_caption(text_blocks, bbox, page_height=800)
        assert caption is None

    def test_looks_like_caption_photo(self, tmp_path):
        """_looks_like_caption should recognize 'photo' prefix."""
        extractor = self._make_extractor(tmp_path)
        assert extractor._looks_like_caption("Photo 1: Kitchen leak")
        assert extractor._looks_like_caption("thermal image of hall")
        assert extractor._looks_like_caption("Fig. 3 showing damage")

    def test_looks_like_caption_false(self, tmp_path):
        """Long non-caption text should not be detected as caption."""
        extractor = self._make_extractor(tmp_path)
        assert not extractor._looks_like_caption(
            "This is a very long property description that goes on and on and on"
        )

    def test_hash_bytes(self, tmp_path):
        """_hash_bytes should return consistent SHA-256 hex string."""
        data = b"test data"
        extractor = self._make_extractor(tmp_path)
        result = extractor._hash_bytes(data)
        expected = hashlib.sha256(data).hexdigest()
        assert result == expected
        assert len(result) == 64


class TestImageSaving:
    """Tests for image saving logic."""

    def test_save_png_image(self, tmp_path):
        """Should save a valid PNG without error."""
        from PIL import Image

        extractor = ImageExtractor(
            output_dir=str(tmp_path),
            image_format="png",
        )

        img = Image.new("RGB", (100, 100), color=(255, 0, 0))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        img_bytes = buf.getvalue()

        filepath = tmp_path / "test.png"
        result = extractor._save_image(img_bytes, filepath)
        assert result is True
        assert filepath.exists()

    def test_save_cmyk_converts_to_rgb(self, tmp_path):
        """CMYK images should be converted to RGB before saving."""
        from PIL import Image

        extractor = ImageExtractor(
            output_dir=str(tmp_path),
            image_format="png",
        )

        img = Image.new("CMYK", (50, 50), (0, 0, 0, 0))
        buf = io.BytesIO()
        img.save(buf, format="JPEG")  # CMYK saved as JPEG
        img_bytes = buf.getvalue()

        filepath = tmp_path / "cmyk_test.png"
        result = extractor._save_image(img_bytes, filepath)
        assert result is True

    def test_save_returns_false_on_corrupt_bytes(self, tmp_path):
        """Should return False when saving corrupt image bytes."""
        extractor = ImageExtractor(output_dir=str(tmp_path))
        filepath = tmp_path / "corrupt.png"
        result = extractor._save_image(b"not an image at all", filepath)
        assert result is False
