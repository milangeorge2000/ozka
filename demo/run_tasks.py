"""Run Ozka on the demo tasks, unattended, and save one full .txt log per task.

python demo/run_tasks.py          # the four basic tasks
python demo/run_tasks.py 5 6 7    # the three hard ones
"""

import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from langchain_core.messages import AIMessage

from ozka.agent import build_agent
from ozka.config import HOME, Settings
from ozka.logger import RunLogger
from ozka.models import make_model
from ozka.sandbox import SandboxedShell, git

DEMO = Path(__file__).resolve().parent


def prepare(folder: Path) -> tuple[Path, Path]:
    """Give the task its own copy of the mock repo, with a baseline commit to diff against."""
    workspace, state = folder / "workspace", folder / "state"
    shutil.copytree(DEMO / "repo", workspace, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
    state.mkdir()
    git(workspace, "init", "-q")
    git(workspace, "add", "-A")
    git(workspace, "commit", "-qm", "baseline")
    return workspace, state


def grade(number: str, workspace: Path, state: Path) -> tuple[bool, str]:
    """Run the hidden check. It is copied in only after the agent has finished."""
    check = workspace / "hidden_check.py"
    shutil.copy(DEMO / "checks" / f"check_{number}.py", check)
    shell = SandboxedShell(workspace, state, read_only=True)
    result = shell.execute(f"python -m pytest -q -c pytest.ini {check.name}")
    check.unlink()
    return result.exit_code == 0, result.output


def run(number: str, stamp: str, main, cheap, settings: Settings) -> str:
    task = next((DEMO / "tasks").glob(f"{number}-*.txt"))
    prompt = task.read_text().strip()
    workspace, state = prepare(HOME / "runs" / stamp / task.stem)
    log = RunLogger(HOME / "logs" / stamp / task.name)
    log.section(f"TASK {task.stem} | USER INPUT", prompt)
    log.section(
        "SETUP",
        f"main and planner/reviewer model: {settings.main_model}\n"
        f"explorer/tester model: {settings.cheap_model}\nworkspace: {workspace}",
    )
    status = "finished"
    try:
        agent = build_agent(workspace, state, main=main, cheap=cheap, settings=settings, interactive=False)
        config = {"configurable": {"thread_id": task.stem}, "callbacks": [log], "recursion_limit": 500}
        result = agent.invoke({"messages": prompt}, config)
        last = result["messages"][-1]
        log.section("FINAL ANSWER", last.text if isinstance(last, AIMessage) else str(last))
    except Exception as error:  # a failed run still needs its diff, grade and log
        status = f"crashed: {type(error).__name__}: {error}"
        log.section("RUN CRASHED", status)
    git(workspace, "add", "-AN")
    log.section("FINAL DIFF", git(workspace, "diff") or "(no changes)")
    passed, output = grade(number, workspace, state)
    log.section(f"HIDDEN CHECK | {'PASS' if passed else 'FAIL'}", output)
    log.section("SUMMARY", log.summary())
    log.close()
    line = (
        f"{'PASS' if passed else 'FAIL'}  {task.stem:<24} model calls {sum(log.calls.values()):>3}"
        f"  tokens {log.tokens['input']}/{log.tokens['output']}  {status[:200]}"
    )
    print(line, flush=True)
    return line


def main() -> int:
    numbers = sys.argv[1:] or ["1", "2", "3", "4"]
    settings = Settings()
    strong, cheap = make_model(settings.main_model), make_model(settings.cheap_model)
    stamp = f"{datetime.now():%Y%m%d-%H%M%S}"
    # Tasks run side by side. They share the two models, and so one rate limiter.
    with ThreadPoolExecutor(max_workers=len(numbers)) as pool:
        lines = list(pool.map(lambda number: run(number, stamp, strong, cheap, settings), numbers))
    (HOME / "logs" / stamp / "summary.txt").write_text("\n".join(lines) + "\n")
    print(f"Logs: {HOME / 'logs' / stamp}")
    return 1 if any(line.startswith("FAIL") for line in lines) else 0


if __name__ == "__main__":
    sys.exit(main())
