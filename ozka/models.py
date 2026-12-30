"""Chat models. Names look like `provider:model`, for example `nvidia:z-ai/glm-5.3-flash`."""

import os
import warnings

from langchain_core.language_models import BaseChatModel
from langchain_core.rate_limiters import InMemoryRateLimiter

from ozka.config import HOME

# One limiter per provider, shared by every agent and task, kept just under the free caps:
# NVIDIA allows up to 40 requests a minute, OpenRouter 20 on its :free models.
_NVIDIA_LIMITER = InMemoryRateLimiter(requests_per_second=0.6, max_bucket_size=4)
_OPENROUTER_FREE_LIMITER = InMemoryRateLimiter(requests_per_second=0.3, max_bucket_size=3)

# NVIDIA's package warns about models it does not know yet, even when they work.
warnings.filterwarnings("ignore", module="langchain_nvidia_ai_endpoints")

MAX_TOKENS = 16_000
TIMEOUT = 180  # seconds; free endpoints can be slow on long answers


def _require_key(name: str) -> None:
    if not os.environ.get(name):
        raise SystemExit(f"{name} is not set. Put it in {HOME / '.env'}")


def make_model(name: str) -> BaseChatModel:
    provider, _, model = name.partition(":")
    if provider == "nvidia":
        from langchain_nvidia_ai_endpoints import ChatNVIDIA

        _require_key("NVIDIA_API_KEY")
        return ChatNVIDIA(
            model=model,
            max_tokens=MAX_TOKENS,
            rate_limiter=_NVIDIA_LIMITER,
            timeout=TIMEOUT,
            usage_telemetry_enabled=False,
        )
    if provider == "openrouter":
        from langchain_openrouter import ChatOpenRouter

        _require_key("OPENROUTER_API_KEY")
        limiter = _OPENROUTER_FREE_LIMITER if model.endswith(":free") else None
        return ChatOpenRouter(model=model, max_tokens=MAX_TOKENS, rate_limiter=limiter)
    raise SystemExit(f"Unknown provider in {name!r}. Use nvidia:<model> or openrouter:<model>.")
