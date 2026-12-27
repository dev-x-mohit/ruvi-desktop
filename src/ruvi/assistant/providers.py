"""Multi-provider intelligence abstraction: Local Ollama, Advanced Remote, Research, and Antigravity Adapter."""

from __future__ import annotations

import json
import os
import shutil
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


class ProviderError(Exception):
    """Typed provider failure."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class ModelInfo:
    """Status, capabilities, and identity of a provider."""

    provider: str
    model_name: str
    available: bool
    detail: str = ""
    capabilities: tuple[str, ...] = ("chat",)


@dataclass
class ProviderResult:
    """Normalized response returned by every intelligence provider."""

    text: str
    provider_id: str
    request_id: str = field(default_factory=lambda: uuid.uuid4().hex[:10])
    success: bool = True
    error_code: str | None = None
    research_performed: bool = False
    sources: list[str] = field(default_factory=list)
    latency_ms: float = 0.0
    usage: dict[str, int] = field(default_factory=dict)
    cancelled: bool = False


@dataclass
class StructuredInterpretation:
    """Validated structured output from an LLM interpretation step."""

    intent: str  # "chat" | "tool_call" | "clarify" | "unsupported"
    tool_name: str | None = None
    arguments: dict[str, Any] = field(default_factory=dict)
    missing_information: list[str] = field(default_factory=list)
    requires_confirmation: bool = False
    confidence: float = 0.0
    reasoning_summary: str = ""
    reply_text: str = ""


def validate_structured_output(
    raw_text: str,
    allowed_tools: set[str],
) -> StructuredInterpretation:
    """Strictly parse and validate untrusted model JSON output."""
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        lines = [ln for ln in cleaned.splitlines() if not ln.strip().startswith("```")]
        cleaned = "\n".join(lines).strip()

    try:
        data = json.loads(cleaned)
    except (json.JSONDecodeError, TypeError) as exc:
        raise ProviderError("malformed", f"Model returned invalid JSON: {exc}") from exc

    if not isinstance(data, dict):
        raise ProviderError("malformed", "Model output must be a JSON object.")

    intent = str(data.get("intent", "chat")).strip().lower()
    if intent not in ("chat", "tool_call", "clarify", "unsupported"):
        raise ProviderError("malformed", f"Invalid intent '{intent}' in model output.")

    tool_name = data.get("tool_name")
    if tool_name is not None:
        tool_name = str(tool_name).strip()
        if not tool_name:
            tool_name = None

    raw_args = data.get("arguments")
    if raw_args is None:
        args: dict[str, Any] = {}
    elif isinstance(raw_args, dict):
        args = raw_args
    else:
        raise ProviderError("malformed", "Model 'arguments' must be a JSON object.")

    if intent == "tool_call":
        if not tool_name or tool_name not in allowed_tools:
            raise ProviderError(
                "unregistered_tool",
                f"Model suggested unregistered tool '{tool_name}'.",
            )

    missing = data.get("missing_information") or []
    if not isinstance(missing, list):
        missing = [str(missing)]
    else:
        missing = [str(x) for x in missing]

    try:
        confidence = max(0.0, min(1.0, float(data.get("confidence", 0.7))))
    except (TypeError, ValueError):
        confidence = 0.5

    return StructuredInterpretation(
        intent=intent,
        tool_name=tool_name,
        arguments=args,
        missing_information=missing,
        requires_confirmation=bool(data.get("requires_confirmation", False)),
        confidence=confidence,
        reasoning_summary=str(data.get("reasoning_summary", "")).strip()[:240],
        reply_text=str(data.get("reply_text", "")).strip(),
    )


class LLMProvider(ABC):
    """Common interface for Local, Advanced, Research, and Agent providers."""

    provider_id: str = "base"
    capabilities: tuple[str, ...] = ("chat",)

    @abstractmethod
    def health_check(self) -> ModelInfo:
        """Check whether the provider and configured model are reachable."""

    @abstractmethod
    def generate_response(
        self,
        messages: list[dict[str, str]],
        timeout_sec: float = 30.0,
    ) -> str:
        """Generate a raw response string. Raises ProviderError on failure."""

    def execute(
        self,
        messages: list[dict[str, str]],
        timeout_sec: float = 30.0,
    ) -> ProviderResult:
        """Execute a request and return a normalized ProviderResult with latency."""
        t0 = time.monotonic()
        req_id = uuid.uuid4().hex[:10]
        try:
            text = self.generate_response(messages, timeout_sec=timeout_sec)
            return ProviderResult(
                text=text,
                provider_id=self.provider_id,
                request_id=req_id,
                success=True,
                latency_ms=(time.monotonic() - t0) * 1000.0,
            )
        except ProviderError as exc:
            return ProviderResult(
                text=exc.message,
                provider_id=self.provider_id,
                request_id=req_id,
                success=False,
                error_code=exc.code,
                latency_ms=(time.monotonic() - t0) * 1000.0,
                cancelled=(exc.code == "cancelled"),
            )

    @abstractmethod
    def cancel(self) -> None:
        """Cancel an in-flight request if supported."""

    @abstractmethod
    def get_model_info(self) -> ModelInfo:
        """Return current provider/model metadata."""


class OllamaProvider(LLMProvider):
    """Provider A — Local Ollama HTTP provider (default: http://127.0.0.1:11434)."""

    provider_id = "ollama"
    capabilities = ("chat", "tools")

    def __init__(self, base_url: str = "http://127.0.0.1:11434", model: str = "qwen2.5:1.5b") -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self._cancel_event = threading.Event()
        self._active_resp = None
        self._lock = threading.Lock()

    def get_model_info(self) -> ModelInfo:
        return self.health_check()

    def health_check(self) -> ModelInfo:
        url = f"{self.base_url}/api/tags"
        req = urllib.request.Request(url, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=2.5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except (OSError, urllib.error.URLError, TimeoutError) as exc:
            return ModelInfo("ollama", self.model, False, f"Ollama unreachable: {exc}", self.capabilities)
        except ValueError:
            return ModelInfo("ollama", self.model, False, "Malformed response from Ollama.", self.capabilities)

        models = [str(m.get("name", "")) for m in data.get("models", []) if isinstance(m, dict)]
        if any(m == self.model or m.startswith(self.model + ":") for m in models):
            return ModelInfo("ollama", self.model, True, "Local model ready.", self.capabilities)
        if models:
            return ModelInfo(
                "ollama",
                self.model,
                False,
                f"Model '{self.model}' not pulled. Available: {', '.join(models[:4])}",
                self.capabilities,
            )
        return ModelInfo("ollama", self.model, False, "Ollama running, no models pulled.", self.capabilities)

    def cancel(self) -> None:
        self._cancel_event.set()
        with self._lock:
            if self._active_resp is not None:
                try:
                    self._active_resp.close()
                except OSError:
                    pass

    def generate_response(
        self,
        messages: list[dict[str, str]],
        timeout_sec: float = 45.0,
    ) -> str:
        self._cancel_event.clear()
        url = f"{self.base_url}/api/chat"
        payload = json.dumps(
            {
                "model": self.model,
                "messages": messages,
                "format": "json",
                "stream": False,
                "keep_alive": "15m",
                "options": {
                    "temperature": 0.2,
                    "num_predict": 360,
                },
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
                with self._lock:
                    self._active_resp = resp
                if self._cancel_event.is_set():
                    raise ProviderError("cancelled", "Request cancelled.")
                raw = resp.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                raise ProviderError("model_missing", f"Ollama model '{self.model}' is not installed.") from exc
            raise ProviderError("http_error", f"Ollama returned HTTP {exc.code}.") from exc
        except TimeoutError as exc:
            raise ProviderError("timeout", "Local model timed out.") from exc
        except urllib.error.URLError as exc:
            if self._cancel_event.is_set():
                raise ProviderError("cancelled", "Request cancelled.") from exc
            if isinstance(exc.reason, TimeoutError):
                raise ProviderError("timeout", "Local model timed out.") from exc
            raise ProviderError("unreachable", "Local Ollama service is not running.") from exc
        except OSError as exc:
            if self._cancel_event.is_set():
                raise ProviderError("cancelled", "Request cancelled.") from exc
            raise ProviderError("unreachable", "Local Ollama service is not running.") from exc
        finally:
            with self._lock:
                self._active_resp = None

        try:
            parsed = json.loads(raw)
            content = str(parsed.get("message", {}).get("content", "")).strip()
        except (ValueError, AttributeError) as exc:
            raise ProviderError("malformed", "Malformed JSON from Ollama.") from exc
        if not content:
            raise ProviderError("empty", "Ollama returned an empty response.")
        return content


class OpenAICompatibleProvider(LLMProvider):
    """Provider B — Explicitly configured advanced remote OpenAI-compatible provider."""

    provider_id = "advanced"
    capabilities = ("chat", "tools", "coding")

    def __init__(
        self,
        endpoint: str,
        model: str,
        api_key: str = "",
        enabled: bool = False,
    ) -> None:
        self.endpoint = endpoint.rstrip("/")
        self.model = model
        self._api_key = api_key or os.environ.get("RUVI_ADVANCED_API_KEY", "") or os.environ.get("RUVI_REMOTE_API_KEY", "")
        self.enabled = enabled
        self._cancel_event = threading.Event()
        self._active_resp = None
        self._lock = threading.Lock()

    def get_model_info(self) -> ModelInfo:
        return self.health_check()

    def health_check(self) -> ModelInfo:
        if not self.enabled:
            return ModelInfo("advanced", self.model, False, "Advanced remote provider is disabled.", self.capabilities)
        if not self.endpoint:
            return ModelInfo("advanced", self.model, False, "Advanced endpoint URL is not configured.", self.capabilities)
        if not self.model:
            return ModelInfo("advanced", self.model, False, "Advanced model name is not configured.", self.capabilities)
        return ModelInfo("advanced", self.model, True, f"Configured ({self.endpoint})", self.capabilities)

    def cancel(self) -> None:
        self._cancel_event.set()
        with self._lock:
            if self._active_resp is not None:
                try:
                    self._active_resp.close()
                except OSError:
                    pass

    def generate_response(
        self,
        messages: list[dict[str, str]],
        timeout_sec: float = 25.0,
    ) -> str:
        if not self.enabled:
            raise ProviderError("disabled", "Advanced remote provider is disabled by privacy settings.")
        if not self.endpoint:
            raise ProviderError("disabled", "Advanced remote endpoint is not configured.")

        self._cancel_event.clear()
        url = f"{self.endpoint}/chat/completions"
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"

        payload = json.dumps(
            {"model": self.model, "messages": messages, "temperature": 0.2}
        ).encode("utf-8")
        req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
                with self._lock:
                    self._active_resp = resp
                if self._cancel_event.is_set():
                    raise ProviderError("cancelled", "Request cancelled.")
                raw = resp.read().decode("utf-8")
        except TimeoutError as exc:
            raise ProviderError("timeout", "Advanced provider timed out.") from exc
        except urllib.error.URLError as exc:
            if self._cancel_event.is_set():
                raise ProviderError("cancelled", "Request cancelled.") from exc
            if isinstance(exc.reason, TimeoutError):
                raise ProviderError("timeout", "Advanced provider timed out.") from exc
            raise ProviderError("unreachable", f"Advanced provider unreachable: {exc}") from exc
        except OSError as exc:
            raise ProviderError("unreachable", f"Advanced provider error: {exc}") from exc
        finally:
            with self._lock:
                self._active_resp = None

        try:
            data = json.loads(raw)
            content = str(data["choices"][0]["message"]["content"]).strip()
            return content
        except (KeyError, IndexError, ValueError, TypeError) as exc:
            raise ProviderError("malformed", "Malformed response from advanced provider.") from exc


class ResearchProvider(LLMProvider):
    """Provider C — Explicit opt-in web research provider returning source URLs."""

    provider_id = "research"
    capabilities = ("research",)

    def __init__(self, enabled: bool = False) -> None:
        self.enabled = enabled
        self._cancel_event = threading.Event()

    def get_model_info(self) -> ModelInfo:
        return self.health_check()

    def health_check(self) -> ModelInfo:
        if not self.enabled:
            return ModelInfo("research", "duckduckgo-ia", False, "Research provider is disabled.", self.capabilities)
        return ModelInfo("research", "duckduckgo-ia", True, "Research provider enabled (DuckDuckGo Instant Answer).", self.capabilities)

    def cancel(self) -> None:
        self._cancel_event.set()

    def generate_response(self, messages: list[dict[str, str]], timeout_sec: float = 10.0) -> str:
        res = self.execute(messages, timeout_sec=timeout_sec)
        if not res.success:
            raise ProviderError(res.error_code or "unreachable", res.text)
        return res.text

    def execute(self, messages: list[dict[str, str]], timeout_sec: float = 10.0) -> ProviderResult:
        t0 = time.monotonic()
        req_id = uuid.uuid4().hex[:10]
        if not self.enabled:
            return ProviderResult(
                text="Research provider is disabled.",
                provider_id=self.provider_id,
                request_id=req_id,
                success=False,
                error_code="disabled",
            )
        query = ""
        for m in reversed(messages):
            if m.get("role") == "user":
                query = m.get("content", "").strip()
                break
        if not query:
            return ProviderResult(
                text="Empty research query.",
                provider_id=self.provider_id,
                request_id=req_id,
                success=False,
                error_code="empty",
            )

        url = "https://api.duckduckgo.com/?q=" + urllib.parse.quote_plus(query) + "&format=json&no_html=1&skip_disambig=1"
        req = urllib.request.Request(url, headers={"User-Agent": "RUVI-Desktop/0.1"})
        try:
            with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
                if self._cancel_event.is_set():
                    return ProviderResult("Research cancelled.", self.provider_id, req_id, False, "cancelled", cancelled=True)
                data = json.loads(resp.read().decode("utf-8"))
        except (OSError, urllib.error.URLError, TimeoutError, ValueError) as exc:
            return ProviderResult(
                text=f"Research lookup failed: {exc}",
                provider_id=self.provider_id,
                request_id=req_id,
                success=False,
                error_code="unreachable",
                latency_ms=(time.monotonic() - t0) * 1000.0,
            )

        abstract = str(data.get("AbstractText", "")).strip()
        abstract_url = str(data.get("AbstractURL", "")).strip()
        sources = [abstract_url] if abstract_url else []
        for topic in data.get("RelatedTopics", [])[:3]:
            if isinstance(topic, dict) and topic.get("FirstURL"):
                sources.append(str(topic["FirstURL"]))

        if not abstract:
            return ProviderResult(
                text="No verified summary was returned for that query.",
                provider_id=self.provider_id,
                request_id=req_id,
                success=False,
                error_code="no_results",
                research_performed=True,
                sources=sources,
                latency_ms=(time.monotonic() - t0) * 1000.0,
            )

        return ProviderResult(
            text=abstract,
            provider_id=self.provider_id,
            request_id=req_id,
            success=True,
            research_performed=True,
            sources=sources,
            latency_ms=(time.monotonic() - t0) * 1000.0,
        )


class AntigravityAdapter(LLMProvider):
    """Provider D — Antigravity IDE agent adapter (reports unavailable if no CLI/API exists)."""

    provider_id = "antigravity"
    capabilities = ("coding",)

    def get_model_info(self) -> ModelInfo:
        return self.health_check()

    def health_check(self) -> ModelInfo:
        cli = shutil.which("antigravity") or shutil.which("agy")
        if cli is None:
            return ModelInfo(
                "antigravity",
                "ide-agent",
                False,
                "No supported headless Antigravity runtime CLI/API is exposed in this environment.",
                self.capabilities,
            )
        return ModelInfo(
            "antigravity",
            "ide-agent",
            False,
            f"Found '{cli}', but no headless programmatic task-return API is verified.",
            self.capabilities,
        )

    def cancel(self) -> None:
        pass

    def generate_response(self, messages: list[dict[str, str]], timeout_sec: float = 30.0) -> str:
        info = self.health_check()
        raise ProviderError("unavailable", info.detail)


def create_provider(settings) -> LLMProvider | None:
    """Create the primary LLMProvider from settings without silent remote fallback."""
    if getattr(settings, "ai_provider", "ollama") == "none":
        return None
    mode = getattr(settings, "intelligence_mode", "local")
    if mode == "advanced":
        if not getattr(settings, "remote_enabled", False):
            return None
        return OpenAICompatibleProvider(
            endpoint=getattr(settings, "remote_endpoint", ""),
            model=getattr(settings, "remote_model", ""),
            enabled=True,
        )
    if getattr(settings, "ollama_enabled", False):
        return OllamaProvider(
            base_url=getattr(settings, "ollama_url", "http://127.0.0.1:11434"),
            model=getattr(settings, "ollama_model", "qwen2.5:1.5b"),
        )
    return None
