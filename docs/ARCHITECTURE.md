# Architecture

## High level

```mermaid
flowchart LR
    user([You]) <--> cli[cli.py<br>session and approvals]
    cli <--> main[Main agent<br>the only editor]
    main -->|question| subs[explorer · planner<br>tester · reviewer]
    subs -->|report| main
    main --> files[File tools]
    main --> shell[Sandboxed shell]
    main -->|asks first| out[publish_branch · web_fetch]
    main -->|asks first, unless listed as safe| mcp[MCP plugins<br>Jira · Jenkins · GitHub · docs]
    cli --> log[(Full log)]
```

1. You type a request. `Session.turn` sends it to the main agent.
2. The model answers with tool calls. Each runs, and its result goes back to the model.
3. A call that needs approval pauses the graph. Your answer resumes it.
4. The loop ends when the model replies without a tool call, or reaches its limit.

Subagents receive one question as text and return one report as text. They never see the chat, and
the main agent never sees the files they read. That keeps the main context small.

## Low level

| Module | Responsibility |
|---|---|
| `config.py` | Settings from `.env`. Paths: the checkout, or `~/.ozka` for a released install |
| `models.py` | Chat models, and one rate limiter per provider |
| `agent.py` | Builds the graph: agents, tools, limits, approvals |
| `sandbox.py` | `SandboxedShell`: every command runs under `sandbox-exec` |
| `tools.py` | The tools that leave the sandbox, each doing one thing |
| `plugins/` | Reads a plugin's JSON, connects to its MCP servers, makes their tools synchronous |
| `prompts.py`, `skills/` | What each agent is told |
| `cli.py`, `view.py`, `logger.py` | Session, live view, log |

### Loading a plugin
`--plugins jira` → `~/.ozka/plugins/jira.json`, else the built-in one → fill in `${VARIABLES}` →
connect → keep only the listed tools → name them `server_tool` → main agent only.

## Decisions

| Decision | Why | Cost |
|---|---|---|
| One editor, read-only subagents | Two editors overwrite each other | No parallel edits |
| `sandbox-exec`, not containers | Nothing to install | macOS only |
| `publish_branch` instead of network in the shell | One narrow, checkable way out | Repository hooks are skipped; CI runs those checks |
| Plugins never load from the opened project | A cloned repository could start programs | You copy a plugin file yourself |
| Ticket and CI rules live in a skill, not the system prompt | Other tasks do not carry them | The model must notice the skill's description |
| Plugin tools go to the main agent only | One place for approvals | Long logs fill the main context |
| Every plugin call opens a new connection | No connection to keep alive | Slightly slower calls |
