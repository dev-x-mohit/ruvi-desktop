"""Authoritative conversation & tool-dispatch engine for RŪVI."""

from __future__ import annotations

from dataclasses import dataclass

from ruvi.actions.applications import (
    handle_check_app_running,
    handle_launch_application,
    handle_list_applications,
    handle_open_url,
)
from ruvi.actions.files import handle_list_directory, handle_open_file, handle_read_text_file
from ruvi.actions.media import handle_adjust_volume, handle_media_play_pause, handle_set_mute
from ruvi.actions.registry import ActionRegistry, ActionResult, ActionSpec, PermissionLevel
from ruvi.actions.system_info import (
    handle_get_battery,
    handle_get_date,
    handle_get_disk_space,
    handle_get_network_status,
    handle_get_system_usage,
    handle_get_time,
)
from ruvi.assistant.conversation import ConversationManager
from ruvi.assistant.intents import parse_intent
from ruvi.assistant.memory import PersistentMemoryStore
from ruvi.assistant.permissions import PendingConfirmation, create_pending_confirmation, needs_confirmation
from ruvi.assistant.providers import (
    LLMProvider,
    ProviderError,
    ProviderResult,
    ResearchProvider,
    validate_structured_output,
)
from ruvi.assistant.router import IntelligenceRouter, RouteDecision
from ruvi.settings import RuviSettings


@dataclass
class AssistantReply:
    """Structured response from the assistant engine."""

    text: str
    speak: bool = True
    success: bool = True
    ui_command: str | None = None
    pending_confirmation: PendingConfirmation | None = None
    tool_name: str | None = None
    tool_args: dict | None = None
    tool_success: bool | None = None
    provider_id: str | None = None
    sources: list[str] | None = None
    latency_ms: float = 0.0


def build_default_registry() -> ActionRegistry:
    """Create and populate the validated desktop ActionRegistry."""
    reg = ActionRegistry()
    reg.register(ActionSpec("system.time", "Read current time", PermissionLevel.READ_ONLY, False, handle_get_time))
    reg.register(ActionSpec("system.date", "Read current date", PermissionLevel.READ_ONLY, False, handle_get_date))
    reg.register(ActionSpec("system.battery", "Read battery status", PermissionLevel.READ_ONLY, False, handle_get_battery))
    reg.register(ActionSpec("system.usage", "Read CPU and memory usage", PermissionLevel.READ_ONLY, False, handle_get_system_usage))
    reg.register(ActionSpec("system.disk", "Check free disk space", PermissionLevel.READ_ONLY, False, handle_get_disk_space))
    reg.register(ActionSpec("system.network", "Check network connectivity status", PermissionLevel.READ_ONLY, False, handle_get_network_status))
    reg.register(ActionSpec("apps.list", "List installed applications", PermissionLevel.READ_ONLY, False, handle_list_applications))
    reg.register(
        ActionSpec(
            "apps.is_running",
            "Check if an application is running",
            PermissionLevel.READ_ONLY,
            False,
            handle_check_app_running,
            required_args=("app_name",),
        )
    )
    reg.register(
        ActionSpec(
            "apps.launch",
            "Launch an installed desktop application",
            PermissionLevel.LAUNCH_APP,
            False,
            handle_launch_application,
            required_args=("app_name",),
        )
    )
    reg.register(
        ActionSpec(
            "apps.open_url",
            "Open an http/https URL in the default browser",
            PermissionLevel.LAUNCH_APP,
            False,
            handle_open_url,
            required_args=("url",),
        )
    )
    reg.register(
        ActionSpec(
            "files.list",
            "List non-hidden files in an allowed home directory",
            PermissionLevel.READ_ONLY,
            False,
            handle_list_directory,
        )
    )
    reg.register(
        ActionSpec(
            "files.read",
            "Read a plain text file inside your home folder",
            PermissionLevel.READ_ONLY,
            False,
            handle_read_text_file,
            required_args=("path",),
        )
    )
    reg.register(
        ActionSpec(
            "files.open",
            "Open a file or folder inside your home folder",
            PermissionLevel.LAUNCH_APP,
            False,
            handle_open_file,
            required_args=("path",),
        )
    )
    reg.register(
        ActionSpec(
            "media.mute",
            "Mute or unmute system audio",
            PermissionLevel.MEDIA_CONTROL,
            True,
            handle_set_mute,
        )
    )
    reg.register(
        ActionSpec(
            "media.volume",
            "Adjust system audio volume",
            PermissionLevel.MEDIA_CONTROL,
            True,
            handle_adjust_volume,
        )
    )
    reg.register(
        ActionSpec(
            "media.play_pause",
            "Play or pause active media",
            PermissionLevel.MEDIA_CONTROL,
            False,
            handle_media_play_pause,
        )
    )
    return reg


_SYSTEM_PROMPT_TEMPLATE = """You are RŪVI, a concise, warm Linux companion. Keep reply_text under 40 words unless asked for detail.
Return ONLY JSON: {{"intent":"chat"|"tool_call"|"clarify"|"unsupported","tool_name":str|null,"arguments":{{}},"requires_confirmation":bool,"reply_text":str}}
Tools: {tools}
Use intent="chat" with reply_text when no tool is needed."""


class AssistantEngine:
    """Processes user requests via deterministic tools, memory, and optional LLM."""

    HELP_TEXT = (
        "I can check time, date, battery, CPU/RAM, disk space, and network status; "
        "open or check installed apps; control volume and media; list or read safe files in your home folder; "
        "and manage short-term or saved memories."
    )

    def __init__(
        self,
        registry: ActionRegistry | None = None,
        memory_store: PersistentMemoryStore | None = None,
        provider_override: LLMProvider | None = None,
        router: IntelligenceRouter | None = None,
    ) -> None:
        self.registry = registry or build_default_registry()
        self.memory_store = memory_store or PersistentMemoryStore()
        self._provider_override = provider_override
        self.router = router or IntelligenceRouter(local_provider=provider_override)
        self._active_provider: LLMProvider | None = None

    def cancel_active(self) -> None:
        """Cancel any in-flight LLM provider request."""
        provider = self._active_provider
        if provider is not None:
            provider.cancel()

    def process(
        self,
        user_text: str,
        settings: RuviSettings,
        conversation: ConversationManager | None = None,
    ) -> AssistantReply:
        """Parse and handle a user request using deterministic rules, context, and optional LLM."""
        conv = conversation or ConversationManager()
        conv.memory.set_max_turns(settings.max_context_turns)
        match = parse_intent(user_text)

        if match.intent == "empty":
            return AssistantReply(text="I didn't catch anything.", speak=False, success=False)

        if match.is_blocked:
            return AssistantReply(text=match.reason, speak=True, success=False)

        if match.intent == "help":
            return AssistantReply(text=self.HELP_TEXT, speak=True, success=True)

        if match.intent in (
            "cancel",
            "stop_speech",
            "mute_ruvi",
            "unmute_ruvi",
            "open_settings",
            "minimize_window",
            "clear_conversation",
        ):
            return AssistantReply(
                text=self._ui_command_message(match.intent),
                speak=(match.intent == "unmute_ruvi"),
                success=True,
                ui_command=match.intent,
            )

        # Context / short-term memory resolution
        if match.intent == "context_last_question":
            prev = conv.memory.last_user_query(skip_latest=True)
            if prev:
                return AssistantReply(text=f"You just asked: \"{prev}\"", speak=True, success=True)
            return AssistantReply(text="You haven't asked anything earlier in this session.", speak=True, success=True)

        if match.intent == "context_repeat":
            prev = conv.memory.last_assistant_reply()
            if prev:
                return AssistantReply(text=prev, speak=True, success=True)
            return AssistantReply(text="There is no previous response to repeat yet.", speak=True, success=True)

        if match.intent == "context_summarize":
            return AssistantReply(text=conv.memory.summarize(), speak=True, success=True)

        if match.intent == "context_forget":
            conv.memory.clear()
            return AssistantReply(text="I've cleared our recent conversational context.", speak=True, success=True)

        if match.intent == "context_explain":
            last_tool = conv.memory.last_tool_call()
            if last_tool and last_tool.tool_name:
                return AssistantReply(
                    text=f"I ran '{last_tool.tool_name}' because it matched your previous request.",
                    speak=True,
                    success=True,
                )
            return AssistantReply(text="There was no recent tool action to explain.", speak=True, success=True)

        if match.intent == "context_repeat_action":
            last_tool = conv.memory.last_tool_call()
            if last_tool and last_tool.tool_name:
                return self._dispatch_tool(last_tool.tool_name, last_tool.tool_args, settings)
            return AssistantReply(
                text="I'm not sure which previous action you mean — could you name it?",
                speak=True,
                success=True,
            )

        # Opt-in persistent memory commands
        if match.intent.startswith("memory_"):
            return self._handle_memory_intent(match.intent, match.args, settings)

        # Deterministic action
        if match.intent == "action" and match.action_id is not None:
            return self._dispatch_tool(match.action_id, match.args, settings)

        # Conversational / ambiguous / research / escalation routing
        if self._provider_override is not None:
            return self._run_provider(self._provider_override, user_text, settings, conv)

        decision = self.router.decide(user_text, settings)
        if decision.route_kind == "coding_handoff":
            return self._build_coding_handoff_reply(user_text, decision.reason)
        if decision.route_kind == "unconfigured":
            return AssistantReply(text=decision.reason, speak=True, success=False)
        if decision.primary_provider is None:
            if decision.fallback_provider is None:
                return AssistantReply(
                    text=(
                        "That request isn't supported yet, and no local conversational model is enabled. "
                        "Ask for 'help' to see supported desktop commands."
                    ),
                    speak=True,
                    success=True,
                )
            decision = RouteDecision(
                route_kind="advanced",
                primary_provider=decision.fallback_provider,
                requires_remote_consent=decision.requires_remote_consent,
                reason=decision.reason,
            )

        if decision.requires_remote_consent and decision.primary_provider.provider_id in ("advanced", "research"):
            return self._request_remote_consent(user_text, decision.primary_provider, conv)

        reply = self._run_provider(decision.primary_provider, user_text, settings, conv)
        if not reply.success and decision.fallback_provider is not None:
            if decision.requires_remote_consent:
                return self._request_remote_consent(user_text, decision.fallback_provider, conv)
            return self._run_provider(decision.fallback_provider, user_text, settings, conv)
        return reply

    @staticmethod
    def _build_coding_handoff_reply(user_text: str, adapter_reason: str) -> AssistantReply:
        handoff = (
            f"Antigravity runtime is unavailable ({adapter_reason}). "
            "RŪVI has not modified any files. Copy this structured task into Antigravity:\n"
            f"• Task: {user_text}\n"
            "• Workspace: /home/devxmohit/.gemini/antigravity/scratch/ruvi-desktop"
        )
        return AssistantReply(text=handoff, speak=False, success=True, provider_id="antigravity")

    @staticmethod
    def _request_remote_consent(
        user_text: str,
        provider: LLMProvider,
        conv: ConversationManager,
    ) -> AssistantReply:
        turns_to_send = min(4, len(conv.memory.turns))
        pending = PendingConfirmation(
            confirmation_id=f"remote-{provider.provider_id}",
            action_id="provider.remote_escalate",
            args={
                "provider_id": provider.provider_id,
                "user_text": user_text,
                "context_limit": 4,
            },
            title=f"Escalate to {provider.provider_id} provider",
            details=(
                f"Send your request and up to {turns_to_send} recent turn(s) "
                f"(secrets redacted) to external provider '{provider.provider_id}'?"
            ),
        )
        return AssistantReply(
            text=f"Remote escalation requires confirmation: {pending.details}",
            speak=True,
            success=True,
            pending_confirmation=pending,
            provider_id=provider.provider_id,
        )

    def _dispatch_tool(
        self,
        action_id: str,
        args: dict,
        settings: RuviSettings,
        force_confirm: bool = False,
    ) -> AssistantReply:
        spec = self.registry.get(action_id)
        if spec is None:
            return AssistantReply(text="That action is not registered.", speak=True, success=False)
        if force_confirm or needs_confirmation(spec, settings):
            pending = create_pending_confirmation(spec, args)
            return AssistantReply(
                text=f"Please confirm: {pending.details}",
                speak=True,
                success=True,
                pending_confirmation=pending,
                tool_name=action_id,
                tool_args=args,
            )
        res = self.registry.execute(action_id, args)
        return AssistantReply(
            text=res.message,
            speak=True,
            success=res.success,
            tool_name=action_id,
            tool_args=args,
            tool_success=res.success,
        )

    def _handle_memory_intent(self, intent: str, args: dict, settings: RuviSettings) -> AssistantReply:
        if not settings.persistent_memory_enabled:
            return AssistantReply(
                text="Persistent memory is currently disabled. Enable it in Settings → Privacy to save memories.",
                speak=True,
                success=True,
            )
        if intent == "memory_remember":
            content = str(args.get("content", "")).strip()
            cat = "preference" if "prefer" in content.lower() else "fact"
            try:
                saved = self.memory_store.remember(content, category=cat)
                return AssistantReply(text=f"Remembered ({saved.category}): {saved.content}", speak=True, success=True)
            except ValueError as exc:
                return AssistantReply(text=str(exc), speak=True, success=False)

        if intent == "memory_list":
            items = self.memory_store.list_memories()
            if not items:
                return AssistantReply(text="You have no saved memories yet.", speak=True, success=True)
            lines = [f"• [{m.category}] {m.content}" for m in items[:8]]
            return AssistantReply(text="Saved memories:\n" + "\n".join(lines), speak=True, success=True)

        if intent == "memory_forget":
            query = str(args.get("query", "")).strip()
            removed = self.memory_store.forget_matching(query)
            if removed:
                return AssistantReply(text=f"Forgot {removed} matching memory item(s).", speak=True, success=True)
            return AssistantReply(text=f"No saved memory matched '{query}'.", speak=True, success=True)

        if intent == "memory_clear_all":
            pending = PendingConfirmation(
                confirmation_id="clear-memories",
                action_id="memory.clear_all",
                args={},
                title="Clear all saved memories",
                details="Permanently delete all user-saved memories from local storage.",
            )
            return AssistantReply(
                text=f"Please confirm: {pending.details}",
                speak=True,
                success=True,
                pending_confirmation=pending,
            )
        return AssistantReply(text="Unsupported memory request.", speak=True, success=False)

    def _run_provider(
        self,
        provider: LLMProvider,
        user_text: str,
        settings: RuviSettings,
        conv: ConversationManager,
        context_limit: int | None = None,
    ) -> AssistantReply:
        if isinstance(provider, ResearchProvider):
            try:
                self._active_provider = provider
                res = provider.execute([{"role": "user", "content": user_text}], timeout_sec=10.0)
            finally:
                self._active_provider = None
            if not res.success:
                return AssistantReply(
                    text=res.text,
                    speak=True,
                    success=False,
                    provider_id=provider.provider_id,
                    latency_ms=res.latency_ms,
                )
            src_txt = ("\nSources: " + ", ".join(res.sources[:3])) if res.sources else ""
            return AssistantReply(
                text=res.text + src_txt,
                speak=True,
                success=True,
                provider_id=provider.provider_id,
                sources=res.sources,
                latency_ms=res.latency_ms,
            )

        allowed = {s.action_id for s in self.registry.list_actions() if s.permission != PermissionLevel.DANGEROUS}
        sys_prompt = _SYSTEM_PROMPT_TEMPLATE.format(tools=", ".join(sorted(allowed)))
        if settings.persistent_memory_enabled:
            memories = self.memory_store.list_memories()[:5]
            if memories:
                mem_lines = "; ".join(f"{m.category}: {m.content}" for m in memories)
                sys_prompt += f"\nUser-approved saved memories: {mem_lines}"
        if settings.verbosity == "detailed":
            sys_prompt += "\nProvide a thorough, clear explanation when answering questions."

        limit = context_limit if context_limit is not None else settings.max_context_turns
        messages = [{"role": "system", "content": sys_prompt}]
        messages.extend(conv.memory.to_llm_messages(limit=limit))
        if not messages or messages[-1].get("content") != user_text:
            messages.append({"role": "user", "content": user_text})

        try:
            self._active_provider = provider
            res: ProviderResult = provider.execute(messages, timeout_sec=45.0)
        finally:
            self._active_provider = None

        if not res.success:
            label = "Local AI" if provider.provider_id in ("ollama", "base") else f"Provider '{provider.provider_id}'"
            return AssistantReply(
                text=f"{label} unavailable ({res.text}). Deterministic desktop commands still work.",
                speak=True,
                success=False,
                provider_id=provider.provider_id,
                latency_ms=res.latency_ms,
            )

        try:
            interp = validate_structured_output(res.text, allowed)
        except ProviderError as exc:
            return AssistantReply(
                text=f"I received an invalid response from the model ({exc.message}).",
                speak=True,
                success=False,
                provider_id=provider.provider_id,
                latency_ms=res.latency_ms,
            )

        if interp.intent == "tool_call" and interp.tool_name:
            tool_reply = self._dispatch_tool(
                interp.tool_name,
                interp.arguments,
                settings,
                force_confirm=interp.requires_confirmation,
            )
            tool_reply.provider_id = provider.provider_id
            tool_reply.latency_ms = res.latency_ms
            return tool_reply
        if interp.intent == "clarify":
            msg = interp.reply_text or "Could you clarify what you'd like me to do?"
            return AssistantReply(text=msg, speak=True, success=True, provider_id=provider.provider_id, latency_ms=res.latency_ms)
        if interp.intent == "unsupported":
            msg = interp.reply_text or "I cannot perform that request."
            return AssistantReply(text=msg, speak=True, success=True, provider_id=provider.provider_id, latency_ms=res.latency_ms)

        msg = interp.reply_text or "I'm here. How can I help?"
        return AssistantReply(text=msg, speak=True, success=True, provider_id=provider.provider_id, latency_ms=res.latency_ms)

    def execute_confirmed(
        self,
        pending: PendingConfirmation,
        settings: RuviSettings | None = None,
        conv: ConversationManager | None = None,
    ) -> ActionResult:
        """Execute a previously approved PendingConfirmation."""
        if pending.action_id == "memory.clear_all":
            count = self.memory_store.clear_all()
            return ActionResult(True, f"Cleared {count} saved memory item(s).")
        if pending.action_id == "provider.remote_escalate" and settings is not None:
            pid = str(pending.args.get("provider_id", ""))
            user_text = str(pending.args.get("user_text", ""))
            limit = int(pending.args.get("context_limit", 4))
            prov: LLMProvider | None = None
            if pid == "research":
                prov = self.router.build_research(settings)
            elif pid == "advanced":
                prov = self.router.build_advanced(settings)
            if prov is None:
                return ActionResult(False, f"Provider '{pid}' is no longer configured.", error_code="unconfigured")
            reply = self._run_provider(prov, user_text, settings, conv or ConversationManager(), context_limit=limit)
            return ActionResult(reply.success, reply.text)
        return self.registry.execute(pending.action_id, pending.args)

    @staticmethod
    def _ui_command_message(cmd: str) -> str:
        messages = {
            "cancel": "Cancelled.",
            "stop_speech": "Speech stopped.",
            "mute_ruvi": "Voice output muted.",
            "unmute_ruvi": "Voice output enabled.",
            "open_settings": "Opening settings.",
            "minimize_window": "Hiding window.",
            "clear_conversation": "Conversation cleared.",
        }
        return messages.get(cmd, "Done.")
