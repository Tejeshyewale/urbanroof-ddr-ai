"""
LLM Factory — creates the appropriate LLM client based on configuration.

Follows the Factory Pattern to decouple client creation from usage.
"""

from app.utils.logger import get_logger
from config.settings import Settings
from .base_llm import BaseLLMClient


class LLMFactory:
    """
    Factory for creating LLM client instances.
    
    Reads provider from Settings and instantiates the appropriate client.
    
    Supported providers:
    - 'openai': Uses OpenAI GPT models
    - 'anthropic': Uses Anthropic Claude models
    
    Usage:
        settings = get_settings()
        client = LLMFactory.create(settings)
        response = client.complete(system_prompt, user_prompt)
    """

    @staticmethod
    def create(settings: Settings) -> BaseLLMClient:
        """
        Create and return the appropriate LLM client.
        
        Args:
            settings: Application settings with provider config.
        
        Returns:
            BaseLLMClient: Configured LLM client instance.
        
        Raises:
            ValueError: If provider is unsupported or API key is missing.
        """
        logger = get_logger("LLMFactory")
        provider = settings.llm_provider.lower()
        logger.info("Creating LLM client: provider=%s", provider)

        if provider == "openai":
            if not settings.openai_api_key:
                raise ValueError(
                    "OPENAI_API_KEY is required when LLM_PROVIDER=openai. "
                    "Set it in .env file."
                )
            from .openai_client import OpenAIClient

            return OpenAIClient(
                api_key=settings.openai_api_key,
                model=settings.openai_model,
                temperature=settings.llm_temperature,
                max_tokens=settings.llm_max_tokens,
            )

        elif provider == "anthropic":
            if not settings.anthropic_api_key:
                raise ValueError(
                    "ANTHROPIC_API_KEY is required when LLM_PROVIDER=anthropic. "
                    "Set it in .env file."
                )
            from .anthropic_client import AnthropicClient

            return AnthropicClient(
                api_key=settings.anthropic_api_key,
                model=settings.anthropic_model,
                temperature=settings.llm_temperature,
                max_tokens=settings.llm_max_tokens,
            )

        else:
            raise ValueError(
                f"Unsupported LLM provider: '{provider}'. "
                "Use 'openai' or 'anthropic'."
            )
