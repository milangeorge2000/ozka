"""Writes everything that happens in a run to one readable .txt file."""

import json
import threading
import time
from collections import Counter
from datetime import datetime
from pathlib import Path
from uuid import UUID

from langchain_core.callbacks import BaseCallbackHandler

RULE = "=" * 100


def _pretty(value) -> str:
    return value if isinstance(value, str) else json.dumps(value, indent=2, ensure_ascii=False, default=str)


def _render(message) -> str:
    """One message in full: reasoning, text and tool calls."""
    parts = []
    if reasoning := message.additional_kwargs.get("reasoning_content"):
        parts.append(f"(reasoning)\n{reasoning}")
    if message.content:
        parts.append(message.text or _pretty(message.content))
    for call in getattr(message, "tool_calls", None) or []:
        parts.append(f"-> TOOL CALL {call['name']}  id={call['id']}\n{_pretty(call['args'])}")
    return "\n".join(parts) or "(empty)"


class RunLogger(BaseCallbackHandler):
    """Nothing is shortened. Each model call logs only messages that agent has not seen yet."""

    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        self._file = path.open("w", encoding="utf-8")
        self._lock = threading.RLock()
        self._start = time.monotonic()
        self._step = 0
        self._runs: dict[UUID, tuple] = {}  # run_id -> (agent, label, started)
        self._seen: dict[str, set] = {}  # agent instance -> message keys already written
        self._names: dict[str, str] = {}  # agent instance -> display name
        self._count: Counter[str] = Counter()
        self.calls: Counter[str] = Counter()
        self.tools: Counter[str] = Counter()
        self.tokens: Counter[str] = Counter()
        self.cost = 0.0

    def section(self, title: str, body: str = "") -> None:
        with self._lock:
            self._step += 1
            stamp = f"{datetime.now():%H:%M:%S} +{time.monotonic() - self._start:.1f}s"
            self._file.write(f"{RULE}\n[{self._step:03}] {title}   ({stamp})\n{RULE}\n{body.rstrip()}\n\n")
            self._file.flush()

    def _agent(self, metadata: dict | None) -> tuple[str, str]:
        """Return (instance key, display name), e.g. two explorer runs are explorer#1 and #2."""
        metadata = metadata or {}
        name = metadata.get("lc_agent_name") or "main"
        namespace = metadata.get("langgraph_checkpoint_ns", "")
        key = f"{name}|{namespace.rpartition('|')[0]}"
        if key not in self._names:
            self._count[name] += 1
            self._names[key] = "MAIN" if name == "main" else f"SUBAGENT {name}#{self._count[name]}"
        return key, self._names[key]

    def on_chat_model_start(self, serialized, messages, *, run_id, metadata=None, **kwargs):
        with self._lock:
            key, agent = self._agent(metadata)
            compacting = (metadata or {}).get("lc_source") == "summarization"
            if compacting:
                key, agent = f"{key}|summary", f"{agent} (COMPACTING CONTEXT)"
            first = key not in self._seen
            seen = self._seen.setdefault(key, set())
            new, known = [], 0
            for message in messages[0]:
                identity = (message.type, _render(message), getattr(message, "tool_call_id", None))
                if identity in seen:
                    known += 1
                else:
                    seen.add(identity)
                    new.append(f"--- {message.type.upper()} ---\n{_render(message)}")
            self.calls[agent] += 1
            self._runs[run_id] = (agent, f"model call {self.calls[agent]}", time.monotonic())
            params = kwargs.get("invocation_params") or {}
            head = [f"model: {params.get('model') or params.get('model_name')}"]
            head.append(f"messages sent: {len(messages[0])} ({known} already shown above, {len(new)} new)")
            if first and params.get("tools"):
                names = [t.get("function", t).get("name", "?") for t in params["tools"]]
                head.append(f"tools available: {', '.join(names)}")
            self.section(f"{agent} | INPUT to model call {self.calls[agent]}", "\n".join([*head, "", *new]))

    def on_llm_end(self, response, *, run_id, **kwargs):
        with self._lock:
            agent, label, started = self._runs.pop(run_id, ("?", "model call", time.monotonic()))
            message = response.generations[0][0].message
            usage = message.usage_metadata or {}
            self.tokens["input"] += usage.get("input_tokens", 0)
            self.tokens["output"] += usage.get("output_tokens", 0)
            self.cost += message.response_metadata.get("cost") or 0
            head = (
                f"tokens: {usage.get('input_tokens', '?')} in, {usage.get('output_tokens', '?')} out"
                f" | took {time.monotonic() - started:.1f}s"
            )
            self.section(f"{agent} | OUTPUT of {label}", f"{head}\n\n{_render(message)}")

    def on_tool_start(self, serialized, input_str, *, run_id, metadata=None, inputs=None, **kwargs):
        with self._lock:
            _, agent = self._agent(metadata)
            name = serialized.get("name", "tool")
            self.tools[name] += 1
            title = f"TOOL {name}"
            if name == "task" and inputs:
                title = f"DELEGATE to {inputs.get('subagent_type')}"
            self._runs[run_id] = (agent, title, time.monotonic())
            shown = {k: v for k, v in (inputs or {}).items() if k != "runtime"} or input_str
            self.section(f"{agent} | {title} | INPUT", _pretty(shown))

    def on_tool_end(self, output, *, run_id, **kwargs):
        agent, title, started = self._runs.pop(run_id, ("?", "TOOL", time.monotonic()))
        messages = [output]
        if hasattr(output, "update"):  # tools such as `task` return a state update
            messages = (output.update or {}).get("messages", [output])
        body = "\n".join(_pretty(getattr(m, "content", str(m))) for m in messages)
        self.section(f"{agent} | {title} | OUTPUT   took {time.monotonic() - started:.1f}s", body)

    def _failed(self, error, run_id):
        agent, title, _ = self._runs.pop(run_id, ("?", "?", 0))
        self.section(f"{agent} | {title} | ERROR", f"{type(error).__name__}: {error}")

    def on_llm_error(self, error, *, run_id, **kwargs):
        self._failed(error, run_id)

    def on_tool_error(self, error, *, run_id, **kwargs):
        if type(error).__name__ == "GraphInterrupt":  # waiting for the user, not a failure
            self._runs.pop(run_id, None)
            return
        self._failed(error, run_id)

    def summary(self) -> str:
        lines = [
            f"time: {time.monotonic() - self._start:.0f}s",
            f"tokens: {self.tokens['input']} in, {self.tokens['output']} out",
            f"cost reported by the provider: ${self.cost:.4f}",
            f"model calls: {sum(self.calls.values())}",
        ]
        lines += [f"  {name}: {n}" for name, n in self.calls.items()]
        lines.append(f"tool calls: {sum(self.tools.values())}")
        lines += [f"  {name}: {n}" for name, n in self.tools.most_common()]
        return "\n".join(lines)

    def close(self) -> None:
        self._file.close()
