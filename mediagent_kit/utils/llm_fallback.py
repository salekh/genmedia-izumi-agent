# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Gemini 4 text-model configuration, thinking levels, and runtime fallback.

Gemini 4 models (`gemini-4-neon`, `gemini-4-hydrogen`) are served only from
Vertex AI's ``global`` endpoint (regional endpoints such as ``us-central1``
return ``404 NOT_FOUND``). This module centralizes:

- Endpoint routing (`requires_global_endpoint`)
- `ThinkingConfig` construction (`build_thinking_config`), including ``XHIGH``
- Transient/availability error classification (`is_fallback_eligible_error`)
- Ordered `(model, thinking_level)` fallback chain resolution
- `FallbackGemini`, a `cloudpickle`-safe ADK `Gemini` subclass that binds
  Vertex AI calls to ``location="global"`` and fails over cleanly across
  `(model, thinking_level)` candidates.
"""

from __future__ import annotations

import asyncio
import inspect
import logging
import os
import warnings
from functools import cached_property
from typing import Any, AsyncGenerator, Final, Mapping, Sequence

import httpx
from google.adk.models import Gemini
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.genai import Client, types
from pydantic import Field

logger = logging.getLogger(__name__)

PRIMARY_TEXT_MODEL: Final = "gemini-4-neon"
FALLBACK_TEXT_MODEL: Final = "gemini-4-hydrogen"
DEFAULT_TEXT_THINKING_LEVEL: Final = "XHIGH"

# Narrative / creative / prompt-engineering stack:
#   1. gemini-4-neon (XHIGH)
#   2. gemini-4-hydrogen (XHIGH)
#   3. gemini-4-hydrogen (HIGH)
NARRATIVE_FALLBACK_CHAIN: Final[tuple[tuple[str, str], ...]] = (
    ("gemini-4-neon", "XHIGH"),
    ("gemini-4-hydrogen", "XHIGH"),
    ("gemini-4-hydrogen", "HIGH"),
)

# Fast deterministic tool-dispatch / routing / pass-through gate stack
# (live-probed: gemini-4-hydrogen rejects MINIMAL with 400 INVALID_ARGUMENT,
# while LOW/MEDIUM succeed in ~1.4-1.6s).
ORCHESTRATION_FALLBACK_CHAIN: Final[tuple[tuple[str, str], ...]] = (
    ("gemini-4-hydrogen", "LOW"),
    ("gemini-4-hydrogen", "MEDIUM"),
    ("gemini-4-neon", "LOW"),
)

_FALLBACK_HTTP_CODES: Final[frozenset[int]] = frozenset(
    {403, 404, 408, 429, 500, 502, 503, 504}
)
_FALLBACK_ERROR_MARKERS: Final[tuple[str, ...]] = (
    "resource_exhausted",
    "deadline_exceeded",
    "unavailable",
    "not_found",
    "permission_denied",
    "too many requests",
    "rate limit",
    "overloaded",
    "timed out",
    "timeout",
    "429",
    "404",
    "403",
    "500",
    "502",
    "503",
    "504",
)
_FALLBACK_EXCEPTION_CLASS_MARKERS: Final[tuple[str, ...]] = (
    "timeout",
    "deadlineexceeded",
    "resourceexhausted",
    "serviceunavailable",
    "toomanyrequests",
    "immediateretriableapierror",
)


def requires_global_endpoint(model: str | None) -> bool:
    """Returns True for Vertex AI models served only on the ``global`` endpoint."""
    if not model:
        return False
    lowered = model.lower()
    return (
        "preview" in lowered
        or "nano-banana" in lowered
        or lowered.startswith(("gemini-3", "gemini-4"))
    )


def build_thinking_config(
    thinking_level: str | None = None,
    *,
    include_thoughts: bool = False,
    thinking_budget: int | None = None,
) -> types.ThinkingConfig:
    """Builds a ``ThinkingConfig``, allowing ``XHIGH`` cleanly across SDK versions.

    ``google-genai`` <= 2.13 emits a ``UserWarning`` when ``thinking_level`` is
    ``"XHIGH"`` because the local ``ThinkingLevel`` enum stops at ``HIGH``, but
    passes the literal string through to Vertex AI where ``gemini-4-neon`` and
    ``gemini-4-hydrogen`` accept and execute it.
    """
    kwargs: dict[str, Any] = {}
    if thinking_level:
        kwargs["thinking_level"] = str(thinking_level).strip().upper()
    if include_thoughts:
        kwargs["include_thoughts"] = True
    if thinking_budget is not None:
        kwargs["thinking_budget"] = thinking_budget
    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore",
            message=r".*is not a valid ThinkingLevel.*",
            category=UserWarning,
        )
        return types.ThinkingConfig(**kwargs)


def _extract_status_code(exc: BaseException) -> int | None:
    for attr in ("code", "status_code"):
        val = getattr(exc, attr, None)
        if isinstance(val, int):
            return val
    resp = getattr(exc, "response", None)
    if resp is not None:
        val = getattr(resp, "status_code", None)
        if isinstance(val, int):
            return val
    return None


def is_fallback_eligible_error(exc: BaseException) -> bool:
    """Returns True when ``exc`` warrants failing over to the next candidate."""
    if isinstance(
        exc,
        (
            TimeoutError,
            asyncio.TimeoutError,
            ConnectionError,
            httpx.TimeoutException,
            httpx.TransportError,
        ),
    ):
        return True

    cls_name = type(exc).__name__.lower()
    if any(marker in cls_name for marker in _FALLBACK_EXCEPTION_CLASS_MARKERS):
        return True

    code = _extract_status_code(exc)
    msg = str(exc).lower()
    if code in _FALLBACK_HTTP_CODES:
        return True
    if code == 400 and ("thinking_level" in msg or "thinking level" in msg):
        return True

    if any(marker in msg for marker in _FALLBACK_ERROR_MARKERS):
        return True

    return False


def _parse_chain_entries(
    raw_chain: Any, default_level: str | None
) -> list[tuple[str, str | None]]:
    parsed: list[tuple[str, str | None]] = []
    if not isinstance(raw_chain, (list, tuple)):
        return parsed
    for item in raw_chain:
        model: str | None = None
        level: str | None = default_level
        if isinstance(item, Mapping):
            model = str(item.get("model") or "").strip() or None
            raw_lvl = item.get("thinking_level")
            level = str(raw_lvl).strip().upper() if raw_lvl else default_level
        elif isinstance(item, (list, tuple)) and item:
            model = str(item[0] or "").strip() or None
            if len(item) > 1 and item[1]:
                level = str(item[1]).strip().upper()
        elif isinstance(item, str) and item.strip():
            model = item.strip()
        if model:
            pair = (model, level)
            if pair not in parsed:
                parsed.append(pair)
    return parsed


def resolve_text_fallback_chain(
    text_config: Mapping[str, Any] | None = None,
    *,
    explicit_model: str | None = None,
    purpose: str | None = None,
    explicit_thinking_level: str | None = None,
) -> list[tuple[str, str | None]]:
    """Resolves the ordered list of ``(model, thinking_level)`` candidates.

    Honors explicit caller ``model`` and ``purpose`` overrides (e.g. unit tests
    or targeted per-purpose routing) without silently discarding them.
    """
    cfg = dict(text_config or {})
    default_model = str(cfg.get("default") or PRIMARY_TEXT_MODEL)
    raw_default_level = cfg.get("thinking_level")
    default_level = (
        str(raw_default_level).strip().upper()
        if raw_default_level
        else (
            DEFAULT_TEXT_THINKING_LEVEL
            if default_model.startswith("gemini-4")
            else None
        )
    )
    normalized_explicit_level = (
        str(explicit_thinking_level).strip().upper()
        if explicit_thinking_level
        else None
    )

    configured_chain = _parse_chain_entries(cfg.get("fallback_chain"), default_level)
    if not configured_chain:
        if default_model == PRIMARY_TEXT_MODEL:
            configured_chain = list(NARRATIVE_FALLBACK_CHAIN)
        else:
            configured_chain = [(default_model, default_level)]

    if explicit_model:
        head_level = (
            normalized_explicit_level
            if normalized_explicit_level is not None
            else (
                configured_chain[0][1]
                if configured_chain and configured_chain[0][0] == explicit_model
                else None
            )
        )
        chain: list[tuple[str, str | None]] = [(explicit_model, head_level)]
        if configured_chain and configured_chain[0][0] == explicit_model:
            for cand in configured_chain[1:]:
                if cand not in chain:
                    chain.append(cand)
        return chain

    # Purpose-specific override (ignore reserved metadata/chain keys).
    reserved = {"default", "thinking_level", "fallback_chain", "_compatible_models"}
    if purpose and purpose not in reserved and isinstance(cfg.get(purpose), str):
        purpose_model = str(cfg[purpose]).strip()
        if purpose_model and purpose_model != default_model:
            return [(purpose_model, normalized_explicit_level)]

    if normalized_explicit_level is not None and configured_chain:
        head_model = configured_chain[0][0]
        updated = [(head_model, normalized_explicit_level)]
        for cand in configured_chain[1:]:
            if cand not in updated:
                updated.append(cand)
        return updated

    return configured_chain


def _default_retry_options() -> types.HttpRetryOptions:
    # Keep per-candidate retries tight so transient single blips recover
    # quickly while sustained 429/503s fail over promptly to the next candidate.
    return types.HttpRetryOptions(attempts=2, initial_delay=1, max_delay=2)


class FallbackGemini(Gemini):
    """ADK ``Gemini`` wrapper with explicit ``global`` routing and fallback.

    Walks ``[(self.model, self.thinking_level), *self.fallback_chain]`` on
    availability, quota, permission, missing-model, or timeout errors before
    any response chunk has been yielded to the caller.
    """

    model: str = PRIMARY_TEXT_MODEL
    thinking_level: str = DEFAULT_TEXT_THINKING_LEVEL
    fallback_chain: tuple[tuple[str, str], ...] = NARRATIVE_FALLBACK_CHAIN[1:]
    vertex_location: str = "global"
    retry_options: types.HttpRetryOptions | None = Field(
        default_factory=_default_retry_options
    )

    def candidate_chain(self) -> list[tuple[str, str]]:
        """Returns the deduplicated ordered ``(model, thinking_level)`` pairs."""
        seen: list[tuple[str, str]] = []
        for m, lvl in ((self.model, self.thinking_level), *self.fallback_chain):
            pair = (str(m).strip(), str(lvl).strip().upper())
            if pair[0] and pair not in seen:
                seen.append(pair)
        return seen

    def __getstate__(self) -> dict[str, Any]:
        """Drops cached ``genai.Client`` instances before ``cloudpickle``."""
        state = super().__getstate__() if hasattr(super(), "__getstate__") else {}
        if isinstance(state, dict):
            inst_dict = state.get("__dict__")
            if isinstance(inst_dict, dict):
                cleaned = dict(inst_dict)
                for attr in (
                    "api_client",
                    "_live_api_client",
                    "_api_backend",
                    "_live_api_version",
                ):
                    cleaned.pop(attr, None)
                state = dict(state, __dict__=cleaned)
        return state

    @cached_property
    def api_client(self) -> Client:
        """Builds a ``genai.Client`` bound to ``vertex_location`` (``global``).

        Compatible with both ``google-adk==1.x`` (``self.base_url``) and
        ``google-adk>=2.x`` (``self._base_url_and_api_version``), as well as
        callable or dict-valued ``_tracking_headers``.
        """
        base_url_and_version = getattr(self, "_base_url_and_api_version", None)
        if base_url_and_version is not None:
            base_url, api_version = base_url_and_version
        else:
            base_url, api_version = getattr(self, "base_url", None), None

        tracking = getattr(self, "_tracking_headers", None)
        headers = (
            tracking() if callable(tracking) else (dict(tracking) if tracking else {})
        )

        http_opts: dict[str, Any] = {
            "headers": headers,
            "retry_options": self.retry_options,
        }
        if base_url:
            http_opts["base_url"] = base_url
        if api_version:
            http_opts["api_version"] = api_version

        kwargs: dict[str, Any] = {"http_options": types.HttpOptions(**http_opts)}
        use_vertex = os.environ.get("GOOGLE_GENAI_USE_VERTEXAI", "true").lower() in (
            "true",
            "1",
            "yes",
        )
        has_api_key = bool(
            os.environ.get("GOOGLE_API_KEY") or os.environ.get("GEMINI_API_KEY")
        )
        if use_vertex or not has_api_key or self.model.startswith("projects/"):
            kwargs["vertexai"] = True
            project = (
                os.environ.get("GOOGLE_CLOUD_PROJECT")
                or os.environ.get("IZUMI_PROJECT_ID")
                or os.environ.get("PROJECT_ID")
            )
            if project:
                kwargs["project"] = project
            needs_global = any(
                requires_global_endpoint(m) for m, _ in self.candidate_chain()
            )
            kwargs["location"] = (
                "global"
                if needs_global
                else (
                    self.vertex_location
                    or os.environ.get("GOOGLE_CLOUD_LOCATION")
                    or "global"
                )
            )

        if (
            self.model.startswith("projects/")
            and isinstance(Client, type)
            and "enterprise" in inspect.signature(Client.__init__).parameters
        ):
            kwargs["enterprise"] = True

        return Client(**kwargs)

    @staticmethod
    def _prepare_attempt_request(
        llm_request: LlmRequest, model: str, thinking_level: str
    ) -> LlmRequest:
        attempt_req = llm_request.model_copy(deep=False)
        attempt_req.model = model
        if llm_request.config is not None:
            cfg = llm_request.config.model_copy(deep=True)
        else:
            cfg = types.GenerateContentConfig()

        existing_tc = getattr(cfg, "thinking_config", None)
        include_thoughts = bool(getattr(existing_tc, "include_thoughts", False))
        thinking_budget = getattr(existing_tc, "thinking_budget", None)
        cfg.thinking_config = build_thinking_config(
            thinking_level,
            include_thoughts=include_thoughts,
            thinking_budget=thinking_budget,
        )
        attempt_req.config = cfg
        return attempt_req

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        candidates = self.candidate_chain()
        last_exc: BaseException | None = None

        for idx, (cand_model, cand_level) in enumerate(candidates, start=1):
            attempt_req = self._prepare_attempt_request(
                llm_request, cand_model, cand_level
            )
            yielded_any = False
            try:
                async for response in super().generate_content_async(
                    attempt_req, stream=stream
                ):
                    if not yielded_any:
                        logger.info(
                            "FallbackGemini served request via model=%s "
                            "thinking_level=%s location=%s (candidate %d/%d)",
                            cand_model,
                            cand_level,
                            self.vertex_location,
                            idx,
                            len(candidates),
                        )
                        yielded_any = True
                    yield response
                return
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                if (
                    yielded_any
                    or idx >= len(candidates)
                    or not is_fallback_eligible_error(exc)
                ):
                    raise
                next_model, next_level = candidates[idx]
                logger.warning(
                    "FallbackGemini candidate %d/%d failed "
                    "(model=%s thinking_level=%s err=%s: %s); falling back to "
                    "model=%s thinking_level=%s",
                    idx,
                    len(candidates),
                    cand_model,
                    cand_level,
                    type(exc).__name__,
                    str(exc)[:240],
                    next_model,
                    next_level,
                )

        if last_exc is not None:  # pragma: no cover
            raise last_exc


def make_fallback_gemini(
    chain: Sequence[tuple[str, str]],
    *,
    vertex_location: str = "global",
) -> FallbackGemini:
    """Constructs a ``FallbackGemini`` from an ordered ``(model, level)`` chain."""
    if not chain:
        raise ValueError(
            "Fallback chain must contain at least one (model, level) pair."
        )
    primary_model, primary_level = chain[0]
    rest = tuple((str(m), str(lvl).upper()) for m, lvl in chain[1:])
    return FallbackGemini(
        model=str(primary_model),
        thinking_level=str(primary_level).upper(),
        fallback_chain=rest,
        vertex_location=vertex_location,
    )
