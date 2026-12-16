"""Provider-independent AI Agent for the CLIPTORA Workflow Studio.

Discovered under its own family. Existing workflows retain the operation ID
`ai.agent`; the connected Chat Model chooses OpenAI, Gemini, or Ollama.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from app.workflows.engine.Node import Node


class AIAgentNode(Node):
    family = "ai_agent"
    group = "AI Agents"
    icon = "lucide:bot"
    operations = {"ai.agent": {'icon': 'lucide:bot', 'label': 'AI Agent', 'settings': {'prompt_source': 'define_below', 'prompt': ''}, 'credentials': []}}
    parameter_fields = {
        "ai.agent": {
            "prompt_source": {"type": "string", "title": "Source for Prompt (User Message)", "options": [{"value": "connected_chat_trigger", "label": "Connected Chat Trigger Node"}, {"value": "define_below", "label": "Define below"}], "default": "define_below"},
            "prompt": {"type": "string", "title": "Prompt (User Message)", "widget": "textarea", "default": "", "description": "Use an expression to reference data in previous nodes or enter static text.", "visible_if": {"prompt_source": "define_below"}},
            "require_specific_output": {"type": "boolean", "title": "Require Specific Output Format", "default": False},
            "enable_fallback_model": {"type": "boolean", "title": "Enable Fallback Model", "default": False},
            "fallback_model": {"type": "string", "title": "Fallback Model"},
            "system_message": {"type": "string", "widget": "textarea", "title": "System Message", "group": "Advanced", "optional": True},
            "max_iterations": {"type": "integer", "title": "Max Iterations", "minimum": 1, "maximum": 30, "default": 10, "group": "Advanced", "optional": True, "default_visible": True},
            "return_intermediate_steps": {"type": "boolean", "title": "Return Intermediate Steps", "default": False, "group": "Advanced", "optional": True},
            "passthrough_binary_images": {"type": "boolean", "title": "Automatically Passthrough Binary Images", "default": False, "group": "Advanced", "optional": True},
            "passthrough_binary_pdfs": {"type": "boolean", "title": "Automatically Passthrough Binary PDFs", "default": False, "group": "Advanced", "optional": True},
            "auto_save_highlighted_data": {"type": "boolean", "title": "Auto-save highlighted data", "default": False, "group": "Advanced", "optional": True},
            "enable_streaming": {"type": "boolean", "title": "Enable Streaming", "default": False, "group": "Advanced", "optional": True},
            "batch_processing": {"type": "boolean", "title": "Batch Processing", "default": False, "group": "Advanced", "optional": True},
            "force_tool_call_first": {"type": "boolean", "title": "Force Tool Call on First Iteration", "default": False, "group": "Advanced", "optional": True},
            "tracing_metadata": {"type": "string", "title": "Tracing Metadata", "group": "Advanced", "optional": True},
            "generate_voiceovers_per_group": {"type": "boolean", "title": "Generate Voice-over for Every Video Group", "default": False},
            "voice_language": {"type": "string", "title": "Voice-over Language", "default": "Arabic"},
            "voice_preference": {"type": "string", "title": "Voice Preference", "enum": ["male", "female", "any"], "default": "male"},
            "browser_snapshot_chars": {"type": "integer", "title": "Browser Snapshot Characters", "minimum": 1000, "maximum": 16000, "default": 6500, "group": "Advanced", "optional": True},
            "allow_sensitive_actions": {"type": "boolean", "title": "Allow External/Destructive Actions", "default": False, "group": "Advanced", "optional": True},
            "interaction_mode": {"type": "string", "title": "Interaction Mode",
                                 "enum": ["standard", "telegram_workflow"], "default": "standard"},
            "required_fields": {"type": "array", "title": "Required Workflow Inputs",
                                "items": {"type": "string"}, "default": []},
            "confirmation_required": {"type": "boolean", "title": "Confirm Before Execution",
                                      "default": True},
        }
    }


    def execute_operation(self, operation, node, outputs, source, workdir):
        if operation != "ai.agent":
            raise ValueError(f"Unsupported AI Agent operation: {operation}")
        cfg = node.get("settings") or {}
        result = self.execute_ai_agent({
            **cfg,
            "_agent_tool_specs": node.get("_agent_tool_specs", {}),
            "_progress_callback": node.get("_progress_callback"),
            "_cancelled_callback": node.get("_cancelled_callback"),
            "_workdir": workdir,
        }, outputs)
        if isinstance(result, dict) and not bool(cfg.get("return_intermediate_steps", False)):
            agent = result.get("agent")
            if isinstance(agent, dict):
                agent.pop("steps", None)
        return result

    @staticmethod
    def _find_named_value(value: Any, name: str, depth: int=0) -> Any:
        """Find a bounded field in upstream JSON without evaluating expressions."""
        if depth > 8:
            return None
        if isinstance(value, dict):
            if name in value:
                return value[name]
            for nested in value.values():
                found = AIAgentNode._find_named_value(nested, name, depth + 1)
                if found is not None:
                    return found
        elif isinstance(value, list):
            for nested in value[:100]:
                found = AIAgentNode._find_named_value(nested, name, depth + 1)
                if found is not None:
                    return found
        return None

    @staticmethod
    def _json_object(value: Any) -> dict[str, Any]:
        if isinstance(value, dict):
            return value
        text = str(value or "").strip()
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.I)
        parsed = json.loads(text)
        if not isinstance(parsed, dict):
            raise ValueError("AI Agent returned a non-object control response")
        return parsed

    @staticmethod
    def _explicit_confirmation(text: str) -> bool:
        normalized = re.sub(r"[^\w\u0600-\u06ff]+", " ", text.casefold()).strip()
        phrases = {
            "confirm", "confirmed", "yes start", "start now", "go ahead",
            "oui lance", "confirmer", "نعم ابدأ", "ابدأ الآن", "تأكيد",
            "أكد", "واخا بدا", "بدا دابا", "يلا بدا",
        }
        return any(phrase in normalized for phrase in phrases)

    @staticmethod
    def _active_telegram(outputs: dict[str, Any]) -> dict[str, Any] | None:
        return next((value for value in outputs.values() if isinstance(value, dict)
                     and isinstance(value.get("trigger"), dict)
                     and value["trigger"].get("type") == "telegram"
                     and value.get("inactive") is not True), None)

    @staticmethod
    def _memory_config(memory: dict[str, Any]) -> dict[str, Any] | None:
        for value in memory.values():
            if not isinstance(value, dict):
                continue
            item = value.get("agent_memory")
            if isinstance(item, dict) and item.get("scope") == "telegram_conversation":
                return item
        return None

    @staticmethod
    def _tools_config(tools: dict[str, Any]) -> dict[str, Any] | None:
        for value in tools.values():
            if isinstance(value, dict) and isinstance(value.get("agent_tools"), dict):
                return value["agent_tools"]
        return None

    @staticmethod
    def execute_ai_agent(cfg: dict[str, Any], outputs: dict[str, Any]) -> dict[str, Any]:
        raw_handles = cfg.get('__cliptora_ui_target_handles', {})
        handles = raw_handles if isinstance(raw_handles, dict) else {}
        model_ids = [source_id for source_id, handle in handles.items() if handle == 'chat_model' and source_id in outputs]
        if not model_ids:
            raise ValueError('AI Agent requires a Chat Model connection')
        model_output = outputs[model_ids[0]]
        model_cfg = model_output.get('chat_model', {}) if isinstance(model_output, dict) else {}
        if not isinstance(model_cfg, dict):
            raise ValueError('The connected Chat Model returned invalid configuration')
        prompt_source = str(cfg.get('prompt_source', 'define_below'))
        if prompt_source == 'connected_chat_trigger':
            prompt_value = AIAgentNode._find_named_value({key: value for key, value in outputs.items() if key not in model_ids}, 'chatInput')
            if prompt_value is None:
                raise ValueError('Connected Chat Trigger input is missing chatInput')
            prompt = str(prompt_value).strip()
        elif prompt_source == 'define_below':
            prompt = str(cfg.get('prompt', '')).strip()
        else:
            raise ValueError('AI Agent prompt source must be connected_chat_trigger or define_below')
        if not prompt:
            raise ValueError('AI Agent prompt cannot be empty')
        memory = {key: outputs[key] for key, handle in handles.items() if handle == 'memory' and key in outputs}
        tools = {key: outputs[key] for key, handle in handles.items() if handle == 'tool' and key in outputs}
        if memory:
            prompt += '\n\nConversation memory:\n' + json.dumps(memory, ensure_ascii=False, separators=(',', ':'))
        if tools:
            prompt += '\n\nConnected tool results:\n' + json.dumps(tools, ensure_ascii=False, separators=(',', ':'))
        request_cfg = {**model_cfg, 'prompt': prompt, 'system_prompt': str(cfg.get('system_message', 'You are a helpful AI agent.'))}
        provider = str(model_cfg.get('provider') or 'openai').lower()
        credential_id = model_cfg.get('credential_id')
        if provider not in ('openai', 'gemini', 'ollama'):
            raise ValueError('Connected Chat Model provider is unsupported')
        if type(credential_id) is not int or credential_id < 1:
            raise ValueError(f'Connect a {provider} credential in the Chat Model node')
        from app.workflows.utils.Credentials import bind_for_node

        def invoke(selected_cfg: dict[str, Any]) -> dict[str, Any]:
            # Rebind to the connected model's credential rather than the Agent's.
            # The owner is inherited from the Workflow Engine's execution context.
            model_node = {'type': 'ai.chat_model', 'settings': {
                'provider': provider, 'credential_id': credential_id}}
            with bind_for_node(model_node):
                if provider == 'openai':
                    from app.workflows.nodes.ai.OpenAI import OpenAINode
                    return OpenAINode.openai_chat(selected_cfg, {})
                if provider == 'gemini':
                    from app.workflows.nodes.ai.Gemini import GeminiNode
                    return GeminiNode.message_model({'type': 'ai.gemini', 'settings': {
                        'model': selected_cfg['model'],
                        'prompt': selected_cfg['prompt'],
                        'system_prompt': selected_cfg['system_prompt'],
                        'output_mode': 'text'}}, {})
                from app.workflows.nodes.ai.Ollama import OllamaNode
                return OllamaNode.ollama_action({
                    'action': 'message_model', 'model': selected_cfg['model'],
                    'prompt': selected_cfg['prompt'],
                    'system_prompt': selected_cfg['system_prompt']}, {})

        if str(cfg.get("interaction_mode") or "standard") == "telegram_workflow":
            trigger = AIAgentNode._active_telegram(outputs)
            if trigger is None:
                return {"inactive": True, "agent": {
                    "chat_model_node": model_ids[0], "memory_inputs": list(memory),
                    "tool_inputs": list(tools),
                }}
            chat_id = trigger.get("chat_id")
            if type(chat_id) is not int:
                raise ValueError("Telegram AI Agent requires a private chat ID")
            memory_cfg = AIAgentNode._memory_config(memory)
            tools_cfg = AIAgentNode._tools_config(tools)
            if memory_cfg is None:
                raise ValueError("Telegram AI Agent requires persistent Memory")
            if tools_cfg is None:
                raise ValueError("Telegram AI Agent requires Workflow Agent Tools")

            stored = memory_cfg.get("values") if isinstance(memory_cfg.get("values"), dict) else {}
            draft = stored.get("draft") if isinstance(stored.get("draft"), dict) else {}
            supplied = trigger.get("values") if isinstance(trigger.get("values"), dict) else {}
            attachments = trigger.get("attachments") if isinstance(trigger.get("attachments"), list) else []
            required = cfg.get("required_fields") or []
            if not isinstance(required, list) or any(not isinstance(item, str) for item in required):
                raise ValueError("AI Agent required fields must be a string list")
            user_text = str(trigger.get("original_message") or trigger.get("text") or "").strip()
            protocol = {
                "existing_values": {**draft, **supplied},
                "required_fields": required,
                "enabled_tools": tools_cfg.get("enabled") or [],
                "recent_messages": (stored.get("messages") or [])[-int(memory_cfg.get("max_messages") or 8):],
                "user_message": user_text,
            }
            request_cfg["prompt"] = (
                "Analyze this CLIPTORA Telegram turn. Understand Darija, Arabic, French, and English. "
                "Collect only missing workflow information with one natural question at a time. "
                "Answer ordinary questions directly. Never claim progress or results without calling a tool. "
                "Return JSON only with keys: reply (string), intent (collect|confirm|execute|tool|answer), "
                "values (object containing only facts supplied by the user), and tool_call "
                "(null or {name,arguments}). Do not mark execute unless every required field is available "
                "and the user explicitly confirms. Context:\n" +
                json.dumps(protocol, ensure_ascii=False, separators=(",", ":"))
            )
            request_cfg["system_prompt"] = (
                str(cfg.get("system_message") or "") +
                "\nYou are the multilingual CLIPTORA workflow assistant. Be concise, factual, and safe. "
                "Consequential actions require explicit confirmation."
            ).strip()
            response = invoke(request_cfg)
            control = AIAgentNode._json_object(response.get("json") or response.get("text"))
            values = control.get("values") if isinstance(control.get("values"), dict) else {}
            merged = {**draft, **supplied, **values}
            missing = [name for name in required if merged.get(name) in (None, "", [])]
            explicit = AIAgentNode._explicit_confirmation(user_text)
            intent = str(control.get("intent") or "answer").lower()
            tool_result = None
            call = control.get("tool_call")
            if isinstance(call, dict):
                tool_name = str(call.get("name") or "")
                arguments = call.get("arguments") if isinstance(call.get("arguments"), dict) else {}
                from app.services.telegram.AgentWorkflowTools import AgentWorkflowTools
                tool_result = AgentWorkflowTools.execute(
                    tool_name, arguments, cfg=tools_cfg, chat_id=chat_id,
                    workdir=Path(cfg["_workdir"]), confirmed=explicit,
                )
                if tool_result.get("confirmation_required"):
                    control["reply"] = "هاد العملية كتحتاج تأكيد صريح قبل التنفيذ. كتب Confirm مع رقم التنفيذ."
                elif tool_result.get("delivered") is not True:
                    control["reply"] = json.dumps(tool_result, ensure_ascii=False)

            ready = not missing and intent == "execute" and (
                explicit or cfg.get("confirmation_required") is False
            )
            if ready:
                current_id = int(Path(cfg["_workdir"]).name) if Path(cfg["_workdir"]).name.isdecimal() else None
                if current_id is not None:
                    from sqlalchemy import select
                    from app.core.Database import SessionLocal
                    from app.models import WorkflowRun
                    with SessionLocal() as db:
                        current = db.get(WorkflowRun, current_id)
                        duplicate = None if current is None else db.scalar(select(WorkflowRun.id).where(
                            WorkflowRun.workflow_id == current.workflow_id,
                            WorkflowRun.id != current.id,
                            WorkflowRun.state.in_(("queued", "running", "waiting_input", "cancelling")),
                        ).limit(1))
                    if duplicate is not None:
                        ready = False
                        control["reply"] = f"كاين تنفيذ #{duplicate} خدام دابا. نقدر نوريك التقدم أو نلغيه، ولكن ما غاديش نبدأ نسخة مكررة."
            if not missing and not ready and intent in {"collect", "confirm", "execute"}:
                control["reply"] = str(control.get("reply") or "المعلومات كاملة. أكد ليا باش نبدأ التنفيذ.")
            if missing and intent == "execute":
                ready = False

            messages = list(stored.get("messages") or [])[-max(0, int(memory_cfg.get("max_messages") or 8) - 2):]
            messages.extend([
                {"role": "user", "text": user_text[:4000]},
                {"role": "assistant", "text": str(control.get("reply") or "")[:4000]},
            ])
            from app.services.telegram.SessionManager import SessionManager
            SessionManager.execute(
                {"settings": {"credential_id": memory_cfg["credential_id"]}},
                chat_id, "set", memory_cfg["session_key"],
                values={"draft": {} if ready else merged, "messages": messages},
                ttl_seconds=int(memory_cfg.get("retention_days") or 30) * 86400,
            )
            reply = str(control.get("reply") or "").strip()
            if reply and not (isinstance(tool_result, dict) and tool_result.get("delivered") is True):
                from app.services.telegram.AgentWorkflowTools import AgentWorkflowTools
                AgentWorkflowTools.execute(
                    "reply_message", {"text": reply}, cfg=tools_cfg,
                    chat_id=chat_id, workdir=Path(cfg["_workdir"]), confirmed=True,
                )
            return {
                "text": reply, "tool_result": tool_result,
                "workflow_input": {
                    "ready": ready, "confirmed": ready, "values": merged,
                    "missing": missing, "reply": reply,
                    "telegram": {"chat_id": chat_id, "message_id": trigger.get("message_id")},
                    "attachments": attachments,
                },
                "agent": {"chat_model_node": model_ids[0], "memory_inputs": list(memory),
                          "tool_inputs": list(tools), "intent": intent},
            }

        browser_specs = {
            key: spec for key, spec in (cfg.get('_agent_tool_specs') or {}).items()
            if spec.get('type') in {'browser.playwright', 'browser.selenium', 'browser.extension'}
        }
        if browser_specs:
            if len(browser_specs) != 1:
                raise ValueError('AI Agent supports one connected Browser Provider tool')
            from app.workflows.runtime.browser.BrowserRuntime import run_browser_agent
            tool_id, spec = next(iter(browser_specs.items()))
            result = run_browser_agent(
                cfg=cfg,
                request_cfg=request_cfg,
                browser_node=spec,
                model_invoke=invoke,
                outputs=outputs,
                workdir=Path(cfg['_workdir']),
                progress=cfg.get('_progress_callback'),
                cancelled=cfg.get('_cancelled_callback'),
            )
            result.setdefault('agent', {}).update({
                'chat_model_node': model_ids[0],
                'memory_inputs': list(memory),
                'tool_inputs': list(tools),
                'browser_tool_node': tool_id,
            })
            return result

        try:
            result = invoke(request_cfg)
        except RuntimeError:
            fallback = str(cfg.get('fallback_model', '')).strip()
            if not cfg.get('enable_fallback_model') or not fallback:
                raise
            result = invoke({**request_cfg, 'model': fallback})
            result['fallback_used'] = True
        if cfg.get('require_specific_output'):
            try:
                result['structured_output'] = json.loads(str(result.get('text', '')))
            except ValueError as exc:
                raise ValueError('AI Agent required structured JSON output, but the model returned invalid JSON') from exc
        result['agent'] = {'chat_model_node': model_ids[0], 'memory_inputs': list(memory), 'tool_inputs': list(tools)}
        return result
