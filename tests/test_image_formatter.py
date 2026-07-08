"""
Unit tests for Image Formatter.
"""
import pytest
from pathlib import Path
from PIL import Image
from app.utils.image_formatter import ImageFormatter

def test_image_formatter_missing_file():
    formatter = ImageFormatter()
    result = formatter.validate_and_format("non_existent_file.jpg")
    assert result is None

def test_image_formatter_resizing(tmp_path):
    formatter = ImageFormatter(max_width=100)
    
    img_path = tmp_path / "test.jpg"
    img = Image.new('RGB', (200, 200), color = 'red')
    img.save(img_path)
    
    formatted_path = formatter.validate_and_format(str(img_path))
    assert formatted_path is not None
    assert "formatted" in formatted_path
    
    # Verify resize
    with Image.open(formatted_path) as resized:
        assert resized.size[0] == 100
        assert resized.size[1] == 100
