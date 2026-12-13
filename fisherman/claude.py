"""Small wrapper around the Anthropic SDK.

* SETUP_MODEL runs a handful of times during setup (titles, CV, strategy).
* DAILY_MODEL is the cheap model used by the daily run, only for jobs the
  keyword rules cannot decide on their own.
"""
from __future__ import annotations

import logging
import os
from typing import Optional, Type, TypeVar

from pydantic import BaseModel

log = logging.getLogger(__name__)

SETUP_MODEL = os.environ.get("FISHERMAN_SETUP_MODEL", "claude-opus-5-5")
DAILY_MODEL = os.environ.get("FISHERMAN_DAILY_MODEL", "claude-haiku-5-5")
FALLBACK_BETA = "server-side-fallback-2026-07-01"

T = TypeVar("T", bound=BaseModel)


class ClaudeUnavailable(RuntimeError):
    pass


_client = None


def get_client(api_key: Optional[str] = None):
    global _client
    if _client is None or api_key:
        try:
            import anthropic
        except ImportError as e:  # pragma: no cover
            raise ClaudeUnavailable("The 'anthropic' package is not installed") from e
        key = api_key or os.environ.get("ANTHROPIC_API_KEY")
        if not key:
            raise ClaudeUnavailable("ANTHROPIC_API_KEY is not set")
        _client = anthropic.Anthropic(api_key=key)
    return _client


def available() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY")) or _client is not None


def ask_structured(
    prompt: str,
    schema: Type[T],
    *,
    system: str = "",
    model: str = SETUP_MODEL,
    effort: str = "medium",
    max_tokens: int = 16000,
    documents: Optional[list[dict]] = None,
) -> T:
    """Send one prompt, get back a validated Pydantic object."""
    import anthropic

    client = get_client()
    content: list[dict] = list(documents or []) + [{"type": "text", "text": prompt}]
    kwargs = dict(
        model=model,
        max_tokens=max_tokens,
        messages=[{"role": "user", "content": content}],
        output_format=schema,
        output_config={"effort": effort},
    )
    if system:
        kwargs["system"] = system

    if model.startswith(("claude-opus-5", "claude-sonnet-5-5", "claude-fable")):
        # Opt in to server-side fallback so a false-positive refusal is retried on another model.
        try:
            resp = client.beta.messages.parse(betas=[FALLBACK_BETA], fallbacks="default", **kwargs)
        except anthropic.BadRequestError as e:
            log.warning("fallbacks not accepted (%s); retrying without", e)
            resp = client.messages.parse(**kwargs)
    else:
        resp = client.messages.parse(**kwargs)

    if resp.stop_reason == "refusal":
        raise ClaudeUnavailable("Claude declined this request")
    if resp.stop_reason == "max_tokens":
        raise ClaudeUnavailable("Claude's answer was cut off (max_tokens)")
    out = resp.parsed_output
    if out is None:
        raise ClaudeUnavailable("Claude returned no structured output")
    return out
