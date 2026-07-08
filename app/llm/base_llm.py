"""
Abstract base class for LLM clients.

Defines the interface all LLM providers must implement.
"""

from abc import ABC, abstractmethod
from typing import Optional


class BaseLLMClient(ABC):
    """
    Abstract LLM client interface.
    
    All LLM provider implementations must inherit from this class
    and implement the `complete` method.
    
    This abstraction allows switching between OpenAI and Anthropic
    without changing calling code.
    """

    @abstractmethod
    def complete(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        json_mode: bool = False,
    ) -> str:
        """
        Send a prompt to the LLM and return the response text.
        
        Args:
            system_prompt: System instruction for the LLM.
            user_prompt: User message / task description.
            temperature: Override for response randomness (0.0-1.0).
            max_tokens: Override for max response length.
        
        Returns:
            str: LLM response text.
        
        Raises:
            RuntimeError: If the LLM call fails.
        """
        ...

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Return the model name being used."""
        ...
