"""
Unique ID generator utility for DDR AI System.

Uses UUIDs internally but exposes human-readable short IDs.
"""

import uuid
from typing import Optional


def generate_id(prefix: Optional[str] = None) -> str:
    """
    Generate a unique identifier string.
    
    Args:
        prefix: Optional prefix to prepend (e.g., 'obs', 'img', 'area').
    
    Returns:
        str: Unique identifier like 'obs_a3f1c2d4' or 'a3f1c2d4'.
    
    Example:
        >>> generate_id("img")
        'img_3f2a1b4c'
        >>> generate_id()
        '3f2a1b4c'
    """
    short_id = uuid.uuid4().hex[:8]
    if prefix:
        return f"{prefix}_{short_id}"
    return short_id


def generate_report_id() -> str:
    """
    Generate a full UUID-based report identifier.
    
    Returns:
        str: Full UUID string for report identification.
    """
    return str(uuid.uuid4())
