#!/bin/sh
# Installs a built wheel in an empty environment and checks what a user would meet first.
set -eu
wheel=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
folder=$(mktemp -d)
trap 'rm -rf "$folder"' EXIT
cd "$folder" # so that the source checkout cannot be imported by accident

uv venv -q --python 3.12 env
uv pip install -q --python env/bin/python "$wheel"
env/bin/ozka --help > /dev/null
env/bin/ozka --list-plugins | grep -q jenkins
env/bin/python - <<'PY'
import tempfile
from pathlib import Path

import ozka
from ozka import prompts
from ozka.config import HOME, SKILLS_DIR
from ozka.sandbox import SandboxedShell

assert "site-packages" in ozka.__file__, ozka.__file__
assert HOME == Path.home() / ".ozka"
assert (SKILLS_DIR / "on-demand" / "ticket-to-green" / "SKILL.md").is_file()
assert "lazy senior developer" in prompts.MAIN
work, state = (Path(tempfile.mkdtemp()).resolve() for _ in range(2))
shell = SandboxedShell(work, state)
assert shell.execute("echo ok > file && python -m pytest --version").exit_code == 0
assert shell.execute(f"echo no > {state.parent}/ozka-smoke-outside").exit_code != 0
PY
echo "The installed package works."
