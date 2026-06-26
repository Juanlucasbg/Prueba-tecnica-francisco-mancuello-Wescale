"""The model as an injectable port.

The local stub is just one adapter behind this interface; swapping in a real API
client later is a one-line change at the composition root, and tests inject fakes
to drive the retry and QA paths deterministically.
"""
from typing import Protocol

from .llm_stub import generate as _stub_generate


class LLMClient(Protocol):
    def generate(self, prompt: str, model: str, seed: int | None = None) -> dict:
        """Return {"content", "self_confidence", "cost_usd"}. May raise on failure."""
        ...


class StubLLM:
    """Adapter over the local, network-free stub."""

    def generate(self, prompt: str, model: str, seed: int | None = None) -> dict:
        return _stub_generate(prompt, model=model, seed=seed)
