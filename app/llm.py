from functools import lru_cache

from anthropic import Anthropic

from .config import settings


@lru_cache(maxsize=1)
def client() -> Anthropic:
    return Anthropic(api_key=settings.anthropic_api_key, max_retries=3, timeout=60)


def force_tool(model: str, system: str, user: str, name: str, schema: dict,
               description: str = "Return the result.", max_tokens: int = 2000) -> dict:
    """Structured output: force the model to answer by calling a tool with a JSON schema."""
    resp = client().messages.create(
        model=model, max_tokens=max_tokens, system=system,
        tools=[{"name": name, "description": description, "input_schema": schema}],
        tool_choice={"type": "tool", "name": name},
        messages=[{"role": "user", "content": user}],
    )
    for block in resp.content:
        if block.type == "tool_use":
            return block.input
    raise RuntimeError("model did not return a tool call")
