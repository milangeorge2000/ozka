"""`ozka` command: a coding session in the current folder."""

import argparse
import contextlib
import os
import re
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path

with contextlib.suppress(ImportError):
    import readline  # noqa: F401  (arrow keys and history in input())

from langgraph.types import Command
from rich.markdown import Markdown
from rich.markup import escape

from ozka import plugins
from ozka.agent import NEEDS_APPROVAL, build_agent
from ozka.config import HOME, Settings
from ozka.logger import RunLogger
from ozka.models import make_model
from ozka.view import LiveView, file_tree

# Commands that can throw away your work. These always ask, even in auto mode. This is a safety net
# for honest mistakes, not a wall: the sandbox is what keeps commands inside the project.
RISKY = re.compile(
    r"\bgit\b.*\b(stash|reset|checkout|switch|restore|clean|commit|rebase|merge|rm)\b|\brm\b|\bfind\b.*-delete", re.S
)

HELP = """[bold]/files[/] show the folder   [bold]/diff[/] all uncommitted changes   [bold]/new[/] forget this chat
[bold]/auto[/] stop asking before edits and commands, except risky ones (again to undo)   [bold]/exit[/] quit
[bold]Ctrl-C[/] stops Ozka mid-task and keeps the chat"""


class Session:
    def __init__(
        self,
        workspace: Path,
        state_dir: Path,
        *,
        auto: bool,
        main=None,
        cheap=None,
        console=None,
        plugin_tools=(),
        unasked=frozenset(),
    ):
        settings = Settings()
        self.workspace, self.auto, self.chat = workspace, auto, 1
        self.view = LiveView(workspace, console)
        self.console = self.view.console
        self.log = RunLogger(HOME / "logs" / f"chat-{datetime.now():%Y%m%d-%H%M%S}.txt")
        self.model_name = settings.main_model.partition(":")[2]
        self.agent = build_agent(
            workspace,
            state_dir,
            main=main or make_model(settings.main_model),
            cheap=cheap or make_model(settings.cheap_model),
            settings=settings,
            interactive=True,
            plugin_tools=plugin_tools,
            unasked=unasked,
        )

    def _decide(self, request: dict) -> dict:
        name, args = request["name"], request["args"]
        # Anything that leaves the sandbox always asks too: web pages, pushes and plugin tools.
        inside = name in NEEDS_APPROVAL and name not in ("web_fetch", "publish_branch", "delete")
        risky = not inside or bool(RISKY.search(args.get("command", "")))
        if self.auto and not risky:
            return {"type": "approve"}
        self.view.preview(name, args, asking=True)
        answer = self.console.input(
            "    [bold]Allow?[/] [dim]y = yes, a = stop asking, or type what to do instead:[/] "
        ).strip()
        if answer.lower() in ("y", "yes", "a"):
            self.auto = self.auto or answer.lower() == "a"
            self.view.approved(name, args)
            return {"type": "approve"}
        reason = "" if answer.lower() in ("", "n", "no") else f" They said: {answer}"
        return {"type": "reject", "message": f"The user declined this call.{reason}"}

    def _answer(self, interrupts) -> Command:
        answers: dict[str, object] = {}
        for interrupt in interrupts:
            if question := interrupt.value.get("question"):
                self.console.print(f"\n[bold yellow]Ozka asks:[/] {escape(question)}")
                answers[interrupt.id] = self.console.input("[bold]> [/]")
            else:
                answers[interrupt.id] = {"decisions": [self._decide(r) for r in interrupt.value["action_requests"]]}
        return Command(resume=answers)

    def turn(self, prompt: str) -> None:
        """Run one request to the end, pausing for approvals."""
        config = {
            "configurable": {"thread_id": str(self.chat)},
            "callbacks": [self.log, self.view],
            "recursion_limit": 500,
        }
        self.log.section("USER INPUT", prompt)
        step: dict | Command = {"messages": prompt}
        try:
            while True:
                with self.view.status:
                    result = self.agent.invoke(step, config)
                if not result.get("__interrupt__"):
                    break
                step = self._answer(result["__interrupt__"])
            self.console.print()
            self.console.print(Markdown(result["messages"][-1].text))
        except KeyboardInterrupt:
            self.console.print("\n[yellow]Stopped. Saved edits are kept.[/]")
        except Exception as error:  # keep the session alive when the free endpoint fails
            self.log.section("TURN FAILED", f"{type(error).__name__}: {error}")
            self.console.print(f"[red]This turn failed: {type(error).__name__}.[/] Try again, or see {self.log.path}")
        self.view.turn_summary()

    def _diff(self) -> None:
        git = subprocess.run(["git", "diff", "HEAD"], cwd=self.workspace, capture_output=True, text=True)
        self.view._block(git.stdout or git.stderr or "No uncommitted changes.", "diff")

    def run(self) -> None:
        self.console.print(file_tree(self.workspace))
        self.console.print(
            f"\n[bold green]Ozka[/] in {self.workspace}\n[dim]{self.model_name} · log: {self.log.path}[/]"
        )
        self.console.print(f"{HELP}\n")
        while True:
            try:
                prompt = self.console.input("\n[bold green]›[/] ").strip()
            except (EOFError, KeyboardInterrupt):
                self.console.print()
                return
            if prompt in ("/exit", "/quit"):
                return
            if prompt == "/files":
                self.console.print(file_tree(self.workspace))
            elif prompt == "/diff":
                self._diff()
            elif prompt == "/new":
                self.chat += 1
                self.console.print("[dim]New chat.[/]")
            elif prompt == "/auto":
                self.auto = not self.auto
                self.console.print(f"[dim]Ozka will {'not ' if self.auto else ''}ask before edits and commands.[/]")
            elif prompt.startswith("/"):
                self.console.print(HELP)
            elif prompt:
                self.turn(prompt)


def main() -> None:
    parser = argparse.ArgumentParser(prog="ozka", description="A coding agent in your terminal")
    parser.add_argument("folder", nargs="?", default=".", help="folder to work in (default: this one)")
    parser.add_argument("-p", "--prompt", help="do one task, then exit")
    parser.add_argument(
        "--plugins",
        default=os.environ.get("OZKA_PLUGINS", ""),
        metavar="NAMES",
        help="MCP plugins to connect, separated by commas (default: OZKA_PLUGINS)",
    )
    parser.add_argument("--list-plugins", action="store_true", help="show the plugins and exit")
    parser.add_argument("--auto", action="store_true", help="do not ask before edits and commands")
    args = parser.parse_args()
    if args.list_plugins:
        for name, description in plugins.available().items():
            print(f"{name:<10} {description}")
        return
    workspace = Path(args.folder).resolve()
    if not workspace.is_dir():
        parser.error(f"{workspace} is not a folder")
    if Path.home().is_relative_to(workspace):
        parser.error("open a project folder, not your home folder: Ozka could change anything in it")
    try:
        plugin_tools, unasked = plugins.load([n.strip() for n in args.plugins.split(",") if n.strip()])
    except plugins.PluginError as error:
        parser.error(str(error))
    with tempfile.TemporaryDirectory(prefix="ozka-") as state:
        session = Session(workspace, Path(state), auto=args.auto, plugin_tools=plugin_tools, unasked=unasked)
        if plugin_tools:
            session.console.print(f"[dim]plugins: {args.plugins} ({len(plugin_tools)} tools)[/]")
        try:
            session.turn(args.prompt) if args.prompt else session.run()
        finally:
            session.log.section("SUMMARY", session.log.summary())
            session.log.close()


if __name__ == "__main__":
    main()
