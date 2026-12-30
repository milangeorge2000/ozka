"""Stand-in Jira and Jenkins servers for tests. Jenkins really clones the branch and runs its
tests, plus the end-to-end tests in <state folder>/e2e, which the agent never sees.

python fake_servers.py jira
python fake_servers.py jenkins <git remote> <state folder>
"""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from mcp.server.fastmcp import FastMCP

TICKET = {
    "key": "SHOP-7",
    "summary": "Discount minimum should be inclusive",
    "description": "FIVEOFF says 'from $20', but a cart of exactly $20.00 is refused. "
    "A subtotal equal to the minimum must be accepted. A lower subtotal must still be refused.",
}


def jira() -> FastMCP:
    server = FastMCP("jira")

    @server.tool()
    def getJiraIssue(issueIdOrKey: str) -> str:
        """Get a Jira work item by ID or key."""
        return json.dumps(TICKET) if issueIdOrKey == TICKET["key"] else f"no such issue: {issueIdOrKey}"

    @server.tool()
    def deleteJiraIssue(issueIdOrKey: str) -> str:
        """Not in the plugin's list, so Ozka must never see it."""
        raise AssertionError(issueIdOrKey)

    return server


def jenkins(remote: str, state: Path) -> FastMCP:
    server = FastMCP("jenkins")

    @server.tool()
    def getJobs() -> str:
        """Get the list of Jenkins jobs."""
        return json.dumps([{"fullName": "shop", "parameters": ["BRANCH"]}])

    @server.tool()
    def triggerBuild(jobFullName: str, parameters: dict[str, str]) -> str:
        """Trigger a build of a job. The shop job needs the parameter BRANCH."""
        number = len(list(state.glob("*.json"))) + 1
        with tempfile.TemporaryDirectory() as folder:
            clone = ["git", "clone", "-q", "-b", parameters["BRANCH"], remote, folder]
            subprocess.run(clone, check=True, capture_output=True)
            commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=folder, capture_output=True, text=True).stdout
            shutil.copytree(state / "e2e", Path(folder, "tests", "e2e"), dirs_exist_ok=True)
            test = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"]
            run = subprocess.run(test, cwd=folder, capture_output=True, text=True)
        build = {
            "number": number,
            "commit": commit.strip(),
            "building": False,
            "result": "FAILURE" if run.returncode else "SUCCESS",
        }
        (state / f"{number}.json").write_text(json.dumps({"build": build, "log": run.stdout}))
        return json.dumps({"number": number})

    def saved(number: int) -> dict:
        return json.loads((state / f"{number}.json").read_text())

    @server.tool()
    def getBuild(jobFullName: str, buildNumber: int) -> str:
        """Retrieve a specific build of a Jenkins job."""
        return json.dumps(saved(buildNumber)["build"])

    @server.tool()
    def getBuildScm(jobFullName: str, buildNumber: int) -> str:
        """Retrieve the commit that a build ran."""
        return json.dumps({"commit": saved(buildNumber)["build"]["commit"]})

    @server.tool()
    def getBuildLog(jobFullName: str, buildNumber: int) -> str:
        """Retrieve the log of a build."""
        return saved(buildNumber)["log"]

    return server


if __name__ == "__main__":
    (jira() if sys.argv[1] == "jira" else jenkins(sys.argv[2], Path(sys.argv[3]))).run()
