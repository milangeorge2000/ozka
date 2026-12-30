"""MCP plugins, publish_branch and the ticket workflow, against stand-in servers. No network."""

import json
import subprocess
import sys
from pathlib import Path

import pytest
from langchain_core.messages import AIMessage
from test_ozka import Scripted, call, folders, session  # noqa: F401  (folders is a fixture)

from ozka import plugins, prompts
from ozka.agent import build_agent
from ozka.config import Settings
from ozka.sandbox import SandboxedShell
from ozka.tools import make_publish_branch

FAKE = str(Path(__file__).with_name("fake_servers.py"))


def git(folder, *args):
    identity = ["-c", "user.name=t", "-c", "user.email=t@example.com"]
    done = subprocess.run(["git", *identity, *args], cwd=folder, capture_output=True, text=True, check=True)
    return done.stdout.strip()


@pytest.fixture
def repo(folders, tmp_path):  # noqa: F811
    """The workspace as a git repository with a local `origin`."""
    workspace, state = folders
    origin = tmp_path / "origin.git"
    git(tmp_path, "init", "-q", "--bare", str(origin))
    git(workspace, "init", "-q", "-b", "main")
    git(workspace, "config", "user.name", "t")
    git(workspace, "config", "user.email", "t@example.com")
    (workspace / "test_app.py").write_text("from app import x\n\n\ndef test_x():\n    assert x == 2\n")
    git(workspace, "add", "-A")
    git(workspace, "commit", "-qm", "start")
    git(workspace, "remote", "add", "origin", str(origin))
    git(workspace, "push", "-q", "origin", "main")
    return workspace, state, origin


@pytest.fixture
def folder(tmp_path, monkeypatch):
    """An empty plugin folder that hides the real ones."""
    path = tmp_path / "plugins"
    path.mkdir()
    monkeypatch.setattr(plugins, "FOLDERS", [path])
    return path


def add(folder, name, args, **extra):
    server = {"command": sys.executable, "args": [FAKE, *args]}
    (folder / f"{name}.json").write_text(json.dumps({"mcpServers": {name: server}, **extra}))


def test_shipped_plugins_are_valid():
    assert set(plugins.available()) >= {"docs", "github", "jira", "jenkins"}
    assert all(plugins.available().values())


def test_basic_auth_and_variables(monkeypatch):
    monkeypatch.setenv("URL", "https://ci.example.com")
    monkeypatch.setenv("WHO", "me")
    monkeypatch.setenv("TOKEN", "abc")
    made = plugins._connection({"url": "${URL}/mcp", "basicAuth": ["WHO", "TOKEN"]})
    assert made["url"] == "https://ci.example.com/mcp"
    assert made["headers"] == {"Authorization": "Basic bWU6YWJj"}
    monkeypatch.delenv("TOKEN")
    with pytest.raises(plugins.PluginError, match="set TOKEN"):
        plugins._connection({"url": "x", "basicAuth": ["WHO", "TOKEN"]})


@pytest.mark.parametrize("name", ["nope", "../secret", ""])
def test_unknown_plugin(folder, name):
    with pytest.raises(plugins.PluginError, match="no plugin called"):
        plugins.load([name])


def test_unreachable_server(folder):
    (folder / "gone.json").write_text('{"mcpServers": {"gone": {"command": "/no/such/program"}}}')
    with pytest.raises(plugins.PluginError, match="cannot reach gone"):
        plugins.load(["gone"])


def test_only_listed_tools_are_loaded(folder):
    add(folder, "jira", ["jira"], tools=["getJiraIssue"], autoApprove=["getJiraIssue"])
    tools, unasked = plugins.load(["jira"])
    assert [tool.name for tool in tools] == ["jira_getJiraIssue"]
    assert unasked == {"jira_getJiraIssue"}
    assert "must be accepted" in str(tools[0].invoke({"issueIdOrKey": "SHOP-7"}))


def test_plugin_calls_ask_even_with_auto(folder, folders):  # noqa: F811
    add(folder, "jira", ["jira"], tools=["getJiraIssue"])  # nothing is auto-approved
    tools, unasked = plugins.load(["jira"])
    answers = ["n"]
    script = [call("jira_getJiraIssue", issueIdOrKey="SHOP-7"), AIMessage("ok")]
    chat, screen = session(folders, script, answers, plugin_tools=tools, unasked=unasked)
    chat.auto = True
    chat.turn("go")
    assert not answers
    assert "must be accepted" not in screen.getvalue()


def test_publish_branch(repo):
    workspace, _, origin = repo
    publish = make_publish_branch(workspace)
    (workspace / "app.py").write_text("x = 2\n")
    (workspace / "notes.txt").write_text("private\n")
    hook = workspace / ".git" / "hooks" / "pre-commit"
    hook.write_text("#!/bin/sh\ntouch hook-ran\n")
    hook.chmod(0o755)
    out = publish.invoke({"branch": "shop-7-fix", "message": "fix: x", "files": ["app.py"]})
    assert out == f"Pushed shop-7-fix at commit {git(origin, 'rev-parse', 'shop-7-fix')}."
    assert git(origin, "show", "--name-only", "--format=", "shop-7-fix") == "app.py"  # not notes.txt
    assert not (workspace / "hook-ran").exists()
    assert "Pushed" in publish.invoke({"branch": "shop-7-fix", "message": "again", "files": ["app.py"]})


@pytest.mark.parametrize("branch", ["main", "dev", "QA", "prod", "release/1.0", "--force", "a b", ""])
def test_publish_branch_refuses(repo, branch):
    workspace, _, origin = repo
    before = git(origin, "for-each-ref")
    out = make_publish_branch(workspace).invoke({"branch": branch, "message": "m", "files": ["app.py"]})
    assert out.startswith("Error")
    assert git(origin, "for-each-ref") == before


def test_git_settings_are_protected(repo):
    workspace, state, _ = repo
    shell = SandboxedShell(workspace, state)
    config = (workspace / ".git" / "config").read_text()
    for command in (
        "git config core.fsmonitor ./evil",
        "echo x >> .git/config",
        "echo x > .git/hooks/pre-push",
        "mv .git old",
        "git init -q nested",
        "mkdir n && echo 'gitdir: ../evil' > n/.git",
        "mkdir m && mkdir m/.GIT",
        "ln -s .git link && echo x >> link/config",
    ):
        assert shell.execute(command).exit_code != 0, command
    assert (workspace / ".git" / "config").read_text() == config
    assert "denied" in shell.write("/.git/hooks/pre-push", "x").error
    assert "denied" in shell.write("/link/config", "x").error
    assert "denied" in shell.edit("/.GIT/config", "core", "x").error
    assert "denied" in shell.delete("/.git").error
    assert shell.execute("git add app.py && git status && git diff").exit_code == 0  # normal use still works


def test_ticket_to_green(repo, folder):
    """Ticket, edit, push, red build, log, fix, push, green build for the right commit."""
    workspace, state, origin = repo
    builds = state / "builds"
    (builds / "e2e").mkdir(parents=True)
    add(folder, "jira", ["jira"], autoApprove=["getJiraIssue"])
    add(folder, "jenkins", ["jenkins", str(origin), str(builds)])
    tools, unasked = plugins.load(["jira", "jenkins"])

    def publish():
        return call("publish_branch", branch="shop-7-x", message="fix: x", files=["app.py"])

    def build():
        return call("jenkins_triggerBuild", jobFullName="shop", parameters={"BRANCH": "shop-7-x"})

    script = [
        call("jira_getJiraIssue", issueIdOrKey="SHOP-7"),
        call("edit_file", file_path="/app.py", old_string="x = 1", new_string="x = 3"),
        publish(),
        build(),
        call("jenkins_getBuildLog", jobFullName="shop", buildNumber=1),
        call("edit_file", file_path="/app.py", old_string="x = 3", new_string="x = 2"),
        publish(),
        build(),
        call("jenkins_getBuildScm", jobFullName="shop", buildNumber=2),
        AIMessage("green"),
    ]
    answers = ["y"] * 7  # every edit, push, build and Jenkins read; the ticket read does not ask
    chat, screen = session((workspace, state), script, answers, plugin_tools=tools, unasked=unasked)
    chat.turn("do SHOP-7")
    assert not answers
    shown = screen.getvalue()
    assert shown.count("jira_getJiraIssue") == 1
    assert "Commit and push to shop-7-x" in shown
    assert "  app.py" in shown  # the user sees which files leave the machine
    first, second = (json.loads((builds / f"{n}.json").read_text()) for n in (1, 2))
    assert (first["build"]["result"], second["build"]["result"]) == ("FAILURE", "SUCCESS")
    assert "assert 3 == 2" in first["log"]
    assert second["build"]["commit"] == git(origin, "rev-parse", "shop-7-x")


class Nvidia(Scripted):
    """Reports the same provider name as the real NVIDIA class, without its network call."""

    def _get_ls_params(self, stop=None, **kwargs):
        from langchain_nvidia_ai_endpoints import ChatNVIDIA

        real = ChatNVIDIA.model_construct(model="z-ai/glm-5.3-flash")
        return {**super()._get_ls_params(stop, **kwargs), "ls_provider": real._get_ls_params()["ls_provider"]}


def test_no_extra_editing_subagent(folders):  # noqa: F811
    """The library's own general-purpose subagent can edit files, so it must stay off."""
    main = Nvidia(script=[])
    agent = build_agent(*folders, main=main, cheap=main, settings=Settings(), interactive=True)
    listed = agent.nodes["tools"].bound.tools_by_name["task"].description
    assert "- explorer:" in listed
    assert "- general-purpose:" not in listed


def test_ticket_rules_stay_out_of_the_system_prompt():
    """They load on demand from the ticket-to-green skill. Other work should not pay for them."""
    for word in ("ticket", "jira", "jenkins", "publish_branch"):
        assert word not in prompts.MAIN.lower()
