"""
LLM Output Validator.

Responsible for taking a raw string response from the LLM, parsing it as JSON,
and validating it against a Pydantic schema.

If parsing fails, it tries some regex fallback strategies.
"""

import json
import re
from typing import Type, TypeVar, Optional, Any, Dict
from pydantic import BaseModel, ValidationError

from app.utils.logger import get_logger

T = TypeVar('T', bound=BaseModel)

class LLMValidator:
    """Validates LLM outputs against Pydantic models."""

    def __init__(self) -> None:
        self._logger = get_logger(self.__class__.__name__)

    def parse_and_validate(self, response_text: str, model_cls: Type[T] = None) -> Optional[Dict[str, Any]]:
        """
        Parse JSON from text and optionally validate against a Pydantic model.
        Returns the parsed dictionary. The generator is responsible for 
        constructing the final Pydantic model using this dictionary.
        
        Args:
            response_text: Raw string from LLM.
            model_cls: Optional Pydantic model class to validate against.
            
        Returns:
            Dict[str, Any] if successful, None if parsing/validation fails.
        """
        if not response_text:
            return None

        # Clean markdown code blocks
        text = response_text.strip()
        if text.startswith("```"):
            lines = text.split("\n")
            # Remove first and last lines (``` markers)
            lines = [l for l in lines if not l.startswith("```")]
            text = "\n".join(lines).strip()

        parsed_data = None
        
        try:
            parsed_data = json.loads(text)
        except json.JSONDecodeError as e:
            self._logger.debug("Standard JSON decode failed: %s. Trying regex fallback.", e)
            # Try finding a JSON object
            json_match = re.search(r"(\{.*\}|\[.*\])", text, re.DOTALL)
            if json_match:
                try:
                    parsed_data = json.loads(json_match.group(1))
                except json.JSONDecodeError:
                    pass

        if not parsed_data:
            self._logger.warning("Failed to parse LLM response into JSON.")
            return None

        # If a Pydantic model is provided, validate against it
        if model_cls:
            try:
                # We just run model_validate to ensure it doesn't throw ValidationError
                model_cls.model_validate(parsed_data)
                return parsed_data
            except ValidationError as e:
                self._logger.warning("LLM response failed Pydantic validation: %s", e)
                return None
                
        return parsed_data
