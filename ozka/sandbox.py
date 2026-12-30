"""Shell backend that runs every command inside the macOS sandbox."""

import re
import shlex
import subprocess
import sys
from pathlib import Path

from deepagents.backends import LocalShellBackend
from deepagents.backends.protocol import DeleteResult, EditResult, WriteResult

SANDBOX_EXEC = "/usr/bin/sandbox-exec"


def _paths(paths: list[Path]) -> str:
    return " ".join(f'(subpath "{p}")' for p in paths)


class SandboxedShell(LocalShellBackend):
    """File tools rooted at `workspace`, plus a shell that cannot leave it.

    Commands get no network, cannot read the rest of the home folder, and can
    write only to a temp folder and, unless `read_only`, the workspace.
    """

    def __init__(self, workspace: Path, state_dir: Path, *, read_only: bool = False, timeout: int = 120):
        if not Path(SANDBOX_EXEC).exists():
            raise RuntimeError("Ozka's shell needs macOS sandbox-exec; refusing to run unsandboxed.")
        workspace, tmp = workspace.resolve(), (state_dir / "tmp").resolve()
        tmp.mkdir(parents=True, exist_ok=True)
        python_dirs = [Path(sys.prefix).resolve(), Path(sys.base_prefix).resolve()]
        project_env = workspace / ".venv" / "bin"  # prefer the project's own tools
        if (project_env / "python").exists():
            python_dirs.append((project_env / "python").resolve().parent.parent)
        writable = [tmp] if read_only else [tmp, workspace]
        profile = "\n".join(
            [
                "(version 1)",
                "(allow default)",
                "(deny network*)",
                f"(deny file-read-data {_paths([Path.home()])})",
                f"(allow file-read-data {_paths([workspace, state_dir.resolve(), *python_dirs])})",
                "(deny file-write*)",
                f'(allow file-write* {_paths(writable)} (literal "/dev/null") (literal "/dev/tty"))',
                # Git runs programs that its config and hooks name, and Ozka's own git calls are not
                # sandboxed. So no command may change those, or create a nested repository.
                f'(deny file-write* (regex #"^{re.escape(str(workspace))}/(.*/)?[.][gG][iI][tT]'
                '(/(.*/)?([cC][oO][nN][fF][iI][gG]([.].*)?|[hH][oO][oO][kK][sS](/.*)?))?$"))',
            ]
        )
        self._profile = profile
        super().__init__(
            root_dir=workspace,
            virtual_mode=True,
            timeout=timeout,
            env={
                "PATH": f"{project_env}:{sys.prefix}/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin",
                "HOME": str(tmp),
                "TMPDIR": str(tmp),
                "LANG": "en_US.UTF-8",
                "PYTHONDONTWRITEBYTECODE": "1",
                "PYTEST_ADDOPTS": "-p no:cacheprovider",
                "GIT_OPTIONAL_LOCKS": "0",
                "GIT_PAGER": "cat",
            },
        )

    def execute(self, command: str, *, timeout: int | None = None):
        wrapped = f"{SANDBOX_EXEC} -p {shlex.quote(self._profile)} /bin/sh -c {shlex.quote(command)}"
        return super().execute(wrapped, timeout=timeout)

    def _git_error(self, file_path: str) -> str | None:
        """The file tools are not sandboxed, so they may not touch git's own files at all."""
        parts = (self.cwd / file_path.lstrip("/")).resolve().parts
        return "Error: permission denied for .git" if ".git" in map(str.lower, parts) else None

    def write(self, file_path: str, content: str) -> WriteResult:
        error = self._git_error(file_path)
        return WriteResult(error=error) if error else super().write(file_path, content)

    def edit(self, file_path: str, old_string: str, new_string: str, replace_all: bool = False) -> EditResult:
        error = self._git_error(file_path)
        return EditResult(error=error) if error else super().edit(file_path, old_string, new_string, replace_all)

    def delete(self, file_path: str) -> DeleteResult:
        error = self._git_error(file_path)
        return DeleteResult(error=error) if error else super().delete(file_path)


def git(workspace: Path, *args: str) -> str:
    """Run git for Ozka itself (baseline commit and final diff)."""
    cmd = ["git", "-c", "user.name=ozka", "-c", "user.email=ozka@localhost", "-c", "core.hooksPath=/dev/null", *args]
    return subprocess.run(cmd, cwd=workspace, capture_output=True, text=True, check=True).stdout
