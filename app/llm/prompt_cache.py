"""
Prompt Cache for DDR AI System.

Calculates SHA-256 hash of the evidence JSON. If the evidence hasn't changed,
returns the cached LLM response. Prevents redundant API calls.
"""

import hashlib
import json
import os
from pathlib import Path
from typing import Optional, Any, Dict

from app.utils.logger import get_logger

class PromptCache:
    """
    Caches LLM responses based on evidence JSON hash.
    """

    def __init__(self, cache_dir: str = ".cache/llm") -> None:
        """
        Initialize the PromptCache.
        
        Args:
            cache_dir: Directory to store cache files.
        """
        self._cache_dir = Path(cache_dir)
        self._cache_dir.mkdir(parents=True, exist_ok=True)
        self._logger = get_logger(self.__class__.__name__)
        
    def _get_hash(self, evidence_json: str) -> str:
        """Calculate SHA-256 hash of the input string."""
        return hashlib.sha256(evidence_json.encode("utf-8")).hexdigest()

    def get(self, evidence_json: str) -> Optional[Dict[str, Any]]:
        """
        Retrieve cached response if available.
        
        Args:
            evidence_json: The evidence context JSON string.
            
        Returns:
            Dict or None if not found.
        """
        cache_key = self._get_hash(evidence_json)
        cache_file = self._cache_dir / f"{cache_key}.json"
        
        if cache_file.exists():
            try:
                with open(cache_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self._logger.debug("PromptCache hit for hash: %s", cache_key[:8])
                return data
            except Exception as e:
                self._logger.warning("Failed to read cache file %s: %s", cache_file, e)
                
        return None

    def set(self, evidence_json: str, response_data: Dict[str, Any]) -> None:
        """
        Save response to cache.
        
        Args:
            evidence_json: The evidence context JSON string.
            response_data: The parsed JSON response from the LLM.
        """
        cache_key = self._get_hash(evidence_json)
        cache_file = self._cache_dir / f"{cache_key}.json"
        
        try:
            with open(cache_file, "w", encoding="utf-8") as f:
                json.dump(response_data, f, indent=2, ensure_ascii=False)
            self._logger.debug("PromptCache saved for hash: %s", cache_key[:8])
        except Exception as e:
            self._logger.warning("Failed to write cache file %s: %s", cache_file, e)
