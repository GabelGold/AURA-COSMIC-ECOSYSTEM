"""
nova_pkg.core.backends — LLM backend facade.

Re-exports backend classes + select_backend from monolith until cut-over complete.
"""
from __future__ import annotations

from nova_pkg.monolith import (  # type: ignore
    AnthropicBackend,
    Backend,
    DeepSeekBackend,
    GeminiBackend,
    GrokBackend,
    GrokCliBackend,
    GroqBackend,
    LMStudioBackend,
    LlamaCppBackend,
    OfflineBackend,
    OllamaBackend,
    OpenAIBackend,
    OpenRouterBackend,
    select_backend,
)

__all__ = [
    "Backend",
    "OfflineBackend",
    "LlamaCppBackend",
    "OllamaBackend",
    "LMStudioBackend",
    "AnthropicBackend",
    "OpenAIBackend",
    "GeminiBackend",
    "GroqBackend",
    "DeepSeekBackend",
    "OpenRouterBackend",
    "GrokCliBackend",
    "GrokBackend",
    "select_backend",
]
