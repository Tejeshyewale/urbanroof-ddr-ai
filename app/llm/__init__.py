"""
LLM package for DDR AI System.

Provides an evidence-grounded AI Reasoning Engine supporting OpenAI and Anthropic.
Features deterministic severity scoring, JSON structured output, Pydantic validation, 
caching, and hallucination prevention.
"""

from .base_llm import BaseLLMClient
from .llm_factory import LLMFactory
from .prompts import DDRPrompts
from .severity_engine import DeterministicSeverityEngine, SeverityResult
from .evidence_context import EvidenceContextBuilder
from .prompt_cache import PromptCache
from .validator import LLMValidator

__all__ = [
    "BaseLLMClient", 
    "LLMFactory", 
    "DDRPrompts",
    "DeterministicSeverityEngine",
    "SeverityResult",
    "EvidenceContextBuilder",
    "PromptCache",
    "LLMValidator",
]
