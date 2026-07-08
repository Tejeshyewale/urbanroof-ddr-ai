"""
Anthropic (Claude) LLM client implementation.

Uses the Anthropic Python SDK to call Claude models.
Implements the BaseLLMClient interface.
"""

from typing import Optional

from app.utils.logger import get_logger
from .base_llm import BaseLLMClient


class AnthropicClient(BaseLLMClient):
    """
    Anthropic LLM client using the official anthropic Python SDK.
    
    Supports Claude 3 and Claude 3.5 models via the Anthropic Messages API.
    
    Usage:
        client = AnthropicClient(api_key="sk-ant-...", model="claude-3-5-sonnet-20241022")
        response = client.complete(
            system_prompt="You are an expert...",
            user_prompt="Analyze this..."
        )
    """

    def __init__(
        self,
        api_key: str,
        model: str = "claude-3-5-sonnet-20241022",
        temperature: float = 0.1,
        max_tokens: int = 4096,
    ) -> None:
        """
        Initialize Anthropic client.
        
        Args:
            api_key: Anthropic API key (from ANTHROPIC_API_KEY env var).
            model: Claude model name.
            temperature: Default response temperature.
            max_tokens: Default max tokens per response.
        
        Raises:
            ImportError: If the anthropic package is not installed.
        """
        try:
            import anthropic as anthropic_sdk
        except ImportError as exc:
            raise ImportError(
                "anthropic package not installed. Run: pip install anthropic"
            ) from exc

        self._client = anthropic_sdk.Anthropic(api_key=api_key)
        self._model = model
        self._default_temperature = temperature
        self._default_max_tokens = max_tokens
        self._logger = get_logger(self.__class__.__name__)

    @property
    def model_name(self) -> str:
        """Return the Anthropic model name."""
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
        Call Anthropic Messages API.
        
        Args:
            system_prompt: System instruction.
            user_prompt: User message.
            temperature: Override temperature (optional).
            max_tokens: Override max tokens (optional).
            json_mode: If True, indicates JSON output is expected (Anthropic handles via prompt).
        
        Returns:
            str: Response text from Claude.
        
        Raises:
            RuntimeError: On API error.
        """
        temp = temperature if temperature is not None else self._default_temperature
        tokens = max_tokens if max_tokens is not None else self._default_max_tokens

        self._logger.debug(
            "Anthropic call: model=%s, temp=%.2f, max_tokens=%d",
            self._model,
            temp,
            tokens,
        )

        try:
            message = self._client.messages.create(
                model=self._model,
                max_tokens=tokens,
                temperature=temp,
                system=system_prompt,
                messages=[
                    {"role": "user", "content": user_prompt},
                ],
            )
            # Extract text content from response
            content_blocks = message.content
            text_parts = [
                block.text
                for block in content_blocks
                if hasattr(block, "text")
            ]
            return "\n".join(text_parts)

        except Exception as exc:
            self._logger.error("Anthropic API error: %s", exc)
            raise RuntimeError(f"Anthropic API call failed: {exc}") from exc
