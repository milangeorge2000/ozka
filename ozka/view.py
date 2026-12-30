"""Live terminal view: every step, edit and result as it happens."""

import difflib
import json
import os
import subprocess
from pathlib import Path
from uuid import UUID

from langchain_core.callbacks import BaseCallbackHandler
from rich.console import Console
from rich.markdown import Markdown
from rich.markup import escape
from rich.padding import Padding
from rich.syntax import Syntax
from rich.tree import Tree

IGNORED = {".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", "dist", "build"}
MAX_LINES = 12
COLORS = {"explorer": "cyan", "planner": "magenta", "tester": "yellow", "reviewer": "blue"}


def list_files(workspace: Path) -> list[str]:
    """Files to show, honouring .gitignore when the folder is a git repository."""
    git = subprocess.run(
        ["git", "ls-files", "-co", "--exclude-standard"], cwd=workspace, capture_output=True, text=True
    )
    if git.returncode == 0:
        return sorted(f for f in set(git.stdout.splitlines()) if (workspace / f).exists())
    found = []
    for folder, folders, files in os.walk(workspace):
        folders[:] = sorted(f for f in folders if f not in IGNORED)
        found += [str((Path(folder) / f).relative_to(workspace)) for f in sorted(files)]
    return found


def file_tree(workspace: Path, limit: int = 80) -> Tree:
    files = list_files(workspace)
    root = Tree(f"[bold]{escape(workspace.name)}/[/]")
    nodes: dict[tuple[str, ...], Tree] = {(): root}
    for name in files[:limit]:
        parts = Path(name).parts
        for depth in range(1, len(parts)):
            if parts[:depth] not in nodes:
                nodes[parts[:depth]] = nodes[parts[: depth - 1]].add(f"[blue]{escape(parts[depth - 1])}/[/]")
        nodes[parts[:-1]].add(escape(parts[-1]))
    if len(files) > limit:
        root.add(f"[dim]… {len(files) - limit} more files[/]")
    return root


def diff_text(old: str, new: str) -> str:
    lines = difflib.unified_diff(old.splitlines(), new.splitlines(), lineterm="", n=2)
    return "\n".join(line for line in lines if not line.startswith(("---", "+++")))


def edit_diff(workspace: Path, args: dict) -> str:
    """The edit as a diff of the whole file, so it has real line numbers and context."""
    old, new = args.get("old_string", ""), args.get("new_string", "")
    file = workspace / str(args.get("file_path", "")).lstrip("/")
    try:
        before = file.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return diff_text(old, new)
    after = before.replace(old, new, -1 if args.get("replace_all") else 1)
    return diff_text(before, after) or diff_text(old, new)


def shorten(text: str, limit: int = MAX_LINES) -> str:
    """Keep the end, which is where test results and errors are."""
    lines = text.strip().splitlines()
    if len(lines) <= limit:
        return "\n".join(lines)
    return "\n".join([f"… {len(lines) - limit} lines hidden (all in the log)", *lines[-limit:]])


class LiveView(BaseCallbackHandler):
    def __init__(self, workspace: Path, console: Console | None = None):
        self.workspace = workspace
        self.console = console or Console()
        self.status = self.console.status("[dim]starting…[/]")
        self.changed: dict[str, list[int]] = {}  # path -> [added, removed]
        self._runs: dict[UUID, tuple[str, str, dict]] = {}  # run_id -> (agent, tool, args)
        self._previewed: list[tuple] = []  # calls already shown while asking for approval

    # What the user sees for one tool call.
    def preview(self, name: str, args: dict, agent: str = "main", *, asking: bool = False) -> None:
        """Show one call. When `asking` for approval, nothing about it may be left out."""
        color = COLORS.get(agent, "green")
        who = "" if agent == "main" else f"[{color}]{agent} ›[/] "
        path = str(args.get("file_path") or args.get("path") or "").lstrip("/")
        say = lambda text: self.console.print(f"[{color}]●[/] {who}{text}")  # noqa: E731
        if name == "edit_file":
            say(f"[bold]Edit[/] {escape(path)}")
            self._block(edit_diff(self.workspace, args), "diff")
        elif name == "write_file":
            say(f"[bold]Create[/] {escape(path)}")
            self._block(diff_text("", args.get("content", "")), "diff")
        elif name == "delete":
            say(f"[bold red]Delete[/] {escape(path)}")
        elif name == "execute":
            say(f"[bold]Run[/] {escape(args.get('command', ''))}")
        elif name == "task":
            worker = args.get("subagent_type", "?")
            self.console.print(f"[{COLORS.get(worker, 'green')}]▶ {worker}[/] {escape(args.get('description', ''))}")
        elif name == "write_todos":
            say("[bold]Plan[/]")
            marks = {"completed": "[green]✓[/]", "in_progress": "[yellow]→[/]"}
            for todo in args.get("todos", []):
                self.console.print(f"    {marks.get(todo['status'], '[dim]○[/]')} {escape(todo['content'])}")
        elif path.startswith("ozka-skills/"):
            say(f"[bold]Skill[/] {escape(path.removeprefix('ozka-skills/').removesuffix('/SKILL.md'))}")
        elif name == "read_file":
            say(f"Read {escape(path)}")
        elif name == "publish_branch":
            say(f"[bold]Commit and push to[/] {escape(str(args.get('branch')))}")
            files = "\n".join(f"  {file}" for file in args.get("files", []))
            self._block(f"{args.get('message')}\n\nFiles:\n{files}", "text")
        elif asking:
            say(f"[bold]{escape(name)}[/]")
            self.console.print(Padding(escape(json.dumps(args, indent=2, ensure_ascii=False)), (0, 0, 0, 4)))
        else:
            shown = " ".join(str(v) for v in args.values() if v is not None)
            say(f"{name} [dim]{escape(shown[:120])}[/]")

    def _block(self, text: str, language: str) -> None:
        lines = text.splitlines()
        if len(lines) > 60:
            text = "\n".join([*lines[:60], f" … {len(lines) - 60} more lines"])
        self.console.print(
            Padding(Syntax(text, language, theme="ansi_dark", background_color="default", word_wrap=True), (0, 0, 0, 4))
        )

    def approved(self, name: str, args: dict) -> None:
        """Remember a call the user has already seen, so it is not printed twice."""
        self._previewed.append((name, args))

    @staticmethod
    def _agent(metadata: dict | None) -> str:
        return (metadata or {}).get("lc_agent_name") or "main"

    def on_chat_model_start(self, serialized, messages, *, run_id, metadata=None, **kwargs):
        compacting = (metadata or {}).get("lc_source") == "summarization"
        self.status.update(
            f"[dim]{self._agent(metadata)} is {'summarizing old context' if compacting else 'thinking'}…[/]"
        )
        self._runs[run_id] = (self._agent(metadata), "model", {})

    def on_llm_end(self, response, *, run_id, **kwargs):
        agent = self._runs.pop(run_id, ("main",))[0]
        message = response.generations[0][0].message
        # Main's last message is printed in full by the session; this is its commentary on the way.
        if agent == "main" and message.tool_calls and message.text.strip():
            self.console.print(Padding(Markdown(message.text.strip()), (0, 0, 0, 2)))

    def on_llm_error(self, error, *, run_id, **kwargs):
        self._runs.pop(run_id, None)
        self.console.print(f"[yellow]! The model did not answer ({type(error).__name__}).[/]")

    def on_tool_start(self, serialized, input_str, *, run_id, metadata=None, inputs=None, **kwargs):
        name, agent = serialized.get("name", "tool"), self._agent(metadata)
        args = {k: v for k, v in (inputs or {}).items() if k != "runtime"}
        self._runs[run_id] = (agent, name, args)
        if (name, args) in self._previewed:
            self._previewed.remove((name, args))
        elif name != "ask_user":
            self.preview(name, args, agent)
        self.status.update(f"[dim]{agent} is running {name}…[/]")

    def on_tool_end(self, output, *, run_id, **kwargs):
        _agent, name, args = self._runs.pop(run_id, ("main", "tool", {}))
        if hasattr(output, "update"):
            messages = (output.update or {}).get("messages") or [output]
            output = messages[-1]
        text = getattr(output, "text", None) or str(getattr(output, "content", output))
        failed = getattr(output, "status", "") == "error" or text.startswith("Error")
        if failed:
            self.console.print(f"    [red]✗ {escape(shorten(text, 6))}[/]")
        elif name in ("edit_file", "write_file"):
            diff = diff_text(args.get("old_string", ""), args.get("new_string", args.get("content", "")))
            count = self.changed.setdefault(str(args["file_path"]).lstrip("/"), [0, 0])
            count[0] += sum(line.startswith("+") for line in diff.splitlines())
            count[1] += sum(line.startswith("-") for line in diff.splitlines())
            self.console.print("    [green]✓ saved[/]")
        elif name == "delete":
            self.changed.setdefault(str(args["file_path"]).lstrip("/"), [0, 0])
            self.console.print("    [green]✓ deleted[/]")
        elif name == "execute":
            self.console.print(Padding(f"[dim]{escape(shorten(text))}[/]", (0, 0, 0, 4)))
        elif name == "task":
            worker = args.get("subagent_type", "?")
            self.console.print(f"[{COLORS.get(worker, 'green')}]◀ {worker} reported[/]")
            self.console.print(Padding(f"[dim]{escape(shorten(text))}[/]", (0, 0, 0, 4)))

    def on_tool_error(self, error, *, run_id, **kwargs):
        self._runs.pop(run_id, None)
        if type(error).__name__ != "GraphInterrupt":  # that one only means "waiting for the user"
            self.console.print(f"    [red]✗ {type(error).__name__}: {escape(str(error))}[/]")

    def turn_summary(self) -> None:
        """List the files this turn changed, then start counting afresh."""
        if self.changed:
            self.console.print("\n[bold]Files changed[/]")
            for path, (added, removed) in self.changed.items():
                gone = "" if (self.workspace / path).exists() else " [red](deleted)[/]"
                self.console.print(f"  {escape(path)} [green]+{added}[/] [red]-{removed}[/]{gone}")
        self.changed = {}
