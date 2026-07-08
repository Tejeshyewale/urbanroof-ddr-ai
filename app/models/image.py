"""
Pydantic model for extracted image metadata.
"""

from typing import Optional, Tuple
from pydantic import BaseModel, Field


class ExtractedImage(BaseModel):
    """
    Represents an image extracted from a PDF document with full metadata.
    
    Attributes:
        image_id: Unique identifier for the image.
        filename: Saved filename on disk.
        filepath: Absolute path to saved image file.
        source_pdf: Which PDF this image came from.
        page_number: Page number in source PDF (1-indexed).
        caption: Caption text associated with the image, if any.
        location_description: Human-readable location (e.g., 'Hall', 'Kitchen').
        coordinates: Bounding box (x0, y0, x1, y1) in PDF page units.
        width: Image width in pixels.
        height: Image height in pixels.
        image_type: MIME type or format (e.g., 'jpeg', 'png').
        observation_id: Linked observation ID if matched.
        is_available: Whether the image was successfully extracted.
    """

    image_id: str = Field(..., description="Unique image identifier")
    filename: str = Field(..., description="Saved filename on disk")
    filepath: str = Field(..., description="Absolute path to image file")
    source_pdf: str = Field(..., description="Source PDF filename")
    page_number: int = Field(..., description="1-indexed page number in source PDF")
    caption: Optional[str] = Field(default=None, description="Caption if found")
    location_description: Optional[str] = Field(
        default=None, description="Room or area this image belongs to"
    )
    coordinates: Optional[Tuple[float, float, float, float]] = Field(
        default=None, description="Bounding box (x0, y0, x1, y1)"
    )
    width: Optional[int] = Field(default=None, description="Image width in pixels")
    height: Optional[int] = Field(default=None, description="Image height in pixels")
    image_type: Optional[str] = Field(default=None, description="Image format")
    observation_id: Optional[str] = Field(
        default=None, description="Linked observation if matched"
    )
    is_available: bool = Field(default=True, description="Whether image exists on disk")

    class Config:
        """Pydantic config."""

        populate_by_name = True
