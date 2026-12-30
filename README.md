# Ozka

A small autonomous coding agent built on [Deep Agents](https://github.com/langchain-ai/deepagents). It runs on NVIDIA's free API by default; OpenRouter also works.

One main agent edits the code. Four subagents work in their own context and return only a report:

| Agent | Job | Tools |
|---|---|---|
| main | Delegates, plans, edits | files, shell, `task`, `write_todos` |
| explorer | Finds code | read-only files |
| planner | Designs multi-file changes | read-only files |
| tester | Runs tests | read-only files, read-only shell |
| reviewer | Checks the finished diff | read-only files, read-only shell |

Shell commands run in the macOS sandbox: no network, no reading the rest of your home folder, and
writes only in the workspace. Old context is trimmed at 50k tokens and summarized at 100k.

## Skills

Eight skills live in [`ozka/skills/`](ozka/skills/README.md). `ponytail` (smallest complete change) and
`ponytail-review` are always on; the rest load only when a task needs them.

## Setup

    uv sync
    cp .env.example .env    # then add your NVIDIA key

## Use

    uv tool install --editable .         # once: makes `ozka` work in every terminal
    cd path/to/project && ozka           # live session, asks before edits and commands
    ozka -p "fix the failing test"       # one task, then exit
    uv run python demo/run_tasks.py      # the 4 demo tasks, unattended
    uv run python demo/run_tasks.py 2    # one of them
    uv run python demo/run_tasks.py 5 6 7  # three harder, multi-file tasks
    uv run pytest                        # offline tests

Interactive sessions also get `ask_user`, `web_fetch`, `wait` and `publish_branch`.

## Plugins

Plugins connect Ozka to MCP servers. None is loaded unless you name it:

    ozka --list-plugins
    ozka --plugins docs                  # library documentation, no account needed
    ozka --plugins jira,jenkins          # then: "do SHOP-7"

With Jira and Jenkins connected, Ozka reads the ticket, edits, pushes a branch, watches the build and
fixes failures. See [the ticket workflow](docs/TICKET_WORKFLOW.md) and [plugins](docs/PLUGINS.md).

## Demo

`demo/repo` is a mock shop backend with planted problems, `demo/tasks` holds the prompts, and
`demo/checks` holds hidden checks that the agent never sees. Each task runs on a fresh copy.

Logs go to `logs/<time>/<task>.txt`: every model input and output, tool call, subagent delegation,
the final answer, the diff and the hidden check result.

### First results

One run per task on `qwen/qwen4-35b-a3b` (NVIDIA free API). Treat these as a first look, not a benchmark.

| Run | Passed | Code lines added |
|---|---|---|
| [Without skills](logs/20261229-115538/summary.txt) | 3 of 4 | 80 |
| [With skills](logs/20261229-121330/summary.txt) | 4 of 4 | 55 |

The second run also had a new prompt rule to keep existing behaviour when a request is unclear.

## Develop

    uv sync && uv run pre-commit install # once: linters, types, secret scan and tests as git hooks

Changes move `dev` → `qa` → `prod` through GitHub Actions. Start with [CONTRIBUTING](CONTRIBUTING.md).

| Document | What it answers |
|---|---|
| [AGENTS.md](AGENTS.md) | Rules for coding agents working on this repository |
| [SPEC.md](SPEC.md) | What Ozka must do, and which test proves it |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | How it is built, and why |
| [docs/PLUGINS.md](docs/PLUGINS.md) | Connecting MCP servers |
| [docs/TICKET_WORKFLOW.md](docs/TICKET_WORKFLOW.md) | From a Jira ticket to a green Jenkins build |
| [SECURITY.md](SECURITY.md) | What is protected, what is not, how to report a problem |
| [CHANGELOG.md](CHANGELOG.md) | What changed |

## Limits

- macOS only: the shell depends on `sandbox-exec`.
- Commands have no network, so install dependencies yourself before starting.

## Licence

[MIT](LICENSE). Third-party skills keep their own MIT licences, in `ozka/skills/licenses/`.
