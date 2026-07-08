"""
OpenAI LLM client implementation.

Uses the OpenAI Python SDK to call GPT models.
Implements the BaseLLMClient interface.
"""

from typing import Optional

from app.utils.logger import get_logger
from .base_llm import BaseLLMClient


class OpenAIClient(BaseLLMClient):
    """
    OpenAI LLM client using the official openai Python SDK.
    
    Supports all GPT models accessible via the OpenAI Chat Completions API.
    
    Usage:
        client = OpenAIClient(api_key="sk-...", model="gpt-4o")
        response = client.complete(
            system_prompt="You are an expert...",
            user_prompt="Analyze this..."
        )
    """

    def __init__(
        self,
        api_key: str,
        model: str = "gpt-4o",
        temperature: float = 0.1,
        max_tokens: int = 4096,
    ) -> None:
        """
        Initialize OpenAI client.
        
        Args:
            api_key: OpenAI API key (from OPENAI_API_KEY env var).
            model: Model name (e.g., 'gpt-4o', 'gpt-4-turbo').
            temperature: Default response temperature.
            max_tokens: Default max tokens per response.
        
        Raises:
            ImportError: If the openai package is not installed.
        """
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise ImportError(
                "openai package not installed. Run: pip install openai"
            ) from exc

        self._client = OpenAI(api_key=api_key)
        self._model = model
        self._default_temperature = temperature
        self._default_max_tokens = max_tokens
        self._logger = get_logger(self.__class__.__name__)

    @property
    def model_name(self) -> str:
        """Return the OpenAI model name."""
        return self._model

    def complete(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        json_mode: bool = False,
    ) -> str:
        """
        Call OpenAI Chat Completions API.
        
        Args:
            system_prompt: System instruction.
            user_prompt: User message.
            temperature: Override temperature (optional).
            max_tokens: Override max tokens (optional).
            json_mode: If True, enforce JSON output format.
        
        Returns:
            str: Response text from the model.
        
        Raises:
            RuntimeError: On API error.
        """
        temp = temperature if temperature is not None else self._default_temperature
        tokens = max_tokens if max_tokens is not None else self._default_max_tokens

        self._logger.debug(
            "OpenAI call: model=%s, temp=%.2f, max_tokens=%d",
            self._model,
            temp,
            tokens,
        )

        try:
            response = self._client.chat.completions.create(
                model=self._model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=temp,
                max_tokens=tokens,
                response_format={"type": "json_object"} if json_mode else None,
            )
            content = response.choices[0].message.content
            return content or ""

        except Exception as exc:
            self._logger.error("OpenAI API error: %s", exc)
            raise RuntimeError(f"OpenAI API call failed: {exc}") from exc
