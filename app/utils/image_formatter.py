"""
Image Formatter for DDR Reports.

Validates and compresses images before insertion into the report.
Ensures images are not corrupted, maintains aspect ratio, and optimizes size.
"""

import os
from pathlib import Path
from typing import Tuple, Optional
from PIL import Image

from app.utils.logger import get_logger

class ImageFormatter:
    """Handles image validation, compression, and formatting."""
    
    def __init__(self, max_width: int = 1600) -> None:
        """
        Initialize ImageFormatter.
        
        Args:
            max_width: Maximum width in pixels to compress to.
        """
        self._max_width = max_width
        self._logger = get_logger(self.__class__.__name__)
        
    def validate_and_format(self, image_path: str) -> Optional[str]:
        """
        Validate an image and create a formatted/compressed copy if needed.
        
        Args:
            image_path: Path to the original image.
            
        Returns:
            str: Path to the formatted image ready for insertion, or None if invalid.
        """
        path = Path(image_path)
        
        if not path.exists():
            self._logger.warning("Image missing: %s", image_path)
            return None
            
        if path.stat().st_size == 0:
            self._logger.warning("Image is 0 bytes: %s", image_path)
            return None
            
        try:
            with Image.open(path) as img:
                img.verify()  # Check for corruption
        except Exception as e:
            self._logger.warning("Image corrupted or unreadable: %s (%s)", image_path, e)
            return None
            
        # Re-open for processing (verify() closes/limits the object)
        try:
            with Image.open(path) as img:
                # Convert to RGB if needed (python-docx doesn't like some formats)
                if img.mode not in ('RGB', 'RGBA'):
                    img = img.convert('RGB')
                    
                width, height = img.size
                
                # Resize if it exceeds max_width
                if width > self._max_width:
                    ratio = self._max_width / float(width)
                    new_height = int(height * ratio)
                    img = img.resize((self._max_width, new_height), Image.Resampling.LANCZOS)
                    self._logger.debug("Resized image %s to %dx%d", path.name, self._max_width, new_height)
                
                # Save formatted version next to the original
                formatted_dir = path.parent / "formatted"
                formatted_dir.mkdir(exist_ok=True)
                
                formatted_path = formatted_dir / f"{path.stem}_fmt.jpg"
                
                # Convert RGBA to RGB for JPEG save
                if img.mode == 'RGBA':
                    background = Image.new("RGB", img.size, (255, 255, 255))
                    background.paste(img, mask=img.split()[3])
                    img = background
                    
                img.save(formatted_path, "JPEG", quality=85)
                return str(formatted_path)
                
        except Exception as e:
            self._logger.error("Failed to process image %s: %s", image_path, e)
            return None
