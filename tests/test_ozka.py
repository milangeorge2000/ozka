"""Offline tests: a scripted model stands in for OpenRouter."""

import io
import tempfile
from pathlib import Path

import pytest
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from rich.console import Console

import ozka.cli
from ozka.agent import build_agent
from ozka.cli import RISKY, Session
from ozka.config import SKILLS_DIR, Settings
from ozka.logger import RunLogger
from ozka.sandbox import SandboxedShell
from ozka.view import edit_diff, list_files


class Scripted(BaseChatModel):
    """Replays messages in order and remembers which tools it was offered."""

    script: list
    offered: list = []  # noqa: RUF012  (pydantic copies it)

    @property
    def _llm_type(self):
        return "scripted"

    def bind_tools(self, tools, **kwargs):
        self.offered.append({getattr(t, "name", None) or t["name"] for t in tools})
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        return ChatResult(generations=[ChatGeneration(message=self.script.pop(0))])


def call(name, **args):
    return AIMessage("", tool_calls=[{"name": name, "args": args, "id": f"id-{name}"}])


@pytest.fixture
def folders(tmp_path, monkeypatch):
    monkeypatch.setattr(ozka.cli, "HOME", tmp_path)  # keep test logs out of logs/
    workspace, state = tmp_path / "workspace", tmp_path / "state"
    workspace.mkdir()
    state.mkdir()
    (workspace / "app.py").write_text("x = 1\n")
    return workspace, state


def test_shell_works_in_workspace(folders):
    result = SandboxedShell(*folders).execute("cat app.py && echo hi > new.txt && python -c 'print(6*7)'")
    assert result.exit_code == 0, result.output
    assert "42" in result.output
    assert (folders[0] / "new.txt").exists()


def test_shell_is_contained(folders):
    shell = SandboxedShell(*folders)
    outside = folders[0].parent / "outside.txt"
    assert shell.execute(f"echo x > {outside}").exit_code != 0
    assert not outside.exists()
    assert shell.execute(f"ls {Path.home()}").exit_code != 0
    with tempfile.NamedTemporaryFile("w", dir=Path.home(), prefix=".ozka-test-") as secret:
        secret.write("top secret")
        secret.flush()
        assert "top secret" not in shell.execute(f"cat {secret.name}").output
    network = "import socket; socket.create_connection(('1.1.1.1', 53), 3)"
    assert "not permitted" in shell.execute(f'python -c "{network}"').output


def test_read_only_shell_cannot_edit(folders):
    shell = SandboxedShell(*folders, read_only=True)
    assert shell.execute("cat app.py").exit_code == 0
    assert shell.execute("echo x > app.py").exit_code != 0
    assert (folders[0] / "app.py").read_text() == "x = 1\n"


def test_full_run_and_log(folders):
    workspace, state = folders
    main = Scripted(
        script=[
            call("task", subagent_type="explorer", description="find x"),
            call("edit_file", file_path="/app.py", old_string="x = 1", new_string="x = 2"),
            call("task", subagent_type="tester", description="check it"),
            AIMessage("All done"),
        ]
    )
    cheap = Scripted(
        script=[
            call("read_file", file_path="/app.py"),
            AIMessage("app.py:1 defines x"),
            call("execute", command="echo hacked > app.py; cat app.py"),
            AIMessage("x is 2"),
        ]
    )
    log = RunLogger(state / "log.txt")
    agent = build_agent(workspace, state, main=main, cheap=cheap, settings=Settings(), interactive=False)
    result = agent.invoke({"messages": "set x to 2"}, {"configurable": {"thread_id": "t"}, "callbacks": [log]})

    assert result["messages"][-1].text == "All done"
    assert (workspace / "app.py").read_text() == "x = 2\n"  # the tester could not overwrite it
    read = {"ls", "read_file", "glob", "grep"}
    assert cheap.offered[0] == read
    assert cheap.offered[-1] == read | {"execute"}
    assert {"edit_file", "delete", "task", "write_todos"} <= main.offered[0]

    text = log.path.read_text()
    print(text)
    for expected in (
        "MAIN | INPUT to model call 1",
        "MAIN | DELEGATE to explorer | INPUT",
        "SUBAGENT explorer#1 | TOOL read_file | OUTPUT",
        "SUBAGENT tester#1 | TOOL execute | INPUT",
        "MAIN | DELEGATE to explorer | OUTPUT",
        "app.py:1 defines x",
        "All done",
    ):
        assert expected in text


def test_skills_are_offered_and_read_only(folders):
    workspace, state = folders
    skill = "/ozka-skills/systematic-debugging/SKILL.md"
    main = Scripted(
        script=[
            call("read_file", file_path=skill),
            call("edit_file", file_path=skill, old_string="Systematic", new_string="Sloppy"),
            AIMessage("done"),
        ]
    )
    log = RunLogger(state / "log.txt")
    agent = build_agent(workspace, state, main=main, cheap=Scripted(script=[]), settings=Settings(), interactive=False)
    result = agent.invoke({"messages": "go"}, {"configurable": {"thread_id": "t"}, "callbacks": [log]})
    read, edit = [m.text for m in result["messages"] if m.type == "tool"]
    assert "NO FIXES WITHOUT ROOT CAUSE" in read
    assert "denied" in edit
    text = log.path.read_text()
    for name in SKILLS_DIR.glob("on-demand/*"):
        assert f"{name.name}/SKILL.md" in text
    assert "You are a lazy senior developer" in text  # the always-on skill is in the prompt


def session(folders, script, answers, **extra):
    """A Session with a scripted model and scripted user answers. Returns it and its screen output."""
    screen = Console(file=io.StringIO(), width=100, force_terminal=False)
    screen.input = lambda prompt="": answers.pop(0)
    main = Scripted(script=script)
    cheap = Scripted(script=[])
    return Session(*folders, auto=False, main=main, cheap=cheap, console=screen, **extra), screen.file


def test_session_shows_diff_and_result(folders):
    edit = call("edit_file", file_path="/app.py", old_string="x = 1", new_string="x = 2")
    chat, screen = session(folders, [edit, call("execute", command="cat app.py"), AIMessage("Changed x")], ["y", "a"])
    chat.turn("set x to 2")
    text = screen.getvalue()
    assert (folders[0] / "app.py").read_text() == "x = 2\n"
    for expected in ("Edit app.py", "-x = 1", "+x = 2", "saved", "Run cat app.py", "Changed x", "app.py +1 -1"):
        assert expected in text, text
    assert text.count("Edit app.py") == 1
    assert chat.auto  # "a" stops the questions


def test_auto_still_asks_before_risky_commands(folders):
    script = [call("execute", command="git stash && ls"), call("execute", command="echo fine"), AIMessage("ok")]
    answers = ["n"]  # one answer: the second command must not ask
    chat, screen = session(folders, script, answers)
    chat.auto = True
    chat.turn("go")
    assert not answers
    assert "fine" in screen.getvalue()
    assert not RISKY.search("git diff HEAD")
    assert not RISKY.search("python -m pytest -q")


def test_diff_has_real_line_numbers(folders):
    (folders[0] / "app.py").write_text("a\nb\nc\nd\ne\n")
    diff = edit_diff(folders[0], {"file_path": "/app.py", "old_string": "d", "new_string": "D"})
    assert diff.splitlines() == ["@@ -2,4 +2,4 @@", " b", " c", "-d", "+D", " e"]


def test_session_reject_and_question(folders):
    script = [call("delete", file_path="/app.py"), call("ask_user", question="Which one?"), AIMessage("ok")]
    chat, screen = session(folders, script, ["keep it", "the first"])
    chat.turn("clean up")
    assert (folders[0] / "app.py").exists()
    log = chat.log.path.read_text()
    assert "They said: keep it" in log
    assert "the first" in log
    assert "Which one?" in screen.getvalue()


def test_session_survives_a_failed_turn(folders):
    chat, screen = session(folders, [], [])
    chat.agent = type("Broken", (), {"invoke": lambda *a: 1 / 0})()
    chat.turn("hi")
    assert "This turn failed" in screen.getvalue()


def test_file_tree_skips_junk(folders):
    (folders[0] / "node_modules").mkdir()
    (folders[0] / "node_modules" / "x.js").touch()
    (folders[0] / "src").mkdir()
    (folders[0] / "src" / "a.py").touch()
    assert list_files(folders[0]) == ["app.py", "src/a.py"]


def test_interactive_waits_for_approval(folders):
    workspace, state = folders
    main = Scripted(script=[call("delete", file_path="/app.py")])
    agent = build_agent(workspace, state, main=main, cheap=Scripted(script=[]), settings=Settings(), interactive=True)
    result = agent.invoke({"messages": "delete it"}, {"configurable": {"thread_id": "t"}})
    assert result["__interrupt__"]
    assert (workspace / "app.py").exists()


def test_command_line(folders, monkeypatch, capsys):
    """`ozka --list-plugins`, the folder checks, one `-p` task, and a live session."""
    workspace, _ = folders

    def run(*args):
        monkeypatch.setattr("sys.argv", ["ozka", *args])
        ozka.cli.main()

    run("--list-plugins")
    assert "jenkins" in capsys.readouterr().out
    for bad, message in (("/no/such/folder", "is not a folder"), (str(Path.home()), "not your home folder")):
        with pytest.raises(SystemExit):
            run(bad)
        assert message in capsys.readouterr().err
    with pytest.raises(SystemExit):
        run(str(workspace), "--plugins", "nope")
    assert "no plugin called nope" in capsys.readouterr().err

    monkeypatch.setattr(ozka.cli, "make_model", lambda name: Scripted(script=[AIMessage("Hello from Ozka")]))
    run(str(workspace), "-p", "hi")
    assert "Hello from Ozka" in capsys.readouterr().out

    typed = iter(["/files", "/diff", "/auto", "/new", "/help", "hi", "/exit"])
    monkeypatch.setattr("rich.console.Console.input", lambda self, prompt="": next(typed))
    run(str(workspace))
    out = capsys.readouterr().out
    for expected in ("app.py", "New chat", "not ask before", "Hello from Ozka"):
        assert expected in out
