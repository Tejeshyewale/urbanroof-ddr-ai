"""
Text cleaning and normalization utilities for DDR AI System.

Handles OCR artifacts, whitespace normalization, and common
text cleaning tasks encountered in PDF extraction.
"""

import re
import unicodedata
from typing import Optional


def fix_concatenated_camelcase(text: str) -> str:
    """
    Insert missing spaces between concatenated words like CamelCase strings
    (e.g., 'Thermalimage RBXJPGDeviceGTCCProfessional' -> 'Thermal image ...').
    """
    if not text:
        return text
    # 1. Standard camelCase (lowercase followed by uppercase)
    text = re.sub(r'([a-z])([A-Z])', r'\1 \2', text)
    # 2. Letter to Number boundary
    text = re.sub(r'([a-zA-Z])(\d)', r'\1 \2', text)
    # 3. Number to Letter boundary
    text = re.sub(r'(\d)([a-zA-Z])', r'\1 \2', text)
    
    # 4. Specific thermal data missing spaces (e.g., Thermalimage -> Thermal image)
    text = re.sub(r'Thermalimage', 'Thermal image', text, flags=re.IGNORECASE)
    text = re.sub(r'Reflectedtemperature', 'Reflected temperature', text, flags=re.IGNORECASE)
    text = re.sub(r'SerialNumber', 'Serial Number', text, flags=re.IGNORECASE)
    text = re.sub(r'GTCCProfessional', 'GTC C Professional', text, flags=re.IGNORECASE)
    
    return text



def normalize_whitespace(text: str) -> str:
    """
    Normalize all whitespace in text to single spaces.
    
    Strips leading/trailing whitespace and collapses internal
    multiple spaces/tabs/newlines into single spaces.
    
    Args:
        text: Input string with potentially messy whitespace.
    
    Returns:
        str: Text with normalized whitespace.
    
    Example:
        >>> normalize_whitespace("  Hello   World  ")
        'Hello World'
    """
    if not text:
        return ""
    text = re.sub(r"[\t\r\f\v ]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def clean_text(text: Optional[str]) -> str:
    """
    Full text cleaning pipeline for extracted PDF text.
    
    Applies:
    - Null/empty handling
    - Unicode normalization (NFKC)
    - Control character removal
    - Whitespace normalization
    - Common OCR artifact fixes
    
    Args:
        text: Raw text from PDF extraction.
    
    Returns:
        str: Cleaned text, or empty string if input is None.
    
    Example:
        >>> clean_text("  Hall\\x00way   dampness\\n\\n\\n")
        'Hallway dampness'
    """
    if not text:
        return ""

    # Unicode normalization
    text = unicodedata.normalize("NFKC", text)

    # Fix camelcase concatenations from PDF extraction
    text = fix_concatenated_camelcase(text)

    # Remove null bytes and other control characters (except newlines/tabs)
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)

    # Fix common OCR artifacts: repeated punctuation
    text = re.sub(r"\.{4,}", "...", text)
    text = re.sub(r"-{3,}", "--", text)

    # Normalize whitespace
    text = normalize_whitespace(text)

    return text


def extract_numbers_from_text(text: str) -> list:
    """
    Extract all numeric values (int and float) from a text string.
    
    Args:
        text: Input text potentially containing numbers.
    
    Returns:
        list: List of floats extracted from text.
    
    Example:
        >>> extract_numbers_from_text("Temperature: 45.6°C hotspot at 23.1°C")
        [45.6, 23.1]
    """
    pattern = r"-?\d+(?:\.\d+)?"
    return [float(m) for m in re.findall(pattern, text)]


def to_sentence_case(text: str) -> str:
    """
    Convert text to sentence case (capitalize first letter only).
    
    Args:
        text: Input text.
    
    Returns:
        str: Sentence-cased text.
    """
    if not text:
        return ""
    cleaned = text.strip()
    return cleaned[0].upper() + cleaned[1:] if len(cleaned) > 1 else cleaned.upper()


def is_meaningful_text(text: str, min_length: int = 10) -> bool:
    """
    Check if text contains meaningful content (not just whitespace/numbers).
    
    Args:
        text: Text to check.
        min_length: Minimum character count to be considered meaningful.
    
    Returns:
        bool: True if text has meaningful content.
    """
    if not text or len(text.strip()) < min_length:
        return False
    # Must have at least some alphabetic content
    alpha_count = sum(1 for c in text if c.isalpha())
    return alpha_count >= min_length // 2
