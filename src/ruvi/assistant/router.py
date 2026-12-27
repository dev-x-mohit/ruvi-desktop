"""Intelligent escalation router implementing Local, Auto, and Advanced policies."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass

from ruvi.assistant.providers import (
    AntigravityAdapter,
    LLMProvider,
    OllamaProvider,
    OpenAICompatibleProvider,
    ResearchProvider,
)
from ruvi.settings import RuviSettings

logger = logging.getLogger("ruvi.router")

_CURRENT_INFO_PAT = re.compile(
    r"\b(latest|current|recent|today'?s|202[5-9]|news|release|price|pricing|research|search the web)\b",
    re.I,
)
_COMPLEX_CODING_PAT = re.compile(
    r"\b(multi-file|refactor|repository|across the codebase|diagnose.*bug|test failures)\b",
    re.I,
)
_COMPLEX_REASONING_PAT = re.compile(
    r"\b(architectural alternatives|large technical design|implementation plan|deeply analyze|trade-?offs)\b",
    re.I,
)


@dataclass
class RouteDecision:
    """Observable routing decision before executing a provider."""

    route_kind: str  # "local" | "research" | "advanced" | "coding_handoff" | "unconfigured"
    primary_provider: LLMProvider | None
    fallback_provider: LLMProvider | None = None
    requires_remote_consent: bool = False
    reason: str = ""


class IntelligenceRouter:
    """Routes non-deterministic queries across Local, Research, and Advanced providers."""

    MAX_ESCALATION_DEPTH = 1

    def __init__(
        self,
        local_provider: LLMProvider | None = None,
        advanced_provider: LLMProvider | None = None,
        research_provider: ResearchProvider | None = None,
        antigravity_adapter: AntigravityAdapter | None = None,
    ) -> None:
        self._local_override = local_provider
        self._advanced_override = advanced_provider
        self._research_override = research_provider
        self.antigravity = antigravity_adapter or AntigravityAdapter()

    def build_local(self, settings: RuviSettings) -> LLMProvider | None:
        if self._local_override is not None:
            return self._local_override
        if settings.ollama_enabled:
            return OllamaProvider(settings.ollama_url, settings.ollama_model)
        return None

    def build_advanced(self, settings: RuviSettings) -> LLMProvider | None:
        if self._advanced_override is not None:
            return self._advanced_override
        if settings.remote_enabled and settings.remote_endpoint:
            return OpenAICompatibleProvider(
                endpoint=settings.remote_endpoint,
                model=settings.remote_model,
                enabled=True,
            )
        return None

    def build_research(self, settings: RuviSettings) -> ResearchProvider:
        if self._research_override is not None:
            return self._research_override
        return ResearchProvider(enabled=settings.research_enabled)

    def decide(self, user_text: str, settings: RuviSettings) -> RouteDecision:
        """Select provider route based on mode, request signals, and privacy rules."""
        mode = settings.intelligence_mode
        local = self.build_local(settings)
        advanced = self.build_advanced(settings)
        research = self.build_research(settings)

        # Rule E: Complex coding / repo modifications -> structured handoff if Antigravity unavailable
        if _COMPLEX_CODING_PAT.search(user_text):
            ag_info = self.antigravity.health_check()
            if not ag_info.available and mode != "advanced":
                logger.info("Route=coding_handoff (Antigravity unavailable)")
                return RouteDecision(
                    route_kind="coding_handoff",
                    primary_provider=local,
                    reason=ag_info.detail,
                )

        # LOCAL mode: strictly local, never calls remote providers
        if mode == "local":
            logger.info("Route=local (LOCAL mode)")
            return RouteDecision(
                route_kind="local",
                primary_provider=local,
                fallback_provider=None,
                requires_remote_consent=False,
                reason="Local mode active; no external calls permitted.",
            )

        # ADVANCED mode: explicitly use configured advanced provider
        if mode == "advanced":
            if advanced is None or not advanced.health_check().available:
                return RouteDecision(
                    route_kind="unconfigured",
                    primary_provider=None,
                    reason="Advanced mode selected, but no healthy advanced provider is configured.",
                )
            logger.info("Route=advanced (ADVANCED mode)")
            return RouteDecision(
                route_kind="advanced",
                primary_provider=advanced,
                fallback_provider=None,
                requires_remote_consent=settings.confirm_remote_escalation,
                reason="Explicitly using configured advanced provider.",
            )

        # AUTO mode
        # Rule C: Current information -> ResearchProvider only if enabled & healthy
        if _CURRENT_INFO_PAT.search(user_text):
            if research.health_check().available:
                logger.info("Route=research (AUTO mode)")
                return RouteDecision(
                    route_kind="research",
                    primary_provider=research,
                    fallback_provider=local,
                    requires_remote_consent=settings.confirm_remote_escalation,
                    reason="Current information requested; using Research provider.",
                )
            logger.info("Route=local (Research unavailable in AUTO mode)")
            return RouteDecision(
                route_kind="local",
                primary_provider=local,
                fallback_provider=None,
                requires_remote_consent=False,
                reason="Research provider is disabled or unavailable; falling back to local.",
            )

        # Rule A / B / D: Local first; allow bounded 1-step escalation to advanced if local fails
        fallback = advanced if (advanced is not None and advanced.health_check().available) else None
        if _COMPLEX_REASONING_PAT.search(user_text) and fallback is not None and local is None:
            return RouteDecision(
                route_kind="advanced",
                primary_provider=fallback,
                requires_remote_consent=settings.confirm_remote_escalation,
                reason="Complex reasoning routed to advanced provider (local unavailable).",
            )

        logger.info("Route=local (AUTO mode, fallback=%s)", fallback is not None)
        return RouteDecision(
            route_kind="local",
            primary_provider=local,
            fallback_provider=fallback,
            requires_remote_consent=settings.confirm_remote_escalation,
            reason="Trying local Ollama first; bounded fallback configured." if fallback else "Using local Ollama.",
        )
