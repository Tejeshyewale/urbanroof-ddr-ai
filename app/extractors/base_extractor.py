"""
Abstract base class for all PDF extractors.

Defines the interface that all extractors must implement.
"""

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from app.utils.logger import get_logger


class BaseExtractor(ABC):
    """
    Abstract base for all PDF extraction components.
    
    Provides common functionality:
    - File validation
    - Logging
    - Error handling interface
    
    All extractors must implement the `extract` method.
    """

    def __init__(self) -> None:
        """Initialize extractor with a module-level logger."""
        self._logger = get_logger(self.__class__.__name__)

    def validate_pdf(self, pdf_path: str) -> Path:
        """
        Validate that the given path points to an existing PDF file.
        
        Args:
            pdf_path: Path to the PDF file.
        
        Returns:
            Path: Resolved pathlib Path object.
        
        Raises:
            FileNotFoundError: If the file does not exist.
            ValueError: If the file is not a PDF.
        """
        path = Path(pdf_path).resolve()
        if not path.exists():
            raise FileNotFoundError(f"PDF not found: {path}")
        if path.suffix.lower() != ".pdf":
            raise ValueError(f"File is not a PDF: {path}")
        return path

    @abstractmethod
    def extract(self, pdf_path: str, **kwargs: Any) -> Any:
        """
        Extract content from the given PDF file.
        
        Args:
            pdf_path: Path to the source PDF.
            **kwargs: Additional extraction parameters.
        
        Returns:
            Any: Extracted content (type defined by subclass).
        """
        ...
