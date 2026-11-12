"""LLM provider seam. None is configured yet: the product launches with quick questions only.

To connect a model later, implement `AssistantProvider.answer` (give the model `tools.TOOLS` as
tool definitions and execute its calls with `tools.run_tool(shop_id, ...)`), register it in
`PROVIDERS`, and set ASSISTANT_PROVIDER / ASSISTANT_API_KEY in the environment.
"""

from __future__ import annotations

from typing import Protocol

from django.conf import settings


class AssistantProvider(Protocol):
    def answer(self, *, shop_id, question: str, language: str) -> str: ...


PROVIDERS: dict[str, type] = {}


def get_provider() -> AssistantProvider | None:
    name = (settings.ASSISTANT_PROVIDER or "none").lower()
    provider = PROVIDERS.get(name)
    if provider is None or not settings.ASSISTANT_API_KEY:
        return None
    return provider()
