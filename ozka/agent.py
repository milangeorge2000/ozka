"""Assembles Ozka: one main agent, four subagents, tools and context limits."""

from collections.abc import Sequence
from pathlib import Path

from deepagents import (
    FilesystemPermission,
    GeneralPurposeSubagentProfile,
    HarnessProfile,
    create_deep_agent,
    register_harness_profile,
)
from deepagents.backends import CompositeBackend, FilesystemBackend
from deepagents.backends.protocol import BackendProtocol
from deepagents.middleware.filesystem import FilesystemMiddleware
from deepagents.middleware.summarization import SummarizationMiddleware
from langchain.agents.middleware import ModelCallLimitMiddleware, ModelRetryMiddleware, TodoListMiddleware
from langchain_core.tools import BaseTool
from langgraph.checkpoint.memory import InMemorySaver

from ozka import prompts
from ozka.config import SKILLS_DIR, Settings
from ozka.sandbox import SandboxedShell
from ozka.tools import ask_user, make_publish_branch, wait, web_fetch

READ = ["ls", "read_file", "glob", "grep"]
SKILLS = "/ozka-skills/"
NEEDS_APPROVAL = ["execute", "write_file", "edit_file", "delete", "web_fetch", "publish_branch"]

# The library adds a general-purpose subagent that can edit files. Only the main agent should.
# The keys are the provider names the model classes report, and they are case-sensitive.
for _provider in ("NVIDIA", "openrouter"):
    register_harness_profile(
        _provider,
        HarnessProfile(general_purpose_subagent=GeneralPurposeSubagentProfile(enabled=False)),
    )


def _backend(shell: SandboxedShell, state_dir: Path) -> CompositeBackend:
    """Mount Ozka's skills, and keep offloaded context out of the repository."""
    routes: dict[str, BackendProtocol] = {
        SKILLS: FilesystemBackend(root_dir=SKILLS_DIR / "on-demand", virtual_mode=True)
    }
    for name in ("large_tool_results", "conversation_history"):
        folder = state_dir / name
        folder.mkdir(parents=True, exist_ok=True)
        routes[f"/{name}/"] = FilesystemBackend(root_dir=folder, virtual_mode=True)
    return CompositeBackend(default=shell, routes=routes)


def build_agent(
    workspace: Path,
    state_dir: Path,
    *,
    main,
    cheap,
    settings: Settings,
    interactive: bool,
    plugin_tools: Sequence[BaseTool] = (),
    unasked: frozenset[str] | set[str] = frozenset(),
):
    """Build the agent graph. `main` and `cheap` are chat models.

    Plugin tools go to the main agent only, and need approval unless they are named in `unasked`.
    """
    timeout = settings.command_timeout
    editable = _backend(SandboxedShell(workspace, state_dir, timeout=timeout), state_dir)
    read_only = _backend(SandboxedShell(workspace, state_dir, read_only=True, timeout=timeout), state_dir)

    def limits(backend, max_calls):
        return [
            SummarizationMiddleware(
                model=cheap,
                backend=backend,
                trigger=("tokens", settings.compact_at),
                keep=("tokens", settings.keep_recent),
                truncate_args_settings={
                    "trigger": ("tokens", settings.trim_at),
                    "keep": ("messages", 20),
                },
            ),
            ModelCallLimitMiddleware(run_limit=max_calls, exit_behavior="end"),
            # Free endpoints are often busy: wait 5s, 10s, 20s, 40s, then give up.
            ModelRetryMiddleware(max_retries=4, initial_delay=5, max_delay=60, on_failure="error"),
        ]

    def subagent(name, description, prompt, tools, model):
        return {
            "name": name,
            "description": description,
            "system_prompt": prompt,
            "model": model,
            "tools": [],
            "middleware": [
                FilesystemMiddleware(backend=read_only, tools=tools),
                *limits(read_only, settings.max_subagent_calls),
            ],
            # Their shell cannot change the repository, so it needs no approval.
            "interrupt_on": {},
        }

    ask_first = [*NEEDS_APPROVAL, *(tool.name for tool in plugin_tools if tool.name not in unasked)]
    memory = ["/AGENTS.md"] if (workspace / "AGENTS.md").exists() else None
    return create_deep_agent(
        name="main",
        model=main,
        system_prompt=prompts.MAIN,
        tools=[ask_user, wait, web_fetch, make_publish_branch(workspace), *plugin_tools] if interactive else [],
        backend=editable,
        memory=memory,
        skills=[SKILLS],
        permissions=[FilesystemPermission(operations=["write"], paths=[f"{SKILLS}**"], mode="deny")],
        middleware=[TodoListMiddleware(), *limits(editable, settings.max_main_calls)],
        subagents=[
            subagent("explorer", "Finds code. Read-only. Returns file:line references.", prompts.EXPLORER, READ, cheap),
            subagent("planner", "Designs a multi-file change before you edit. Read-only.", prompts.PLANNER, READ, main),
            subagent(
                "tester",
                "Runs tests and reports the root cause of failures. Cannot edit.",
                prompts.TESTER,
                [*READ, "execute"],
                cheap,
            ),
            subagent(
                "reviewer",
                "Reviews the finished diff for real bugs. Cannot edit.",
                prompts.REVIEWER,
                [*READ, "execute"],
                main,
            ),
        ],
        interrupt_on=dict.fromkeys(ask_first, True) if interactive else None,
        checkpointer=InMemorySaver(),
    )
